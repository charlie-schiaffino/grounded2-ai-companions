-- Gives a companion a creature to act through, and lets it go again.
--
-- deps: { world, body, aim, config }
return function(deps)
    local World, Body, Aim, Config = deps.world, deps.body, deps.aim, deps.config
    local Recruit = {}

    -- Binds the wild creature nearest to the player to the companion called `name`
    -- (or to the first one without a creature). Returns the companion, or nil and why not.
    function Recruit.recruit(roster, name)
        if not World.isHost() then return nil, "only the host of the world can recruit companions" end

        local companion
        if name then
            companion = roster:get(name)
            if not companion then return nil, "there is no companion called " .. name end
            if companion.body then return nil, name .. " already has a " .. companion.body.class end
        else
            companion = roster:firstWithoutBody()
            if not companion then return nil, "every companion already has a creature" end
        end

        local player = World.player()
        local origin = player and World.location(player)
        if not origin then return nil, "load a world first" end

        local taken, candidates = roster:bodyIds(), {}
        for _, creature in ipairs(World.creatures(Config.creatureClass)) do
            if not creature.tame and not taken[creature.id] then candidates[#candidates + 1] = creature end
        end
        local creature = Aim.nearest(origin, candidates, Config.recruitRange)
        if not creature then return nil, "no wild creature close enough; walk up to one" end

        companion.body = { id = creature.id, pawn = creature.pawn, class = creature.class }
        local joined, problem = true, nil
        if Config.joinPlayerTeam then joined, problem = Body.joinTeamOf(creature.pawn, player) end
        return companion, (not joined) and ("it keeps its own team: " .. problem) or nil
    end

    -- Returns the companion's creature to the wild. Returns how many were released.
    function Recruit.release(roster, name)
        local released = 0
        for _, companion in ipairs(roster:list()) do
            if companion.body and (name == "all" or name == companion.name) then
                local pawn = companion.body.pawn
                companion.body = nil
                if World.isValid(pawn) then
                    Body.stopAttacking(pawn)
                    Body.stopFollowing(pawn)
                    Body.restoreTeam(pawn)
                end
                released = released + 1
            end
        end
        return released
    end

    return Recruit
end
