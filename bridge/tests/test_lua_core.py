"""Tests for the mod's pure Lua modules, run in an embedded Lua 5.4 (the version UE4SS uses),
plus the checks that keep the Lua side and the Python side of the protocol in step."""

from __future__ import annotations

import json

import pytest

from g2c_bridge.actions import ACTIONS, validate_order
from g2c_bridge.mailbox import Mailbox


def lua_require(lua, name):
    """Lua 5.4's require also returns the file path; keep only the module."""
    return lua.eval(f'(require("{name}"))')


def lua_dir(tmp_path):
    return tmp_path.as_posix() + "/"


def to_python(value):
    """Converts a Lua table (as lupa exposes it) into dicts and lists."""
    if not hasattr(value, "items"):
        return value
    data = dict(value.items())
    if data and all(isinstance(key, int) for key in data):
        return [to_python(data[index]) for index in sorted(data)]
    return {key: to_python(item) for key, item in data.items()}


# ---------------------------------------------------------------------------
# json.lua
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        {"type": "chat", "text": 'quote " slash \\ tab \t newline \n', "seq": 7},
        {"nested": {"list": [1, 2.5, True, False, "x"], "empty": {}}},
        {"unicode": "¡Voy! 🐜"},
        [1, [2, [3]]],
        -12.25,
        "plain",
    ],
)
def test_json_written_by_lua_is_read_by_python_and_back(lua, value):
    json_lua = lua_require(lua, "core.json")

    decoded = json_lua.decode(json.dumps(value))
    encoded = json_lua.encode(decoded)

    assert json.loads(encoded) == value


def test_json_encode_details(lua):
    encode = lua.eval(
        """function(case)
            local Json = require("core.json")
            if case == "empty_array" then return Json.encode(Json.array()) end
            if case == "empty_object" then return Json.encode({}) end
            if case == "sorted" then return Json.encode({ b = 1, a = 2 }) end
            if case == "control" then return Json.encode("\\1") end
            if case == "nan" then return Json.encode(0 / 0) end
            if case == "function" then return Json.encode(print) end
            if case == "mixed" then return Json.encode({ 1, 2, x = 3 }) end
            if case == "deep" then
                local t = {}
                local leaf = t
                for _ = 1, 40 do leaf.x = {}; leaf = leaf.x end
                return Json.encode(t)
            end
        end"""
    )

    assert encode("empty_array") == "[]"
    assert encode("empty_object") == "{}"
    assert encode("sorted") == '{"a":2,"b":1}'
    assert encode("control") == '"\\u0001"'
    assert encode("nan")[0] is None and "NaN" in encode("nan")[1]
    assert encode("function")[0] is None
    assert encode("mixed")[0] is None and "keys must be strings" in encode("mixed")[1]
    assert encode("deep")[0] is None and "too deep" in encode("deep")[1]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "unexpected character"),
        ("{", "expected a string key"),
        ('{"a" 1}', "expected ':'"),
        ('{"a":1 "b":2}', "expected ',' or '}'"),
        ("[1 2]", "expected ',' or ']'"),
        ('"open', "unterminated string"),
        ('"bad \\q escape"', "bad escape"),
        ('"\\u12"', "bad unicode escape"),
        ('"\\ud83d"', "bad surrogate pair"),
        ('"\\udc1c"', "bad surrogate pair"),
        ("-", "bad number"),
        ("tru", "unexpected character"),
        ('{"a":1} extra', "trailing characters"),
        ("[" * 40 + "]" * 40, "nesting too deep"),
    ],
)
def test_json_decode_rejects_malformed_input(lua, text, reason):
    value, error = lua_require(lua, "core.json").decode(text)

    assert value is None and reason in error


def test_json_decode_edge_cases(lua):
    json_lua = lua_require(lua, "core.json")

    assert json_lua.decode(42) == (None, "json: expected a string")
    assert json_lua.decode("null") is None
    assert json_lua.decode(' "\\ud83d\\udc1c" ') == "🐜"
    assert json_lua.decode('"\\u00a1\\/"') == "¡/"
    assert to_python(json_lua.decode('{"a":null,"b":[],"c":1e2,"d":true}')) == {
        "b": {},
        "c": 100.0,
        "d": True,
    }


