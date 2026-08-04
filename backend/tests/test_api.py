"""
Pytest suite for the FastAPI layer (backend/api/main.py).

Setup: from backend/, `pip install -e ".[dev]"` (installs phizzy_backend
plus pytest), then run `pytest` (conftest.py puts backend/ on sys.path
regardless of invocation directory, so this also works run from elsewhere).

The real-video round trip test is a genuine regression test, not a shape
check - it pins rep_count to a value already independently verified (see
tests/fixtures/README.md) against a plotted knee-angle time series, not
just "the response has the right fields". It's also the slowest test here
by a wide margin (real MediaPipe inference over ~639 frames, ~40-60s) since
there's no way to meaningfully speed up an actual regression test of the CV
pipeline without risking the exact silent-drift-goes-undetected failure
mode it exists to catch.
"""

import re
import uuid
from unittest.mock import MagicMock

import api.main as main_module
import phizzy_backend.behavioral.nudge_engine as nudge_engine_module


def test_health_returns_200(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_analyze_rejects_non_video_upload_with_clean_4xx(client):
    response = client.post(
        "/session/analyze",
        files={"file": ("not_a_video.txt", b"this is definitely not a video", "text/plain")},
    )
    assert 400 <= response.status_code < 500, response.text
    assert response.status_code != 500
    assert response.json()["detail"]


def test_analyze_corrupted_video_returns_clean_400_not_crash(client, corrupted_video_path):
    """
    Regression test for the Stage A4 finding: a truncated/incomplete
    upload (frame data intact, trailing moov index atom missing - a
    realistic interrupted-mobile-upload scenario, since non-faststart MP4
    muxers write moov last) breaks both the cv2 and the av fallback
    decoder, since a non-fragmented MP4 is structurally unparseable
    without its moov atom - not a codec-support gap either one can route
    around. The endpoint must still respond with a clean 400, not a 500
    or an unhandled exception propagating out of the request.
    """
    with open(corrupted_video_path, "rb") as f:
        response = client.post(
            "/session/analyze",
            files={"file": ("corrupted_upload.mp4", f, "video/mp4")},
        )
    assert response.status_code == 400, response.text
    assert response.json()["detail"]


def test_analyze_repeated_bad_uploads_do_not_leak_resources(client, monkeypatch):
    """
    Regression test for a Codex review finding on PR #1: SquatCounter (and
    the MediaPipe PoseDetector it builds internally) used to be constructed
    before the upload was confirmed openable, so a rejected upload still
    allocated - and never closed - a PoseDetector. The fix moves that
    construction to after cv2/av both confirm a usable frame source, so a
    bad upload should never allocate one at all.

    Asserting only on the HTTP status code wouldn't catch a regression here
    - a rejected upload already returned 400 before this fix too, leak or
    no leak, since the leak is a resource-accounting bug, not a behavioral
    one visible in the response. Wrap SquatCounter to count constructions
    vs. closes instead, and repeat the bad upload many times so any
    per-request accounting slip shows up as a nonzero count rather than
    being lost in a single sample.
    """
    construction_count = 0
    real_squat_counter = main_module.SquatCounter

    class _TrackingSquatCounter(real_squat_counter):
        def __init__(self, *args, **kwargs):
            nonlocal construction_count
            construction_count += 1
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(main_module, "SquatCounter", _TrackingSquatCounter)

    for _ in range(25):
        response = client.post(
            "/session/analyze",
            files={"file": ("not_a_video.txt", b"this is definitely not a video", "text/plain")},
        )
        assert response.status_code == 400, response.text
        assert response.json()["detail"]

    assert construction_count == 0, (
        "a rejected upload constructed a SquatCounter (and its internal "
        "PoseDetector) that would then have nothing to close it"
    )


def test_analyze_midstream_corrupted_video_returns_clean_400(
    client, midstream_corrupted_video_path, monkeypatch
):
    """
    Regression test for a Codex review finding on PR #1: _open_av_source's
    try/except only wrapped the initial av.open() call, not the
    frame-by-frame iteration of the generator it returns - a mid-stream
    decode error (as opposed to a failure to open at all) escaped that
    generator uncaught and produced an unhandled 500. See
    tests/fixtures/README.md for exactly how this fixture reproduces that:
    it opens successfully but fails partway through decoding.

    cv2.VideoCapture already handles this specific file's failure mode
    safely on its own (read() just returns False, no exception - see the
    fixture README) and so already "succeeds" at opening it by this
    endpoint's own cv2_usable accounting, meaning it wouldn't otherwise hit
    the av fallback path where the actual bug lived. Force that fallback
    with the same cv2.VideoCapture-unusable monkeypatch technique used to
    test the HEVC av fallback earlier in this project, so this test
    actually exercises the fixed code instead of the already-safe cv2 path.
    """

    class _UnusableCap:
        def isOpened(self):
            return False

        def get(self, prop):
            return 0

        def release(self):
            pass

    monkeypatch.setattr(main_module.cv2, "VideoCapture", lambda path: _UnusableCap())

    with open(midstream_corrupted_video_path, "rb") as f:
        response = client.post(
            "/session/analyze",
            files={"file": ("midstream_corrupted.mp4", f, "video/mp4")},
        )
    assert response.status_code == 400, response.text
    assert response.json()["detail"]


def test_nudge_motivational_template_is_always_formatted(client, monkeypatch):
    """
    Regression test for a Codex review finding on PR #1: the 'motivational'
    template list includes a {streak} placeholder ("Your {streak}-day
    streak is impressive!..."), but two branches in
    NudgeEngine.generate_adaptive_nudge() picked from that list via
    random.choice() without ever calling .format() on the result - so
    whenever that specific template got picked, a literal "{streak}" leaked
    into NudgeResponse.message verbatim.

    A brand-new user_id with zero session history reliably lands in the
    branch that had the bug: with no rows to query,
    days_since_last_session comes back as the sentinel 999, giving
    risk_level='medium' (not 'high'/'critical', so it skips
    generate_reactivation_nudge) and days_since_last_session != 0 (so it
    skips the post-session branch too) - landing in the final
    `else: message = random.choice(self.templates['motivational'])...`
    that had the bug.

    random.choice() only picks the {streak} template 1-in-4 of the time,
    so force it deterministically rather than relying on those odds -
    otherwise this test would pass 3-in-4 runs even with the bug back.
    """

    def _force_streak_template(seq):
        for template in seq:
            if "{streak}" in template:
                return template
        return seq[0]

    monkeypatch.setattr(nudge_engine_module.random, "choice", _force_streak_template)

    fresh_user_id = f"nudge_format_test_{uuid.uuid4().hex}"
    response = client.get(f"/nudge/{fresh_user_id}")

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["urgency"] == "medium", data  # confirms this hit the intended branch
    assert not re.search(r"\{[a-zA-Z_]+\}", data["message"]), data


def test_analyze_real_squat_video_round_trip(client, squat_video_path):
    """
    Real regression test, not a shape check: this fixture is a trimmed,
    downscaled copy of a real phone-recorded squat video already verified
    - frame-by-frame, cross-checked against a plotted knee-angle curve,
    not just trusted at face value - to contain exactly 5 full squat
    reps. If pose detection, the SquatCounter state machine, or the
    rep-aggregation logic in this endpoint regress, this should catch it.
    """
    with open(squat_video_path, "rb") as f:
        response = client.post(
            "/session/analyze",
            files={"file": ("squat_5reps.mp4", f, "video/mp4")},
        )
    assert response.status_code == 200, response.text
    data = response.json()

    assert data["rep_count"] == 5, data
    assert len(data["reps"]) == 5, data
    assert data["decoder"] == "cv2"  # plain H.264 mp4 - cv2 opens this natively, no fallback needed
    assert data["frames_analyzed"] == data["frames_total"]  # pose detected in every frame of this clip

    # A sane range, not an exact-float match: real pose-estimation output
    # can shift in the last decimal places across mediapipe/numpy patch
    # versions. rep_count is the value that must never drift (pinned
    # above); the score just needs to stay in the neighborhood of the
    # known-good 54.48 measured for this exact fixture.
    assert 30 <= data["avg_form_score"] <= 80, data
    assert 0 <= data["min_form_score"] <= data["avg_form_score"] <= data["max_form_score"] <= 100, data

    # Compensation is a discrete per-rep boolean, not a continuous score, so
    # (unlike avg_form_score above) it's pinned exactly rather than to a
    # range - this catches unintended drift in biomechanics.py's detector.
    # It is NOT a claim that this pattern is verified-correct ground truth:
    # rep 1's single flagged frame (knee_angle ~61.5deg) sits right at the
    # 1.8x threshold boundary, and cross-rep comparison at matched depth
    # (40-65deg) shows rep 1's deviation values are statistically
    # indistinguishable from reps 2-5's - i.e. this specific flag is
    # plausibly a threshold-boundary artifact, not a confirmed real
    # difference in form. Pinned anyway so a regression is visible; not
    # because it's trusted. See tests/test_biomechanics.py for the
    # noise-sensitivity regression coverage this fixture-level test doesn't
    # provide on its own.
    compensation_by_rep = [rep["compensation_detected"] for rep in data["reps"]]
    assert compensation_by_rep == [True, False, False, False, False], data
    assert data["compensation_detected"] is True, data


def test_chat_mocks_llm_backend(client, monkeypatch):
    """Mock the LLM call so this test - and CI - doesn't need Ollama running."""
    mock_engine = MagicMock()
    mock_engine.conversation_history = []
    mock_engine.respond_to_user.return_value = "This is a mocked Phizzy reply."

    monkeypatch.setattr(main_module, "PhizzyConversationEngine", MagicMock(return_value=mock_engine))

    response = client.post("/chat", json={"message": "Hello Phizzy"})

    assert response.status_code == 200, response.text
    assert response.json() == {"response": "This is a mocked Phizzy reply."}
    mock_engine.respond_to_user.assert_called_once_with("Hello Phizzy", context=None)
