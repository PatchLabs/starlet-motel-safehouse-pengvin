-- Starlet Motel safehouse — v0.6.0
--
-- An independent PengVIn/VISE implementation:
-- after Chapter 2 the Starlet Motel in Port Gellhorn is boarded up and room 06 is lost as a
-- safehouse. This script restores the motel's look (boards and tape off, windows intact) and
-- unlocks its doors. The map icon, bed, wardrobe and exterior lighting come from the game's own
-- safehouse system once tools/Own-StarletMotel.py has handed the property back to your save —
-- the script does not add them itself.
--
-- The boarded-up look is the lo_int1_01_boarded_windows IPL and the restored look is
-- lo_int1_01_intact_windows (mined offline from the game's own .#map entries, area lo_int1_01 =
-- the motel). Near the motel it removes the boarded IPLs, requests the restored ones (once per
-- approach; re-requested whenever the game re-boards the motel, e.g. after a cell reload or a
-- story mission) and unlocks the doors; it holds off while a story mission is running and only
-- acts on saves where the boarded-up state is actually present. The VISE log prints a one-time
-- IPL status readout for verification.
--
-- v0.6.0 drops the retired discovery-probe and map-icon-fallback code: the discovery pass that
-- mined the IPL names is finished, and the game draws its own safehouse blip once the property
-- is owned. The restore behavior is unchanged from v0.5.0.
local ENABLED = true

-- ---------- config ----------
-- Verified from the game's realestate table (story000.rpf 98b264c880a63667.rpf/01790436cb326308.zmt):
-- estate 0x25DAB739, property 0x2BFC1C7D, gameshape RE_StarletMotel; MOTEL is the building centre
-- of the estate's 7 entity placements in that table.
local MOTEL = { -5350.0, 3478.0, 66.2 }
local NEAR, CHECK_EVERY = 350.0, 60

