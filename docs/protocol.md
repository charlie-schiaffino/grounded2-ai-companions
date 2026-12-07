# Protocol (version 1)

The game and the bridge exchange messages through three files in
`ue4ss/Mods/G2C_Companions/ipc/`.

| File | Writer | Reader | Content |
|---|---|---|---|
| `outbox.jsonl` | game | bridge | One JSON object per line |
| `inbox.jsonl` | bridge | game | One JSON object per line |
| `state.json` | game | bridge | The latest snapshot, replaced as a whole |

## Rules

- Each side only **appends** to its own file and remembers the byte offset it has read in
  the other one.
- A line counts only when it ends with `\n`. A half-written line is left for the next poll.
- The game empties both `.jsonl` files when the mod starts. A reader that finds a file
  shorter than its offset starts again from the top.
- The bridge ignores what was already in `outbox.jsonl` when it started.
- `state.json` is written to `state.json.tmp` and then renamed, so a reader never sees half
  a file. A reader that finds it missing or unreadable treats the state as unavailable.
- Lines are UTF-8. The bridge writes ASCII with `\u` escapes.
- Limits: 16 KB per line, 256 KB per poll, 256 KB for the state, JSON nesting of 32.
- A line that is not a JSON object, or is too long, is skipped and counted.

## Game to bridge (`outbox.jsonl`)

Every message carries `seq`, a counter that starts at 1 each session.

```json
{"type": "chat", "text": "come with me", "seq": 1}
{"type": "order_accepted", "id": "9f1c...", "action": "follow", "companions": 1, "seq": 2}
{"type": "order_rejected", "id": "9f1c...", "reason": "unknown action", "seq": 3}
```

## Bridge to game (`inbox.jsonl`)

```json
{"type": "say", "text": "On my way!"}
{"type": "order", "id": "9f1c...", "companion": "Scout", "action": "gather", "params": {"resource": "sap", "amount": 5}}
```

### Orders

| Field | Rule |
|---|---|
| `id` | 1-64 characters: letters, digits, `_`, `-` |
| `companion` | A companion's name or `all`; 1-32 characters: letters, digits, space, `_`, `-` |
| `action` | One of the actions below |
| `params` | Exactly the parameters of that action: none missing, none extra |

| Action | Parameters | Meaning |
|---|---|---|
| `follow` | | Follow the player |
| `stay` | | Stay at the current spot |
| `stop` | | Drop the current task |
| `deposit` | | Store what the companion carries in the nearest storage |
| `attack` | | Attack what the player is fighting or looking at |
| `gather` | `resource`: text, 1-40 characters; `amount`: whole number, 1-999 | Collect a resource |
| `guard` | `radius_m`: number, 1-50 | Guard the area around the current spot |

The table lives in two places that a test keeps identical:
`mods/G2C_Companions/Scripts/core/orders.lua` and `bridge/src/g2c_bridge/actions.py`.
Adding an action means changing both, plus this document.

## State (`state.json`)

```json
{
  "v": 1,
  "time": 1796601600,
  "player": {"location": {"x": 1200.0, "y": -340.5, "z": 88.0}},
  "companions": [{"name": "Scout", "task": "following", "params": {}, "creature": "BP_Ant_C"}]
}
```

`player.location` is absent while no world is loaded, and `creature` (the class of the
creature a companion acts through) is absent until the companion is given one with
`g2c recruit`. A companion with a creature also carries `observed`: what the game itself
reports about that creature (`behavior`, `follows`, `target`, `in_combat`,
`relation_to_player`, `distance`), read back from its AI. Fields the game does not answer
are left out. Locations are in Unreal units
(100 units = 1 meter).
