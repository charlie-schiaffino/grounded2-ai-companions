"""Companions acting through a creature: recruiting one, following, attacking, staying and
letting it go, run against the UE4SS stand-in. The game's AI functions are recorded, not
simulated, so these tests pin down which calls the mod makes and when."""

from __future__ import annotations

import pytest
from test_lua_core import lua_require
from test_lua_mods import install, run_main

from g2c_bridge.mailbox import Mailbox

YARD = """
Game.found = { SurvivalCreature = {} }
Game.calls = {}
local function record(text) table.insert(Game.calls, text) end
local function label(object) return object and object:GetFName():ToString() or "nil" end

local Creature = Game.class("SurvivalCreature")
local kinds = {}

-- A creature `x` units in front of the origin (and `y` to the side), with a recording AI.
function creature(name, kind, x, y, fields)
    kinds[kind] = kinds[kind] or Game.class(kind, Creature)
    fields = fields or {}
    -- The AI remembers what it was told, so the mod can read it back like in the game.
    local mind = { team = 2 }
    fields.Controller = fields.Controller or Game.object(name .. "_AI", Game.class("AI"), {
        SetFollowTarget = function(_, target)
            if Game.followFails then error("no blackboard") end
            mind.follows = target
            record(name .. " follows " .. label(target))
        end,
        SetTarget = function(_, target)
            mind.target = target
            record(name .. " targets " .. label(target))
        end,
        SetHomeLocation = function(_, where) record(name .. " home " .. where.X) end,
        GetFollowTarget = function() return mind.follows or Game.invalid end,
        GetBlackboardTargetActor = function() return mind.target or Game.invalid end,
        IsInCombat = function() return mind.target ~= nil end,
        Blackboard = {
            GetValueAsEnum = function(_, key)
                assert(key == "BehaviorType")
                return Game.behavior or (mind.target and 1) or (mind.follows and 16) or 7
            end,
        },
    })
    fields.IsDead = function(self) return self.dead == true end
    fields.IsTame = function(self) return self.tame == true end
    fields.TeamComponent = {
        ChangeTeam = function(_, team)
            if Game.teamFails then error("bad row handle") end
            mind.team = 0
            record(name .. " joins " .. team)
        end,
        RestoreTeam = function() record(name .. " back to its team") end,
        GetRelationship = function() return mind.team end,
    }
    local actor = Game.actor(name, kinds[kind], { X = x, Y = y, Z = 0 }, fields)
    table.insert(Game.found.SurvivalCreature, actor)
    return actor
end

function spawnPlayer(name)
    local pawn = Game.actor(name, Game.class("Pawn"), { X = 0, Y = 0, Z = 0 }, {
        TeamComponent = { GetCurrentTeamRowHandle = function() return "PlayerTeam" end },
    })
    Game.playerController = Game.object("PC_0", Game.class("PlayerController"), {
        Pawn = pawn,
        GetControlRotation = function() return { Pitch = 0, Yaw = Game.yaw or 0 } end,
    })
    return pawn
end

function console(...) return Game.console("g2c", ...) end
function tick(times) for _ = 1, times or 1 do for _, loop in ipairs(Game.loops) do loop.run() end end end
function calls() local all = table.concat(Game.calls, "; ") Game.calls = {} return all end

spawnPlayer("Player_0")
ant = creature("Ant_1", "BP_Ant_C", 300, 0)
"""


@pytest.fixture
def yard(tmp_path):
    target, runtime = install(tmp_path, "G2C_Companions")
    runtime.execute(YARD)
    run_main(runtime, target)
    bridge = Mailbox(target / "ipc", skip_existing=False)

    def log():
        return (target / "log.txt").read_text()

    return runtime, bridge, log


def recruited(yard):
    runtime, _, _ = yard
    runtime.execute('console("recruit")')
    return runtime.eval("calls()")


