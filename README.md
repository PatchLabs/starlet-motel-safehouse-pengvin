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

## Status: v0.2.0 — discovery/probe build

The package runs and probes the game world; the restore tables (IPL names, entity sets, bed and
wardrobe spots) are still being filled from data discovery:

- `vicerpf` (RPF9 tool) + its `names build` list to name the game's archives and interiors,
- an in-game probe script (this one) that logs the motel's interior id, entity sets, doors
  (`room 06`, `reception adjacent door`), map-group readback and IPL-name candidates.

Data discovery so far (offline, from the game files and a decrypted save):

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
- Still needed from the in-game probe: entity-set ids + dirty/clean states, door handles,
  boarded/restored IPL names, group members, bed/wardrobe spots.

First in-game probe (v0.1.0, player ~60 m outside so nothing streamed in) already fixed the
interior ids:

| interior id | where probed | meaning |
|---|---|---|
| `222977` | building centre (-5350, 3478) | main motel interior |
| `428545` | both flag=01 door spots | **room 06 / reception interior** (the safehouse room) |
| `374273` | spot1 (-5362.8, 3482.7) | a side/upper interior |
| `275969` | spot6/7 (-5274, 3532) | pool / back lot |

Doors returned empty handles only because the door entities were not streamed at that distance;
v0.2.0 rescans entity sets and doors as each interior becomes ready, so standing at the room-06
door is enough. The estate/property GUID unlock state (`MISC::_GET_IS_UNLOCKED_FOR_GUID`) and the
IPL-name candidates are probed too.

Once the probe data is in, the restore path activates: boards/tape IPLs off, restored motel IPLs
on, room 06 + reception entity sets on, doors unlocked, pool, outside lights 18:00–06:00, sign
always lit, safehouse map icon, bed (sleep +8 h) and wardrobe (3 outfits per character, kept in
the story save) — the same feature set the original documents.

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

## Repo layout

```
Cargo.toml                  workspace root (sdk + vise-bridge + starlet-motel)
sdk/pengvin-mod/            vendored PengVIn mod ABI crate
vise-bridge/                vendored VISE registration bridge crate
starlet-motel/
  mod.toml                  PengVIn mod manifest (requires = ["vise"])
  src/lib.rs                17-line bridge (GenericViseMod, NAME = "starlet-motel")
  scripts/starlet_motel_safehouse.luau   the mod: probe + restore + safehouse
install.sh / uninstall.sh
```

## Credits

- **sjackp** — original *Checking Out* mod (concept, documented behavior, removal procedure).
- **VISE** (letilav0) and **PengVIn** — the Linux mod host and Luau runtime this ports through.
- **vicerpf** (0x000NULL / Ethan Aldrich) and the ViceViewerVI / OpenVI-CE public name lists —
  game-data discovery tooling.
- Fan-map coordinates for Port Gellhorn from gta6safehouse.com (CC BY 4.0).

## License

GPL-3.0-or-later (see `LICENSE`). This project is independent and has no affiliation with
Rockstar Games or Take-Two Interactive.