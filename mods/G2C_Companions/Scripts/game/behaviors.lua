-- What a companion's creature does in each state of the roster. A companion without a
-- creature (`companion.body == nil`) only keeps track of its orders.
--
-- deps: { world, body, aim, config, log, bodyIds = function() -> set of creature ids in use }
return function(deps)
    local World, Body, Aim, Config, Log = deps.world, deps.body, deps.aim, deps.config, deps.log

    local function attempt(companion, what, ok, err)
        if not ok then Log.warn(string.format("%s could not %s: %s", companion.name, what, err)) end
        return ok
    end

    -- True while the companion has a living creature; a dead or unloaded one is let go.
    local function embodied(companion)
        if not companion.body then return false end
        if World.isAlive(companion.body.pawn) then return true end
        Log.info(companion.name .. " lost its " .. companion.body.class)
        companion.body = nil
        return false
    end

    local function followPlayer(companion)
        local player = World.player()
        if player then attempt(companion, "follow", Body.follow(companion.body.pawn, player)) end
    end

    -- The wild creature closest to the centre of the player's view.
    local function targetInFront()
        local player, controller = World.player()
        if not player then return nil end
        local origin, rotation = World.view(player, controller)
        if not origin then return nil end
        local taken, candidates = deps.bodyIds(), {}
        for _, creature in ipairs(World.creatures(Config.creatureClass)) do
            if not creature.tame and not taken[creature.id] then candidates[#candidates + 1] = creature end
        end
        return (Aim.inFront(origin, Aim.forward(rotation), candidates, Config.attackRange, Config.attackAngle))
    end

    local behaviors = {}

    behaviors.idle = {
        enter = function(companion)
            if not embodied(companion) then return end
            Body.stopAttacking(companion.body.pawn)
            Body.stopFollowing(companion.body.pawn)
        end,
        update = function(companion) embodied(companion) end,
    }

    -- The follow target is set again every few seconds: the player's character is a new
    -- object after every respawn.
    behaviors.following = {
        enter = function(companion)
            companion.sinceFollow = 0
            if embodied(companion) then followPlayer(companion) end
        end,
        update = function(companion, dt)
            if not companion.body then return end
            if not embodied(companion) then return "idle" end
            companion.sinceFollow = companion.sinceFollow + dt
            if companion.sinceFollow >= Config.followRefreshSeconds then
                companion.sinceFollow = 0
                followPlayer(companion)
            end
        end,
    }

    behaviors.staying = {
        enter = function(companion)
            if not embodied(companion) then return end
            Body.stopFollowing(companion.body.pawn)
            attempt(companion, "hold its position", Body.holdPosition(companion.body.pawn))
        end,
        update = function(companion)
            if companion.body and not embodied(companion) then return "idle" end
        end,
    }

    -- Fights what the player was looking at when the order arrived, then follows again.
    behaviors.attacking = {
        enter = function(companion)
            companion.target = nil
            if not embodied(companion) then return end
            local target = targetInFront()
            if not target then
                Log.info(companion.name .. " sees nothing to attack in front of you")
                return
            end
            if attempt(companion, "attack", Body.attack(companion.body.pawn, target.pawn)) then
                companion.target = target
                Log.info(companion.name .. " attacks " .. target.class)
            end
        end,
        update = function(companion)
            if not companion.body then return end
            if not embodied(companion) then return "idle" end
            if not companion.target or not World.isAlive(companion.target.pawn) then return "following" end
        end,
        exit = function(companion)
            if companion.target and companion.body then Body.stopAttacking(companion.body.pawn) end
            companion.target = nil
        end,
    }

    return behaviors
end
