# g2c-bridge

The process that connects the `G2C_Companions` mod to the Claude API. It reads what the
player says from the mod's mailbox, asks Claude, and writes back a line of chat and
validated orders.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\g2c-bridge.exe --ipc-dir "<game>\Augusta\Binaries\Win64\ue4ss\Mods\G2C_Companions\ipc"
```

| Option | Meaning |
|---|---|
| `--ipc-dir PATH` | The mod's `ipc` folder (or set `G2C_IPC_DIR`) |
| `--dry-run` | Answer without calling the Claude API: no credentials, no network |
| `--once` | Handle the pending messages and exit |
| `--interval SECONDS` | Time between polls, default 0.5 |
| `--verbose` | Log debug messages |

Credentials come from the Anthropic SDK: `ant auth login`, or the `ANTHROPIC_API_KEY`
environment variable. See the [repository README](../README.md) for the settings and
[docs/protocol.md](../docs/protocol.md) for the message format.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
```
