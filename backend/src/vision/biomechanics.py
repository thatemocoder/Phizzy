"""
Biomechanical Analysis Module - GPU Optimized
Calculates joint angles, ROM, asymmetry, and compensation patterns
"""

import math
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum

from phizzy_backend.vision.pose_detector import PoseLandmarks, PoseDetector

# Empirical (knee_angle_degrees, typical_deviation_ratio) anchors from a real
# squat video (backend/tests/fixtures/squat_5reps.mp4) - see the long comment
# in detect_compensation for what this curve is and why deviation needs to be
# judged relative to it rather than against a flat cutoff. Linearly
# interpolated between anchors; clamped to the endpoints outside this range.
_KNEE_DEVIATION_ANCHORS = [(170, 0.02), (130, 0.14), (90, 0.20), (50, 0.49), (20, 0.77)]


def _expected_knee_deviation(angle: float) -> float:
    """Typical hip-ankle-line deviation of the knee at a given knee angle."""
    pts = sorted(_KNEE_DEVIATION_ANCHORS)
    a = max(pts[0][0], min(pts[-1][0], angle))
    for (a1, d1), (a2, d2) in zip(pts, pts[1:]):
        if a1 <= a <= a2:
            t = (a - a1) / (a2 - a1)
            return d1 + t * (d2 - d1)
    return pts[-1][1]


class ExerciseType(Enum):
    """Common rehabilitation exercises"""
    KNEE_EXTENSION = "knee_extension"
    SQUAT = "squat"
    SHOULDER_ABDUCTION = "shoulder_abduction"
    ELBOW_FLEXION = "elbow_flexion"
    HIP_FLEXION = "hip_flexion"
    LEG_RAISE = "leg_raise"


@dataclass
class JointAngle:
    """Container for joint angle measurement"""
    angle: float
    joint_name: str
    timestamp: float
    confidence: float


@dataclass
class BiomechanicalMetrics:
    """Comprehensive biomechanical assessment"""
    joint_angles: Dict[str, float]
    range_of_motion: Dict[str, Tuple[float, float]]
    asymmetry_score: float
    compensation_detected: bool
    form_quality_score: float
    timestamp: float


from collections import deque

