-- G2C_Recon: writes what the game exposes about AI, creatures, harvesting, inventory and
-- building to text files, so the companion mod is built on facts instead of guesses.
-- Read-only: it never changes the game or your save.
local scriptDir = debug.getinfo(1, "S").source:match("^@(.*[\\/])") or "ue4ss/Mods/G2C_Recon/Scripts/"
package.path = scriptDir .. "?.lua;" .. package.path

local MOD_DIR = (scriptDir:gsub("[\\/]Scripts[\\/]$", "/"))
local OUTPUT_DIR = MOD_DIR .. "output/"
local TAG = "[G2C_Recon] "

local Config = (require("config"))
local Classes = require("recon.classes")
local World = require("recon.world")

local running = false

local function log(message)
    print(TAG .. message .. "\n")
end

local function run()
    if running then
        log("already running")
        return
    end
    running = true
    log("starting; the game may freeze for a few seconds")

    local ok, err = pcall(function()
        local nearby, seen = World.dump(OUTPUT_DIR .. "world.txt", Config)
        if nearby then
            log(string.format("world.txt written (%d actors nearby)", nearby))
        else
            log("world.txt failed: " .. tostring(seen))
            seen = {}
        end

        local written, seenErr = Classes.dumpSeen(OUTPUT_DIR .. "classes_seen.txt", seen, Config)
        if written then
            log(string.format("classes_seen.txt written (%d classes)", written))
        else
            log("classes_seen.txt failed: " .. tostring(seenErr))
        end

        local matched, total = Classes.dumpMatching(OUTPUT_DIR .. "classes.txt", Config)
        if matched then
            log(string.format("classes.txt written (%d of %d classes)", matched, total))
        else
            log("classes.txt failed: " .. tostring(total))
        end
    end)
    if not ok then log("failed: " .. tostring(err)) end

    running = false
    log("done; files are in " .. OUTPUT_DIR)
end

local function runOnGameThread()
    ExecuteInGameThread(run)
end

local key = Key[Config.key]
if key then
    RegisterKeyBind(key, { ModifierKey.CONTROL }, runOnGameThread)
else
    log("unknown key '" .. tostring(Config.key) .. "' in config.lua; use the console command instead")
end

RegisterConsoleCommandHandler(Config.command, function(_, _, output)
    pcall(function() output:Log("G2C_Recon: running, see ue4ss/Mods/G2C_Recon/output") end)
    runOnGameThread()
    return true
end)

log(string.format("ready: press Ctrl+%s in a loaded world, or type '%s' in the console",
    tostring(Config.key), Config.command))
