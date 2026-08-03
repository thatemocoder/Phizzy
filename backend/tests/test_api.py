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

from unittest.mock import MagicMock

import api.main as main_module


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
