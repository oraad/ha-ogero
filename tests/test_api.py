"""Tests for Ogero API client helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pyogero.exceptions import (
    AuthenticationException,
    OgeroCommunicationError,
    OgeroParseError,
)

from custom_components.ogero.api import (
    Account,
    OgeroApiClient,
    OgeroApiClientAuthenticationError,
    OgeroApiClientCommunicationError,
    OgeroApiClientError,
    create_api_client,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_create_api_client_injects_websession(hass: HomeAssistant) -> None:
    """create_api_client uses Home Assistant shared aiohttp session."""
    mock_session = MagicMock()
    with patch(
        "custom_components.ogero.api.async_get_clientsession",
        return_value=mock_session,
    ) as get_session:
        client = create_api_client(hass, "user", "pass")

    get_session.assert_called_once_with(hass)
    assert client.ogero_client.session is mock_session


@pytest.fixture
def client() -> OgeroApiClient:
    """Return an API client whose underlying pyogero client is a mock."""
    api_client = OgeroApiClient("user", "pass", MagicMock())
    api_client.ogero_client = MagicMock()
    return api_client


async def _call(api_client: OgeroApiClient, method: str) -> object:
    if method == "login":
        return await api_client.async_login()
    if method == "accounts":
        return await api_client.async_get_accounts()
    if method == "bills":
        return await api_client.async_get_bills(Account("1", "2"))
    return await api_client.async_get_consumption(Account("1", "2"))


_PYOGERO_METHODS = {
    "login": "login",
    "accounts": "get_accounts",
    "bills": "get_bill_info",
    "consumption": "get_consumption_info",
}


@pytest.mark.parametrize("method", list(_PYOGERO_METHODS))
@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (AuthenticationException("bad login"), OgeroApiClientAuthenticationError),
        (OgeroCommunicationError("offline"), OgeroApiClientCommunicationError),
        (OgeroParseError("garbled"), OgeroApiClientError),
    ],
)
async def test_errors_are_mapped(
    client: OgeroApiClient,
    method: str,
    raised: Exception,
    expected: type[OgeroApiClientError],
) -> None:
    """Every client call maps pyogero errors to integration errors."""
    setattr(
        client.ogero_client,
        _PYOGERO_METHODS[method],
        AsyncMock(side_effect=raised),
    )

    with pytest.raises(expected) as exc_info:
        await _call(client, method)

    assert type(exc_info.value) is expected
    assert exc_info.value.__cause__ is raised
    # Message is the plain text of the original error, not a tuple repr.
    assert str(exc_info.value) == str(raised)


async def test_login_failure_is_not_logged_as_error(
    client: OgeroApiClient, caplog: pytest.LogCaptureFixture
) -> None:
    """The caller reports auth failures; the client must not log them twice."""
    client.ogero_client.login = AsyncMock(side_effect=AuthenticationException("bad"))

    with pytest.raises(OgeroApiClientAuthenticationError):
        await client.async_login()

    assert "Login failed" not in caplog.text
