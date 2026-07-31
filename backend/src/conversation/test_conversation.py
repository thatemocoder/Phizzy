"""
Test Conversational AI
"""

import os

from phizzy_backend.conversation.chat_interface import PhizzyConversationEngine, SessionSummary

def test_conversation():
    print("\n" + "="*60)
    print(" CONVERSATIONAL AI TEST")
    print("="*60)

    backend_name = os.environ.get("PHIZZY_LLM_BACKEND", "ollama").strip().lower()

    if backend_name == "anthropic":
        print("\nUsing the Anthropic API backend (PHIZZY_LLM_BACKEND=anthropic).")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("❌ ANTHROPIC_API_KEY is not set - the Anthropic backend needs it (or an `ant auth login` profile).")
            return
    else:
        # Check Ollama
        print("\nChecking Ollama connection...")

        try:
            import requests
            response = requests.get("http://localhost:11434/api/tags", timeout=2)
            if response.status_code == 200:
                print("✅ Ollama is running")
            else:
                print("❌ Ollama not responding")
                return
        except:
            print("❌ Ollama not running!")
            print("\nStart Ollama:")
            print("  1. Open new terminal")
            print("  2. Run: ollama serve")
            print("  3. Run this test again")
            print("\n(Or set PHIZZY_LLM_BACKEND=anthropic + ANTHROPIC_API_KEY to skip Ollama entirely.)")
            return

    # Initialize
    phizzy = PhizzyConversationEngine()
    
    # Test 1: Post-session check-in
    print("\n" + "-"*60)
    print("TEST 1: Post-Session Check-in")
    print("-"*60)
    
    session = SessionSummary(
        reps_completed=8,
        target_reps=10,
        form_score=85.0,
        exercises=["Squat"],
        duration_minutes=5.2,
        pain_reported=False,
        compensation_detected=False
    )
    
    print("\nPhizzy's response:")
    response = phizzy.post_session_checkin(session)
    print(f"💬 {response}")
    
    # Test 2: User conversation
    print("\n" + "-"*60)
    print("TEST 2: Conversational Response")
    print("-"*60)
    
    user_msg = "My knee felt a bit stiff today"
    print(f"\nUser: {user_msg}")
    
    response = phizzy.respond_to_user(user_msg)
    print(f"💬 Phizzy: {response}")
    
    # Test 3: Educational nudge
    print("\n" + "-"*60)
    print("TEST 3: Educational Nudge")
    print("-"*60)
    
    edu = phizzy.educational_nudge("pain_vs_discomfort")
    print(f"💡 {edu}")
    
    print("\n✅ All conversation tests complete!")


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    test_conversation()