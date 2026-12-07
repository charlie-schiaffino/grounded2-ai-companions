"""Runs the G2C_Recon mod against the UE4SS stand-in and checks the files it writes."""
# ruff: noqa: E501  (the embedded Lua world reads better with one declaration per line)

from __future__ import annotations

import shutil

from test_lua_mods import install, run_main

WORLD = """
local function text(value) return { ToString = function() return value end } end
local function named(value) return function() return text(value) end end

local Actor = Game.class("Actor", nil, { module = "Engine" })
local Pawn = Game.class("Pawn", Actor, { module = "Engine" })
local AIController = Game.class("AIController", Actor, {
    module = "AIModule",
    functions = { Game.func("MoveToActor", { Game.property("Goal", "ObjectProperty", Actor) }) },
})
local Vector = Game.class("Vector", nil, { module = "CoreUObject" })
local BehaviorTree = Game.class("BehaviorTree", Actor, { module = "AIModule" })
local HarvestComponent = Game.class("HarvestComponent", Actor, {
    functions = { Game.func("StartHarvest", { Game.property("Node", "ObjectProperty", Actor) }) },
})
local SurvivalAIController = Game.class("SurvivalAIController", AIController, {
    functions = { Game.func("SetFollowTarget", { Game.property("Target", "ObjectProperty", Actor),
                                                 Game.property("Distance", "FloatProperty") }) },
    properties = {
        Game.property("BehaviorTree", "ObjectProperty", BehaviorTree),
        Game.property("Unset", "ObjectProperty", Actor),
        Game.property("Speed", "FloatProperty"),
        Game.property("Waypoints", "ArrayProperty", Game.property("Item", "StructProperty", Vector)),
    },
})
local AntAI = Game.class("BP_AntAI_C", SurvivalAIController, nil, "BlueprintGeneratedClass")
local AntClass = Game.class("BP_Creature_Ant_C", Pawn, {
    functions = { Game.func("Harvest") },
    properties = { Game.property("Health", "FloatProperty"),
                   Game.property("Harvester", "ObjectProperty", HarvestComponent),
                   Game.property("Target", "ObjectProperty") },
}, "BlueprintGeneratedClass")
Game.class("CreatureWidget", Actor)                      -- excluded by name
Game.class("BrokenCreature", Actor, { broken = true })   -- reflection throws
Game.class("Unrelated", Actor)                           -- no keyword
local PlayerClass = Game.class("BP_SurvivalPlayerCharacter_C", Pawn, nil, "BlueprintGeneratedClass")
Game.statics = { ["/Script/Engine.Pawn"] = Pawn }

local behaviorEnum = {
    IsValid = function() return true end,
    GetFName = function() return text("EBehaviorType") end,
    ForEachName = function(_, callback)
        if callback(text("Idle"), 0) ~= nil then return end
        callback(text("Follow"), 2)
    end,
}
local function keyType(kind, fields) return Game.object("Key", Game.class(kind, Actor, { module = "AIModule" }), fields) end
local blackboardData = Game.object("BB_Ant", Game.class("BlackboardData", Actor, { module = "AIModule" }), {
    Keys = {
        { EntryName = text("TargetActor"), KeyType = keyType("BlackboardKeyType_Object") },
        { EntryName = text("BehaviorType"), KeyType = keyType("BlackboardKeyType_Enum", { EnumType = behaviorEnum }) },
        { EntryName = text("IsAngry"), KeyType = keyType("BlackboardKeyType_Bool") },
        { EntryName = text("Home"), KeyType = keyType("BlackboardKeyType_Vector") },
    },
    Parent = Game.invalid,
})

local player = Game.actor("Player_0", PlayerClass, { X = 0, Y = 0, Z = 0 })
player.Controller = Game.object("PC_0", Game.class("PlayerController", Actor, { module = "Engine" }))
Game.playerController = Game.object("PC_0", Game.class("PlayerController", Actor, { module = "Engine" }), { Pawn = player })

local antController = Game.object("AntController_0", AntAI, {
    BrainComponent = Game.object("Brain", Game.class("BehaviorTreeComponent", Actor, { module = "AIModule" })),
    Blackboard = Game.object("Blackboard", Game.class("BlackboardComponent", Actor, { module = "AIModule" }), {
        BlackboardAsset = blackboardData,
        GetValueAsObject = function() return player end,
        GetValueAsEnum = function() return 2 end,
        GetValueAsBool = function() error("key not set") end,
    }),
    BehaviorTree = Game.object("BT_Ant", BehaviorTree),
    Unset = Game.invalid,
})

local PlayerState = Game.class("BP_SurvivalPlayerState_C", Actor, nil, "BlueprintGeneratedClass")
Game.kismet = { IsServer = function() return true end }
Game.gameState = Game.object("GameState_0", Game.class("BP_SurvivalGameState_C", Actor, nil, "BlueprintGeneratedClass"))
Game.playerStates = {
    Game.object("PS_0", PlayerState, { GetPlayerName = named("Host"), PawnPrivate = player }),
    Game.object("PS_1", PlayerState, { GetPlayerName = named("Guest"), PawnPrivate = Game.invalid }),
    Game.object("PS_2", PlayerState, {}),
}

local harvester = Game.object("Harvester_0", HarvestComponent)
Game.actor("Ant_Near", AntClass, { X = 300, Y = 400, Z = 0 }, { Controller = antController, Harvester = harvester })
Game.actor("Ant_Twin", AntClass, { X = 600, Y = 800, Z = 0 }, { Controller = antController, Harvester = harvester })
Game.actor("Ant_Idle", AntClass, { X = 100, Y = 0, Z = 0 }, { Controller = Game.invalid })
Game.actor("Ant_Far", AntClass, { X = 90000, Y = 0, Z = 0 })
Game.actor("Plank_1", Game.class("BP_World_GrassPlank_C", Actor, nil, "BlueprintGeneratedClass"), { X = 10, Y = 0, Z = 0 })
Game.actor("NoLocation", Actor, nil)
"""


