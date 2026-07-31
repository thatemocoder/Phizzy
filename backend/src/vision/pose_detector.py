"""
Pose Detection Module using MediaPipe - GPU Optimized
"""

import cv2
import mediapipe as mp
import numpy as np
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass
import os
import shutil


def _configure_gpu() -> None:
    """Restrict to GPU 0 only if a CUDA-capable GPU is actually present;
    otherwise leave CUDA_VISIBLE_DEVICES unset so libraries fall back to CPU."""
    try:
        import torch
        gpu_available = torch.cuda.is_available()
    except ImportError:
        gpu_available = shutil.which('nvidia-smi') is not None

    if gpu_available:
        os.environ.setdefault('CUDA_VISIBLE_DEVICES', '0')


_configure_gpu()


@dataclass
class PoseLandmarks:
    """Container for pose landmark data"""
    landmarks: np.ndarray
    visibility: np.ndarray
    timestamp: float
    frame_width: int
    frame_height: int


class PoseDetector:
    """GPU-optimized pose detection using MediaPipe"""
    
    LANDMARK_NAMES = {
        'nose': 0,
        'left_eye_inner': 1, 'left_eye': 2, 'left_eye_outer': 3,
        'right_eye_inner': 4, 'right_eye': 5, 'right_eye_outer': 6,
        'left_ear': 7, 'right_ear': 8,
        'mouth_left': 9, 'mouth_right': 10,
        'left_shoulder': 11, 'right_shoulder': 12,
        'left_elbow': 13, 'right_elbow': 14,
        'left_wrist': 15, 'right_wrist': 16,
        'left_pinky': 17, 'right_pinky': 18,
        'left_index': 19, 'right_index': 20,
        'left_thumb': 21, 'right_thumb': 22,
        'left_hip': 23, 'right_hip': 24,
        'left_knee': 25, 'right_knee': 26,
        'left_ankle': 27, 'right_ankle': 28,
        'left_heel': 29, 'right_heel': 30,
        'left_foot_index': 31, 'right_foot_index': 32
    }
    
    def __init__(
        self,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
        model_complexity: int = 0,  # Changed to 0 for faster processing
        enable_segmentation: bool = False,
        smooth_landmarks: bool = True
    ):
        """Initialize GPU-optimized pose detector"""
        self.mp_pose = mp.solutions.pose
        self.mp_drawing = mp.solutions.drawing_utils
        self.mp_drawing_styles = mp.solutions.drawing_styles
        
        # Use lighter model for real-time performance
        self.pose = self.mp_pose.Pose(
            static_image_mode=False,
            model_complexity=model_complexity,  # 0 = fastest
            smooth_landmarks=smooth_landmarks,
            enable_segmentation=enable_segmentation,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence
        )
        
        self.frame_count = 0
        self.last_landmarks = None
        self.skip_frames = 1  # Process every N frames for performance
        self.frame_skip_counter = 0
        
    def detect(self, frame: np.ndarray) -> Optional[PoseLandmarks]:
        """Detect pose with frame skipping for performance"""
        
        # Skip frames for better performance
        self.frame_skip_counter += 1
        if self.frame_skip_counter % self.skip_frames != 0:
            return self.last_landmarks
        
        # Resize frame for faster processing
        height, width = frame.shape[:2]
        target_width = 640  # Lower resolution for faster processing
        scale = target_width / width
        new_height = int(height * scale)
        
        frame_resized = cv2.resize(frame, (target_width, new_height))
        
        # Convert BGR to RGB
        frame_rgb = cv2.cvtColor(frame_resized, cv2.COLOR_BGR2RGB)
        
        # Process frame
        results = self.pose.process(frame_rgb)
        
        if not results.pose_landmarks:
            return None
        
        # Extract landmarks
        landmarks = np.array([
            [lm.x, lm.y, lm.z] 
            for lm in results.pose_landmarks.landmark
        ])
        
        visibility = np.array([
            lm.visibility 
            for lm in results.pose_landmarks.landmark
        ])
        
        pose_data = PoseLandmarks(
            landmarks=landmarks,
            visibility=visibility,
            timestamp=self.frame_count / 30.0,
            frame_width=width,  # Use original dimensions
            frame_height=height
        )
        
        self.last_landmarks = pose_data
        self.frame_count += 1
        
        return pose_data
    
    def draw_landmarks(
        self, 
        frame: np.ndarray, 
        landmarks: Optional[PoseLandmarks] = None,
        draw_connections: bool = True
    ) -> np.ndarray:
        """Draw pose landmarks on frame - simplified for performance"""
        if landmarks is None:
            landmarks = self.last_landmarks
            
        if landmarks is None:
            return frame
        
        annotated_frame = frame.copy()
        
        # Draw only key joints for performance
        key_joints = [11, 12, 13, 14, 23, 24, 25, 26, 27, 28]  # Upper & lower body
        
        for idx in key_joints:
            if landmarks.visibility[idx] > 0.5:
                x = int(landmarks.landmarks[idx, 0] * landmarks.frame_width)
                y = int(landmarks.landmarks[idx, 1] * landmarks.frame_height)
                cv2.circle(annotated_frame, (x, y), 5, (0, 255, 0), -1)
        
        # Draw connections between key joints
        if draw_connections:
            connections = [
                (11, 12), (11, 13), (13, 15),  # Left arm
                (12, 14), (14, 16),  # Right arm
                (11, 23), (12, 24), (23, 24),  # Torso
                (23, 25), (25, 27),  # Left leg
                (24, 26), (26, 28)   # Right leg
            ]
            
            for start_idx, end_idx in connections:
                if landmarks.visibility[start_idx] > 0.5 and landmarks.visibility[end_idx] > 0.5:
                    start_x = int(landmarks.landmarks[start_idx, 0] * landmarks.frame_width)
                    start_y = int(landmarks.landmarks[start_idx, 1] * landmarks.frame_height)
                    end_x = int(landmarks.landmarks[end_idx, 0] * landmarks.frame_width)
                    end_y = int(landmarks.landmarks[end_idx, 1] * landmarks.frame_height)
                    cv2.line(annotated_frame, (start_x, start_y), (end_x, end_y), (0, 255, 0), 2)
        
        return annotated_frame
    
    def get_landmark_coords(
        self, 
        landmarks: PoseLandmarks, 
        landmark_name: str,
        denormalize: bool = True
    ) -> Optional[np.ndarray]:
        """Get specific landmark coordinates"""
        if landmark_name not in self.LANDMARK_NAMES:
            return None
            
        idx = self.LANDMARK_NAMES[landmark_name]
        coords = landmarks.landmarks[idx].copy()
        
        if denormalize:
            coords[0] *= landmarks.frame_width
            coords[1] *= landmarks.frame_height
            
        return coords
    
    def get_visibility(self, landmarks: PoseLandmarks, landmark_name: str) -> float:
        """Get visibility score"""
        if landmark_name not in self.LANDMARK_NAMES:
            return 0.0
            
        idx = self.LANDMARK_NAMES[landmark_name]
        return landmarks.visibility[idx]
    
    def close(self):
        """Release resources"""
        self.pose.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


if __name__ == "__main__":
    # Test with webcam
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)
    
    with PoseDetector(model_complexity=0) as detector:
        print("GPU-Optimized Pose Detection")
        print("Press 'q' to quit")
        
        import time
        fps_start_time = time.time()
        fps_frame_count = 0
        
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            
            # Detect pose
            landmarks = detector.detect(frame)
            
            if landmarks is not None:
                # Draw landmarks
                annotated_frame = detector.draw_landmarks(frame, landmarks)
                
                # Calculate FPS
                fps_frame_count += 1
                if fps_frame_count >= 30:
                    fps = fps_frame_count / (time.time() - fps_start_time)
                    fps_start_time = time.time()
                    fps_frame_count = 0
                else:
                    fps = 0
                
                if fps > 0:
                    cv2.putText(
                        annotated_frame,
                        f"FPS: {fps:.1f}",
                        (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 255, 0),
                        2
                    )
                
                cv2.imshow('GPU Pose Detection', annotated_frame)
            else:
                cv2.imshow('GPU Pose Detection', frame)
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    
    cap.release()
    cv2.destroyAllWindows()