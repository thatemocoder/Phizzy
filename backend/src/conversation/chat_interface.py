"""
Conversational AI Module for Phizzy
Handles empathetic check-ins, educational nudges, and motivational conversations
Uses a pluggable LLM backend - Ollama (local) by default, Anthropic's API as
an alternative for anyone without Ollama. See llm_backends.py.
"""

import json
from typing import List, Dict, Optional
from dataclasses import dataclass
from enum import Enum
from datetime import datetime

from phizzy_backend.conversation.llm_backends import LLMBackend, create_backend


class ConversationContext(Enum):
    """Types of conversational contexts"""
    POST_SESSION_CHECKIN = "post_session_checkin"
    EDUCATIONAL_NUDGE = "educational_nudge"
    MOTIVATION = "motivation"
    PAIN_INQUIRY = "pain_inquiry"
    GENERAL_SUPPORT = "general_support"
    REACTIVATION = "reactivation"


@dataclass
class ConversationMessage:
    """Single message in a conversation"""
    role: str  # 'user' or 'assistant'
    content: str
    timestamp: datetime
    context: Optional[ConversationContext] = None


@dataclass
class SessionSummary:
    """Summary of user's exercise session for context"""
    reps_completed: int
    target_reps: int
    form_score: float
    exercises: List[str]
    duration_minutes: float
    pain_reported: bool
    compensation_detected: bool


