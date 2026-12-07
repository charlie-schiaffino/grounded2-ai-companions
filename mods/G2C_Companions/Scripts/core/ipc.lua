-- File mailbox between the game and the bridge process (UE4SS Lua has no sockets).
--
--   outbox.jsonl  game -> bridge   one JSON object per line (chat, events)
--   inbox.jsonl   bridge -> game   one JSON object per line (say, order)
--   state.json    game -> bridge   latest world snapshot, replaced as a whole
--
-- Each side only appends to its own file and remembers how far it has read the other one.
local Json = require("core.json")

local Ipc = {}
Ipc.__index = Ipc

local MAX_READ_BYTES = 256 * 1024 -- per poll
local MAX_LINE_BYTES = 16 * 1024

-- `dir` must end with a path separator and already exist.
function Ipc.new(dir)
    return setmetatable({ dir = dir, offset = 0, seq = 0 }, Ipc)
end

local function writeFile(path, mode, text)
    local file, err = io.open(path, mode)
    if not file then return false, err end
    file:write(text)
    file:close()
    return true
end

-- Starts a fresh session: empties both mailboxes. Returns false and the error on failure.
function Ipc:reset()
    self.offset, self.seq = 0, 0
    for _, name in ipairs({ "inbox.jsonl", "outbox.jsonl" }) do
        local ok, err = writeFile(self.dir .. name, "wb", "")
        if not ok then return false, err end
    end
    return true
end

-- Appends one message to the outbox. Returns its sequence number, or nil and the error.
function Ipc:send(message)
    message.seq = self.seq + 1
    local text, err = Json.encode(message)
    if not text then return nil, err end
    local ok, writeErr = writeFile(self.dir .. "outbox.jsonl", "ab", text .. "\n")
    if not ok then return nil, writeErr end
    self.seq = message.seq
    return self.seq
end

-- Replaces state.json. Written to a temporary file first so the bridge never reads half a file.
function Ipc:writeState(state)
    local text, err = Json.encode(state)
    if not text then return false, err end
    local path, temp = self.dir .. "state.json", self.dir .. "state.json.tmp"
    local ok, writeErr = writeFile(temp, "wb", text)
    if not ok then return false, writeErr end
    os.remove(path) -- os.rename does not overwrite on Windows
    local renamed, renameErr = os.rename(temp, path)
    if not renamed then return false, renameErr end
    return true
end

-- Returns the new complete messages in the inbox, and how many lines were rejected.
function Ipc:poll()
    local messages, rejected = {}, 0
    local file = io.open(self.dir .. "inbox.jsonl", "rb")
    if not file then return messages, rejected end

    local size = file:seek("end")
    if size < self.offset then self.offset = 0 end -- the bridge started the file over
    file:seek("set", self.offset)
    local data = file:read(math.min(size - self.offset, MAX_READ_BYTES)) or ""
    file:close()

    -- Plain finds, not a pattern: a pattern backtracks quadratically on a long line with no end.
    local consumed, start = 0, 1
    while true do
        local stop = data:find("\n", start, true)
        if not stop then break end
        local line = data:sub(start, stop - 1)
        start, consumed = stop + 1, stop
        if #line > 0 then
            local message = #line <= MAX_LINE_BYTES and Json.decode(line) or nil
            if type(message) == "table" then
                messages[#messages + 1] = message
            else
                rejected = rejected + 1
            end
        end
    end
    if consumed == 0 and #data >= MAX_READ_BYTES then consumed = #data end -- one endless line: skip it
    self.offset = self.offset + consumed
    return messages, rejected
end

return Ipc
