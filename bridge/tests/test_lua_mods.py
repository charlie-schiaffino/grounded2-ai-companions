"""Runs the game-facing Lua scripts against a stand-in for UE4SS (tests/lua_stubs/game.lua).

These cannot prove the mods work in the real game, but they do prove the scripts load,
survive objects that fail, and read and write the files they promise.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from conftest import REPO
from lupa import lua54

from g2c_bridge.mailbox import Mailbox

STUBS = Path(__file__).parent / "lua_stubs"
MODS = REPO / "mods"


@pytest.mark.parametrize("script", sorted(MODS.rglob("*.lua")), ids=lambda p: p.relative_to(MODS).as_posix())
def test_every_script_compiles(script):
    runtime = lua54.LuaRuntime()
    compile_error = runtime.eval(
        "function(source, name) local _, problem = load(source, name) return problem or '' end"
    )

    assert compile_error(script.read_text(encoding="utf-8"), script.name) == ""


def install(tmp_path, mod):
    """Copies a mod into a temporary folder, as the install script does, and returns a runtime for it."""
    target = tmp_path / mod
    shutil.copytree(MODS / mod, target)
    runtime = lua54.LuaRuntime(unpack_returned_tuples=True)
    runtime.execute(f"package.path = {STUBS.as_posix() + '/?.lua'!r} .. ';' .. package.path")
    runtime.execute('Game = require("game")')
    return target, runtime


def run_main(runtime, target):
    runtime.globals().main_path = (target / "Scripts" / "main.lua").as_posix()
    runtime.execute("assert(loadfile(main_path))()")


# ---------------------------------------------------------------------------
# G2C_Companions
# ---------------------------------------------------------------------------


@pytest.fixture
def companions(tmp_path):
    target, runtime = install(tmp_path, "G2C_Companions")
    runtime.execute(
        """
        local Pawn = Game.class("Pawn")
        local player = Game.actor("Player_0", Pawn, { X = 1, Y = 2, Z = 3 })
        Game.playerController = Game.object("PC_0", Game.class("PlayerController"), { Pawn = player })
        function console(...) return Game.commands.g2c("g2c", { ... }, { Log = function() end }) end
        function tick() for _, loop in ipairs(Game.loops) do loop.run() end end
        """
    )
    run_main(runtime, target)
    return target, runtime, Mailbox(target / "ipc", skip_existing=False)


def test_chat_goes_out_and_orders_come_back(companions):
    target, runtime, bridge = companions

    assert runtime.eval('console("say", "follow", "me")') is True
    assert bridge.read_outbox() == [{"type": "chat", "text": "follow me", "seq": 1}]

    bridge.send({"type": "say", "text": "On my way!"})
    bridge.send({"type": "order", "id": "id-1", "companion": "Scout", "action": "follow", "params": {}})
    bridge.send({"type": "order", "id": "id-2", "companion": "Scout", "action": "explode", "params": {}})
    bridge.send({"type": "surprise"})
    with (target / "ipc" / "inbox.jsonl").open("ab") as file:
        file.write(b"not json\n")
    runtime.execute("tick()")

    assert bridge.read_outbox() == [
        {"type": "order_accepted", "id": "id-1", "action": "follow", "companions": 1, "seq": 2},
        {"type": "order_rejected", "id": "id-2", "reason": "unknown action", "seq": 3},
    ]
    assert bridge.read_state()["companions"] == [{"name": "Scout", "task": "following", "params": {}}]
    assert bridge.read_state()["player"] == {"location": {"x": 1, "y": 2, "z": 3}}
    log = (target / "log.txt").read_text()
    assert "On my way!" in log and "order rejected (bridge): unknown action" in log
    assert "1 unreadable line(s) in inbox.jsonl" in log


def test_console_orders_and_status(companions):
    target, runtime, bridge = companions

    runtime.execute('console("order", "guard", "radius_m=8")')
    runtime.execute('console("order", "guard", "radius_m=800")')
    runtime.execute('console("status")')
    runtime.execute('console("dance")')

    assert [message["type"] for message in bridge.read_outbox()] == ["order_accepted", "order_rejected"]
    log = (target / "log.txt").read_text()
    assert "Scout: guarding" in log
    assert "usage: g2c say <message> | g2c order" in log


def test_state_is_written_without_a_loaded_world(companions):
    _, runtime, bridge = companions
    runtime.execute("Game.playerController = nil; tick()")

    assert bridge.read_state()["player"] == {}


def test_a_failing_loop_is_logged_not_raised(companions):
    target, runtime, _ = companions
    (target / "ipc" / "inbox.jsonl").write_bytes(json.dumps({"type": "say", "text": 5}).encode() + b"\n")
    runtime.execute('os.remove = function() error("disk gone") end; tick()')

    assert "ERROR: state: " in (target / "log.txt").read_text()