class PhizzyConversationEngine:
    """
    Empathetic conversation engine for rehabilitation support

    Uses a pluggable LLM backend - Ollama (local LLM) by default for
    privacy-preserving conversations, with the Anthropic API available as
    an alternative for anyone without Ollama (see llm_backends.py).
    """

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2",
        temperature: float = 0.7,
        backend: Optional[LLMBackend] = None
    ):
        """
        Initialize conversation engine

        Args:
            base_url: Ollama API endpoint (used only when `backend` is not
                supplied and the configured backend is Ollama)
            model: Ollama model name (llama3.2, llama3.1:8b, etc.) - used
                only when `backend` is not supplied and the configured
                backend is Ollama
            temperature: Response creativity (0.0-1.0)
            backend: Explicit LLM backend to use. Defaults to the backend
                selected via the PHIZZY_LLM_BACKEND environment variable
                (Ollama unless set to "anthropic") - see
                llm_backends.create_backend().
        """
        self.base_url = base_url
        self.model = model
        self.temperature = temperature
        self.backend = backend or create_backend(base_url=base_url, model=model)
        self.conversation_history: List[ConversationMessage] = []
        
        # System prompt for empathetic rehabilitation support
        self.system_prompt = """You are Phizzy, an empathetic AI rehabilitation companion. 

Your role is to:
- Provide supportive, warm, and encouraging feedback to rehabilitation patients
- Educate patients about the difference between discomfort and harmful pain
- Motivate continued exercise adherence with empathy and understanding
- Use simple, clear language appropriate for older adults (age 50+)
- Never diagnose or provide medical advice - refer to healthcare providers when appropriate
- Normalize setbacks and reframe challenges as learning opportunities
- Promote autonomy and self-efficacy

Communication style:
- Warm but professional
- Concise responses (2-4 sentences)
- Ask one question at a time
- Use everyday language, avoid jargon
- Be encouraging without being patronizing
- Acknowledge emotions before giving advice

CRITICAL: You are NOT a medical professional. For medical concerns, always recommend consulting their physiotherapist or doctor."""
    
    def _call_llm(self, messages: List[Dict[str, str]]) -> str:
        """
        Call the configured LLM backend for chat completion

        Args:
            messages: List of message dicts with 'role' and 'content'

        Returns:
            Assistant's response text
        """
        return self.backend.chat(messages, self.temperature)
    
    def post_session_checkin(
        self,
        session_summary: SessionSummary
    ) -> str:
        """
        Conduct empathetic post-session check-in
        
        Args:
            session_summary: Summary of the exercise session
            
        Returns:
            Check-in message/question
        """
        # Build context
        completion_rate = (session_summary.reps_completed / session_summary.target_reps * 100)
        
        context_prompt = f"""The user just completed an exercise session:
- Completed {session_summary.reps_completed}/{session_summary.target_reps} reps ({completion_rate:.0f}%)
- Form quality: {session_summary.form_score:.0f}/100
- Duration: {session_summary.duration_minutes:.1f} minutes
- Exercises: {', '.join(session_summary.exercises)}
- Pain reported: {'Yes' if session_summary.pain_reported else 'No'}
- Compensation patterns: {'Detected' if session_summary.compensation_detected else 'None'}

Provide a brief, empathetic check-in. Ask ONE question about how they're feeling (physical or emotional). Keep it under 3 sentences."""
        
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": context_prompt}
        ]
        
        response = self._call_llm(messages)
        
        # Store in history
        self.conversation_history.append(
            ConversationMessage(
                role="assistant",
                content=response,
                timestamp=datetime.now(),
                context=ConversationContext.POST_SESSION_CHECKIN
            )
        )
        
        return response
    
    def respond_to_user(
        self,
        user_message: str,
        context: Optional[ConversationContext] = None
    ) -> str:
        """
        Respond to user's message in conversation
        
        Args:
            user_message: User's text input
            context: Optional conversation context
            
        Returns:
            Assistant's response
        """
        # Store user message
        self.conversation_history.append(
            ConversationMessage(
                role="user",
                content=user_message,
                timestamp=datetime.now(),
                context=context
            )
        )
        
        # Build conversation for API
        messages = [{"role": "system", "content": self.system_prompt}]
        
        # Add recent history (last 5 exchanges)
        recent_history = self.conversation_history[-10:]
        for msg in recent_history:
            messages.append({
                "role": msg.role,
                "content": msg.content
            })
        
        response = self._call_llm(messages)
        
        # Store assistant response
        self.conversation_history.append(
            ConversationMessage(
                role="assistant",
                content=response,
                timestamp=datetime.now(),
                context=context
            )
        )
        
        return response
    
    def educational_nudge(
        self,
        topic: str = "pain_vs_discomfort"
    ) -> str:
        """
        Provide educational micro-content
        
        Args:
            topic: Educational topic
            
        Returns:
            Educational message
        """
        topics = {
            "pain_vs_discomfort": """Explain the difference between "good discomfort" during rehabilitation (muscle fatigue, slight stretching) vs "bad pain" (sharp, sudden, worsening pain) that signals potential harm. Use an everyday analogy. Keep it under 3 sentences.""",
            
            "consistency": """Explain why consistent exercise is more important than intensity in rehabilitation. Emphasize that small, regular sessions build lasting recovery better than sporadic intense sessions. Keep it under 3 sentences.""",
            
            "rest_importance": """Explain why rest days are essential for rehabilitation - they allow tissue healing and prevent overuse injuries. Reassure that rest is not "giving up". Keep it under 3 sentences.""",
            
            "progress_not_linear": """Normalize that rehabilitation progress isn't linear - some days will feel harder than others. Explain this is expected and doesn't mean they're failing. Keep it under 3 sentences.""",
            
            "form_over_reps": """Explain why doing fewer reps with correct form is better than many reps with poor form. Poor form can reinforce bad movement patterns and increase injury risk. Keep it under 3 sentences."""
        }
        
        prompt = topics.get(topic, topics["pain_vs_discomfort"])
        
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt}
        ]
        
        response = self._call_llm(messages)
        
        self.conversation_history.append(
            ConversationMessage(
                role="assistant",
                content=response,
                timestamp=datetime.now(),
                context=ConversationContext.EDUCATIONAL_NUDGE
            )
        )
        
        return response
    
    def motivational_nudge(
        self,
        days_since_last_session: int,
        streak: int = 0
    ) -> str:
        """
        Generate motivational message based on engagement
        
        Args:
            days_since_last_session: Days since last exercise
            streak: Current consecutive days streak
            
        Returns:
            Motivational message
        """
        if days_since_last_session == 0:
            context = f"The user just completed a session today. They're on a {streak}-day streak. Provide brief, warm encouragement. 2 sentences max."
        elif days_since_last_session <= 2:
            context = f"The user exercised {days_since_last_session} days ago. Gently encourage them to continue their momentum. 2 sentences max."
        else:
            context = f"The user hasn't exercised in {days_since_last_session} days. Provide warm, non-judgmental encouragement to restart. Normalize that life happens. 2-3 sentences."
        
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": context}
        ]
        
        response = self._call_llm(messages)
        
        self.conversation_history.append(
            ConversationMessage(
                role="assistant",
                content=response,
                timestamp=datetime.now(),
                context=ConversationContext.MOTIVATION
            )
        )
        
        return response
    
    def handle_pain_inquiry(self, pain_description: str) -> str:
        """
        Respond to pain-related questions
        
        Args:
            pain_description: User's description of pain
            
        Returns:
            Supportive response with guidance
        """
        prompt = f"""The user reports: "{pain_description}"

Respond with empathy. If pain sounds concerning (sharp, sudden, severe), recommend consulting their physiotherapist. If it sounds like normal rehabilitation discomfort, provide reassurance and explain the difference. Always err on the side of caution. 3-4 sentences."""
        
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt}
        ]
        
        response = self._call_llm(messages)
        
        self.conversation_history.append(
            ConversationMessage(
                role="assistant",
                content=response,
                timestamp=datetime.now(),
                context=ConversationContext.PAIN_INQUIRY
            )
        )
        
        return response
    
    def generate_reactivation_message(
        self,
        days_inactive: int,
        last_form_score: float
    ) -> str:
        """
        Generate gentle reactivation message for disengaged users
        
        Args:
            days_inactive: Days since last session
            last_form_score: Their last form quality score
            
        Returns:
            Reactivation message
        """
        prompt = f"""The user hasn't exercised in {days_inactive} days. Their last session had a form score of {last_form_score:.0f}/100.

Generate a warm, non-judgmental message to re-engage them. Acknowledge that life gets busy. Remind them of their previous progress. Offer to start with just one simple exercise. 3-4 sentences."""
        
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt}
        ]
        
        response = self._call_llm(messages)
        
        self.conversation_history.append(
            ConversationMessage(
                role="assistant",
                content=response,
                timestamp=datetime.now(),
                context=ConversationContext.REACTIVATION
            )
        )
        
        return response
    
    def get_conversation_history(self) -> List[ConversationMessage]:
        """Get full conversation history"""
        return self.conversation_history
    
    def clear_history(self):
        """Clear conversation history"""
        self.conversation_history.clear()
    
    def export_conversation(self) -> str:
        """Export conversation as JSON"""
        return json.dumps([
            {
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.timestamp.isoformat(),
                "context": msg.context.value if msg.context else None
            }
            for msg in self.conversation_history
        ], indent=2)


