# Starlet Motel Safehouse — PengVIn port (Linux)

An independent PengVIn/VISE implementation of the idea behind sjackp's **Checking Out — Restored
Starlet Motel Safehouse from Chapter 2** (a Windows/Vodka native mod): after Chapter 2 the Starlet
Motel in Port Gellhorn is boarded up and room 06 is lost as a safehouse. This mod aims to restore
the motel and give room 06 back to Jason and Lucia on Linux, through [PengVIn](https://github.com/PatchLabs)'s
mod host and [VISE](https://github.com/letilav0/VISE) (the Luau scripting runtime).

**This is not a code port.** The original's source is not public and is all-rights-reserved; its
author was not asked to copy anything. This repo re-implements the documented behavior from
scratch. The original mod is credited as the concept and behavior reference; game-data names
(door names, group-name candidates) observed in its public release are used only as identifiers
to query the game, never as code.

## Status: v0.4.0 — restore build (real IPL names, mined offline)

The restore is no longer guesswork. Using `vicerpf` (the RPF9 tool the 2-garages mod ships) plus the
public **ViceViewerVI name list** (~1M names, fetched once — no RAM-heavy package scan), the motel's
actual state IPLs were identified from the game's own data:

- **Motel area = `lo_int1_01`** (confirmed: the same area holds `motelroad_01..04` and
  `cover_prefab_dmg_motel_bathroom_06`).
- **Boarded-up look = `lo_int1_01_boarded_windows`** IPL; **restored look =
  `lo_int1_01_intact_windows`**; `const_closed` / `const_open` are the shut/open states.
- `restore()` removes the boarded IPLs and requests the restored ones (the Jason's House
  remove-if-active / request-if-inactive pattern), unlocks the doors, and adds the map icon / bed /
  wardrobe. A one-time **IPL status readout** is logged for verification. `Ctrl+Shift+F7`/`F12`
  toggles off and **re-boards** the site (rollback implemented).

Earlier discovery (offline, from the game files and a decrypted save):

- **Estate identified**: the Starlet Motel is realestate estate `0x25DAB739`, property hash
  `0x2BFC1C7D`, gameshape `RE_StarletMotel` (story000.rpf `98b264c880a63667.rpf/01790436cb326308.zmt`;
  the kid-hash = joaat(gameshape) pattern was verified across estates). In a post-Chapter-2 save its
  ownership flag (`0x67d26872`) is 0 — the lost-safehouse state the restore targets. The
  save-ownership route (flip the flag + add the inventory property, as the Jason's House tool does)
  has everything it needs.
- **Coordinates verified**: the estate's 7 entity placements put the building at X -5336…-5363,
  Y 3468…3483, z ≈ 66; the two flag=01 placements (-5355.67, 3483.02) and (-5353.42, 3480.20) are
  the door candidates (room 06 / reception). The probe's reference point and spot list come from
  these.
- Motel cell: `levels.rpf` cell `6641e8c94cb56c67` (zone group `0xD3B6DB7E`, Y 3453–3497).
- Map-location entities: `CustomEntity34_5468`, `_96780`, `_100355`, `_100387`, `_101773`–`_101787`.
- Story/ambient names: gameshape `ambientinteraction_starletmotel`, conditions
  `IsInsidePrtGellhornMotel(Estate)`, reception leaflets (`GellhornMotelReception*Leaflet`),
  ped paths `lo_int1_01_starlet_motel_cat_*`.
- **Resolved in v0.4.0** (offline via vicerpf + the ViceViewerVI name list): the boarded/restored
  IPL names (`lo_int1_01_boarded_windows` → `lo_int1_01_intact_windows`). Still open: door *object*
  handles (the realestate placement hashes are internal ids with no name; door unlock currently relies
  on the guessed names and may be a no-op), interior entity-set hashes, and exact bed/wardrobe spots
  (the script's SLEEP/WARDROBE prompt fallback covers the safehouse function meanwhile).

The first two in-game probe runs fixed the interior ids and the ownership state:

| interior id | where probed | meaning |
|---|---|---|
| `222977` | building centre (-5350, 3478) | main motel interior |
| `428545` | both flag=01 door spots | **room 06 / reception interior** (the safehouse room) |
| `374273` | spot1 (-5362.8, 3482.7) | a side/upper interior |
| `275969` | spot6/7 (-5274, 3532) | pool / back lot |

v0.2.0 (run standing ~97 m out) confirmed: interior `428545` streams in (`ready=true`), and the
estate/property GUIDs read **unowned** live (`MISC::_GET_IS_UNLOCKED_FOR_GUID` → estate `0x25dab739`
false, property `0x2bfc1c7d` false) — the lost-safehouse state. It also showed the script-side
restore data can't be guessed: the door-name candidates returned no handle (the player was too far
for the door *props* to stream, and/or the game's door names differ), `_IS_INTERIOR_ENTITY_SET_VALID`
by index found nothing (entity sets are keyed by **hash**, as the Jason's House mod uses), and none
of the guessed IPL names were active. Getting those needs in-game enumeration
(`ENTITY::_GET_ENTITIES_NEAR_POINT`, `MISC::_GET_ALL_ESTATES`, …) or the RPF name list.

**Ownership route (built).** The save-ownership tool `tools/Own-StarletMotel.py` flips the estate
flag and adds the property to the inventory, so the game treats the motel as an owned safehouse —
the same mechanism the Jason's House tool uses. See [Own-StarletMotel](#own-starletmotel) below.

Once the probe/enumeration data is in, the visual restore completes: boards/tape off, restored motel
IPLs on, room 06 + reception entity sets on, doors unlocked, pool, outside lights 18:00–06:00, sign
always lit — on top of the safehouse function (map icon, bed/sleep +8 h, wardrobe 3 outfits) the
script already provides as a fallback when the property is not owned.

## Install

Requires PengVIn with the `vise` mod installed and enabled.

```sh
./install.sh          # builds if needed, copies into ~/.local/share/PengVIn/mods/starlet-motel
```

Or manually: copy `starlet-motel/mod.toml`, `libstarlet_motel.so` (from `target/quick/`) and
`starlet-motel/scripts/` into `~/.local/share/PengVIn/mods/starlet-motel/`.

Start the game, load a **post-Chapter-2 save**, and walk to the Starlet Motel (Port Gellhorn,
building centre ≈ X -5350, Y 3478 — the verified estate centre). VISE logs the mod's
lines (`Starlet Motel: ...`); in the probe build they are discovery output.

## Controls

| Keys | What they do |
| --- | --- |
| **Ctrl+Shift+F7** | Toggle the mod on/off |
| **Ctrl+Shift+F12** | Turn the mod off for the session (the original: until the next save load). Turn it off, **save**, quit, then remove — the safehouse icon goes away with it |

## Build from source

```sh
cargo build --profile quick   # produces target/quick/libstarlet_motel.so
```

The workspace vendors the two build dependencies (`sdk/pengvin-mod` — the PengVIn native-mod ABI,
and `vise-bridge` — the registration bridge to VISE), so it builds standalone with a Rust 1.100.x
toolchain. The `.so` is only a bridge that tells VISE where `scripts/` is; there is no native
plugin code (same shape as the Jason's House PengVIn package).

## Own-StarletMotel

`tools/Own-StarletMotel.py` restores the motel in a story save so the game's own safehouse system
recognises it — the same approach the Jason's House ownership tool uses. It changes exactly two
things in the save you pick:

1. adds the motel to Lucia's inventory as an owned property (`0x2bfc1c7d` under `property_storage`;
   the motel has no parking/garage containers, unlike Jason's house), and
2. flips the motel's estate entry (`0x25dab739`) ownership flag (`0x67d26872`) from 0 to 1.

```sh
python3 tools/Own-StarletMotel.py            # list your saves, pick one
python3 tools/Own-StarletMotel.py --yes      # newest save that doesn't own the motel
```

It is **safe and reversible**: the game must be closed; it backs up every save first
(`~/Documents/StarletMotel-backups/`), decrypts with `jh-savepack` (using your own
`game_scarlett_master.exe`), and writes the result as a NEW version (`v<N+1>`) next to the old one —
delete that folder (or restore the backup) to undo. Adapted from the GPL-3.0 Jason's House tool
(`tools/LICENSE-GPL-3.0.txt`, `tools/source/` has the `jh-savepack` C source).

> Ownership makes the game treat the motel as your safehouse. Whether it also re-renders the
> boarded-up exterior is being confirmed in game; the visual restore (boards/tape off, lights,
> doors, pool) is completed by the script once the probe/enumeration data is filled in.

## Repo layout

```
Cargo.toml                  workspace root (sdk + vise-bridge + starlet-motel)
sdk/pengvin-mod/            vendored PengVIn mod ABI crate
vise-bridge/                vendored VISE registration bridge crate
starlet-motel/
  mod.toml                  PengVIn mod manifest (requires = ["vise"])
  src/lib.rs                17-line bridge (GenericViseMod, NAME = "starlet-motel")
  scripts/starlet_motel_safehouse.luau   the mod: probe + restore + safehouse
tools/
  Own-StarletMotel.py       save-ownership tool (estate flag + inventory property)
  jh-savepack, source/      GPL-3.0 save packer (decrypt/encrypt with your game exe)
install.sh / uninstall.sh
```

## Credits

- **sjackp** — original *Checking Out* mod (concept, documented behavior, removal procedure).
- **VISE** (letilav0) and **PengVIn** — the Linux mod host and Luau runtime this ports through.
- The **Jason's House** PengVIn mod and its `Own-JasonsHouse` tool — the reference save format,
  restore pattern and ownership mechanism this ports (GPL-3.0).
- **vicerpf** (0x000NULL / Ethan Aldrich) and the ViceViewerVI / OpenVI-CE public name lists —
  game-data discovery tooling.
- Fan-map coordinates for Port Gellhorn from gta6safehouse.com (CC BY 4.0).

## License

GPL-3.0-or-later (see `LICENSE`). This project is independent and has no affiliation with
Rockstar Games or Take-Two Interactive.