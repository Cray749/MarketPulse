"""Single place that decides which LLMProvider implementation to instantiate.
Every call site (dashboard, scheduler jobs) imports from here instead of importing
OllamaProvider or GroqProvider directly — this is what keeps the swap a one-line
config change (LLM_PROVIDER=ollama|groq) rather than a find-and-replace across
the codebase. Grounding, post-generation validation, and the Q&A whitelist in
llm/grounding.py, llm/note_generator.py, and llm/qa_engine.py are all
provider-agnostic and never import a concrete adapter directly.
"""
from marketpulse.config import settings
from marketpulse.llm.provider import LLMProvider
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


def get_llm_provider() -> LLMProvider:
    """Return the configured LLMProvider instance. Raises ValueError with an
    actionable message if the configuration is missing or invalid — this is
    called at the point of use (dashboard button click, scheduler job start),
    so a clear error here beats a confusing failure three calls deep."""
    provider_name = settings.llm_provider.strip().lower()

    if provider_name == "groq":
        from marketpulse.llm.groq_adapter import GroqProvider
        if not settings.groq_api_key:
            raise ValueError(
                "LLM_PROVIDER=groq but GROQ_API_KEY is not set in environment/secrets. "
                "Get a free key at https://console.groq.com/keys"
            )
        log.info("llm_provider_selected", provider="groq", model=settings.groq_model)
        return GroqProvider()

    elif provider_name == "ollama":
        from marketpulse.llm.ollama_adapter import OllamaProvider
        log.info("llm_provider_selected", provider="ollama", model=settings.ollama_model)
        return OllamaProvider()

    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER: {settings.llm_provider!r} (expected 'ollama' or 'groq')"
        )
