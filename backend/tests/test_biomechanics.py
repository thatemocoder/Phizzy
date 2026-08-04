"""
Regression tests for BiomechanicsAnalyzer.detect_compensation (squat exercise).

These are synthetic-landmark unit tests, not full-video round-trips - they
isolate detect_compensation's math directly, so they're deterministic and
fast, and specifically target the properties that broke across three rounds
of compensation-detection fixes (PR #3, #4, #5): numeric stability when hip
and ankle are vertically aligned, depth-independence (the same physical knee
deviation shouldn't be judged differently just because a squat is deep vs
shallow), and - the bug this file's noise-sensitivity tests guard against -
numeric stability of the depth-conditioned baseline itself near full knee
extension, where it's small enough that ordinary pose-estimation jitter with
*zero* true lateral deviation was found to trip it 6-27% of the time.
"""
import math
import random

import numpy as np

from phizzy_backend.vision.pose_detector import PoseLandmarks
from phizzy_backend.vision.biomechanics import BiomechanicsAnalyzer, ExerciseType
from phizzy_backend.vision.squat_counter import SquatCounter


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


def test_near_standing_angle_is_never_flagged_regardless_of_deviation():
    """Direct test of the >=150deg cutoff: an extreme deviation ratio that
    would trivially trip the old (pre-cutoff) threshold at any angle must
    NOT be flagged once knee_angle is at/above 150 - the region where
    _expected_knee_deviation() is small enough that ordinary noise
    dominates it (see the noise-sensitivity tests below for why)."""
    analyzer = BiomechanicsAnalyzer()
    hip = (0.50, 0.30)
    ankle = (0.50, 0.90)
    leg_length = 0.60
    knee = (0.50 + 0.77 * 3 * leg_length, 0.60)  # same extreme offset as above
    landmarks = _landmarks(hip, knee, ankle)
    for angle in (150, 160, 170, 180):
        assert (
            analyzer.detect_compensation(landmarks, ExerciseType.SQUAT, knee_angle=angle)
            is False
        ), f"angle={angle} should be excluded from compensation evaluation"


# --- Full-pipeline noise-sensitivity regression tests -----------------------
#
# The tests above isolate detect_compensation's math with a hand-picked,
# externally-supplied knee_angle. These instead run a geometrically
# self-consistent synthetic squat rep - knee_angle is *derived* from the same
# hip/knee/ankle landmarks via BiomechanicsAnalyzer.get_knee_angle(), exactly
# as analyze_frame() does in production - through the real SquatCounter +
# BiomechanicsAnalyzer pipeline (the same classes api/main.py uses). This is
# what originally caught the bug: a rep with zero true lateral knee deviation,
# only small Gaussian pose-estimation-scale noise, still got 6-27% of its
# frames flagged, every single one above 150deg knee angle - because
# _expected_knee_deviation() is tiny there (~0.02 at 170deg), so ordinary
# jitter trivially exceeds it. The >=150deg cutoff added to detect_compensation
# is the fix; these tests are what would catch it regressing.


def _synthetic_landmarks(hip, knee, ankle):
    points = [[0.0, 0.0, 0.0] for _ in range(33)]
    points[23] = points[24] = [hip[0], hip[1], 0.0]  # left/right hip
    points[25] = points[26] = [knee[0], knee[1], 0.0]  # left/right knee
    points[27] = points[28] = [ankle[0], ankle[1], 0.0]  # left/right ankle
    return PoseLandmarks(
        landmarks=np.array(points, dtype=float),
        visibility=np.ones(33, dtype=float),
        timestamp=0.0,
        frame_width=1,
        frame_height=1,
    )


