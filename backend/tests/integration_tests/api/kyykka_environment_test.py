from unittest.mock import patch

import aiohttp
import pytest

from tests.integration_tests.api.shared import get_root_uvicorn_url


async def get(endpoint: str) -> tuple[int, str | None, object]:
    async with aiohttp.ClientSession() as session:
        async with session.get(get_root_uvicorn_url() + endpoint) as resp:
            body = await resp.json() if resp.content_type == "application/json" else None
            return resp.status, resp.headers.get("X-Robots-Tag"), body


@pytest.mark.asyncio(loop_scope="session")
async def test_production_is_indexed_and_not_marked(
    startup_and_shutdown_uvicorn_server: None,
) -> None:
    status, robots, body = await get("kyykka/public/environment")
    assert status == 200
    assert body == {"data": {"test_environment": False}}
    assert robots is None


@pytest.mark.asyncio(loop_scope="session")
async def test_test_environment_is_hidden_from_search_engines(
    startup_and_shutdown_uvicorn_server: None,
) -> None:
    with patch("bracket.kyykka.environment.config.test_environment", True):
        status, robots, body = await get("kyykka/public/environment")
        assert status == 200
        assert body == {"data": {"test_environment": True}}
        assert robots == "noindex, nofollow"

        # Every response carries the header, also errors and other routes.
        for endpoint in ("kyykka/public/tournaments", "kyykka/public/tournaments/0/board"):
            _, robots, _ = await get(endpoint)
            assert robots == "noindex, nofollow", endpoint
