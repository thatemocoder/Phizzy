"""
Video File Processing Utility
Process downloaded rehabilitation videos for testing and validation
"""

import cv2
import numpy as np
from pathlib import Path
import json
from datetime import datetime

from phizzy_backend.vision.pose_detector import PoseDetector
from phizzy_backend.vision.biomechanics import BiomechanicsAnalyzer, ExerciseType


class VideoProcessor:
    """Process rehabilitation videos and extract metrics"""
    
    def __init__(self, output_dir: str = "../../data/processed_videos"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.detector = PoseDetector(model_complexity=0)
        self.analyzer = BiomechanicsAnalyzer()
        
    def process_video(
        self,
        video_path: str,
        exercise_type: ExerciseType = ExerciseType.SQUAT,
        save_annotated: bool = True,
        save_metrics: bool = True
    ):
        """
        Process a video file and extract metrics
        
        Args:
            video_path: Path to video file
            exercise_type: Type of exercise in video
            save_annotated: Save video with pose overlay
            save_metrics: Save metrics to JSON
        """
        video_path = Path(video_path)
        if not video_path.exists():
            print(f"Error: Video not found: {video_path}")
            return None
        
        print(f"\n{'='*60}")
        print(f"Processing: {video_path.name}")
        print(f"Exercise: {exercise_type.value}")
        print(f"{'='*60}\n")
        
        cap = cv2.VideoCapture(str(video_path))
        
        # Video properties
        fps = int(cap.get(cv2.CAP_PROP_FPS))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        print(f"Video info: {width}x{height} @ {fps}fps, {total_frames} frames")
        
        # Setup output video writer
        output_video = None
        if save_annotated:
            output_path = self.output_dir / f"{video_path.stem}_annotated.mp4"
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            output_video = cv2.VideoWriter(str(output_path), fourcc, fps, (width, height))
        
        # Metrics storage
        all_metrics = []
        rep_count = 0
        is_down = False
        
        frame_count = 0
        detected_frames = 0
        
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            
            frame_count += 1
            
            # Detect pose
            landmarks = self.detector.detect(frame)
            
            if landmarks:
                detected_frames += 1
                
                # Analyze
                metrics = self.analyzer.analyze_frame(landmarks, exercise_type)
                
                # Count reps
                if 'left_knee' in metrics.joint_angles:
                    angle = metrics.joint_angles['left_knee']
                    if angle < 120 and not is_down:
                        is_down = True
                    elif angle > 150 and is_down:
                        is_down = False
                        rep_count += 1
                
                # Store metrics
                metrics_dict = {
                    'frame': frame_count,
                    'timestamp': metrics.timestamp,
                    'joint_angles': metrics.joint_angles,
                    'form_score': metrics.form_quality_score,
                    'asymmetry': metrics.asymmetry_score,
                    'compensation': metrics.compensation_detected,
                    'rep_count': rep_count
                }
                all_metrics.append(metrics_dict)
                
                # Draw on frame
                frame = self.detector.draw_landmarks(frame, landmarks)
                
                # Add text overlay
                cv2.putText(frame, f"Form: {metrics.form_quality_score:.0f}/100", 
                           (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                cv2.putText(frame, f"Reps: {rep_count}", 
                           (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                cv2.putText(frame, f"Frame: {frame_count}/{total_frames}", 
                           (20, height - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
                
                if metrics.compensation_detected:
                    cv2.putText(frame, "WARNING: Form issue", 
                               (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            
            # Write frame
            if output_video:
                output_video.write(frame)
            
            # Progress
            if frame_count % 30 == 0:
                progress = (frame_count / total_frames) * 100
                print(f"Progress: {progress:.1f}% ({frame_count}/{total_frames})", end='\r')
        
        cap.release()
        if output_video:
            output_video.release()
        
        print(f"\n\n{'='*60}")
        print("PROCESSING COMPLETE")
        print(f"{'='*60}")
        print(f"Total frames: {frame_count}")
        print(f"Detected frames: {detected_frames} ({detected_frames/frame_count*100:.1f}%)")
        print(f"Total reps detected: {rep_count}")
        
        if all_metrics:
            avg_form = np.mean([m['form_score'] for m in all_metrics])
            print(f"Average form score: {avg_form:.1f}/100")
        
        # Save metrics
        if save_metrics and all_metrics:
            metrics_path = self.output_dir / f"{video_path.stem}_metrics.json"
            summary = {
                'video_name': video_path.name,
                'exercise_type': exercise_type.value,
                'processed_date': datetime.now().isoformat(),
                'video_info': {
                    'fps': fps,
                    'width': width,
                    'height': height,
                    'total_frames': frame_count
                },
                'summary': {
                    'total_reps': rep_count,
                    'detected_frames': detected_frames,
                    'detection_rate': detected_frames / frame_count,
                    'avg_form_score': float(np.mean([m['form_score'] for m in all_metrics])),
                    'min_form_score': float(np.min([m['form_score'] for m in all_metrics])),
                    'max_form_score': float(np.max([m['form_score'] for m in all_metrics]))
                },
                'frame_by_frame': all_metrics
            }
            
            with open(metrics_path, 'w') as f:
                json.dump(summary, f, indent=2)
            
            print(f"Metrics saved: {metrics_path}")
        
        if save_annotated and output_video:
            print(f"Annotated video saved: {output_path}")
        
        print(f"{'='*60}\n")
        
        self.detector.close()
        
        return all_metrics
    
    def process_and_save_to_db(
        self,
        video_path: str,
        user_id: str = "default_user",
        exercise_type: ExerciseType = ExerciseType.SQUAT
    ):
        """Process video and automatically save session to database"""
        from behavioral.session_tracker import SessionTracker
        
        tracker = SessionTracker()
        
        # Start session
        session_id = tracker.start_session(
            user_id=user_id,
            exercise_type=exercise_type.value,
            target_reps=10
        )
        
        print(f"\n📊 Processing video into database (Session ID: {session_id})...")
        
        # Process video
        metrics = self.process_video(
            video_path=video_path,
            exercise_type=exercise_type,
            save_annotated=True,
            save_metrics=True
        )
        
        if metrics:
            # Extract session data
            form_scores = [m['form_score'] for m in metrics]
            reps = metrics[-1]['rep_count'] if metrics else 0
            compensation = any(m['compensation'] for m in metrics)
            
            # End session with data
            tracker.end_session(
                session_id=session_id,
                reps_completed=reps,
                form_scores=form_scores,
                compensation_detected=compensation,
                pain_reported=False,
                notes=f"Processed from video: {Path(video_path).name}"
            )
            
            print(f"\n✅ Session {session_id} saved to database!")
            print(f"   Reps: {reps}")
            print(f"   Avg Form: {np.mean(form_scores):.1f}/100")
            
            return session_id
        
        return None
    
    def batch_process(self, video_dir: str, exercise_type: ExerciseType = ExerciseType.SQUAT):
        """Process all videos in a directory"""
        video_dir = Path(video_dir)
        video_files = list(video_dir.glob("*.mp4")) + list(video_dir.glob("*.avi")) + list(video_dir.glob("*.mov"))
        
        print(f"\nFound {len(video_files)} videos to process\n")
        
        results = []
        for i, video_file in enumerate(video_files, 1):
            print(f"\n[{i}/{len(video_files)}] Processing: {video_file.name}")
            metrics = self.process_video(video_file, exercise_type)
            results.append({
                'file': video_file.name,
                'metrics': metrics
            })
        
        return results


def main():
    """Interactive video processor"""
    print("\n" + "="*60)
    print(" PHIZZY VIDEO PROCESSOR")
    print("="*60 + "\n")
    
    print("Select mode:")
    print("1. Process single video")
    print("2. Batch process directory")
    
    choice = input("\nEnter choice (1 or 2): ")
    
    processor = VideoProcessor()
    
    if choice == "1":
        video_path = input("Enter video file path: ").strip()
        
        print("\nSelect exercise type:")
        for i, ex in enumerate(ExerciseType, 1):
            print(f"{i}. {ex.value}")
        
        ex_choice = int(input("\nEnter exercise number: "))
        exercise = list(ExerciseType)[ex_choice - 1]
        
        processor.process_video(video_path, exercise)
        
    elif choice == "2":
        video_dir = input("Enter directory path: ").strip()
        
        print("\nSelect exercise type:")
        for i, ex in enumerate(ExerciseType, 1):
            print(f"{i}. {ex.value}")
        
        ex_choice = int(input("\nEnter exercise number: "))
        exercise = list(ExerciseType)[ex_choice - 1]
        
        processor.batch_process(video_dir, exercise)
    
    print("\n✅ All done!\n")


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    main()