def test_recruit_binds_the_nearest_wild_creature_and_follows(yard):
    runtime, bridge, log = yard
    runtime.execute(
        """
        creature("Buggy", "BP_Ant_Soldier_Buggy_C", 100, 0, { tame = true })  -- closer, but somebody's pet
        creature("Corpse", "BP_Grub_C", 50, 0, { dead = true })
        creature("Statue", "BP_Grub_C", 60, 0, { Controller = Game.invalid })  -- nothing to give orders to
        creature("Far", "BP_Grub_C", 9000, 0)
        """
    )

    assert recruited(yard) == "Ant_1 joins PlayerTeam; Ant_1 follows Player_0"

    runtime.execute("tick()")
    assert bridge.read_state()["companions"] == [
        {
            "name": "Scout",
            "task": "following",
            "params": {},
            "creature": "BP_Ant_C",
            "observed": {
                "behavior": "FollowWander",
                "follows": "Pawn",
                "target": "none",
                "in_combat": False,
                "relation_to_player": 0,
                "distance": 300,
            },
        }
    ]
    assert bridge.read_outbox()[-1]["type"] == "order_accepted"
    assert "Scout is now a BP_Ant_C" in log()
    runtime.execute('console("status")')
    assert "Scout: following (BP_Ant_C)" in log()


@pytest.mark.parametrize(
    ("setup", "command", "reason"),
    [
        ("ant.dead = true", 'console("recruit")', "no wild creature close enough"),
        ("Game.kismet = { IsServer = function() return false end }", 'console("recruit")', "only the host"),
        ("", 'console("recruit", "Nobody")', "there is no companion called Nobody"),
        ("Game.playerController = nil", 'console("recruit")', "load a world first"),
        ('console("recruit")', 'console("recruit", "Scout")', "Scout already has a BP_Ant_C"),
        ('console("recruit")', 'console("recruit")', "every companion already has a creature"),
    ],
)
def test_recruit_explains_why_it_cannot(yard, setup, command, reason):
    runtime, _, log = yard
    runtime.execute(setup)
    runtime.execute("calls()")

    runtime.execute(command)

    assert "not recruited: " + reason in log()
    assert runtime.eval("calls()") == ""


def test_a_creature_that_cannot_change_team_is_still_recruited(yard):
    runtime, _, log = yard
    runtime.execute("Game.teamFails = true")

    assert recruited(yard) == "Ant_1 follows Player_0"
    assert "Scout is now a BP_Ant_C (it keeps its own team: " in log()


def test_follow_is_renewed_and_tracks_a_respawned_player(yard):
    runtime, _, _ = yard
    recruited(yard)

    runtime.execute("tick(11)")
    assert runtime.eval("calls()") == ""  # 2.75 s: not yet

    runtime.execute('spawnPlayer("Player_1") tick()')
    assert runtime.eval("calls()") == "Ant_1 follows Player_1"


def test_a_failed_follow_is_logged_and_retried(yard):
    runtime, _, log = yard
    runtime.execute("Game.followFails = true")

    assert recruited(yard) == "Ant_1 joins PlayerTeam"
    assert "WARN: Scout could not follow: " in log()

    runtime.execute("Game.followFails = false tick(12)")
    assert runtime.eval("calls()") == "Ant_1 follows Player_0"


def test_attack_goes_for_what_the_player_looks_at_then_follows_again(yard):
    runtime, bridge, log = yard
    recruited(yard)
    runtime.execute(
        """
        mite = creature("Mite_Front", "BP_Mite_C", 2000, 200)
        creature("Mite_Side", "BP_Mite_C", 1000, 900)       -- 42 degrees off: outside the cone
        creature("Mite_Behind", "BP_Mite_C", -400, 0)
        creature("Buggy", "BP_Ant_Soldier_Buggy_C", 1500, 0, { tame = true })  -- dead ahead, but a pet
        creature("Mite_Far", "BP_Mite_C", 9000, 0)
        """
    )

    runtime.execute('console("order", "attack")')

    assert runtime.eval("calls()") == "Ant_1 targets Mite_Front"
    assert "Scout attacks BP_Mite_C" in log()
    runtime.execute("tick()")
    assert bridge.read_state()["companions"][0]["task"] == "attacking"

    runtime.execute("mite.dead = true tick()")

    assert runtime.eval("calls()") == "Ant_1 targets nil; Ant_1 follows Player_0"
    runtime.execute("tick()")
    assert bridge.read_state()["companions"][0]["task"] == "following"


