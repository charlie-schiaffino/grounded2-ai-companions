-- The companions and what each one is doing. Pure bookkeeping: the behaviors that move a
-- creature in the world (game/behaviors.lua) plug into the states below, and a companion's
-- creature, when it has one, is the opaque `body` table ({ id, class, ... }).
local Fsm = require("core.fsm")
local Json = require("core.json")

local Roster = {}
Roster.__index = Roster

-- order action -> state name
local STATE_FOR_ACTION = {
    follow = "following",
    stay = "staying",
    stop = "idle",
    gather = "gathering",
    deposit = "depositing",
    guard = "guarding",
    attack = "attacking",
}

-- `behaviors` maps a state name to { enter, update, exit }; states without one do nothing yet.
function Roster.new(behaviors)
    return setmetatable({ companions = {}, order = {}, behaviors = behaviors or {} }, Roster)
end

function Roster:add(name)
    if self.companions[name] then return false end
    local states = {}
    for _, state in pairs(STATE_FOR_ACTION) do states[state] = self.behaviors[state] or {} end
    local companion = { name = name, params = {} }
    companion.fsm = Fsm.new(states, "idle", companion)
    self.companions[name] = companion
    self.order[#self.order + 1] = name
    return true
end

function Roster:get(name) return self.companions[name] end

-- The companions, in the order they were added.
function Roster:list()
    local list = {}
    for _, name in ipairs(self.order) do list[#list + 1] = self.companions[name] end
    return list
end

function Roster:firstWithoutBody()
    for _, companion in ipairs(self:list()) do
        if not companion.body then return companion end
    end
    return nil
end

-- Set of the creature ids already bound to a companion.
function Roster:bodyIds()
    local ids = {}
    for _, companion in ipairs(self:list()) do
        if companion.body then ids[companion.body.id] = true end
    end
    return ids
end

-- Applies a validated order. Returns how many companions took it.
function Roster:apply(order)
    local state = STATE_FOR_ACTION[order.action]
    local taken = 0
    for _, name in ipairs(self.order) do
        if order.companion == "all" or order.companion == name then
            local companion = self.companions[name]
            companion.params = order.params
            companion.fsm:go(state, order.params)
            taken = taken + 1
        end
    end
    return taken
end

function Roster:update(dt)
    for _, name in ipairs(self.order) do self.companions[name].fsm:update(dt) end
end

-- What the bridge sees in state.json. `observe(body)`, when given, adds what the game
-- says the companion's creature is doing right now.
function Roster:snapshot(observe)
    local list = Json.array()
    for _, name in ipairs(self.order) do
        local companion = self.companions[name]
        list[#list + 1] = {
            name = name,
            task = companion.fsm.current,
            params = companion.params,
            creature = companion.body and companion.body.class or nil,
            observed = companion.body and observe and observe(companion.body) or nil,
        }
    end
    return list
end

return Roster
