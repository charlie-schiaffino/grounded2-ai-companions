-- Geometry for choosing a creature: the nearest one, or the one the player is looking at.
-- Pure math on { X, Y, Z } tables, so it can be tested without the game.
local Aim = {}

-- Unit vector for a view rotation in degrees ({ Pitch, Yaw }), in Unreal's axes.
function Aim.forward(rotation)
    local pitch, yaw = math.rad(rotation.Pitch or 0), math.rad(rotation.Yaw or 0)
    return {
        X = math.cos(pitch) * math.cos(yaw),
        Y = math.cos(pitch) * math.sin(yaw),
        Z = math.sin(pitch),
    }
end

function Aim.distance(a, b)
    local dx, dy, dz = a.X - b.X, a.Y - b.Y, a.Z - b.Z
    return math.sqrt(dx * dx + dy * dy + dz * dz)
end

-- The candidate (a table with a `location`) closest to `origin`, within `maxDistance`.
-- Returns the candidate and its distance, or nil.
function Aim.nearest(origin, candidates, maxDistance)
    local best, bestDistance
    for _, candidate in ipairs(candidates) do
        local distance = Aim.distance(origin, candidate.location)
        if distance <= maxDistance and (not bestDistance or distance < bestDistance) then
            best, bestDistance = candidate, distance
        end
    end
    return best, bestDistance
end

-- The candidate closest to the centre of the view: within `maxDistance` of `origin` and
-- within `maxAngle` degrees of `forward`. Returns the candidate and its angle, or nil.
function Aim.inFront(origin, forward, candidates, maxDistance, maxAngle)
    local best, bestAngle
    for _, candidate in ipairs(candidates) do
        local distance = Aim.distance(origin, candidate.location)
        if distance > 0 and distance <= maxDistance then
            local to = candidate.location
            local dot = ((to.X - origin.X) * forward.X + (to.Y - origin.Y) * forward.Y
                + (to.Z - origin.Z) * forward.Z) / distance
            local angle = math.deg(math.acos(math.max(-1, math.min(1, dot))))
            if angle <= maxAngle and (not bestAngle or angle < bestAngle) then
                best, bestAngle = candidate, angle
            end
        end
    end
    return best, bestAngle
end

return Aim
