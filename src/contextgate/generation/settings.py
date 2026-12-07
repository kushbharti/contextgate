from pydantic_settings import BaseSettings, SettingsConfigDict


class GenerationSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    answer_provider: str = "groq"  # "groq" (free) or "anthropic" (paid)
    answer_max_tokens: int = 400

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    anthropic_api_key: str = ""
    answer_model: str = "claude-haiku-5-5"


settings = GenerationSettings()