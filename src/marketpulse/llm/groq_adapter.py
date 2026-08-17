from groq import Groq
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from marketpulse.config import settings
from marketpulse.llm.provider import LLMProvider
from marketpulse.logging_setup import get_logger

log = get_logger(__name__)

# llama-3.1-8b-instant: the most permissive free-tier model (highest daily request cap),
# more than adequate for a factual narration task over a small fact pack.
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"


class LLMGenerationError(RuntimeError):
    """Raised when the Groq backend fails or is unreachable after retries.
    Same contract as ollama_adapter.LLMGenerationError — callers (note generator,
    Q&A engine, dashboard) should be able to catch one predictable exception type
    regardless of which provider is active behind the factory."""


class GroqProvider(LLMProvider):
    def __init__(self, model: str | None = None, api_key: str | None = None):
        self.model = model or settings.groq_model
        key = api_key or settings.groq_api_key
        if not key:
            # Fail loudly at construction time rather than at first generate() call —
            # a missing key should never surface as a confusing downstream auth error.
            raise ValueError("GroqProvider requires GROQ_API_KEY to be set (env, .env, or secrets store)")
        self.client = Groq(api_key=key)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=20),
        retry=retry_if_exception_type(Exception),
        reraise=True,
    )
    def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.2,          # same reasoning as the Ollama adapter: narration, not creativity
                max_tokens=max_tokens,
            )
            text = response.choices[0].message.content
            log.info("llm_generation_success", provider="groq", model=self.model, chars=len(text))
            return text
        except Exception as e:
            # Groq returns HTTP 429 on rate-limit breach — log distinctly so it's diagnosable,
            # since 429s here mean "wait and retry," not "something is broken." The API key is
            # sent as a Bearer header (not a URL query param, unlike FRED), so str(e) here does
            # not carry the key the way requests.HTTPError did for fred_fetcher.py in Phase 11 —
            # but we still avoid logging the raw exception body from the response, only status.
            status = getattr(getattr(e, "response", None), "status_code", None)
            log.error("llm_generation_failed", provider="groq", model=self.model,
                      error=type(e).__name__, http_status=status)
            raise

    def generate_safe(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        """Same as generate(), but converts any exception (including retry exhaustion)
        into LLMGenerationError so callers have one predictable exception type to catch,
        mirroring OllamaProvider.generate_safe()."""
        try:
            return self.generate(system_prompt, user_prompt, max_tokens=max_tokens)
        except Exception as e:
            raise LLMGenerationError(f"Groq generation failed for model '{self.model}': {e}") from e
