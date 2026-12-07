-- Minimal JSON encoder/decoder (pure Lua 5.4, no dependencies).
-- Decoding is defensive: input comes from a file another process writes, so depth and
-- length are bounded and nothing is ever evaluated.
local Json = {}

local MAX_DEPTH = 32
local ARRAY = {} -- metatable that marks a table as a JSON array, even when empty

-- Marks `t` (or a new table) so it encodes as an array; an unmarked empty table encodes as {}.
function Json.array(t)
    return setmetatable(t or {}, ARRAY)
end

---------------------------------------------------------------------------
-- Encode
---------------------------------------------------------------------------

local ESCAPES = {
    ['"'] = '\\"', ["\\"] = "\\\\", ["\b"] = "\\b", ["\f"] = "\\f",
    ["\n"] = "\\n", ["\r"] = "\\r", ["\t"] = "\\t",
}

local function encodeString(s)
    -- An explicit byte range, not %c: %c depends on the C locale and could match UTF-8 bytes.
    return '"' .. s:gsub('[\0-\31"\\\127]', function(c)
        return ESCAPES[c] or string.format("\\u%04x", c:byte())
    end) .. '"'
end

local function isArray(t)
    if getmetatable(t) == ARRAY then return true end
    local n = #t
    if n == 0 then return false end
    local count = 0
    for _ in pairs(t) do count = count + 1 end
    return count == n
end

local encodeValue

local function encodeTable(t, depth)
    if depth > MAX_DEPTH then error("json: nesting too deep") end
    local parts = {}
    if isArray(t) then
        for i = 1, #t do parts[i] = encodeValue(t[i], depth + 1) end
        return "[" .. table.concat(parts, ",") .. "]"
    end
    local keys = {}
    for key in pairs(t) do
        if type(key) ~= "string" then error("json: object keys must be strings") end
        keys[#keys + 1] = key
    end
    table.sort(keys) -- stable output
    for i, key in ipairs(keys) do
        parts[i] = encodeString(key) .. ":" .. encodeValue(t[key], depth + 1)
    end
    return "{" .. table.concat(parts, ",") .. "}"
end

encodeValue = function(value, depth)
    local kind = type(value)
    if kind == "nil" then return "null" end
    if kind == "boolean" then return value and "true" or "false" end
    if kind == "string" then return encodeString(value) end
    if kind == "number" then
        if math.type(value) == "integer" then return string.format("%d", value) end
        if value ~= value or value == math.huge or value == -math.huge then
            error("json: cannot encode NaN or infinity")
        end
        return string.format("%.14g", value)
    end
    if kind == "table" then return encodeTable(value, depth) end
    error("json: cannot encode a " .. kind)
end

-- Returns the JSON text, or nil and an error message.
function Json.encode(value)
    local ok, result = pcall(encodeValue, value, 1)
    if ok then return result end
    return nil, tostring(result)
end

---------------------------------------------------------------------------
-- Decode
---------------------------------------------------------------------------

local function fail(pos, message)
    error(string.format("json: %s at position %d", message, pos), 0)
end

local function skipSpace(text, pos)
    return text:find("[^ \t\r\n]", pos) or #text + 1
end

local decodeValue

local SIMPLE_ESCAPES = {
    ['"'] = '"', ["\\"] = "\\", ["/"] = "/", b = "\b", f = "\f", n = "\n", r = "\r", t = "\t",
}

local function decodeString(text, pos)
    local out = {}
    local i = pos + 1
    while true do
        local stop = text:find('["\\]', i)
        if not stop then fail(pos, "unterminated string") end
        out[#out + 1] = text:sub(i, stop - 1)
        if text:sub(stop, stop) == '"' then
            return table.concat(out), stop + 1
        end
        local escape = text:sub(stop + 1, stop + 1)
        if escape == "u" then
            local code = tonumber(text:match("^%x%x%x%x", stop + 2) or "", 16)
            if not code then fail(stop, "bad unicode escape") end
            i = stop + 6
            if code >= 0xD800 and code <= 0xDBFF then
                local low = tonumber(text:match("^\\u(%x%x%x%x)", i) or "", 16)
                if not low or low < 0xDC00 or low > 0xDFFF then fail(stop, "bad surrogate pair") end
                code = 0x10000 + (code - 0xD800) * 0x400 + (low - 0xDC00)
                i = i + 6
            elseif code >= 0xDC00 and code <= 0xDFFF then
                fail(stop, "bad surrogate pair")
            end
            out[#out + 1] = utf8.char(code)
        elseif SIMPLE_ESCAPES[escape] then
            out[#out + 1] = SIMPLE_ESCAPES[escape]
            i = stop + 2
        else
            fail(stop, "bad escape")
        end
    end
end

local function decodeNumber(text, pos)
    local literal = text:match("^-?%d+%.?%d*[eE]?[+-]?%d*", pos)
    local value = literal and tonumber(literal)
    if not value then fail(pos, "bad number") end
    return value, pos + #literal
end

local function decodeArray(text, pos, depth)
    local result = Json.array()
    local i = skipSpace(text, pos + 1)
    if text:sub(i, i) == "]" then return result, i + 1 end
    while true do
        local value
        value, i = decodeValue(text, i, depth + 1)
        result[#result + 1] = value
        i = skipSpace(text, i)
        local c = text:sub(i, i)
        if c == "]" then return result, i + 1 end
        if c ~= "," then fail(i, "expected ',' or ']'") end
        i = skipSpace(text, i + 1)
    end
end

local function decodeObject(text, pos, depth)
    local result = {}
    local i = skipSpace(text, pos + 1)
    if text:sub(i, i) == "}" then return result, i + 1 end
    while true do
        if text:sub(i, i) ~= '"' then fail(i, "expected a string key") end
        local key
        key, i = decodeString(text, i)
        i = skipSpace(text, i)
        if text:sub(i, i) ~= ":" then fail(i, "expected ':'") end
        local value
        value, i = decodeValue(text, skipSpace(text, i + 1), depth + 1)
        result[key] = value
        i = skipSpace(text, i)
        local c = text:sub(i, i)
        if c == "}" then return result, i + 1 end
        if c ~= "," then fail(i, "expected ',' or '}'") end
        i = skipSpace(text, i + 1)
    end
end

local LITERALS = { ["true"] = true, ["false"] = false }

decodeValue = function(text, pos, depth)
    if depth > MAX_DEPTH then fail(pos, "nesting too deep") end
    local c = text:sub(pos, pos)
    if c == "{" then return decodeObject(text, pos, depth) end
    if c == "[" then return decodeArray(text, pos, depth) end
    if c == '"' then return decodeString(text, pos) end
    if c == "-" or c:match("%d") then return decodeNumber(text, pos) end
    if text:sub(pos, pos + 3) == "null" then return nil, pos + 4 end
    for literal, value in pairs(LITERALS) do
        if text:sub(pos, pos + #literal - 1) == literal then return value, pos + #literal end
    end
    fail(pos, "unexpected character")
end

-- Returns the decoded value, or nil and an error message. JSON null decodes to nil.
function Json.decode(text)
    if type(text) ~= "string" then return nil, "json: expected a string" end
    local ok, value, pos = pcall(function()
        local v, p = decodeValue(text, skipSpace(text, 1), 1)
        return v, p
    end)
    if not ok then return nil, tostring(value) end
    if skipSpace(text, pos) <= #text then return nil, "json: trailing characters" end
    return value
end

return Json
