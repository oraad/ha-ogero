"""Test Ogero config entry migration."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import slugify
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ogero import migrate
from custom_components.ogero.const import (
    CONF_ACCOUNT,
    CONFIG_ENTRY_VERSION,
    DOMAIN,
    SUBENTRY_TYPE_ACCOUNT,
)
from custom_components.ogero.migrate import async_migrate_entry
from tests.conftest import TEST_ACCOUNT_SERIAL, TEST_PASSWORD, TEST_USERNAME

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_migrate_merge_same_username(hass: HomeAssistant) -> None:
    """Two v1 entries with the same username merge into one v3 parent."""
    account_b = "99999|09999999"
    entry_a = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        source=SOURCE_USER,
        unique_id=TEST_ACCOUNT_SERIAL,
        data={
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_ACCOUNT: TEST_ACCOUNT_SERIAL,
        },
        entry_id="entry_a",
    )
    entry_b = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        source=SOURCE_USER,
        unique_id=account_b,
        data={
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_ACCOUNT: account_b,
        },
        entry_id="entry_b",
    )
    entry_a.add_to_hass(hass)
    entry_b.add_to_hass(hass)

    migrated_entry_a = hass.config_entries.async_get_entry(entry_a.entry_id)
    migrated_entry_b = hass.config_entries.async_get_entry(entry_b.entry_id)
    assert migrated_entry_a is not None
    assert migrated_entry_b is not None

    assert await async_migrate_entry(hass, migrated_entry_a)
    assert await async_migrate_entry(hass, migrated_entry_b)
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    parent = entries[0]
    assert parent.version == CONFIG_ENTRY_VERSION
    assert parent.unique_id == slugify(TEST_USERNAME)
    assert CONF_ACCOUNT not in parent.data
    assert len(parent.subentries) == 0


async def test_migrate_v2_to_v3_clears_subentries(hass: HomeAssistant) -> None:
    """v2 account subentries are dropped; entry becomes v3 with no subentries."""
    sub_id = "01TESTSUBENTRY00000000001"
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id=slugify(TEST_USERNAME),
        source=SOURCE_USER,
        data={
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
        },
        subentries_data=(
            {
                "subentry_id": sub_id,
                "subentry_type": SUBENTRY_TYPE_ACCOUNT,
                "title": "Internet# 12345 | Phone# 01234567",
                "unique_id": TEST_ACCOUNT_SERIAL,
                "data": {CONF_ACCOUNT: TEST_ACCOUNT_SERIAL},
            },
        ),
    )
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)
    await hass.async_block_till_done()

    parent = hass.config_entries.async_get_entry(entry.entry_id)
    assert parent is not None
    assert parent.version == CONFIG_ENTRY_VERSION
    assert len(parent.subentries) == 0


@pytest.fixture(params=["auto", "legacy"])
def device_api(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """Run once with the installed registry API and once forcing the legacy path."""
    if request.param == "legacy":
        monkeypatch.setattr(
            migrate, "_supports_single_config_entry_devices", lambda: False
        )
    return str(request.param)


def _make_device(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    identifier: str,
    subentry_id: str | None = None,
) -> dr.DeviceEntry:
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        config_subentry_id=subentry_id,
        identifiers={("ogero", identifier)},
    )


@pytest.mark.usefixtures("device_api")
async def test_migrate_v2_to_v3_rehomes_device(hass: HomeAssistant) -> None:
    """The v2 device keeps its entry and gets the serial identifier."""
    sub_id = "01TESTSUBENTRY00000000001"
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        unique_id=slugify(TEST_USERNAME),
        source=SOURCE_USER,
        data={CONF_USERNAME: TEST_USERNAME, CONF_PASSWORD: TEST_PASSWORD},
        subentries_data=(
            {
                "subentry_id": sub_id,
                "subentry_type": SUBENTRY_TYPE_ACCOUNT,
                "title": "line",
                "unique_id": TEST_ACCOUNT_SERIAL,
                "data": {CONF_ACCOUNT: TEST_ACCOUNT_SERIAL},
            },
        ),
    )
    entry.add_to_hass(hass)
    device = _make_device(hass, entry, sub_id, sub_id)

    assert await async_migrate_entry(hass, entry)
    await hass.async_block_till_done()

    updated = dr.async_get(hass).async_get(device.id)
    assert updated is not None
    assert updated.identifiers == {(DOMAIN, TEST_ACCOUNT_SERIAL)}
    assert dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


@pytest.mark.usefixtures("device_api")
async def test_migrate_v1_merge_moves_device_to_parent(hass: HomeAssistant) -> None:
    """A v1 device moves onto the parent entry with the serial identifier."""
    parent = MockConfigEntry(
        domain=DOMAIN,
        version=CONFIG_ENTRY_VERSION,
        unique_id=slugify(TEST_USERNAME),
        data={CONF_USERNAME: TEST_USERNAME, CONF_PASSWORD: TEST_PASSWORD},
        entry_id="parent",
    )
    old = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id=TEST_ACCOUNT_SERIAL,
        data={
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_ACCOUNT: TEST_ACCOUNT_SERIAL,
        },
        entry_id="old",
    )
    parent.add_to_hass(hass)
    old.add_to_hass(hass)
    device = _make_device(hass, old, "old")

    assert await async_migrate_entry(hass, old)
    await hass.async_block_till_done()

    device_reg = dr.async_get(hass)
    updated = device_reg.async_get(device.id)
    assert updated is not None
    assert updated.identifiers == {(DOMAIN, TEST_ACCOUNT_SERIAL)}
    assert [d.id for d in dr.async_entries_for_config_entry(device_reg, "parent")] == [
        device.id
    ]


@pytest.mark.usefixtures("device_api")
async def test_migrate_v1_single_keeps_device(hass: HomeAssistant) -> None:
    """A lone v1 entry keeps its device (no remove of its own entry)."""
    old = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        unique_id=TEST_ACCOUNT_SERIAL,
        data={
            CONF_USERNAME: TEST_USERNAME,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_ACCOUNT: TEST_ACCOUNT_SERIAL,
        },
        entry_id="old",
    )
    old.add_to_hass(hass)
    device = _make_device(hass, old, "old")

    assert await async_migrate_entry(hass, old)
    await hass.async_block_till_done()

    device_reg = dr.async_get(hass)
    updated = device_reg.async_get(device.id)
    assert updated is not None
    assert updated.identifiers == {(DOMAIN, TEST_ACCOUNT_SERIAL)}
    assert [d.id for d in dr.async_entries_for_config_entry(device_reg, "old")] == [
        device.id
    ]


async def test_migrate_newer_version_raises(hass: HomeAssistant) -> None:
    """An entry from a newer integration version fails migration with an error."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=CONFIG_ENTRY_VERSION + 1,
        unique_id=slugify(TEST_USERNAME),
        data={CONF_USERNAME: TEST_USERNAME, CONF_PASSWORD: TEST_PASSWORD},
    )
    entry.add_to_hass(hass)

    with pytest.raises(ConfigEntryError):
        await async_migrate_entry(hass, entry)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR
