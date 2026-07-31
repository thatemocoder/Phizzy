"""
Report Generator
Generate PDF reports for clinicians and patients
"""

from pathlib import Path
from datetime import datetime, timedelta
import json
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np

from phizzy_backend.behavioral.session_tracker import SessionTracker
from phizzy_backend.behavioral.pattern_detector import PatternDetector


class ReportGenerator:
    """Generate comprehensive rehabilitation reports"""
    
    def __init__(self):
        self.tracker = SessionTracker()
        self.detector = PatternDetector()
        self.output_dir = Path("../../data/reports")
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate_patient_report(
        self,
        user_id: str = "default_user",
        days: int = 30
    ):
        """Generate patient progress report"""
        print(f"\n📄 Generating patient report for {user_id}...")
        
        # Get data
        sessions = self.tracker.get_user_sessions(user_id, limit=100)
        metrics = self.tracker.calculate_engagement_metrics(user_id)
        risk = self.detector.predict_disengagement_risk(user_id)
        
        # Create PDF
        filename = self.output_dir / f"patient_report_{user_id}_{datetime.now().strftime('%Y%m%d')}.pdf"
        
        with PdfPages(filename) as pdf:
            # Page 1: Overview
            fig, axes = plt.subplots(2, 2, figsize=(11, 8.5))
            fig.suptitle(f'Rehabilitation Progress Report - {user_id}', fontsize=16, fontweight='bold')
            
            # Summary metrics
            ax = axes[0, 0]
            ax.axis('off')
            summary_text = f"""
            Report Date: {datetime.now().strftime('%B %d, %Y')}
            Report Period: Last {days} days
            
            KEY METRICS:
            • Total Sessions: {metrics.total_sessions}
            • Total Reps: {metrics.total_reps}
            • Current Streak: {metrics.current_streak_days} days
            • Longest Streak: {metrics.longest_streak_days} days
            • Average Form Score: {metrics.avg_form_score:.1f}/100
            • Adherence Rate: {metrics.adherence_rate:.1%}
            • Engagement Score: {metrics.engagement_score:.1f}/100
            
            RISK ASSESSMENT:
            • Risk Level: {risk.risk_level.upper()}
            • Risk Score: {risk.risk_score:.0f}/100
            • Days Since Last Session: {metrics.days_since_last_session}
            """
            ax.text(0.1, 0.9, summary_text, transform=ax.transAxes, 
                   fontsize=10, verticalalignment='top', family='monospace')
            
            # Form score trend
            ax = axes[0, 1]
            recent_sessions = sessions[:30]
            if recent_sessions:
                form_scores = [s.avg_form_score for s in reversed(recent_sessions) if s.avg_form_score > 0]
                ax.plot(form_scores, marker='o', linewidth=2, markersize=4)
                ax.axhline(y=70, color='orange', linestyle='--', label='Target: 70')
                ax.set_title('Form Score Trend', fontweight='bold')
                ax.set_xlabel('Session Number')
                ax.set_ylabel('Form Score')
                ax.legend()
                ax.grid(True, alpha=0.3)
            
            # Rep completion
            ax = axes[1, 0]
            if recent_sessions:
                reps = [s.reps_completed for s in reversed(recent_sessions)]
                targets = [s.target_reps for s in reversed(recent_sessions)]
                x = range(len(reps))
                ax.bar(x, reps, label='Completed', alpha=0.7)
                ax.plot(x, targets, 'r--', label='Target', linewidth=2)
                ax.set_title('Rep Completion', fontweight='bold')
                ax.set_xlabel('Session Number')
                ax.set_ylabel('Reps')
                ax.legend()
                ax.grid(True, alpha=0.3, axis='y')
            
            # Engagement score gauge
            ax = axes[1, 1]
            self._draw_gauge(ax, metrics.engagement_score, 'Engagement Score')
            
            plt.tight_layout()
            pdf.savefig(fig)
            plt.close()
            
            # Page 2: Behavioral Insights
            fig, axes = plt.subplots(2, 2, figsize=(11, 8.5))
            fig.suptitle('Behavioral Insights & Patterns', fontsize=16, fontweight='bold')
            
            # Risk factors
            ax = axes[0, 0]
            ax.axis('off')
            factors_text = "CONTRIBUTING FACTORS:\n\n"
            for i, factor in enumerate(risk.contributing_factors[:5], 1):
                factors_text += f"{i}. {factor}\n"
            
            factors_text += "\n\nRECOMMENDED ACTIONS:\n\n"
            for i, action in enumerate(risk.recommended_actions[:5], 1):
                factors_text += f"{i}. {action}\n"
            
            ax.text(0.1, 0.9, factors_text, transform=ax.transAxes,
                   fontsize=9, verticalalignment='top', family='sans-serif')
            
            # Exercise distribution
            ax = axes[0, 1]
            exercise_counts = {}
            for s in sessions:
                exercise_counts[s.exercise_type] = exercise_counts.get(s.exercise_type, 0) + 1
            
            if exercise_counts:
                ax.pie(exercise_counts.values(), labels=exercise_counts.keys(),
                      autopct='%1.1f%%', startangle=90)
                ax.set_title('Exercise Distribution', fontweight='bold')
            
            # Weekly activity
            ax = axes[1, 0]
            if sessions:
                dates = [s.start_time.date() if s.start_time else None for s in sessions]
                dates = [d for d in dates if d]
                
                if dates:
                    # Count by week
                    from collections import Counter
                    week_counts = Counter([d.isocalendar()[1] for d in dates])
                    weeks = sorted(week_counts.keys())[-8:]
                    counts = [week_counts[w] for w in weeks]
                    
                    ax.bar(range(len(weeks)), counts, color='skyblue')
                    ax.set_title('Weekly Activity (Last 8 Weeks)', fontweight='bold')
                    ax.set_xlabel('Week')
                    ax.set_ylabel('Sessions')
                    ax.set_xticks(range(len(weeks)))
                    ax.set_xticklabels([f'W{w}' for w in weeks])
                    ax.grid(True, alpha=0.3, axis='y')
            
            # Adherence gauge
            ax = axes[1, 1]
            self._draw_gauge(ax, metrics.adherence_rate * 100, 'Adherence Rate')
            
            plt.tight_layout()
            pdf.savefig(fig)
            plt.close()
            
            # Metadata
            d = pdf.infodict()
            d['Title'] = f'Phizzy Progress Report - {user_id}'
            d['Author'] = 'Phizzy Rehabilitation System'
            d['Subject'] = 'Patient Progress Report'
            d['CreationDate'] = datetime.now()
        
        print(f"✅ Report generated: {filename}")
        return filename
    
    def _draw_gauge(self, ax, value, title):
        """Draw a gauge chart"""
        ax.axis('equal')
        
        # Colors
        colors = ['#ef4444', '#f59e0b', '#10b981']
        wedges = [33.33, 33.33, 33.34]
        
        # Draw background
        for i, (color, wedge) in enumerate(zip(colors, wedges)):
            theta1 = 180 - sum(wedges[:i])
            theta2 = theta1 - wedge
            wedge_patch = mpatches.Wedge(
                (0, 0), 1, theta2, theta1,
                facecolor=color, alpha=0.3, edgecolor='white', linewidth=2
            )
            ax.add_patch(wedge_patch)
        
        # Draw indicator
        angle = np.radians(180 - (value / 100 * 180))
        ax.plot([0, np.cos(angle)], [0, np.sin(angle)],
               'k-', linewidth=3, solid_capstyle='round')
        ax.plot(0, 0, 'ko', markersize=10)
        
        # Text
        ax.text(0, -0.3, f'{value:.1f}', ha='center', va='center',
               fontsize=20, fontweight='bold')
        ax.text(0, -0.5, title, ha='center', va='center',
               fontsize=12)
        
        ax.set_xlim(-1.2, 1.2)
        ax.set_ylim(-0.7, 1.2)
        ax.axis('off')
    
    def generate_clinician_report(
        self,
        user_id: str = "default_user",
        days: int = 30
    ):
        """Generate detailed clinician report with clinical insights"""
        print(f"\n📋 Generating clinician report for {user_id}...")
        
        sessions = self.tracker.get_user_sessions(user_id, limit=100)
        metrics = self.tracker.calculate_engagement_metrics(user_id)
        risk = self.detector.predict_disengagement_risk(user_id)
        
        # Detect patterns
        form_declining, form_slope = self.detector.detect_declining_form(sessions)
        reps_declining, rep_slope = self.detector.detect_decreasing_reps(sessions)
        pain_analysis = self.detector.detect_pain_pattern(sessions)
        
        filename = self.output_dir / f"clinician_report_{user_id}_{datetime.now().strftime('%Y%m%d')}.pdf"
        
        with PdfPages(filename) as pdf:
            # Clinical overview page
            fig = plt.figure(figsize=(11, 8.5))
            fig.suptitle(f'Clinical Report - {user_id}', fontsize=16, fontweight='bold')
            
            report_text = f"""
CLINICAL REHABILITATION REPORT
Generated: {datetime.now().strftime('%B %d, %Y at %H:%M')}
Patient ID: {user_id}
Report Period: Last {days} days

═══════════════════════════════════════════════════════════════

ENGAGEMENT METRICS:
- Total Sessions Completed: {metrics.total_sessions}
- Total Repetitions: {metrics.total_reps}
- Current Adherence Streak: {metrics.current_streak_days} days
- Longest Adherence Streak: {metrics.longest_streak_days} days
- Average Form Quality: {metrics.avg_form_score:.1f}/100
- Weekly Adherence Rate: {metrics.adherence_rate:.1%}
- Overall Engagement Score: {metrics.engagement_score:.1f}/100
- Days Since Last Session: {metrics.days_since_last_session}

═══════════════════════════════════════════════════════════════

DISENGAGEMENT RISK ASSESSMENT:
- Risk Level: {risk.risk_level.upper()}
- Risk Score: {risk.risk_score:.0f}/100
- Confidence: {risk.confidence:.1%}

Contributing Factors:
"""
            for factor in risk.contributing_factors:
                report_text += f"  • {factor}\n"
            
            report_text += f"""
═══════════════════════════════════════════════════════════════

BEHAVIORAL PATTERN ANALYSIS:

Form Quality Trend:
  {"⚠ DECLINING" if form_declining else "✓ STABLE"}
  Slope: {form_slope:.2f} points per session
  {"  → Recommendation: Form review and technique correction needed" if form_declining else ""}

Rep Completion Trend:
  {"⚠ DECLINING" if reps_declining else "✓ STABLE"}
  Slope: {rep_slope:.2%} per session
  {"  → Recommendation: Consider target adjustment or fatigue assessment" if reps_declining else ""}

Pain Reporting Pattern:
  Frequency: {pain_analysis['pain_frequency']:.1%} of sessions
  Consecutive Reports: {pain_analysis['consecutive_pain']}
  {"  ⚠ ATTENTION REQUIRED: Persistent pain pattern detected" if pain_analysis['needs_attention'] else "  ✓ No concerning pain patterns"}
  {"  → Recommendation: Clinical evaluation recommended" if pain_analysis['needs_attention'] else ""}

═══════════════════════════════════════════════════════════════

CLINICAL RECOMMENDATIONS:
"""
            for i, action in enumerate(risk.recommended_actions, 1):
                report_text += f"{i}. {action}\n"
            
            report_text += f"""
═══════════════════════════════════════════════════════════════

INTERVENTION PLAN:
"""
            plan = self.detector.generate_intervention_plan(risk, user_id)
            
            report_text += "\nImmediate Actions (24-48 hours):\n"
            for action in plan['immediate_actions']:
                report_text += f"  • {action}\n"
            
            report_text += "\nShort-term Goals (This Week):\n"
            for goal in plan['short_term_goals']:
                report_text += f"  • {goal}\n"
            
            report_text += "\nLong-term Strategies (This Month):\n"
            for strategy in plan['long_term_strategies']:
                report_text += f"  • {strategy}\n"
            
            report_text += """
═══════════════════════════════════════════════════════════════

END OF REPORT

This report was automatically generated by Phizzy Rehabilitation System.
For questions or concerns, please contact the care team.
            """
            
            plt.text(0.05, 0.95, report_text, transform=fig.transFigure,
                    fontsize=8, verticalalignment='top', family='monospace')
            plt.axis('off')
            
            pdf.savefig(fig)
            plt.close()
            
            # Metadata
            d = pdf.infodict()
            d['Title'] = f'Phizzy Clinical Report - {user_id}'
            d['Author'] = 'Phizzy Rehabilitation System'
            d['Subject'] = 'Clinical Assessment Report'
            d['CreationDate'] = datetime.now()
        
        print(f"✅ Clinical report generated: {filename}")
        return filename
    
    def export_csv_data(self, user_id: str = "default_user"):
        """Export session data as CSV"""
        import csv
        
        sessions = self.tracker.get_user_sessions(user_id, limit=1000)
        
        filename = self.output_dir / f"sessions_{user_id}_{datetime.now().strftime('%Y%m%d')}.csv"
        
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'Session ID', 'Date', 'Exercise Type', 'Duration (min)',
                'Reps Completed', 'Target Reps', 'Avg Form Score',
                'Min Form Score', 'Max Form Score', 'Compensation Detected',
                'Pain Reported', 'Notes'
            ])
            
            for s in sessions:
                writer.writerow([
                    s.session_id,
                    s.start_time.strftime('%Y-%m-%d %H:%M') if s.start_time else '',
                    s.exercise_type,
                    f"{s.duration_seconds / 60:.1f}" if s.duration_seconds else '',
                    s.reps_completed,
                    s.target_reps,
                    f"{s.avg_form_score:.1f}",
                    f"{s.min_form_score:.1f}",
                    f"{s.max_form_score:.1f}",
                    'Yes' if s.compensation_detected else 'No',
                    'Yes' if s.pain_reported else 'No',
                    s.notes
                ])
        
        print(f"✅ CSV exported: {filename}")
        return filename


# CLI
if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    print("\n" + "="*70)
    print(" PHIZZY REPORT GENERATOR")
    print("="*70 + "\n")
    
    user_id = input("Enter user ID (or press Enter for 'default_user'): ").strip()
    if not user_id:
        user_id = "default_user"
    
    print("\nSelect report type:")
    print("1. Patient Progress Report (PDF)")
    print("2. Clinician Assessment Report (PDF)")
    print("3. CSV Data Export")
    print("4. All of the above")
    
    choice = input("\nEnter choice (1-4): ")
    
    generator = ReportGenerator()
    
    if choice in ['1', '4']:
        generator.generate_patient_report(user_id)
    
    if choice in ['2', '4']:
        generator.generate_clinician_report(user_id)
    
    if choice in ['3', '4']:
        generator.export_csv_data(user_id)
    
    print("\n✅ Report generation complete!")
    print(f"📁 Reports saved to: {generator.output_dir}")