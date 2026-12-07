-- Snapshot of the live world around the player: the player's own pawn, the actors nearby
-- grouped by class, and for every nearby pawn its AI controller, brain and blackboard keys.
local UEHelpers = require("UEHelpers")
local Util = require("recon.util")

local World = {}

local function location(actor)
    return Util.try(function() return actor:K2_GetActorLocation() end)
end

local function componentNames(actor)
    local names = {}
    pcall(function()
        local base = StaticFindObject("/Script/Engine.ActorComponent")
        local components = actor:K2_GetComponentsByClass(base)
        for i = 1, #components do
            local component = components[i]
            if Util.isValid(component) then
                names[#names + 1] = Util.name(component) .. ": " .. Util.className(component)
            end
        end
    end)
    table.sort(names)
    return names
end

local function blackboardKeys(blackboard)
    local keys = {}
    pcall(function()
        local asset = blackboard.BlackboardAsset
        local guard = 0
        while Util.isValid(asset) and guard < 8 do
            guard = guard + 1
            local entries = asset.Keys
            for i = 1, #entries do
                local entry = entries[i]
                local name = Util.try(function() return entry.EntryName:ToString() end, "?")
                local kind = Util.try(function() return Util.className(entry.KeyType) end, "?")
                keys[#keys + 1] = name .. ": " .. kind
            end
            asset = asset.Parent
        end
    end)
    return keys
end

local function describePawn(line, pawn, distance)
    line(string.format("pawn %s  (%.0f units away)", Util.fullName(pawn), distance))
    line("  class:   " .. Util.className(pawn) .. " > " .. table.concat(Util.superChain(pawn:GetClass()), " > "))

    local controller = Util.try(function() return pawn.Controller end)
    if Util.isValid(controller) then
        line("  control: " .. Util.className(controller) .. " > "
            .. table.concat(Util.superChain(controller:GetClass()), " > "))
        local brain = Util.try(function() return controller.BrainComponent end)
        if Util.isValid(brain) then line("  brain:   " .. Util.className(brain)) end
        local blackboard = Util.try(function() return controller.Blackboard end)
        if Util.isValid(blackboard) then
            line("  bb:      " .. Util.try(function() return Util.fullName(blackboard.BlackboardAsset) end, "?"))
            for _, key in ipairs(blackboardKeys(blackboard)) do line("    key " .. key) end
        end
    else
        line("  control: none")
    end

    for _, component in ipairs(componentNames(pawn)) do line("  comp " .. component) end
    line()
end

-- Who hosts the world and who is in it. Companions run on the host, so a multiplayer
-- build needs to know how the game tells the host from a guest and how it names players.
local function describeSession(line)
    line("## Session")
    local isHost = Util.try(function()
        return UEHelpers.GetKismetSystemLibrary():IsServer(UEHelpers.GetWorld())
    end)
    line("this computer hosts the world: " .. (isHost == nil and "unknown" or tostring(isHost)))

    local states = Util.try(function() return UEHelpers.GetAllPlayerStates() end, {})
    line("players: " .. #states)
    for _, state in ipairs(states) do
        local name = Util.try(function() return state:GetPlayerName():ToString() end, "?")
        local pawn = Util.try(function() return state.PawnPrivate end)
        line(string.format("  player %s  state=%s  pawn=%s", name, Util.className(state),
            Util.isValid(pawn) and Util.className(pawn) or "none"))
    end
    line()
end

-- Writes the snapshot to `path`. Game thread only. Returns the number of nearby actors.
function World.dump(path, config)
    local line, close = Util.openWriter(path)
    if not line then return nil, close end

    line("# G2C_Recon world - " .. os.date("%Y-%m-%d %H:%M:%S"))
    line()

    local controller = Util.try(function() return UEHelpers.GetPlayerController() end)
    local player = Util.isValid(controller) and Util.try(function() return controller.Pawn end) or nil
    local origin = Util.isValid(player) and location(player) or nil
    if not origin then
        line("No player pawn: load a world first, then run the recon again.")
        close()
        return 0
    end

    local described, describeErr = pcall(describeSession, line)
    if not described then line("  ! failed: " .. tostring(describeErr)) end

    line("## Player")
    line(string.format("location: X=%.0f Y=%.0f Z=%.0f", origin.X, origin.Y, origin.Z))
    line("controller: " .. Util.className(controller) .. " > "
        .. table.concat(Util.superChain(controller:GetClass()), " > "))
    described, describeErr = pcall(describePawn, line, player, 0)
    if not described then line("  ! failed: " .. tostring(describeErr)) end

    local counts, pawns, nearby = {}, {}, 0
    local pawnClass = Util.try(function() return StaticFindObject("/Script/Engine.Pawn") end)
    local actors = Util.try(function() return FindAllOf("Actor") end, {})
    local seen = 0
    for _, actor in pairs(actors) do
        seen = seen + 1
        if seen > config.maxActors then break end
        if Util.isValid(actor) then
            local where = location(actor)
            if where then
                local distance = Util.distance(origin, where)
                if distance <= config.worldRadius then
                    nearby = nearby + 1
                    local class = Util.className(actor)
                    counts[class] = (counts[class] or 0) + 1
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
    for _, entry in ipairs(pawns) do
        local ok, err = pcall(describePawn, line, entry.actor, entry.distance)
        if not ok then line("  ! failed: " .. tostring(err)) end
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
    return nearby
end

return World