def _generate_synthetic_rep(n_frames=100, lateral_jitter_std=0.0, lateral_bias_fn=None, seed=42):
    """A single synthetic squat rep: hip drops and rises through a smooth
    triangular depth profile while the ankle stays planted, and the knee sits
    at the vertical midpoint between them (so knee_angle emerges naturally
    from the geometry, not asserted). lateral_jitter_std adds reproducible
    Gaussian x-noise to the knee (simulating ordinary pose-estimation jitter,
    zero true compensation by construction). lateral_bias_fn(t), t in [0,1]
    (0=standing, 1=deepest), adds a deliberate systematic lateral offset
    (simulating genuine, sustained valgus)."""
    rng = random.Random(seed)
    ankle = (0.5, 0.95)
    frames = []
    for i in range(n_frames):
        frac = i / (n_frames - 1)
        t = 1 - abs(1 - 2 * frac)  # 0 at both ends, 1 at the midpoint
        hip_y = 0.30 + t * 0.35
        hip = (0.5, hip_y)
        knee_y = hip_y + 0.5 * (ankle[1] - hip_y)
        knee_x = 0.5
        if lateral_bias_fn is not None:
            knee_x += lateral_bias_fn(t)
        if lateral_jitter_std > 0:
            knee_x += rng.gauss(0, lateral_jitter_std)
        frames.append((hip, (knee_x, knee_y), ankle, i / 25.0))
    return frames


def _run_synthetic_rep(frames):
    """Runs a synthetic frame sequence through the real production pipeline
    (SquatCounter + its own BiomechanicsAnalyzer instance) and returns
    (flagged_frame_count, total_frame_count, list of flagged knee angles)."""
    counter = SquatCounter()
    analyzer = counter.analyzer
    flagged_angles = []
    total = 0
    for hip, knee, ankle, t in frames:
        landmarks = _synthetic_landmarks(hip, knee, ankle)
        metrics = analyzer.analyze_frame(landmarks, ExerciseType.SQUAT)
        if metrics.joint_angles.get("left_knee") is None:
            continue
        total += 1
        if metrics.compensation_detected:
            flagged_angles.append(metrics.joint_angles["left_knee"])
        counter.update(landmarks, t)
    return len(flagged_angles), total, flagged_angles


def test_pure_noise_rep_produces_zero_false_positives():
    """The core regression test: a geometrically clean rep (zero true lateral
    deviation) with only small, reproducible Gaussian jitter (std=0.01 and
    0.02 - both previously confirmed to false-positive at 150deg+) must not
    flag any frame after the cutoff. Before the fix this was 6/100 and
    27/100 respectively, with every flagged frame above 150deg."""
    for jitter_std in (0.01, 0.02):
        frames = _generate_synthetic_rep(n_frames=100, lateral_jitter_std=jitter_std)
        flagged_count, total, flagged_angles = _run_synthetic_rep(frames)
        assert flagged_count == 0, (
            f"jitter_std={jitter_std}: expected 0 false positives, got "
            f"{flagged_count}/{total} at angles {flagged_angles}"
        )


def test_idealized_zero_jitter_rep_is_never_flagged():
    """Sanity floor: a perfectly clean synthetic rep with no noise at all
    should never be flagged, at any point in the motion."""
    frames = _generate_synthetic_rep(n_frames=100, lateral_jitter_std=0.0)
    flagged_count, total, _ = _run_synthetic_rep(frames)
    assert flagged_count == 0


def test_sustained_valgus_bias_still_detected_after_angle_cutoff():
    """Restricting evaluation to knee_angle < 150deg must not blind the
    detector to genuine, sustained lateral deviation that persists into the
    loaded (< 150deg) part of the rep - confirms the cutoff didn't just trade
    false positives for false negatives on real compensation."""
    frames = _generate_synthetic_rep(
        n_frames=100, lateral_jitter_std=0.0, lateral_bias_fn=lambda t: 0.15 * t
    )
    flagged_count, total, flagged_angles = _run_synthetic_rep(frames)
    assert flagged_count > 0, "sustained valgus bias should still be caught"
    assert all(angle < 150 for angle in flagged_angles), (
        "all flags should come from the evaluated (<150deg) range: "
        f"got angles {flagged_angles}"
    )
