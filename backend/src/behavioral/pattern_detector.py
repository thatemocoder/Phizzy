"""
Pattern Detection System
Detects behavioral patterns and predicts disengagement risk
"""

import numpy as np
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass

from phizzy_backend.behavioral.session_tracker import SessionTracker, ExerciseSession


@dataclass
class DisengagementRisk:
    """Disengagement risk assessment"""
    risk_level: str  # 'low', 'medium', 'high', 'critical'
    risk_score: float  # 0-100
    contributing_factors: List[str]
    recommended_actions: List[str]
    confidence: float  # 0-1


class PatternDetector:
    """Detects behavioral patterns and predicts disengagement"""
    
    def __init__(self, tracker: Optional[SessionTracker] = None):
        self.tracker = tracker or SessionTracker()

        # Thresholds
        self.HIGH_RISK_DAYS = 7
        self.MEDIUM_RISK_DAYS = 4
        self.LOW_FORM_THRESHOLD = 60
        self.HIGH_PAIN_FREQUENCY = 0.3
    
    def detect_declining_form(
        self,
        sessions: List[ExerciseSession],
        window: int = 5
    ) -> Tuple[bool, float]:
        """
        Detect if form quality is declining
        
        Returns:
            (is_declining, trend_slope)
        """
        if len(sessions) < window:
            return False, 0.0
        
        recent = sessions[:window]
        form_scores = [s.avg_form_score for s in recent if s.avg_form_score > 0]
        
        if len(form_scores) < 3:
            return False, 0.0
        
        # Simple linear regression
        x = np.arange(len(form_scores))
        coeffs = np.polyfit(x, form_scores, 1)
        slope = coeffs[0]
        
        # Negative slope indicates decline
        is_declining = slope < -2.0  # Declining more than 2 points per session
        
        return is_declining, float(slope)
    
    def detect_decreasing_reps(
        self,
        sessions: List[ExerciseSession],
        window: int = 5
    ) -> Tuple[bool, float]:
        """Detect if rep completion is decreasing"""
        if len(sessions) < window:
            return False, 0.0
        
        recent = sessions[:window]
        completion_rates = [
            s.reps_completed / s.target_reps 
            for s in recent 
            if s.target_reps > 0
        ]
        
        if len(completion_rates) < 3:
            return False, 0.0
        
        x = np.arange(len(completion_rates))
        coeffs = np.polyfit(x, completion_rates, 1)
        slope = coeffs[0]
        
        is_decreasing = slope < -0.1  # Declining more than 10% per session
        
        return is_decreasing, float(slope)
    
    def detect_pain_pattern(
        self,
        sessions: List[ExerciseSession],
        window: int = 10
    ) -> Dict:
        """Detect pain reporting patterns"""
        if len(sessions) < 2:
            return {
                'has_pattern': False,
                'pain_frequency': 0.0,
                'consecutive_pain': 0,
                'needs_attention': False  # ADD THIS LINE
            }
    
        recent = sessions[:window]
        pain_reports = [s.pain_reported for s in recent]
    
        pain_frequency = sum(pain_reports) / len(pain_reports)
    
        # Check consecutive pain reports
        consecutive = 0
        for reported in pain_reports:
            if reported:
                consecutive += 1
            else:
                break
    
        needs_attention = consecutive >= 3 or pain_frequency > 0.5  # Calculate this first
    
        return {
            'has_pattern': pain_frequency > self.HIGH_PAIN_FREQUENCY,
            'pain_frequency': pain_frequency,
            'consecutive_pain': consecutive,
            'needs_attention': needs_attention  # Now it's defined
        }
    
    def detect_time_drift(
        self,
        sessions: List[ExerciseSession],
        window: int = 10
    ) -> Dict:
        """Detect if exercise time is drifting (consistency issue)"""
        if len(sessions) < window:
            return {
                'has_drift': False,
                'time_variance': 0.0
            }
        
        recent = sessions[:window]
        times_of_day = []
        
        for s in recent:
            if s.start_time:
                hour = s.start_time.hour + s.start_time.minute / 60.0
                times_of_day.append(hour)
        
        if len(times_of_day) < 3:
            return {
                'has_drift': False,
                'time_variance': 0.0
            }
        
        variance = np.var(times_of_day)
        
        return {
            'has_drift': variance > 16.0,  # More than 4 hours std dev
            'time_variance': float(variance),
            'avg_time': float(np.mean(times_of_day))
        }
    
    def predict_disengagement_risk(
        self,
        user_id: str = "default_user"
    ) -> DisengagementRisk:
        """
        Comprehensive disengagement risk prediction
        
        Analyzes multiple behavioral signals:
        - Session frequency
        - Form quality trends
        - Rep completion trends
        - Pain patterns
        - Time consistency
        """
        sessions = self.tracker.get_user_sessions(user_id, limit=20)
        metrics = self.tracker.calculate_engagement_metrics(user_id)
        skip_pattern = self.tracker.get_skip_pattern(user_id)
        
        risk_score = 0.0
        factors = []
        actions = []
        
        # 1. Days since last session (0-30 points)
        days_inactive = metrics.days_since_last_session
        
        if days_inactive >= self.HIGH_RISK_DAYS:
            risk_score += 30
            factors.append(f"Inactive for {days_inactive} days")
            actions.append("Send reactivation message")
            actions.append("Offer simplified exercise routine")
        elif days_inactive >= self.MEDIUM_RISK_DAYS:
            risk_score += 20
            factors.append(f"No activity for {days_inactive} days")
            actions.append("Send gentle reminder")
        elif days_inactive >= 2:
            risk_score += 10
            factors.append("Momentum slowing")
        
        # 2. Declining form (0-20 points)
        form_declining, form_slope = self.detect_declining_form(sessions)
        if form_declining:
            risk_score += 20
            factors.append(f"Form quality declining ({form_slope:.1f} pts/session)")
            actions.append("Send form correction tips")
            actions.append("Educational nudge: proper form importance")
        
        # 3. Decreasing reps (0-15 points)
        reps_declining, rep_slope = self.detect_decreasing_reps(sessions)
        if reps_declining:
            risk_score += 15
            factors.append(f"Rep completion declining ({rep_slope:.1%}/session)")
            actions.append("Adjust target reps downward")
            actions.append("Motivational message about consistency")
        
        # 4. Pain patterns (0-20 points)
        pain_analysis = self.detect_pain_pattern(sessions)
        if pain_analysis['needs_attention']:
            risk_score += 20
            factors.append(f"Pain reported in {pain_analysis['pain_frequency']:.0%} of sessions")
            actions.append("Recommend consulting physiotherapist")
            actions.append("Educational nudge: pain vs. discomfort")
        elif pain_analysis['has_pattern']:
            risk_score += 10
            factors.append("Recurring pain reports")
        
        # 5. Skip pattern (0-10 points)
        if skip_pattern['pattern'] == 'irregular':
            risk_score += 10
            factors.append(f"Irregular schedule (max gap: {skip_pattern['max_gap_days']} days)")
            actions.append("Suggest consistent schedule")
        
        # 6. Time drift (0-5 points)
        time_analysis = self.detect_time_drift(sessions)
        if time_analysis['has_drift']:
            risk_score += 5
            factors.append("Inconsistent exercise timing")
        
        # 7. Low engagement score (0-10 points)
        if metrics.engagement_score < 30:
            risk_score += 10
            factors.append(f"Low overall engagement ({metrics.engagement_score:.0f}/100)")
            actions.append("Consider support network activation")
        
        # Determine risk level
        if risk_score >= 70:
            risk_level = 'critical'
            actions.insert(0, "URGENT: Contact support network")
            actions.insert(1, "Consider clinician notification")
        elif risk_score >= 50:
            risk_level = 'high'
        elif risk_score >= 30:
            risk_level = 'medium'
        else:
            risk_level = 'low'
        
        # Calculate confidence based on data availability
        confidence = min(len(sessions) / 10.0, 1.0)
        
        return DisengagementRisk(
            risk_level=risk_level,
            risk_score=risk_score,
            contributing_factors=factors if factors else ["No concerning patterns detected"],
            recommended_actions=actions if actions else ["Continue current routine"],
            confidence=confidence
        )
    
    def generate_intervention_plan(
        self,
        risk: DisengagementRisk,
        user_id: str = "default_user"
    ) -> Dict:
        """Generate personalized intervention plan based on risk"""
        metrics = self.tracker.calculate_engagement_metrics(user_id)
        
        plan = {
            'urgency': risk.risk_level,
            'risk_score': risk.risk_score,
            'immediate_actions': [],
            'short_term_goals': [],
            'long_term_strategies': [],
            'nudge_type': 'motivational'
        }
        
        if risk.risk_level == 'critical':
            plan['immediate_actions'] = [
                "Send empathetic reactivation message within 24h",
                "Activate support network (if opted in)",
                "Offer to restart with single simple exercise",
                "Check-in call/message from care team"
            ]
            plan['nudge_type'] = 'reactivation'
            
        elif risk.risk_level == 'high':
            plan['immediate_actions'] = [
                "Send encouraging message today",
                "Offer modified exercise routine",
                "Educational content on maintaining progress"
            ]
            plan['nudge_type'] = 'reengagement'
            
        elif risk.risk_level == 'medium':
            plan['immediate_actions'] = [
                "Send gentle reminder",
                "Share progress visualization",
                "Celebrate recent achievements"
            ]
            plan['nudge_type'] = 'motivational'
        
        else:  # low risk
            plan['immediate_actions'] = [
                "Continue positive reinforcement",
                "Introduce variety in exercises"
            ]
            plan['nudge_type'] = 'celebratory'
        
        # Add goals
        plan['short_term_goals'] = [
            f"Complete {3 - metrics.current_streak_days} more sessions this week",
            f"Maintain form score above {max(70, metrics.avg_form_score - 5)}"
        ]
        
        plan['long_term_strategies'] = [
            "Build 30-day consistency streak",
            "Gradual rep increase as form improves",
            "Establish fixed exercise schedule"
        ]
        
        return plan


