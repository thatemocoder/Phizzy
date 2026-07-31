"""
Batch Video Importer
Import multiple videos from nested folders into Phizzy database
"""

import sys
from pathlib import Path
import argparse

from phizzy_backend.utils.video_processor import VideoProcessor
from phizzy_backend.vision.biomechanics import ExerciseType
from phizzy_backend.behavioral.session_tracker import SessionTracker
from phizzy_backend.behavioral.pattern_detector import PatternDetector


def import_videos_recursive(video_dir: str, user_id: str = "default_user"):
    """Import all videos from directory and subdirectories"""
    video_dir = Path(video_dir)
    
    if not video_dir.exists():
        print(f"❌ Directory not found: {video_dir}")
        return
    
    # Find all videos recursively
    video_files = []
    for ext in ['*.mp4', '*.avi', '*.mov', '*.MP4', '*.AVI', '*.MOV']:
        video_files.extend(video_dir.rglob(ext))
    
    if not video_files:
        print(f"❌ No videos found in {video_dir} or subdirectories")
        return
    
    print("\n" + "="*70)
    print(f" BATCH VIDEO IMPORTER - Found {len(video_files)} videos")
    print("="*70 + "\n")
    
    # Group by folder
    videos_by_folder = {}
    for video_file in video_files:
        folder_name = video_file.parent.name
        if folder_name not in videos_by_folder:
            videos_by_folder[folder_name] = []
        videos_by_folder[folder_name].append(video_file)
    
    print("Videos found in folders:")
    for folder, videos in videos_by_folder.items():
        print(f"  📁 {folder}: {len(videos)} videos")
    
    print("\n" + "-"*70)
    
    # Exercise type mapping
    print("\nExercise type detection:")
    print("1. Auto-detect from folder/filename (squat, knee, shoulder, etc.)")
    print("2. Manually map each folder to exercise type")
    print("3. Use same exercise type for all videos")
    
    choice = input("\nSelect option (1-3): ")
    
    folder_exercise_map = {}
    
    if choice == "2":
        # Manual mapping per folder
        print("\nMap each folder to exercise type:")
        for folder in sorted(videos_by_folder.keys()):
            print(f"\nFolder: {folder}")
            print("Exercise types:")
            for i, ex in enumerate(ExerciseType, 1):
                print(f"  {i}. {ex.value}")
            
            ex_choice = int(input(f"Select exercise for '{folder}' (1-{len(list(ExerciseType))}): "))
            folder_exercise_map[folder] = list(ExerciseType)[ex_choice - 1]
    
    elif choice == "3":
        # Same exercise for all
        print("\nSelect exercise type for ALL videos:")
        for i, ex in enumerate(ExerciseType, 1):
            print(f"{i}. {ex.value}")
        
        ex_choice = int(input("\nEnter number: "))
        default_exercise = list(ExerciseType)[ex_choice - 1]
        for folder in videos_by_folder.keys():
            folder_exercise_map[folder] = default_exercise
    
    # Process each video
    processor = VideoProcessor()
    imported_sessions = []
    
    total = len(video_files)
    current = 0
    
    for folder, videos in videos_by_folder.items():
        print(f"\n{'='*70}")
        print(f"Processing folder: {folder}")
        print("="*70)
        
        for video_file in videos:
            current += 1
            print(f"\n[{current}/{total}] {video_file.name}")
            
            # Determine exercise type
            if choice == "1":
                # Auto-detect
                detected_type = detect_exercise_type_from_path(video_file)
            else:
                detected_type = folder_exercise_map[folder]
            
            print(f"Exercise type: {detected_type.value}")
            
            # Process and save
            try:
                session_id = processor.process_and_save_to_db(
                    video_path=str(video_file),
                    user_id=user_id,
                    exercise_type=detected_type
                )
                
                if session_id:
                    imported_sessions.append(session_id)
            except Exception as e:
                print(f"❌ Error processing {video_file.name}: {e}")
                continue
    
    # Summary
    print("\n" + "="*70)
    print(" IMPORT COMPLETE")
    print("="*70)
    print(f"✅ Successfully imported {len(imported_sessions)} videos")
    print(f"📊 Sessions created: {imported_sessions}")
    
    # Show analytics
    print("\n" + "="*70)
    print(" USER ANALYTICS")
    print("="*70 + "\n")
    
    tracker = SessionTracker()
    metrics = tracker.calculate_engagement_metrics(user_id)
    
    print(f"Total Sessions: {metrics.total_sessions}")
    print(f"Total Reps: {metrics.total_reps}")
    print(f"Average Form Score: {metrics.avg_form_score:.1f}/100")
    print(f"Current Streak: {metrics.current_streak_days} days")
    print(f"Engagement Score: {metrics.engagement_score:.1f}/100")
    
    # Risk assessment
    detector = PatternDetector()
    risk = detector.predict_disengagement_risk(user_id)
    
    print(f"\nDisengagement Risk: {risk.risk_level.upper()} ({risk.risk_score:.0f}/100)")
    
    print("\n✅ All done! Run the dashboard to view results:")
    print("   cd src\\ui")
    print("   streamlit run streamlit_app.py")


def detect_exercise_type_from_path(filepath: Path) -> ExerciseType:
    """Auto-detect exercise type from folder name or filename"""
    search_text = f"{filepath.parent.name} {filepath.name}".lower()
    
    # Check folder names Ex1-Ex6 (if you know what each is)
    if 'ex1' in search_text:
        return ExerciseType.SQUAT  # Adjust these based on your actual exercises
    elif 'ex2' in search_text:
        return ExerciseType.KNEE_EXTENSION
    elif 'ex3' in search_text:
        return ExerciseType.SHOULDER_ABDUCTION
    elif 'ex4' in search_text:
        return ExerciseType.LEG_RAISE
    elif 'ex5' in search_text:
        return ExerciseType.HIP_FLEXION
    elif 'ex6' in search_text:
        return ExerciseType.SQUAT
    
    # Check keywords
    elif 'squat' in search_text:
        return ExerciseType.SQUAT
    elif 'knee' in search_text or 'extension' in search_text:
        return ExerciseType.KNEE_EXTENSION
    elif 'shoulder' in search_text or 'abduction' in search_text:
        return ExerciseType.SHOULDER_ABDUCTION
    elif 'leg' in search_text and 'raise' in search_text:
        return ExerciseType.LEG_RAISE
    elif 'hip' in search_text:
        return ExerciseType.HIP_FLEXION
    else:
        # Default
        return ExerciseType.SQUAT


def main():
    parser = argparse.ArgumentParser(description='Import videos into Phizzy database')
    parser.add_argument('video_dir', help='Directory containing videos (will search subdirectories)')
    parser.add_argument('--user', default='default_user', help='User ID')
    
    args = parser.parse_args()
    
    import_videos_recursive(args.video_dir, args.user)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        main()
    else:
        # Interactive mode
        print("\n" + "="*70)
        print(" PHIZZY BATCH VIDEO IMPORTER")
        print("="*70 + "\n")
        
        video_dir = input("Enter directory path with videos: ").strip()
        video_dir = video_dir.strip('"')  # Remove quotes if user pasted path with quotes
        
        user_id = input("Enter user ID (or press Enter for 'default_user'): ").strip()
        
        if not user_id:
            user_id = "default_user"
        
        import_videos_recursive(video_dir, user_id)