# Third-party

| Component | Where | Source | License |
|---|---|---|---|
| VISE (VI Script Extender) — the Luau runtime this mod's scripts run through | installed separately as the `vise` host mod | https://github.com/letilav0/VISE | MIT |
| VISE ABI + clean-room compatibility headers (vendored) | `vise-bridge/sdk/` | https://github.com/letilav0/VISE | MIT (full text: `LICENSE-VISE-MIT.txt`) |
| `pengvin-mod` SDK — PengVIn native mod ABI crate (vendored) | `sdk/pengvin-mod/` | PengVIn mod SDK (official home on Radicle; community mirror https://git.gtahub.st/giritsu/pengvin-community-mods) | GPL-3.0-or-later |
| `jh-savepack` + its C source — save decrypt/encrypt packer | `tools/`, `tools/source/` | C port chain, all GPL-3.0: Save Garage by NotHGM (https://github.com/NotHGM/save-garage) and Astra XO by JazzBuzz (https://github.com/jazzbuzz/astraxo-gta6-save-editor) → the packer (`engine/xbox_crypt.py`) of the GTA6SaveEditor Xbox (VODKA) edition fork (https://github.com/quzopl/astraxo-gta6-save-editor) → extralifemike's Jason's House port (https://github.com/extralifemike/jasons-house-safehouse, `JasonsHouse-Tools/`) → this repo's `tools/source/jh_savepack.c` | GPL-3.0-or-later (full text: `tools/LICENSE-GPL-3.0.txt`) |
| Jason's House safehouse save format and ownership pattern — documentation and concept only, no code vendored from it | — | https://github.com/extralifemike/jasons-house-safehouse by extralifemike | GPL-3.0 |

This project's own code is GPL-3.0-or-later (see `LICENSE`). It links the vendored `pengvin-mod`
SDK and ships the GPL-3.0 `jh-savepack` tool, so the repository and its built `libstarlet_motel.so`
are distributed under GPL-3.0-or-later as a whole; the vendored VISE headers remain MIT per their
own notice.

This project contains no game files and no publisher assets. You need your own copy of
the title. Offline single-player only.
