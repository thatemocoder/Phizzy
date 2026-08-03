"""
Phizzy backend API.

Run from the `backend/` directory:

    uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

--host 0.0.0.0 matters here: the default `127.0.0.1` (localhost) only
accepts connections from the same machine. The mobile app runs on a phone
on the same wifi network, not on this machine, so it can't reach
`localhost:8000` - it needs to hit this machine's LAN IP (e.g.
`http://192.168.1.42:8000`, found via `ipconfig`/`ifconfig`). Binding to
0.0.0.0 tells uvicorn to listen on every network interface, including the
LAN one, so a request arriving at the LAN IP actually gets answered.
--reload restarts the server on code changes, for local development.
"""

import sys

# SquatCounter prints emoji status markers (calibration load) on every
# instantiation - i.e. on every /session/analyze request. A plain Windows
# console defaults to a non-UTF-8 codepage and crashes on that print, so
# force UTF-8 stdout/stderr here, same fix as applied to the CLI entry
# points elsewhere in this codebase.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

import av
import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from phizzy_backend.behavioral.nudge_engine import NudgeEngine
from phizzy_backend.behavioral.session_tracker import SessionTracker
from phizzy_backend.conversation.chat_interface import (
    ConversationContext,
    ConversationMessage,
    PhizzyConversationEngine,
)
from phizzy_backend.vision.biomechanics import ExerciseType
from phizzy_backend.vision.squat_counter import SquatCounter

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = str(BACKEND_ROOT / "data" / "phizzy.db")


def get_tracker() -> SessionTracker:
    """
    Build a SessionTracker pointed at backend/data/phizzy.db explicitly.

    SessionTracker's own default (`db_path="../../data/phizzy.db"`) is
    resolved against the process's current working directory, not this
    file's location. That convention only lines up when a script is run
    from two directories below backend/ (as the CLI tools are) - uvicorn
    is run from backend/ itself, so the default would silently create/read
    a phizzy.db two directories *above* backend/ instead. Passing the path
    explicitly sidesteps that regardless of where uvicorn is launched from.
    """
    return SessionTracker(db_path=DB_PATH)


app = FastAPI(title="Phizzy API")

# Permissive CORS for development: the mobile app is a phone on the same
# LAN, not a browser tab on localhost, so there's no single dev origin to
# allow-list. allow_credentials is left False because browsers reject the
# combination of a wildcard origin with credentialed requests anyway, and
# this API doesn't use cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# POST /session/analyze
# ---------------------------------------------------------------------------

class RepSummary(BaseModel):
    rep_number: int
    duration_seconds: float
    avg_form_score: float
    min_knee_angle: float
    max_knee_angle: float
    compensation_detected: bool


class AnalyzeResponse(BaseModel):
    rep_count: int
    avg_form_score: float
    min_form_score: float
    max_form_score: float
    compensation_detected: bool
    reps: List[RepSummary]
    frames_analyzed: int
    frames_total: int
    decoder: str  # "cv2" (default) or "av" (fallback - see _open_av_source)


def _iter_cv2_frames(cap: cv2.VideoCapture) -> Iterator[np.ndarray]:
    """Yield BGR frames from an already-opened cv2.VideoCapture."""
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        yield frame


def _open_av_source(path: Path) -> Tuple[float, Iterator[np.ndarray]]:
    """
    Open a video with PyAV (the `av` package) and return (fps, frame_iterator).

    Fallback decoder for /session/analyze: cv2.VideoCapture's bundled FFmpeg
    build is normally fine, but some uploads (an older/minimal OpenCV build
    without HEVC decode compiled in, an unusual container/profile
    combination cv2's wrapper mishandles) fail to open or report zero
    frames even though the video is perfectly valid. PyAV binds directly to
    a separately-bundled libav* and reads at the packet/frame level rather
    than through OpenCV's higher-level VideoCapture abstraction, so it can
    succeed where cv2 doesn't.

    Frames are converted to BGR24 ndarrays - the same dtype/channel-order
    cv2.VideoCapture.read() returns - so the rest of the pipeline
    (PoseDetector.detect, BiomechanicsAnalyzer.analyze_frame, etc.) doesn't
    need to know or care which decoder produced a given frame.

    Raises whatever PyAV raises (e.g. av.error.InvalidDataError) if the
    file is unusable by this decoder too - the caller turns that into a
    clean 400 rather than a 500.
    """
    container = av.open(str(path))
    stream = container.streams.video[0]
    fps = float(stream.average_rate) if stream.average_rate else 30.0

    def _frames() -> Iterator[np.ndarray]:
        try:
            for av_frame in container.decode(stream):
                yield av_frame.to_ndarray(format="bgr24")
        finally:
            container.close()

    return fps, _frames()