class BiomechanicsAnalyzer:
    def __init__(self):
        self.rom_data: Dict[str, List[float]] = {}
        self._detector = None
        
        # ADD THESE LINES for smoothing:
        self.form_score_buffer = deque(maxlen=30)  # Smooth over 30 frames (~1 second)
        
    @staticmethod
    def calculate_angle(
        point_a: np.ndarray,
        point_b: np.ndarray,
        point_c: np.ndarray
    ) -> float:
        """Fast angle calculation using vectorized operations"""
        vector_ba = point_a - point_b
        vector_bc = point_c - point_b
        
        # Vectorized dot product and norms
        cos_angle = np.dot(vector_ba, vector_bc) / (
            np.linalg.norm(vector_ba) * np.linalg.norm(vector_bc) + 1e-6
        )
        
        cos_angle = np.clip(cos_angle, -1.0, 1.0)
        return np.degrees(np.arccos(cos_angle))
    
    def _get_joint_angle(
        self,
        landmarks: PoseLandmarks,
        point_names: Tuple[str, str, str]
    ) -> Optional[JointAngle]:
        """Generic joint angle calculator"""
        if self._detector is None:
            self._detector = PoseDetector()
        
        points = []
        visibilities = []
        
        for name in point_names:
            point = self._detector.get_landmark_coords(landmarks, name, denormalize=False)
            if point is None:
                return None
            points.append(point)
            visibilities.append(self._detector.get_visibility(landmarks, name))
        
        confidence = min(visibilities)
        if confidence < 0.5:
            return None
        
        angle = self.calculate_angle(points[0], points[1], points[2])
        
        return JointAngle(
            angle=angle,
            joint_name=f"{point_names[1]}",
            timestamp=landmarks.timestamp,
            confidence=confidence
        )
    
    def get_knee_angle(self, landmarks: PoseLandmarks, side: str = "left") -> Optional[JointAngle]:
        """Calculate knee flexion angle"""
        return self._get_joint_angle(landmarks, (f"{side}_hip", f"{side}_knee", f"{side}_ankle"))
    
    def get_elbow_angle(self, landmarks: PoseLandmarks, side: str = "left") -> Optional[JointAngle]:
        """Calculate elbow flexion angle"""
        return self._get_joint_angle(landmarks, (f"{side}_shoulder", f"{side}_elbow", f"{side}_wrist"))
    
    def get_hip_angle(self, landmarks: PoseLandmarks, side: str = "left") -> Optional[JointAngle]:
        """Calculate hip flexion angle"""
        return self._get_joint_angle(landmarks, (f"{side}_shoulder", f"{side}_hip", f"{side}_knee"))
    
    def get_shoulder_angle(self, landmarks: PoseLandmarks, side: str = "left") -> Optional[JointAngle]:
        """Calculate shoulder abduction/flexion angle"""
        return self._get_joint_angle(landmarks, (f"{side}_hip", f"{side}_shoulder", f"{side}_elbow"))
    
    def calculate_asymmetry(
        self,
        left_angle: Optional[JointAngle],
        right_angle: Optional[JointAngle]
    ) -> float:
        """Calculate bilateral asymmetry score (0-1)"""
        if left_angle is None or right_angle is None:
            return 0.0
        
        difference = abs(left_angle.angle - right_angle.angle)
        return min(difference / 15.0, 1.0)
    
    def detect_compensation(
        self,
        landmarks: PoseLandmarks,
        exercise_type: ExerciseType,
        knee_angle: Optional[float] = None,
    ) -> bool:
        """Fast compensation detection"""
        if self._detector is None:
            self._detector = PoseDetector()

        if exercise_type == ExerciseType.SQUAT:
            left_hip = self._detector.get_landmark_coords(landmarks, "left_hip", denormalize=False)
            left_knee = self._detector.get_landmark_coords(landmarks, "left_knee", denormalize=False)
            left_ankle = self._detector.get_landmark_coords(landmarks, "left_ankle", denormalize=False)

            # Near full extension (knee_angle close to 180), _expected_knee_
            # deviation() is tiny (~0.02 at 170deg) - a real, measured bug,
            # not a hypothetical one: a controlled test with *zero* true
            # lateral deviation, only Gaussian pose-estimation-scale noise
            # (std=0.01-0.02) applied uniformly across an entire synthetic
            # rep, still tripped this detector 6-27% of the time, and every
            # single false positive landed above 150deg - never once in the
            # actual bent, loaded part of the movement (see
            # test_biomechanics.py's noise-sensitivity tests). The standing
            # transition in/out of a rep is also not where loaded-knee
            # valgus is clinically relevant anyway. So skip evaluation
            # entirely above this cutoff rather than trying to further
            # stabilize an inherently noise-dominated baseline there.
            MAX_KNEE_ANGLE_FOR_COMPENSATION_CHECK = 150.0

            if (
                all(p is not None for p in [left_hip, left_knee, left_ankle])
                and knee_angle is not None
                and knee_angle < MAX_KNEE_ANGLE_FOR_COMPENSATION_CHECK
            ):
                # How far the knee sits off the straight hip-ankle line,
                # normalized by leg length (2D Euclidean hip-ankle distance,
                # which - unlike the x-only distance used previously - never
                # collapses toward 0, so this doesn't need a denominator
                # guard). This is the standard frontal-plane-projection style
                # measure real valgus screening uses.
                #
                # But on its own this is still dominated by squat depth, not
                # compensation: measured against a real squat video
                # (backend/tests/fixtures/squat_5reps.mp4), this deviation
                # rises almost monotonically from ~0.02 standing to ~0.77 at
                # full depth (correlation with knee angle: r=-0.94), because
                # the knee necessarily swings off that line as the joint
                # flexes - true in any correctly-performed squat, not just a
                # compensated one. A flat global threshold on this value
                # either flags depth itself (too low) or misses real
                # deviation at shallow depth (too high) - it can't do both.
                #
                # So compare against a depth-conditioned baseline instead:
                # how much deviation is *typical* at this knee angle, from
                # the same fixture's own measured angle-vs-deviation curve.
                # Flagging is then relative to that expected value, not an
                # absolute number - a squat-depth-aware threshold, per the
                # PR #4 review finding this replaces. This baseline is fit
                # from a single (unlabeled - no known-bad reps exist to
                # validate against) real recording, not population norms, so
                # treat the exact curve as a reasonable starting point rather
                # than a clinically validated one.
                hx, hy = float(left_hip[0]), float(left_hip[1])
                kx, ky = float(left_knee[0]), float(left_knee[1])
                ax, ay = float(left_ankle[0]), float(left_ankle[1])

                leg_length = math.hypot(ax - hx, ay - hy)
                if leg_length > 1e-6:
                    cross = (ax - hx) * (ky - hy) - (ay - hy) * (kx - hx)
                    deviation_ratio = (abs(cross) / leg_length) / leg_length
                    expected = _expected_knee_deviation(knee_angle)

                    COMPENSATION_RESIDUAL_MULTIPLIER = 1.8
                    if expected > 1e-6 and deviation_ratio > expected * COMPENSATION_RESIDUAL_MULTIPLIER:
                        return True

        elif exercise_type == ExerciseType.SHOULDER_ABDUCTION:
            left_shoulder = self._detector.get_landmark_coords(landmarks, "left_shoulder", denormalize=False)
            left_ear = self._detector.get_landmark_coords(landmarks, "left_ear", denormalize=False)
            
            if left_shoulder is not None and left_ear is not None:
                distance = abs(left_shoulder[1] - left_ear[1])
                if distance < 0.1:
                    return True
        
        return False
    
    def analyze_frame(
        self,
        landmarks: PoseLandmarks,
        exercise_type: ExerciseType = None
    ) -> BiomechanicalMetrics:
        """Fast biomechanical analysis"""
        joint_angles = {}
        
        # Calculate key joint angles only
        for side in ["left", "right"]:
            knee = self.get_knee_angle(landmarks, side)
            if knee: 
                joint_angles[f"{side}_knee"] = knee.angle
                self._update_rom(f"{side}_knee", knee.angle)
            
            hip = self.get_hip_angle(landmarks, side)
            if hip: 
                joint_angles[f"{side}_hip"] = hip.angle
                self._update_rom(f"{side}_hip", hip.angle)
        
        # ROM
        rom = {
            joint: (min(angles), max(angles))
            for joint, angles in self.rom_data.items()
            if len(angles) > 0
        }
        
        # Asymmetry
        left_knee = self.get_knee_angle(landmarks, "left")
        right_knee = self.get_knee_angle(landmarks, "right")
        asymmetry = self.calculate_asymmetry(left_knee, right_knee)
        
        # Compensation
        compensation = False
        if exercise_type:
            compensation = self.detect_compensation(
                landmarks, exercise_type, knee_angle=joint_angles.get("left_knee")
            )
        
        # Form score
        form_score = self._calculate_form_score(asymmetry, compensation, joint_angles)
        
        return BiomechanicalMetrics(
            joint_angles=joint_angles,
            range_of_motion=rom,
            asymmetry_score=asymmetry,
            compensation_detected=compensation,
            form_quality_score=form_score,
            timestamp=landmarks.timestamp
        )
    
    def _update_rom(self, joint_name: str, angle: float):
        """Update ROM history with circular buffer"""
        if joint_name not in self.rom_data:
            self.rom_data[joint_name] = []
        
        self.rom_data[joint_name].append(angle)
        
        # Keep only last 50 measurements for performance
        if len(self.rom_data[joint_name]) > 50:
            self.rom_data[joint_name].pop(0)
    
    def _calculate_form_score(
        self,
        asymmetry: float,
        compensation: bool,
        joint_angles: Dict[str, float]
    ) -> float:
        """Calculate form quality score with smoothing"""
        score = 100.0
    
        # Penalize asymmetry
        score -= asymmetry * 30
    
        # Penalize compensation
        if compensation:
            score -= 25
    
        # Ensure between 0-100
        score = max(0.0, min(100.0, score))
    
        # ADD SMOOTHING:
        self.form_score_buffer.append(score)
        smoothed_score = np.mean(list(self.form_score_buffer))
    
        return smoothed_score
    
    def reset(self):
        """Reset ROM data"""
        self.rom_data.clear()
    
    # Example usage
