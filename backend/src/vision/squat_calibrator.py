"""
Squat Detection Calibrator
Calibrates thresholds specifically for YOUR squats
"""

import cv2
import numpy as np
from collections import deque

from phizzy_backend.vision.pose_detector import PoseDetector
from phizzy_backend.vision.biomechanics import BiomechanicsAnalyzer, ExerciseType

class SquatCalibrator:
    """Calibrate squat detection for specific user"""
    
    def __init__(self):
        self.detector = PoseDetector(model_complexity=0)
        self.analyzer = BiomechanicsAnalyzer()
        
        # Data collection
        self.standing_angles = []
        self.bottom_angles = []
        
        # Calibrated thresholds (will be calculated)
        self.standing_threshold = 160  # Default
        self.bottom_threshold = 120    # Default
        
    def calibrate(self):
        """Run calibration routine"""
        print("\n" + "="*60)
        print(" SQUAT CALIBRATION")
        print("="*60)
        print("\nThis will calibrate squat detection for YOUR body.")
        print("\nSteps:")
        print("1. Stand normally (we'll measure standing knee angle)")
        print("2. Do a full squat (we'll measure bottom knee angle)")
        print("3. We'll set thresholds automatically")
        
        input("\nPress Enter to start...")
        
        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        
        # Step 1: Measure standing
        print("\n" + "="*60)
        print(" STEP 1: STANDING POSITION")
        print("="*60)
        print("\nStand normally, feet shoulder-width apart.")
        print("Press SPACE when ready, we'll capture for 3 seconds")
        
        self._capture_position(cap, self.standing_angles, "STANDING")
        
        # Step 2: Measure bottom
        print("\n" + "="*60)
        print(" STEP 2: SQUAT BOTTOM POSITION")
        print("="*60)
        print("\nDo a FULL SQUAT (as low as comfortable).")
        print("Hold the bottom position.")
        print("Press SPACE when ready, we'll capture for 3 seconds")
        
        self._capture_position(cap, self.bottom_angles, "BOTTOM")
        
        cap.release()
        cv2.destroyAllWindows()
        
        # Calculate thresholds
        self._calculate_thresholds()
        
        # Save calibration
        self._save_calibration()
        
    def _capture_position(self, cap, angle_list, position_name):
        """Capture angles for a specific position"""
        
        waiting_for_space = True
        
        while waiting_for_space:
            ret, frame = cap.read()
            if not ret:
                break
            
            landmarks = self.detector.detect(frame)
            
            if landmarks:
                frame = self.detector.draw_landmarks(frame, landmarks)
                
                # Get knee angle
                metrics = self.analyzer.analyze_frame(landmarks, ExerciseType.SQUAT)
                
                if 'left_knee' in metrics.joint_angles:
                    angle = metrics.joint_angles['left_knee']
                    
                    # Display
                    cv2.putText(frame, f"{position_name} Position", 
                               (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 0), 2)
                    cv2.putText(frame, f"Left Knee: {angle:.1f} degrees", 
                               (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                    cv2.putText(frame, "Press SPACE to capture", 
                               (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
            
            cv2.imshow('Calibration', frame)
            
            key = cv2.waitKey(1) & 0xFF
            if key == ord(' '):
                waiting_for_space = False
        
        # Now capture for 3 seconds
        print(f"Capturing {position_name} position...")
        
        start_time = cv2.getTickCount()
        duration = 3.0  # seconds
        
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            
            landmarks = self.detector.detect(frame)
            
            if landmarks:
                frame = self.detector.draw_landmarks(frame, landmarks)
                metrics = self.analyzer.analyze_frame(landmarks, ExerciseType.SQUAT)
                
                if 'left_knee' in metrics.joint_angles:
                    angle = metrics.joint_angles['left_knee']
                    angle_list.append(angle)
                    
                    # Show countdown
                    elapsed = (cv2.getTickCount() - start_time) / cv2.getTickFrequency()
                    remaining = duration - elapsed
                    
                    cv2.putText(frame, f"CAPTURING... {remaining:.1f}s", 
                               (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                    cv2.putText(frame, f"Angle: {angle:.1f}", 
                               (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                    cv2.putText(frame, f"Samples: {len(angle_list)}", 
                               (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
            
            cv2.imshow('Calibration', frame)
            cv2.waitKey(1)
            
            elapsed = (cv2.getTickCount() - start_time) / cv2.getTickFrequency()
            if elapsed >= duration:
                break
        
        print(f"✅ Captured {len(angle_list)} samples")
        if angle_list:
            print(f"   Average angle: {np.mean(angle_list):.1f} degrees")
            print(f"   Range: {np.min(angle_list):.1f} - {np.max(angle_list):.1f}")
    
    def _calculate_thresholds(self):
        """Calculate optimal thresholds from captured data"""
        
        print("\n" + "="*60)
        print(" CALCULATING THRESHOLDS")
        print("="*60)
        
        if not self.standing_angles or not self.bottom_angles:
            print("❌ Insufficient data captured")
            return
        
        # Calculate averages
        avg_standing = np.mean(self.standing_angles)
        avg_bottom = np.mean(self.bottom_angles)
        
        # Calculate standard deviations
        std_standing = np.std(self.standing_angles)
        std_bottom = np.std(self.bottom_angles)
        
        print(f"\nStanding position:")
        print(f"  Average: {avg_standing:.1f}° (±{std_standing:.1f}°)")
        
        print(f"\nBottom position:")
        print(f"  Average: {avg_bottom:.1f}° (±{std_bottom:.1f}°)")
        
        # Set thresholds with safety margins
        # Standing: 1 std below average
        self.standing_threshold = avg_standing - std_standing
        
        # Bottom: 1 std above average
        self.bottom_threshold = avg_bottom + std_bottom
        
        # Add buffer zone
        buffer = 5  # degrees
        self.standing_threshold = max(self.standing_threshold - buffer, 150)
        self.bottom_threshold = min(self.bottom_threshold + buffer, 130)
        
        print(f"\n📊 CALIBRATED THRESHOLDS:")
        print(f"   Standing (up): >{self.standing_threshold:.1f}°")
        print(f"   Bottom (down): <{self.bottom_threshold:.1f}°")
        
        # Validate
        if self.bottom_threshold >= self.standing_threshold:
            print("\n⚠️  WARNING: Thresholds overlap!")
            print("   Using default safe values...")
            self.standing_threshold = 150
            self.bottom_threshold = 120
    
    def _save_calibration(self):
        """Save calibration to file"""
        import json
        
        calibration = {
            'standing_threshold': float(self.standing_threshold),
            'bottom_threshold': float(self.bottom_threshold),
            'standing_angles': [float(a) for a in self.standing_angles],
            'bottom_angles': [float(a) for a in self.bottom_angles],
            'calibration_date': datetime.now().isoformat()
        }
        
        config_dir = Path(__file__).parent.parent.parent / 'config'
        config_dir.mkdir(exist_ok=True)
        
        calibration_file = config_dir / 'squat_calibration.json'
        
        with open(calibration_file, 'w') as f:
            json.dump(calibration, f, indent=2)
        
        print(f"\n✅ Calibration saved to: {calibration_file}")
        
        print("\n" + "="*60)
        print(" CALIBRATION COMPLETE!")
        print("="*60)
        print("\nYour squat detection is now personalized.")
        print("Rep counting will use YOUR thresholds.")


def main():
    calibrator = SquatCalibrator()
    calibrator.calibrate()


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    from pathlib import Path
    from datetime import datetime
    main()