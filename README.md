# Grounded 2 AI Companions

[![CI](https://github.com/charlie-schiaffino/grounded2-ai-companions/actions/workflows/ci.yml/badge.svg)](https://github.com/charlie-schiaffino/grounded2-ai-companions/actions/workflows/ci.yml)

A mod for **Grounded 2** that gives you AI companions: creatures that follow you, gather,
haul, guard your base and fight alongside you, and that you can talk to in plain language
through the Claude API. It is designed for co-op: the host installs the mod, and friends who
join see and benefit from the companions without installing anything.

> **Status: early development.** The plumbing works end to end and is tested: the console
> command, the file mailbox, the bridge and the Claude tool calls. The companions do not
> move in the world yet. That needs the game's own AI functions, which the recon mod in this
> repository maps first. See the [roadmap](docs/roadmap.md).

This is an unofficial fan project, not affiliated with or endorsed by Obsidian Entertainment
or Xbox Game Studios. It contains no game assets.

## How it works

```
 Grounded 2 (UE4SS Lua)                         Your computer                 Anthropic
┌────────────────────────┐   files in ipc/   ┌──────────────────┐   HTTPS   ┌────────────┐
│ G2C_Companions mod     │ ── outbox.jsonl ─▶│ g2c-bridge       │ ────────▶ │ Claude API │
│  state machine / tick  │ ── state.json ──▶ │  validates orders│ ◀──────── │ tool calls │
│  validates every order │ ◀─ inbox.jsonl ── │  (Python)        │           └────────────┘
└────────────────────────┘                   └──────────────────┘
```

- **The body** runs inside the game: a per-companion state machine ticking several times a
  second. No language model is involved at this level, so it reacts instantly.
- **The brain** is a small Python process outside the game. When you say something, it sends
  your message and a snapshot of the game state to Claude, which replies with a line of chat
  and with tool calls such as `gather(resource="sap", amount=5)`.
- **The mailbox** between them is three files. UE4SS Lua cannot open network connections,
  and this way the mod never needs to.

More detail: [architecture](docs/architecture.md), [protocol](docs/protocol.md).

## Repository layout

```
mods/
  G2C_Recon/         read-only mod that dumps the game's AI, creature and inventory classes
  G2C_Companions/    the companion mod (console command, mailbox, orders, state machine)
bridge/              Python process that talks to the Claude API
  src/g2c_bridge/
  tests/             Python tests, plus the Lua modules run in an embedded Lua 5.4
scripts/install.ps1  copies the mods into the game
docs/                architecture, protocol, roadmap
```

## Requirements

- Grounded 2 on Steam
- [UE4SS for Grounded 2](https://www.nexusmods.com/grounded2/mods/52)
- Python 3.11 or newer, for the bridge

## Install

Back up your saves first (`%LOCALAPPDATA%\Augusta\Saved\SaveGames`), then:

```powershell
.\scripts\install.ps1 -GameDir "C:\Program Files (x86)\Steam\steamapps\common\Grounded2"
```

Add `-Mod G2C_Recon` or `-Mod G2C_Companions` to install just one, and `-Uninstall` to
remove them.

## Recon: map what the game exposes

1. Install `G2C_Recon` and load a world. Stand near some creatures, ideally near a buggy.
2. Press **Ctrl+F8**, or type `g2c_recon` in the console. The game may freeze for a few
   seconds.
3. Three files appear in `Augusta\Binaries\Win64\ue4ss\Mods\G2C_Recon\output`:
   - `world.txt`: who hosts the world and who is in it, your pawn, the pawns nearby with their AI controller, brain,
     the objects they reference and their current blackboard values, the keys of every blackboard in use (with the
     values of each enum), and a count of the actors around you by class.
   - `classes_seen.txt`: the game classes of everything met while writing `world.txt`, with their parents, functions
     and properties. Engine classes are left out.
   - `classes.txt`: every loaded class whose name matches the keywords in
     `Scripts\config.lua`, with its parents, functions and properties.

The recon mod only reads. It changes nothing in the game or in your save.

## Talk to a companion

Install `G2C_Companions`, then start the bridge and point it at the mod's `ipc` folder:

```powershell
cd bridge
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\g2c-bridge.exe --ipc-dir "<game>\Augusta\Binaries\Win64\ue4ss\Mods\G2C_Companions\ipc"
```

Credentials: sign in once with `ant auth login`, or set the `ANTHROPIC_API_KEY` environment
variable. To try everything without credentials or network, add `--dry-run`.

In the game console:

| Command | What it does |
|---|---|
| `g2c say come with me and bring some sap` | Sends the message to the brain |
| `g2c recruit` | Gives a companion the nearest wild creature as its body; it joins your team and follows you |
| `g2c release` | Returns the creature to the wild |
| `g2c order follow` | Gives an order directly, without the brain |
| `g2c order attack` | The companion fights the creature you are looking at, then follows again |
| `g2c order stay` | The companion holds the spot where it stands |
| `g2c order gather to=Scout resource=sap amount=5` | An order with parameters, for one companion |
| `g2c status` | Shows what each companion is doing |

`recruit` and the orders move a real creature only on the computer that hosts the world.
`follow`, `stay`, `stop` and `attack` act in the game; `gather`, `deposit` and `guard` are
accepted and remembered, but do nothing yet.

Settings for the bridge are environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `G2C_MODEL` | `claude-opus-5-5` | Claude model |
| `G2C_EFFORT` | `low` | `low`, `medium`, `high`, `xhigh` or `max` |
| `G2C_MAX_TOKENS` | `16000` | Upper bound for one reply |
| `G2C_FALLBACKS` | `on` | Server-side fallback when a model declines; turn `off` for models that reject it |
| `G2C_HISTORY_TURNS` | `10` | How many past exchanges are remembered |
| `G2C_IPC_DIR` | | The `ipc` folder, instead of `--ipc-dir` |

## Development

```powershell
cd bridge
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check .
```

- The tests never open a connection: the Claude client is a fake, and the Lua modules run
  in an embedded Lua 5.4 interpreter against a stand-in for UE4SS.
- Coverage of the bridge must stay at or above 95% (it is at 100%).
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/).

## Security

See [SECURITY.md](SECURITY.md). In short: the mod never touches the network, no secret
lives in this repository or in the game folder, and every order is validated on both sides
before a companion acts on it.

## License

[MIT](LICENSE)
