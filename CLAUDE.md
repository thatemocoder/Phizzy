# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Phizzy — a physiotherapy companion app. This is an integrated monorepo built from two originally
separate hackathon projects, imported as two distinct initial commits to preserve honest
attribution (see `git log`):

- `backend/` — Python computer-vision + behavioral pipeline (pose detection, biomechanics scoring,
  rep counting, session tracking, disengagement nudges, LLM conversation) plus a FastAPI layer.
  Originally built solo during Hack2Heal.
- `mobile/` — Expo/React Native client (Phizzy.AI). Originally built by Maouz Saeed and Summit Setia
  during the same hackathon.

The two halves are **not yet wired together**: the mobile app records workout video via
`expo-camera` but does not call the backend anywhere (no `fetch`/`axios` in `mobile/src`). The
`backend/api/` FastAPI layer exists for the mobile client to eventually consume.

## Commands

### Backend (`backend/`)

Developed and tested against **Python 3.10** specifically — the pinned `mediapipe` range doesn't
reliably have wheels for newer interpreters (3.12/3.14), so prefer 3.10 for this package even
though `pyproject.toml` declares `>=3.10`.

Install (editable, so source edits take effect immediately):

```bash
pip install -e .                # core package + API
pip install -e ".[dev]"         # + pytest, black, flake8
pip install -e ".[anthropic]"   # + anthropic SDK - only needed if PHIZZY_LLM_BACKEND=anthropic
```

Smoke test (no camera/GPU/network required - a synthetic frame stands in for a real pose):

```bash
python smoke_test.py
```

There is no pytest suite yet. `smoke_test.py` is a standalone script (plain asserts + a small
pass/fail runner), not pytest-discovered — run it directly, not via `pytest`.

Run the API (from `backend/`):

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

`--host 0.0.0.0` is load-bearing, not a stylistic default: it binds every network interface
instead of just loopback, which is required for a phone on the same LAN to reach this machine at
its LAN IP. See `backend/api/README.md` for the endpoint table.

Run any CV/behavioral module directly for manual or camera-based testing, e.g.:

```bash
python src/vision/squat_calibrator.py   # calibrate rep-counting thresholds -> config/squat_calibration.json
python src/vision/squat_counter.py      # live rep counter (uses that calibration, or defaults)
python src/behavioral/session_tracker.py
python src/conversation/chat_interface.py
```

These all use `if __name__ == "__main__"` blocks and absolute imports rooted at `phizzy_backend`,
so they need `pip install -e .` first but run as plain `python <file>.py` — no `python -m` needed.

Streamlit dashboard:

```bash
streamlit run src/ui/streamlit_app.py
```

### Mobile (`mobile/`)

```bash
npm install
npm start          # expo start
npm run android / npm run ios / npm run web
```

No test suite.

## Architecture

### The backend package layout is non-standard

`backend/src/` is mapped to the importable package `phizzy_backend` via `package-dir` in
`pyproject.toml` — it is not a conventional `src/phizzy_backend/` layout (no directory rename, just
a build-time alias). Every internal cross-module import is an **absolute** import rooted at
`phizzy_backend` (e.g. `from phizzy_backend.vision.pose_detector import PoseDetector`), even for a
same-directory sibling import. This is deliberate: most modules double as both
`if __name__ == "__main__"` scripts (`python src/vision/squat_counter.py`) and library imports
(from `api/main.py`, from each other, from Streamlit), and dot-relative imports only work in the
second case. Don't convert these to relative imports.

### The core CV pipeline

`PoseDetector` (MediaPipe wrapper) → `BiomechanicsAnalyzer` (joint angles, asymmetry, compensation
detection, form score) → `SquatCounter` (state machine: STANDING → DESCENDING → BOTTOM →
ASCENDING, with angle hysteresis and a minimum time-at-bottom to reject fast/incomplete reps).
`SquatCounter` constructs its own `PoseDetector`/`BiomechanicsAnalyzer` internally (`.detector` /
`.analyzer`) — don't instantiate separate ones alongside it, reuse those attributes. Rep-counting
thresholds load from `config/squat_calibration.json` when present (produced by
`squat_calibrator.py`); otherwise it falls back to hardcoded defaults (150°/130°) — accuracy for a
given body/camera setup depends on calibration having been run first.

`mediapipe` is deliberately pinned `>=0.10.9,<0.10.30` in both `requirements.txt` and
`pyproject.toml` — 0.10.30+ and the 1.0.0 rewrite dropped the legacy `mp.solutions` API this whole
pipeline is built on. Don't let this float upward.

### Behavioral layer, and the SQLite path gotcha

`SessionTracker` (SQLite CRUD for sessions/engagement) → `PatternDetector` (disengagement risk
scoring) → `NudgeEngine` (templated, risk-adaptive nudge messages) → `NotificationSystem`
(email/SMS delivery, not currently wired into the API). `SessionTracker`'s default `db_path`
(`"../../data/phizzy.db"`) resolves relative to the **process's current working directory**, not
the calling file's location — it only lands on the real `backend/data/phizzy.db` when the process
starts two directories below `backend/`, which is true for the CLI scripts but false for `uvicorn`
run from `backend/` itself. `PatternDetector` and `NudgeEngine` both accept an optional
`tracker: SessionTracker` constructor param for exactly this reason — when calling them from
anywhere other than the existing CLI scripts, always inject an explicitly-pathed `SessionTracker`
rather than relying on the default (see `api/main.py`'s `get_tracker()`).

### Conversation layer: pluggable LLM backend

`PhizzyConversationEngine` (`src/conversation/chat_interface.py`) talks to an `LLMBackend`
interface (`src/conversation/llm_backends.py`), never directly to Ollama. `OllamaBackend` is the
default (local, no API key). `AnthropicBackend` is an opt-in alternative, lazily imported so the
`anthropic` package stays optional. Select via the `PHIZZY_LLM_BACKEND` env var (`ollama` default,
or `anthropic` + `ANTHROPIC_API_KEY` + optional `ANTHROPIC_MODEL`), or inject a `backend=` instance
directly for tests/custom backends. `AnthropicBackend` intentionally never forwards `temperature` —
current Claude Opus/Sonnet-tier models reject non-default sampling parameters with a 400.

### GPU detection

`pose_detector.py` detects CUDA availability at import time (`torch.cuda.is_available()`, falling
back to an `nvidia-smi` presence check) and only sets `CUDA_VISIBLE_DEVICES` when a GPU is actually
found. It does not hardcode a device index.

### Windows console encoding

Several modules print emoji status markers (calibration results, session lifecycle events,
`SquatCounter`'s rep-complete message). A plain Windows console defaults to a non-UTF-8 codepage
and raises `UnicodeEncodeError` on these. Every entry point — every `if __name__ == "__main__"`
block, plus `api/main.py` at module level since FastAPI has no `__main__` block to hang it off —
reconfigures `sys.stdout`/`sys.stderr` to UTF-8 as its first action. If you add a new emoji
`print()` reachable from a fresh entry point, add the same guard.

### API layer

`backend/api/main.py` is a thin FastAPI wrapper — it doesn't reimplement pipeline logic, it calls
straight into the modules above: `SquatCounter` for `POST /session/analyze`, `SessionTracker` for
`POST /session/complete`, `NudgeEngine`/`PatternDetector` for `GET /nudge/{user_id}`,
`PhizzyConversationEngine` for `POST /chat`. CORS is wide open (`allow_origins=["*"]`,
`allow_credentials=False`) since the intended client is a phone on the LAN, not a browser tab with
a fixed dev origin. See `backend/api/README.md` for the full endpoint table.