@app.post("/session/analyze", response_model=AnalyzeResponse)
async def analyze_session(file: UploadFile = File(...)) -> AnalyzeResponse:
    """
    Run an uploaded exercise video through the existing
    pose_detector -> biomechanics -> squat_counter pipeline (SquatCounter
    wraps a PoseDetector + BiomechanicsAnalyzer internally) and return
    rep count, form score, and per-rep joint angle summaries. Does not
    write anything to the database - see /session/complete for that.

    Tries cv2.VideoCapture first. If it can't open the file, or opens it
    but reports zero frames, falls back to decoding with `av` instead (see
    _open_av_source) - same downstream pipeline either way.
    """
    suffix = Path(file.filename or "").suffix or ".mp4"
    tmp_path: Optional[Path] = None

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
            tmp_file.write(await file.read())
            tmp_path = Path(tmp_file.name)

        cap = cv2.VideoCapture(str(tmp_path))
        cv2_frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if cap.isOpened() else 0
        cv2_usable = cap.isOpened() and cv2_frame_count > 0

        decoder = "cv2"
        frames_total_hint = cv2_frame_count

        if cv2_usable:
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            frame_source = _iter_cv2_frames(cap)
        else:
            cap.release()
            print(
                f"cv2.VideoCapture could not read {file.filename!r} "
                f"(isOpened={cap.isOpened()}, frame count={cv2_frame_count}) - falling back to av"
            )
            decoder = "av"
            try:
                fps, frame_source = _open_av_source(tmp_path)
            except Exception as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Could not open uploaded video file with either cv2 or av: {e}",
                )

        # Only construct SquatCounter - and the MediaPipe PoseDetector it
        # builds internally - once a usable frame source is confirmed. A
        # rejected upload above returns before this line, so it never
        # allocates a PoseDetector that would otherwise have nothing to
        # ever call .close() on it.
        counter = SquatCounter()

        try:
            frame_index = 0
            frames_analyzed = 0
            all_form_scores: List[float] = []
            overall_compensation = False

            reps: List[RepSummary] = []
            rep_form_scores: List[float] = []
            rep_knee_angles: List[float] = []
            rep_compensation = False
            rep_start_time = 0.0

            frame_iter = iter(frame_source)
            while True:
                try:
                    frame = next(frame_iter)
                except StopIteration:
                    break
                except Exception as e:
                    # A mid-stream decode error - e.g. corrupted frame data
                    # partway through an otherwise-openable file. Same "bad
                    # input, not our bug" family as failing to open at all,
                    # so respond the same way: a clean 400, not a 500 from
                    # an exception escaping this loop uncaught. This is the
                    # actual fix - _open_av_source's own try/except only
                    # covered the initial av.open() call, not iterating the
                    # generator it returns, which is where a mid-stream
                    # av.error.InvalidDataError (or similar) actually surfaces.
                    raise HTTPException(
                        status_code=400,
                        detail=f"Error decoding video partway through the upload ({decoder}): {e}",
                    )

                timestamp = frame_index / fps
                frame_index += 1

                landmarks = counter.detector.detect(frame)
                if landmarks is None:
                    continue

                frames_analyzed += 1
                metrics = counter.analyzer.analyze_frame(landmarks, ExerciseType.SQUAT)

                all_form_scores.append(metrics.form_quality_score)
                rep_form_scores.append(metrics.form_quality_score)
                if "left_knee" in metrics.joint_angles:
                    rep_knee_angles.append(metrics.joint_angles["left_knee"])
                if metrics.compensation_detected:
                    overall_compensation = True
                    rep_compensation = True

                rep_completed = counter.update(landmarks, timestamp)
                if rep_completed:
                    reps.append(RepSummary(
                        rep_number=counter.rep_count,
                        duration_seconds=timestamp - rep_start_time,
                        avg_form_score=float(np.mean(rep_form_scores)) if rep_form_scores else 0.0,
                        min_knee_angle=float(min(rep_knee_angles)) if rep_knee_angles else 0.0,
                        max_knee_angle=float(max(rep_knee_angles)) if rep_knee_angles else 0.0,
                        compensation_detected=rep_compensation,
                    ))
                    rep_form_scores = []
                    rep_knee_angles = []
                    rep_compensation = False
                    rep_start_time = timestamp
        finally:
            cap.release()
            counter.detector.close()

        # cv2's frame-count metadata has proven accurate (verified against a
        # real video), so keep using it for that path; for the av path there
        # is no equally-trustworthy upfront count, so use how many frames
        # were actually iterated instead.
        total_frames = frames_total_hint if decoder == "cv2" else frame_index

        return AnalyzeResponse(
            rep_count=counter.rep_count,
            avg_form_score=float(np.mean(all_form_scores)) if all_form_scores else 0.0,
            min_form_score=float(np.min(all_form_scores)) if all_form_scores else 0.0,
            max_form_score=float(np.max(all_form_scores)) if all_form_scores else 0.0,
            compensation_detected=overall_compensation,
            reps=reps,
            frames_analyzed=frames_analyzed,
            frames_total=total_frames,
            decoder=decoder,
        )
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# POST /session/complete
# ---------------------------------------------------------------------------

