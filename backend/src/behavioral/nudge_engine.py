"""
Nudge Engine
Generates personalized motivational messages and interventions
"""

import random
from typing import List, Dict, Optional
from datetime import datetime

from phizzy_backend.behavioral.pattern_detector import PatternDetector, DisengagementRisk
from phizzy_backend.behavioral.session_tracker import SessionTracker


class NudgeEngine:
    """Generates personalized behavioral nudges"""

    def __init__(self, tracker: Optional[SessionTracker] = None):
        self.tracker = tracker or SessionTracker()
        self.detector = PatternDetector(tracker=self.tracker)

        # Nudge templates by type
        self.templates = {
            'celebratory': [
                "🎉 Amazing work! You've completed {reps} reps with a {form_score:.0f}/100 form score. Keep this momentum going!",
                "✨ Excellent session! Your consistency is paying off. You're on a {streak}-day streak!",
                "💪 That's {reps} solid reps! Your form is improving - up {improvement:.0f} points from last week.",
                "🌟 Outstanding! You hit {completion_rate:.0%} of your target. Your dedication shows!",
            ],
            'motivational': [
                "You're doing great! Every rep brings you closer to your recovery goals. Ready for the next session?",
                "Remember: consistency beats intensity. Even on tough days, showing up matters most.",
                "Your {streak}-day streak is impressive! Small daily actions create lasting results.",
                "Recovery is a journey, not a race. You're moving in the right direction! 🚶‍♂️",
            ],
            'reengagement': [
                "We noticed it's been {days} days since your last session. Life gets busy - no judgment! Ready to get back on track?",
                "Missing your exercises? That's completely normal. Let's restart with just one simple movement today.",
                "Your previous form score was {last_form:.0f}/100 - impressive! Let's build on that progress.",
                "It's been a few days. How about a quick 5-minute session to ease back in?",
            ],
            'reactivation': [
                "Hey there! It's been {days} days. We miss you! Life happens, and that's okay. Want to restart with something simple?",
                "No pressure, but we're here when you're ready. Even 2-3 reps today would be a great restart.",
                "Remember when you hit {best_score:.0f}/100 form score? That strength is still in you. One step at a time.",
                "Setbacks are part of every journey. You've done this before - let's do it again, together.",
            ],
            'educational': [
                "💡 Did you know? Mild discomfort during exercise is normal, but sharp pain isn't. Listen to your body.",
                "🧠 Fun fact: Your muscles adapt during REST, not during exercise. Recovery days are essential!",
                "📊 Quality > Quantity: 5 reps with perfect form beats 15 reps with poor form every time.",
                "⏰ Consistency tip: Exercising at the same time each day builds automatic habits faster.",
            ],
            'pain_inquiry': [
                "We noticed you reported pain. On a scale of 1-10, how would you rate it? (Sharp pain means stop immediately)",
                "Pain can be tricky. Is it: A) Muscle fatigue (dull ache)  B) Joint discomfort  C) Sharp/sudden pain?",
                "Your safety matters most. If pain persists or worsens, please consult your physiotherapist.",
            ],
            'form_correction': [
                "⚠️ Form tip: Keep your knees aligned with your toes during squats. No inward collapse!",
                "📐 Quick check: Are your shoulders relaxed? Tension creeps up easily during exercises.",
                "👀 Mirror check: Is your back straight? Proper posture prevents compensation patterns.",
                "💡 Pro tip: Slow down your reps. Controlled movements improve form and build strength better.",
            ]
        }
    
    def generate_post_session_nudge(
        self,
        user_id: str,
        session_id: int,
        reps_completed: int,
        form_score: float,
        target_reps: int
    ) -> str:
        """Generate post-session encouragement"""
        metrics = self.tracker.calculate_engagement_metrics(user_id)
        completion_rate = reps_completed / target_reps if target_reps > 0 else 0
        
        # Determine nudge type
        if form_score >= 85 and completion_rate >= 0.8:
            nudge_type = 'celebratory'
        elif form_score >= 70:
            nudge_type = 'motivational'
        else:
            nudge_type = 'form_correction'
        
        template = random.choice(self.templates[nudge_type])
        
        # Fill in variables
        message = template.format(
            reps=reps_completed,
            form_score=form_score,
            streak=metrics.current_streak_days,
            completion_rate=completion_rate,
            improvement=random.uniform(3, 8)  # Placeholder - would use actual data
        )
        
        # Log the nudge
        self.tracker.log_engagement_event(
            user_id=user_id,
            event_type='nudge_sent',
            event_data={
                'nudge_type': nudge_type,
                'session_id': session_id,
                'message': message
            }
        )
        
        return message
    
    def generate_reactivation_nudge(
        self,
        user_id: str
    ) -> str:
        """Generate reactivation message for inactive users"""
        metrics = self.tracker.calculate_engagement_metrics(user_id)
        sessions = self.tracker.get_user_sessions(user_id, limit=10)
        
        days_inactive = metrics.days_since_last_session
        best_score = max([s.avg_form_score for s in sessions if s.avg_form_score > 0], default=0)
        
        if days_inactive >= 14:
            nudge_type = 'reactivation'
        elif days_inactive >= 7:
            nudge_type = 'reengagement'
        else:
            nudge_type = 'motivational'
        
        template = random.choice(self.templates[nudge_type])
        message = template.format(
            days=days_inactive,
            last_form=metrics.avg_form_score,
            best_score=best_score
        )
        
        self.tracker.log_engagement_event(
            user_id=user_id,
            event_type='reactivation_nudge',
            event_data={
                'days_inactive': days_inactive,
                'message': message
            }
        )
        
        return message
    
    def generate_educational_nudge(self, topic: str = None) -> str:
        """Generate educational content"""
        if topic and topic in self.templates:
            return random.choice(self.templates[topic])
        return random.choice(self.templates['educational'])
    
    def generate_adaptive_nudge(
        self,
        user_id: str = "default_user"
    ) -> Dict:
        """
        Generate adaptive nudge based on current user state
        
        Returns comprehensive nudge with type, message, and actions
        """
        risk = self.detector.predict_disengagement_risk(user_id)
        plan = self.detector.generate_intervention_plan(risk, user_id)
        metrics = self.tracker.calculate_engagement_metrics(user_id)
        
        # Select appropriate message
        if risk.risk_level in ['critical', 'high']:
            message = self.generate_reactivation_nudge(user_id)
        elif metrics.days_since_last_session == 0:
            # Just completed session
            sessions = self.tracker.get_user_sessions(user_id, limit=1)
            if sessions:
                s = sessions[0]
                message = self.generate_post_session_nudge(
                    user_id, s.session_id, s.reps_completed,
                    s.avg_form_score, s.target_reps
                )
            else:
                # 'motivational' templates include a {streak} placeholder -
                # always format, even though most of these templates don't
                # use it (str.format ignores unused kwargs).
                message = random.choice(self.templates['motivational']).format(
                    streak=metrics.current_streak_days
                )
        else:
            message = random.choice(self.templates['motivational']).format(
                streak=metrics.current_streak_days
            )
        
        return {
            'message': message,
            'nudge_type': plan['nudge_type'],
            'urgency': risk.risk_level,
            'recommended_actions': risk.recommended_actions[:3],
            'show_progress': risk.risk_level == 'low',
            'offer_help': risk.risk_level in ['high', 'critical'],
            'timestamp': datetime.now().isoformat()
        }


# Testing
if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    print("\n" + "="*60)
    print(" NUDGE ENGINE TEST")
    print("="*60 + "\n")
    
    engine = NudgeEngine()
    
    # Test different nudge types
    print("1. Post-Session Nudge (High Performance):")
    print("-" * 60)
    nudge = engine.generate_post_session_nudge(
        user_id="test_user",
        session_id=1,
        reps_completed=10,
        form_score=92,
        target_reps=10
    )
    print(nudge)
    
    print("\n2. Reactivation Nudge:")
    print("-" * 60)
    nudge = engine.generate_reactivation_nudge("test_user")
    print(nudge)
    
    print("\n3. Educational Nudge:")
    print("-" * 60)
    nudge = engine.generate_educational_nudge()
    print(nudge)
    
    print("\n4. Adaptive Nudge (Full Context):")
    print("-" * 60)
    adaptive = engine.generate_adaptive_nudge("test_user")
    print(f"Message: {adaptive['message']}")
    print(f"Type: {adaptive['nudge_type']}")
    print(f"Urgency: {adaptive['urgency']}")
    print(f"Actions: {', '.join(adaptive['recommended_actions'][:2])}")
    
    print("\n✅ All nudges generated!\n")