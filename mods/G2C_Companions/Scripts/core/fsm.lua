-- Small finite state machine that drives one companion.
--
-- A state is a table with optional functions:
--   enter(context, args)        called when the state starts
--   update(context, dt)         called every tick; may return the next state name and its args
--   exit(context)               called when the state ends
local Fsm = {}
Fsm.__index = Fsm

function Fsm.new(states, initial, context)
    assert(states[initial], "fsm: unknown initial state '" .. tostring(initial) .. "'")
    local self = setmetatable({ states = states, context = context, current = nil, args = nil }, Fsm)
    self:go(initial)
    return self
end

-- Switches to `name`. Returns false when the state does not exist (the current one is kept).
function Fsm:go(name, args)
    local nextState = self.states[name]
    if not nextState then return false end
    local previous = self.current and self.states[self.current]
    if previous and previous.exit then previous.exit(self.context) end
    self.current, self.args = name, args
    if nextState.enter then nextState.enter(self.context, args) end
    return true
end

-- Runs the current state once; follows at most one transition per tick.
function Fsm:update(dt)
    local state = self.states[self.current]
    if not state.update then return end
    local nextName, nextArgs = state.update(self.context, dt)
    if nextName and nextName ~= self.current then self:go(nextName, nextArgs) end
end

return Fsm
