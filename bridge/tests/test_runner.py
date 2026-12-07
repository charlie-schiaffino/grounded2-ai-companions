import json

from g2c_bridge.actions import validate_order
from g2c_bridge.brain import Reply
from g2c_bridge.mailbox import Mailbox
from g2c_bridge.runner import Runner


class ScriptedBrain:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def respond(self, text, state):
        self.calls.append((text, state))
        return self.replies.pop(0)


def game_writes(tmp_path, *messages):
    with (tmp_path / "outbox.jsonl").open("ab") as file:
        for message in messages:
            file.write(json.dumps(message).encode() + b"\n")


def inbox(tmp_path):
    return [json.loads(line) for line in (tmp_path / "inbox.jsonl").read_text().splitlines()]


def test_chat_is_answered_with_a_line_and_orders(tmp_path):
    order = validate_order("follow", {"companion": "Scout"}, new_id=lambda: "id-1")
    brain = ScriptedBrain(Reply("Coming!", [order]))
    runner = Runner(Mailbox(tmp_path), brain)
    (tmp_path / "state.json").write_text('{"v":1}')
    game_writes(tmp_path, {"type": "chat", "text": "come here", "seq": 1})

    assert runner.step() == 1

    assert brain.calls == [("come here", {"v": 1})]
    assert inbox(tmp_path) == [
        {"type": "say", "text": "Coming!"},
        {"type": "order", "id": "id-1", "companion": "Scout", "action": "follow", "params": {}},
    ]


def test_only_real_chat_reaches_the_brain(tmp_path, caplog):
    caplog.set_level("DEBUG")
    brain = ScriptedBrain()
    runner = Runner(Mailbox(tmp_path), brain)
    game_writes(
        tmp_path,
        {"type": "chat", "text": "   "},
        {"type": "chat", "text": 42},
        {"type": "order_accepted", "id": "id-1", "action": "follow"},
        {"type": "order_rejected", "id": "id-2", "reason": "unknown action"},
        {"type": "mystery"},
    )

    assert runner.step() == 0

    assert brain.calls == []
    assert not (tmp_path / "inbox.jsonl").exists()
    assert "accepted order id-1 (follow)" in caplog.text
    assert "rejected order id-2: unknown action" in caplog.text
    assert "ignored a message of type 'mystery'" in caplog.text


def test_run_polls_until_told_to_stop_and_survives_a_failed_step(tmp_path, caplog):
    brain = ScriptedBrain(Reply("one"), Reply("two"))
    runner = Runner(Mailbox(tmp_path), brain)
    sleeps = []
    calls = {"n": 0}
    real_step = runner.step

    def flaky_step():
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("disk hiccup")
        return real_step()

    def sleep(seconds):
        sleeps.append(seconds)
        game_writes(tmp_path, {"type": "chat", "text": f"message {len(sleeps)}"})

    runner.step = flaky_step
    runner.run(0.25, should_stop=lambda: len(sleeps) >= 3, sleep=sleep)

    assert sleeps == [0.25, 0.25, 0.25]
    assert "step failed" in caplog.text and "disk hiccup" in caplog.text
    # The message written during the failed step is picked up by the next one.
    assert [text for text, _ in brain.calls] == ["message 1", "message 2"]
