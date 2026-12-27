#!/bin/sh
# Install the Starlet Motel safehouse mod into PengVIn's mods folder.
set -e
cd "$(dirname "$0")"

MODS="$HOME/.local/share/PengVIn/mods"
DEST="$MODS/starlet-motel"
SO="target/quick/libstarlet_motel.so"

if [ ! -f "$SO" ] && [ -f starlet-motel/libstarlet_motel.so ]; then
    SO="starlet-motel/libstarlet_motel.so"   # prebuilt copy shipped in the repo
elif [ ! -f "$SO" ]; then
    echo "==> building $SO (cargo build --profile quick)"
    cargo build --profile quick
fi
[ -f "$SO" ] || { echo "build failed: $SO missing"; exit 1; }

echo "==> installing into $DEST"
mkdir -p "$DEST"
cp starlet-motel/mod.toml "$DEST/mod.toml"
cp "$SO" "$DEST/libstarlet_motel.so"
rm -rf "$DEST/scripts"
cp -r starlet-motel/scripts "$DEST/scripts"

# Make sure the mod is enabled in PengVIn's state (vise must be enabled too).
STATE="$MODS/.pengvin/state.toml"
if [ -f "$STATE" ]; then
    if grep -q '^starlet-motel' "$STATE" 2>/dev/null; then
        sed -i 's/^starlet-motel.*/starlet-motel = true/' "$STATE"
    else
        echo 'starlet-motel = true' >> "$STATE"
    fi
fi

echo "==> installed. Start the game, load a post-Chapter-2 save and walk to the Starlet Motel."
echo "    VISE log lines start with 'Starlet Motel:'."