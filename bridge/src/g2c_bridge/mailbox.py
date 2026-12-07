"""File mailbox shared with the game (see ``mods/G2C_Companions/Scripts/core/ipc.lua``).

``outbox.jsonl``  game -> bridge, one JSON object per line
``inbox.jsonl``   bridge -> game, one JSON object per line
``state.json``    game -> bridge, latest world snapshot
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

MAX_READ_BYTES = 256 * 1024  # per poll
MAX_LINE_BYTES = 16 * 1024
MAX_STATE_BYTES = 256 * 1024


class Mailbox:
    def __init__(self, ipc_dir: Path, *, skip_existing: bool = True) -> None:
        self._outbox = ipc_dir / "outbox.jsonl"
        self._inbox = ipc_dir / "inbox.jsonl"
        self._state = ipc_dir / "state.json"
        # Messages written before the bridge started belong to an earlier run: do not answer them.
        self._offset = self._size(self._outbox) if skip_existing else 0

    @staticmethod
    def _size(path: Path) -> int:
        try:
            return path.stat().st_size
        except OSError:
            return 0

    def read_outbox(self) -> list[dict[str, Any]]:
        """Returns the new complete messages from the game, skipping lines that are not JSON objects."""
        size = self._size(self._outbox)
        if size < self._offset:  # the game started a new session and emptied the file
            self._offset = 0
        if size == self._offset:
            return []

        try:
            with self._outbox.open("rb") as file:
                file.seek(self._offset)
                data = file.read(min(size - self._offset, MAX_READ_BYTES))
        except OSError as error:
            log.warning("cannot read %s: %s", self._outbox.name, error)
            return []

        end = data.rfind(b"\n")
        if end < 0:
            if len(data) >= MAX_READ_BYTES:  # one endless line: skip it
                self._offset += len(data)
            return []
        self._offset += end + 1

        messages = []
        for line in data[:end].split(b"\n"):
            if not line.strip():
                continue
            message = self._decode(line) if len(line) <= MAX_LINE_BYTES else None
            if isinstance(message, dict):
                messages.append(message)
            else:
                log.warning("skipped an unreadable line in %s", self._outbox.name)
        return messages

    @staticmethod
    def _decode(raw: bytes) -> Any:
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None

    def read_state(self) -> dict[str, Any] | None:
        """Returns the latest snapshot, or None while the game has not written a readable one."""
        try:
            if self._state.stat().st_size > MAX_STATE_BYTES:
                return None
            state = self._decode(self._state.read_bytes())
        except OSError:
            return None
        return state if isinstance(state, dict) else None

    def send(self, message: dict[str, Any]) -> None:
        """Appends one message to the game's inbox."""
        line = json.dumps(message, ensure_ascii=True, separators=(",", ":"))
        with self._inbox.open("ab") as file:
            file.write(line.encode("ascii") + b"\n")
