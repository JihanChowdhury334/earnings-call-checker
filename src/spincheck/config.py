"""Runtime settings, loaded from environment variables and an optional .env file."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    sec_user_agent: str = Field(min_length=1)
    sec_max_requests_per_second: float = Field(default=5.0, gt=0, le=10)
    spincheck_cache_dir: Path = Path("data/cache")

    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: SecretStr | None = None
    llm_model: str = "qwen/qwen3-235b-a22b-2507"

    @field_validator("sec_user_agent")
    @classmethod
    def _user_agent_has_contact(cls, v: str) -> str:
        return validate_user_agent(v)


def validate_user_agent(v: str) -> str:
    """SEC asks automated clients to identify themselves with a name and a contact email."""
    if not _EMAIL.search(v):
        raise ValueError("SEC_USER_AGENT must include a contact email, e.g. 'Name a@b.com'")
    if len(v.split()) < 2:
        raise ValueError("SEC_USER_AGENT must include a name as well as an email")
    return v
