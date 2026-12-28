#!/bin/sh
# Install the Starlet Motel safehouse mod into PengVIn's mods folder.
set -e
cd "$(dirname "$0")"

MODS="$HOME/.local/share/PengVIn/mods"
DEST="$MODS/starlet-motel"
SO="target/quick/libstarlet_motel.so"

# Always build: cargo is a no-op when the crate is already up to date, and
# reusing a stale target/quick/*.so would install yesterday's code.
echo "==> building $SO (cargo build --profile quick)"
cargo build --profile quick
[ -f "$SO" ] || { echo "build failed: $SO missing"; exit 1; }

echo "==> installing into $DEST"
mkdir -p "$DEST"
cp starlet-motel/mod.toml "$DEST/mod.toml"
cp "$SO" "$DEST/libstarlet_motel.so"
rm -rf "$DEST/scripts"
cp -r starlet-motel/scripts "$DEST/scripts"

# Make sure the mod is enabled in PengVIn's state. The entry belongs to the
# [enabled] section wherever it sits in the file: an existing "starlet-motel = ..."
# line there is switched to true, otherwise the entry is inserted directly
# below the [enabled] header so it stays in that section even when more sections
# follow. A fresh [enabled] section is appended only if the file has none.
STATE="$MODS/.pengvin/state.toml"
if [ -f "$STATE" ]; then
    TMP="$STATE.tmp"
    awk -v mod="starlet-motel" '
        /^\[enabled\]/ {
            if (insec && !found) print mod " = true"
            insec = 1; found = 0; seen = 1
            print
            next
        }
        /^\[/ {
            if (insec && !found) print mod " = true"
            insec = 0
            print
            next
        }
        insec && $0 ~ "^" mod "[ \t]*=" {
            print mod " = true"
            found = 1
            next
        }
        { print }
        END {
            if (insec && !found) print mod " = true"
            if (!seen) print "\n[enabled]\n" mod " = true"
        }
    ' "$STATE" > "$TMP"
    mv "$TMP" "$STATE"
fi

echo "==> installed. Start the game, load a post-Chapter-2 save and walk to the Starlet Motel."
echo "    VISE log lines start with '[Starlet Motel]'."