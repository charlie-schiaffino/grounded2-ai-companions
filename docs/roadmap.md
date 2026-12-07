# Roadmap

## Phase 0: recon (now)

- [x] `G2C_Recon`: dump classes, functions, properties and the live AI setup of nearby creatures
- [ ] Run it in the game and read the dumps: AI controllers, blackboard keys, buggy and
      creature classes, harvesting, inventory and storage, building
- [ ] Decide the companion's body from what the dumps show (a tamed creature that reuses the
      game's own AI, or a custom one)

## Phase 1: a companion that follows and fights

- [x] Console command, mailbox, order validation, state machine, roster
- [ ] Spawn or adopt a creature as a companion; keep it between sessions
- [ ] `follow` and `stay`: movement with the game's navigation
- [ ] `attack` and `guard`: target selection and reuse of the creature's own attacks
- [ ] Show the companion's lines with the game's own notifications instead of the console

## Phase 2: work

- [ ] `gather`: find resource nodes, harvest, pick up loose items
- [ ] A companion inventory, and `deposit` into chests and pallets
- [ ] Hauling of planks and stems

## Phase 3: the brain

- [x] Bridge with Claude: strict tools, validated orders, failures turned into speech
- [ ] Richer game state for the model: nearby resources, threats, time of day, inventory
- [ ] Events from the game to the model (attacked, task done, inventory full), so a
      companion can speak first
- [ ] An in-game chat window instead of the console

## Phase 4: more

- [ ] Help with building: bring materials to the blueprints the player places
- [ ] Defense events
- [ ] Several companions with their own personality and memory
- [ ] Co-op

## Out of scope for now

- A companion that decides where and what to build on its own
- Anything that writes into the player's save file
