# Test fixtures

Both files are derived from the same real phone-recorded squat video used to validate
`/session/analyze` (5 real squat reps, H.264, portrait). Neither is committed at full size/quality -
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
