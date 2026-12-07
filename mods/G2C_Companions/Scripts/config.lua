-- G2C_Companions settings. Edit with any text editor; restart the game to apply.
return {
    -- Console command: `g2c say <message>`, `g2c order <action> [name=value ...]`, `g2c status`.
    command = "g2c",

    -- Companions created when the mod starts.
    companions = { "Scout" },

    -- How often the mod reads messages from the bridge, in milliseconds.
    pollMs = 250,

    -- How often the mod writes state.json for the bridge, in milliseconds.
    stateMs = 2000,

    -- Extra lines in the log.
    debug = false,
}
