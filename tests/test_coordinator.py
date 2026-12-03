"""Test Ogero data update coordinator."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock

import pytest
from homeassistant.helpers import update_coordinator
from pyogero.types import ConsumptionInfo

from custom_components.ogero.api import (
    OgeroApiClientAuthenticationError,
    OgeroApiClientCommunicationError,
    OgeroApiClientError,
)
from tests.conftest import TEST_ACCOUNT_SERIAL, TEST_QUOTA, TEST_TOTAL_CONSUMPTION

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from custom_components.ogero.data import OgeroConfigEntry


@pytest.mark.usefixtures("mock_api_client", "loaded_entry")
async def test_usage_is_percentage_of_quota(loaded_entry: OgeroConfigEntry) -> None:
    """Usage is the percentage of the quota consumed."""
    coordinator = loaded_entry.runtime_data.coordinators[TEST_ACCOUNT_SERIAL]
    await coordinator.async_refresh()
    assert coordinator.data is not None
    assert coordinator.data.usage == pytest.approx(
        TEST_TOTAL_CONSUMPTION / TEST_QUOTA * 100
    )


@pytest.mark.usefixtures("mock_api_client", "loaded_entry")
async def test_usage_is_zero_for_unlimited_quota(
    loaded_entry: OgeroConfigEntry,
) -> None:
    """Usage is 0 (not unknown) when the quota is unlimited."""
    coordinator = loaded_entry.runtime_data.coordinators[TEST_ACCOUNT_SERIAL]
    loaded_entry.runtime_data.client.async_get_consumption = AsyncMock(
        return_value=ConsumptionInfo(
            quota=math.inf, total_consumption=TEST_TOTAL_CONSUMPTION
        )
    )
    await coordinator.async_refresh()
    assert coordinator.data is not None
    assert coordinator.data.quota == "Unlimited"
    assert coordinator.data.usage == 0.0


@pytest.mark.usefixtures("mock_api_client", "loaded_entry")
async def test_communication_error_is_unreachable(
    loaded_entry: OgeroConfigEntry,
) -> None:
    """Communication errors use UpdateFailedUnreachable when Home Assistant has it."""
    coordinator = loaded_entry.runtime_data.coordinators[TEST_ACCOUNT_SERIAL]
    loaded_entry.runtime_data.client.async_get_consumption = AsyncMock(
        side_effect=OgeroApiClientCommunicationError("offline")
    )
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert isinstance(coordinator.last_exception, update_coordinator.UpdateFailed)
    unreachable = getattr(update_coordinator, "UpdateFailedUnreachable", None)
    if unreachable is not None:
        assert isinstance(coordinator.last_exception, unreachable)


@pytest.mark.usefixtures("mock_api_client", "loaded_entry")
async def test_other_api_error_is_plain_update_failed(
    loaded_entry: OgeroConfigEntry,
) -> None:
    """Non-communication API errors stay a plain UpdateFailed."""
    coordinator = loaded_entry.runtime_data.coordinators[TEST_ACCOUNT_SERIAL]
    loaded_entry.runtime_data.client.async_get_consumption = AsyncMock(
        side_effect=OgeroApiClientError("parse")
    )
    await coordinator.async_refresh()
    assert type(coordinator.last_exception) is update_coordinator.UpdateFailed


@pytest.mark.usefixtures("mock_api_client", "loaded_entry")
async def test_auth_error_starts_reauth(
    hass: HomeAssistant, loaded_entry: OgeroConfigEntry
) -> None:
    """Authentication errors during polling start a reauth flow."""
    coordinator = loaded_entry.runtime_data.coordinators[TEST_ACCOUNT_SERIAL]
    loaded_entry.runtime_data.client.async_get_consumption = AsyncMock(
        side_effect=OgeroApiClientAuthenticationError("bad")
    )
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert any(
        flow["context"]["source"] == "reauth"
        for flow in hass.config_entries.flow.async_progress_by_handler("ogero")
    )
