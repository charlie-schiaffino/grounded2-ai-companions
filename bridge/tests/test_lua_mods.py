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
# G2C_Recon
# ---------------------------------------------------------------------------

WORLD = """
local Actor = Game.class("Actor")
local Pawn = Game.class("Pawn", Actor)
local Controller = Game.class("AIController", Actor, {
    functions = { Game.func("MoveToActor", { Game.property("Goal", "ObjectProperty", Actor),
                                             Game.property("Radius", "FloatProperty") }) },
    properties = { Game.property("Blackboard", "ObjectProperty", Actor) },
})
local AntClass = Game.class("BP_Creature_Ant_C", Pawn, {
    functions = { Game.func("Harvest") },
    properties = { Game.property("Health", "FloatProperty"), Game.property("Target", "ObjectProperty") },
}, "BlueprintGeneratedClass")
Game.class("CreatureWidget", Actor)                      -- excluded by name
Game.class("BrokenCreature", Actor, { broken = true })   -- reflection throws
Game.class("Unrelated", Actor)                           -- no keyword
local PlayerClass = Game.class("BP_SurvivalPlayerCharacter_C", Pawn, nil, "BlueprintGeneratedClass")
local Component = Game.class("HealthComponent", Actor)
Game.statics = { ["/Script/Engine.Pawn"] = Pawn, ["/Script/Engine.ActorComponent"] = Component }

local KeyType = Game.object("KeyType", Game.class("BlackboardKeyType_Object", Actor))
local blackboardData = Game.object("BB_Ant", Game.class("BlackboardData", Actor), {
    Keys = { { EntryName = { ToString = function() return "TargetActor" end }, KeyType = KeyType } },
    Parent = Game.invalid,
})
local antController = Game.object("AntController_0", Controller, {
    BrainComponent = Game.object("Brain", Game.class("BehaviorTreeComponent", Actor)),
    Blackboard = Game.object("Blackboard", Game.class("BlackboardComponent", Actor),
        { BlackboardAsset = blackboardData }),
})

local player = Game.actor("Player_0", PlayerClass, { X = 0, Y = 0, Z = 0 })
player.components = { Game.object("Health", Component) }
player.Controller = Game.object("PC_0", Game.class("PlayerController", Actor))
Game.playerController = Game.object("PC_0", Game.class("PlayerController", Actor), { Pawn = player })

local PlayerState = Game.class("BP_SurvivalPlayerState_C", Actor, nil, "BlueprintGeneratedClass")
local function named(text) return function() return { ToString = function() return text end } end end
Game.kismet = { IsServer = function() return true end }
Game.playerStates = {
    Game.object("PS_0", PlayerState, { GetPlayerName = named("Host"), PawnPrivate = player }),
    Game.object("PS_1", PlayerState, { GetPlayerName = named("Guest"), PawnPrivate = Game.invalid }),
    Game.object("PS_2", PlayerState, {}),
}

Game.actor("Ant_Near", AntClass, { X = 300, Y = 400, Z = 0 }, { Controller = antController })
Game.actor("Ant_Idle", AntClass, { X = 100, Y = 0, Z = 0 }, { Controller = Game.invalid })
Game.actor("Ant_Far", AntClass, { X = 90000, Y = 0, Z = 0 })
Game.actor("Rock_1", Actor, { X = 10, Y = 0, Z = 0 })
Game.actor("NoLocation", Actor, nil)
"""


def test_recon_writes_world_and_class_dumps(tmp_path):
    target, runtime = install(tmp_path, "G2C_Recon")
    runtime.execute(WORLD)
    run_main(runtime, target)

    handled = runtime.eval("Game.commands.g2c_recon('g2c_recon', {}, { Log = function() end })")

    assert handled is True
    world = (target / "output" / "world.txt").read_text()
    assert "this computer hosts the world: true" in world
    assert "players: 3" in world
    assert "  player Host  state=BP_SurvivalPlayerState_C  pawn=BP_SurvivalPlayerCharacter_C" in world
    assert "  player Guest  state=BP_SurvivalPlayerState_C  pawn=none" in world
    assert "  player ?  state=BP_SurvivalPlayerState_C  pawn=none" in world
    assert "location: X=0 Y=0 Z=0" in world
    assert "comp Health: HealthComponent" in world
    assert "## Pawns within 5000 units (2)" in world
    assert world.index("Ant_Idle") < world.index("Ant_Near")  # nearest first
    assert "pawn BP_Creature_Ant_C /Game/Map.Ant_Near  (500 units away)" in world
    assert "control: AIController > Actor" in world
    assert "brain:   BehaviorTreeComponent" in world
    assert "key TargetActor: BlackboardKeyType_Object" in world
    assert "control: none" in world
    assert "Ant_Far" not in world and "NoLocation" not in world
    assert "## Actor classes within 5000 units (4 actors)" in world
    assert "    2  BP_Creature_Ant_C" in world and "    1  Actor" in world

    classes = (target / "output" / "classes.txt").read_text()
    assert "class BlueprintGeneratedClass /Script/Game.BP_Creature_Ant_C" in classes
    assert "  parents: Pawn > Actor" in classes
    assert "  fn   MoveToActor(Goal: ObjectProperty<Actor>, Radius: FloatProperty)" in classes
    assert "  prop Target: ObjectProperty\n" in classes  # inner class unavailable: plain kind
    assert "class Class /Script/Game.BrokenCreature" in classes  # listed even though reflection failed
    assert "CreatureWidget" not in classes and "Unrelated" not in classes

    printed = "".join(runtime.eval("table.concat(Game.printed)"))
    assert "world.txt written (4 actors nearby)" in printed
    assert "classes.txt written" in printed and "done; files are in" in printed


def test_recon_key_runs_without_a_world(tmp_path):
    target, runtime = install(tmp_path, "G2C_Recon")
    run_main(runtime, target)

    runtime.execute("Game.keys[1].run()")

    assert "No player pawn" in (target / "output" / "world.txt").read_text()
    assert "0 of 0 loaded classes matched" in (target / "output" / "classes.txt").read_text()


def test_recon_reports_an_unwritable_output_folder(tmp_path):
    target, runtime = install(tmp_path, "G2C_Recon")
    shutil.rmtree(target / "output")
    run_main(runtime, target)

    runtime.execute("Game.keys[1].run()")

    printed = runtime.eval("table.concat(Game.printed)")
    assert "world.txt failed" in printed and "classes.txt failed" in printed


def test_recon_warns_about_an_unknown_key(tmp_path):
    target, runtime = install(tmp_path, "G2C_Recon")
    config = target / "Scripts" / "config.lua"
    config.write_text(config.read_text().replace('key = "F8"', 'key = "F99"'))

    run_main(runtime, target)

    assert "unknown key 'F99'" in runtime.eval("table.concat(Game.printed)")
    assert runtime.eval("#Game.keys") == 0 and runtime.eval("Game.commands.g2c_recon ~= nil")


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
