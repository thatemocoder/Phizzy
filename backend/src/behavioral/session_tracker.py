"""
Session Tracking System
Tracks user exercise sessions, patterns, and engagement metrics
"""

import numpy as np
import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path
import json


@dataclass
class ExerciseSession:
    """Single exercise session record"""
    session_id: Optional[int] = None
    user_id: str = "default_user"
    exercise_type: str = "squat"
    start_time: datetime = None
    end_time: datetime = None
    duration_seconds: float = 0.0
    reps_completed: int = 0
    target_reps: int = 10
    avg_form_score: float = 0.0
    min_form_score: float = 0.0
    max_form_score: float = 0.0
    compensation_detected: bool = False
    pain_reported: bool = False
    notes: str = ""
    
    def __post_init__(self):
        if self.start_time is None:
            self.start_time = datetime.now()


@dataclass
class EngagementMetrics:
    """User engagement metrics"""
    user_id: str
    total_sessions: int
    total_reps: int
    current_streak_days: int
    longest_streak_days: int
    avg_form_score: float
    last_session_date: datetime
    days_since_last_session: int
    adherence_rate: float  # 0-1
    engagement_score: float  # 0-100


class SessionTracker:
    """Tracks and analyzes user exercise sessions"""
    
    def __init__(self, db_path: str = "../../data/phizzy.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """Initialize SQLite database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Sessions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                exercise_type TEXT NOT NULL,
                start_time TIMESTAMP NOT NULL,
                end_time TIMESTAMP,
                duration_seconds REAL,
                reps_completed INTEGER,
                target_reps INTEGER,
                avg_form_score REAL,
                min_form_score REAL,
                max_form_score REAL,
                compensation_detected BOOLEAN,
                pain_reported BOOLEAN,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # User profiles table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                name TEXT,
                age INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_active TIMESTAMP
            )
        ''')
        
        # Engagement events table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS engagement_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_data TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def start_session(
        self,
        user_id: str = "default_user",
        exercise_type: str = "squat",
        target_reps: int = 10
    ) -> int:
        """Start a new exercise session"""
        session = ExerciseSession(
            user_id=user_id,
            exercise_type=exercise_type,
            start_time=datetime.now(),
            target_reps=target_reps
        )
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO sessions (
                user_id, exercise_type, start_time, target_reps
            ) VALUES (?, ?, ?, ?)
        ''', (session.user_id, session.exercise_type, session.start_time, session.target_reps))
        
        session_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        print(f"✅ Session {session_id} started: {exercise_type}")
        return session_id
    
    def end_session(
        self,
        session_id: int,
        reps_completed: int,
        form_scores: List[float],
        compensation_detected: bool = False,
        pain_reported: bool = False,
        notes: str = ""
    ):
        """End an exercise session and save metrics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Get session start time
        cursor.execute('SELECT start_time FROM sessions WHERE session_id = ?', (session_id,))
        result = cursor.fetchone()
        
        if not result:
            print(f"❌ Session {session_id} not found")
            conn.close()
            return
        
        start_time = datetime.fromisoformat(result[0])
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        avg_form = np.mean(form_scores) if form_scores else 0.0
        min_form = min(form_scores) if form_scores else 0.0
        max_form = max(form_scores) if form_scores else 0.0
        
        cursor.execute('''
            UPDATE sessions SET
                end_time = ?,
                duration_seconds = ?,
                reps_completed = ?,
                avg_form_score = ?,
                min_form_score = ?,
                max_form_score = ?,
                compensation_detected = ?,
                pain_reported = ?,
                notes = ?
            WHERE session_id = ?
        ''', (end_time, duration, reps_completed, avg_form, min_form, max_form,
              compensation_detected, pain_reported, notes, session_id))
        
        conn.commit()
        conn.close()
        
        print(f"✅ Session {session_id} completed: {reps_completed} reps, {avg_form:.1f} form score")
    
    def get_user_sessions(
        self,
        user_id: str = "default_user",
        limit: int = 10
    ) -> List[ExerciseSession]:
        """Get recent sessions for a user"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM sessions
            WHERE user_id = ?
            ORDER BY start_time DESC
            LIMIT ?
        ''', (user_id, limit))
        
        rows = cursor.fetchall()
        conn.close()
        
        sessions = []
        for row in rows:
            session = ExerciseSession(
                session_id=row[0],
                user_id=row[1],
                exercise_type=row[2],
                start_time=datetime.fromisoformat(row[3]) if row[3] else None,
                end_time=datetime.fromisoformat(row[4]) if row[4] else None,
                duration_seconds=row[5] or 0.0,
                reps_completed=row[6] or 0,
                target_reps=row[7] or 10,
                avg_form_score=row[8] or 0.0,
                min_form_score=row[9] or 0.0,
                max_form_score=row[10] or 0.0,
                compensation_detected=bool(row[11]),
                pain_reported=bool(row[12]),
                notes=row[13] or ""
            )
            sessions.append(session)
        
        return sessions
    
    def calculate_engagement_metrics(
        self,
        user_id: str = "default_user"
    ) -> EngagementMetrics:
        """Calculate comprehensive engagement metrics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Total sessions
        cursor.execute('SELECT COUNT(*) FROM sessions WHERE user_id = ?', (user_id,))
        total_sessions = cursor.fetchone()[0]
        
        # Total reps
        cursor.execute('SELECT SUM(reps_completed) FROM sessions WHERE user_id = ?', (user_id,))
        total_reps = cursor.fetchone()[0] or 0
        
        # Average form score
        cursor.execute('SELECT AVG(avg_form_score) FROM sessions WHERE user_id = ? AND avg_form_score > 0', (user_id,))
        avg_form = cursor.fetchone()[0] or 0.0
        
        # Last session date
        cursor.execute('''
            SELECT start_time FROM sessions 
            WHERE user_id = ? 
            ORDER BY start_time DESC LIMIT 1
        ''', (user_id,))
        
        result = cursor.fetchone()
        if result:
            last_session_date = datetime.fromisoformat(result[0])
            days_since_last = (datetime.now() - last_session_date).days
        else:
            last_session_date = None
            days_since_last = 999
        
        # Calculate streaks
        current_streak, longest_streak = self._calculate_streaks(cursor, user_id)
        
        # Adherence rate (sessions per week over last 30 days)
        cursor.execute('''
            SELECT COUNT(*) FROM sessions 
            WHERE user_id = ? 
            AND start_time >= datetime('now', '-30 days')
        ''', (user_id,))
        sessions_last_30 = cursor.fetchone()[0]
        adherence_rate = min(sessions_last_30 / (30 / 7 * 3), 1.0)  # Target: 3 sessions/week
        
        conn.close()
        
        # Calculate engagement score (0-100)
        engagement_score = self._calculate_engagement_score(
            current_streak, adherence_rate, days_since_last, avg_form
        )
        
        return EngagementMetrics(
            user_id=user_id,
            total_sessions=total_sessions,
            total_reps=total_reps,
            current_streak_days=current_streak,
            longest_streak_days=longest_streak,
            avg_form_score=avg_form,
            last_session_date=last_session_date,
            days_since_last_session=days_since_last,
            adherence_rate=adherence_rate,
            engagement_score=engagement_score
        )
    
    def _calculate_streaks(self, cursor, user_id: str) -> Tuple[int, int]:
        """Calculate current and longest streaks"""
        cursor.execute('''
            SELECT DATE(start_time) as session_date 
            FROM sessions 
            WHERE user_id = ? 
            ORDER BY start_time DESC
        ''', (user_id,))
        
        dates = [datetime.fromisoformat(row[0]) for row in cursor.fetchall()]
        
        if not dates:
            return 0, 0
        
        # Current streak
        current_streak = 1
        for i in range(len(dates) - 1):
            diff = (dates[i] - dates[i + 1]).days
            if diff <= 1:
                current_streak += 1
            else:
                break
        
        # Longest streak
        longest_streak = 1
        temp_streak = 1
        for i in range(len(dates) - 1):
            diff = (dates[i] - dates[i + 1]).days
            if diff <= 1:
                temp_streak += 1
                longest_streak = max(longest_streak, temp_streak)
            else:
                temp_streak = 1
        
        return current_streak, longest_streak
    
    def _calculate_engagement_score(
        self,
        current_streak: int,
        adherence_rate: float,
        days_since_last: int,
        avg_form: float
    ) -> float:
        """Calculate overall engagement score (0-100)"""
        score = 0.0
        
        # Streak contribution (0-30 points)
        score += min(current_streak * 3, 30)
        
        # Adherence contribution (0-40 points)
        score += adherence_rate * 40
        
        # Recency contribution (0-20 points)
        if days_since_last == 0:
            score += 20
        elif days_since_last <= 2:
            score += 15
        elif days_since_last <= 7:
            score += 10
        elif days_since_last <= 14:
            score += 5
        
        # Form quality contribution (0-10 points)
        score += (avg_form / 100) * 10
        
        return min(score, 100.0)
    
    def get_skip_pattern(
        self,
        user_id: str = "default_user",
        days: int = 30
    ) -> Dict:
        """Detect session skip patterns"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT DATE(start_time) as session_date 
            FROM sessions 
            WHERE user_id = ? 
            AND start_time >= datetime('now', '-' || ? || ' days')
            ORDER BY start_time ASC
        ''', (user_id, days))
        
        dates = [datetime.fromisoformat(row[0]) for row in cursor.fetchall()]
        conn.close()
        
        if len(dates) < 2:
            return {
                'pattern': 'insufficient_data',
                'avg_gap_days': 0,
                'max_gap_days': 0,
                'skip_count': 0
            }
        
        gaps = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]
        
        return {
            'pattern': 'consistent' if max(gaps) <= 3 else 'irregular',
            'avg_gap_days': np.mean(gaps),
            'max_gap_days': max(gaps),
            'skip_count': sum(1 for g in gaps if g > 2),
            'total_sessions': len(dates)
        }
    
    def log_engagement_event(
        self,
        user_id: str,
        event_type: str,
        event_data: Dict = None
    ):
        """Log engagement events (nudge sent, pain reported, etc.)"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO engagement_events (user_id, event_type, event_data)
            VALUES (?, ?, ?)
        ''', (user_id, event_type, json.dumps(event_data or {})))
        
        conn.commit()
        conn.close()
    
    def export_user_data(self, user_id: str = "default_user") -> Dict:
        """Export all user data for reporting"""
        sessions = self.get_user_sessions(user_id, limit=1000)
        metrics = self.calculate_engagement_metrics(user_id)
        skip_pattern = self.get_skip_pattern(user_id)
        
        return {
            'user_id': user_id,
            'metrics': asdict(metrics),
            'skip_pattern': skip_pattern,
            'recent_sessions': [asdict(s) for s in sessions[:10]],
            'export_date': datetime.now().isoformat()
        }


# Testing
if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    import numpy as np

    tracker = SessionTracker()
    
    print("\n" + "="*60)
    print(" SESSION TRACKER TEST")
    print("="*60 + "\n")
    
    # Simulate some sessions
    print("Creating test sessions...\n")
    
    for i in range(5):
        session_id = tracker.start_session(
            user_id="test_user",
            exercise_type="squat",
            target_reps=10
        )
        
        # Simulate metrics
        import time
        time.sleep(1)
        
        reps = np.random.randint(7, 12)
        form_scores = [np.random.uniform(70, 95) for _ in range(reps)]
        
        tracker.end_session(
            session_id=session_id,
            reps_completed=reps,
            form_scores=form_scores,
            compensation_detected=np.random.random() > 0.7
        )
        
        print()
    
    # Get metrics
    print("\n" + "="*60)
    print(" USER ENGAGEMENT METRICS")
    print("="*60 + "\n")
    
    metrics = tracker.calculate_engagement_metrics("test_user")
    print(f"Total Sessions: {metrics.total_sessions}")
    print(f"Total Reps: {metrics.total_reps}")
    print(f"Current Streak: {metrics.current_streak_days} days")
    print(f"Avg Form Score: {metrics.avg_form_score:.1f}/100")
    print(f"Adherence Rate: {metrics.adherence_rate:.1%}")
    print(f"Engagement Score: {metrics.engagement_score:.1f}/100")
    
    # Skip pattern
    print("\n" + "="*60)
    print(" SKIP PATTERN ANALYSIS")
    print("="*60 + "\n")
    
    pattern = tracker.get_skip_pattern("test_user")
    print(f"Pattern: {pattern['pattern']}")
    print(f"Avg Gap: {pattern['avg_gap_days']:.1f} days")
    print(f"Max Gap: {pattern['max_gap_days']} days")
    print(f"Skip Count: {pattern['skip_count']}")
    
    print("\n✅ All tests complete!\n")