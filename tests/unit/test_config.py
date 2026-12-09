from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from spincheck.config import Settings


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Never read a developer's real .env during tests.
    monkeypatch.chdir(tmp_path)
    for var in ("SEC_USER_AGENT", "SEC_MAX_REQUESTS_PER_SECOND", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)


def test_valid_user_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", "SpinCheck test@example.com")
    s = Settings()
    assert s.sec_max_requests_per_second <= 10
    assert s.llm_api_key is None


def test_missing_user_agent_fails() -> None:
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize("ua", ["SpinCheck", "test@example.com", "SpinCheck test@nowhere"])
def test_user_agent_needs_name_and_email(monkeypatch: pytest.MonkeyPatch, ua: str) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", ua)
    with pytest.raises(ValidationError):
        Settings()


def test_rate_limit_capped_at_sec_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", "SpinCheck test@example.com")
    monkeypatch.setenv("SEC_MAX_REQUESTS_PER_SECOND", "20")
    with pytest.raises(ValidationError):
        Settings()


def test_api_key_is_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEC_USER_AGENT", "SpinCheck test@example.com")
    monkeypatch.setenv("LLM_API_KEY", "sk-very-secret")
    s = Settings()
    assert "sk-very-secret" not in repr(s)
    assert s.llm_api_key is not None
    assert s.llm_api_key.get_secret_value() == "sk-very-secret"
