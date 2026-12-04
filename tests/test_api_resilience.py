"""
Resilience of the API client against single-session logins and outages.

Ogero allows one session per account: any new login (browser, app, or a second
poll of this integration) invalidates the previous session. These tests drive the
real pyogero client against a fake single-session server.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import ClientConnectionError
from pyogero import exceptions as pyogero_exceptions
from pyogero.const import API_ENDPOINTS

from custom_components.ogero import api
from custom_components.ogero.api import (
    Account,
    AuthFailureTracker,
    OgeroApiClient,
    OgeroApiClientAuthenticationError,
    OgeroApiClientCommunicationError,
    OgeroApiClientError,
    OgeroApiClientSessionError,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from freezegun.api import FrozenDateTimeFactory

LOGIN_REQUIRED = (
    b'<script language="javascript">window.location='
    b'"login.logout.php?error=You are required to login to access this section";'
    b"</script>"
)
ACCOUNT = Account(internet="12345", phone="01234567")


class _Response:
    def __init__(self, status: int, content_type: str, body: bytes) -> None:
        self.status = status
        self.content_type = content_type
        self._body = body

    async def read(self) -> bytes:
        return self._body


class FakeOgeroServer:
    """Single-session Ogero stand-in speaking just enough HTTP for pyogero."""

    def __init__(self) -> None:
        """Start with no session."""
        self.session_id: str | None = None
        self.logins = 0
        self.in_flight = 0
        self.max_in_flight = 0
        self.login_error: Exception | None = None
        self.login_rejection: str | None = None
        self.login_rejection_code: str | int | None = None
        self.always_invalid_session = False
        self.get_error: Exception | None = None
        self.yield_in_request = True

    def browser_login(self) -> None:
        """Another client logs in, invalidating our session."""
        self.logins += 1
        self.session_id = f"browser-{self.logins}"

    @asynccontextmanager
    async def post(self, _url: str, **_kwargs: Any) -> AsyncIterator[_Response]:
        """Handle a login request."""
        self.logins += 1
        if self.login_error is not None:
            raise self.login_error
        if self.login_rejection is not None:
            error: dict[str, Any] = {"message": self.login_rejection}
            if self.login_rejection_code is not None:
                error["code"] = self.login_rejection_code
            body = json.dumps({"error": error}).encode()
            yield _Response(400, "application/json", body)
            return
        self.session_id = f"session-{self.logins}"
        yield _Response(
            200, "application/json", json.dumps({"SessionID": self.session_id}).encode()
        )

    @asynccontextmanager
    async def get(self, url: str, **_kwargs: Any) -> AsyncIterator[_Response]:
        """Handle an authenticated page request."""
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            if self.yield_in_request:
                await asyncio.sleep(0)
            if self.get_error is not None:
                raise self.get_error
            valid = (
                not self.always_invalid_session
                and self.session_id is not None
                and f"SessionID={self.session_id}&" in url
            )
            if not valid:
                yield _Response(200, "text/html", LOGIN_REQUIRED)
                return
            yield _Response(200, "text/html", b"<html></html>")
        finally:
            self.in_flight -= 1


@pytest.fixture
def server() -> FakeOgeroServer:
    """Return a fake single-session server."""
    return FakeOgeroServer()


def _client(
    server: FakeOgeroServer,
    tracker: AuthFailureTracker | None = None,
    sleep: AsyncMock | None = None,
    password: str = "pass",  # noqa: S107 - test credential
) -> OgeroApiClient:
    client = OgeroApiClient(
        "user",
        password,
        server,  # type: ignore[arg-type]
        auth_tracker=tracker,
        sleep=sleep or AsyncMock(),
    )

    async def _get_accounts(account: Any = None) -> list:
        # Parsing is not under test: the fake server returns an empty page.
        await client.ogero_client.request_get(API_ENDPOINTS["dashboard"], account)
        return []

    client.ogero_client.get_accounts = _get_accounts  # type: ignore[method-assign]
    return client


async def _poll(client: OgeroApiClient) -> None:
    await client.async_get_accounts()


async def test_requests_are_serialized(server: FakeOgeroServer) -> None:
    """Concurrent coordinators never overlap, so logins cannot invalidate each other."""
    client = _client(server)

    await asyncio.gather(*(_poll(client) for _ in range(4)))

    assert server.max_in_flight == 1
    assert server.logins == 1


async def test_browser_login_recovers_without_auth_error(
    server: FakeOgeroServer,
) -> None:
    """A login elsewhere is healed silently by one re-login."""
    client = _client(server, AuthFailureTracker())
    await _poll(client)
    server.browser_login()

    await _poll(client)

    assert server.session_id is not None
    assert server.session_id.startswith("session-")


async def test_session_contention_is_not_an_auth_failure(
    server: FakeOgeroServer,
) -> None:
    """Re-login succeeding but the session dying again never asks for reauth."""
    server.always_invalid_session = True
    tracker = AuthFailureTracker()
    sleep = AsyncMock()
    client = _client(server, tracker, sleep)

    for _ in range(5):
        with pytest.raises(OgeroApiClientSessionError):
            await _poll(client)
    assert tracker.failures == 0
    assert sleep.await_count > 0


async def test_login_rejection_needs_repeated_failures(
    server: FakeOgeroServer, freezer: FrozenDateTimeFactory
) -> None:
    """Only persistent rejection across several poll cycles asks for reauth."""
    server.login_rejection = "Invalid username or password"
    client = _client(server, AuthFailureTracker())

    for _ in range(2):
        with pytest.raises(OgeroApiClientSessionError):
            await _poll(client)
        freezer.tick(timedelta(hours=1))

    with pytest.raises(OgeroApiClientAuthenticationError):
        await _poll(client)


async def test_rejections_within_one_cycle_count_once(
    server: FakeOgeroServer, freezer: FrozenDateTimeFactory
) -> None:
    """Several lines polling in the same cycle are a single failure."""
    server.login_rejection = "Invalid username or password"
    tracker = AuthFailureTracker()
    client = _client(server, tracker)

    for _ in range(6):
        with pytest.raises(OgeroApiClientError):
            await _poll(client)
        freezer.tick(timedelta(seconds=45))

    assert tracker.failures == 1


async def test_success_resets_failures(
    server: FakeOgeroServer, freezer: FrozenDateTimeFactory
) -> None:
    """A good login clears the failure history."""
    tracker = AuthFailureTracker()
    client = _client(server, tracker)
    server.login_rejection = "Maintenance"
    with pytest.raises(OgeroApiClientSessionError):
        await _poll(client)
    assert tracker.failures == 1

    server.login_rejection = None
    freezer.tick(timedelta(hours=1))
    await _poll(client)

    assert tracker.failures == 0


async def test_cooldown_skips_login_hammering(
    server: FakeOgeroServer, freezer: FrozenDateTimeFactory
) -> None:
    """After a failure, requests in the same cycle do not hit the server again."""
    server.login_error = ClientConnectionError("down")
    client = _client(server, AuthFailureTracker())

    with pytest.raises(OgeroApiClientCommunicationError):
        await _poll(client)
    logins = server.logins
    with pytest.raises(OgeroApiClientCommunicationError):
        await _poll(client)
    assert server.logins == logins

    freezer.tick(timedelta(minutes=30))
    server.login_error = None
    await _poll(client)
    assert server.logins == logins + 1


@pytest.mark.parametrize(
    "error",
    [TimeoutError("slow"), OSError("reset"), ClientConnectionError("down")],
)
async def test_transport_errors_are_communication_errors(
    server: FakeOgeroServer, error: Exception
) -> None:
    """Timeouts and socket errors are outages, not unexpected exceptions."""
    server.login_error = error
    client = _client(server, AuthFailureTracker())

    with pytest.raises(OgeroApiClientCommunicationError):
        await _poll(client)


@pytest.mark.parametrize("payload", [b"<html>maintenance</html>", b"{}"])
async def test_garbled_login_is_a_client_error(payload: bytes) -> None:
    """A maintenance page or odd JSON on login is not an auth failure."""
    client = OgeroApiClient(
        "user", "pass", MagicMock(), auth_tracker=AuthFailureTracker()
    )
    client.ogero_client.login = AsyncMock(  # type: ignore[method-assign]
        side_effect=json.JSONDecodeError("x", "y", 0)
        if payload.startswith(b"<")
        else KeyError("SessionID")
    )

    with pytest.raises(OgeroApiClientError) as exc:
        await client.async_login()

    assert not isinstance(exc.value, OgeroApiClientAuthenticationError)


async def test_strict_client_reports_rejection_immediately(
    server: FakeOgeroServer,
) -> None:
    """Config flow validation (no tracker) still fails on the first rejection."""
    server.login_rejection = "Invalid username or password"
    client = _client(server, tracker=None)

    with pytest.raises(OgeroApiClientAuthenticationError):
        await client.async_login()


async def test_contention_is_recognised_by_message_on_older_pyogero(
    server: FakeOgeroServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without pyogero's dedicated exception the message still identifies it."""
    monkeypatch.setattr(api, "_REAUTH_FAILED_TYPES", ())
    server.always_invalid_session = True
    tracker = AuthFailureTracker()
    client = _client(server, tracker)

    with pytest.raises(OgeroApiClientSessionError):
        await _poll(client)

    assert tracker.failures == 0


