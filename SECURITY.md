# Security

## How the project is built to be safe

- **The mod never touches the network.** The Lua code that runs inside the game only reads
  and writes files in its own folder. All network traffic is in the bridge, a separate
  process you start yourself.
- **No secrets in the repository or in the game folder.** The bridge gets its Claude
  credentials from the Anthropic SDK's own lookup (`ant auth login` or the
  `ANTHROPIC_API_KEY` environment variable). Nothing in this repository reads, writes or
  logs a key.
- **Orders are data, never code.** What the model asks a companion to do is one of a fixed
  list of actions with typed, bounded parameters. Every order is validated twice, in the
  bridge before it is written and in the game before it is used, and an order with an
  unknown action, an unknown parameter or a value out of range is rejected whole. Nothing
  that comes from the model or from a file is ever evaluated.
- **Bounded input.** Both sides cap how much they read per poll, the length of a line, the
  nesting depth of JSON and the length of chat text.
- **Your save is not modified.** The mods keep their state in their own folders.

## What the bridge sends to Anthropic

When you chat with a companion, the bridge sends your message and a small snapshot of the
game state (your position and what each companion is doing) to the Claude API. Nothing else
from your computer is sent. Use `--dry-run` to run the bridge with no network access at all.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting on this repository (Security tab,
"Report a vulnerability") instead of opening a public issue.
