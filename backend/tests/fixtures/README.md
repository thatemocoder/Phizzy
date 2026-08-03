# Test fixtures

All three files are derived from the same real phone-recorded squat video used to validate
`/session/analyze` (5 real squat reps, H.264, portrait). None is committed at full size/quality -
they're trimmed down for a fast, repo-friendly `git` diff.

## `squat_5reps.mp4`

Downscaled to 160x304 (from the original 1440x2732) at the full original 25fps / 639 frames -
resolution was cut aggressively since MediaPipe's pose model resizes to a fixed internal size
regardless of input resolution, so it doesn't affect detection accuracy or processing time; frame
rate was *not* reduced, because it was: dropping frames (tried 12.5fps and 8.3fps) shifts exactly
when the SquatCounter state machine sees the final rep's completing frame, and the last rep in the
source video completes only ~0.5s before the clip ends - dropping to every 3rd frame lost rep 5
entirely (registered 4, not 5). Full frame-rate keeps this fixture's timing identical to the
already-validated original, just smaller.

Verified (via the real `/session/analyze` endpoint, not just `SquatCounter` in isolation):
`rep_count: 5`, `avg_form_score: 54.48` (range across reps: 45.0-77.7), `decoder: "cv2"`,
`frames_analyzed: 639/639`.

Regenerate with `python scripts` (not checked in) using PyAV: decode the source at native
resolution, `frame.reformat(width=160, height=304)` per frame, re-encode with `libx264`
(`preset=ultrafast`, `crf=28`). Re-run `verify_fixture_repcount`-style logic against any new
version to confirm `rep_count == 5` before committing - this is a regression test *because* the
expected value is pinned; regenerating it blind defeats the point.

## `corrupted_upload.mp4`

`squat_5reps.mp4` truncated to just before its trailing `moov` atom (frame data via `mdat` is
fully intact; only the index is missing). This is a realistic scenario, not an arbitrary corruption:
non-fastart MP4 muxers write `moov` last, so an interrupted/incomplete mobile upload produces
exactly this shape of file. Confirmed both `cv2.VideoCapture` (`isOpened() == False`) and the `av`
fallback (`av.open()` raises `InvalidDataError: moov atom not found`) fail on it - a non-fragmented
MP4 is structurally unparseable without `moov`, so this isn't a codec-support gap either decoder
could paper over. `/session/analyze` should return a clean `400`, not a 500 or an unhandled
exception.

## `midstream_corrupted.mp4`

Built for a Codex review finding on PR #1: `_open_av_source`'s own `try`/`except` only wrapped the
initial `av.open()` call, not the frame-by-frame iteration of the generator it returns - a decode
error that only surfaces partway through a video (as opposed to at open time, like
`corrupted_upload.mp4` above) escaped uncaught and produced a 500. This fixture reproduces exactly
that shape of failure: unlike `corrupted_upload.mp4`, it **opens successfully** - `moov` is intact,
`av.open()` succeeds, `stream.frames` metadata even still reports the original 639 - but decoding
fails partway through, once `moov`'s sample table references frame bytes that no longer exist.

Built by keeping only the first 350,000 bytes of `squat_5reps.mp4`'s `mdat` box (frame data),
patching `mdat`'s own declared size field (4-byte big-endian, at its box header) to match that
truncated length so the container's top-level box structure stays internally consistent, then
appending the original, untouched `moov` atom immediately after. Patching the size field matters -
without it, the demuxer trips over the mismatched `mdat`/`moov` boundary and fails at `open()`
instead of mid-decode, which would exercise the already-correct code path, not the buggy one.

Confirmed empirically: both `av.decode(stream)` and `cv2.VideoCapture.read()` succeed for exactly
310 frames before failing - `av` raises `InvalidDataError` (uncaught, hence the bug), while `cv2`
fails silently (`ret=False`, no exception - already safe, which is why the review comment named the
`av` iteration path specifically, not `cv2`'s). The test that exercises this fixture forces the `av`
fallback path via the same `cv2.VideoCapture` monkeypatch technique used elsewhere in this suite,
since `cv2` opens this particular file "successfully" (by its own, already-safe accounting) and
wouldn't otherwise reach the fixed code.
