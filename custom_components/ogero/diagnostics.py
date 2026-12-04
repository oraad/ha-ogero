"""Diagnostics support for Ogero."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypedDict, cast

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

from .const import CONF_DISABLED_ACCOUNTS, DOMAIN, VERSION

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import OgeroCoordinatorData
    from .data import OgeroConfigEntry

TO_REDACT = {
    CONF_PASSWORD,
    CONF_USERNAME,
}


REDACTED = "**REDACTED**"
_NUMBER_RE = re.compile(r"\d{3,}")


def _mask_number(number: str) -> str:
    """Mask a phone/internet number, keeping only the last two characters."""
    return "*" * max(len(number) - 2, 0) + number[-2:]


def _mask_serial(serial: str) -> str:
    """Mask both numbers of an ``internet|phone`` account serial."""
    return "|".join(_mask_number(part) for part in serial.split("|"))


def _scrub_text(text: str, secrets: set[str]) -> str:
    """Remove credentials and line numbers from free text such as exceptions."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, REDACTED)
    return _NUMBER_RE.sub(lambda match: _mask_number(match.group()), text)


def _mask_bills(bills: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep the bill period and status, drop the amounts."""
    return [
        {**bill, "amount": REDACTED} if "amount" in bill else bill for bill in bills
    ]


class OgeroAccountDiagnostics(TypedDict, total=False):
    """Diagnostics payload for one account line."""

    account_serial: str
    last_update_success: bool | None
    last_exception: str | None
    data: dict[str, object] | None


class OgeroDiagnosticsPayload(TypedDict):
    """Diagnostics payload for the integration."""

    domain: str
    integration_version: str
    options: dict[str, object]
    connection: dict[str, object]
    accounts: list[OgeroAccountDiagnostics]


def _coordinator_data_dict(data: OgeroCoordinatorData) -> dict[str, object]:
    """Return coordinator data with bill amounts removed."""
    return {
        "quota": data.quota,
        "usage": data.usage,
        "speed": data.speed,
        "total_consumption": data.total_consumption,
        "extra_consumption": data.extra_consumption,
        "last_update": data.last_update,
        "outstanding_balance": data.outstanding_balance,
        "unpaid_bills": _mask_bills(data.unpaid_bills),
        "has_unpaid_bills": data.has_unpaid_bills,
        "has_extra_consumption": data.has_extra_consumption,
    }


def _masked_options(entry: OgeroConfigEntry) -> dict[str, object]:
    """Return options with account serials masked."""
    options: dict[str, object] = dict(entry.options)
    disabled = options.get(CONF_DISABLED_ACCOUNTS)
    if isinstance(disabled, list):
        options[CONF_DISABLED_ACCOUNTS] = [_mask_serial(str(x)) for x in disabled]
    return options


def _connection_diagnostics(runtime: object, secrets: set[str]) -> dict[str, object]:
    """Return the client's sign-in state with free text scrubbed."""
    client = getattr(runtime, "client", None)
    if client is None or not hasattr(client, "connection_diagnostics"):
        return {}
    info: dict[str, object] = dict(client.connection_diagnostics())
    if isinstance(info.get("last_error"), str):
        info["last_error"] = _scrub_text(str(info["last_error"]), secrets)
    rejection = info.get("last_rejection")
    if isinstance(rejection, dict):
        info["last_rejection"] = {
            key: _scrub_text(value, secrets) if isinstance(value, str) else value
            for key, value in rejection.items()
        }
    return info


async def async_get_config_entry_diagnostics(
    _hass: HomeAssistant, entry: OgeroConfigEntry
) -> OgeroDiagnosticsPayload:
    """Return diagnostics for a config entry."""
    runtime = entry.runtime_data
    secrets = {str(entry.data.get(key, "")) for key in TO_REDACT}
    accounts: list[OgeroAccountDiagnostics] = []

    for account_key, coordinator in runtime.coordinators.items():
        accounts.append(
            {
                "account_serial": _mask_serial(account_key),
                "last_update_success": coordinator.last_update_success,
                "last_exception": _scrub_text(repr(coordinator.last_exception), secrets)
                if coordinator.last_exception
                else None,
                "data": _coordinator_data_dict(coordinator.data)
                if coordinator.data
                else None,
            }
        )

    return cast(
        "OgeroDiagnosticsPayload",
        async_redact_data(
            {
                "domain": DOMAIN,
                "integration_version": VERSION,
                "options": _masked_options(entry),
                "connection": _connection_diagnostics(runtime, secrets),
                "accounts": accounts,
            },
            TO_REDACT,
        ),
    )
