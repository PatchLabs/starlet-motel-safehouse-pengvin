# Third-party

| Component | Where | Source | License |
|---|---|---|---|
| VISE (VI Script Extender) — the Luau runtime this mod's scripts run through | installed separately as the `vise` host mod | https://github.com/letilav0/VISE | MIT |
| VISE ABI + clean-room compatibility headers (vendored) | `vise-bridge/sdk/` | https://github.com/letilav0/VISE | MIT (full text: `LICENSE-VISE-MIT.txt`) |
| `vise-bridge` Rust glue — connects a PengVIn-ABI mod `.so` to the VISE host | `vise-bridge/src/` | Derived from gw1337's community `vise-bridge` crate (https://git.gtahub.st/pengvin-community/pengvin-community-mods, `vise-bridge/src/lib.rs`): same `Cargo.toml` header and shared function names, adapted and trimmed for this mod | GPL-3.0-or-later (the upstream crate's licence, stated in its `Cargo.toml` header and mirrored in `vise-bridge/Cargo.toml`) |
| `pengvin-mod` SDK — PengVIn native mod ABI crate (vendored) | `sdk/pengvin-mod/` | Byte-identical copy of `crates/pengvin-mod` from the PengVIn core repo (official home on Radicle, node `z2K8fticzSEZb5PF9YDFk2GHY3V3b`) | GPL-3.0-or-later (the upstream workspace licence the crate inherits via `license.workspace`; the crate ships no separate licence file — this repo's root `LICENSE` is the GPL-3.0 text) |
| `jh-savepack` + its C source — save decrypt/encrypt packer | `tools/`, `tools/source/` | C port chain, all GPL-3.0: Save Garage by NotHGM (https://github.com/NotHGM/save-garage) and Astra XO by JazzBuzz (https://github.com/jazzbuzz/astraxo-gta6-save-editor) → the packer (`engine/xbox_crypt.py`) of the GTA6SaveEditor Xbox (VODKA) edition fork (https://github.com/quzopl/astraxo-gta6-save-editor) → extralifemike's Windows C port in Jason's House (https://github.com/extralifemike/jasons-house-safehouse, `JasonsHouse-Tools/source/jh_savepack.c`) → this repo's Linux port of it (`tools/source/jh_savepack.c` + `jh_call_x64.S`) | GPL-3.0-or-later (full text: `tools/LICENSE-GPL-3.0.txt`) |
| Jason's House (extralifemike) — nothing is vendored from or adapted into this repo's code; `tools/Own-StarletMotel.py` is an independent implementation built on the community save-format facts credited above and our own analysis of the Starlet Motel | — | https://github.com/extralifemike/jasons-house-safehouse by extralifemike | repo has no root licence file; per its README GPL-3.0 is scoped specifically to `jh-savepack` (the packer base credited in the row above; licence text at `JasonsHouse-Tools/LICENSE-GPL-3.0.txt`), not to the rest of the repo |

This project's own code is GPL-3.0-or-later (see `LICENSE`). It links the vendored `pengvin-mod`
SDK and the GPL-3.0 `vise-bridge` glue credited above, and ships the GPL-3.0 `jh-savepack` tool,
so the repository and its built `libstarlet_motel.so` are distributed under GPL-3.0-or-later as a
whole; the vendored VISE headers remain MIT per their own notice.

This project contains no game files and no publisher assets. You need your own copy of
the title. Offline single-player only.