def test_attack_looks_where_the_player_turned(yard):
    runtime, _, _ = yard
    recruited(yard)
    runtime.execute('creature("Mite_Left", "BP_Mite_C", 0, 1000) Game.yaw = 90')

    runtime.execute('console("order", "attack")')

    assert runtime.eval("calls()") == "Ant_1 targets Mite_Left"


@pytest.mark.parametrize(
    "setup", ["", "Game.playerController = nil", "Game.playerController.GetControlRotation = nil"]
)
def test_attack_with_nothing_in_front_goes_back_to_following(yard, setup):
    runtime, bridge, log = yard
    recruited(yard)
    runtime.execute(setup)

    runtime.execute('console("order", "attack") tick() tick()')

    assert "Scout sees nothing to attack in front of you" in log()
    assert "targets" not in runtime.eval("calls()")
    assert bridge.read_state()["companions"][0]["task"] == "following"


def test_stay_and_stop(yard):
    runtime, _, _ = yard
    recruited(yard)

    runtime.execute('console("order", "stay")')
    assert runtime.eval("calls()") == "Ant_1 follows nil; Ant_1 home 300"

    runtime.execute('console("order", "stop")')
    assert runtime.eval("calls()") == "Ant_1 targets nil; Ant_1 follows nil"

    runtime.execute("tick(20)")
    assert runtime.eval("calls()") == ""  # nothing renews a follow once told to stop


@pytest.mark.parametrize("order", ["follow", "stay", "stop", "attack"])
def test_a_companion_whose_creature_dies_is_free_again(yard, order):
    runtime, bridge, log = yard
    recruited(yard)
    runtime.execute('creature("Mite", "BP_Mite_C", 2000, 0)')
    runtime.execute(f'console("order", "{order}")')

    runtime.execute("ant.dead = true calls() tick() tick()")

    assert "Scout lost its BP_Ant_C" in log()
    assert runtime.eval("calls()") == ""  # no orders for a dead creature
    assert bridge.read_state()["companions"] == [{"name": "Scout", "task": "idle", "params": {}}]

    runtime.execute('creature("Ant_2", "BP_Ant_C", 200, 0) console("recruit")')
    assert "Ant_2 follows Player_0" in runtime.eval("calls()")


def test_release_returns_the_creature_to_the_wild(yard):
    runtime, bridge, log = yard

    runtime.execute('console("release")')
    assert "0 companion(s) released" in log()

    recruited(yard)
    runtime.execute('console("release", "Nobody")')
    assert runtime.eval("calls()") == ""

    runtime.execute('console("release", "Scout") tick(20)')

    assert runtime.eval("calls()") == "Ant_1 targets nil; Ant_1 follows nil; Ant_1 back to its team"
    assert "1 companion(s) released" in log()
    assert "creature" not in bridge.read_state()["companions"][0]


def test_releasing_a_creature_that_is_gone_makes_no_game_calls(yard):
    runtime, _, log = yard
    recruited(yard)
    runtime.execute("ant.IsValid = function() return false end")

    runtime.execute('console("release")')

    assert runtime.eval("calls()") == ""
    assert "1 companion(s) released" in log()


def test_orders_without_a_creature_are_only_remembered(yard):
    runtime, bridge, _ = yard

    runtime.execute('console("order", "attack") console("order", "stay") console("order", "follow") tick(20)')

    assert runtime.eval("calls()") == ""
    assert bridge.read_state()["companions"] == [{"name": "Scout", "task": "following", "params": {}}]


def test_recruit_survives_objects_that_fail(yard):
    runtime, _, log = yard
    runtime.execute("FindAllOf = function() return { 5 } end")  # not an object: every guarded read fails
    runtime.execute('console("recruit")')
    assert "not recruited: no wild creature close enough" in log()

    runtime.execute(
        "Game.playerController = setmetatable({}, { __index = function() error('torn down') end })"
    )
    runtime.execute('console("recruit")')
    assert "not recruited: load a world first" in log()


