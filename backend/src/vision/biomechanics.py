"""
Biomechanical Analysis Module - GPU Optimized
Calculates joint angles, ROM, asymmetry, and compensation patterns
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum

from phizzy_backend.vision.pose_detector import PoseLandmarks, PoseDetector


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
        exercise_type: ExerciseType
    ) -> bool:
        """Fast compensation detection"""
        if self._detector is None:
            self._detector = PoseDetector()
        
        if exercise_type == ExerciseType.SQUAT:
            left_hip = self._detector.get_landmark_coords(landmarks, "left_hip", denormalize=False)
            left_knee = self._detector.get_landmark_coords(landmarks, "left_knee", denormalize=False)
            left_ankle = self._detector.get_landmark_coords(landmarks, "left_ankle", denormalize=False)
            
            if all(p is not None for p in [left_hip, left_knee, left_ankle]):
                knee_ankle_distance = abs(left_knee[0] - left_ankle[0])
                hip_ankle_distance = abs(left_hip[0] - left_ankle[0])

                # hip_ankle_distance collapses toward 0 when the hip sits
                # nearly vertically over the ankle - the standing pose at the
                # start/end of every rep. Below that, the ratio's denominator
                # is dominated by pose-estimation noise rather than real hip
                # position, so any small knee offset trivially "exceeds" the
                # ratio threshold and flags compensation on frames where the
                # person is just standing, not squatting. Require a minimum
                # meaningful hip-ankle offset before trusting the ratio.
                MIN_HIP_ANKLE_DISTANCE = 0.05
                # The original 0.3 threshold flagged ~84% of frames in a real
                # squat test video (median ratio 0.46, p90 0.64) - i.e. it
                # treated normal squat mechanics as compensation on nearly
                # every rep. 0.7 sits just above that clip's natural p90, so
                # it flags only the small tail of frames that clearly exceed
                # ordinary knee-travel-relative-to-hip-travel for a squat,
                # instead of the routine motion itself.
                COMPENSATION_RATIO_THRESHOLD = 0.7
                if (
                    hip_ankle_distance > MIN_HIP_ANKLE_DISTANCE
                    and knee_ankle_distance > hip_ankle_distance * COMPENSATION_RATIO_THRESHOLD
                ):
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
            compensation = self.detect_compensation(landmarks, exercise_type)
        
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