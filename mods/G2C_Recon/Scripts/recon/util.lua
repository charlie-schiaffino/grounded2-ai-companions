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

-- The class and its parents as objects, nearest first.
function Util.classChain(class, limit)
    local chain = {}
    local current = class
    for _ = 1, limit or 30 do
        if not Util.isValid(current) then break end
        chain[#chain + 1] = current
        current = Util.try(function() return current:GetSuperStruct() end)
    end
    return chain
end

-- Names of the parents of the class, nearest first.
function Util.superChain(class, limit)
    local names = {}
    local chain = Util.classChain(class, (limit or 30) + 1)
    for i = 2, #chain do names[#names + 1] = Util.name(chain[i]) end
    return names
end

local ENGINE_MODULES = { "/script/engine.", "/script/coreuobject.", "/script/aimodule.", "/script/navigationsystem." }

-- True for classes of the engine itself, which are documented elsewhere and not worth dumping.
function Util.isEngineClass(class)
    return Util.containsAny(Util.fullName(class), ENGINE_MODULES)
end

-- Type of a property as text, e.g. "ObjectProperty<Actor>" or "ArrayProperty<StructProperty<Vector>>".
function Util.propertyType(prop, depth)
    local kind = Util.try(function() return prop:GetClass():GetFName():ToString() end, "?")
    local inner
    if kind == "ObjectProperty" or kind == "ClassProperty" or kind == "SoftObjectProperty" then
        inner = Util.try(function() return prop:GetPropertyClass():GetFName():ToString() end)
    elseif kind == "StructProperty" then
        inner = Util.try(function() return prop:GetStruct():GetFName():ToString() end)
    elseif kind == "ArrayProperty" and (depth or 0) < 3 then
        inner = Util.try(function() return Util.propertyType(prop:GetInner(), (depth or 0) + 1) end)
    end
    if inner then return kind .. "<" .. inner .. ">" end
    return kind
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