# ---------------------------------------------------------------------------
# orders.lua
# ---------------------------------------------------------------------------


def test_lua_and_python_define_the_same_actions(lua):
    orders = lua_require(lua, "core.orders")
    lua_actions = to_python(orders.ACTIONS)

    python_actions = {
        name: {
            param_name: {
                key: value
                for key, value in (
                    ("type", param.type),
                    ("min", param.min),
                    ("max", param.max),
                    ("max_length", param.max_length),
                )
                if value is not None
            }
            for param_name, param in action.params.items()
        }
        for name, action in ACTIONS.items()
    }
    assert lua_actions == python_actions


def validate_in_lua(lua, message):
    lua.globals().message_json = json.dumps(message)
    _, order, problem = lua.eval(
        '(function() local a, b = require("core.orders").validate('
        '(require("core.json").decode(message_json))) return a ~= nil, a, b end)()'
    )
    return to_python(order), problem


def test_every_order_python_sends_is_accepted_by_the_game(lua):
    samples = {
        "gather": {"resource": "grass plank", "amount": 12},
        "guard": {"radius_m": 7.5},
    }
    for action in ACTIONS:
        order = validate_order(action, {"companion": "Scout", **samples.get(action, {})})

        accepted, problem = validate_in_lua(lua, order.to_message())

        assert problem is None
        assert accepted == {
            "id": order.id,
            "companion": "Scout",
            "action": action,
            "params": dict(order.params),
        }


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ("text", "order must be an object"),
        ({"companion": "all", "action": "follow"}, "bad order id"),
        ({"id": "a b", "companion": "all", "action": "follow"}, "bad order id"),
        ({"id": "x" * 65, "companion": "all", "action": "follow"}, "bad order id"),
        ({"id": "1", "action": "follow"}, "bad companion name"),
        ({"id": "1", "companion": "a;b", "action": "follow"}, "bad companion name"),
        ({"id": "1", "companion": "all", "action": "explode"}, "unknown action"),
        ({"id": "1", "companion": "all", "action": 5}, "unknown action"),
        ({"id": "1", "companion": "all", "action": "follow", "params": "fast"}, "params must be an object"),
        ({"id": "1", "companion": "all", "action": "follow", "params": {"speed": 2}}, "unknown parameter"),
        ({"id": "1", "companion": "all", "action": "follow", "params": [1]}, "unknown parameter"),
        ({"id": "1", "companion": "all", "action": "gather", "params": {"amount": 2}}, "missing parameter"),
        (
            {"id": "1", "companion": "all", "action": "gather", "params": {"resource": "../x", "amount": 2}},
            "resource must be",
        ),
        (
            {"id": "1", "companion": "all", "action": "gather", "params": {"resource": "sap", "amount": 2.5}},
            "whole number",
        ),
        (
            {"id": "1", "companion": "all", "action": "gather", "params": {"resource": "sap", "amount": "2"}},
            "must be a number",
        ),
        (
            {
                "id": "1",
                "companion": "all",
                "action": "gather",
                "params": {"resource": "sap", "amount": 1000},
            },
            "between 1 and 999",
        ),
        ({"id": "1", "companion": "all", "action": "guard", "params": {"radius_m": 0.5}}, "between 1 and 50"),
    ],
)
def test_game_rejects_bad_orders(lua, message, reason):
    order, problem = validate_in_lua(lua, message)

    assert order is None and reason in problem


def test_order_without_params_defaults_to_none(lua):
    order, problem = validate_in_lua(lua, {"id": "1", "companion": "all", "action": "stay"})

    assert problem is None and order["params"] == {}


# ---------------------------------------------------------------------------
# ipc.lua, against the Python mailbox
# ---------------------------------------------------------------------------


@pytest.fixture
def ipc(lua, tmp_path):
    box = lua_require(lua, "core.ipc").new(lua_dir(tmp_path))
    assert box.reset(box) is True
    return box


