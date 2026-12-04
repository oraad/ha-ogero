"""Ogero API client wrapper."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib.metadata import PackageNotFoundError, version
from typing import TYPE_CHECKING, Any

from aiohttp import ClientError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from pyogero import exceptions as pyogero_exceptions
from pyogero.asyncio import Account as OgeroAccount
from pyogero.asyncio import AuthenticationException, BillInfo, ConsumptionInfo, Ogero
from pyogero.exceptions import OgeroCommunicationError, OgeroParseError

from .const import LOGGER

try:
    from pyogero._client import REAUTH_FAILED_MSG
except ImportError:  # pragma: no cover - library without the constant
    REAUTH_FAILED_MSG = "Re-authentication failed"

# pyogero >= 0.15 has dedicated exception types; older releases only have the
# message, so both are checked.
_REAUTH_FAILED_TYPES: tuple[type[Exception], ...] = tuple(
    t
    for t in (getattr(pyogero_exceptions, "ReauthenticationFailedError", None),)
    if t is not None
)
_INVALID_CREDENTIALS_TYPES: tuple[type[Exception], ...] = tuple(
    t
    for t in (getattr(pyogero_exceptions, "InvalidCredentialsError", None),)
    if t is not None
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    import aiohttp
    from homeassistant.core import HomeAssistant

# Ogero keeps one session per account, so a login from the website or the app
# invalidates ours. pyogero already logs in again once; these settings cover what
# happens when that is not enough.
SESSION_RETRY_DELAYS = (5.0, 15.0)  # seconds between attempts when the session dies
AUTH_FAILURE_THRESHOLD = 3  # distinct rejected polls before asking for reauth
AUTH_FAILURE_MIN_GAP = timedelta(minutes=5)  # failures closer than this count once
COOLDOWN_BASE = timedelta(seconds=30)
COOLDOWN_MAX = timedelta(minutes=10)


def _pyogero_version() -> str:
    """Return the installed pyogero version, if the library reports one."""
    try:
        return str(version("pyogero"))
    except PackageNotFoundError:
        return "unknown"


class OgeroApiClientError(Exception):
    """Exception to indicate a general API error."""


class OgeroApiClientCommunicationError(OgeroApiClientError):
    """Exception to indicate a communication error."""


class OgeroApiClientSessionError(OgeroApiClientCommunicationError):
    """
    The login or session was refused, but it is not (yet) a credentials problem.

    Raised while Ogero rejects a login (outage, maintenance, a competing login)
    until the rejection persists long enough to be treated as a real
    authentication failure.
    """


class OgeroApiClientAuthenticationError(OgeroApiClientError):
    """Exception to indicate an authentication error."""


@dataclass
class AuthFailureTracker:
    """
    Decide when repeated login rejections mean the credentials are wrong.

    A rejection only counts once per ``min_gap`` so several lines polled in the
    same cycle, or HA retrying setup in quick succession, are a single strike.
    """

    threshold: int = AUTH_FAILURE_THRESHOLD
    min_gap: timedelta = AUTH_FAILURE_MIN_GAP
    failures: int = 0
    last_failure: datetime | None = None

    def record_rejection(self, now: datetime) -> bool:
        """Record a rejected login; return True once it is a definite failure."""
        if self.last_failure is None or now - self.last_failure >= self.min_gap:
            self.failures += 1
            self.last_failure = now
        return self.failures >= self.threshold

    def reset(self) -> None:
        """Forget previous rejections after a successful request."""
        self.failures = 0
        self.last_failure = None


@dataclass
class Account:
    """Account class."""

    internet: str
    phone: str

    @property
    def serial(self) -> str:
        """Serial value from account."""
        return f"{self.internet}|{self.phone}"

    @staticmethod
    def deserialize(serial: str) -> Account:
        """Deserialize account."""
        internet, phone = serial.split("|", 1)
        return Account(internet=internet, phone=phone)

    def __str__(self) -> str:
        """To string."""
        if self.phone and self.internet:
            return f"Internet# {self.internet} | Phone# {self.phone}"
        if self.phone:
            return f"Phone# {self.phone}"
        if self.internet:
            return f"Internet# {self.internet}"
        return ""

    def __repr__(self) -> str:
        """To repr."""
        return self.__str__()


class AccountMapper:
    """Map between integration and pyogero account types."""

    @staticmethod
    def to_ogero(account: Account | None) -> OgeroAccount | None:
        """Map Account to OgeroAccount."""
        if account is None:
            return None

        return OgeroAccount(phone=account.phone, internet=account.internet)

    @staticmethod
    def from_ogero(account: OgeroAccount) -> Account:
        """Map OgeroAccount to Account."""
        return Account(internet=account.internet, phone=account.phone)


def create_api_client(
    hass: HomeAssistant,
    username: str,
    password: str,
    *,
    auth_tracker: AuthFailureTracker | None = None,
) -> OgeroApiClient:
    """
    Create an API client using the Home Assistant aiohttp session.

    Without ``auth_tracker`` a rejected login is reported immediately, which is
    what the config flow needs. A running entry passes a tracker so transient
    rejections do not start a reauthentication.
    """
    return OgeroApiClient(
        username=username,
        password=password,
        session=async_get_clientsession(hass),
        auth_tracker=auth_tracker,
    )


class OgeroApiClient:
    """
    Ogero API Client.

    Every request is serialized: Ogero allows a single session per account, so
    two concurrent logins (one per line coordinator) would invalidate each other.
    """

    def __init__(
        self,
        username: str,
        password: str,
        session: aiohttp.ClientSession,
        *,
        auth_tracker: AuthFailureTracker | None = None,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    ) -> None:
        """Initialize the client."""
        self.ogero_client = Ogero(username, password, session)
        self._tracker = auth_tracker
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._cooldown_until: datetime | None = None
        self._cooldown_failures = 0
        self._last_error: OgeroApiClientError | None = None
        self._last_rejection: dict[str, Any] | None = None

    async def async_login(self) -> bool:
        """Login to the API."""
        return bool(await self._request("login"))

    async def async_get_accounts(self) -> list[Account]:
        """Get user linked accounts."""
        accounts = await self._request("get_accounts")
        return [AccountMapper.from_ogero(account) for account in accounts]

    async def async_get_bills(self, account: Account) -> BillInfo:
        """Get account bills."""
        return await self._request("get_bill_info", AccountMapper.to_ogero(account))

    async def async_get_consumption(self, account: Account) -> ConsumptionInfo:
        """Get account consumption."""
        return await self._request(
            "get_consumption_info", AccountMapper.to_ogero(account)
        )

    async def _request(self, method: str, *args: Any) -> Any:
        """Run a pyogero call serialized, with outage and session handling."""
        async with self._lock:
            if (
                self._tracker is not None
                and self._cooldown_until is not None
                and dt_util.utcnow() < self._cooldown_until
                and self._last_error is not None
            ):
                # Do not hammer a service that just failed (e.g. one failing poll
                # per line in the same cycle); fail the same way without a request.
                raise self._last_error
            attempt = 0
            while True:
                try:
                    result = await getattr(self.ogero_client, method)(*args)
                except AuthenticationException as ex:
                    if (
                        self._tracker is not None
                        and str(ex) == REAUTH_FAILED_MSG
                        and attempt < len(SESSION_RETRY_DELAYS)
                    ):
                        # Login worked but the session died again: someone else
                        # is logging in. Wait it out; this is not a bad password.
                        await self._sleep(SESSION_RETRY_DELAYS[attempt])
                        attempt += 1
                        continue
                    raise self._on_auth_failure(ex) from ex
                except (
                    OgeroCommunicationError,
                    ClientError,
                    TimeoutError,
                    OSError,
                ) as ex:
                    raise self._on_failure(
                        OgeroApiClientCommunicationError(str(ex) or type(ex).__name__)
                    ) from ex
                except (
                    OgeroParseError,
                    json.JSONDecodeError,
                    KeyError,
                    ValueError,
                ) as ex:
                    # An outage page or an unexpected payload, not a credentials issue.
                    raise self._on_failure(
                        OgeroApiClientError(str(ex) or type(ex).__name__)
                    ) from ex
                self._on_success()
                return result

    def connection_diagnostics(self) -> dict[str, Any]:
        """
        Return the sign-in state: strikes, back-off and the last rejection.

        Explains why a reauthentication was (or was not) requested; contains no
        credentials.
        """
        tracker = self._tracker
        return {
            "pyogero_version": _pyogero_version(),
            "rejected_login_strikes": tracker.failures if tracker else None,
            "strikes_before_reauth": tracker.threshold if tracker else None,
            "last_strike": tracker.last_failure.isoformat()
            if tracker and tracker.last_failure
            else None,
            "backoff_until": self._cooldown_until.isoformat()
            if self._cooldown_until
            else None,
            "last_error": f"{type(self._last_error).__name__}: {self._last_error}"
            if self._last_error
            else None,
            "last_rejection": self._last_rejection,
        }

    def _on_success(self) -> None:
        if self._tracker is not None:
            self._tracker.reset()
        self._cooldown_until = None
        self._cooldown_failures = 0
        self._last_error = None

    def _on_failure(self, error: OgeroApiClientError) -> OgeroApiClientError:
        """Remember a failure and back off before the next login attempt."""
        self._cooldown_failures += 1
        delay = min(COOLDOWN_BASE * 2 ** (self._cooldown_failures - 1), COOLDOWN_MAX)
        self._cooldown_until = dt_util.utcnow() + delay
        self._last_error = error
        return error

    def _on_auth_failure(self, ex: AuthenticationException) -> OgeroApiClientError:
        """Classify a refused login or a session that could not be renewed."""
        message = str(ex)
        if self._tracker is None:
            return OgeroApiClientAuthenticationError(message)
        if isinstance(ex, _REAUTH_FAILED_TYPES) or message == REAUTH_FAILED_MSG:
            return self._on_failure(OgeroApiClientSessionError(message))
        now = dt_util.utcnow()
        code = getattr(ex, "code", None)
        self._last_rejection = {
            "at": now.isoformat(),
            "code": code,
            "message": message,
            "invalid_credentials": isinstance(ex, _INVALID_CREDENTIALS_TYPES),
        }
        if self._tracker.record_rejection(now):
            return OgeroApiClientAuthenticationError(message)
        LOGGER.warning(
            "Ogero rejected the login (%s/%s before reauthentication is requested): "
            "%s (code %s)",
            self._tracker.failures,
            self._tracker.threshold,
            message,
            code,
        )
        return self._on_failure(OgeroApiClientSessionError(message))
