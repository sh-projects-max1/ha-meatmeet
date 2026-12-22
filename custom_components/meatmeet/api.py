"""Meatmeet's RainMaker cloud API. Never logs tokens, codes, sessions or emails."""

from __future__ import annotations

from typing import Any

import logging

import aiohttp

from .const import BASE_URL

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=20)


class ApiError(Exception):
    """Network failure or a 5xx."""


class ApiAuthError(Exception):
    """The refresh token was refused: the user has to sign in again."""


class ApiRejected(Exception):
    """The cloud answered 4xx."""

    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


async def _send(session: aiohttp.ClientSession, method: str, path: str, **kw: Any) -> Any:
    try:
        # explicit: the shared session would otherwise wait up to 5 min and stall the 10 s polling
        async with session.request(method, f"{BASE_URL}{path}", timeout=TIMEOUT, **kw) as resp:
            if 400 <= resp.status < 500:
                raise ApiRejected(resp.status)
            resp.raise_for_status()
            return await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise ApiError(type(err).__name__) from err


async def request_code(session: aiohttp.ClientSession, email: str) -> str:
    """Ask Meatmeet to email a login code; returns the session to log in with."""
    data = await _send(session, "POST", "/login2", json={"user_name": email})
    return data["session"]


async def login_with_code(
    session: aiohttp.ClientSession, email: str, code: str, login_session: str
) -> str:
    """Returns the refresh token."""
    data = await _send(
        session,
        "POST",
        "/login2",
        json={"user_name": email, "verification_code": code, "session": login_session},
    )
    return data["refreshtoken"]


class MeatmeetApi:
    def __init__(
        self, session: aiohttp.ClientSession, email: str, refresh_token: str
    ) -> None:
        self._session = session
        self._email = email
        self.refresh_token = refresh_token
        self._access_token = ""

    async def refresh(self) -> None:
        try:
            data = await _send(
                self._session,
                "POST",
                "/login2",
                json={"user_name": self._email, "refreshtoken": self.refresh_token},
            )
        except ApiRejected as err:
            raise ApiAuthError from err
        self._access_token = data["accesstoken"]
        self.refresh_token = data.get("refreshtoken", self.refresh_token)

    async def _call(self, method: str, path: str, **kw: Any) -> Any:
        for attempt in (0, 1):
            try:
                return await _send(
                    self._session,
                    method,
                    path,
                    headers={"Authorization": self._access_token},
                    **kw,
                )
            except ApiRejected as err:
                if err.status not in (401, 403) or attempt:
                    raise
                await self.refresh()

    async def _get(self, path: str, **params: str) -> Any:
        return await self._call("GET", path, params=params)

    async def set_param(self, node_id: str, param: str, frame: str) -> None:
        await self._call(
            "PUT",
            "/user/nodes/params",
            params={"node_id": node_id},
            json={"Barbecue box": {param: frame}},
        )

    async def history(
        self, node_id: str, probe: int, start: int, end: int, start_id: str | None
    ) -> dict:
        """One page of a probe's readings, newest first."""
        params = {
            "node_id": node_id,
            "param_name": f"Probe_{probe}.Six sensor temp",
            "data_type": "string",
            "start_time": start,
            "end_time": end,
        }
        if start_id:
            params["start_id"] = start_id
        return await self._get("/user/nodes/simple_tsdata", **params)

    async def nodes(self) -> list[str]:
        return (await self._get("/user/nodes"))["nodes"]

    async def params(self, node_id: str) -> dict[str, dict[str, str]]:
        return await self._get("/user/nodes/params", node_id=node_id)

    async def connected(self, node_id: str) -> bool | None:
        """Best effort: the status endpoint is the RainMaker standard, unverified."""
        try:
            data = await self._get("/user/nodes/status", node_id=node_id)
            return bool(data["connectivity"]["connected"])
        except (ApiError, ApiRejected, KeyError, TypeError, AttributeError) as err:
            _LOGGER.debug("Connectivity unknown: %s", type(err).__name__)
            return None
