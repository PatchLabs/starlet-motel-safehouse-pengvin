-- Starlet Motel safehouse — v0.7.0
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
-- visit; re-requested whenever the game re-boards the motel, e.g. after a cell reload or a
-- story mission) and unlocks the doors; it holds off while a story mission is running and only
-- acts on saves where the boarded-up state is actually present. The VISE log prints a one-time
-- IPL status readout for verification.
--
-- v0.7.0: how a "visit" is tracked changed. There is no near/far boolean any more; the tick
-- accumulates the time spent away from the motel, and coming back after any absence counts as a
-- fresh visit that re-arms the gate, the per-visit memos (IPL requests, door unlocks) and the
-- announcement. The "restored" announcement is now driven by a state transition — a cycle that
-- changes something right after one that didn't — instead of a per-visit flag, so the log stays
-- quiet while the restore is simply being held in place and speaks again on the next genuine
-- change. Log lines go straight out (a cycle emits at most a handful of them, and cycles are 60
-- ticks apart), so no buffering is needed. The restore behavior is otherwise unchanged.
local ENABLED = true

-- ---------- game facts ----------
-- Verified from the game's realestate table (story000.rpf 98b264c880a63667.rpf/01790436cb326308.zmt):
-- estate 0x25DAB739, property 0x2BFC1C7D, gameshape RE_StarletMotel; MOTEL is the building centre
-- of the estate's 7 entity placements in that table.
local MOTEL = { -5350.0, 3478.0, 66.2 }
local NEAR, CHECK_EVERY = 350.0, 60

