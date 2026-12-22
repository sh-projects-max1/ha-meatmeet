"""Fixtures for the tests that need Home Assistant (tests/ deliberately has none)."""

from __future__ import annotations

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Without this Home Assistant cannot see custom_components/ at all."""
    yield
