"""
Notification System
Sends notifications via email/SMS when intervention needed
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

from phizzy_backend.behavioral.pattern_detector import PatternDetector
from phizzy_backend.behavioral.session_tracker import SessionTracker
from phizzy_backend.behavioral.nudge_engine import NudgeEngine


class NotificationSystem:
    """Sends notifications when users need intervention"""
    
    def __init__(self, email_config=None):
        self.tracker = SessionTracker()
        self.detector = PatternDetector()
        self.nudge = NudgeEngine()
        
        # Email configuration (you'd set this up)
        self.email_config = email_config or {
            'smtp_server': 'smtp.gmail.com',
            'smtp_port': 587,
            'sender_email': 'phizzy@example.com',  # Your email
            'sender_password': 'your_password'      # App password
        }
        
        # Notification history (prevent spam)
        self.last_notification = {}
    
    def check_and_notify(self, user_id: str, user_contact: dict):
        """
        Check user's risk and send notification if needed
        
        Args:
            user_id: User identifier
            user_contact: {'email': 'user@example.com', 'phone': '+1234567890', 'support_person': {...}}
        """
        
        # Assess risk
        risk = self.detector.predict_disengagement_risk(user_id)
        plan = self.detector.generate_intervention_plan(risk, user_id)
        
        print(f"\n{'='*60}")
        print(f" NOTIFICATION CHECK: {user_id}")
        print("="*60)
        print(f"Risk Level: {risk.risk_level.upper()}")
        print(f"Risk Score: {risk.risk_score:.0f}/100")
        
        # Determine if notification needed
        should_notify = False
        notification_type = None
        
        if risk.risk_level == 'critical':
            should_notify = True
            notification_type = 'URGENT'
        elif risk.risk_level == 'high':
            # Check if we've notified recently
            days_since_notification = self._days_since_last_notification(user_id)
            if days_since_notification >= 3:  # Only notify every 3 days
                should_notify = True
                notification_type = 'HIGH_PRIORITY'
        elif risk.risk_level == 'medium':
            days_since_notification = self._days_since_last_notification(user_id)
            if days_since_notification >= 7:  # Weekly for medium risk
                should_notify = True
                notification_type = 'REMINDER'
        
        if not should_notify:
            print("ℹ️  No notification needed at this time")
            return False
        
        # Generate personalized message
        message = self.nudge.generate_reactivation_nudge(user_id)
        
        # Send notifications
        notifications_sent = []
        
        # 1. Email to user
        if 'email' in user_contact:
            success = self._send_email(
                to_email=user_contact['email'],
                subject=f"[Phizzy] {notification_type}: Check-in Needed",
                message=message,
                user_id=user_id
            )
            if success:
                notifications_sent.append('email')
        
        # 2. SMS to user (placeholder - would need Twilio)
        if 'phone' in user_contact:
            success = self._send_sms(
                to_phone=user_contact['phone'],
                message=message
            )
            if success:
                notifications_sent.append('sms')
        
        # 3. Alert support person (for critical risk)
        if risk.risk_level == 'critical' and 'support_person' in user_contact:
            support = user_contact['support_person']
            support_message = f"""
[Phizzy Alert]

{user_contact.get('name', user_id)} hasn't completed exercises in {risk.risk_score:.0f} days.

As their designated support person, they may need encouragement. 
Consider reaching out with a friendly check-in.