-- Restore tables — REAL names mined offline from the game's own .#map entries (ViceViewerVI name
-- list) for the motel area lo_int1_01 (confirmed: it also holds motelroad_01..04 and
-- cover_prefab_dmg_motel_bathroom_06). The boarded-up look is the lo_int1_01_boarded_windows IPL;
-- the restored look is lo_int1_01_intact_windows. const_closed/const_open are the shut/open states.
-- The boarded table lists both single- and doubled-area prefixes (the game's .#map entries double
-- the area name — the same doubling shows up in other areas' IPL names); the game's own IPL status
-- readout (VISE log, three sessions) shows the doubled forms never go active here, so they only
-- ever act as extra removal candidates in the per-cycle sweep. _lod/_slod are the level-of-detail
-- halves.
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

-- ---------- native bridge ----------
-- One call into the game's native table. On success every return value comes back as-is; on
-- error the call simply yields nothing, so callers treat a nil first value as "no answer".
local function invoke(nativeName, signature, ...)
    local ok, first, second, third = pcall(vise.native.call, nativeName, signature, ...)
    if ok then
        return first, second, third
    end
    return nil
end

-- Player position as (x, y, z), or nil when the player ped or the coords call is unavailable.
local function playerPosition()
    local ped = invoke("PLAYER::PLAYER_PED_ID", "->h")
    if ped == nil then
        return nil
    end
    return invoke("ENTITY::GET_ENTITY_COORDS", "h,b->v3", ped, true)
end

local function iplActive(name)
    return invoke("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(name))
end

local function iplRemove(name)
    invoke("STREAMING::REMOVE_IPL_HASH", "u64->", vise.mm3_64(name))
end

local function iplRequest(name)
    invoke("STREAMING::REQUEST_IPL_HASH", "u64->", vise.mm3_64(name))
end

-- Hold while a story mission is running (vicehustling's drug_map pattern): the story table may be
-- absent or the call may error — only an explicit true blocks.
local function missionOwnsScene()
    local ok, flag = pcall(function()
        return (vise :: any).story.is_mission_active()
    end)
    return ok == true and flag == true
end

-- ---------- log ----------
-- One line per event, straight to the VISE log: a restore cycle emits at most a handful of
-- lines (status, the announcement, door unlocks, mission notices) and cycles are 60 ticks
-- apart, so no buffering is needed to keep bursts readable.
local LOG_PREFIX = "[Starlet Motel] "
local function noteMsg(text)
    vise.log(LOG_PREFIX .. text)
end

-- ---------- restore state ----------
local statusLogged = false
local boardedSeen = false -- post-Chapter-2 gate: a boarded-windows IPL has been seen active near the
                          -- motel; the restore actions run only once/after it has, so a pre-Chapter-2
                          -- save (which never arms those IPLs) is left untouched. Re-armed on a fresh
                          -- visit or a mission end, so the next approach/mission needs fresh evidence.
local requestedRestored = {} -- [name] = true — restored IPL already requested this visit; cleared
                             -- whenever the boarded look returns or a mission ends, so a re-boarded
                             -- motel gets its intact windows back without leaving the area
local unlockedDoors = {}     -- [doorName] = true — unlock already sent this visit; cleared whenever
                             -- the boarded look returns (the doors may have re-locked with it)
local missionHeld = false
-- Announcement state: a cycle reports the restore only when it changes something right after a
-- cycle that didn't (a 0 -> positive transition). That keeps the log to one line per restore
-- episode with no per-visit flags; it goes back to 0 on a fresh visit (see the tick) so a
-- re-approach that actually changes something reports again.
local lastChanges = 0

-- One-time status readout: shows which boarded/intact IPLs the game actually has active (and
-- which name form resolves) — verification that doesn't depend on the visuals. Includes the
-- doubled-prefix forms on purpose: the readout from earlier sessions showed they never go
-- active, but this line settles it in-game from the motel's own side.
local STATUS_PROBES = {
    "lo_int1_01_boarded_windows", "lo_int1_01_lo_int1_01_boarded_windows",
    "lo_int1_01_intact_windows", "lo_int1_01_lo_int1_01_intact_windows",
    "lo_int1_01_const_closed", "lo_int1_01_const_open",
}
local function logIplStatus()
    if statusLogged then
        return
    end
    statusLogged = true
    local parts = {}
    for _, n in ipairs(STATUS_PROBES) do
        parts[#parts + 1] = string.format("%s=%s", n:gsub("^lo_int1_01_", ""), tostring(iplActive(n)))
    end
    noteMsg("IPL status: " .. table.concat(parts, ", "))
end

-- Doors: each named door is unlocked at most once per visit. A door that never resolves (a nil,
-- false or 0 handle) is left for a later cycle; the memo only records a door whose unlock call
-- actually went through. Each door that gets unlocked logs one line of its own.
local function unlockDoors()
    for _, name in ipairs(DOOR_NAMES) do
        if not unlockedDoors[name] then
            local door = invoke("OBJECT::_GET_DOOR_FROM_HASH", "u64->h", vise.mm3_64(name))
            if door ~= nil and door ~= false and tonumber(door) ~= 0 then
                local locked = invoke("OBJECT::_IS_LOCKED_DOOR", "h->b", door)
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

-- Phase 1 — sweep/sensor: remove every boarded-form IPL that is active. Only the
-- boarded_windows names latch the gate — const_closed could in principle be active on a
-- pre-Chapter-2 save (shut windows are that state's normal look), and that must not trigger a
-- restore: const_closed forms are removed only after the gate has latched. BOARDED_IPLS lists
-- the boarded_windows names first, so a cycle that first sees the boards latches the gate and
-- still removes the const_closed forms with it. The game re-arms the boarded look between checks
-- (its streaming system owns that content), so sweeping every cycle is what keeps the boards off
-- across cell reloads, fast travel and save loads. Returns the number of removals.
local function sweepBoarded()
    local removed = 0
    for _, name in ipairs(BOARDED_IPLS) do
        if iplActive(name) == true then
            if name:find("boarded_windows", 1, true) then
                boardedSeen = true
            end
            if boardedSeen then
                iplRemove(name)
                removed += 1
            end
        end
    end
    return removed
end

-- Phase 2 — requests: ask for each restored IPL at most once per visit (requestedRestored is
-- cleared whenever the boarded look returns or a mission ends). A request can take a few cycles
-- to turn the IPL on, and re-requesting a form that is already on its way every cycle would
-- count as a change and spam the log. A failed probe (nil) is left for a later cycle; only an
-- explicit false is asked for.
local function requestIntact()
    local requested = 0
    for _, name in ipairs(RESTORED_IPLS) do
        if not requestedRestored[name] and iplActive(name) == false then
            iplRequest(name)
            requestedRestored[name] = true
            requested += 1
        end
    end
    return requested
end

-- One restore cycle: mission hold -> (re)gate -> sweep -> requests -> doors -> announce.
local function restoreCycle()
    if missionOwnsScene() then
        if not missionHeld then
            missionHeld = true
            noteMsg("a story mission is running — holding the restore until it is over")
        end
        return
    end
    if missionHeld then
        missionHeld = false
        -- the mission's streaming may have re-boarded the motel or dropped the restored IPLs:
        -- clear the per-visit memo so the next cycle re-requests whatever is missing. The gate
        -- and the announcement state are left alone — the player never left, so a held restore
        -- is not re-announced.
        requestedRestored = {}
        noteMsg("story mission over — resuming the restore")
    end
    logIplStatus()
    local removed = sweepBoarded()
    if removed > 0 then
        -- the game re-armed the boarded look while we were nearby (cell reload, fast travel, save
        -- load, mission end): the restored IPLs may have been dropped and the doors re-locked
        -- with it, so forget the per-visit memos and re-request / re-unlock in this same cycle
        requestedRestored, unlockedDoors = {}, {}
    end
    if not boardedSeen then
        return -- pre-Chapter-2 gate: no restore actions until the boarded look has actually been seen
    end
    local changes = removed + requestIntact()
    unlockDoors()
    if changes > 0 and lastChanges == 0 then
        noteMsg(string.format("restored the motel (%d change(s)); re-asserting quietly while you're nearby", changes))
    end
    lastChanges = changes
end

-- ---------- main tick ----------
-- Visit tracking: rather than flipping a near/far boolean, the tick integrates the time spent
-- away from the motel into awayTime. Coming back after any absence (awayTime > 0) is a fresh
-- visit: re-arm the gate, the per-visit memos and the announcement state, so the next cycle acts
-- on fresh evidence and reports again. While the player stays nearby awayTime stays 0, so
-- nothing is re-armed and the held restore stays quiet.
local ticksNear, awayTime = 0, 0
noteMsg(string.format("v0.7.0 loaded. Walk to the Starlet Motel (Port Gellhorn, ~%.0f, %.0f) "
    .. "with a post-Chapter-2 save.", MOTEL[1], MOTEL[2]))

vise.on_tick(function(dt: number)
    if not ENABLED then return end
    local x, y, z = playerPosition()
    if not x then return end
    local dx, dy, dz = x - MOTEL[1], y - MOTEL[2], z - MOTEL[3]
    if dx * dx + dy * dy + dz * dz > NEAR * NEAR then
        awayTime += dt
        ticksNear = 0
        return
    end
    if awayTime > 0 then
        -- fresh visit: re-gate, re-request, re-unlock and re-arm the announcement
        boardedSeen, requestedRestored, unlockedDoors = false, {}, {}
        lastChanges = 0
        awayTime = 0
    end
    ticksNear += 1
    if ticksNear >= CHECK_EVERY then
        ticksNear = 0
        restoreCycle()
    end
end)