async def test_connection_diagnostics_explain_a_rejection(
    server: FakeOgeroServer,
) -> None:
    """The diagnostics show the strike, Ogero's message and the back-off."""
    server.login_rejection = "Wrong username/password combination"
    tracker = AuthFailureTracker()
    client = _client(server, tracker, password="s3cr3t-pw")  # noqa: S106 - test credential

    with pytest.raises(OgeroApiClientSessionError):
        await _poll(client)
    info = client.connection_diagnostics()

    assert info["rejected_login_strikes"] == 1
    assert info["strikes_before_reauth"] == tracker.threshold
    assert info["backoff_until"] is not None
    assert info["last_error"].startswith("OgeroApiClientSessionError")
    assert info["last_rejection"]["message"] == "Wrong username/password combination"
    assert "s3cr3t-pw" not in json.dumps(info)


@pytest.mark.skipif(
    not hasattr(pyogero_exceptions, "InvalidCredentialsError"),
    reason="needs pyogero with error codes (>= 0.15)",
)
async def test_connection_diagnostics_include_the_ogero_error_code(
    server: FakeOgeroServer,
) -> None:
    """With a newer pyogero the code and the credentials verdict are recorded."""
    server.login_rejection = "Wrong username/password combination"
    server.login_rejection_code = "2002"
    client = _client(server, AuthFailureTracker())

    with pytest.raises(OgeroApiClientSessionError):
        await _poll(client)
    rejection = client.connection_diagnostics()["last_rejection"]

    assert rejection["code"] == "2002"
    assert rejection["invalid_credentials"] is True


def test_connection_diagnostics_without_tracker() -> None:
    """A strict client (config flow) reports empty state."""
    client = OgeroApiClient("user", "pass", MagicMock())
    info = client.connection_diagnostics()
    assert info["rejected_login_strikes"] is None
    assert info["last_rejection"] is None
    assert info["backoff_until"] is None
