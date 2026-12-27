# Starlet Motel Safehouse — PengVIn port (Linux)

Restores the Starlet Motel in Port Gellhorn as a working safehouse (room 06) for Jason and Lucia
after Chapter 2, on Linux through [PengVIn](https://github.com/PatchLabs) and
[VISE](https://github.com/letilav0) (the Luau scripting runtime).

In a post-Chapter-2 save the motel is boarded up and room 06 is lost. This mod clears the
boarded-up look, unlocks the doors, and gives the motel back as a safehouse — map icon, bed
(sleep +8 h) and wardrobe (3 outfits) — for both characters.

## How it works

- **Ownership (save edit):** `tools/Own-StarletMotel.py` flips the motel's estate ownership flag and
  adds the property to your inventory, so the game treats it as your native safehouse — its own map
  icon, exterior lighting and interior then work.
- **Visual restore (script):** near the motel the script swaps the boarded-up IPL state for the
  restored one (`lo_int1_01_boarded_windows` → `lo_int1_01_intact_windows`), so the boards and tape
  come off and the windows are intact. It re-asserts this while you're nearby, so it survives cell
  reloads, fast travel and relogs.
- **Safehouse function:** bed/sleep and wardrobe prompts at room 06 (also the fallback when the
  property isn't owned).

## Controls

- **Ctrl+Shift+F7** — toggle the mod on/off (turning it off re-boards the site).
- **Ctrl+Shift+F12** — turn the mod off for the session. To remove it cleanly: turn it off,
  **save**, quit, then uninstall — the safehouse icon goes away with it.

## Install

Requires PengVIn with the `vise` mod installed and enabled.

```sh
./install.sh          # builds if needed, copies into ~/.local/share/PengVIn/mods/starlet-motel
```

Run the ownership tool once (game closed), then load a **post-Chapter-2 save** and walk to the
Starlet Motel (Port Gellhorn, building centre ≈ X -5350, Y 3478).

## Build from source

```sh
cargo build --profile quick   # produces target/quick/libstarlet_motel.so
```

The workspace vendors its two build dependencies (`sdk/pengvin-mod`, `vise-bridge`), so it builds
standalone with a Rust 1.100.x toolchain. The `.so` is only a bridge that tells VISE where
`scripts/` lives — there is no native plugin code.

## Own-StarletMotel

`tools/Own-StarletMotel.py` restores the motel in a story save so the game's own safehouse system
recognises it. It changes exactly two things: adds the motel to Lucia's inventory as an owned
property (`0x2bfc1c7d`), and flips the motel's estate entry (`0x25dab739`) ownership flag
(`0x67d26872`) from 0 to 1.

```sh
python3 tools/Own-StarletMotel.py            # list your saves, pick one
python3 tools/Own-StarletMotel.py --yes      # newest save that doesn't own the motel
```

**Safe and reversible:** the game must be closed; it backs up every save first
(`~/Documents/StarletMotel-backups/`), decrypts with `jh-savepack` (using your own
`game_scarlett_master.exe`), and writes the result as a NEW version next to the old one — delete
that folder (or restore the backup) to undo. The save packer is adapted from the GPL-3.0 Jason's
House tool (`tools/LICENSE-GPL-3.0.txt`; `tools/source/` holds the `jh-savepack` C source).

## Repo layout

```
Cargo.toml                  workspace root (sdk + vise-bridge + starlet-motel)
sdk/pengvin-mod/            vendored PengVIn mod ABI crate
vise-bridge/                vendored VISE registration bridge crate
starlet-motel/
  mod.toml                  PengVIn mod manifest (requires = ["vise"])
  src/lib.rs                bridge (GenericViseMod, NAME = "starlet-motel")
  scripts/starlet_motel_safehouse.luau   the mod: restore + safehouse
tools/
  Own-StarletMotel.py       save-ownership tool (estate flag + inventory property)
  jh-savepack, source/      GPL-3.0 save packer (decrypt/encrypt with your game exe)
install.sh / uninstall.sh
```

## Credits

- **Jason's House** PengVIn mod and its `Own-JasonsHouse` tool — the GPL-3.0 save format, restore
  pattern and ownership mechanism this builds on (`tools/` ships the adapted `jh-savepack`, GPL-3.0).
- **VISE** (letilav0) and **PengVIn** — the Linux mod host and Luau runtime this runs through.

## License

GPL-3.0-or-later (see `LICENSE`). This project is independent and has no affiliation with
Rockstar Games or Take-Two Interactive.