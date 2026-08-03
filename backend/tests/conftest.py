import sys
from pathlib import Path

# Make `api` importable regardless of the directory pytest is invoked from -
# api/ isn't part of the installed phizzy_backend package (it's the
# application, not the library), so it only resolves via sys.path.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Pipeline modules print emoji status markers (e.g. SquatCounter's
# calibration loader, invoked on every /session/analyze request) that raise
# UnicodeEncodeError on a plain Windows console - same fix as everywhere
# else in this codebase.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

import pytest
from fastapi.testclient import TestClient

import api.main as main_module

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def client() -> TestClient:
    return TestClient(main_module.app)


@pytest.fixture
def squat_video_path() -> Path:
    """
    A trimmed, downscaled copy of a real phone-recorded squat video,
    already verified (via /session/analyze itself, and independently via
    a plotted knee-angle time series) to contain exactly 5 full squat
    reps. See tests/fixtures/README.md for exact provenance and the
    known-good response values.
    """
    return FIXTURES_DIR / "squat_5reps.mp4"


@pytest.fixture
def corrupted_video_path() -> Path:
    """
    squat_video_path truncated to just before its trailing moov atom -
    frame data intact, index missing. Reproduces the Stage A4 finding
    that this breaks both cv2.VideoCapture and the av fallback decoder
    identically, since it's a structural MP4 issue, not a codec gap.
    """
    return FIXTURES_DIR / "corrupted_upload.mp4"


@pytest.fixture
def midstream_corrupted_video_path() -> Path:
    """
    squat_video_path with its mdat (frame data) box truncated partway
    through and its declared size patched to match, followed by the
    original untouched moov atom. Unlike corrupted_video_path, this file
    opens successfully (moov's stream info is intact) - the failure only
    surfaces partway through decoding, once frame data the moov sample
    table points to falls past the truncated file's actual end. See
    tests/fixtures/README.md for exact provenance.
    """
    return FIXTURES_DIR / "midstream_corrupted.mp4"
