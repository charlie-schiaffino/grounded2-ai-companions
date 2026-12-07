"""Settings, read from environment variables. Credentials are never read here: the
Anthropic SDK resolves them itself (``ANTHROPIC_API_KEY`` or an ``ant auth login`` profile)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
DEFAULT_MODEL = "claude-opus-5-5"


class ConfigError(ValueError):
    """A setting with a value the bridge cannot use."""


@dataclass(frozen=True)
class Settings:
    model: str = DEFAULT_MODEL
    effort: str = "low"  # replies are short and the player is waiting
    max_tokens: int = 16000
    fallbacks: bool = True
    history_turns: int = 10

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        effort = env.get("G2C_EFFORT", cls.effort)
        if effort not in EFFORT_LEVELS:
            raise ConfigError(f"G2C_EFFORT must be one of {', '.join(EFFORT_LEVELS)}")

        fallbacks = env.get("G2C_FALLBACKS", "on").lower()
        if fallbacks not in ("on", "off"):
            raise ConfigError("G2C_FALLBACKS must be 'on' or 'off'")

        return cls(
            model=env.get("G2C_MODEL", cls.model).strip() or cls.model,
            effort=effort,
            max_tokens=_int(env, "G2C_MAX_TOKENS", cls.max_tokens, 1024, 64000),
            fallbacks=fallbacks == "on",
            history_turns=_int(env, "G2C_HISTORY_TURNS", cls.history_turns, 0, 50),
        )


def _int(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = env.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number") from None
    if not low <= value <= high:
        raise ConfigError(f"{name} must be between {low} and {high}")
    return value
