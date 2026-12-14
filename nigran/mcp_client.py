"""Synchronous MCP client used by the agents.

The agents run in normal (synchronous) Python, while the MCP SDK is async. This
class starts the Nigran MCP server as a subprocess (stdio transport) once, keeps the
session open on a background event loop, and offers a blocking `call(tool, **args)`.
Every call is logged so the UI can show the tool-call trace.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from concurrent.futures import Future

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from . import config


class MCPRegulatoryClient:
    transport = "MCP (stdio)"

    def __init__(self, timeout: float = 120.0):
        self.timeout = timeout
        self.log: list[dict] = []
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True, name="mcp-client")
        self._thread.start()
        self._ready: Future = Future()
        self._stop: asyncio.Event | None = None
        self._client: Client | None = None
        asyncio.run_coroutine_threadsafe(self._main(), self._loop)
        self._ready.result(timeout=timeout)  # raises if the server failed to start
        self.tools = self._run(self._client.list_tools()).tools

    async def _main(self):
        params = StdioServerParameters(command=sys.executable, args=["-m", "nigran.mcp_server"],
                                       cwd=str(config.ROOT), env={"PYTHONIOENCODING": "utf-8"})
        self._stop = asyncio.Event()
        try:
            async with Client(params, read_timeout_seconds=self.timeout) as client:
                self._client = client
                self._ready.set_result(True)
                await self._stop.wait()
        except BaseException as e:  # noqa: BLE001
            if not self._ready.done():
                self._ready.set_exception(e)

    def _run(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout=self.timeout)

    def call(self, name: str, **kwargs) -> dict:
        args = {k: v for k, v in kwargs.items() if v is not None}
        t0 = time.perf_counter()
        res = self._run(self._client.call_tool(name, args))
        ms = (time.perf_counter() - t0) * 1000
        text = "".join(getattr(c, "text", "") for c in res.content)
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = {"text": text}
        if res.is_error:
            data = {"error": text}
        self.log.append({"tool": name, "args": args, "ms": round(ms, 1)})
        return data

    def close(self):
        if self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)


def connect(prefer_mcp: bool = True):
    """Return an MCP client, or the in-process tools if MCP cannot start."""
    if prefer_mcp:
        try:
            return MCPRegulatoryClient()
        except Exception as e:  # noqa: BLE001
            print(f"[nigran] MCP server unavailable ({e}); using in-process tools.", file=sys.stderr)
    from .regtools import LocalRegulatoryTools
    return LocalRegulatoryTools()
