"""Shared fixtures. Nothing here opens a network connection: the Claude client is a fake
and the Lua modules run in an embedded interpreter."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from lupa import lua54

REPO = Path(__file__).resolve().parents[2]
COMPANION_SCRIPTS = REPO / "mods" / "G2C_Companions" / "Scripts"


class FakeMessages:
    """Stands in for ``client.beta.messages``: records requests and replays queued results."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.results: list[Any] = []

    def create(self, **request: Any) -> Any:
        self.requests.append(request)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class FakeClient:
    def __init__(self) -> None:
        self.messages = FakeMessages()
        self.beta = SimpleNamespace(messages=self.messages)

    def queue(self, *results: Any) -> None:
        self.messages.results.extend(results)


def text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


def tool_block(name: str, **tool_input: Any) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", name=name, input=tool_input, id="toolu_test")


def response(*blocks: SimpleNamespace, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason)


@pytest.fixture
def client() -> FakeClient:
    return FakeClient()


@pytest.fixture
def lua() -> lua54.LuaRuntime:
    """A Lua 5.4 runtime (the version UE4SS embeds) that can ``require`` the mod's core modules."""
    runtime = lua54.LuaRuntime(unpack_returned_tuples=True)
    path = COMPANION_SCRIPTS.as_posix() + "/?.lua"
    runtime.execute(f"package.path = {path!r} .. ';' .. package.path")
    return runtime
