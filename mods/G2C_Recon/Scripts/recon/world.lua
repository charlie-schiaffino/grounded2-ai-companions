-- Snapshot of the live world around the player: who hosts the world, the player's own
-- pawn, the pawns nearby with their AI (controller, brain, blackboard values and the
-- objects they reference), and the actors nearby grouped by class.
local UEHelpers = require("UEHelpers")
local Util = require("recon.util")

local World = {}

local function location(actor)
    return Util.try(function() return actor:K2_GetActorLocation() end)
end

---------------------------------------------------------------------------
-- Blackboards
---------------------------------------------------------------------------

-- The keys of a blackboard asset and its parents: { name, kind, enum }.
local function blackboardKeys(asset)
    local keys = {}
    pcall(function()
        local guard = 0
        while Util.isValid(asset) and guard < 8 do
            guard = guard + 1
            local entries = asset.Keys
            for i = 1, #entries do
                local entry = entries[i]
                keys[#keys + 1] = {
                    name = Util.try(function() return entry.EntryName:ToString() end, "?"),
                    kind = Util.try(function() return Util.className(entry.KeyType) end, "?"),
                    enum = Util.try(function() return entry.KeyType.EnumType end),
                }
            end
            asset = asset.Parent
        end
    end)
    return keys
end

local function enumValues(enum)
    local values = {}
    pcall(function()
        enum:ForEachName(function(name, value)
            values[#values + 1] = string.format("%s=%s", name:ToString(), tostring(value))
            if #values >= 64 then return true end -- returning any value stops the loop
        end)
    end)
    return table.concat(values, ", ")
end

-- Each blackboard asset is described once: its keys, and the values of its enum keys.
local function describeBlackboardAsset(line, asset, keys)
    line("blackboard " .. Util.fullName(asset))
    for _, key in ipairs(keys) do
        line("  key " .. key.name .. ": " .. key.kind)
        if Util.isValid(key.enum) then
            line("      " .. Util.name(key.enum) .. " { " .. enumValues(key.enum) .. " }")
        end
    end
    line()
end

local READERS = {
    BlackboardKeyType_Enum = function(bb, name) return tostring(bb:GetValueAsEnum(name)) end,
    BlackboardKeyType_Bool = function(bb, name) return tostring(bb:GetValueAsBool(name)) end,
    BlackboardKeyType_Float = function(bb, name) return string.format("%.2f", bb:GetValueAsFloat(name)) end,
    BlackboardKeyType_Object = function(bb, name)
        local value = bb:GetValueAsObject(name)
        return Util.isValid(value) and Util.fullName(value) or "none"
    end,
}

-- What this creature's blackboard holds right now, for the key types that read safely.
local function describeBlackboardValues(line, blackboard, keys)
    for _, key in ipairs(keys) do
        local reader = READERS[key.kind]
        if reader then
            local value = Util.try(function() return reader(blackboard, FName(key.name)) end)
            if value then line("    bb " .. key.name .. " = " .. value) end
        end
    end
end

---------------------------------------------------------------------------
-- Pawns
---------------------------------------------------------------------------

-- The objects an object points to through its own (non-engine) object properties:
-- components, behavior trees, data assets. Adds each one to `seen`.
local function describeReferences(line, object, seen, limit)
    local written = 0
    for _, class in ipairs(Util.classChain(Util.try(function() return object:GetClass() end))) do
        if not Util.isEngineClass(class) then
            pcall(function()
                class:ForEachProperty(function(prop)
                    if Util.try(function() return prop:GetClass():GetFName():ToString() end) ~= "ObjectProperty" then
                        return -- returning any value, even false, stops the loop
                    end
                    local name = Util.name(prop)
                    local value = Util.try(function() return object[name] end)
                    if Util.isValid(value) then
                        written = written + 1
                        seen[#seen + 1] = value
                        line(string.format("    ref %s = %s", name, Util.fullName(value)))
                    end
                    if written >= limit then return true end
                end)
            end)
        end
    end
end

-- `context.described` remembers the classes already described in full, so ten grubs
-- take ten lines, not ten pages.
local function describePawn(line, pawn, distance, context)
    local class = Util.className(pawn)
    line(string.format("pawn %s  (%.0f units away)", Util.fullName(pawn), distance))
    context.seen[#context.seen + 1] = pawn

    local controller = Util.try(function() return pawn.Controller end)
    if not Util.isValid(controller) then
        line("  control: none")
    else
        line("  control: " .. Util.className(controller))
        context.seen[#context.seen + 1] = controller
    end

    local blackboard = Util.isValid(controller) and Util.try(function() return controller.Blackboard end) or nil
    if Util.isValid(blackboard) then
        local asset = Util.try(function() return blackboard.BlackboardAsset end)
        local assetName = Util.fullName(asset)
        context.blackboards[assetName] = context.blackboards[assetName]
            or { asset = asset, keys = blackboardKeys(asset) }
        line("  blackboard: " .. assetName)
        describeBlackboardValues(line, blackboard, context.blackboards[assetName].keys)
        context.seen[#context.seen + 1] = blackboard
    end

    -- A creature with a controller shows more than one without, so each pairing is described once.
    local pairing = class .. "|" .. (Util.isValid(controller) and Util.className(controller) or "none")
    if context.described[pairing] then
        line()
        return
    end
    context.described[pairing] = true

    line("  class:   " .. class .. " > " .. table.concat(Util.superChain(pawn:GetClass()), " > "))
    describeReferences(line, pawn, context.seen, 80)
    if Util.isValid(controller) then
        line("  control: " .. Util.className(controller) .. " > "
            .. table.concat(Util.superChain(controller:GetClass()), " > "))
        local brain = Util.try(function() return controller.BrainComponent end)
        if Util.isValid(brain) then
            line("  brain:   " .. Util.className(brain))
            context.seen[#context.seen + 1] = brain
        end
        describeReferences(line, controller, context.seen, 80)
    end
    line()
end

---------------------------------------------------------------------------
-- Session
---------------------------------------------------------------------------

-- Who hosts the world and who is in it. Companions run on the host, so a multiplayer
-- build needs to know how the game tells the host from a guest and how it names players.
local function describeSession(line, seen)
    line("## Session")
    local isHost = Util.try(function()
        return UEHelpers.GetKismetSystemLibrary():IsServer(UEHelpers.GetWorld())
    end)
    line("this computer hosts the world: " .. (isHost == nil and "unknown" or tostring(isHost)))

    local gameState = Util.try(function() return UEHelpers.GetGameStateBase() end)
    if Util.isValid(gameState) then
        line("game state: " .. Util.className(gameState))
        seen[#seen + 1] = gameState
    end

    local states = Util.try(function() return UEHelpers.GetAllPlayerStates() end, {})
    line("players: " .. #states)
    for _, state in ipairs(states) do
        local name = Util.try(function() return state:GetPlayerName():ToString() end, "?")
        local pawn = Util.try(function() return state.PawnPrivate end)
        line(string.format("  player %s  state=%s  pawn=%s", name, Util.className(state),
            Util.isValid(pawn) and Util.className(pawn) or "none"))
        seen[#seen + 1] = state
    end
    line()
end

---------------------------------------------------------------------------
-- Snapshot
---------------------------------------------------------------------------

local function guarded(line, fn, ...)
    local ok, err = pcall(fn, line, ...)
    if not ok then line("  ! failed: " .. tostring(err)) end
end

-- Writes the snapshot to `path`. Game thread only.
-- Returns the number of nearby actors and the objects met on the way (for the class dump),
-- or nil and the error.
function World.dump(path, config)
    local line, close = Util.openWriter(path)
    if not line then return nil, close end

    local context = { seen = {}, described = {}, blackboards = {} }
    line("# G2C_Recon world - " .. os.date("%Y-%m-%d %H:%M:%S"))
    line()

    local controller = Util.try(function() return UEHelpers.GetPlayerController() end)
    local player = Util.isValid(controller) and Util.try(function() return controller.Pawn end) or nil
    local origin = Util.isValid(player) and location(player) or nil
    if not origin then
        line("No player pawn: load a world first, then run the recon again.")
        close()
        return 0, context.seen
    end

    guarded(line, describeSession, context.seen)

    line("## Player")
    line(string.format("location: X=%.0f Y=%.0f Z=%.0f", origin.X, origin.Y, origin.Z))
    guarded(line, describePawn, player, 0, context)

    local counts, pawns, nearby = {}, {}, 0
    local sampled = {}
    local pawnClass = Util.try(function() return StaticFindObject("/Script/Engine.Pawn") end)
    local actors = Util.try(function() return FindAllOf("Actor") end, {})
    local visited = 0
    for _, actor in pairs(actors) do
        visited = visited + 1
        if visited > config.maxActors then break end
        if Util.isValid(actor) then
            local where = location(actor)
            if where then
                local distance = Util.distance(origin, where)
                if distance <= config.worldRadius then
                    nearby = nearby + 1
                    local class = Util.className(actor)
                    counts[class] = (counts[class] or 0) + 1
                    if not sampled[class] then
                        sampled[class] = true
                        context.seen[#context.seen + 1] = actor
                    end
                    local isPawn = Util.isValid(pawnClass)
                        and Util.try(function() return actor:IsA(pawnClass) end, false)
                    if isPawn and actor ~= player then
                        pawns[#pawns + 1] = { actor = actor, distance = distance }
                    end
                end
            end
        end
    end

    line(string.format("## Pawns within %d units (%d)", config.worldRadius, #pawns))
    line()
    table.sort(pawns, function(a, b) return a.distance < b.distance end)
    for index, entry in ipairs(pawns) do
        if index > config.maxPawns then
            line("# stopped: maxPawns reached")
            break
        end
        guarded(line, describePawn, entry.actor, entry.distance, context)
    end

    line("## Blackboards")
    line()
    for _, entry in pairs(context.blackboards) do
        guarded(line, describeBlackboardAsset, entry.asset, entry.keys)
    end

    line(string.format("## Actor classes within %d units (%d actors)", config.worldRadius, nearby))
    local classes = {}
    for class in pairs(counts) do classes[#classes + 1] = class end
    table.sort(classes, function(a, b)
        if counts[a] ~= counts[b] then return counts[a] > counts[b] end
        return a < b
    end)
    for _, class in ipairs(classes) do line(string.format("%5d  %s", counts[class], class)) end

    close()
    return nearby, context.seen
end

return World
