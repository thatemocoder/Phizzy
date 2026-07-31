"""
Smoke test for the phizzy_backend package.

Verifies the package installs cleanly (`pip install -e .`) and that the
core pipeline modules import and run without the old sys.path hacks:
pose detection, biomechanics scoring, and the squat counter/calibrator.
No camera or live model weights are required - pose detection is
exercised against a synthetic frame.
"""

import sys

import numpy as np

# The pipeline modules print emoji status markers (e.g. squat_counter's
# calibration loader). Windows consoles default to a codepage that can't
# encode those, so force UTF-8 stdout/stderr for this script regardless
# of the host console's default encoding.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def check(label: str, fn) -> bool:
    try:
        fn()
        print(f"PASS  {label}")
        return True
    except Exception as exc:
        print(f"FAIL  {label}: {exc}")
        return False


def test_imports():
    import phizzy_backend  # noqa: F401
    from phizzy_backend.vision import pose_detector, biomechanics, squat_counter, squat_calibrator  # noqa: F401
    from phizzy_backend.behavioral import session_tracker, pattern_detector, nudge_engine  # noqa: F401


def test_pose_detector_runs_on_synthetic_frame():
    from phizzy_backend.vision.pose_detector import PoseDetector

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    with PoseDetector(model_complexity=0) as detector:
        # A blank frame has no person in it, so this should cleanly
        # return None rather than raising.
        result = detector.detect(frame)
        assert result is None


def test_biomechanics_angle_calculation():
    from phizzy_backend.vision.biomechanics import BiomechanicsAnalyzer

    a = np.array([0.0, 1.0, 0.0])
    b = np.array([0.0, 0.0, 0.0])
    c = np.array([1.0, 0.0, 0.0])
    angle = BiomechanicsAnalyzer.calculate_angle(a, b, c)
    assert abs(angle - 90.0) < 1e-3, f"expected ~90 degrees, got {angle}"


def test_squat_counter_instantiates():
    from phizzy_backend.vision.squat_counter import SquatCounter

    counter = SquatCounter()
    assert counter.rep_count == 0


def main() -> int:
    results = [
        check("import phizzy_backend and submodules", test_imports),
        check("PoseDetector.detect() on synthetic frame", test_pose_detector_runs_on_synthetic_frame),
        check("BiomechanicsAnalyzer.calculate_angle()", test_biomechanics_angle_calculation),
        check("SquatCounter instantiation + calibration load", test_squat_counter_instantiates),
    ]

    passed = sum(results)
    total = len(results)
    print(f"\n{passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
