-- Starlet Motel safehouse — v0.4.2 (restore build)
--
-- An independent PengVIn/VISE implementation of the idea behind sjackp's "Checking Out" mod:
-- after Chapter 2 the Starlet Motel in Port Gellhorn is boarded up and room 06 is lost as a
-- safehouse. This script aims to restore the motel (boards and tape off, pool, reception,
-- outside lights 18:00-06:00, sign always lit) and give room 06 back to Jason and Lucia
-- (map icon, bed, wardrobe), with Ctrl+Shift+F12 / Ctrl+Shift+F7 to turn it off.
--
-- v0.4.2 is the RESTORE build: the boarded-up look is the lo_int1_01_boarded_windows IPL and the
-- restored look is lo_int1_01_intact_windows (mined offline from the game's own .#map entries, area
-- lo_int1_01 = the motel). Near the motel it removes the boarded IPLs, requests the restored ones,
-- unlocks the doors and adds the map icon / bed / wardrobe. The VISE log prints a one-time IPL
-- status readout for verification. Ctrl+Shift+F7 / F12 toggles off and re-boards the site.
--
-- Needs game_ui.luau (from VISE's scripts\lib) for the map icon / bed / wardrobe features.
local ENABLED = true
local PROBE = false -- discovery done (v0.4.2 has the real IPL names); false = restore + safehouse mode
-- The game shows its own native safehouse blip now that the motel is owned (the ownership save-edit
-- re-enables the game's safehouse — the same native icon Jason's House relies on, and why its
-- OWN_MAP_ICON is false too). Our own icon would duplicate it, so it's off by default; the
-- makeBlip function stays as a fallback in case a save ever lacks the native icon.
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
-- Both single- and doubled-area prefixes are listed (the game's .#map entry doubles the area, as in
-- jasons-house's ky_35_ky_35_*); restore() only acts on the form the game recognises via its
-- IS_IPL_ACTIVE guard, so the redundant forms are inert. _lod/_slod are the level-of-detail halves.
local BOARDED_IPLS = { -- boarded-up state (boards/tape/shut): removed when restoring
    "lo_int1_01_boarded_windows", "lo_int1_01_boarded_windows_lod", "lo_int1_01_boarded_windows_slod",
    "lo_int1_01_lo_int1_01_boarded_windows", "lo_int1_01_lo_int1_01_boarded_windows_lod", "lo_int1_01_lo_int1_01_boarded_windows_slod",
    "lo_int1_01_const_closed", "lo_int1_01_const_closed_lod", "lo_int1_01_const_closed_slod",
    "lo_int1_01_lo_int1_01_const_closed", "lo_int1_01_lo_int1_01_const_closed_lod", "lo_int1_01_lo_int1_01_const_closed_slod",
}
local RESTORED_IPLS = { -- restored motel state (intact windows / open): requested when restoring
    "lo_int1_01_intact_windows", "lo_int1_01_intact_windows_lod", "lo_int1_01_intact_windows_slod",
    "lo_int1_01_lo_int1_01_intact_windows", "lo_int1_01_lo_int1_01_intact_windows_lod", "lo_int1_01_lo_int1_01_intact_windows_slod",
    "lo_int1_01_const_open", "lo_int1_01_const_open_lod", "lo_int1_01_const_open_slod",
    "lo_int1_01_lo_int1_01_const_open", "lo_int1_01_lo_int1_01_const_open_lod", "lo_int1_01_lo_int1_01_const_open_slod",
}
local SET_WANT = {} -- [entitySet] = wanted active state, for the motel interior
local DOOR_NAMES = { "room 06", "reception adjacent door" } -- doors to unlock (game names)
local BED_SPOT = nil -- { x, y, z } of room 06's bed (probe: walk it)
local WARDROBE_SPOT = nil -- { x, y, z } of room 06's wardrobe (probe: walk it)

-- IPL-name candidates to test (the original mod verifies with a "map-group readback"; these
-- names are guesses from the game's naming style — "lo_" = Lowlands region, per the Starlet
-- Motel cat ped's resource path).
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
local queue = {}
local function say(s) table.insert(queue, "Starlet Motel: " .. s) end
local function call(name, sig, ...)
    local r = table.pack(pcall(vise.native.call, name, sig, ...))
    if not r[1] then return nil, r[2] end
    return r[2], nil, r[3], r[4]
end
local function me() return call("PLAYER::PLAYER_PED_ID", "->h") end
local function myPos()
    local ped = me()
    if not ped then return nil end
    local ok, x, y, z = pcall(vise.native.call, "ENTITY::GET_ENTITY_COORDS", "h,b->v3", ped, true)
    if ok and x then return x, y, z end
    return nil
end
local function hex(u) return string.format("0x%016X", u or 0) end
-- Luau's buffer library has no 64-bit integer read: combine two u32s.
local function readu64(buf, off)
    local lo = buffer.readu32(buf, off)
    local hi = buffer.readu32(buf, off + 4)
    return lo + hi * 4294967296
end

-- forward declarations (checkKeys/rollback reference each other)
local blipId, rollback, dropPrompts

-- ---------- toggle keys ----------
-- Ctrl+Shift+F7 toggles the mod; Ctrl+Shift+F12 turns it off for the session (the original
-- turns it off until the next save load; VISE has no load event yet, so it stays off until
-- the game restarts — same removal flow: turn off, save, quit, remove).
local VK_F7, VK_F8, VK_F12, VK_LCTRL, VK_RCTRL, VK_LSHIFT, VK_RSHIFT = 0x76, 0x77, 0x7B, 0xA2, 0xA3, 0xA0, 0xA1
local function keyDown(vk)
    local ok, v = pcall(vise.input.is_key_down, vk)
    return ok and v == true
end
local function ctrlShift() return (keyDown(VK_LCTRL) or keyDown(VK_RCTRL)) and (keyDown(VK_LSHIFT) or keyDown(VK_RSHIFT)) end
-- F8 (no modifier) queues a manual re-probe at the player's CURRENT position, so you can stand
-- right at the room-06 door and re-run discovery up close (the auto-probe fires at the too-far
-- autosave spawn). Consumed by the main tick.
local pendingProbe = false
local prevF7, prevF8, prevF12 = false, false, false
local function checkKeys()
    local f7 = ctrlShift() and keyDown(VK_F7)
    local f8 = keyDown(VK_F8)
    local f12 = ctrlShift() and keyDown(VK_F12)
    if f7 and not prevF7 then
        ENABLED = not ENABLED
        say(ENABLED and "toggled ON (Ctrl+Shift+F7)" or "toggled OFF (Ctrl+Shift+F7)")
        if not ENABLED and rollback then rollback() end
    end
    if f8 and not prevF8 then
        pendingProbe = true
        say("F8: manual re-probe queued — runs at your current spot next tick. Stand at the room 06 door.")
    end
    if f12 and not prevF12 then
        ENABLED = false
        say("turned OFF for this session (Ctrl+Shift+F12). Save now, then the mod can be removed.")
        if rollback then rollback() end
    end
    prevF7, prevF8, prevF12 = f7, f8, f12
end

-- ---------- discovery state ----------
local discovered = {}    -- [interiorId] = true — interiors found at the motel spots
local setsScanned = {}   -- [interiorId] = true — entity sets already scanned
local unlockedDoors = {} -- [doorName] = true — unlock already sent this session

-- ---------- discovery probes ----------
local function probeInteriorAt(x, y, z, tag)
    local id, err = call("INTERIOR::GET_INTERIOR_AT_COORDS", "v3->i32", x, y, z)
    if not id then
        say(string.format("probe %s: no interior at %.1f %.1f (%s)", tag, x, y, tostring(err)))
        return nil
    end
    local ready = call("INTERIOR::IS_INTERIOR_READY", "i32->b", id)
    say(string.format("probe %s: interior id %d at %.1f %.1f %.1f, ready=%s", tag, id, x, y, z, tostring(ready)))
    -- interior name hash + location (out params via buffers; signature is a guess, logged on failure)
    local posBuf, hashBuf = buffer.create(12), buffer.create(8)
    local ok, e2 = pcall(vise.native.call, "INTERIOR::GET_INTERIOR_LOCATION_AND_NAMEHASH", "i32,buf,buf->", id, posBuf, hashBuf)
    if ok then
        local okRead, px, py, pz, nh = pcall(function()
            return buffer.readf32(posBuf, 0), buffer.readf32(posBuf, 4), buffer.readf32(posBuf, 8), readu64(hashBuf, 0)
        end)
        if okRead then
            say(string.format("probe %s: interior location %.1f %.1f %.1f namehash %s", tag, px, py, pz, hex(nh)))
        else
            say(string.format("probe %s: interior %d found, but reading its location failed: %s", tag, id, tostring(px)))
        end
    else
        say(string.format("probe %s: location/namehash call failed: %s", tag, tostring(e2)))
    end
    return id
end

local function probeEntitySets(id)
    if not id then return end
    local valid = {}
    for s = 0, 255 do
        if call("INTERIOR::_IS_INTERIOR_ENTITY_SET_VALID", "i32,u32->b", id, s) == true then
            table.insert(valid, s)
        end
    end
    local parts = {}
    for _, s in ipairs(valid) do
        local on = call("INTERIOR::IS_INTERIOR_ENTITY_SET_ACTIVE", "i32,u32->b", id, s)
        table.insert(parts, string.format("%d(%s)", s, on == true and "on" or "off"))
    end
    say(string.format("probe interior %d: %d valid entity set(s): %s", id, #valid, table.concat(parts, ", ")))
    -- what is in each set (count; signature is a guess, logged on failure)
    for _, s in ipairs(valid) do
        local n, err = call("INTERIOR::_GET_ENTITIES_OF_INTERIOR_ENTITY_SET", "i32,u32->i32", id, s)
        say(string.format("probe set %d: %s (%s)", s, tostring(n), tostring(err or "ok")))
    end
end

local function noteInterior(iid)
    if iid and iid ~= 0 then discovered[iid] = true end
end

-- Entity sets are only meaningful once the interior has streamed in (ready). Scan each discovered
-- interior the moment it becomes ready, so standing at the room 06 door is enough.
local function scanReadySets()
    for iid in pairs(discovered) do
        if not setsScanned[iid] and call("INTERIOR::IS_INTERIOR_READY", "i32->b", iid) == true then
            setsScanned[iid] = true
            say(string.format("probe: interior %d ready — scanning its entity sets", iid))
            probeEntitySets(iid)
        end
    end
end

local function probeDoors()
    for _, name in ipairs(DOOR_CANDIDATES) do
        local h = vise.mm3_64(name)
        local door, err = call("OBJECT::_GET_DOOR_FROM_HASH", "u64->h", h)
        if err then
            say(string.format("probe door '%s': %s", name, tostring(err)))
        elseif door == nil or door == false or tonumber(door) == 0 then
            say(string.format("probe door '%s' (%s): no handle — door not loaded (stand at it)", name, hex(h)))
        else
            local locked = call("OBJECT::_IS_LOCKED_DOOR", "h->b", door)
            local closed = call("OBJECT::IS_DOOR_CLOSED", "h->b", door)
            say(string.format("probe door '%s' (%s): handle=%s locked=%s closed=%s", name, hex(h), tostring(door), tostring(locked), tostring(closed)))
        end
    end
end

local function probeIpls()
    for _, name in ipairs(IPL_CANDIDATES) do
        local on, err = call("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(name))
        if on == true then
            say(string.format("probe IPL '%s' (%s): ACTIVE", name, hex(vise.mm3_64(name))))
        elseif err then
            say(string.format("probe IPL '%s': %s", name, tostring(err)))
        end
    end
end

local function probeGroups()
    -- the original mod verifies its work with a "map-group readback" (group-name candidate:
    -- cStarletMotel). Try reading member hashes of a few candidate group names.
    for _, name in ipairs({ "cStarletMotel", "starlet_motel", "StarletMotel" }) do
        local buf = buffer.create(4 * 64)
        local ok, count = pcall(vise.native.call, "MISC::_GET_GROUP_MEMBER_HASHES", "u64,buf->i32", vise.mm3_64(name), buf)
        if ok and type(count) == "number" and count > 0 then
            local t = {}
            for i = 0, math.min(count, 64) - 1 do table.insert(t, hex(readu64(buf, i * 8))) end
            say(string.format("probe group '%s': %d member(s): %s", name, count, table.concat(t, " ")))
        else
            say(string.format("probe group '%s': %s", name, tostring(ok and "no members" or count)))
        end
    end
end

local function probeUnlocks()
    -- the game persists unlocks per GUID (MISC::_SET_UNLOCKED_FOR_GUID); check the motel's estate
    -- and property GUIDs to see whether room 06 currently reads as owned/unlocked.
    for _, g in ipairs({ { "estate", 0x25DAB739 }, { "property", 0x2BFC1C7D } }) do
        local unlocked, err = call("MISC::_GET_IS_UNLOCKED_FOR_GUID", "u64->b", g[2])
        say(string.format("probe unlock %s 0x%08X: %s", g[1], g[2], err and tostring(err) or tostring(unlocked)))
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
            say(string.format("probe entities @%s: '%s' -> %d entities (showing %d)", tag, a[1], n, shown))
            for i = 0, math.min(shown, 40) - 1 do
                local h = readu64(buf, i * 8)
                local model = call("ENTITY::GET_ENTITY_MODEL", "h->u64", h)
                say(string.format("  ent[%d] handle %s model %s", i, hex(h), model and hex(model) or "?"))
            end
            return n
        else
            say(string.format("probe entities @%s: '%s' -> %s", tag, a[1],
                ok and tostring(ret) or ("err: " .. tostring(ret))))
        end
    end
    return 0
end

-- ---------- restore ----------
local restoreDataLogged = false
local function unlockDoors()
    for _, name in ipairs(DOOR_NAMES) do
        if not unlockedDoors[name] then
            local door = call("OBJECT::_GET_DOOR_FROM_HASH", "u64->h", vise.mm3_64(name))
            if door and door ~= false and tonumber(door) ~= 0 then
                local locked = call("OBJECT::_IS_LOCKED_DOOR", "h->b", door)
                local ok, err = pcall(vise.native.call, "OBJECT::_SET_DOOR_LOCK_STATE", "h,b->", door, false)
                if ok then
                    unlockedDoors[name] = true
                    say(string.format("door '%s': was locked=%s -> unlock sent", name, tostring(locked)))
                end
            end
        end
    end
end

local iplStatusLogged = false
local toldRestored = false -- log "restored" once per approach (jasons-house told-flag pattern); reset when you leave
local function restore()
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
            local on = call("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n))
            table.insert(parts, string.format("%s=%s", n:gsub("^lo_int1_01_", ""), tostring(on)))
        end
        say("IPL status: " .. table.concat(parts, ", "))
    end
    local changed = 0
    for _, n in ipairs(BOARDED_IPLS) do
        if call("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n)) == true then
            call("STREAMING::REMOVE_IPL_HASH", "u64->", vise.mm3_64(n))
            changed += 1
        end
    end
    for _, n in ipairs(RESTORED_IPLS) do
        if call("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n)) == false then
            call("STREAMING::REQUEST_IPL_HASH", "u64->", vise.mm3_64(n))
            changed += 1
        end
    end
    unlockDoors()
    -- Log once per approach, then stay quiet while re-asserting. The game re-arms the boarded IPL
    -- between checks (its streaming system owns that content); re-removing it each cycle is the
    -- intended behaviour and keeps the boards gone across cell reloads / fast travel / relog. This
    -- mirrors jasons-house's toldOutside/toldInside flags so the log isn't spammed every 60 ticks.
    if changed > 0 and not toldRestored then
        say(string.format("restored the motel (%d change(s)); re-asserting quietly while you're nearby", changed))
        toldRestored = true
    end
end

rollback = function()
    -- re-board the site: remove the restored IPLs we requested and re-request the boarded-up ones,
    -- so toggling the mod off (Ctrl+Shift+F7/F12) returns the motel to its lost-safehouse look.
    local changed = 0
    for _, n in ipairs(RESTORED_IPLS) do
        if call("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n)) == true then
            call("STREAMING::REMOVE_IPL_HASH", "u64->", vise.mm3_64(n))
            changed += 1
        end
    end
    for _, n in ipairs(BOARDED_IPLS) do
        if call("STREAMING::IS_IPL_ACTIVE_HASH", "u64->b", vise.mm3_64(n)) == false then
            call("STREAMING::REQUEST_IPL_HASH", "u64->", vise.mm3_64(n))
            changed += 1
        end
    end
    if okUI and blipId then
        GameUI.remove_blip(blipId)
        blipId = nil
    end
    if dropPrompts then dropPrompts() end
    say(string.format("rollback: re-boarded the motel (%d change(s)); map icon + prompts removed", changed))
end

-- ---------- map icon ----------
local function makeBlip()
    if not okUI then say("map icon: game_ui.luau not found in scripts\\lib") return end
    if blipId then return end
    local style, serr = GameUI.map.style("starlet_motel_safehouse", {})
    local coords = { x = MOTEL[1], y = MOTEL[2], z = MOTEL[3] }
    local id, berr
    if style then id, berr = GameUI.map.blip(coords, { style = style, text = "Starlet Motel" }) end
    if not id then id, berr = GameUI.map.blip(coords, { text = "Starlet Motel" }) end
    if id then
        blipId = id
        say(string.format("map icon: blip %d (style %s%s)", id, tostring(style), serr and (" " .. tostring(serr)) or ""))
    else
        say("map icon: failed " .. tostring(berr))
    end
end

-- ---------- bed, wardrobe, sleep ----------
local bedPrompt, wardPrompt = nil, nil
dropPrompts = function()
    if bedPrompt then pcall(function() bedPrompt:remove() end) end
    if wardPrompt then pcall(function() wardPrompt:remove() end) end
    bedPrompt, wardPrompt = nil, nil
end

local function sleep()
    local h = call("CLOCK::GET_CLOCK_HOURS", "->i32")
    local m = call("CLOCK::GET_CLOCK_MINUTES", "->i32")
    if not h then say("sleep: could not read the clock") return end
    local nh = (h + 8) % 24
    local _, err = call("CLOCK::ADVANCE_CLOCK_TIME_TO", "i32,i32,i32->", nh, m or 0, 0)
    say(string.format("sleep: %02d:%02d -> %02d:%02d %s", h, m or 0, nh, m or 0, err and tostring(err) or "ok"))
    if okUI then GameUI.hint("STARLET MOTEL", "You slept 8 hours in room 06.", 4) end
end

-- Wardrobe: 3 outfits kept in the player's story saves (same pattern as the Jason's House mod).
local SAVE_NAME = "Starlet Motel Wardrobe"
local NONE = "0x0000000000000000"
local seenGen, outfits = -1, {}
local function encode()
    local lines = {}
    for i = 1, 3 do
        local o = outfits[i]
        if o then table.insert(lines, i .. "|" .. o.model .. "|" .. table.concat(o.items, ",")) end
    end
    return table.concat(lines, "\n")
end
local function decode(s)
    local t = {}
    for line in string.gmatch(s or "", "[^\n]+") do
        local i, model, list = string.match(line, "^(%d)|([^|]+)|(.*)$")
        if i then
            local items = {}
            for it in string.gmatch(list, "[^,]+") do table.insert(items, it) end
            t[tonumber(i)] = { model = model, items = items }
        end
    end
    return t
end
local function readSave()
    local ok, gen, payload = pcall(vise.gameui.save_get, SAVE_NAME)
    if not ok or type(gen) ~= "number" then return end
    if gen ~= seenGen then
        seenGen = gen
        outfits = decode(payload)
    end
end
local loading = nil
local function saveOutfit(slot)
    local ped = me()
    local model = ped and call("ENTITY::GET_ENTITY_MODEL", "h->u64", ped)
    local coll = call("MISC::_REQUEST_OUTFIT_COLLECTION", "->i32")
    if not (ped and model and coll) then say("wardrobe: could not copy the outfit") return end
    local items = {}
    if call("MISC::_COPY_PED_OUTFIT_TO_COLLECTION", "h,i32->b", ped, coll) then
        for i = 0, 200 do
            local it = call("VISE::_GET_OUTFIT_COLLECTION_ITEM", "i32,i32->u64", coll, i)
            if not it or it == NONE then break end
            table.insert(items, it)
        end
    end
    call("MISC::_RELEASE_OUTFIT_COLLECTION", "i32->", coll)
    if #items == 0 then say("wardrobe: the outfit copy was empty") return end
    outfits[slot] = { model = model, items = items }
    local ok, setOk, why = pcall(vise.gameui.save_set, SAVE_NAME, seenGen, encode())
    say(string.format("wardrobe: outfit %d saved (%d items), save_set %s %s", slot, #items, tostring(ok and setOk), tostring(why)))
    if okUI then GameUI.hint("WARDROBE", "Outfit " .. slot .. " kept. Save the game to keep it for good.", 4) end
end
local function wearOutfit(slot)
    local o = outfits[slot]
    local ped = me()
    if not (o and ped) then return end
    local model = call("ENTITY::GET_ENTITY_MODEL", "h->u64", ped)
    if model ~= o.model then
        if okUI then GameUI.hint("WARDROBE", "That outfit belongs to the other character.", 4) end
        return
    end
    local coll = call("MISC::_REQUEST_OUTFIT_COLLECTION", "->i32")
    if not coll then return end
    for _, it in ipairs(o.items) do
        call("MISC::_INSERT_OUTFIT_COLLECTION_ITEM", "i32,u64->b", coll, it)
    end
    local ok, taken = pcall(vise.native.call, "VISE::_LOAD_OUTFIT_COLLECTION", "i32->b", coll)
    if ok and taken then loading = { coll = coll, waited = 0, slot = slot }
    else call("MISC::_RELEASE_OUTFIT_COLLECTION", "i32->", coll) end
end
local function pollLoad(dt)
    local l = loading
    if not l then return end
    l.waited += dt
    local ok, done = pcall(function()
        l.req = l.req or vise.native.call("MISC::_GET_APPEARANCE_OF_OUTFIT_COLLECTION", "i32->h", l.coll)
        if not vise.native.call("MISC::_HAS_OUTFIT_REQUEST_LOADED", "h->b", l.req) then return false end
        vise.native.call("INVENTORY::_APPLY_INVENTORY_ITEM_TO_PED", "h,h,b->b", me(), l.req, false)
        return true
    end)
    if ok and not done and l.waited <= 5 then return end
    pcall(vise.native.call, "MISC::_RELEASE_OUTFIT_COLLECTION", "i32->", l.coll)
    loading = nil
end
local function openWardrobe()
    if not okUI then return end
    local rows, acts = {}, {}
    for i = 1, 3 do
        table.insert(rows, outfits[i] and ("Wear outfit " .. i) or { text = "Empty " .. i, enabled = false })
        table.insert(acts, function() wearOutfit(i) end)
    end
    for i = 1, 3 do
        table.insert(rows, "Save as outfit " .. i)
        table.insert(acts, function() saveOutfit(i) end)
    end
    table.insert(rows, "Leave"); table.insert(acts, function() end)
    local ok, why = GameUI.menu(rows, { on_select = function(index) local f = acts[index]; if f then f() end end })
    if not ok then say("wardrobe list failed: " .. tostring(why)) end
end

local function keepPrompts()
    if not okUI then return end
    if BED_SPOT and not (bedPrompt and bedPrompt:exists()) then
        bedPrompt = GameUI.prompt_at(BED_SPOT[1], BED_SPOT[2], BED_SPOT[3], "SLEEP", function() sleep() end)
    end
    if WARDROBE_SPOT and not (wardPrompt and wardPrompt:exists()) then
        wardPrompt = GameUI.prompt_at(WARDROBE_SPOT[1], WARDROBE_SPOT[2], WARDROBE_SPOT[3], "WARDROBE", function() openWardrobe() end)
    end
end

-- ---------- probe runner ----------
-- Extracted so it can fire automatically on approach AND be re-run manually (F8) while the
-- player stands right at the room-06 door (the autosave spawn is ~97 m out — too far for door
-- props / boards to stream in, so the auto-probe at spawn sees nothing).
local function runProbe(x, y, z)
    say(string.format("probe: player at %.2f, %.2f, %.2f (motel ref %.0f, %.0f)", x, y, z, MOTEL[1], MOTEL[2]))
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
    say(string.format("probe: %d interior(s) discovered. Stand at the room 06 door and press F8 to re-probe up close.", n))
end

-- ---------- main tick ----------
local tick, wasNear, probed = 0, false, false
say("v0.4.2 loaded (probe " .. tostring(PROBE) .. "). GameUI " .. (okUI and "found" or "NOT found")
    .. ". Walk to the Starlet Motel (Port Gellhorn, ~" .. tostring(MOTEL[1]) .. ", " .. tostring(MOTEL[2])
    .. ") with a post-Chapter-2 save.")

vise.on_tick(function(dt: number)
    for _ = 1, 8 do
        local line = table.remove(queue, 1)
        if not line then break end
        vise.log(line)
    end
    if okUI then GameUI.update() end
    checkKeys()
    pollLoad(dt)
    if not ENABLED then return end
    readSave()
    local x, y, z = myPos()
    if not x then return end
    if pendingProbe then
        pendingProbe = false
        if PROBE then
            runProbe(x, y, z)
        else
            say("F8 ignored: this is the restore build (probe off).")
        end
    end
    local dx, dy, dz = x - MOTEL[1], y - MOTEL[2], z - MOTEL[3]
    local near = dx * dx + dy * dy + dz * dz <= NEAR * NEAR
    if not near then
        if wasNear then
            probed = false
            toldRestored = false -- re-announce if the player comes back (jasons-house resets its told flags here too)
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
    if not PROBE then
        if OWN_MAP_ICON and not blipId then makeBlip() end
        keepPrompts()
    end
end)