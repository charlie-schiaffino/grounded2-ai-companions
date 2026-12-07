-- Dumps the reflected classes whose names match the configured keywords:
-- parents, functions (with parameters) and properties (with types).
local Util = require("recon.util")

local Classes = {}

-- Type of a property as text, e.g. "ObjectProperty<Actor>".
local function propertyType(prop)
    local kind = Util.try(function() return prop:GetClass():GetFName():ToString() end, "?")
    if kind == "ObjectProperty" or kind == "ClassProperty" or kind == "SoftObjectProperty" then
        local inner = Util.try(function() return prop:GetPropertyClass():GetFName():ToString() end)
        if inner then return kind .. "<" .. inner .. ">" end
    end
    return kind
end

local function describeFunction(fn)
    local params = {}
    pcall(function()
        fn:ForEachProperty(function(param)
            params[#params + 1] = Util.name(param) .. ": " .. propertyType(param)
        end)
    end)
    return Util.name(fn) .. "(" .. table.concat(params, ", ") .. ")"
end

local function wanted(name, config)
    return Util.containsAny(name, config.classKeywords) and not Util.containsAny(name, config.classExclude)
end

-- Every loaded class object, native and Blueprint, keyed by full name.
local function collect()
    local found, count = {}, 0
    for _, metaClass in ipairs({ "Class", "BlueprintGeneratedClass" }) do
        local list = Util.try(function() return FindAllOf(metaClass) end)
        if list then
            for _, class in pairs(list) do
                if Util.isValid(class) then
                    local full = Util.fullName(class)
                    if not found[full] then
                        found[full] = class
                        count = count + 1
                    end
                end
            end
        end
    end
    return found, count
end

local function dumpClass(line, class, config)
    line("class " .. Util.fullName(class))
    line("  parents: " .. table.concat(Util.superChain(class), " > "))

    local members = 0
    pcall(function()
        class:ForEachFunction(function(fn)
            members = members + 1
            line("  fn   " .. describeFunction(fn))
            return members >= config.maxMembersPerClass
        end)
    end)
    pcall(function()
        class:ForEachProperty(function(prop)
            members = members + 1
            line("  prop " .. Util.name(prop) .. ": " .. propertyType(prop))
            return members >= config.maxMembersPerClass * 2
        end)
    end)
    line()
end

-- Writes the dump to `path`. Game thread only. Returns matched and total class counts.
function Classes.dump(path, config)
    local line, close = Util.openWriter(path)
    if not line then return nil, close end

    local all, total = collect()
    local names = {}
    for full, class in pairs(all) do
        if wanted(Util.name(class), config) then names[#names + 1] = full end
    end
    table.sort(names)

    line(string.format("# G2C_Recon classes - %s - %d of %d loaded classes matched",
        os.date("%Y-%m-%d %H:%M:%S"), #names, total))
    line()

    local written = 0
    for _, full in ipairs(names) do
        if written >= config.maxClasses then
            line("# stopped: maxClasses reached")
            break
        end
        local ok, err = pcall(dumpClass, line, all[full], config)
        if not ok then line("  ! failed: " .. tostring(err)) end
        written = written + 1
    end

    close()
    return written, total
end

return Classes
