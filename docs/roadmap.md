# Roadmap

The goal is **co-op**: you host a world, your friends join, and the companions help the
whole group. Only the host installs the mod and runs the bridge. See
[multiplayer](architecture.md#multiplayer-only-the-host-runs-the-mod) for why.

## Phase 0: recon (now)

- [x] `G2C_Recon`: dump classes, functions, properties, the live AI setup of nearby
      creatures, and who hosts the world and who is in it
- [x] Run it in a single-player world and read the dumps: AI controllers, blackboard keys,
      buggy and creature classes, harvesting, inventory and storage, building
- [ ] Run it again as the host of a multiplayer world with a friend connected: how players
      are named, whether the game's chat can be read on the host
- [x] Decide the companion's body from what the dumps show. It must be a creature the game
      already has, so guests see it without installing anything

## Phase 1: a companion that follows and fights

- [x] Console command, mailbox, order validation, state machine, roster
- [x] Run only on the host; do nothing when joining someone else's world
- [ ] Spawn or adopt a creature as a companion; keep it between sessions
- [x] `recruit`, `follow`, `stay`, `stop` and `attack` through the creature's own AI
- [ ] Confirm in the game that those calls behave as their names say
- [ ] `follow` and `stay`, with the player to follow as a parameter
- [ ] `attack` and `guard`: target selection and reuse of the creature's own attacks
- [ ] Check with a guest connected: the companion moves, animates and takes damage correctly
      on the guest's screen

## Phase 2: work

- [ ] `gather`: find resource nodes, harvest, pick up loose items
- [ ] A companion inventory, and `deposit` into chests and pallets
- [ ] Hauling of planks and stems

## Phase 3: the brain

- [x] Bridge with Claude: strict tools, validated orders, failures turned into speech
- [ ] Game state for the model: every player, nearby resources, threats, time of day
- [ ] Guests talk to the companions: read the game's chat on the host if it is exposed,
      otherwise an optional light mod for guests
- [ ] Who said it travels with every message, so "follow me" means the right player
- [ ] A limit of requests per player
- [ ] Events from the game to the model (attacked, task done, inventory full), so a
      companion can speak first

## Phase 4: more

- [ ] Help with building: bring materials to the blueprints the players place
- [ ] Defense events
- [ ] Several companions with their own personality and memory, assignable to players

## Out of scope for now

- A companion that decides where and what to build on its own
- Anything that writes into the save file
- Custom models or animations, which every player would have to install
