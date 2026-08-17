from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(alias="DATABASE_URL")
    fred_api_key: str = Field(alias="FRED_API_KEY")

    # LLM provider selection — "ollama" (local, free, private) or "groq" (hosted, free tier,
    # no local model needed). See llm/factory.py — every call site goes through
    # get_llm_provider() so this is the single switch that changes the backend.
    llm_provider: str = Field(default="ollama", alias="LLM_PROVIDER")

    ollama_host: str = Field(default="http://localhost:11434", alias="OLLAMA_HOST")
    ollama_model: str = Field(default="llama3.1:8b-instruct-q4_K_M", alias="OLLAMA_MODEL")

    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="llama-3.1-8b-instant", alias="GROQ_MODEL")

    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    environment: str = Field(default="development", alias="ENVIRONMENT")


settings = Settings()
