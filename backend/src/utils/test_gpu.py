"""
Test GPU Acceleration
"""

import cv2
import mediapipe as mp
import time

def test_gpu():
    print("\n" + "="*60)
    print(" GPU ACCELERATION TEST")
    print("="*60 + "\n")
    
    # Test MediaPipe with different model complexities
    mp_pose = mp.solutions.pose
    
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    
    if not cap.isOpened():
        print("❌ Cannot open camera")
        return
    
    print("Testing different model complexities...")
    
    for complexity in [0, 1, 2]:
        print(f"\n{'='*60}")
        print(f"Model Complexity: {complexity} ({'Lite' if complexity == 0 else 'Full' if complexity == 1 else 'Heavy'})")
        print("="*60)
        
        pose = mp_pose.Pose(
            static_image_mode=False,
            model_complexity=complexity,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5
        )
        
        frame_times = []
        frame_count = 0
        max_frames = 60  # Test 60 frames
        
        print("Processing frames...")
        
        while frame_count < max_frames:
            ret, frame = cap.read()
            if not ret:
                break
            
            start_time = time.time()
            
            # Convert and process
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = pose.process(frame_rgb)
            
            elapsed = time.time() - start_time
            frame_times.append(elapsed)
            
            frame_count += 1
            
            if frame_count % 10 == 0:
                avg_fps = 1.0 / (sum(frame_times[-10:]) / 10)
                print(f"  Frame {frame_count}: {avg_fps:.1f} FPS")
        
        pose.close()
        
        # Results
        avg_time = sum(frame_times) / len(frame_times)
        avg_fps = 1.0 / avg_time
        
        print(f"\n📊 Results:")
        print(f"   Average FPS: {avg_fps:.1f}")
        print(f"   Average latency: {avg_time*1000:.1f}ms")
        
        if avg_fps >= 25:
            print(f"   ✅ GOOD - Real-time performance")
        elif avg_fps >= 15:
            print(f"   ⚠️  OK - Acceptable performance")
        else:
            print(f"   ❌ BAD - Too slow for real-time")
    
    cap.release()
    
    print("\n" + "="*60)
    print(" RECOMMENDATION")
    print("="*60)
    print("\nIf all models are slow (<15 FPS):")
    print("  1. GPU is not being used properly")
    print("  2. Lower resolution (320x240)")
    print("  3. Skip frames (process every 2nd frame)")
    print("\nIf model 0 is fast (>25 FPS):")
    print("  ✅ Use model complexity 0 for live tracking")

if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    test_gpu()