def run_recon(tmp_path, setup=WORLD, before_run=""):
    target, runtime = install(tmp_path, "G2C_Recon")
    runtime.execute(setup)
    run_main(runtime, target)
    runtime.execute(before_run)
    handled = runtime.eval("Game.commands.g2c_recon('g2c_recon', {}, { Log = function() end })")
    assert handled is True
    output = target / "output"
    return {path.name: path.read_text() for path in output.iterdir()}, runtime.eval(
        "table.concat(Game.printed)"
    )


def test_world_snapshot_describes_session_pawns_and_blackboards(tmp_path):
    files, printed = run_recon(tmp_path)
    world = files["world.txt"]

    assert "this computer hosts the world: true" in world
    assert "game state: BP_SurvivalGameState_C" in world
    assert "players: 3" in world
    assert "  player Host  state=BP_SurvivalPlayerState_C  pawn=BP_SurvivalPlayerCharacter_C" in world
    assert "  player Guest  state=BP_SurvivalPlayerState_C  pawn=none" in world
    assert "  player ?  state=BP_SurvivalPlayerState_C  pawn=none" in world
    assert "location: X=0 Y=0 Z=0" in world

    assert "## Pawns within 5000 units (3)" in world
    assert world.index("Ant_Idle") < world.index("Ant_Near") < world.index("Ant_Twin")  # nearest first
    assert "pawn BP_Creature_Ant_C /Game/Map.Ant_Near  (500 units away)" in world
    assert "  control: none" in world
    assert "  control: BP_AntAI_C > SurvivalAIController > AIController > Actor" in world
    assert "  brain:   BehaviorTreeComponent" in world
    assert "  blackboard: BlackboardData /Game/Map.BB_Ant" in world
    assert "    bb TargetActor = BP_SurvivalPlayerCharacter_C /Game/Map.Player_0" in world
    assert "    bb BehaviorType = 2" in world
    assert "bb IsAngry" not in world and "bb Home" not in world  # unreadable or unsupported: left out
    assert "    ref Harvester = HarvestComponent /Game/Map.Harvester_0" in world
    assert "    ref BehaviorTree = BehaviorTree /Game/Map.BT_Ant" in world
    assert "ref Unset" not in world
    # The same creature with the same controller is described in full only once.
    assert world.count("ref BehaviorTree") == 1 and world.count("bb BehaviorType = 2") == 2

    assert "blackboard BlackboardData /Game/Map.BB_Ant" in world
    assert "  key BehaviorType: BlackboardKeyType_Enum\n      EBehaviorType { Idle=0, Follow=2 }" in world
    assert "  key Home: BlackboardKeyType_Vector" in world

    assert "Ant_Far" not in world and "NoLocation" not in world
    assert "## Actor classes within 5000 units (5 actors)" in world
    assert "    3  BP_Creature_Ant_C" in world and "    1  BP_World_GrassPlank_C" in world
    assert "world.txt written (5 actors nearby)" in printed


