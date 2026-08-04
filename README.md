# Phizzy

An AI-powered rehabilitation companion: real-time squat form analysis via pose estimation,
backed by a mobile app front-end. Built during the **Hack2Heal** hackathon (2nd place).

Given a workout video, Phizzy counts reps, scores form quality, flags likely compensation
patterns, tracks session history, and can nudge or chat with the user about their progress via
an LLM-backed conversational layer.

> **Before you run this:** the mobile app and backend run on different devices (a phone and your
> dev machine) on the same wifi network - `localhost` will not work. See
> [Networking](#networking-read-this-first) below before you spend time debugging a "can't
> connect" error that isn't a code bug.

## Architecture

```
Mobile App (Expo / React Native) - mobile/
        │
        │  HTTP over LAN (video upload, JSON)
        ▼
FastAPI Backend - backend/api/main.py
        │
        ├── MediaPipe pose + biomechanics pipeline
        │     (rep counting, form scoring, compensation detection)
        │
        ├── SQLite
        │     (session / engagement history)
        │
        └── LLM backend
              (Ollama, local - or Anthropic API)
```

The two halves were originally separate projects (see [Project History](#project-history--known-limitations)
below) and are wired together over this HTTP boundary - the backend has no knowledge of the
mobile app, and vice versa.

## Running it locally

You need both halves running at once, plus your phone and dev machine on the same wifi network.

**1. Backend** - from `backend/`:

```bash
pip install -e .
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

Full setup (pinned Python version, calibration, choosing an LLM backend, the API endpoint table)
is in [`backend/api/README.md`](backend/api/README.md).

**2. Mobile app** - from `mobile/`:

```bash
npm install
npm start
```

Before it can reach the backend, point it at your machine's LAN IP - see
[Networking](#networking-read-this-first) below and [`mobile/README.md`](mobile/README.md) for
the full walkthrough.

## Networking: read this first

The phone and your dev machine are two different devices on the network. `localhost` on the
phone means the phone itself, not your laptop - so the app cannot reach a backend bound to
`127.0.0.1`, and it cannot reach `localhost:8000` no matter how the backend is configured.

Two things have to be true:

1. **The backend binds to `0.0.0.0`, not `127.0.0.1`** (the `--host 0.0.0.0` flag above does
   this) - so it accepts connections arriving from the LAN, not just from itself.
2. **The mobile app points at your machine's actual LAN IP**, not `localhost` - set `BASE_URL`
   in `mobile/src/api/config.js` to `http://<your LAN IP>:8000` (find the IP with `ipconfig` on
   Windows, `ifconfig`/`ip addr` on Mac/Linux).

**Common blocker: Windows Firewall.** Even with both of the above correct, Windows Firewall can
silently drop incoming connections to `uvicorn` from another device on the network. If the phone
times out or gets a connection error despite the IP and binding being right, check for (or add)
an inbound rule allowing traffic on port 8000, or temporarily allow the Python process through
the firewall prompt if one appears.

## Project History & Known Limitations

This repo integrates two originally separate hackathon projects, imported as two distinct
initial commits to preserve honest attribution (see `git log`):

- `backend/` - the pose-detection/biomechanics/behavioral pipeline and FastAPI layer.
- `mobile/` - the Expo/React Native client, originally built by Maouz Saeed and Summit Setia
  during the same hackathon *(credits to be finalized)*.

They weren't connected at first - the mobile app recorded video but didn't call the backend at
all - and were wired together afterward.

The most significant known limitation lives in the squat form-analysis pipeline: compensation
detection is a heuristic calibrated against a single unlabeled test recording, not validated
against known-good/known-bad squat form or clinically reviewed. See
[`backend/api/README.md`'s Known Limitations section](backend/api/README.md#known-limitations)
for the full, honest writeup rather than a summary here.