def test_game_and_bridge_exchange_messages(lua, tmp_path, ipc):
    bridge = Mailbox(tmp_path)

    lua.globals().ipc = ipc
    assert lua.eval('ipc:send({ type = "chat", text = "hola ¿me sigues?" })') == 1
    assert lua.eval('ipc:send({ type = "chat", text = "second" })') == 2
    assert bridge.read_outbox() == [
        {"type": "chat", "text": "hola ¿me sigues?", "seq": 1},
        {"type": "chat", "text": "second", "seq": 2},
    ]

    bridge.send({"type": "say", "text": "¡Voy!"})
    bridge.send(validate_order("follow", {"companion": "all"}, new_id=lambda: "id-1").to_message())
    messages, rejected = ipc.poll(ipc)
    assert rejected == 0
    assert to_python(messages) == [
        {"type": "say", "text": "¡Voy!"},
        {"type": "order", "id": "id-1", "companion": "all", "action": "follow", "params": {}},
    ]
    assert to_python(ipc.poll(ipc)[0]) == {}


def test_game_reads_only_complete_lines_and_counts_bad_ones(tmp_path, ipc):
    inbox = tmp_path / "inbox.jsonl"
    inbox.write_bytes(b'{"n":1}\nnot json\n\n"just a string"\n{"n":')

    messages, rejected = ipc.poll(ipc)
    assert to_python(messages) == [{"n": 1}]
    assert rejected == 2

    with inbox.open("ab") as file:
        file.write(b"2}\n")
    assert to_python(ipc.poll(ipc)[0]) == [{"n": 2}]


def test_game_handles_missing_and_restarted_inbox(tmp_path, ipc):
    inbox = tmp_path / "inbox.jsonl"
    inbox.write_bytes(b'{"n":1}\n{"n":2}\n')
    assert len(to_python(ipc.poll(ipc)[0])) == 2

    inbox.write_bytes(b'{"n":9}\n')  # shorter than what was already read: a new file
    assert to_python(ipc.poll(ipc)[0]) == [{"n": 9}]

    inbox.unlink()
    assert to_python(ipc.poll(ipc)[0]) == {}


def test_game_skips_oversized_lines(tmp_path, ipc):
    (tmp_path / "inbox.jsonl").write_bytes(
        json.dumps({"text": "x" * 20000}).encode() + b'\n{"n":1}\n' + b"y" * (256 * 1024)
    )

    messages, rejected = ipc.poll(ipc)
    assert to_python(messages) == [{"n": 1}] and rejected == 1

    # The rest is one endless line: it is skipped instead of blocking the mailbox forever.
    assert to_python(ipc.poll(ipc)[0]) == {}
    with (tmp_path / "inbox.jsonl").open("ab") as file:
        file.write(b'\n{"n":2}\n')
    assert to_python(ipc.poll(ipc)[0]) == [{"n": 2}]


def test_state_is_replaced_as_a_whole(lua, tmp_path, ipc):
    bridge = Mailbox(tmp_path)
    lua.globals().ipc = ipc

    assert lua.eval("ipc:writeState({ v = 1, companions = require('core.json').array() })") is True
    assert bridge.read_state() == {"v": 1, "companions": []}

    assert lua.eval("ipc:writeState({ v = 2 })") is True
    assert bridge.read_state() == {"v": 2}
    assert not (tmp_path / "state.json.tmp").exists()


def test_ipc_reports_failures_instead_of_raising(lua, tmp_path):
    lua.globals().dir = lua_dir(tmp_path / "missing")
    lua.execute('broken = require("core.ipc").new(dir)')

    assert lua.eval("broken:reset()")[0] is False
    assert lua.eval('broken:send({ type = "chat" })')[0] is None
    assert lua.eval("broken:writeState({})")[0] is False
    assert lua.eval("broken:send({ bad = print })")[0] is None
    assert lua.eval("broken:writeState({ bad = print })")[0] is False
    assert lua.eval("broken.seq") == 0


# ---------------------------------------------------------------------------
# fsm.lua, roster.lua, commands.lua
# ---------------------------------------------------------------------------


