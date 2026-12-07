-- The orders a companion accepts, and the validation of every order that arrives from the
-- bridge. This table is the game-side copy of the protocol; the bridge has the same one
-- (bridge/src/g2c_bridge/actions.py) and a test fails if the two ever differ.
--
-- Orders are data, never code: an unknown action, an unknown parameter or a value out of
-- range rejects the whole order.
local Orders = { VERSION = 1 }

Orders.ACTIONS = {
    follow = {},
    stay = {},
    stop = {},
    deposit = {},
    attack = {},
    gather = {
        resource = { type = "string", max_length = 40 },
        amount = { type = "integer", min = 1, max = 999 },
    },
    guard = {
        radius_m = { type = "number", min = 1, max = 50 },
    },
}

local ID_PATTERN = "^[%w_%-]+$"
local NAME_PATTERN = "^[%w_ %-]+$"
local MAX_ID_LENGTH = 64
local MAX_NAME_LENGTH = 32

local function checkText(value, pattern, maxLength)
    return type(value) == "string" and #value >= 1 and #value <= maxLength and value:match(pattern) ~= nil
end

local function checkParam(name, value, spec)
    if spec.type == "string" then
        if not checkText(value, NAME_PATTERN, spec.max_length) then
            return name .. " must be 1-" .. spec.max_length .. " letters, digits, spaces, '_' or '-'"
        end
        return nil
    end
    if type(value) ~= "number" or value ~= value then return name .. " must be a number" end
    if spec.type == "integer" and math.tointeger(value) == nil then return name .. " must be a whole number" end
    if value < spec.min or value > spec.max then
        return name .. " must be between " .. spec.min .. " and " .. spec.max
    end
    return nil
end

-- Returns a clean copy of the order, or nil and the reason it was rejected.
function Orders.validate(message)
    if type(message) ~= "table" then return nil, "order must be an object" end
    if not checkText(message.id, ID_PATTERN, MAX_ID_LENGTH) then return nil, "bad order id" end
    if not checkText(message.companion, NAME_PATTERN, MAX_NAME_LENGTH) then return nil, "bad companion name" end

    local specs = type(message.action) == "string" and Orders.ACTIONS[message.action] or nil
    if not specs then return nil, "unknown action" end

    local params = message.params
    if params == nil then params = {} end
    if type(params) ~= "table" then return nil, "params must be an object" end

    local clean = {}
    for name, value in pairs(params) do
        local spec = type(name) == "string" and specs[name] or nil
        if not spec then return nil, "unknown parameter '" .. tostring(name) .. "'" end
        local problem = checkParam(name, value, spec)
        if problem then return nil, problem end
        clean[name] = spec.type == "integer" and math.tointeger(value) or value
    end
    for name in pairs(specs) do
        if clean[name] == nil then return nil, "missing parameter '" .. name .. "'" end
    end

    return { id = message.id, companion = message.companion, action = message.action, params = clean }
end

return Orders