# Testing
if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    print("\n" + "="*60)
    print(" PATTERN DETECTOR TEST")
    print("="*60 + "\n")
    
    detector = PatternDetector()
    
    # Analyze risk
    risk = detector.predict_disengagement_risk("test_user")
    
    print(f"Risk Level: {risk.risk_level.upper()}")
    print(f"Risk Score: {risk.risk_score:.1f}/100")
    print(f"Confidence: {risk.confidence:.1%}")
    
    print("\n" + "-"*60)
    print("Contributing Factors:")
    for factor in risk.contributing_factors:
        print(f"  • {factor}")
    
    print("\n" + "-"*60)
    print("Recommended Actions:")
    for action in risk.recommended_actions:
        print(f"  → {action}")
    
    # Generate intervention plan
    print("\n" + "="*60)
    print(" INTERVENTION PLAN")
    print("="*60 + "\n")
    
    plan = detector.generate_intervention_plan(risk, "test_user")
    
    print(f"Urgency: {plan['urgency'].upper()}")
    print(f"Nudge Type: {plan['nudge_type']}")
    
    print("\nImmediate Actions:")
    for action in plan['immediate_actions']:
        print(f"  1. {action}")
    
    print("\nShort-term Goals:")
    for goal in plan['short_term_goals']:
        print(f"  • {goal}")
    
    print("\n✅ Analysis complete!\n")