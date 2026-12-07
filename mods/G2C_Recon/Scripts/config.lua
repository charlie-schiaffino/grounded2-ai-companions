-- G2C_Recon settings. Edit with any text editor; restart the game to apply.
return {
    -- Key that runs the full recon (with Ctrl held). Any name from UE4SS's `Key` table.
    key = "F8",

    -- Console command that runs the full recon.
    command = "g2c_recon",

    -- A class is dumped when its name contains any of these (case-insensitive).
    classKeywords = {
        "aicontroller", "behavior", "blackboard", "bttask", "btservice", "btdecorator",
        "perception", "navigation", "pathfollow",
        "buggy", "mount", "pet", "tame", "companion", "follower",
        "creature", "insect", "worker", "soldier", "faction", "team",
        "harvest", "gather", "resource", "pickup", "loot",
        "inventory", "storage", "container", "haul", "item",
        "build", "blueprint", "construct",
        "health", "damage", "attack", "combat", "weapon",
        "interact", "notif", "chat", "survival",
        "playerstate", "gamestate", "session", "emote", "ping",
    },

    -- Classes skipped even when a keyword matches (substring, case-insensitive).
    classExclude = { "widget", "anim", "niagara", "material", "sound", "audio", "montage" },

    -- Radius of the world snapshot around the player, in Unreal units (100 = 1 m).
    worldRadius = 5000,

    -- Upper bounds, so a dump can never grow without limit.
    maxClasses = 4000,
    maxMembersPerClass = 400,
    maxActors = 20000,
    maxPawns = 60,
}
