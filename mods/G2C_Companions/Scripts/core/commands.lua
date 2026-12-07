-- Parses the `g2c` console command into a message for the bridge or a local order.
-- Pure text handling, so it can be tested without the game.
local Commands = {}

local function parseValue(text)
    local number = tonumber(text)
    if number then return math.tointeger(number) or number end
    return text
end

-- `params` is the list of words after the command name.
-- Returns one of:
--   { kind = "say", text = "..." }
--   { kind = "order", action = "...", companion = "...", params = { ... } }
--   { kind = "status" }
--   { kind = "recruit", companion = "..." or nil }
--   { kind = "release", companion = "..." or "all" }
--   nil, usage text
function Commands.parse(params)
    local verb = params[1]

    if verb == "status" then return { kind = "status" } end

    if verb == "recruit" then return { kind = "recruit", companion = params[2] } end
    if verb == "release" then return { kind = "release", companion = params[2] or "all" } end

    if verb == "say" then
        local text = table.concat(params, " ", 2)
        if #text == 0 then return nil, "usage: g2c say <message>" end
        return { kind = "say", text = text }
    end

    if verb == "order" then
        local action = params[2]
        if not action then return nil, "usage: g2c order <action> [to=<companion>] [name=value ...]" end
        local order = { kind = "order", action = action, companion = "all", params = {} }
        for i = 3, #params do
            local name, value = params[i]:match("^([%w_]+)=(.+)$")
            if not name then return nil, "expected name=value, got '" .. params[i] .. "'" end
            if name == "to" then
                order.companion = value
            else
                order.params[name] = parseValue(value)
            end
        end
        return order
    end

    return nil, "usage: g2c say <message> | g2c order <action> [name=value ...] | g2c recruit [companion]"
        .. " | g2c release [companion] | g2c status"
end

return Commands
