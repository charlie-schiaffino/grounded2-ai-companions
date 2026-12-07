import json

import pytest

from g2c_bridge import mailbox as mailbox_module
from g2c_bridge.mailbox import Mailbox


def write(path, text, mode="ab"):
    with path.open(mode) as file:
        file.write(text.encode("utf-8"))


def test_reads_only_messages_written_after_start(tmp_path):
    outbox = tmp_path / "outbox.jsonl"
    write(outbox, '{"type":"chat","text":"old"}\n')
    box = Mailbox(tmp_path)

    assert box.read_outbox() == []

    write(outbox, '{"type":"chat","text":"new"}\n')
    assert box.read_outbox() == [{"type": "chat", "text": "new"}]
    assert box.read_outbox() == []


def test_can_read_existing_messages_when_asked(tmp_path):
    write(tmp_path / "outbox.jsonl", '{"seq":1}\n{"seq":2}\n')

    assert Mailbox(tmp_path, skip_existing=False).read_outbox() == [{"seq": 1}, {"seq": 2}]


def test_missing_outbox_is_empty(tmp_path):
    assert Mailbox(tmp_path).read_outbox() == []


def test_half_written_line_waits_for_its_end(tmp_path):
    outbox = tmp_path / "outbox.jsonl"
    box = Mailbox(tmp_path)

    write(outbox, '{"seq":1}\n{"se')
    assert box.read_outbox() == [{"seq": 1}]

    write(outbox, 'q":2}\n')
    assert box.read_outbox() == [{"seq": 2}]


def test_incomplete_first_line_returns_nothing_yet(tmp_path):
    box = Mailbox(tmp_path)
    write(tmp_path / "outbox.jsonl", '{"seq":')

    assert box.read_outbox() == []


def test_unreadable_lines_are_skipped(tmp_path, caplog):
    box = Mailbox(tmp_path)
    write(tmp_path / "outbox.jsonl", 'not json\n[1,2]\n\n{"seq":3}\n')
    with (tmp_path / "outbox.jsonl").open("ab") as file:
        file.write(b"\xff\xfe\n")

    assert box.read_outbox() == [{"seq": 3}]
    assert caplog.text.count("skipped an unreadable line") == 3


def test_oversized_line_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(mailbox_module, "MAX_LINE_BYTES", 20)
    box = Mailbox(tmp_path)
    write(tmp_path / "outbox.jsonl", json.dumps({"text": "x" * 50}) + '\n{"seq":1}\n')

    assert box.read_outbox() == [{"seq": 1}]


def test_endless_line_does_not_block_the_mailbox(tmp_path, monkeypatch):
    monkeypatch.setattr(mailbox_module, "MAX_READ_BYTES", 16)
    box = Mailbox(tmp_path)
    outbox = tmp_path / "outbox.jsonl"
    write(outbox, "x" * 16)

    assert box.read_outbox() == []

    write(outbox, '\n{"seq":1}\n')
    assert box.read_outbox() == [{"seq": 1}]


def test_new_game_session_restarts_from_the_top(tmp_path):
    outbox = tmp_path / "outbox.jsonl"
    box = Mailbox(tmp_path)
    write(outbox, '{"seq":1}\n{"seq":2}\n')
    assert len(box.read_outbox()) == 2

    write(outbox, '{"seq":1}\n', mode="wb")  # the game emptied the file and wrote again

    assert box.read_outbox() == [{"seq": 1}]


def test_read_failure_is_logged_and_retried(tmp_path, monkeypatch, caplog):
    outbox = tmp_path / "outbox.jsonl"
    box = Mailbox(tmp_path)
    write(outbox, '{"seq":1}\n')
    real_open = type(outbox).open

    def locked(self, *args, **kwargs):
        raise PermissionError("locked by the game")

    monkeypatch.setattr(type(outbox), "open", locked)
    assert box.read_outbox() == []
    assert "cannot read outbox.jsonl" in caplog.text

    monkeypatch.setattr(type(outbox), "open", real_open)
    assert box.read_outbox() == [{"seq": 1}]


def test_state_snapshot(tmp_path):
    box = Mailbox(tmp_path)
    assert box.read_state() is None

    write(tmp_path / "state.json", '{"v":1,"companions":[]}')
    assert box.read_state() == {"v": 1, "companions": []}


@pytest.mark.parametrize("content", ['{"v":', "[1]", ""])
def test_unreadable_state_is_none(tmp_path, content):
    write(tmp_path / "state.json", content)

    assert Mailbox(tmp_path).read_state() is None


def test_oversized_state_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(mailbox_module, "MAX_STATE_BYTES", 10)
    write(tmp_path / "state.json", '{"v":1,"companions":[]}')

    assert Mailbox(tmp_path).read_state() is None


def test_send_appends_ascii_json_lines(tmp_path):
    box = Mailbox(tmp_path)

    box.send({"type": "say", "text": "¡Voy!"})
    box.send({"type": "say", "text": "two\nlines"})

    raw = (tmp_path / "inbox.jsonl").read_bytes()
    lines = raw.split(b"\n")
    assert raw.isascii() and len(lines) == 3 and lines[2] == b""
    assert [json.loads(line)["text"] for line in lines[:2]] == ["¡Voy!", "two\nlines"]
