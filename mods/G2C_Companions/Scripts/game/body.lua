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

return Body