-- Restore tables — REAL names mined offline from the game's own .#map entries (ViceViewerVI name
-- list) for the motel area lo_int1_01 (confirmed: it also holds motelroad_01..04 and
-- cover_prefab_dmg_motel_bathroom_06). The boarded-up look is the lo_int1_01_boarded_windows IPL;
-- the restored look is lo_int1_01_intact_windows. const_closed/const_open are the shut/open states.
-- The boarded table lists both single- and doubled-area prefixes (the game's .#map entry doubles
-- the area, as in jasons-house's ky_35_ky_35_*); the game's own IPL status readout (VISE log,
-- three sessions) shows the doubled forms never go active, so they only ever act as extra
-- removal candidates in the per-cycle sweep. _lod/_slod are the level-of-detail halves.
local BOARDED_IPLS = { -- boarded-up state (boards/tape/shut): removed when restoring
    "lo_int1_01_boarded_windows", "lo_int1_01_boarded_windows_lod", "lo_int1_01_boarded_windows_slod",
    "lo_int1_01_lo_int1_01_boarded_windows", "lo_int1_01_lo_int1_01_boarded_windows_lod", "lo_int1_01_lo_int1_01_boarded_windows_slod",
    "lo_int1_01_const_closed", "lo_int1_01_const_closed_lod", "lo_int1_01_const_closed_slod",
    "lo_int1_01_lo_int1_01_const_closed", "lo_int1_01_lo_int1_01_const_closed_lod", "lo_int1_01_lo_int1_01_const_closed_slod",
}
local RESTORED_IPLS = { -- restored motel state (intact windows / open): requested when restoring.
    -- Single-prefix forms only: the doubled-prefix forms never go active (same VISE log evidence),
    -- so requesting them only inflated the change count without ever restoring anything.
    "lo_int1_01_intact_windows", "lo_int1_01_intact_windows_lod", "lo_int1_01_intact_windows_slod",
    "lo_int1_01_const_open", "lo_int1_01_const_open_lod", "lo_int1_01_const_open_slod",
}
local DOOR_NAMES = { "room 06", "reception adjacent door" } -- doors to unlock (game names)

-- ---------- native helpers ----------
-- Log lines are buffered and flushed a few per tick (see the on_tick drain) so a
-- burst of restore messages never floods the VISE log in one frame.
local LOG_PREFIX = "[Starlet Motel] "
local LOG_FLUSH_PER_TICK = 8 -- max buffered lines on_tick flushes per tick
local logBuffer = {}
local function noteMsg(text)
    logBuffer[#logBuffer + 1] = LOG_PREFIX .. text
end

-- Invoke one game native through the VISE bridge. The native's own return values
-- come back first; the second slot is reserved for an error string, so callers can
-- read (result, err) and treat a nil result as "the call failed".
local function runNative(nativeName, signature, ...)
    local didRun, first, second, third = pcall(vise.native.call, nativeName, signature, ...)
    if didRun then
        return first, nil, second, third
    end
    return nil, first
end

local function playerPed()
    return runNative("PLAYER::PLAYER_PED_ID", "->h")
end

local function playerCoords()
    local ped = playerPed()
    if not ped then return nil end
    local got, px, py, pz = pcall(vise.native.call, "ENTITY::GET_ENTITY_COORDS", "h,b->v3", ped, true)
    if got and px ~= nil then return px, py, pz end
    return nil
end

-- ---------- restore ----------
local unlockedDoors = {} -- [doorName] = true — unlock already sent this approach (re-checked after a re-board or leaving)

local function unlockDoors()
    for _, name in ipairs(DOOR_NAMES) do
        if not unlockedDoors[name] then
            local door = runNative("OBJECT::_GET_DOOR_FROM_HASH", "u64->h", vise.mm3_64(name))
            if door and door ~= false and tonumber(door) ~= 0 then
                local locked = runNative("OBJECT::_IS_LOCKED_DOOR", "h->b", door)
                local ok, err = pcall(vise.native.call, "OBJECT::_SET_DOOR_LOCK_STATE", "h,b->", door, false)
                if ok then
                    unlockedDoors[name] = true
                    noteMsg(string.format("door '%s': was locked=%s -> unlock sent", name, tostring(locked)))
                else
                    noteMsg(string.format("door '%s': unlock call failed: %s", name, tostring(err)))
                end
            end
        end
    end
end

local iplStatusLogged = false
local toldRestored = false -- log "restored" once per approach (jasons-house told-flag pattern); reset when you leave
local boardedSeen = false -- post-Chapter-2 gate: the boarded-windows IPL has been seen active; act only once/after it has
local requestedRestored = {} -- [name] = true — restored IPL already requested this approach (no re-request spam);
                             -- cleared whenever the boarded look returns or a mission ends, so a re-boarded
                             -- motel gets its intact windows back without leaving the area
local missionHeld = false

-- Hold while a story mission is running (vicehustling's drug_map pattern): the story table may be
-- absent or the call may error — only an explicit true blocks.
local function missionActive()
    local s = (vise :: any).story
    if type(s) ~= "table" or type(s.is_mission_active) ~= "function" then return false end
    local ok, on = pcall(s.is_mission_active)
    return ok and on == true
end

local function restore()
    if missionActive() then
        if not missionHeld then
            missionHeld = true
            noteMsg("a story mission is running — holding the restore until it is over")
        end
        return
    end
    if missionHeld then
        missionHeld = false
        -- the mission's streaming may have re-boarded the motel or dropped the restored IPLs:
        -- clear the per-approach memo so the next cycle re-requests whatever is missing
        requestedRestored = {}
        noteMsg("story mission over — resuming the restore")
    end
    -- one-time status readout so the log shows which boarded/intact IPLs the game actually has
    -- active (and which name form resolves) — verification that doesn't depend on the visuals.
    if not iplStatusLogged then
        iplStatusLogged = true
        local parts = {}
        for _, n in ipairs({
            "lo_int1_01_boarded_windows", "lo_int1_01_lo_int1_01_boarded_windows",
            "lo_int1_01_intact_windows", "lo_int1_01_lo_int1_01_intact_windows",
            "lo_int1_01_const_closed", "lo_int1_01_const_open",
        }) do
            local on = runNative("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n))
            table.insert(parts, string.format("%s=%s", n:gsub("^lo_int1_01_", ""), tostring(on)))
        end
        noteMsg("IPL status: " .. table.concat(parts, ", "))
    end
    local changed = 0
    -- Post-Chapter-2 gate: the restore actions (IPL requests + door unlocks) run only once a
    -- boarded-windows IPL has actually been seen active. The game may not have streamed it yet,
    -- so keep re-checking every cycle until it has. Only the boarded_windows names latch the
    -- gate — const_closed could in principle be active on a pre-Chapter-2 save (shut windows
    -- are that state's normal look), and that must not trigger a restore: const_closed forms
    -- are removed only after the gate has latched. Boarded_windows forms are removed whenever
    -- they are active — the game re-arms them between checks (its streaming system owns that
    -- content), so re-removing is what keeps the boards gone across cell reloads / fast travel.
    local reboarded = false
    for _, n in ipairs(BOARDED_IPLS) do
        if runNative("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n)) == true then
            local isBoards = n:find("boarded_windows", 1, true) ~= nil
            if isBoards then boardedSeen = true end
            -- BOARDED_IPLS lists the boarded_windows names first, so a cycle that first sees
            -- the boards latches the gate and still removes the const_closed forms with it.
            if isBoards or boardedSeen then
                runNative("STREAMING::REMOVE_IPL_HASH", "u64->", vise.mm3_64(n))
                changed += 1
                reboarded = true
            end
        end
    end
    if reboarded then
        -- the game re-armed the boarded look while we were nearby (cell reload, fast travel, save
        -- load, mission end): the restored IPLs may have been dropped and the doors re-locked
        -- with it, so forget the per-approach memo and re-request / re-unlock in this same cycle
        requestedRestored, unlockedDoors = {}, {}
    end
    if boardedSeen then
        -- Request each restored IPL at most once per approach: a request can take a few cycles
        -- to turn the IPL on, and re-requesting a form that is already on its way every cycle
        -- would count as a change and spam the log. The memo is cleared above whenever the
        -- boarded look returns, so a re-boarded motel is re-restored without the player having
        -- to leave and re-enter the radius.
        for _, n in ipairs(RESTORED_IPLS) do
            if not requestedRestored[n] and runNative("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n)) == false then
                runNative("STREAMING::REQUEST_IPL_HASH", "u64->", vise.mm3_64(n))
                requestedRestored[n] = true
                changed += 1
            end
        end
        unlockDoors()
    end
    -- Log once per approach, then stay quiet while re-asserting. This mirrors jasons-house's
    -- toldOutside/toldInside flags so the log isn't spammed every 60 ticks.
    if changed > 0 and not toldRestored then
        noteMsg(string.format("restored the motel (%d change(s)); re-asserting quietly while you're nearby", changed))
        toldRestored = true
    end
end

-- ---------- main tick ----------
local tick, wasNear = 0, false
noteMsg(string.format("v0.6.0 loaded. Walk to the Starlet Motel (Port Gellhorn, ~%.0f, %.0f) "
    .. "with a post-Chapter-2 save.", MOTEL[1], MOTEL[2]))

vise.on_tick(function(dt: number)
    -- flush the buffered log lines (noteMsg) a few per tick so bursts stay readable
    local flushed = 0
    while flushed < LOG_FLUSH_PER_TICK and #logBuffer > 0 do
        vise.log(table.remove(logBuffer, 1))
        flushed += 1
    end
    if not ENABLED then return end
    local x, y, z = playerCoords()
    if not x then return end
    local dx, dy, dz = x - MOTEL[1], y - MOTEL[2], z - MOTEL[3]
    local near = dx * dx + dy * dy + dz * dz <= NEAR * NEAR
    if not near then
        if wasNear then
                toldRestored = false -- re-announce if the player comes back (jasons-house resets its told flags here too)
            boardedSeen, requestedRestored = false, {} -- re-gate and re-request on the next approach
            unlockedDoors = {} -- doors get re-checked on the next approach too
            end
        wasNear = false
        return
    end
    wasNear = true
    tick += 1
    if tick < CHECK_EVERY then return end
    tick = 0
    restore()
end)