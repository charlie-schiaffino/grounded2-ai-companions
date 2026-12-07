-- Small helpers shared by the recon dumps. Every game call is wrapped: a recon run must never crash the game.
local Util = {}

-- Call fn safely; returns its result, or `default` when it fails or returns nil.
function Util.try(fn, default)
    local ok, res = pcall(fn)
    if ok and res ~= nil then return res end
    return default
end

function Util.isValid(obj)
    if obj == nil then return false end
    local ok, valid = pcall(function() return obj:IsValid() end)
    return ok and valid == true
end

function Util.name(obj)
    return Util.try(function() return obj:GetFName():ToString() end, "?")
end

function Util.fullName(obj)
    return Util.try(function() return obj:GetFullName() end, "?")
end

function Util.className(obj)
    return Util.try(function() return obj:GetClass():GetFName():ToString() end, "?")
end

-- True when `text` contains any of `needles` (all lower case), compared case-insensitively.
function Util.containsAny(text, needles)
    local lower = string.lower(text)
    for _, needle in ipairs(needles) do
        if string.find(lower, needle, 1, true) then return true end
    end
    return false
end

-- Names of the class and its parents, nearest first.
function Util.superChain(class, limit)
    local chain = {}
    local current = class
    for _ = 1, limit or 30 do
        current = Util.try(function() return current:GetSuperStruct() end)
        if not Util.isValid(current) then break end
        chain[#chain + 1] = Util.name(current)
    end
    return chain
end

function Util.distance(a, b)
    local dx, dy, dz = a.X - b.X, a.Y - b.Y, a.Z - b.Z
    return math.sqrt(dx * dx + dy * dy + dz * dz)
end

-- Opens `path` for writing and returns a line writer plus a close function, or nil and the error.
function Util.openWriter(path)
    local file, err = io.open(path, "w")
    if not file then return nil, err end
    local function line(text)
        file:write(text or "", "\n")
    end
    local function close()
        file:close()
    end
    return line, close
end

return Util
