-- A tiny stand-in for the UE4SS Lua API and the game objects the mods touch, so the
-- game-facing scripts can run in a plain Lua 5.4 interpreter during the tests.
local Game = { classes = {}, actors = {}, commands = {}, loops = {}, keys = {}, printed = {} }

local function fname(text)
    return { ToString = function() return text end }
end

Game.invalid = { IsValid = function() return false end }

function Game.property(name, kind, inner)
    return {
        GetFName = function() return fname(name) end,
        GetClass = function() return { GetFName = function() return fname(kind) end } end,
        GetPropertyClass = function()
            if not inner then error("not an object property") end
            return inner
        end,
        GetStruct = function() return inner end,
        GetInner = function() return inner end,
    }
end

function Game.func(name, params)
    return {
        GetFName = function() return fname(name) end,
        ForEachProperty = function(_, callback)
            for _, param in ipairs(params or {}) do
                if callback(param) ~= nil then break end
            end
        end,
    }
end

-- kind: the meta class ("Class" or "BlueprintGeneratedClass")
function Game.class(name, parent, members, kind)
    members = members or {}
    local class = { name = name, parent = parent }
    function class:IsValid() return true end
    function class:IsClass() return true end
    function class:GetFName() return fname(name) end
    function class:GetFullName() return (kind or "Class") .. " /Script/" .. (members.module or "Game") .. "." .. name end
    function class:GetSuperStruct() return parent or Game.invalid end
    function class:ForEachFunction(callback)
        if members.broken then error("reflection failed") end
        for _, fn in ipairs(members.functions or {}) do
            if callback(fn) ~= nil then break end -- like the game: any returned value stops
        end
    end
    function class:ForEachProperty(callback)
        for _, prop in ipairs(members.properties or {}) do
            if callback(prop) ~= nil then break end
        end
    end
    Game.classes[kind or "Class"] = Game.classes[kind or "Class"] or {}
    table.insert(Game.classes[kind or "Class"], class)
    return class
end

function Game.object(name, class, fields)
    local object = fields or {}
    function object:IsValid() return true end
    function object:IsClass() return false end
    function object:GetFName() return fname(name) end
    function object:GetFullName() return class.name .. " /Game/Map." .. name end
    function object:GetClass() return class end
    function object:IsA(wanted)
        local current = class
        while current and current ~= Game.invalid do
            if current == wanted then return true end
            current = current.parent
        end
        return false
    end
    return object
end

function Game.actor(name, class, location, fields)
    local actor = Game.object(name, class, fields)
    function actor:K2_GetActorLocation()
        if not location then error("no root component") end
        return location
    end
    function actor:K2_GetComponentsByClass() return actor.components or {} end
    table.insert(Game.actors, actor)
    return actor
end

---------------------------------------------------------------------------
-- UE4SS globals
---------------------------------------------------------------------------

Key = { F8 = 119 }
ModifierKey = { CONTROL = 2 }

local realPrint = print
function print(text) table.insert(Game.printed, text) end
Game.realPrint = realPrint

function FindAllOf(name)
    if name == "Actor" then return Game.actors end
    if Game.found and Game.found[name] then return Game.found[name] end
    return Game.classes[name]
end

function FName(text) return text end

function ForEachUObject(callback)
    if Game.scanFails then error("object array unavailable") end
    for _, list in pairs(Game.classes) do
        for _, class in ipairs(list) do callback(class) end
    end
    for _, actor in ipairs(Game.actors) do callback(actor) end
end

function StaticFindObject(path)
    return Game.statics and Game.statics[path] or Game.invalid
end

function ExecuteInGameThread(callback) callback() end
function LoopInGameThreadWithDelay(ms, callback) table.insert(Game.loops, { ms = ms, run = callback }) end
function RegisterKeyBind(key, modifiers, callback) table.insert(Game.keys, { key = key, run = callback }) end
function RegisterConsoleCommandHandler(name, callback) Game.commands[name] = callback end

package.preload["UEHelpers"] = function()
    return {
        GetPlayerController = function() return Game.playerController or Game.invalid end,
        GetWorld = function() return Game.world or Game.invalid end,
        GetGameStateBase = function() return Game.gameState or Game.invalid end,
        GetAllPlayerStates = function() return Game.playerStates or {} end,
        GetKismetSystemLibrary = function()
            if not Game.kismet then error("library not loaded") end
            return Game.kismet
        end,
    }
end

return Game
