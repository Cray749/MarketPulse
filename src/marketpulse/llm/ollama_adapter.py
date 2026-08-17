import ollama
from tenacity import retry, stop_after_attempt, wait_exponential
from marketpulse.config import settings
from marketpulse.llm.provider import LLMProvider
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)


class LLMGenerationError(RuntimeError):
    """Raised when the local Ollama backend fails or is unreachable after retries.
    Callers (note generator, Q&A engine, dashboard) should catch this specifically
    and fail safe with a user-visible message rather than letting a raw connection
    error bubble into the UI."""


class OllamaProvider(LLMProvider):
    def __init__(self, model: str | None = None, host: str | None = None):
        self.model = model or settings.ollama_model
        self.client = ollama.Client(host=host or settings.ollama_host)

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=2, max=8), reraise=True)
    def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        try:
            response = self.client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                # low temp: this is a factual-narration task, not creative writing —
                # inventiveness here is exactly the failure mode the grounding architecture
                # exists to prevent.
                options={"temperature": 0.2, "num_predict": max_tokens},
            )
            text = response["message"]["content"]
            log.info("llm_generation_success", model=self.model, chars=len(text))
            return text
        except Exception as e:
            log.error("llm_generation_failed", model=self.model, error=str(e))
            raise

    def generate_safe(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        """Same as generate(), but converts any exception (including retry exhaustion)
        into LLMGenerationError so callers have one predictable exception type to catch,
        instead of needing to know about ollama's, httpx's, and tenacity's internals."""
        try:
            return self.generate(system_prompt, user_prompt, max_tokens=max_tokens)
        except Exception as e:
            raise LLMGenerationError(f"Ollama generation failed for model '{self.model}': {e}") from e
