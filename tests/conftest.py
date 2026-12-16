"""Shared fixtures."""
from aiohttp import web
import pytest

from .test_bridge import FakeAnytype


@pytest.fixture
async def fake_server(aiohttp_server_factory):
    return await aiohttp_server_factory()


@pytest.fixture
def aiohttp_server_factory():
    servers = []

    async def make(fake: FakeAnytype | None = None):
        fake = fake or FakeAnytype()
        app = web.Application()
        app.router.add_post("/mcp/full", fake.handle)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]  # noqa: SLF001
        servers.append(runner)
        return fake, port

    yield make
    # cleanup handled by event loop close


