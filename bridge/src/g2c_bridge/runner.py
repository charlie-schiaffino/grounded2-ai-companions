"""The bridge loop: read what the game wrote, ask the brain, write the answer back."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from .brain import Brain
from .mailbox import Mailbox

log = logging.getLogger(__name__)


class Runner:
    def __init__(self, mailbox: Mailbox, brain: Brain) -> None:
        self._mailbox = mailbox
        self._brain = brain

    def step(self) -> int:
        """Handles every new message from the game. Returns how many chat messages were answered."""
        answered = 0
        for message in self._mailbox.read_outbox():
            kind = message.get("type")
            text = message.get("text")
            if kind == "chat" and isinstance(text, str) and text.strip():
                self._answer(text)
                answered += 1
            elif kind == "order_rejected":
                log.warning("the game rejected order %s: %s", message.get("id"), message.get("reason"))
            elif kind == "order_accepted":
                log.info("the game accepted order %s (%s)", message.get("id"), message.get("action"))
            else:
                log.debug("ignored a message of type %r", kind)
        return answered

    def _answer(self, text: str) -> None:
        log.info("player: %s", text)
        reply = self._brain.respond(text, self._mailbox.read_state())
        log.info("reply: %s (%d order(s))", reply.text, len(reply.orders))
        self._mailbox.send({"type": "say", "text": reply.text})
        for order in reply.orders:
            self._mailbox.send(order.to_message())

    def run(
        self,
        interval: float,
        should_stop: Callable[[], bool] = lambda: False,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Polls until ``should_stop`` returns true. A failed step is logged and the loop goes on."""
        while not should_stop():
            try:
                self.step()
            except Exception:
                log.exception("step failed")
            sleep(interval)
