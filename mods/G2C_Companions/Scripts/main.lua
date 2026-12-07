-- G2C_Companions: AI companions for Grounded 2.
--
-- This file wires the game to the pure modules in core/: console commands go out to the
-- bridge, replies and orders come back, and every order is validated before a companion
-- acts on it through the creature it was given (game/). The mod never talks to the
-- network; the bridge process does.
local scriptDir = debug.getinfo(1, "S").source:match("^@(.*[\\/])") or "ue4ss/Mods/G2C_Companions/Scripts/"
package.path = scriptDir .. "?.lua;" .. package.path

local MOD_DIR = (scriptDir:gsub("[\\/]Scripts[\\/]$", "/"))
local VERSION = "0.2.1"

local UEHelpers = require("UEHelpers")
local Config = (require("config"))
local Log = require("core.log")
local Ipc = require("core.ipc")
local Orders = require("core.orders")
local Roster = require("core.roster")
local Commands = require("core.commands")
local Aim = require("core.aim")
local World = require("game.world")
local Body = require("game.body")

Log.debugEnabled = Config.debug
Log.open(MOD_DIR)
Log.info("v" .. VERSION .. " starting")

local ipc = Ipc.new(MOD_DIR .. "ipc/")
local ready, resetErr = ipc:reset()
if not ready then Log.error("cannot write to the ipc folder: " .. tostring(resetErr)) end

local roster
local deps = {
    world = World, body = Body, aim = Aim, config = Config, log = Log,
    bodyIds = function() return roster:bodyIds() end,
}
roster = Roster.new(require("game.behaviors")(deps))
for _, name in ipairs(Config.companions) do roster:add(name) end
local Recruit = require("game.recruit")(deps)

local localOrders = 0

---------------------------------------------------------------------------
-- Game -> bridge
---------------------------------------------------------------------------

local function playerLocation()
    local ok, where = pcall(function()
        local pawn = UEHelpers.GetPlayerController().Pawn
        if not pawn:IsValid() then return nil end
        local location = pawn:K2_GetActorLocation()
        return { x = location.X, y = location.Y, z = location.Z }
    end)
    return ok and where or nil
end

local function observe(body)
    return Body.observe(body.pawn, (World.player()))
end

-- One line per companion whenever what the game reports about its creature changes, so
-- log.txt shows whether an order was obeyed.
local lastSeen = {}
local function logObserved(companions)
    for _, companion in ipairs(companions) do
        local seen = companion.observed
        local text = seen and string.format("behavior=%s follows=%s target=%s combat=%s relation=%s",
            tostring(seen.behavior), tostring(seen.follows), tostring(seen.target), tostring(seen.in_combat),
            tostring(seen.relation_to_player)) or nil
        if text ~= lastSeen[companion.name] then
            lastSeen[companion.name] = text
            Log.info(companion.name .. " observed: " .. (text and (text .. " distance=" .. tostring(seen.distance))
                or "no creature"))
        end
    end
end

local function writeState()
    local companions = roster:snapshot(observe)
    logObserved(companions)
    local ok, err = ipc:writeState({
        v = Orders.VERSION,
        time = os.time(),
        player = { location = playerLocation() },
        companions = companions,
    })
    if not ok then Log.debug("state.json not written: " .. tostring(err)) end
end

---------------------------------------------------------------------------
-- Bridge -> game
---------------------------------------------------------------------------

local function applyOrder(message, source)
    local order, problem = Orders.validate(message)
    if not order then
        Log.warn("order rejected (" .. source .. "): " .. tostring(problem))
        ipc:send({ type = "order_rejected", id = tostring(message.id), reason = problem })
        return
    end
    local taken = roster:apply(order)
    Log.info(string.format("order %s -> %s (%d companion(s))", order.action, order.companion, taken))
    ipc:send({ type = "order_accepted", id = order.id, action = order.action, companions = taken })
end

local function handle(message)
    if message.type == "say" and type(message.text) == "string" then
        Log.info((message.companion and (tostring(message.companion) .. ": ") or "") .. message.text:sub(1, 500))
    elseif message.type == "order" then
        applyOrder(message, "bridge")
    else
        Log.debug("ignored message of type " .. tostring(message.type))
    end
end

-- Runs `fn` and logs what it raises, so one failure cannot stop a loop or a command.
local function guarded(name, fn)
    return function()
        local ok, err = pcall(fn)
        if not ok then Log.error(name .. ": " .. tostring(err)) end
    end
end

---------------------------------------------------------------------------
-- Console
---------------------------------------------------------------------------

RegisterConsoleCommandHandler(Config.command, function(_, params, output)
    -- `output` is the game console, and it only exists while this handler runs: using it
    -- from work deferred to the game thread crashes the game (pcall cannot catch that).
    -- Deferred work reports through Log, which goes to log.txt and the UE4SS console.
    local function reply(text)
        Log.info(text)
        pcall(function() output:Log(text) end)
    end
    local LATER = "working on it; the result goes to ue4ss/Mods/G2C_Companions/log.txt"

    local command, usage = Commands.parse(params)
    if not command then
        reply(usage)
    elseif command.kind == "status" then
        for _, companion in ipairs(roster:snapshot()) do
            reply(companion.name .. ": " .. companion.task .. " (" .. (companion.creature or "no creature") .. ")")
        end
    elseif command.kind == "recruit" then
        reply(LATER)
        ExecuteInGameThread(guarded("recruit", function()
            local companion, problem = Recruit.recruit(roster, command.companion)
            if not companion then return Log.info("not recruited: " .. problem) end
            Log.info(companion.name .. " is now a " .. companion.body.class .. (problem and (" (" .. problem .. ")") or ""))
            localOrders = localOrders + 1
            applyOrder({ id = "console-" .. localOrders, action = "follow", companion = companion.name, params = {} },
                "recruit")
        end))
    elseif command.kind == "release" then
        reply(LATER)
        ExecuteInGameThread(guarded("release", function()
            Log.info(Recruit.release(roster, command.companion) .. " companion(s) released")
        end))
    elseif command.kind == "say" then
        local sent, err = ipc:send({ type = "chat", text = command.text })
        reply(sent and "sent to the bridge" or ("not sent: " .. tostring(err)))
    elseif command.kind == "order" then
        localOrders = localOrders + 1
        command.id = "console-" .. localOrders
        reply(LATER)
        ExecuteInGameThread(guarded("order", function() applyOrder(command, "console") end))
    end
    return true
end)

---------------------------------------------------------------------------
-- Loops (game thread)
---------------------------------------------------------------------------

LoopInGameThreadWithDelay(Config.pollMs, guarded("poll", function()
    local messages, rejected = ipc:poll()
    if rejected > 0 then Log.warn(rejected .. " unreadable line(s) in inbox.jsonl") end
    for _, message in ipairs(messages) do handle(message) end
    roster:update(Config.pollMs / 1000)
end))

LoopInGameThreadWithDelay(Config.stateMs, guarded("state", writeState))

Log.info("ready: type '" .. Config.command .. " say hello' in the console")
