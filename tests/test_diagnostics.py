"""Test Ogero diagnostics."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.ogero.const import CONF_DISABLED_ACCOUNTS
from custom_components.ogero.diagnostics import async_get_config_entry_diagnostics
from tests.conftest import (
    MOCK_API_ACCOUNT_COUNT,
    TEST_ACCOUNT_SERIAL,
    TEST_ACCOUNT_SERIAL_2,
    TEST_PASSWORD,
    TEST_USERNAME,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from custom_components.ogero.data import OgeroConfigEntry


@pytest.mark.usefixtures("mock_api_client")
async def test_diagnostics(hass: HomeAssistant, loaded_entry: OgeroConfigEntry) -> None:
    """Test diagnostics redact credentials."""
    result = await async_get_config_entry_diagnostics(hass, loaded_entry)
    dumped = str(result)
    assert TEST_PASSWORD not in dumped
    assert TEST_USERNAME not in dumped
    assert result["integration_version"]
    assert len(result["accounts"]) == MOCK_API_ACCOUNT_COUNT
    assert len(result["accounts"]) == MOCK_API_ACCOUNT_COUNT


@pytest.mark.usefixtures("mock_api_client")
async def test_diagnostics_mask_line_numbers(
    hass: HomeAssistant, loaded_entry: OgeroConfigEntry
) -> None:
    """Phone/internet numbers never appear in the payload."""
    coordinator = loaded_entry.runtime_data.coordinators[TEST_ACCOUNT_SERIAL]
    coordinator.last_exception = UpdateFailed(
        f"Failed for Internet# 12345 | Phone# 01234567 as {TEST_USERNAME}"
    )
    hass.config_entries.async_update_entry(
        loaded_entry, options={CONF_DISABLED_ACCOUNTS: [TEST_ACCOUNT_SERIAL_2]}
    )

    result = await async_get_config_entry_diagnostics(hass, loaded_entry)
    dumped = str(result)

    for number in ("12345", "01234567", "67890", "07654321"):
        assert number not in dumped
    assert "LBP 75000" not in dumped
    serials = {acc["account_serial"] for acc in result["accounts"]}
    assert len(serials) == MOCK_API_ACCOUNT_COUNT
    assert all("|" in serial for serial in serials)
    assert TEST_ACCOUNT_SERIAL not in serials
    exception = next(
        acc["last_exception"]
        for acc in result["accounts"]
        if acc["last_exception"] is not None
    )
    assert "UpdateFailed" in exception
    bills = next(
        acc["data"]["unpaid_bills"]
        for acc in result["accounts"]
        if acc["data"]["unpaid_bills"]
    )
    assert bills[0]["period"] == "2024-05"
    assert bills[0]["status"] == "UNPAID"
