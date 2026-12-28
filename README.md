# Starlet Motel Safehouse — PengVIn port (Linux)

Restores the Starlet Motel in Port Gellhorn as a working safehouse (room 06) for Jason and Lucia
after Chapter 2, on Linux through [PengVIn](https://radicle.network/nodes/iris.radicle.network/rad%3Az2K8fticzSEZb5PF9YDFk2GHY3V3b) and
[VISE](https://github.com/letilav0/VISE) (the Luau scripting runtime).

In a post-Chapter-2 save the motel is boarded up and room 06 is lost. Two pieces work together:
the script clears the boarded-up look and unlocks the doors, while the ownership tool hands the
property back to your save so the game's own safehouse system provides it — map icon, bed,
wardrobe and exterior lighting — for both characters.

## How it works

- **Ownership (save edit):** `tools/Own-StarletMotel.py` flips the motel's estate ownership flag and
  adds the property to your inventory, so the game treats it as your native safehouse — its own map
  icon, bed, wardrobe, exterior lighting and interior then work.
- **Visual restore (script):** near the motel the script swaps the boarded-up IPL state for the
  restored one (`lo_int1_01_boarded_windows` → `lo_int1_01_intact_windows`), so the boards and tape
  come off and the windows are intact, and unlocks the motel's doors. It only acts on saves where
  the boarded-up state is actually present, holds off while a story mission is running, and
  re-asserts while you're nearby, so it survives cell reloads, fast travel and relogs.
- **Safehouse function:** comes from the game itself — once the tool has handed the property back,
  the native safehouse system provides the map icon, bed, wardrobe and lighting. The script adds
  none of these itself.

## Disabling & removal

The mod has no hotkeys. To turn it off, disable it in PengVIn's mod list (or set `ENABLED = false`
at the top of `starlet-motel/scripts/starlet_motel_safehouse.luau`). To remove the script: disable
it, **save**, quit, then run `./uninstall.sh`. The save edit is independent of the script — the
game keeps the motel as your property until you restore the backup the tool took (see
[Own-StarletMotel](#own-starletmotel) below).

## Install

Requires PengVIn with the `vise` mod installed and enabled.

```sh
./install.sh          # builds if needed, copies into ~/.local/share/PengVIn/mods/starlet-motel
```

PengVIn's Mod Browser installs only `starlet-motel/` (the script) — the ownership tool is not part
of a Browse install; run it from a clone of this repo.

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
(`0x67d26872`) from 0 to 1. It only works on post-Chapter-2 saves (motel boarded up, room 06
lost); on anything else it stops with a clear message and writes nothing.

```sh
python3 tools/Own-StarletMotel.py            # list your saves, pick one
python3 tools/Own-StarletMotel.py --yes      # newest save that doesn't own the motel
```

**Safe and reversible:** the game must be closed; it backs up every save first
(`~/Documents/StarletMotel-backups/`), decrypts with `jh-savepack` (using your own
`game_scarlett_master.exe`), and writes the result as a NEW version next to the old one. To undo,
restore that backup — don't delete the version folders by hand: PengVIn prunes older versions on
launch, so removing the new folder after a launch can empty the save slot.
The tool is an independent implementation; the save packer is this repo's Linux C
port of the GPL-3.0 packer base from Jason's House
(`tools/LICENSE-GPL-3.0.txt`; `tools/source/` holds the `jh-savepack` C source). If `jh-savepack`
is missing, the tool builds it from `tools/source/`, which needs a C compiler (`cc`, `gcc` or
`clang`).

## Repo layout

```
Cargo.toml                  workspace root (sdk + vise-bridge + starlet-motel)
sdk/pengvin-mod/            vendored PengVIn mod ABI crate
vise-bridge/                vendored VISE registration bridge crate
starlet-motel/
  mod.toml                  PengVIn mod manifest (requires = ["vise"])
  src/lib.rs                bridge (GenericViseMod, NAME = "starlet-motel")
  scripts/starlet_motel_safehouse.luau   the mod: IPL restore + door unlock
tools/
  Own-StarletMotel.py       save-ownership tool (estate flag + inventory property)
  jh-savepack, source/      GPL-3.0 save packer (decrypt/encrypt with your game exe)
THIRD-PARTY.md              bundled-component licences
install.sh / uninstall.sh
```

## Credits

- **Jason's House** safehouse mod by extralifemike
  ([jasons-house-safehouse](https://github.com/extralifemike/jasons-house-safehouse)) — the
  safehouse-restore pattern this mod follows, and the source of the save packer shipped here as
  `jh-savepack` + `tools/source/`: a C port of the packer from
  [GTA6SaveEditor, Xbox (VODKA) edition](https://github.com/quzopl/astraxo-gta6-save-editor),
  based on [Astra XO](https://github.com/jazzbuzz/astraxo-gta6-save-editor) by JazzBuzz and
  [Save Garage](https://github.com/NotHGM/save-garage) by NotHGM — GPL-3.0 like the original
  (`tools/LICENSE-GPL-3.0.txt`); the Linux port of it is this repo's own work. This repo's
  `tools/Own-StarletMotel.py` is an independent implementation and uses no code from that project.
- **VISE** by letilav0 ([github.com/letilav0/VISE](https://github.com/letilav0/VISE), MIT) — the
  Luau runtime this runs through; its clean-room compatibility headers are vendored under
  `vise-bridge/sdk` (notice: `LICENSE-VISE-MIT.txt`).
- **PengVIn** — the Linux mod host (official repo on Radicle).

See [THIRD-PARTY.md](THIRD-PARTY.md) for the full component list.

## License

GPL-3.0-or-later (see `LICENSE`; bundled components: [THIRD-PARTY.md](THIRD-PARTY.md)). This
project is independent and has no affiliation with Rockstar Games or Take-Two Interactive.