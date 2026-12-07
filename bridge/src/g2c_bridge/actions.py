"""The orders a companion accepts: one table that produces the Claude tool definitions and
validates every order before it is written to the game.

The game holds the same table in ``mods/G2C_Companions/Scripts/core/orders.lua``; a test
fails if the two ever differ.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

PROTOCOL_VERSION = 1

_NAME_PATTERN = re.compile(r"[A-Za-z0-9_ \-]+")
MAX_COMPANION_NAME = 32


class OrderError(ValueError):
    """An order that must not reach the game."""


@dataclass(frozen=True)
class Param:
    type: str  # "string" | "integer" | "number"
    description: str
    min: float | None = None
    max: float | None = None
    max_length: int | None = None


@dataclass(frozen=True)
class Action:
    description: str
    params: Mapping[str, Param] = field(default_factory=dict)


ACTIONS: Mapping[str, Action] = {
    "follow": Action("Follow the player and stay close."),
    "stay": Action("Stay at the current spot until told otherwise."),
    "stop": Action("Drop the current task and wait for the next order."),
    "deposit": Action("Carry what the companion holds to the nearest storage and store it."),
    "attack": Action("Attack the creature the player is fighting or looking at."),
    "gather": Action(
        "Collect a resource near the player.",
        {
            "resource": Param(
                "string",
                "Name of the resource, e.g. 'grass plank' or 'pebblet'. Letters, digits, spaces, "
                "'_' and '-' only, at most 40 characters.",
                max_length=40,
            ),
            "amount": Param("integer", "How many to collect, from 1 to 999.", min=1, max=999),
        },
    ),
    "guard": Action(
        "Guard the area around the current spot and fight anything hostile that enters it.",
        {"radius_m": Param("number", "Radius of the guarded area in meters, from 1 to 50.", min=1, max=50)},
    ),
}


@dataclass(frozen=True)
class Order:
    id: str
    companion: str
    action: str
    params: Mapping[str, Any]

    def to_message(self) -> dict[str, Any]:
        """The line written to the game's inbox."""
        return {
            "type": "order",
            "id": self.id,
            "companion": self.companion,
            "action": self.action,
            "params": dict(self.params),
        }


def tool_definitions() -> list[dict[str, Any]]:
    """Claude tool definitions, one per action. Ranges live in the descriptions and in
    ``validate_order``: strict schemas do not carry numeric or length limits."""
    tools = []
    for name, action in ACTIONS.items():
        properties: dict[str, Any] = {
            "companion": {
                "type": "string",
                "description": "Name of the companion that receives the order, or 'all' for every companion.",
            }
        }
        for param_name, param in action.params.items():
            properties[param_name] = {"type": param.type, "description": param.description}
        tools.append(
            {
                "name": name,
                "description": action.description,
                "strict": True,
                "input_schema": {
                    "type": "object",
                    "properties": properties,
                    "required": list(properties),
                    "additionalProperties": False,
                },
            }
        )
    return tools


def _check_name(label: str, value: Any, max_length: int) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= max_length or not _NAME_PATTERN.fullmatch(value):
        raise OrderError(f"{label} must be 1-{max_length} letters, digits, spaces, '_' or '-'")
    return value


def _check_number(label: str, value: Any, param: Param) -> int | float:
    if isinstance(value, bool) or not isinstance(value, int | float) or value != value:
        raise OrderError(f"{label} must be a number")
    if param.type == "integer":
        if value != int(value):
            raise OrderError(f"{label} must be a whole number")
        value = int(value)
    if not param.min <= value <= param.max:
        raise OrderError(f"{label} must be between {param.min} and {param.max}")
    return value


def validate_order(
    action: str,
    raw: Any,
    new_id: Callable[[], str] = lambda: uuid.uuid4().hex,
) -> Order:
    """Builds an :class:`Order` from a tool call, or raises :class:`OrderError`."""
    spec = ACTIONS.get(action) if isinstance(action, str) else None
    if spec is None:
        raise OrderError(f"unknown action {action!r}")
    if not isinstance(raw, Mapping):
        raise OrderError("order input must be an object")

    unknown = set(raw) - set(spec.params) - {"companion"}
    if unknown:
        raise OrderError(f"unknown parameter {sorted(unknown)[0]!r}")

    companion = _check_name("companion", raw.get("companion"), MAX_COMPANION_NAME)
    params: dict[str, Any] = {}
    for name, param in spec.params.items():
        if name not in raw:
            raise OrderError(f"missing parameter {name!r}")
        if param.type == "string":
            params[name] = _check_name(name, raw[name], param.max_length)
        else:
            params[name] = _check_number(name, raw[name], param)

    return Order(id=new_id(), companion=companion, action=action, params=params)
