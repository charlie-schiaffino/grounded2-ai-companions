-- Reads the game world: the host's character and the creatures around it.
-- Every game call is guarded, because objects die and unload between two ticks.
local UEHelpers = require("UEHelpers")

local World = {}

local function try(fn, fallback)
    local ok, value = pcall(fn)
    if ok and value ~= nil then return value end
    return fallback
end

function World.isValid(object)
    return object ~= nil and try(function() return object:IsValid() end, false)
end

function World.className(object)
    return try(function() return object:GetClass():GetFName():ToString() end, "?")
end

-- A plain copy of an actor's position, or nil when it has none.
function World.location(actor)
    return try(function()
        local where = actor:K2_GetActorLocation()
        return { X = where.X, Y = where.Y, Z = where.Z }
    end)
end

function World.isAlive(pawn)
    return World.isValid(pawn) and not try(function() return pawn:IsDead() end, false)
end

-- False only when the game says this computer joined someone else's world; companions are
-- driven by the host, whose game owns every creature.
function World.isHost()
    return try(function()
        return UEHelpers.GetKismetSystemLibrary():IsServer(UEHelpers.GetWorld())
    end, true)
end

-- The local player's character and controller, or nil while no world is loaded.
function World.player()
    local controller = try(function() return UEHelpers.GetPlayerController() end)
    if not World.isValid(controller) then return nil end
    local pawn = try(function() return controller.Pawn end)
    if not World.isValid(pawn) then return nil end
    return pawn, controller
end

-- Where the player looks from and the direction, as an origin and a rotation in degrees.
function World.view(pawn, controller)
    local origin = World.location(pawn)
    local rotation = try(function()
        local view = controller:GetControlRotation()
        return { Pitch = view.Pitch, Yaw = view.Yaw }
    end)
    if not origin or not rotation then return nil end
    return origin, rotation
end

-- Every living creature that has an AI to give orders to:
-- { id, pawn, class, location, tame }. `id` is stable for as long as the creature exists.
function World.creatures(className)
    local list = {}
    for _, pawn in ipairs(try(function() return FindAllOf(className) end, {})) do
        if World.isAlive(pawn) and World.isValid(try(function() return pawn.Controller end)) then
            local location = World.location(pawn)
            local id = try(function() return pawn:GetFullName() end)
            if location and id then
                list[#list + 1] = {
                    id = id,
                    pawn = pawn,
                    class = World.className(pawn),
                    location = location,
                    tame = try(function() return pawn:IsTame() end, false),
                }
            end
        end
    end
    return list
end

return World
