-- Console output plus the mod's own log file (UE4SS.log is overwritten at every game start).
local Log = { name = "G2C_Companions", debugEnabled = false, file = nil, lines = 0 }

local MAX_LINES = 5000 -- per session, so the file cannot grow forever

local function write(level, message)
    local line = string.format("[%s] %s%s", Log.name, level, tostring(message))
    print(line .. "\n")
    if Log.file and Log.lines < MAX_LINES then
        Log.lines = Log.lines + 1
        pcall(function()
            Log.file:write(os.date("%H:%M:%S "), line, "\n")
            Log.file:flush()
        end)
    end
end

-- Starts log.txt in `dir`; the previous one becomes log_previous.txt.
function Log.open(dir)
    local path, previous = dir .. "log.txt", dir .. "log_previous.txt"
    pcall(os.remove, previous)
    pcall(os.rename, path, previous)
    local file = io.open(path, "w")
    if not file then return false end
    Log.file, Log.lines = file, 0
    return true
end

function Log.info(message) write("", message) end
function Log.warn(message) write("WARN: ", message) end
function Log.error(message) write("ERROR: ", message) end

function Log.debug(message)
    if Log.debugEnabled then write("debug: ", message) end
end

return Log
