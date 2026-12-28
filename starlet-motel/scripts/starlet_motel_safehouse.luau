-- Starlet Motel safehouse — v0.5.0 (restore build)
--
-- An independent PengVIn/VISE implementation:
-- after Chapter 2 the Starlet Motel in Port Gellhorn is boarded up and room 06 is lost as a
-- safehouse. This script restores the motel's look (boards and tape off, windows intact) and
-- unlocks its doors. The map icon, bed, wardrobe and exterior lighting come from the game's own
-- safehouse system once tools/Own-StarletMotel.py has handed the property back to your save —
-- the script does not add them itself.
--
-- v0.5.0 is the RESTORE build: the boarded-up look is the lo_int1_01_boarded_windows IPL and the
-- restored look is lo_int1_01_intact_windows (mined offline from the game's own .#map entries, area
-- lo_int1_01 = the motel). Near the motel it removes the boarded IPLs, requests the restored ones
-- (once per approach; re-requested whenever the game re-boards the motel, e.g. after a cell reload
-- or a story mission) and unlocks the doors; it holds off while a story mission is running and only
-- acts on saves where the boarded-up state is actually present. The VISE log prints a one-time IPL
-- status readout for verification.
--
-- Needs game_ui.luau (from VISE's scripts\lib) for the optional map-icon fallback (off by default:
-- the game's native safehouse icon is used).
local ENABLED = true
local PROBE = false -- discovery done (the real IPL names were mined in v0.4.2); false = restore mode
-- The game shows its own native safehouse blip now that the motel is owned (the ownership save-edit
-- re-enables the game's safehouse — the same native icon Jason's House relies on, and why its
-- OWN_MAP_ICON is false too). Our own icon would duplicate it, so it's off by default; the
-- addMapBlip function stays as a fallback in case a save ever lacks the native icon.
local OWN_MAP_ICON = false

-- ---------- config (probe refines these) ----------
-- Verified from the game's realestate table (story000.rpf 98b264c880a63667.rpf/01790436cb326308.zmt):
-- estate 0x25DAB739, property 0x2BFC1C7D, gameshape RE_StarletMotel; building centre of its 7 placements.
local MOTEL = { -5350.0, 3478.0, 66.2 }
-- The estate's 7 entity placements (realestate table): the two flag=01 spots are the door candidates.
local SPOTS = {
    { -5362.77, 3482.70, 67.30 }, { -5355.668, 3483.0208, 66.0974 }, { -5353.4194, 3480.1995, 66.1116 },
    { -5336.0024, 3467.9644, 66.1165 }, { -5341.0024, 3476.777, 66.0769 },
    { -5274.4297, 3532.5396, 64.8523 }, { -5277.1987, 3530.6233, 64.7331 },
}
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

-- IPL-name candidates to test (probe mode only; guesses from the game's naming style — "lo_" =
-- Lowlands region, per the Starlet Motel cat ped's resource path).
local IPL_CANDIDATES = {
    "cStarletMotel", "starlet_motel", "StarletMotel", "starlet",
    "lo_starlet_motel", "lo_int1_01", "lo_int1_01_starlet_motel",
    "starlet_motel_boarded", "starlet_motel_boarded_up", "boarded_starlet_motel",
    "starlet_motel_police", "starlet_motel_tape", "port_gellhorn_motel",
    "room_06", "starlet_room_06", "motel_06",
}
local DOOR_CANDIDATES = {
    "room 06", "Room 06", "room_06", "room06", "reception adjacent door",
    "reception", "starlet motel", "motel room 06",
}

local okUI, GameUI = pcall(require, "game_ui")

-- ---------- native helpers ----------
-- Log lines are buffered and flushed a few per tick (see the on_tick drain) so a
-- burst of probe/restore messages never floods the VISE log in one frame.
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
local function hex(u) return string.format("0x%016X", u or 0) end
-- Luau's buffer library has no 64-bit integer read: combine two u32s.
local function readu64(buf, off)
    local lo = buffer.readu32(buf, off)
    local hi = buffer.readu32(buf, off + 4)
    return lo + hi * 4294967296
end

local mapBlipHandle -- fallback map-icon blip handle (only used when OWN_MAP_ICON is true)

-- ---------- discovery state ----------
local discovered = {}    -- [interiorId] = true — interiors found at the motel spots
local setsScanned = {}   -- [interiorId] = true — entity sets already scanned
local unlockedDoors = {} -- [doorName] = true — unlock already sent this approach (re-checked after a re-board or leaving)

-- ---------- discovery probes ----------
local function probeInteriorAt(x, y, z, tag)
    local id, err = runNative("INTERIOR::GET_INTERIOR_AT_COORDS", "v3->i32", x, y, z)
    if not id then
        noteMsg(string.format("probe %s: no interior at %.1f %.1f (%s)", tag, x, y, tostring(err)))
        return nil
    end
    local ready = runNative("INTERIOR::IS_INTERIOR_READY", "i32->b", id)
    noteMsg(string.format("probe %s: interior id %d at %.1f %.1f %.1f, ready=%s", tag, id, x, y, z, tostring(ready)))
    -- interior name hash + location (out params via buffers; signature is a guess, logged on failure)
    local posBuf, hashBuf = buffer.create(12), buffer.create(8)
    local ok, e2 = pcall(vise.native.call, "INTERIOR::GET_INTERIOR_LOCATION_AND_NAMEHASH", "i32,buf,buf->", id, posBuf, hashBuf)
    if ok then
        local okRead, px, py, pz, nh = pcall(function()
            return buffer.readf32(posBuf, 0), buffer.readf32(posBuf, 4), buffer.readf32(posBuf, 8), readu64(hashBuf, 0)
        end)
        if okRead then
            noteMsg(string.format("probe %s: interior location %.1f %.1f %.1f namehash %s", tag, px, py, pz, hex(nh)))
        else
            noteMsg(string.format("probe %s: interior %d found, but reading its location failed: %s", tag, id, tostring(px)))
        end
    else
        noteMsg(string.format("probe %s: location/namehash call failed: %s", tag, tostring(e2)))
    end
    return id
end

local function probeEntitySets(id)
    if not id then return end
    local valid = {}
    for s = 0, 255 do
        if runNative("INTERIOR::_IS_INTERIOR_ENTITY_SET_VALID", "i32,u32->b", id, s) == true then
            table.insert(valid, s)
        end
    end
    local parts = {}
    for _, s in ipairs(valid) do
        local on = runNative("INTERIOR::IS_INTERIOR_ENTITY_SET_ACTIVE", "i32,u32->b", id, s)
        table.insert(parts, string.format("%d(%s)", s, on == true and "on" or "off"))
    end
    noteMsg(string.format("probe interior %d: %d valid entity set(s): %s", id, #valid, table.concat(parts, ", ")))
    -- what is in each set (count; signature is a guess, logged on failure)
    for _, s in ipairs(valid) do
        local n, err = runNative("INTERIOR::_GET_ENTITIES_OF_INTERIOR_ENTITY_SET", "i32,u32->i32", id, s)
        noteMsg(string.format("probe set %d: %s (%s)", s, tostring(n), tostring(err or "ok")))
    end
end

local function noteInterior(iid)
    if iid and iid ~= 0 then discovered[iid] = true end
end

-- Entity sets are only meaningful once the interior has streamed in (ready). Scan each discovered
-- interior the moment it becomes ready, so standing at the room 06 door is enough.
local function scanReadySets()
    for iid in pairs(discovered) do
        if not setsScanned[iid] and runNative("INTERIOR::IS_INTERIOR_READY", "i32->b", iid) == true then
            setsScanned[iid] = true
            noteMsg(string.format("probe: interior %d ready — scanning its entity sets", iid))
            probeEntitySets(iid)
        end
    end
end

local function probeDoors()
    for _, name in ipairs(DOOR_CANDIDATES) do
        local h = vise.mm3_64(name)
        local door, err = runNative("OBJECT::_GET_DOOR_FROM_HASH", "u64->h", h)
        if err then
            noteMsg(string.format("probe door '%s': %s", name, tostring(err)))
        elseif door == nil or door == false or tonumber(door) == 0 then
            noteMsg(string.format("probe door '%s' (%s): no handle — door not loaded (stand at it)", name, hex(h)))
        else
            local locked = runNative("OBJECT::_IS_LOCKED_DOOR", "h->b", door)
            local closed = runNative("OBJECT::IS_DOOR_CLOSED", "h->b", door)
            noteMsg(string.format("probe door '%s' (%s): handle=%s locked=%s closed=%s", name, hex(h), tostring(door), tostring(locked), tostring(closed)))
        end
    end
end

local function probeIpls()
    for _, name in ipairs(IPL_CANDIDATES) do
        local on, err = runNative("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(name))
        if on == true then
            noteMsg(string.format("probe IPL '%s' (%s): ACTIVE", name, hex(vise.mm3_64(name))))
        elseif err then
            noteMsg(string.format("probe IPL '%s': %s", name, tostring(err)))
        end
    end
end

local function probeGroups()
    -- Probe mode: try reading member hashes of a few candidate group names (cStarletMotel etc.)
    -- to see whether the motel is organised as a named group.
    for _, name in ipairs({ "cStarletMotel", "starlet_motel", "StarletMotel" }) do
        local buf = buffer.create(4 * 64)
        local ok, count = pcall(vise.native.call, "MISC::_GET_GROUP_MEMBER_HASHES", "u64,buf->i32", vise.mm3_64(name), buf)
        if ok and type(count) == "number" and count > 0 then
            local t = {}
            for i = 0, math.min(count, 64) - 1 do table.insert(t, hex(readu64(buf, i * 8))) end
            noteMsg(string.format("probe group '%s': %d member(s): %s", name, count, table.concat(t, " ")))
        else
            noteMsg(string.format("probe group '%s': %s", name, tostring(ok and "no members" or count)))
        end
    end
end

local function probeUnlocks()
    -- the game persists unlocks per GUID (MISC::_SET_UNLOCKED_FOR_GUID); check the motel's estate
    -- and property GUIDs to see whether room 06 currently reads as owned/unlocked.
    for _, g in ipairs({ { "estate", 0x25DAB739 }, { "property", 0x2BFC1C7D } }) do
        local unlocked, err = runNative("MISC::_GET_IS_UNLOCKED_FOR_GUID", "u64->b", g[2])
        noteMsg(string.format("probe unlock %s 0x%08X: %s", g[1], g[2], err and tostring(err) or tostring(unlocked)))
    end
end

-- Dump the entities physically near a point so we can see the boarded-up props/doors and their
-- model hashes. ENTITY::_GET_ENTITIES_NEAR_POINT is confirmed (natives.tsv) as 5 params / ret i32,
-- and Vector3 counts as 3 params (verified via GET_CLOSEST_OBJECT_OF_TYPE=7). So the only two
-- arity-correct marshals are (v3, f32, buf) and (f32, f32, f32, f32, buf) — both write entity
-- handles (u64) into buf and return the count. Trying a 6-value marshal would mismatch the native's
-- 5-param ABI and risk a crash, so only these two safe variants are attempted.
local ENT_CAP = 128
local function enumEntities(x, y, z, radius, tag)
    local NP = "ENTITY::_GET_ENTITIES_NEAR_POINT"
    local tried = {
        { "v3,f32,buf->i32",          function(b) return vise.native.call(NP, "v3,f32,buf->i32", x, y, z, radius, b) end },
        { "f32,f32,f32,f32,buf->i32", function(b) return vise.native.call(NP, "f32,f32,f32,f32,buf->i32", x, y, z, radius, b) end },
    }
    for _, a in ipairs(tried) do
        local buf = buffer.create(8 * ENT_CAP)
        local ok, ret = pcall(a[2], buf)
        local n = ok and tonumber(ret) or nil
        if n and n > 0 then
            local shown = math.min(n, ENT_CAP)
            noteMsg(string.format("probe entities @%s: '%s' -> %d entities (showing %d)", tag, a[1], n, shown))
            for i = 0, math.min(shown, 40) - 1 do
                local h = readu64(buf, i * 8)
                local model = runNative("ENTITY::GET_ENTITY_MODEL", "h->u64", h)
                noteMsg(string.format("  ent[%d] handle %s model %s", i, hex(h), model and hex(model) or "?"))
            end
            return n
        else
            noteMsg(string.format("probe entities @%s: '%s' -> %s", tag, a[1],
                ok and tostring(ret) or ("err: " .. tostring(ret))))
        end
    end
    return 0
end

-- ---------- restore ----------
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

-- ---------- map icon ----------
-- One-shot fallback: drop a single map blip on the motel when OWN_MAP_ICON is on. With the
-- property owned the game draws its own safehouse icon, so this normally stays unused.
local function addMapBlip()
    if mapBlipHandle then return end -- already placed
    if not okUI then
        noteMsg("map icon: game_ui.luau not found in scripts\\lib — skipping the fallback icon")
        return
    end
    local at = { x = MOTEL[1], y = MOTEL[2], z = MOTEL[3] }
    local styleName, styleErr = GameUI.map.style("starlet_motel_safehouse", {})
    local blipOpts = { text = "Starlet Motel" }
    if styleName then blipOpts.style = styleName end
    local handle, blipErr = GameUI.map.blip(at, blipOpts)
    if not handle and styleName then
        -- the styled attempt did not take; try once more as a plain blip
        handle, blipErr = GameUI.map.blip(at, { text = "Starlet Motel" })
    end
    if handle then
        mapBlipHandle = handle
        noteMsg(string.format("map icon: blip %d placed (style %s%s)", handle, tostring(styleName),
            styleErr and (" " .. tostring(styleErr)) or ""))
    else
        noteMsg("map icon: placement failed — " .. tostring(blipErr))
    end
end

-- ---------- probe runner ----------
-- Fires automatically on approach. Discovery is done (PROBE is false in the restore build), but
-- the machinery stays for re-mining after title updates — stand right at the room-06 door when
-- running it: the autosave spawn is ~97 m out, too far for door props / boards to stream in.
local function runProbe(x, y, z)
    noteMsg(string.format("probe: player at %.2f, %.2f, %.2f (motel ref %.0f, %.0f)", x, y, z, MOTEL[1], MOTEL[2]))
    -- where the player actually stands (door, reception, parking) is the most informative spot
    noteInterior(probeInteriorAt(x, y, z, "player"))
    noteInterior(probeInteriorAt(MOTEL[1], MOTEL[2], MOTEL[3], "motel"))
    for i, p in ipairs(SPOTS) do
        noteInterior(probeInteriorAt(p[1], p[2], p[3], "spot" .. i))
    end
    probeDoors()
    probeIpls()
    probeGroups()
    probeUnlocks()
    -- dump the boarded props/doors around the player and the two door spots (find the boards)
    enumEntities(x, y, z, 50.0, "player")
    enumEntities(SPOTS[2][1], SPOTS[2][2], SPOTS[2][3], 30.0, "door1")
    enumEntities(SPOTS[3][1], SPOTS[3][2], SPOTS[3][3], 30.0, "door2")
    local n = 0
    for _ in pairs(discovered) do n += 1 end
    noteMsg(string.format("probe: %d interior(s) discovered.", n))
end

-- ---------- main tick ----------
local tick, wasNear, probed = 0, false, false
noteMsg("v0.5.0 loaded (probe " .. tostring(PROBE) .. "). GameUI " .. (okUI and "found" or "NOT found")
    .. ". Walk to the Starlet Motel (Port Gellhorn, ~" .. tostring(MOTEL[1]) .. ", " .. tostring(MOTEL[2])
    .. ") with a post-Chapter-2 save.")

vise.on_tick(function(dt: number)
    -- flush the buffered log lines (noteMsg) a few per tick so bursts stay readable
    local flushed = 0
    while flushed < LOG_FLUSH_PER_TICK and #logBuffer > 0 do
        vise.log(table.remove(logBuffer, 1))
        flushed += 1
    end
    if okUI then GameUI.update() end
    if not ENABLED then return end
    local x, y, z = playerCoords()
    if not x then return end
    local dx, dy, dz = x - MOTEL[1], y - MOTEL[2], z - MOTEL[3]
    local near = dx * dx + dy * dy + dz * dz <= NEAR * NEAR
    if not near then
        if wasNear then
            probed = false
            toldRestored = false -- re-announce if the player comes back (jasons-house resets its told flags here too)
            boardedSeen, requestedRestored = false, {} -- re-gate and re-request on the next approach
            unlockedDoors = {} -- doors get re-checked on the next approach too
            discovered, setsScanned = {}, {}
        end
        wasNear = false
        return
    end
    wasNear = true
    tick += 1
    if tick < CHECK_EVERY then return end
    tick = 0
    if PROBE and not probed then
        probed = true
        runProbe(x, y, z)
    end
    if PROBE then scanReadySets() end
    restore()
    if not PROBE and OWN_MAP_ICON and not mapBlipHandle then addMapBlip() end
end)