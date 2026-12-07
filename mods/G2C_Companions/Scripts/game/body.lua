-- The orders a companion's creature understands, as calls on the game's own AI
-- (SurvivalAIController and TeamComponent, mapped by G2C_Recon). Each function returns
-- true, or false and the reason, and never raises.
local Body = {}

local function call(fn)
    local ok, err = pcall(fn)
    if ok then return true end
    return false, tostring(err)
end

-- Walk after `target` (the game's follow behavior; the creature keeps its own pathfinding).
function Body.follow(pawn, target)
    return call(function() pawn.Controller:SetFollowTarget(target) end)
end

function Body.stopFollowing(pawn)
    return call(function() pawn.Controller:SetFollowTarget(nil) end)
end

-- Fight `target`.
function Body.attack(pawn, target)
    return call(function() pawn.Controller:SetTarget(target) end)
end

function Body.stopAttacking(pawn)
    return call(function() pawn.Controller:SetTarget(nil) end)
end

-- Make where the creature stands its home, the spot it wanders around and returns to.
function Body.holdPosition(pawn)
    return call(function() pawn.Controller:SetHomeLocation(pawn:K2_GetActorLocation()) end)
end

-- Put the creature on `ally`'s team, so it stops treating that player as prey or as a threat.
function Body.joinTeamOf(pawn, ally)
    return call(function()
        pawn.TeamComponent:ChangeTeam(ally.TeamComponent:GetCurrentTeamRowHandle())
    end)
end

function Body.restoreTeam(pawn)
    return call(function() pawn.TeamComponent:RestoreTeam() end)
end

-- EBehaviorType, as G2C_Recon read it from the game's blackboard.
local BEHAVIORS = {
    [0] = "Disabled", "Combat", "Investigate", "InvestigateSound", "Interact", "Patrol", "Retreat",
    "Wander", "Wave", "FollowBreadcrumbs", "Explore", "Flee", "Emerge", "TransitionMovement",
    "ActivePet", "InactivePet", "FollowWander", "NonPlayerInteract", "Conversation", "Idle",
    "ExitPetRestrictionZone", "Reset",
}

local function read(fn)
    local ok, value = pcall(fn)
    if ok then return value end
    return nil
end

local function className(object)
    return read(function()
        if not object:IsValid() then return "none" end
        return object:GetClass():GetFName():ToString()
    end)
end

-- What the game itself says the creature is doing, read back from its AI. This is how an
-- order is checked: the calls above return nothing, whether or not the creature obeys.
-- Fields that cannot be read are left out.
function Body.observe(pawn, player)
    local controller = read(function() return pawn.Controller end)
    local behavior = read(function() return controller.Blackboard:GetValueAsEnum(FName("BehaviorType")) end)
    local here = read(function() return pawn:K2_GetActorLocation() end)
    local there = player and read(function() return player:K2_GetActorLocation() end)
    return {
        behavior = behavior and (BEHAVIORS[behavior] or tostring(behavior)) or nil,
        follows = className(read(function() return controller:GetFollowTarget() end)),
        target = className(read(function() return controller:GetBlackboardTargetActor() end)),
        in_combat = read(function() return controller:IsInCombat() end),
        relation_to_player = player and read(function() return pawn.TeamComponent:GetRelationship(player) end),
        distance = here and there and read(function()
            local dx, dy, dz = here.X - there.X, here.Y - there.Y, here.Z - there.Z
            return math.floor(math.sqrt(dx * dx + dy * dy + dz * dz))
        end) or nil,
    }
end

return Body
