"""
LLM backend abstraction for Phizzy's conversation engine.

Ollama (local, privacy-preserving) is the default. The Anthropic API is
available as an alternative for anyone without a local Ollama install -
select it via the PHIZZY_LLM_BACKEND=anthropic environment variable, or by
passing a backend instance directly to PhizzyConversationEngine.
"""

import os
from abc import ABC, abstractmethod
from typing import Dict, List, Optional

import requests


class LLMBackend(ABC):
    """Minimal interface every chat-completion backend implements."""

    @abstractmethod
    def chat(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> str:
        """
        Send a conversation and return the assistant's reply text.

        Args:
            messages: List of {"role": "system"|"user"|"assistant", "content": str}
            temperature: Response creativity (0.0-1.0). Backends that don't
                support tunable sampling may ignore this.

        Returns:
            The assistant's reply text. Implementations catch their own
            connectivity/API errors and return a user-facing message rather
            than raising, so one failed call doesn't crash a conversation turn.
        """
        raise NotImplementedError


class OllamaBackend(LLMBackend):
    """Local LLM inference via Ollama - the default backend. No API key, no data leaves the machine."""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.2"):
        self.base_url = base_url
        self.model = model

    def chat(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> str:
        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "messages": messages,
                    "stream": False,
                    "options": {
                        "temperature": temperature
                    }
                },
                timeout=30
            )
            response.raise_for_status()
            return response.json()["message"]["content"]
        except requests.exceptions.RequestException as e:
            return f"I'm having trouble connecting right now. Please try again in a moment. ({str(e)})"


class AnthropicBackend(LLMBackend):
    """
    Anthropic API backend - an alternative for anyone without a local Ollama
    install, trading Ollama's local-only privacy for zero local setup.

    Requires the `anthropic` package (`pip install anthropic`) and an
    ANTHROPIC_API_KEY in the environment (or an active `ant auth login`
    profile - see the Anthropic SDK docs for credential resolution).
    """

    def __init__(self, model: str = "claude-opus-5", api_key: Optional[str] = None, max_tokens: int = 1024):
        try:
            import anthropic
        except ImportError as e:
            raise ImportError(
                "The Anthropic backend requires the 'anthropic' package. "
                "Install it with: pip install anthropic"
            ) from e

        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.max_tokens = max_tokens

    def chat(self, messages: List[Dict[str, str]], temperature: float = 0.7) -> str:
        # Claude Opus-5/Sonnet-5-tier models reject non-default sampling
        # parameters outright (400 error), so temperature is intentionally
        # not forwarded - use prompting for tone/variety on this backend.
        system_prompt = None
        conversation = []
        for message in messages:
            if message["role"] == "system":
                system_prompt = message["content"]
            else:
                conversation.append(message)

        try:
            kwargs = {}
            if system_prompt:
                kwargs["system"] = system_prompt
            response = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                messages=conversation,
                **kwargs
            )
            return next((block.text for block in response.content if block.type == "text"), "")
        except Exception as e:
            return f"I'm having trouble connecting right now. Please try again in a moment. ({str(e)})"


def create_backend(base_url: str = "http://localhost:11434", model: str = "llama3.2") -> LLMBackend:
    """
    Build the configured LLM backend. Defaults to Ollama.

    Set PHIZZY_LLM_BACKEND=anthropic to use the Anthropic API instead (for
    anyone without a local Ollama install); configure it with
    ANTHROPIC_API_KEY and, optionally, ANTHROPIC_MODEL (default: claude-opus-5).
    """
    backend_name = os.environ.get("PHIZZY_LLM_BACKEND", "ollama").strip().lower()

    if backend_name == "anthropic":
        return AnthropicBackend(model=os.environ.get("ANTHROPIC_MODEL", "claude-opus-5"))

    if backend_name not in ("ollama", ""):
        raise ValueError(
            f"Unknown PHIZZY_LLM_BACKEND: {backend_name!r} (expected 'ollama' or 'anthropic')"
        )

    return OllamaBackend(base_url=base_url, model=model)
