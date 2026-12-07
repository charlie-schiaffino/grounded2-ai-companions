-- Dumps reflected classes: parents, functions (with parameters) and properties (with types).
--
--   dumpSeen     the classes of the objects the world snapshot met (and their parents)
--   dumpMatching every loaded class whose name matches the configured keywords
local Util = require("recon.util")

local Classes = {}

local function describeFunction(fn)
    local params = {}
    pcall(function()
        fn:ForEachProperty(function(param)
            params[#params + 1] = Util.name(param) .. ": " .. Util.propertyType(param)
        end)
    end)
    return Util.name(fn) .. "(" .. table.concat(params, ", ") .. ")"
end

-- In Grounded 2's UE4SS any value returned from an iteration callback stops the loop
-- (even false), so callbacks return true to stop and nothing at all to go on.
local function dumpClass(line, class, config)
    line("class " .. Util.fullName(class))
    line("  parents: " .. table.concat(Util.superChain(class), " > "))

    local members = 0
    pcall(function()
        class:ForEachFunction(function(fn)
            members = members + 1
            line("  fn   " .. describeFunction(fn))
            if members >= config.maxMembersPerClass then return true end
        end)
    end)
    pcall(function()
        class:ForEachProperty(function(prop)
            members = members + 1
            line("  prop " .. Util.name(prop) .. ": " .. Util.propertyType(prop))
            if members >= config.maxMembersPerClass * 2 then return true end
        end)
    end)
    line()
end

local function dumpAll(line, classes, config)
    local names = {}
    for full in pairs(classes) do names[#names + 1] = full end
    table.sort(names)

    local written = 0
    for _, full in ipairs(names) do
        if written >= config.maxClasses then
            line("# stopped: maxClasses reached")
            break
        end
        local ok, err = pcall(dumpClass, line, classes[full], config)
        if not ok then line("  ! failed: " .. tostring(err)) end
        written = written + 1
    end
    return written
end

-- Dumps the classes of `objects` and their parents, engine classes left out.
-- Game thread only. Returns the number of classes written, or nil and the error.
function Classes.dumpSeen(path, objects, config)
    local line, close = Util.openWriter(path)
    if not line then return nil, close end

    local classes = {}
    for _, object in ipairs(objects) do
        local class = Util.try(function() return object:GetClass() end)
        for _, link in ipairs(Util.classChain(class)) do
            if not Util.isEngineClass(link) then classes[Util.fullName(link)] = link end
        end
    end

    line("# G2C_Recon classes seen near the player - " .. os.date("%Y-%m-%d %H:%M:%S"))
    line()
    local written = dumpAll(line, classes, config)
    close()
    return written
end

local function wanted(name, config)
    return Util.containsAny(name, config.classKeywords) and not Util.containsAny(name, config.classExclude)
end

-- Dumps every loaded class whose name matches the keywords.
-- Game thread only. Returns matched and total class counts, or nil and the error.
function Classes.dumpMatching(path, config)
    local line, close = Util.openWriter(path)
    if not line then return nil, close end

    local classes, matched, total = {}, 0, 0
    local ok, err = pcall(ForEachUObject, function(object)
        local isClass = Util.try(function() return object:IsClass() end, false)
        if isClass then
            total = total + 1
            if wanted(Util.name(object), config) then
                local full = Util.fullName(object)
                if not classes[full] then
                    classes[full] = object
                    matched = matched + 1
                end
            end
        end
    end)

    line(string.format("# G2C_Recon classes by keyword - %s - %d of %d loaded classes matched",
        os.date("%Y-%m-%d %H:%M:%S"), matched, total))
    if not ok then line("# the object scan failed: " .. tostring(err)) end
    line()
    local written = dumpAll(line, classes, config)
    close()
    return written, total
end

return Classes
