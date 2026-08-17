from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Swappable LLM backend. Anything implementing generate() can be dropped in —
    Ollama today, a hosted API tomorrow — without touching grounding, validation,
    or the Q&A whitelist. Those are provider-agnostic by design."""

    @abstractmethod
    def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        ...
