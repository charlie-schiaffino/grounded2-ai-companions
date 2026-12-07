import pytest

from g2c_bridge.actions import ACTIONS, OrderError, tool_definitions, validate_order


def test_every_action_becomes_a_strict_tool():
    tools = {tool["name"]: tool for tool in tool_definitions()}

    assert set(tools) == set(ACTIONS)
    for name, tool in tools.items():
        schema = tool["input_schema"]
        assert tool["strict"] is True
        assert schema["additionalProperties"] is False
        assert schema["required"] == list(schema["properties"])
        assert set(schema["properties"]) == {"companion", *ACTIONS[name].params}


def test_tool_schemas_carry_no_limits_strict_mode_rejects():
    for tool in tool_definitions():
        for prop in tool["input_schema"]["properties"].values():
            assert set(prop) == {"type", "description"}


def test_valid_order_is_normalised():
    order = validate_order(
        "gather", {"companion": "Scout", "resource": "grass plank", "amount": 5.0}, new_id=lambda: "id-1"
    )

    assert order.to_message() == {
        "type": "order",
        "id": "id-1",
        "companion": "Scout",
        "action": "gather",
        "params": {"resource": "grass plank", "amount": 5},
    }
    assert isinstance(order.params["amount"], int)


def test_order_ids_are_unique_by_default():
    first = validate_order("follow", {"companion": "all"})
    second = validate_order("follow", {"companion": "all"})

    assert first.id != second.id


@pytest.mark.parametrize(
    ("action", "raw", "reason"),
    [
        ("dance", {"companion": "all"}, "unknown action"),
        (None, {"companion": "all"}, "unknown action"),
        ("follow", "all", "must be an object"),
        ("follow", {}, "companion"),
        ("follow", {"companion": ""}, "companion"),
        ("follow", {"companion": "x" * 33}, "companion"),
        ("follow", {"companion": "Scout; rm -rf"}, "companion"),
        ("follow", {"companion": "all", "speed": 3}, "unknown parameter 'speed'"),
        ("gather", {"companion": "all", "resource": "sap"}, "missing parameter 'amount'"),
        ("gather", {"companion": "all", "resource": "../x", "amount": 1}, "resource"),
        ("gather", {"companion": "all", "resource": "s" * 41, "amount": 1}, "resource"),
        ("gather", {"companion": "all", "resource": "sap", "amount": 0}, "between 1 and 999"),
        ("gather", {"companion": "all", "resource": "sap", "amount": 1000}, "between 1 and 999"),
        ("gather", {"companion": "all", "resource": "sap", "amount": 2.5}, "whole number"),
        ("gather", {"companion": "all", "resource": "sap", "amount": "3"}, "must be a number"),
        ("gather", {"companion": "all", "resource": "sap", "amount": True}, "must be a number"),
        ("guard", {"companion": "all", "radius_m": float("nan")}, "must be a number"),
        ("guard", {"companion": "all", "radius_m": 50.5}, "between 1 and 50"),
    ],
)
def test_invalid_orders_are_rejected(action, raw, reason):
    with pytest.raises(OrderError, match=reason):
        validate_order(action, raw)


def test_fractional_radius_is_kept():
    order = validate_order("guard", {"companion": "all", "radius_m": 7.5})

    assert order.params == {"radius_m": 7.5}
