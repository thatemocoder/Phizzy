"""
Regression tests for BiomechanicsAnalyzer.detect_compensation (squat exercise).

These are synthetic-landmark unit tests, not full-video round-trips - they
isolate detect_compensation's math directly, so they're deterministic and
fast, and specifically target the two properties that broke across the
PR #3 -> PR #4 compensation-detection fixes: numeric stability when hip and
ankle are vertically aligned, and depth-independence (the same physical
knee deviation shouldn't be judged differently just because a squat is deep
vs shallow).
"""
import numpy as np

from phizzy_backend.vision.pose_detector import PoseLandmarks
from phizzy_backend.vision.biomechanics import BiomechanicsAnalyzer, ExerciseType


def _landmarks(hip, knee, ankle):
    """Minimal synthetic PoseLandmarks with only left hip/knee/ankle set."""
    points = np.zeros((33, 3), dtype=float)
    points[23] = [hip[0], hip[1], 0.0]  # left_hip
    points[25] = [knee[0], knee[1], 0.0]  # left_knee
    points[27] = [ankle[0], ankle[1], 0.0]  # left_ankle
    return PoseLandmarks(
        landmarks=points,
        visibility=np.ones(33, dtype=float),
        timestamp=0.0,
        frame_width=1,
        frame_height=1,
    )


def test_knee_exactly_on_hip_ankle_line_is_never_flagged():
    """Zero deviation (perfect hip-knee-ankle alignment) should never read as
    compensation, at any depth - the textbook good-form case."""
    analyzer = BiomechanicsAnalyzer()
    for knee_angle in (170, 90, 25):
        hip = (0.5, 0.4)
        ankle = (0.5, 0.9)
        knee = (0.5, 0.65)  # sits exactly on the hip-ankle line
        landmarks = _landmarks(hip, knee, ankle)
        assert (
            analyzer.detect_compensation(landmarks, ExerciseType.SQUAT, knee_angle=knee_angle)
            is False
        )


def test_lateral_knee_deviation_flagged_even_when_hip_ankle_aligned():
    """A hip-ankle-distance gate (the PR #3 fix) would suppress this: hip
    sits directly over the ankle (hip_ankle_distance ~ 0), which is a normal,
    common squat posture on a front-facing camera - not itself evidence of
    anything. What should matter is whether the knee has swung laterally off
    the hip-ankle line, which it clearly has here. This is the PR #4 review's
    "genuine knee collapse with aligned hip/ankle" case, and must still be
    caught by the depth-aware fix."""
    analyzer = BiomechanicsAnalyzer()
    hip = (0.50, 0.40)
    ankle = (0.50, 0.90)  # hip directly above ankle - hip_ankle_distance ~ 0
    knee = (0.65, 0.65)  # knee swung well off the hip-ankle line
    landmarks = _landmarks(hip, knee, ankle)
    # knee_angle=130 -> expected deviation ~0.14; this offset (deviation
    # ratio 0.3) is far beyond what's typical at that depth.
    assert analyzer.detect_compensation(landmarks, ExerciseType.SQUAT, knee_angle=130) is True


def test_deviation_typical_of_full_depth_is_not_flagged_as_compensation():
    """A knee that has swung off the hip-ankle line by an amount that's
    *typical* for a very deep squat (not an outlier) shouldn't be flagged
    just for being deep - the actual over-flagging bug fixed here."""
    analyzer = BiomechanicsAnalyzer()
    hip = (0.50, 0.30)
    ankle = (0.50, 0.90)
    leg_length = 0.60
    # Places the knee off-line by ~the expected deviation ratio at
    # knee_angle=20 (0.77, from the empirical anchor table).
    knee = (0.50 + 0.77 * leg_length, 0.60)
    landmarks = _landmarks(hip, knee, ankle)
    assert analyzer.detect_compensation(landmarks, ExerciseType.SQUAT, knee_angle=20) is False


def test_deviation_far_beyond_typical_at_full_depth_is_flagged():
    """Even at full depth, where some deviation is expected, a knee that's
    swung dramatically further off-line than typical should still register
    as compensation - confirms the residual multiplier still has teeth at
    the deep end, not just near standing."""
    analyzer = BiomechanicsAnalyzer()
    hip = (0.50, 0.30)
    ankle = (0.50, 0.90)
    leg_length = 0.60
    # ~3x the expected deviation ratio at knee_angle=20 (0.77 * 3).
    knee = (0.50 + 0.77 * 3 * leg_length, 0.60)
    landmarks = _landmarks(hip, knee, ankle)
    assert analyzer.detect_compensation(landmarks, ExerciseType.SQUAT, knee_angle=20) is True
