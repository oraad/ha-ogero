"""Test Ogero integration setup and unload."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import slugify
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ogero import _device_belongs_to_entry
from custom_components.ogero.api import (
    Account,
    OgeroApiClientAuthenticationError,
    OgeroApiClientCommunicationError,
    OgeroApiClientError,
)
from custom_components.ogero.const import CONFIG_ENTRY_VERSION, DOMAIN
from tests.conftest import (
    TEST_ACCOUNT_SERIAL,
    TEST_ACCOUNT_SERIAL_2,
    TEST_USERNAME,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


def _entry(hass: HomeAssistant, data: dict[str, str]) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=data,
        unique_id=slugify(TEST_USERNAME),
        version=CONFIG_ENTRY_VERSION,
    )
    entry.add_to_hass(hass)
    return entry


@pytest.mark.parametrize("method", ["async_login", "async_get_accounts"])
async def test_setup_auth_error_starts_reauth(
    hass: HomeAssistant,
    parent_config_data: dict[str, str],
    mock_api_client: MagicMock,
    method: str,
) -> None:
    """An authentication error during setup is mapped to a reauth flow."""
    setattr(
        mock_api_client,
        method,
        AsyncMock(side_effect=OgeroApiClientAuthenticationError("bad creds")),
    )
    entry = _entry(hass, parent_config_data)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


@pytest.mark.parametrize("method", ["async_login", "async_get_accounts"])
@pytest.mark.parametrize(
    "error", [OgeroApiClientCommunicationError("offline"), OgeroApiClientError("bad")]
)
async def test_setup_api_error_retries(
    hass: HomeAssistant,
    parent_config_data: dict[str, str],
    mock_api_client: MagicMock,
    method: str,
    error: OgeroApiClientError,
) -> None:
    """Communication and other API errors during setup are retried."""
    setattr(mock_api_client, method, AsyncMock(side_effect=error))
    entry = _entry(hass, parent_config_data)

    assert not await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


@pytest.mark.usefixtures("mock_api_client")
async def test_new_accounts_appear_after_reload(
    hass: HomeAssistant,
    loaded_entry: MockConfigEntry,
    mock_api_client: MagicMock,
) -> None:
    """A line added on the Ogero side is picked up when the entry reloads."""
    new_serial = "11111|02222222"
    mock_api_client.async_get_accounts = AsyncMock(
        return_value=[
            Account.deserialize(TEST_ACCOUNT_SERIAL),
            Account.deserialize(TEST_ACCOUNT_SERIAL_2),
            Account.deserialize(new_serial),
        ]
    )

    assert await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    assert set(loaded_entry.runtime_data.coordinators) == {
        TEST_ACCOUNT_SERIAL,
        TEST_ACCOUNT_SERIAL_2,
        new_serial,
    }


@pytest.mark.parametrize(
    ("attrs", "expected"),
    [
        ({"config_entry_id": "abc"}, True),
        ({"config_entry_id": "other"}, False),
        ({"config_entries": {"abc", "x"}}, True),
        ({"config_entries": {"x"}}, False),
    ],
)
def test_device_belongs_to_entry(attrs: dict[str, object], expected: bool) -> None:  # noqa: FBT001
    """Both the new single-entry and the legacy multi-entry attribute work."""
    device = SimpleNamespace(**attrs)
    assert _device_belongs_to_entry(device, "abc") is expected  # type: ignore[arg-type]