def test_fsm_runs_enter_update_exit_in_order(lua):
    trace = lua.eval(
        """(function()
            local Fsm = require("core.fsm")
            local trace = {}
            local function note(text) trace[#trace + 1] = text end
            local states = {
                idle = { exit = function() note("idle.exit") end },
                walking = {
                    enter = function(ctx, args) note("walking.enter:" .. args.to .. ":" .. ctx.name) end,
                    update = function(_, dt)
                        note("walking.update:" .. dt)
                        return "arrived", { at = "home" }
                    end,
                    exit = function() note("walking.exit") end,
                },
                arrived = {
                    enter = function(_, args) note("arrived.enter:" .. args.at) end,
                    update = function() return "arrived" end,
                },
            }
            local fsm = Fsm.new(states, "idle", { name = "Scout" })
            fsm:update(1)
            note("go:" .. tostring(fsm:go("walking", { to = "home" })))
            note("go:" .. tostring(fsm:go("flying")))
            fsm:update(2)
            fsm:update(3)
            note("now:" .. fsm.current)
            return table.concat(trace, " ")
        end)()"""
    )

    assert trace == (
        "idle.exit walking.enter:home:Scout go:true go:false "
        "walking.update:2 walking.exit arrived.enter:home now:arrived"
    )


def test_fsm_rejects_an_unknown_initial_state(lua):
    ok, error = lua.eval('pcall(require("core.fsm").new, {}, "nowhere")')

    assert ok is False and "unknown initial state" in error


def test_roster_applies_orders_by_name_or_to_all(lua):
    result = lua.eval(
        """(function()
            local Roster = require("core.roster")
            local Json = require("core.json")
            local ticks = 0
            local roster = Roster.new({ following = { update = function() ticks = ticks + 1 end } })
            local added = { roster:add("Scout"), roster:add("Tank"), roster:add("Scout") }
            local one = roster:apply({ action = "gather", companion = "Tank",
                params = { resource = "sap", amount = 3 } })
            local all = roster:apply({ action = "follow", companion = "all", params = {} })
            local none = roster:apply({ action = "stay", companion = "Nobody", params = {} })
            roster:update(0.25)
            local before = Json.encode(roster:snapshot())
            roster:apply({ action = "stop", companion = "Scout", params = {} })
            return Json.encode({ added = added, taken = { one, all, none }, ticks = ticks,
                before = Json.decode(before), after = roster:snapshot(),
                empty = Json.encode(Roster.new():snapshot()) })
        end)()"""
    )

    assert json.loads(result) == {
        "added": [True, True, False],
        "taken": [1, 2, 0],
        "ticks": 2,
        "before": [
            {"name": "Scout", "task": "following", "params": {}},
            {"name": "Tank", "task": "following", "params": {}},
        ],
        "after": [
            {"name": "Scout", "task": "idle", "params": {}},
            {"name": "Tank", "task": "following", "params": {}},
        ],
        "empty": "[]",
    }


def parse_command(lua, *words):
    lua.globals().words_json = json.dumps(list(words))
    _, command, usage = lua.eval(
        '(function() local a, b = require("core.commands").parse('
        '(require("core.json").decode(words_json))) return a ~= nil, a, b end)()'
    )
    return to_python(command), usage


def test_console_commands_are_parsed(lua):
    assert parse_command(lua, "status") == ({"kind": "status"}, None)
    assert parse_command(lua, "say", "bring", "me", "sap") == ({"kind": "say", "text": "bring me sap"}, None)
    assert parse_command(lua, "order", "follow") == (
        {"kind": "order", "action": "follow", "companion": "all", "params": {}},
        None,
    )
    assert parse_command(lua, "order", "gather", "to=Scout", "resource=sap", "amount=3", "radius_m=2.5") == (
        {
            "kind": "order",
            "action": "gather",
            "companion": "Scout",
            "params": {"resource": "sap", "amount": 3, "radius_m": 2.5},
        },
        None,
    )


@pytest.mark.parametrize(
    ("words", "usage"),
    [
        ((), "usage: g2c say"),
        (("dance",), "usage: g2c say"),
        (("say",), "usage: g2c say <message>"),
        (("order",), "usage: g2c order <action>"),
        (("order", "gather", "sap"), "expected name=value, got 'sap'"),
    ],
)
def test_bad_console_commands_explain_the_usage(lua, words, usage):
    command, message = parse_command(lua, *words)

    assert command is None and usage in message
