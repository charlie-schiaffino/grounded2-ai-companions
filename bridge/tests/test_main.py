import json

import pytest

from g2c_bridge import __main__ as cli
from g2c_bridge.brain import ClaudeBrain


@pytest.fixture
def no_real_client(monkeypatch, client):
    """Replaces the SDK client constructor, so no credentials are looked up and nothing connects."""
    monkeypatch.setattr(cli.anthropic, "Anthropic", lambda: client)
    return client


def chat(tmp_path, text):
    with (tmp_path / "outbox.jsonl").open("ab") as file:
        file.write(json.dumps({"type": "chat", "text": text}).encode() + b"\n")


def test_dry_run_once_answers_pending_chat(tmp_path):
    chat(tmp_path, "stay here")

    assert cli.main(["--ipc-dir", str(tmp_path), "--dry-run", "--once"], env={}) == 0

    lines = [json.loads(line) for line in (tmp_path / "inbox.jsonl").read_text().splitlines()]
    assert lines[0] == {"type": "say", "text": "(dry run) heard: stay here"}
    assert lines[1]["action"] == "stay" and lines[1]["companion"] == "all"


def test_ipc_dir_can_come_from_the_environment(tmp_path):
    chat(tmp_path, "hello")

    assert cli.main(["--dry-run", "--once"], env={"G2C_IPC_DIR": str(tmp_path)}) == 0
    assert (tmp_path / "inbox.jsonl").exists()


@pytest.mark.parametrize("argv", [[], ["--ipc-dir", "does-not-exist"]])
def test_missing_ipc_dir_is_an_error(argv, caplog):
    assert cli.main([*argv, "--dry-run", "--once"], env={}) == 2
    assert "ipc folder not found" in caplog.text


def test_bad_interval_is_an_error(tmp_path, caplog):
    assert cli.main(["--ipc-dir", str(tmp_path), "--dry-run", "--interval", "0"], env={}) == 2
    assert "--interval must be between" in caplog.text


def test_bad_settings_are_an_error(tmp_path, caplog):
    assert cli.main(["--ipc-dir", str(tmp_path), "--once"], env={"G2C_EFFORT": "extreme"}) == 2
    assert "G2C_EFFORT must be one of" in caplog.text


def test_live_mode_builds_the_claude_brain_from_settings(tmp_path, no_real_client, monkeypatch):
    built = {}

    class StopAfterOnePoll:
        def __init__(self, mailbox, brain):
            built["brain"] = brain

        def run(self, interval):
            built["interval"] = interval
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "Runner", StopAfterOnePoll)

    code = cli.main(
        ["--ipc-dir", str(tmp_path), "--interval", "1.5", "--verbose"], env={"G2C_EFFORT": "medium"}
    )

    assert code == 0
    assert isinstance(built["brain"], ClaudeBrain) and built["interval"] == 1.5
    assert built["brain"]._settings.effort == "medium"
    assert built["brain"]._client is no_real_client


def test_environment_defaults_to_the_process_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("G2C_IPC_DIR", str(tmp_path))

    assert cli.main(["--dry-run", "--once"]) == 0
