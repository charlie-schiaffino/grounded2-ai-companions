-- G2C_Companions settings. Edit with any text editor; restart the game to apply.
return {
    -- Console command: `g2c say <message>`, `g2c order <action> [name=value ...]`,
    -- `g2c recruit [companion]`, `g2c release [companion]`, `g2c status`.
    command = "g2c",

    -- Companions created when the mod starts.
    companions = { "Scout" },

    -- How often the mod reads messages from the bridge, in milliseconds.
    pollMs = 250,

    -- How often the mod writes state.json for the bridge, in milliseconds.
    stateMs = 2000,

    -- The game class a companion's creature must be (every bug in the yard derives from it).
    creatureClass = "SurvivalCreature",

    -- `g2c recruit` takes the nearest wild creature within this distance (100 = 1 metre).
    recruitRange = 1500,

    -- `g2c order attack` picks the creature nearest the centre of your view, within this
    -- distance and this many degrees.
    attackRange = 4000,
    attackAngle = 30,

    -- A recruited creature joins your team, so it stops attacking you. Its own kind may
    -- then turn on it.
    joinPlayerTeam = true,

    -- How often a following companion is pointed at you again (you are a new target after
    -- every respawn), in seconds.
    followRefreshSeconds = 3,

    -- Extra lines in the log.
    debug = false,
}