def test_what_the_game_reports_is_logged_when_it_changes(yard):
    runtime, bridge, log = yard
    recruited(yard)
    runtime.execute('mite = creature("Mite", "BP_Mite_C", 2000, 0) tick() tick()')
    assert log().count("Scout observed: ") == 1  # two ticks, one change
    assert (
        "Scout observed: behavior=FollowWander follows=Pawn target=none combat=false relation=0 distance=300"
        in log()
    )

    runtime.execute('console("order", "attack") tick()')
    assert "Scout observed: behavior=Combat follows=Pawn target=BP_Mite_C combat=true relation=0" in log()

    runtime.execute("Game.behavior = 99 tick()")
    assert bridge.read_state()["companions"][0]["observed"]["behavior"] == "99"  # a value recon never saw

    runtime.execute("ant.dead = true tick()")
    assert "Scout observed: no creature" in log()


def test_a_creature_that_cannot_be_read_reports_only_what_it_can(yard):
    runtime, bridge, log = yard
    recruited(yard)
    runtime.execute(
        """
        local ai = ant.Controller
        ai.Blackboard, ai.GetFollowTarget, ai.GetBlackboardTargetActor, ai.IsInCombat = nil, nil, nil, nil
        ant.TeamComponent = nil
        tick()
        """
    )

    assert bridge.read_state()["companions"][0]["observed"] == {"distance": 300}
    assert "Scout observed: behavior=nil follows=nil target=nil combat=nil relation=nil distance=300" in log()

    runtime.execute("Game.playerController = nil tick()")
    assert bridge.read_state()["companions"][0]["observed"] in ({}, [])


# ---------------------------------------------------------------------------
# core/aim.lua
# ---------------------------------------------------------------------------


def test_forward_follows_unreal_axes(lua):
    aim = lua_require(lua, "core.aim")

    ahead, left, up = (
        aim.forward(lua.table()),
        aim.forward(lua.table(Yaw=90)),
        aim.forward(lua.table(Pitch=90)),
    )

    assert pytest.approx((1, 0, 0)) == (ahead.X, ahead.Y, ahead.Z)
    assert pytest.approx((0, 1, 0)) == (left.X, left.Y, left.Z)
    assert pytest.approx((0, 0, 1)) == (up.X, up.Y, up.Z)


def test_nearest_and_in_front(lua):
    pick = lua.eval(
        """function(mode, limit)
            local Aim = require("core.aim")
            local function at(name, x, y, z) return { name = name, location = { X = x, Y = y, Z = z } } end
            local origin = { X = 0, Y = 0, Z = 0 }
            local candidates = { at("far", 900, 0, 0), at("near", 0, 300, 400), at("here", 0, 0, 0),
                                 at("ahead", 600, 60, 0), at("behind", -100, 0, 0) }
            local found, measure
            if mode == "nearest" then
                found, measure = Aim.nearest(origin, { candidates[1], candidates[2] }, limit)
            else
                found, measure = Aim.inFront(origin, { X = 1, Y = 0, Z = 0 }, candidates, limit, 20)
            end
            return found and found.name, measure
        end"""
    )

    assert pick("nearest", 1000) == ("near", pytest.approx(500))
    assert pick("nearest", 100) == (None, None)
    # "far" is dead centre and wins over "ahead" (5.7 degrees off); the player's own spot never counts.
    assert pick("front", 1000) == ("far", pytest.approx(0))
    assert pick("front", 700) == ("ahead", pytest.approx(5.71, abs=0.01))
    assert pick("front", 50) == (None, None)


# ---------------------------------------------------------------------------
# The game console
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("command", ['"recruit"', '"release"', '"order", "follow"'])
def test_deferred_commands_answer_before_the_console_goes_away(yard, command):
    """The console's output only exists while the handler runs; the first in-game test
    crashed because the result of `recruit` was written to it from the game thread."""
    runtime, _, _ = yard

    runtime.execute(f"console({command})")

    assert list(runtime.eval("Game.lastOutput").values()) == [
        "working on it; the result goes to ue4ss/Mods/G2C_Companions/log.txt"
    ]


def test_immediate_commands_answer_in_the_console(yard):
    runtime, _, _ = yard

    runtime.execute('console("status")')

    assert list(runtime.eval("Game.lastOutput").values()) == ["Scout: idle (no creature)"]
