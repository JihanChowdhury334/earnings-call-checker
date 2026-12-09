"""Live SEC checks. Run locally with: uv run pytest -m network

Needs SEC_USER_AGENT set (in .env or the environment). Skipped in CI.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from spincheck.config import Settings
from spincheck.sources.edgar import EdgarClient
from spincheck.sources.edgar.urls import submissions_url

pytestmark = pytest.mark.network

NVDA_CIK = 1045810


@pytest.fixture
def client(tmp_path: Path) -> EdgarClient:
    try:
        settings = Settings()
    except Exception:
        pytest.skip("SEC_USER_AGENT not configured")
    return EdgarClient(settings.sec_user_agent, tmp_path, settings.sec_max_requests_per_second)


def test_fetch_nvidia_submissions_then_hit_cache(client: EdgarClient) -> None:
    data = client.get_json(submissions_url(NVDA_CIK))
    assert "NVIDIA" in data["name"].upper()
    assert data["fiscalYearEnd"]  # e.g. "0126": month and day the fiscal year ends
    client.get_json(submissions_url(NVDA_CIK))
    assert (client.network_requests, client.cache_hits) == (1, 1)
