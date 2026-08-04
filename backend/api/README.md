# Phizzy API

A thin FastAPI layer over the existing pose detection, biomechanics, session tracking,
behavioral, and conversation modules in `phizzy_backend`. It doesn't reimplement any of
that logic - it just exposes it over HTTP for the mobile app.

## Running it

From the `backend/` directory (needs `pip install -e .` done first, so `phizzy_backend`
is importable):

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

**Why `--host 0.0.0.0`:** the default, `127.0.0.1` (localhost), only accepts connections
originating from this same machine. The mobile app runs on a phone on the same wifi
network, not on this machine, so a request to `localhost:8000` from the phone goes
nowhere - `localhost` on the phone means the phone itself. The phone needs this
machine's LAN IP instead (e.g. `http://192.168.1.42:8000` - find it with `ipconfig`
on Windows or `ifconfig`/`ip addr` on Mac/Linux). Binding to `0.0.0.0` tells uvicorn to
listen on every network interface on this machine, including the LAN one, so a request
arriving at the LAN IP actually gets answered instead of being refused.

`--reload` restarts the server on code changes - convenient for local development, drop
it for anything resembling production.

## Endpoints

| Method | Path                | Description |
|--------|---------------------|-------------|
| `GET`  | `/health`           | Trivial liveness check. |
| `POST` | `/session/analyze`  | Upload a video (`multipart/form-data`, field `file`). Runs it through `PoseDetector` -> `BiomechanicsAnalyzer` -> `SquatCounter`. Returns rep count, overall/per-rep form scores, per-rep knee angle range, and compensation flags. Does **not** write to the database. |
| `POST` | `/session/complete` | Accepts session metadata (JSON) and writes it via `SessionTracker` into `backend/data/phizzy.db`. |
| `GET`  | `/nudge/{user_id}`  | Runs `NudgeEngine` + `PatternDetector` against that user's session history and returns a generated nudge message. |
| `POST` | `/chat`             | Routes a user message (+ optional context + client-held prior turns) to `PhizzyConversationEngine` and returns the LLM's reply. Uses whichever LLM backend is configured - see `src/conversation/llm_backends.py`. |

Interactive docs (Swagger UI) are available at `/docs` once the server is running.

## Known Limitations

**`compensation_detected` (in `/session/analyze`'s response) is a heuristic, not a
validated clinical signal.** It flags a squat rep when the knee's lateral deviation
from the hip-ankle line exceeds what's typical for the current knee angle, using a
baseline curve fit to exactly one unlabeled test recording
(`backend/tests/fixtures/squat_5reps.mp4`) - there is no known-good or known-bad
squat video anywhere in this repo to validate that curve against, and no clinical
review of the approach. Three real false-positive failure modes were found and fixed
during development (see git history on `backend/src/vision/biomechanics.py` and
`backend/tests/test_biomechanics.py`'s regression tests for the specifics), but the
underlying limitation - the baseline is calibrated against a single unlabeled
recording, from one body and one camera setup - can't be resolved by further code
changes, only by more real, ideally labeled, data. Treat `compensation_detected` as
a rough signal worth a second look, not as a diagnosis.