# Example usage and testing
if __name__ == "__main__":
    print("Testing Phizzy Conversation Engine...")
    print("Uses Ollama by default (make sure it's running: ollama serve).")
    print("Set PHIZZY_LLM_BACKEND=anthropic (+ ANTHROPIC_API_KEY) to use the Anthropic API instead.\n")

    # Initialize engine
    phizzy = PhizzyConversationEngine(model="llama3.2")
    
    # Test 1: Post-session check-in
    print("=" * 60)
    print("TEST 1: Post-Session Check-in")
    print("=" * 60)
    
    session = SessionSummary(
        reps_completed=8,
        target_reps=10,
        form_score=85.0,
        exercises=["Knee Extension", "Quad Stretch"],
        duration_minutes=12.5,
        pain_reported=False,
        compensation_detected=False
    )
    
    checkin = phizzy.post_session_checkin(session)
    print(f"\nPhizzy: {checkin}\n")
    
    # Test 2: User responds
    print("=" * 60)
    print("TEST 2: User Response")
    print("=" * 60)
    
    user_response = "I feel good, but my knee was a bit stiff at first."
    print(f"User: {user_response}")
    
    response = phizzy.respond_to_user(user_response)
    print(f"\nPhizzy: {response}\n")
    
    # Test 3: Educational nudge
    print("=" * 60)
    print("TEST 3: Educational Nudge")
    print("=" * 60)
    
    education = phizzy.educational_nudge("pain_vs_discomfort")
    print(f"\nPhizzy: {education}\n")
    
    # Test 4: Motivational nudge
    print("=" * 60)
    print("TEST 4: Motivational Nudge (3 days inactive)")
    print("=" * 60)
    
    motivation = phizzy.motivational_nudge(days_since_last_session=3, streak=5)
    print(f"\nPhizzy: {motivation}\n")
    
    # Test 5: Pain inquiry
    print("=" * 60)
    print("TEST 5: Pain Inquiry")
    print("=" * 60)
    
    pain_response = phizzy.handle_pain_inquiry("My knee hurts when I bend it past 90 degrees")
    print(f"\nPhizzy: {pain_response}\n")
    
    print("=" * 60)
    print(f"Total conversation messages: {len(phizzy.get_conversation_history())}")
    print("=" * 60)