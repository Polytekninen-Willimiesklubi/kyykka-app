from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import patch

import aiohttp
import pytest
from heliclockter import datetime_utc

from bracket.database import database
from bracket.kyykka.rate_limit import ADMIN_LOGIN_LIMIT
from bracket.kyykka.schema import kyykka_rate_limit_events
from tests.integration_tests.api.shared import get_root_uvicorn_url
from tests.integration_tests.mocks import get_mock_user
from tests.integration_tests.sql import inserted_user

MAX = ADMIN_LOGIN_LIMIT.max_failures


@asynccontextmanager
async def clean_rate_limits() -> AsyncIterator[None]:
    await database.execute(kyykka_rate_limit_events.delete())
    try:
        # Behind one proxy, so each test can pick its client IP via X-Forwarded-For.
        with patch("bracket.kyykka.rate_limit.config.trusted_proxy_hops", 1):
            yield
    finally:
        await database.execute(kyykka_rate_limit_events.delete())


async def login(username: str, password: str, client_ip: str) -> tuple[int, dict[str, str]]:
    async with aiohttp.ClientSession() as session:
        async with session.post(
            get_root_uvicorn_url() + "token",
            data={"username": username, "password": password},
            headers={"X-Forwarded-For": client_ip},
        ) as resp:
            return resp.status, dict(resp.headers)


@pytest.mark.asyncio(loop_scope="session")
async def test_login_blocked_after_max_failures(
    startup_and_shutdown_uvicorn_server: None,
) -> None:
    async with clean_rate_limits():
        mock_user = get_mock_user()
        async with inserted_user(mock_user):
            for _ in range(MAX):
                status, _ = await login(mock_user.email, "wrong password", "198.51.100.1")
                assert status == 401

            # Blocked, even with the correct password.
            status, headers = await login(mock_user.email, "mypassword", "198.51.100.1")
            assert status == 429
            assert 0 < int(headers["Retry-After"]) <= ADMIN_LOGIN_LIMIT.window.total_seconds()

            # Another IP address is not affected.
            status, _ = await login(mock_user.email, "mypassword", "198.51.100.2")
            assert status == 200


@pytest.mark.asyncio(loop_scope="session")
async def test_successful_login_does_not_use_quota(
    startup_and_shutdown_uvicorn_server: None,
) -> None:
    async with clean_rate_limits():
        mock_user = get_mock_user()
        async with inserted_user(mock_user):
            for _ in range(MAX - 1):
                status, _ = await login(mock_user.email, "wrong password", "198.51.100.3")
                assert status == 401
            for _ in range(3):
                status, _ = await login(mock_user.email, "mypassword", "198.51.100.3")
                assert status == 200

            status, _ = await login(mock_user.email, "wrong password", "198.51.100.3")
            assert status == 401
            status, _ = await login(mock_user.email, "mypassword", "198.51.100.3")
            assert status == 429


@pytest.mark.asyncio(loop_scope="session")
async def test_failures_outside_window_expire(
    startup_and_shutdown_uvicorn_server: None,
) -> None:
    async with clean_rate_limits():
        expired = datetime_utc.now() - ADMIN_LOGIN_LIMIT.window
        for _ in range(MAX):
            await database.execute(
                kyykka_rate_limit_events.insert(),
                values={
                    "bucket": ADMIN_LOGIN_LIMIT.bucket,
                    "client_key": "198.51.100.4",
                    "created": expired,
                },
            )

        mock_user = get_mock_user()
        async with inserted_user(mock_user):
            status, _ = await login(mock_user.email, "mypassword", "198.51.100.4")
            assert status == 200

            # Recording a new failure prunes the expired ones.
            status, _ = await login(mock_user.email, "wrong password", "198.51.100.4")
            assert status == 401

        remaining = await database.fetch_val(
            "SELECT count(*) FROM kyykka_rate_limit_events WHERE client_key = '198.51.100.4'"
        )
        assert remaining == 1
