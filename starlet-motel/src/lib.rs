// SPDX-License-Identifier: GPL-3.0-or-later
//! Starlet Motel safehouse: the PengVIn package for Linux.
//!
//! The mod itself is the Luau script in `scripts/`, which VISE (the script host mod) stages and runs.
//! This library is only the bridge that tells VISE where the script folder is: there is no native
//! plugin, so the spec carries no init/shutdown functions (the same shape as the Jason's House mod).
//! `mod.toml` declares `requires = ["vise"]`, so VISE loads first and the registration events
//! emitted here are not missed.

use vise_bridge::{GenericViseMod, ViseBridgeSpec};

struct StarletMotelSpec;

impl ViseBridgeSpec for StarletMotelSpec {
    const NAME: &'static str = "starlet-motel";
}

pengvin_mod::declare_mod!(GenericViseMod<StarletMotelSpec>);