# Architecture

## Three layers

| Layer | Where it runs | Language | Job |
|---|---|---|---|
| Body | Inside the game, as a UE4SS mod | Lua 5.4 | Moves and acts every tick; validates orders |
| Mailbox | Files in the mod's `ipc` folder | JSON lines | Carries chat, orders and state between the two |
| Brain | A process on the player's computer | Python | Turns what the player says into a reply and orders |

The split follows one rule: **anything that must react within a frame stays in the game;
anything that needs a language model stays out of it.** A companion dodging a spider cannot
wait a second for an API call, and the game process should never hold credentials or open
connections.

## The body: `mods/G2C_Companions`

```
Scripts/
  main.lua            wiring: console command, loops
  config.lua          player settings
  core/
    json.lua          encoder/decoder, bounded and locale-independent
    ipc.lua           the mailbox: append, poll, atomic state write
    orders.lua        the list of actions and the validation of every order
    fsm.lua           finite state machine
    roster.lua        the companions and their current task
    commands.lua      parser for the `g2c` console command
    aim.lua           geometry: the nearest creature, the one in front of the player
    log.lua           console and log.txt
  game/
    world.lua         reads the world: the host's character, the creatures around it
    body.lua          the calls on the game's own AI: follow, attack, hold, change team
    behaviors.lua     what a companion's creature does in each state
    recruit.lua       binds a wild creature to a companion and lets it go
```

Everything under `core/` is pure Lua with no game calls, which is why it can be tested
outside the game. `main.lua` and `game/` are the only files that touch UE4SS and Unreal, and
the tests run them against a stand-in that records the calls they make.

A companion acts through a creature that already exists in the world: `g2c recruit` binds
the nearest wild one. The mod does not write its own pathfinding or combat. It calls the
functions every creature's `SurvivalAIController` already has (`SetFollowTarget`,
`SetTarget`, `SetHomeLocation`) and moves the creature to the player's team with
`TeamComponent.ChangeTeam`, so the game's behavior trees do the walking and the fighting,
and the host replicates the result to the guests like any other creature.

Each companion owns a state machine with one state per task: `idle`, `following`, `staying`,
`gathering`, `depositing`, `guarding`, `attacking`. An order moves the machine to the
matching state. The behaviors behind those states are plugged into `Roster.new(behaviors)`.
`following`, `staying`, `attacking` and `idle` have one; the working states (`gathering`,
`depositing`, `guarding`) wait for the game functions that harvest and carry.

## The brain: `bridge/`

```
src/g2c_bridge/
  __main__.py   command line
  config.py     settings from environment variables
  mailbox.py    the Python side of the mailbox
  actions.py    the list of actions, Claude tool definitions, order validation
  brain.py      the Claude request and the parsing of its response
  runner.py     the loop
```

One request per player message. The request carries the system prompt, one tool per action,
the last few exchanges as plain text, and the new message together with the current game
state. Claude answers with text (the line shown in the game) and zero or more tool calls
(the orders).

There is no tool-result round trip: orders run in the game over seconds or minutes, long
after the request has returned. What the companions are doing reaches the model through the
game state in the next message.

Design choices in the request:

- **Strict tools.** Each tool sets `strict: true`, so the input always matches the schema.
  Ranges are still checked in code, because strict schemas do not carry numeric limits.
- **No forced tool choice.** The model decides whether a message is an order or just chat.
- **Low effort by default.** Replies are one or two sentences and the player is waiting.
- **Failures become speech.** A network error, a rate limit or a refusal turns into a short
  line from the companion, never into a crash or a silent drop.

## Multiplayer: only the host runs the mod

The target is co-op with friends. The design rests on how Unreal games share a world: the
host simulates it, creature AI included, and the game replicates the result to the guests.
These points are assumptions until the recon and a test with a guest confirm them for
Grounded 2.

- **The mod and the bridge run on the host only.** Creature AI exists only there, so that
  is the only place a companion can be driven from. When the player joins someone else's
  world, the mod stays idle.
- **A companion is a creature the game already has.** The game already replicates its own
  creatures: position, animation, health. Guests then see the companions with nothing
  installed. A custom model would force every player to install the mod.
- **What companions do is shared.** Gathering, storing and fighting happen in the host's
  world, so everyone sees the result.
- **One bridge, one set of credentials.** Only the host talks to the Claude API. Guests
  never need a key.

What multiplayer adds to the protocol, once the recon shows how the game names players:

- Chat messages carry who said them.
- The state lists every player, not just the local one.
- `follow` and `attack` take the player they refer to.
- The bridge limits requests per player.

How guests talk to a companion is open. If the game's own chat can be read on the host,
guests need nothing. If not, a light optional mod for guests forwards their messages.

## The recon mod: `mods/G2C_Recon`

A separate, read-only mod. It exists because companion behaviors must call the game's real
functions, and guessing their names produces code that fails silently. Recon writes what is
actually there: classes, functions with parameters, properties with types, and the live AI
setup (controller, brain, blackboard keys) of the creatures near the player.

## Testing without the game

- `bridge/tests/test_lua_core.py` runs the pure Lua modules in an embedded Lua 5.4 and
  checks them against the Python side: the same JSON, the same actions, the same mailbox.
- `bridge/tests/test_lua_mods.py` runs both mods' `main.lua` against
  `tests/lua_stubs/game.lua`, a small stand-in for UE4SS and Unreal objects.
- The Claude client is a fake; no test opens a connection.

What the tests cannot show is whether the real game objects behave like the stand-ins.
That is checked in the game.
