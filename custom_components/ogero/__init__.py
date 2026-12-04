"""Custom integration to integrate Ogero Telekom with Home Assistant."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.loader import async_get_loaded_integration

from . import api
from .const import CONF_DISABLED_ACCOUNTS, DOMAIN
from .data import OgeroData
from .migrate import async_migrate_entry as async_migrate_entry
from .platform_helpers import (
    async_setup_account_coordinators,
    get_disabled_account_serials,
    get_update_interval,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers import device_registry as dr

    from .data import OgeroConfigEntry

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: OgeroConfigEntry) -> bool:
    """Set up Ogero from a config entry."""
    # Kept in hass.data so rejected-login strikes survive reloads and setup retries.
    trackers: dict[str, api.AuthFailureTracker] = hass.data.setdefault(
        DOMAIN, {}
    ).setdefault("auth_trackers", {})
    client = api.create_api_client(
        hass,
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
        auth_tracker=trackers.setdefault(entry.entry_id, api.AuthFailureTracker()),
    )

    entry.runtime_data = OgeroData(
        client=client,
        integration=async_get_loaded_integration(hass, entry.domain),
    )
    await async_setup_account_coordinators(hass, entry, get_update_interval(entry))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: OgeroConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data = None
    return bool(unloaded)


def _device_belongs_to_entry(device: dr.DeviceEntry, entry_id: str) -> bool:
    """
    Return whether the device belongs to the config entry.

    Newer Home Assistant versions expose a single ``config_entry_id`` and
    deprecate ``config_entries``; older versions only have the latter.
    """
    config_entry_id = getattr(device, "config_entry_id", None)
    if config_entry_id is not None:
        return bool(config_entry_id == entry_id)
    return entry_id in device.config_entries


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: OgeroConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Remove a line device: hide that account until options clear disabled_accounts."""
    if not _device_belongs_to_entry(device, entry.entry_id):
        return False
    for identifier in device.identifiers:
        if identifier[0] != DOMAIN:
            continue
        account_serial = identifier[1]
        disabled = sorted(get_disabled_account_serials(entry))
        if account_serial in disabled:
            return False
        disabled.append(account_serial)
        hass.config_entries.async_update_entry(
            entry,
            options={**dict(entry.options), CONF_DISABLED_ACCOUNTS: disabled},
        )
        hass.config_entries.async_schedule_reload(entry.entry_id)
        return True
    return False