class SessionCompleteRequest(BaseModel):
    user_id: str = "default_user"
    exercise_type: str = "squat"
    reps_completed: int
    target_reps: int = 10
    form_scores: List[float] = []
    compensation_detected: bool = False
    pain_reported: bool = False
    notes: str = ""


class SessionCompleteResponse(BaseModel):
    session_id: int
    user_id: str
    reps_completed: int
    avg_form_score: float


@app.post("/session/complete", response_model=SessionCompleteResponse)
def complete_session(payload: SessionCompleteRequest) -> SessionCompleteResponse:
    """Write a finished session's metadata via the existing SessionTracker/SQLite layer."""
    tracker = get_tracker()

    session_id = tracker.start_session(
        user_id=payload.user_id,
        exercise_type=payload.exercise_type,
        target_reps=payload.target_reps,
    )
    tracker.end_session(
        session_id=session_id,
        reps_completed=payload.reps_completed,
        form_scores=payload.form_scores,
        compensation_detected=payload.compensation_detected,
        pain_reported=payload.pain_reported,
        notes=payload.notes,
    )

    return SessionCompleteResponse(
        session_id=session_id,
        user_id=payload.user_id,
        reps_completed=payload.reps_completed,
        avg_form_score=float(np.mean(payload.form_scores)) if payload.form_scores else 0.0,
    )


# ---------------------------------------------------------------------------
# GET /nudge/{user_id}
# ---------------------------------------------------------------------------

class NudgeResponse(BaseModel):
    message: str
    nudge_type: str
    urgency: str
    recommended_actions: List[str]
    show_progress: bool
    offer_help: bool
    timestamp: str


@app.get("/nudge/{user_id}", response_model=NudgeResponse)
def get_nudge(user_id: str) -> NudgeResponse:
    """Run NudgeEngine + PatternDetector against the user's history and return a generated nudge."""
    engine = NudgeEngine(tracker=get_tracker())
    nudge = engine.generate_adaptive_nudge(user_id)
    return NudgeResponse(**nudge)


# ---------------------------------------------------------------------------
# POST /chat
# ---------------------------------------------------------------------------

class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class ChatRequest(BaseModel):
    user_id: str = "default_user"
    message: str
    context: Optional[str] = None  # one of ConversationContext's values, e.g. "pain_inquiry"
    history: List[ChatMessage] = []  # prior turns, client-managed - this API is stateless per request


class ChatResponse(BaseModel):
    response: str


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    """Route a user message + context to chat_interface.py and return the LLM's response."""
    context: Optional[ConversationContext] = None
    if payload.context:
        try:
            context = ConversationContext(payload.context)
        except ValueError:
            valid = ", ".join(c.value for c in ConversationContext)
            raise HTTPException(
                status_code=400,
                detail=f"Unknown context {payload.context!r}. Expected one of: {valid}",
            )

    engine = PhizzyConversationEngine()
    for turn in payload.history:
        engine.conversation_history.append(
            ConversationMessage(role=turn.role, content=turn.content, timestamp=datetime.now())
        )

    response = engine.respond_to_user(payload.message, context=context)
    return ChatResponse(response=response)
