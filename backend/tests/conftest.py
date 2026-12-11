"""Shared pytest hooks for isolated backend tests."""

import pytest

from backend.services.rate_limit import reset_all_rate_limits


@pytest.fixture(autouse=True)
def _clean_rate_limits_between_tests():
    """Keep per-IP/user rate limits isolated per test so TestClient calls don't accumulate."""
    reset_all_rate_limits()
    yield
    reset_all_rate_limits()
