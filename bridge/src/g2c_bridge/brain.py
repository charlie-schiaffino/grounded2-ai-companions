"""Turns what the player says into a spoken reply and validated orders.

One request per player message: Claude answers in text and calls one tool per order. The
orders run in the game afterwards, so there is no tool-result round trip; what the
companions are doing comes back in the next message's game state.
"""

from __future__ import annotations

import contextlib
import json
import logging
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic

from .actions import Order, OrderError, tool_definitions, validate_order
from .config import Settings

log = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_PLAYER_TEXT = 500
MAX_REPLY_TEXT = 400

SYSTEM_PROMPT = """\
You are the voice and the planner of the player's AI companions in the survival game \
Grounded 2. The companions are small friendly creatures that live in the yard with the \
player and help with gathering, hauling, guarding and fighting.

Each message from the player comes with the current game state: where the player is and \
what every companion is doing. Decide what the companions should do and give the orders \
with the tools; one tool call per order, and several in one reply when the request needs \
them. Address an order to a companion by name, or to "all".

Your text reply is shown in the game as a line of chat, so keep it to one or two short \
sentences, in the language the player wrote in, in the voice of a loyal and slightly \
playful yard creature. Say what you are about to do, or answer the question. When no \
tool can do what the player asked, say so plainly instead of guessing, and call no tool."""


@dataclass(frozen=True)
class Reply:
    text: str
    orders: list[Order] = field(default_factory=list)


class Brain(Protocol):
    def respond(self, text: str, state: dict[str, Any] | None) -> Reply: ...


class EchoBrain:
    """Stand-in used by ``--dry-run``: no network, no credentials. A message that starts
    with a parameterless action name becomes that order for every companion."""

    def respond(self, text: str, state: dict[str, Any] | None) -> Reply:
        words = text.strip().lower().split()
        orders = []
        if words:
            with contextlib.suppress(OrderError):
                orders.append(validate_order(words[0], {"companion": "all"}))
        return Reply(text=f"(dry run) heard: {text[:MAX_PLAYER_TEXT]}", orders=orders)


class ClaudeBrain:
    def __init__(self, client: anthropic.Anthropic, settings: Settings) -> None:
        self._client = client
        self._settings = settings
        self._tools = tool_definitions()
        self._history: deque[dict[str, str]] = deque(maxlen=settings.history_turns * 2)

    def respond(self, text: str, state: dict[str, Any] | None) -> Reply:
        text = text[:MAX_PLAYER_TEXT]
        request: dict[str, Any] = {
            "model": self._settings.model,
            "max_tokens": self._settings.max_tokens,
            "system": SYSTEM_PROMPT,
            "tools": self._tools,
            "output_config": {"effort": self._settings.effort},
            "messages": [*self._history, {"role": "user", "content": self._user_content(text, state)}],
        }
        if self._settings.fallbacks:
            request["betas"] = [FALLBACK_BETA]
            request["fallbacks"] = "default"

        try:
            response = self._client.beta.messages.create(**request)
        except anthropic.AuthenticationError:
            log.error(
                "the Claude API rejected the credentials; run `ant auth login` or set ANTHROPIC_API_KEY"
            )
            return Reply("I can't think right now: the bridge has no valid Claude credentials.")
        except anthropic.RateLimitError:
            log.warning("rate limited by the Claude API")
            return Reply("Too many requests right now. Ask me again in a moment.")
        except anthropic.APIStatusError as error:
            log.error("Claude API error %s: %s", error.status_code, error.message)
            return Reply("Something went wrong on my side. Check the bridge log.")
        except anthropic.APIConnectionError:
            log.warning("could not reach the Claude API")
            return Reply("I can't reach my brain. Check the internet connection.")

        if response.stop_reason == "refusal":
            log.warning("the model declined the request")
            return Reply("I can't help with that one.")
        if response.stop_reason == "max_tokens":
            log.warning("the reply was cut off at max_tokens")

        reply = self._parse(response)
        self._history.append({"role": "user", "content": text})
        self._history.append({"role": "assistant", "content": reply.text})
        return reply

    @staticmethod
    def _user_content(text: str, state: dict[str, Any] | None) -> str:
        snapshot = json.dumps(state, sort_keys=True) if state else "unavailable"
        return f"<game_state>\n{snapshot}\n</game_state>\n\n<player_message>\n{text}\n</player_message>"

    @staticmethod
    def _parse(response: Any) -> Reply:
        sentences: list[str] = []
        orders: list[Order] = []
        for block in response.content:
            if block.type == "text" and block.text.strip():
                sentences.append(block.text.strip())
            elif block.type == "tool_use":
                try:
                    orders.append(validate_order(block.name, block.input))
                except OrderError as error:
                    log.warning("dropped an invalid order from the model (%s): %s", block.name, error)
        text = " ".join(sentences)[:MAX_REPLY_TEXT] or ("On it." if orders else "...")
        return Reply(text=text, orders=orders)