- Phizzy Rehabilitation System
            """
            
            if 'email' in support:
                self._send_email(
                    to_email=support['email'],
                    subject=f"[Phizzy] Support Request for {user_contact.get('name', user_id)}",
                    message=support_message,
                    user_id=user_id
                )
                notifications_sent.append('support_email')
        
        # Record notification
        self.last_notification[user_id] = datetime.now()
        
        # Log in database
        self.tracker.log_engagement_event(
            user_id=user_id,
            event_type='notification_sent',
            event_data={
                'notification_type': notification_type,
                'risk_level': risk.risk_level,
                'risk_score': risk.risk_score,
                'channels': notifications_sent,
                'message': message
            }
        )
        
        print(f"\n✅ Notifications sent: {', '.join(notifications_sent)}")
        print(f"📧 Message: {message[:100]}...")
        
        return True
    
    def _send_email(self, to_email: str, subject: str, message: str, user_id: str):
        """Send email notification"""
        
        try:
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.email_config['sender_email']
            msg['To'] = to_email
            
            # HTML version
            html = f"""
            <html>
              <body style='font-family: Arial, sans-serif; line-height: 1.6;'>
                <div style='max-width: 600px; margin: 0 auto; padding: 20px; border: 2px solid #4CAF50; border-radius: 10px;'>
                  <h2 style='color: #4CAF50;'>🏃‍♂️ Phizzy Check-in</h2>
                  <p>{message}</p>
                  <hr>
                  <p style='font-size: 0.9em; color: #666;'>
                    This is an automated message from your Phizzy rehabilitation companion.
                    <br>For support, reply to this email or contact your physiotherapist.
                  </p>
                </div>
              </body>
            </html>
            """
            
            msg.attach(MIMEText(message, 'plain'))
            msg.attach(MIMEText(html, 'html'))
            
            # Send (in production, uncomment this)
            # with smtplib.SMTP(self.email_config['smtp_server'], self.email_config['smtp_port']) as server:
            #     server.starttls()
            #     server.login(self.email_config['sender_email'], self.email_config['sender_password'])
            #     server.send_message(msg)
            
            print(f"📧 Email prepared for {to_email}")
            print(f"   (Email sending disabled in demo mode)")
            
            return True
            
        except Exception as e:
            print(f"❌ Email failed: {e}")
            return False
    
    def _send_sms(self, to_phone: str, message: str):
        """Send SMS notification (requires Twilio)"""
        
        # Placeholder - would integrate with Twilio
        print(f"📱 SMS prepared for {to_phone}")
        print(f"   Message: {message[:50]}...")
        print(f"   (SMS sending requires Twilio configuration)")
        
        # In production:
        # from twilio.rest import Client
        # client = Client(account_sid, auth_token)
        # message = client.messages.create(body=message, from_='+1234567890', to=to_phone)
        
        return True
    
    def _days_since_last_notification(self, user_id: str) -> int:
        """Check days since last notification"""
        if user_id not in self.last_notification:
            return 999  # Never notified
        
        last = self.last_notification[user_id]
        return (datetime.now() - last).days
    
    def scheduled_check(self, users_to_check: list):
        """Run scheduled check for multiple users (daily cron job)"""
        
        print("\n" + "="*60)
        print(" SCHEDULED NOTIFICATION CHECK")
        print("="*60)
        print(f"Checking {len(users_to_check)} users...")
        
        notifications_sent = 0
        
        for user in users_to_check:
            user_id = user['user_id']
            user_contact = user['contact']
            
            sent = self.check_and_notify(user_id, user_contact)
            if sent:
                notifications_sent += 1
        
        print(f"\n✅ Check complete: {notifications_sent}/{len(users_to_check)} notifications sent")


# Testing
if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    print("\n" + "="*60)
    print(" NOTIFICATION SYSTEM TEST")
    print("="*60)
    
    notifier = NotificationSystem()
    
    # Example user
    user_contact = {
        'name': 'Test User',
        'email': 'testuser@example.com',
        'phone': '+1234567890',
        'support_person': {
            'name': 'Family Member',
            'email': 'support@example.com'
        }
    }
    
    # Check and potentially notify
    notifier.check_and_notify('default_user', user_contact)
    
    print("\n📝 Note: In production, you would:")
    print("   1. Set up email credentials (Gmail App Password)")
    print("   2. Configure Twilio for SMS")
    print("   3. Run as daily cron job: python notification_system.py")