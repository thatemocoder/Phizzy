"""
Dedicated Squat Counter
Accurate rep counting ONLY for squats using calibrated thresholds
"""

import cv2
import numpy as np
import json
from pathlib import Path
from collections import deque

from phizzy_backend.vision.pose_detector import PoseDetector
from phizzy_backend.vision.biomechanics import BiomechanicsAnalyzer, ExerciseType

class SquatCounter:
    """Accurate squat counter with state machine"""
    
    def __init__(self):
        self.detector = PoseDetector(model_complexity=0)
        self.analyzer = BiomechanicsAnalyzer()
        
        # Load calibration
        self.load_calibration()
        
        # State machine
        self.state = "STANDING"  # STANDING, DESCENDING, BOTTOM, ASCENDING
        self.rep_count = 0
        
        # Smoothing
        self.angle_buffer = deque(maxlen=5)  # Smooth over 5 frames
        
        # Thresholds with hysteresis
        self.up_threshold = self.standing_threshold
        self.down_threshold = self.bottom_threshold
        
        # Validation
        self.min_time_in_bottom = 0.2  # Must stay at bottom for 200ms
        self.bottom_entry_time = None
        
    def load_calibration(self):
        """Load calibration or use defaults"""
        config_file = Path(__file__).parent.parent.parent / 'config' / 'squat_calibration.json'
        
        if config_file.exists():
            with open(config_file, 'r') as f:
                cal = json.load(f)
                self.standing_threshold = cal['standing_threshold']
                self.bottom_threshold = cal['bottom_threshold']
                print(f"✅ Loaded calibration: Up>{self.standing_threshold:.1f}°, Down<{self.bottom_threshold:.1f}°")
        else:
            print("⚠️  No calibration found, using defaults")
            print("   Run: python squat_calibrator.py")
            self.standing_threshold = 150
            self.bottom_threshold = 120
    
    def get_smoothed_angle(self, landmarks):
        """Get smoothed knee angle"""
        metrics = self.analyzer.analyze_frame(landmarks, ExerciseType.SQUAT)
        
        if 'left_knee' not in metrics.joint_angles:
            return None
        
        angle = metrics.joint_angles['left_knee']
        self.angle_buffer.append(angle)
        
        return np.mean(list(self.angle_buffer))
    
    def update(self, landmarks, timestamp):
        """Update state machine with new frame"""
        
        angle = self.get_smoothed_angle(landmarks)
        
        if angle is None:
            return False  # No valid detection
        
        rep_completed = False
        
        # State machine
        if self.state == "STANDING":
            if angle < self.down_threshold:
                self.state = "DESCENDING"
                print(f"  → Descending (angle: {angle:.1f}°)")
        
        elif self.state == "DESCENDING":
            if angle < self.down_threshold - 10:  # Fully at bottom
                self.state = "BOTTOM"
                self.bottom_entry_time = timestamp
                print(f"  → Bottom position (angle: {angle:.1f}°)")
            elif angle > self.standing_threshold:  # Aborted
                self.state = "STANDING"
                print(f"  → Aborted descent")
        
        elif self.state == "BOTTOM":
            # Must stay at bottom for minimum time
            time_in_bottom = timestamp - self.bottom_entry_time if self.bottom_entry_time else 0
            
            if angle > self.standing_threshold - 10:  # Starting to rise
                if time_in_bottom >= self.min_time_in_bottom:
                    self.state = "ASCENDING"
                    print(f"  → Ascending (held for {time_in_bottom:.2f}s)")
                else:
                    print(f"  → Too fast! (only {time_in_bottom:.2f}s)")
                    self.state = "STANDING"
        
        elif self.state == "ASCENDING":
            if angle >= self.up_threshold:
                self.state = "STANDING"
                self.rep_count += 1
                rep_completed = True
                print(f"✅ REP {self.rep_count} COMPLETE!")
        
        return rep_completed
    
    def get_status_text(self, angle):
        """Get display text for current state"""
        if angle is None:
            return "Detecting...", (255, 255, 0)
        
        if self.state == "STANDING":
            return f"Ready (angle: {angle:.1f}°)", (0, 255, 0)
        elif self.state == "DESCENDING":
            return f"Going down... ({angle:.1f}°)", (255, 255, 0)
        elif self.state == "BOTTOM":
            return f"Hold bottom! ({angle:.1f}°)", (0, 165, 255)
        elif self.state == "ASCENDING":
            return f"Rising up... ({angle:.1f}°)", (255, 255, 0)
        
        return "", (255, 255, 255)


def main():
    """Test squat counter"""
    print("\n" + "="*60)
    print(" SQUAT COUNTER TEST")
    print("="*60)
    
    counter = SquatCounter()
    
    print("\nThresholds:")
    print(f"  Standing (up): >{counter.standing_threshold:.1f}°")
    print(f"  Bottom (down): <{counter.bottom_threshold:.1f}°")
    print("\nDo squats and watch the counter!")
    print("Press 'q' to quit, 'r' to reset count")
    
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    
    frame_count = 0
    start_time = cv2.getTickCount() / cv2.getTickFrequency()
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame_count += 1
        timestamp = cv2.getTickCount() / cv2.getTickFrequency() - start_time
        
        landmarks = counter.detector.detect(frame)
        
        if landmarks:
            frame = counter.detector.draw_landmarks(frame, landmarks)
            
            # Update counter
            rep_completed = counter.update(landmarks, timestamp)
            
            # Get current angle
            angle = counter.get_smoothed_angle(landmarks)
            status_text, color = counter.get_status_text(angle)
            
            # Display
            cv2.putText(frame, f"REPS: {counter.rep_count}", 
                       (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 0), 3)
            
            cv2.putText(frame, status_text, 
                       (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
            
            # Show thresholds
            cv2.putText(frame, f"Up: >{counter.up_threshold:.0f}°  Down: <{counter.down_threshold:.0f}°", 
                       (20, frame.shape[0] - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
            
            # Visual indicator
            if counter.state == "BOTTOM":
                cv2.circle(frame, (frame.shape[1]//2, frame.shape[0]//2), 50, (0, 165, 255), -1)
        
        cv2.imshow('Squat Counter', frame)
        
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('r'):
            counter.rep_count = 0
            counter.state = "STANDING"
            print("\n🔄 Counter reset")
    
    cap.release()
    cv2.destroyAllWindows()
    
    print(f"\n✅ Session complete: {counter.rep_count} reps")


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    main()