def test_seen_classes_are_dumped_without_engine_classes(tmp_path):
    files, printed = run_recon(tmp_path)
    seen = files["classes_seen.txt"]

    assert "class Class /Script/Game.SurvivalAIController" in seen
    assert "  parents: AIController > Actor" in seen
    assert "  fn   SetFollowTarget(Target: ObjectProperty<Actor>, Distance: FloatProperty)" in seen
    assert "  prop Waypoints: ArrayProperty<StructProperty<Vector>>" in seen
    assert "  prop BehaviorTree: ObjectProperty<BehaviorTree>" in seen
    assert "  prop Target: ObjectProperty\n" in seen  # inner class unavailable: plain kind
    # Reached through references and through the actors nearby, not by name.
    assert "class Class /Script/Game.HarvestComponent" in seen
    assert "  fn   StartHarvest(Node: ObjectProperty<Actor>)" in seen
    assert "class BlueprintGeneratedClass /Script/Game.BP_World_GrassPlank_C" in seen
    assert "class BlueprintGeneratedClass /Script/Game.BP_SurvivalPlayerState_C" in seen
    assert "/Script/Engine." not in seen.replace("  parents:", "") and "MoveToActor" not in seen
    assert "classes_seen.txt written" in printed


def test_keyword_scan_lists_matching_classes(tmp_path):
    files, printed = run_recon(tmp_path)
    classes = files["classes.txt"]

    assert "loaded classes matched" in classes.splitlines()[0]
    assert "class BlueprintGeneratedClass /Script/Game.BP_Creature_Ant_C" in classes
    assert "  fn   Harvest()" in classes
    assert "class Class /Script/Game.BrokenCreature" in classes  # listed even though reflection failed
    assert "CreatureWidget" not in classes and "Unrelated" not in classes
    assert "class Class /Script/Game.Actor" not in classes  # an actor instance is not a class
    assert "classes.txt written" in printed and "done; files are in" in printed


def test_limits_stop_the_dumps(tmp_path):
    limits = """
        local config = require("config")
        config.maxClasses, config.maxPawns, config.maxMembersPerClass = 1, 1, 1
    """
    files, _ = run_recon(tmp_path, before_run=limits)

    assert "# stopped: maxPawns reached" in files["world.txt"]
    assert "# stopped: maxClasses reached" in files["classes.txt"]
    assert files["classes_seen.txt"].count("\nclass ") == 1
    assert "SetFollowTarget" not in files["classes_seen.txt"] or "prop Speed" not in files["classes_seen.txt"]


def test_failed_object_scan_is_reported_in_the_file(tmp_path):
    files, _ = run_recon(tmp_path, before_run="Game.scanFails = true")

    assert "# the object scan failed: " in files["classes.txt"]
    assert "0 of 0 loaded classes matched" in files["classes.txt"]


def test_recon_runs_without_a_world(tmp_path):
    files, _ = run_recon(tmp_path, setup="")

    assert "No player pawn" in files["world.txt"]
    assert "0 of 0 loaded classes matched" in files["classes.txt"]
    assert files["classes_seen.txt"].count("\nclass ") == 0


def test_recon_key_is_bound(tmp_path):
    target, runtime = install(tmp_path, "G2C_Recon")
    run_main(runtime, target)

    runtime.execute("Game.keys[1].run()")
    runtime.execute("Game.keys[1].run()")

    assert (target / "output" / "world.txt").exists()
    assert "ready: press Ctrl+F8" in runtime.eval("table.concat(Game.printed)")


def test_recon_reports_an_unwritable_output_folder(tmp_path):
    target, runtime = install(tmp_path, "G2C_Recon")
    shutil.rmtree(target / "output")
    run_main(runtime, target)

    runtime.execute("Game.keys[1].run()")

    printed = runtime.eval("table.concat(Game.printed)")
    assert (
        "world.txt failed" in printed
        and "classes_seen.txt failed" in printed
        and "classes.txt failed" in printed
    )


def test_recon_warns_about_an_unknown_key(tmp_path):
    target, runtime = install(tmp_path, "G2C_Recon")
    config = target / "Scripts" / "config.lua"
    config.write_text(config.read_text().replace('key = "F8"', 'key = "F99"'))

    run_main(runtime, target)

    assert "unknown key 'F99'" in runtime.eval("table.concat(Game.printed)")
    assert runtime.eval("#Game.keys") == 0 and runtime.eval("Game.commands.g2c_recon ~= nil")
