#!/bin/sh
# Remove the Starlet Motel safehouse mod from PengVIn's mods folder.
#
# NOTE: in game, press Ctrl+Shift+F12 first (motel boards back up, map icon goes), SAVE, quit,
# then run this — same removal order as the original mod.
set -e
MODS="$HOME/.local/share/PengVIn/mods"
DEST="$MODS/starlet-motel"

if [ -d "$DEST" ]; then
    rm -rf "$DEST"
    echo "==> removed $DEST"
else
    echo "==> $DEST not present"
fi

# Drop the enable flag if PengVIn's state file has one (the loader rewrites .last-load itself).
STATE="$MODS/.pengvin/state.toml"
if [ -f "$STATE" ] && grep -q '^starlet-motel' "$STATE" 2>/dev/null; then
    sed -i '/^starlet-motel/d' "$STATE"
    echo "==> cleared starlet-motel from $STATE"
fi

LAST="$MODS/.last-load"
if [ -f "$LAST" ] && grep -q 'starlet-motel' "$LAST" 2>/dev/null; then
    sed -i '/starlet-motel/d' "$LAST"
    echo "==> cleared starlet-motel from $LAST"
fi

echo "==> done. (If the safehouse icon ever lingers on a save, that save was made while the mod was on.)"