if __name__ == "__main__":
    import cv2
    
    print("Starting biomechanics test...")
    print("Press 'q' to quit")
    
    cap = cv2.VideoCapture(0)
    
    if not cap.isOpened():
        print("Error: Could not open camera")
        exit()
    
    detector = PoseDetector()
    analyzer = BiomechanicsAnalyzer()
    
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            print("Error: Could not read frame")
            break
        
        landmarks = detector.detect(frame)
        
        if landmarks:
            # Analyze biomechanics
            metrics = analyzer.analyze_frame(landmarks, ExerciseType.SQUAT)
            
            # Draw landmarks
            annotated_frame = detector.draw_landmarks(frame, landmarks)
            
            # Display metrics
            y_pos = 30
            cv2.putText(annotated_frame, f"Form Score: {metrics.form_quality_score:.1f}/100",
                       (10, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            y_pos += 30
            
            cv2.putText(annotated_frame, f"Asymmetry: {metrics.asymmetry_score:.2f}",
                       (10, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            y_pos += 30
            
            if 'left_knee' in metrics.joint_angles:
                cv2.putText(annotated_frame, f"L Knee: {metrics.joint_angles['left_knee']:.1f}°",
                           (10, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            cv2.imshow('Biomechanics Analysis', annotated_frame)
        else:
            cv2.imshow('Biomechanics Analysis', frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    print("Closing...")
    cap.release()
    cv2.destroyAllWindows()
    detector.close()
    print("Done!")