#!/usr/bin/env python3
"""Own-StarletMotel.py -- hand the Starlet Motel (Port Gellhorn) back as an
owned safehouse property for GTA VI story saves on Linux under PengVIn.

Part of Starlet Motel Safehouse, an independent implementation of the Starlet
Motel safehouse concept (see THIRD-PARTY.md for the full attribution, which
runs through the community save-format research lineage and the jh-savepack
port chain). GPL-3.0-or-later (see LICENSE at the repository root).

This file is original work: the code, the comments and every message below
were written for this tool. What it reuses are facts about the game's save
files -- the JSAV container layout, the inventory section and its column
keys, the property and estate identifiers -- documented by the community
save-format research lineage (see THIRD-PARTY.md) and our own analysis of
the Starlet Motel. The one external component it drives is jh-savepack
(GPL-3.0), the decrypt/encrypt helper credited in THIRD-PARTY.md.

Changes made to the save you pick — and nothing else:
  1. Gives Lucia the motel as an owned inventory property: property id
     0x2bfc1c7d placed under the property_storage container. The motel has
     no separate parking or garage containers, so exactly one row is added.
  2. Sets the ownership bit (0x67d26872) inside the motel's estate entry
     (0x25dab739) from off (0) to on (1), turning the "lost safehouse"
     state into "owned". The estate column 0x8c060170 (which is 1) stays
     as it is.

It only edits a save genuinely in the post-Chapter 2 lost-safehouse state (the
boarded-up motel, room 06 lost). On any other save it stops with a clear
message and writes nothing.

How it stays safe:
  * The edit itself is a pure bytes-to-bytes function: the decrypted save is
    loaded into memory, checked against the layout this tool understands, and
    rewritten only when every check passes. Anything unexpected raises before
    a single byte reaches the disk.
  * The save is decrypted and re-encrypted by jh-savepack, a GPL-3.0 C port of
    the save packer (built from tools/source/ next to this tool if needed). It
    runs the game_scarlett_master.exe already on this machine — no separate
    save editor is involved.
  * A full backup of every save is taken before anything is touched.
  * The edited save is published as a NEW version folder (v<N+1>) built in a
    hidden staging folder and renamed into place only after its checksum
    passes, so the previous version stays on disk and a failed run leaves no
    half-written version behind.

Usage:
  python3 Own-StarletMotel.py                 # list your saves, pick one
  python3 Own-StarletMotel.py --slot SARC0012 # give the motel in that slot
  python3 Own-StarletMotel.py --yes           # newest save without the motel
Options: --game <exe-or-folder>, --data <folder with 7952987A/saves inside>,
         --packer <jh-savepack>, --keep-work, --yes (non-interactive).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

# ---------------------------------------------------------------------------
# Save-format facts.
#
# The identifiers and layout constants below describe the GTA VI (VODKA) save
# container and inventory. They are facts about the game's files, documented
# by the community save-format research lineage and our own analysis of the
# Starlet Motel (see THIRD-PARTY.md); none of them comes from another
# project's tool code.
# ---------------------------------------------------------------------------

TITLE_ID = '7952987A'            # PengVIn title id; saves live under <data>/<id>/saves
GAME_EXE_NAME = 'game_scarlett_master.exe'
MASK32 = 0xFFFFFFFF

INV_SECTION_HASH = 3556088414    # hash of the inventory section inside a JSAV

MOTEL_PROPERTY = '737942653'          # 0x2bfc1c7d -- the Starlet Motel property
SLOTID_PROPERTY = '3919519363'        # 0xe99f1e83 -- slotid_property container
PROPERTY_STORAGE = '3134384386'       # 0xbad2e902 -- property_storage container

INV_LIST_KEY = '$0x789bdd41'          # inventory list
MAIN_LIST_KEY = '$0xfc8f2620'         # inventory main list (the row table)
GUID_COL = '$0xb4bfeab1'
PARENT_COL = '$0xc5730137'
ITEM_COL = '$0xbe8e255c'
SLOT_COL = '$0x12ae4287'
QTY_COL = '$0xe3fead7a'
FLAG_COL = '$0x63b44f39'
ITEMS_COL = '$0xabb1e011'
PARENTS_COL = '$0xd558e4da'

# The motel's estate entry, in each state we care about. Flag 0 is the
# lost-safehouse state (boarded up, room 06 lost); flag 1 is the owned state.
ESTATE_KEY = '"$key":"0x25dab739"'                      # any state
ESTATE_LOST = '{"$key":"0x25dab739","$0x67d26872":0,'   # lost state (flag 0)
ESTATE_LOST_OLD = '{"$key":"0x25dab739","$0x67d26872":0,"$0x8c060170":1}'
ESTATE_LOST_NEW = '{"$key":"0x25dab739","$0x67d26872":1,"$0x8c060170":1}'

# The JSAV container always ends with this marker (then zero padding up to a
# 16-byte boundary); a save ending differently is not a layout we recognize.
TAIL_MARKER = b']\r\n}'

DIGITS = frozenset('0123456789')


class LayoutError(Exception):
    """The save does not have the layout this tool understands. Raised before
    anything is written; the message names what went wrong."""


class MotelStatus(NamedTuple):
    """What a read-only look at one save says about the motel. readable=False
    means the save could not be read or parsed -- unknown, not absent."""
    readable: bool
    owns_property: bool   # the motel property row is in the inventory
    estate_lost: bool     # the estate entry is still in the lost state


class EditReport(NamedTuple):
    """The outcome of editing one decrypted save in memory. changed=False
    carries the note explaining why nothing was done; blob is the edited
    container and is None exactly when nothing changed."""
    changed: bool
    changes: tuple[str, ...]
    blob: bytes | None
    note: str


def say(msg):
    print(msg)


def abort(reason):
    print()
    print(f'ABORTED: {reason}', file=sys.stderr)
    print('Your save files were not touched.')
    sys.exit(1)


def typed_number(text, limit):
    """Parse a typed menu number (1..limit) into a 0-based index, or None."""
    if not text.isascii() or not text.isdigit():
        return None
    number = int(text)
    return number - 1 if 1 <= number <= limit else None


def read_u32(buf, offset):
    return struct.unpack_from('<I', buf, offset)[0]

# ---------------------------------------------------------------------------
# Where things live on this machine.
# ---------------------------------------------------------------------------

TOOL_DIR = Path(__file__).resolve().parent
PATHS_MEMORY_FILE = TOOL_DIR / 'starlet-tool-paths.json'


def load_remembered():
    """The data/game paths remembered by an earlier run, or None."""
    try:
        return json.loads(PATHS_MEMORY_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def data_dirs_with_saves():
    """Data folders holding GTA VI saves, most recently saved first. A folder
    qualifies when <folder>/7952987A/saves exists. Paths remembered from an
    earlier run are considered too."""
    hits = []
    already = set()

    def note(candidate):
        if not candidate.exists():
            return
        resolved = candidate.resolve()
        if resolved in already:
            return
        if not (resolved / TITLE_ID / 'saves').is_dir():
            return
        already.add(resolved)
        newest = 0.0
        for save_file in (resolved / TITLE_ID / 'saves').rglob('*'):
            try:
                if save_file.is_file():
                    newest = max(newest, save_file.stat().st_mtime)
            except OSError:
                pass
        hits.append((resolved, newest))

    remembered = load_remembered()
    if remembered and remembered.get('data'):
        note(Path(remembered['data']))

    share = Path.home() / '.local' / 'share'
    if share.is_dir():
        for app_dir in sorted(share.iterdir()):
            if not app_dir.is_dir():
                continue
            nested = app_dir / 'saves'
            note(nested if (nested / TITLE_ID / 'saves').is_dir() else app_dir)

    hits.sort(key=lambda item: -item[1])
    return hits


def game_path_from_config():
    """The game path recorded in PengVIn's config.toml, if any."""
    try:
        text = (Path.home() / '.config' / 'PengVIn' / 'config.toml').read_text(encoding='utf-8')
    except OSError:
        return None
    for line in text.splitlines():
        found = re.match(r'\s*game\s*=\s*"([^"]+)"', line)
        if found:
            return found.group(1)
    return None


def resolve_game_exe(spec):
    """Turn a path or folder into the game executable path, or None."""
    if not spec:
        return None
    p = Path(spec)
    if p.is_dir():
        p = p / GAME_EXE_NAME
    return p if p.is_file() else None

# ---------------------------------------------------------------------------
# The story save slots.
# ---------------------------------------------------------------------------

def version_number(name):
    """The N of a 'vN' folder name, or None when the name is not one (v0 does
    not count, and neither does anything else, staged or not)."""
    if len(name) < 2 or name[0] != 'v' or name[1] not in '123456789':
        return None
    if any(char not in DIGITS for char in name[1:]):
        return None
    return int(name[1:])


def is_slot_name(text):
    """True for story slot ids like SARC0012."""
    return len(text) == 8 and text.startswith('SARC') and all(c in DIGITS for c in text[4:])


def read_manifest(path):
    """A save manifest is a sequence of length-prefixed UTF-8 strings; return
    the strings, or None if the file is truncated."""
    data = path.read_bytes()
    total = len(data)
    names = []
    position = 0
    while total - position >= 4:
        (length,) = struct.unpack_from('<I', data, position)
        position += 4
        if position + length > total:
            return None
        names.append(data[position:position + length].decode('utf-8', 'replace'))
        position += length
    return names


def list_save_slots(saves_root):
    """Every story slot under <saves_root>/<user>/<container>/<slot>/, described
    by its newest usable version."""
    found = []
    for user in sorted(p for p in saves_root.iterdir() if p.is_dir()):
        for container in sorted(p for p in user.iterdir() if p.is_dir()):
            for slot_dir in sorted(p for p in container.iterdir() if p.is_dir()):
                versions = [d for d in slot_dir.iterdir()
                            if d.is_dir() and version_number(d.name) is not None]
                versions.sort(key=lambda d: -version_number(d.name))
                for version in versions:
                    manifest_file = version / 'manifest'
                    if not manifest_file.is_file():
                        continue
                    names = read_manifest(manifest_file)
                    if not names or len(names) < 4 or not is_slot_name(names[0]):
                        break
                    blobs = names[2:]
                    if 'Save Game Data' not in blobs or 'Save Game Header' not in blobs:
                        break
                    data_blob = str(blobs.index('Save Game Data'))
                    header_blob = str(blobs.index('Save Game Header'))
                    data_file = version / data_blob
                    header_file = version / header_blob
                    if not data_file.is_file() or not header_file.is_file():
                        break
                    header = data_file.read_bytes()[:0x170]
                    if header[:4] != b'ASAV':
                        break
                    title = header[0x28:0x128].decode('utf-16-le', 'replace').split('\0')[0]
                    percent = struct.unpack_from('<f', header, 0x158)[0]
                    timestamp = struct.unpack_from('<Q', header, 0x20)[0]
                    found.append(dict(
                        name=names[0], title=title, pct=percent,
                        time=datetime.fromtimestamp(timestamp),
                        dir=slot_dir, ver=version,
                        data=data_blob, head=header_blob))
                    break
    found.sort(key=lambda s: s['name'])
    return found

# ---------------------------------------------------------------------------
# jh-savepack: the GPL-3.0 decrypt/encrypt helper.
# ---------------------------------------------------------------------------

def find_packer(spec):
    """Locate the jh-savepack binary, building it from source/ if necessary."""
    if spec:
        p = Path(spec)
        if p.is_file() and os.access(p, os.X_OK):
            return p
        abort(f'jh-savepack not found at {spec}')
    local = TOOL_DIR / 'jh-savepack'
    if local.is_file() and os.access(local, os.X_OK):
        return local
    on_path = shutil.which('jh-savepack')
    if on_path:
        return Path(on_path)
    source = TOOL_DIR / 'source'
    if (source / 'jh_savepack.c').is_file() and (source / 'jh_call_x64.S').is_file():
        for compiler in ('cc', 'gcc', 'clang'):
            if shutil.which(compiler):
                say(f'Building jh-savepack with {compiler} ...')
                result = subprocess.run(
                    [compiler, '-O2', '-o', str(local),
                     str(source / 'jh_savepack.c'), str(source / 'jh_call_x64.S')],
                    capture_output=True, text=True)
                if result.returncode == 0:
                    os.chmod(local, 0o755)
                    return local
                abort(f'{compiler} could not build jh-savepack: {result.stderr.strip()[:400]}')
    abort('jh-savepack is missing (looked for ./jh-savepack, on PATH, and source/ to build '
          'from). Build it with: cc -O2 -o jh-savepack source/jh_savepack.c source/jh_call_x64.S')


def run_packer(packer, args, must_succeed=True):
    """Run jh-savepack and interpret its result. The packer prints a JSON line
    with an 'ok' field; that field wins over the exit code."""
    result = subprocess.run([str(packer), *args], capture_output=True, text=True)
    text = (result.stdout + result.stderr).strip()
    ok = result.returncode == 0
    try:
        ok = bool(json.loads(result.stdout.strip().splitlines()[-1]).get('ok'))
    except Exception:
        pass
    if not ok and must_succeed:
        abort('jh-savepack reported failure: ' + text)
    return ok, text

# ---------------------------------------------------------------------------
# Inventory text: locating and editing the row table's columns.
#
# The inventory section is JSON-ish text; each column is an array stored under
# its "$0x..." key. The helpers below work on the raw text so every byte that
# is not being appended is preserved exactly.
# ---------------------------------------------------------------------------

def row_table_anchor(inventory_text):
    """Where the main row table of the inventory begins (right after the
    inventory list). Raises KeyError when either wrapper is missing."""
    list_at = inventory_text.find(f'"{INV_LIST_KEY}":')
    if list_at == -1:
        raise KeyError(INV_LIST_KEY)
    table_at = inventory_text.find(f'"{MAIN_LIST_KEY}":', list_at + 1)
    if table_at == -1:
        raise KeyError(MAIN_LIST_KEY)
    return table_at


def find_list(text, key, start=0):
    """Indices just inside the '[' ... ']' of the array stored under "key":.
    Raises KeyError when the column is absent or its '[' / ']' are missing,
    so a malformed save is rejected instead of being mis-sliced."""
    anchor = text.find(f'"{key}":', start)
    if anchor == -1:
        raise KeyError(key)
    opening = text.find('[', anchor)
    if opening == -1:
        raise KeyError(key)
    closing = text.find(']', opening)
    if closing == -1:
        raise KeyError(key)
    return opening + 1, closing


def column_rows(text, key, start=0):
    """The comma-separated entries of the array under "key", stripped."""
    opening, closing = find_list(text, key, start)
    body = text[opening:closing].strip()
    if not body:
        return []
    return [piece.strip() for piece in body.split(',')]


def push_value(text, key, value, start=0):
    """Append <value> to the array under "key"; every other byte is preserved."""
    opening, closing = find_list(text, key, start)
    glue = ',' if text[opening:closing].strip() else ''
    return text[:closing] + glue + value + text[closing:]


def collect_id_pool(section_text, *column_keys):
    """Every id listed in the int64_array pools of the given inventory columns.
    The pools hold the ids the game has already handed out, so a freshly
    allocated row id can be checked against them."""
    ids = set()
    for key in column_keys:
        # The save writes each pool as  "<key>":{"$content":"int64_array","$data":[id, ...]}
        # — that JSON shape is a save-format fact. The pattern is assembled from the
        # literal head so the match stays anchored to the column key.
        head = re.escape(f'"{key}":{{"$content":"int64_array","$data":[')
        anchored = head + r'([^\]]*)' + r'\]'
        for hit in re.finditer(anchored, section_text):
            for piece in hit.group(1).split(','):
                piece = piece.strip()
                if piece:
                    ids.add(int(piece))
    return ids


def allocate_row_ids(taken, lane_high, count):
    """First-fit allocation of <count> consecutive row ids inside the GUID lane
    whose high word is <lane_high>.

    The scan starts one above the highest low word the lane already uses and
    walks upward; a candidate run is accepted only when every one of its ids is
    absent from <taken> (each member is checked on its own, so a single taken
    id inside the run just moves the scan on). Returns the list of ids, or None
    when the lane has no run of <count> free ids left.
    """
    lane_max = max((gid & MASK32 for gid in taken if gid >> 32 == lane_high), default=-1)
    for ahead in range(MASK32 - lane_max - count + 1):
        low = lane_max + 1 + ahead
        run = [(lane_high << 32) | (low + step) for step in range(count)]
        if all(candidate not in taken for candidate in run):
            return run
    return None

# ---------------------------------------------------------------------------
# Reading a save's motel state (without changing it).
# ---------------------------------------------------------------------------

def read_motel_status(packer, game_exe, slot):
    """Classify the motel in one save without changing it, as a MotelStatus.
    An unpack failure, a non-JSAV blob or a parse error all read as
    unreadable -- the save is shown as unknown, never as 'motel absent'."""
    try:
        with tempfile.TemporaryDirectory(prefix='starlet-status-') as work:
            probe = Path(work) / 'probe.jsav'
            ok, _ = run_packer(packer, ['unpack', str(game_exe), str(slot['ver'] / slot['data']), str(probe)],
                               must_succeed=False)
            if not ok or not probe.is_file():
                return MotelStatus(False, False, False)
            blob = probe.read_bytes()
            if blob[:4] != b'JSAV':
                return MotelStatus(False, False, False)
            section_count = read_u32(blob, 8) + read_u32(blob, 12)
            inventory_text = None
            estate_lost = False
            for index in range(section_count):
                record = 16 + 20 * index
                offset, size = read_u32(blob, record + 12), read_u32(blob, record + 16)
                text = blob[offset:offset + size].decode('latin-1')
                if read_u32(blob, record) == INV_SECTION_HASH:
                    inventory_text = text
                if ESTATE_LOST in text:
                    estate_lost = True
            if inventory_text is None:
                return MotelStatus(False, False, False)
            anchor = row_table_anchor(inventory_text)
            items = column_rows(inventory_text, ITEM_COL, anchor)
            slot_ids = column_rows(inventory_text, SLOT_COL, anchor)
            if len(items) != len(slot_ids):
                return MotelStatus(False, False, False)
            owns = any(item_id == MOTEL_PROPERTY and slot_id == SLOTID_PROPERTY
                       for item_id, slot_id in zip(items, slot_ids))
            return MotelStatus(True, owns, estate_lost)
    except Exception:
        return MotelStatus(False, False, False)


def owns_now(status):
    """The 'already owns it' condition: readable, property listed, estate no
    longer lost."""
    return status.readable and status.owns_property and not status.estate_lost


def status_mark(status):
    """The short bracketed mark the save list shows beside a slot."""
    if not status.readable:
        return '[unknown]'
    if status.owns_property:
        return '[already owns it]' if not status.estate_lost else '[listed, estate still lost]'
    return ''

# ---------------------------------------------------------------------------
# The JSAV container: parse it, splice edited sections back in, rebuild it.
#
# A JSAV file is a head, then its sections back to back (each described by a
# 20-byte table record: hash, two reserved words, offset, size), then a fixed
# ending. Editing replaces the text of one section and recomputes the table;
# everything the edit does not touch is copied through byte for byte.
# ---------------------------------------------------------------------------

def load_container(blob):
    """Split a decrypted JSAV blob into its section table records and the head
    that precedes the first section. Raises LayoutError on a non-JSAV magic or
    an unrecognized container ending."""
    if blob[:4] != b'JSAV':
        raise LayoutError('this is not a JSAV save file')
    count = read_u32(blob, 8) + read_u32(blob, 12)
    if count == 0:
        raise LayoutError('the container has no sections - the save layout is not recognized')
    records = [list(struct.unpack_from('<5I', blob, 16 + 20 * index)) for index in range(count)]
    last = records[-1]
    if blob[last[3] + last[4]:last[3] + last[4] + 4] != TAIL_MARKER:
        raise LayoutError('unexpected container ending - the save layout is not recognized')
    return records, blob[:records[0][3]]


def save_container(blob, records, head, texts):
    """Rebuild the container: the head, then each section in table order with
    the original gaps kept (a None entry in <texts> keeps the original bytes),
    then the fixed ending padded with zeros up to a 16-byte boundary, with the
    section table patched to the new offsets and sizes."""
    body = bytearray(head)
    placed = []
    previous_end = len(head)
    for index, record in enumerate(records):
        body += blob[previous_end:record[3]]
        text = texts[index]
        if text is None:
            data = blob[record[3]:record[3] + record[4]]
        else:
            data = text.encode('latin-1')
        placed.append((len(body), len(data)))
        body += data
        previous_end = record[3] + record[4]
    body += TAIL_MARKER
    # Trailer: 2 bytes plus zero padding that brings (payload + 2) up to the
    # next 16-byte boundary.
    span = len(body) + 2
    body += b'\0' * (2 + (-span) % 16)
    for index, record in enumerate(records):
        record[3], record[4] = placed[index]
        for field in range(5):
            struct.pack_into('<I', body, 16 + 20 * index + 4 * field, record[field])
    return bytes(body)


def section_text(blob, record):
    return blob[record[3]:record[3] + record[4]].decode('latin-1')

# ---------------------------------------------------------------------------
# The edit itself: a pure bytes-to-bytes function.
#
# apply_motel_edit never prints, never exits and never touches a file. Every
# layout problem raises LayoutError before anything is written; a save that
# simply has nothing to do comes back as an unchanged EditReport with a note.
# The interactive shell in main() turns those into messages.
# ---------------------------------------------------------------------------

def apply_motel_edit(blob):
    """Edit the decrypted save in memory. Returns an EditReport: changed with
    the new container bytes and the list of changes, or unchanged with the
    note saying why. Raises LayoutError on a save this tool does not know."""
    records, head = load_container(blob)

    inv_index = next((i for i, record in enumerate(records) if record[0] == INV_SECTION_HASH), -1)
    if inv_index < 0:
        raise LayoutError('no inventory section in this save')
    inv = section_text(blob, records[inv_index])

    try:
        anchor = row_table_anchor(inv)
    except KeyError as missing:
        raise LayoutError(f'the inventory text has no {missing.args[0]!r} wrapper') from None

    try:
        guids = column_rows(inv, GUID_COL, anchor)
        items = column_rows(inv, ITEM_COL, anchor)
        slot_rows = column_rows(inv, SLOT_COL, anchor)
        item_refs = column_rows(inv, ITEMS_COL, anchor)
        extra_lengths = {key: len(column_rows(inv, key, anchor))
                         for key in (PARENT_COL, QTY_COL, FLAG_COL)}
    except KeyError as missing:
        raise LayoutError(f'the inventory text has no {missing.args[0]!r} column') from None

    lengths = [len(guids), len(items), len(slot_rows), *extra_lengths.values()]
    if len(set(lengths)) != 1:
        raise LayoutError('inventory column lengths disagree')
    # ITEMS_COL is not row-aligned: it is an allocation-ordered list of
    # (row << 4) | slot references, so a row holding several item slots appears
    # once per slot and its length differs from the row count. A length
    # comparison would reject every valid save; check instead that every entry
    # points at a row that exists.
    n_rows = len(guids)
    for position, ref in enumerate(item_refs):
        try:
            row = int(ref) >> 4
        except ValueError:
            raise LayoutError(f'ITEMS_COL entry {position} ({ref!r}) is not a row reference - '
                              'the save layout is not recognized') from None
        if not 0 <= row < n_rows:
            raise LayoutError(f'ITEMS_COL entry {position} references row {row}, but the inventory '
                              f'has only {n_rows} rows - the save layout is not recognized')

    owns_motel = any(item_id == MOTEL_PROPERTY and slot_id == SLOTID_PROPERTY
                     for item_id, slot_id in zip(items, slot_rows))
    storage_hits = [gid for item_id, gid in zip(items, guids) if item_id == PROPERTY_STORAGE]

    # Post-Chapter-2 gate. Look for the lost-safehouse estate entry directly
    # instead of assuming the first section that mentions the estate key is the
    # one in the lost state. Only a save in that state is edited.
    lost_index = next((i for i in range(len(records)) if ESTATE_LOST in section_text(blob, records[i])), None)
    any_key_index = next((i for i in range(len(records)) if ESTATE_KEY in section_text(blob, records[i])), None)
    if lost_index is None:
        if any_key_index is None:
            raise LayoutError('this save has no Starlet Motel estate entry (0x25dab739) - it is not a '
                              'post-Chapter 2 save (the motel is not boarded up / lost in it). Pick a '
                              'save from after Chapter 2.')
        if owns_motel:
            return EditReport(False, (), None,
                              'This save already owns the Starlet Motel - there is nothing to change.')
        return EditReport(False, (), None,
                          'The Starlet Motel estate entry in this save is not in the lost state '
                          '(its ownership flag is not 0). Nothing to do; no save was changed.')

    changes = []
    texts = [None] * len(records)
    if not owns_motel:
        if len(storage_hits) != 1:
            raise LayoutError(f'property_storage appears {len(storage_hits)} times in the inventory '
                              '(expected exactly once)')
        storage_guid = int(storage_hits[0])
        taken = collect_id_pool(inv, GUID_COL, PARENTS_COL)
        fresh_ids = allocate_row_ids(taken, storage_guid >> 32, 1)
        if fresh_ids is None:
            raise LayoutError('the motel GUID lane has no room left for another row id')
        motel_guid = fresh_ids[0]
        # One row: the motel property under property_storage. The motel has no
        # parking/garage containers, so there is nothing else to add. The
        # parents pool lists the new row.
        try:
            parent_pool = column_rows(inv, PARENTS_COL, anchor)
            storage_text = str(storage_guid)
            if storage_text in parent_pool:
                motel_parent = parent_pool.index(storage_text)
            else:
                inv = push_value(inv, PARENTS_COL, storage_text, anchor)
                motel_parent = len(parent_pool)
            first_row = len(guids)
            inv = push_value(inv, GUID_COL, str(motel_guid), anchor)
            inv = push_value(inv, PARENT_COL, str(motel_parent), anchor)
            inv = push_value(inv, ITEM_COL, MOTEL_PROPERTY, anchor)
            inv = push_value(inv, SLOT_COL, SLOTID_PROPERTY, anchor)
            inv = push_value(inv, QTY_COL, '1', anchor)
            inv = push_value(inv, FLAG_COL, 'false', anchor)
            inv = push_value(inv, ITEMS_COL, str((first_row << 4) | 1), anchor)
        except KeyError as missing:
            raise LayoutError(f'the inventory text has no {missing.args[0]!r} column, or its array '
                              'is malformed - the save layout is not recognized') from None
        texts[inv_index] = inv
        changes.append('inventory row added for the motel property')

    estate_text = texts[lost_index] if texts[lost_index] is not None else section_text(blob, records[lost_index])
    if ESTATE_LOST_OLD in estate_text:
        texts[lost_index] = estate_text.replace(ESTATE_LOST_OLD, ESTATE_LOST_NEW)
        changes.append('estate ownership flag flipped')
    else:
        raise LayoutError('the estate entry is in the lost state but column 0x8c060170 is not 1 - '
                          'unexpected layout, leaving it alone.')

    return EditReport(True, tuple(changes), save_container(blob, records, head, texts), '')

def file_digest(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# The game-running guard.
# ---------------------------------------------------------------------------

def own_process_tree():
    """This tool's pid plus every ancestor pid. The command line that started
    the tool carries the game's path (e.g. via --game) and must not count as
    the game itself running."""
    pids = set()
    current = os.getpid()
    for _ in range(64):
        pids.add(current)
        try:
            # /proc/<pid>/stat: "pid (comm) state ppid ..."; comm may contain
            # spaces and parentheses, so split after the last ')'.
            fields_after_comm = Path(f'/proc/{current}/stat').read_text().rsplit(')', 1)[1].split()
            parent = int(fields_after_comm[1])
        except (OSError, IndexError, ValueError):
            break
        if parent <= 1 or parent in pids:
            break
        current = parent
    return pids


def running_game_process():
    """Return the command line of a running game process, or None. Any
    process whose command line mentions the game executable or VODKA counts,
    except this tool's own process tree. On Linux the title also comes up
    through PengVIn as 'pengvin title ...' (a memfd handoff, so the game
    executable name appears nowhere in that argv) or 'pengvin run ...';
    those count too. 'pengvin gui' alone is the mod browser, not the game,
    and does not count."""
    mine = own_process_tree()
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit() or int(proc.name) in mine:
            continue
        try:
            raw = proc.joinpath('cmdline').read_bytes()
            comm = proc.joinpath('comm').read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        argv = [part for part in raw.decode('utf-8', 'replace').split('\0') if part]
        blob = (' '.join(argv) + ' ' + comm).lower()
        if 'game_scarlett_master' in blob or 'vodka' in blob:
            return blob.strip()
        if (len(argv) >= 2 and argv[0].rsplit('/', 1)[-1].lower() == 'pengvin'
                and argv[1].lower() in ('title', 'run')):
            return blob.strip()
    return None


# ---------------------------------------------------------------------------
# Main: the interactive shell around the pure edit.
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description='Hand the Starlet Motel back to a GTA VI story save as an owned safehouse (Linux / PengVIn).')
    parser.add_argument('--slot', default='', help='story save to edit, e.g. SARC0012')
    parser.add_argument('--game', default='', help=f'{GAME_EXE_NAME} or the folder containing it')
    parser.add_argument('--data', default='',
                        help='folder containing 7952987A/saves (PengVIn: ~/.local/share/PengVIn/saves)')
    parser.add_argument('--packer', default='', help='jh-savepack binary')
    parser.add_argument('--keep-work', action='store_true', help='keep the temporary work folder')
    parser.add_argument('--yes', action='store_true',
                        help='non-interactive: pick the newest save without the motel')
    args = parser.parse_args()

    busy = running_game_process()
    if busy:
        abort(f'{busy} is running - close the game first.')

    data_dir = args.data
    game = args.game
    asked = False
    if not data_dir:
        candidates = data_dirs_with_saves()
        if len(candidates) == 1:
            data_dir = str(candidates[0][0])
        elif len(candidates) > 1:
            say('Several folders with GTA VI saves were found, most recent first:')
            for position, (folder, mtime) in enumerate(candidates, 1):
                say(f'  {position}. {folder}   (last save {datetime.fromtimestamp(mtime):%Y-%m-%d %H:%M})')
            if args.yes:
                choice = 0
            else:
                answer = input('Press Enter for option 1 (your most recent save) or type a different number: ').strip()
                typed = typed_number(answer, len(candidates))
                choice = typed if typed is not None else 0
            data_dir = str(candidates[choice][0])
    if not data_dir:
        if not sys.stdin.isatty():
            abort('no save folder found - point the tool at it with --data <folder containing 7952987A/saves>')
        data_dir = input('PengVIn data directory -- the folder holding 7952987A/saves, '
                         'usually ~/.local/share/PengVIn/saves: ').strip()
        asked = True
    data_path = Path(data_dir).expanduser()
    saves_root = data_path / TITLE_ID / 'saves'
    if not saves_root.is_dir():
        abort(f'there are no saves under {saves_root}')

    if not game:
        remembered = load_remembered()
        sources = ([str(remembered['game'])] if remembered and remembered.get('game') else [])
        sources.append(game_path_from_config())
        for source in sources:
            resolved = resolve_game_exe(source)
            if resolved:
                game = str(resolved)
                break
    if not game:
        if not sys.stdin.isatty():
            abort(f'cannot locate the game executable - give --game <path to {GAME_EXE_NAME}>')
        game = input(f'Path to {GAME_EXE_NAME}: ').strip()
        asked = True
    game_path = resolve_game_exe(game)
    if not game_path:
        abort(f'the game executable could not be found: {game}')
    if asked:
        try:
            PATHS_MEMORY_FILE.write_text(json.dumps({'data': str(data_path), 'game': str(game_path)}),
                                         encoding='utf-8')
        except OSError:
            pass

    packer = find_packer(args.packer)
    say(f'Save folder: {saves_root}')
    say(f'Game executable: {game_path}')
    say(f'Save packer: {packer}')

    slots = list_save_slots(saves_root)
    if not slots:
        abort('no story saves were found')

    if not args.slot:
        say('')
        print(f'Scanning your {len(slots)} saves for existing motel ownership', end='', flush=True)
        for s in slots:
            s['motel'] = read_motel_status(packer, game_path, s)
            print('.', end='', flush=True)
        print('\n')
        say('Story saves found:')
        green = '\033[32m' if sys.stdout.isatty() else ''
        reset = '\033[0m' if green else ''
        for i, s in enumerate(slots, 1):
            line = (f'  {i}. {s["name"]} - {s["title"]} - {s["pct"]:.1f}% '
                    f'- {s["time"]:%Y-%m-%d %H:%M}')
            mark = status_mark(s['motel'])
            if mark:
                line += f' - {mark}'
            say(green + line + reset if owns_now(s['motel']) else line)
        say('')
        say('Note: on startup the game loads the newest save (usually the autosave). '
            'Select that one here, or select any save and load it later from the '
            'in-game Load menu.')
        if args.yes:
            candidates = [s for s in sorted(slots, key=lambda s: -s['time'].timestamp())
                          if not owns_now(s['motel'])]
            if not candidates:
                abort('all listed saves already own the motel')
            s = candidates[0]
        else:
            if not sys.stdin.isatty():
                abort('no save selected - rerun with --slot SARC#### or --yes')
            pick = input('Which save should get the Starlet Motel? Type its number: ').strip()
            typed = typed_number(pick, len(slots))
            if typed is None:
                abort('that number is not on the list')
            s = slots[typed]
    else:
        s = next((x for x in slots if x['name'] == args.slot), None)
        if not s:
            abort(f'there is no story save called {args.slot}')
    say(f"Save: {s['name']}  {s['title']}  ({s['ver']})")

    # Work folder, backup, edit, verify, publish as a new version.
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    work = Path(tempfile.mkdtemp(prefix=f'StarletMotel-{stamp}-'))
    staging = None  # hidden staging folder; removed below if we die before publishing
    try:
        docs = Path.home() / 'Documents'
        if not docs.is_dir():
            docs = Path.home()
        backup = docs / 'StarletMotel-backups' / f'saves-{stamp}'
        say(f'Copying all saves to {backup} ...')
        shutil.copytree(saves_root, backup)
        if not (backup / s['dir'].parent.parent.name).is_dir():
            abort('the backup copy came out incomplete')

        old_data = s['ver'] / s['data']
        old_head = s['ver'] / s['head']
        plain_jsav, edited_jsav = work / 'plain.jsav', work / 'edited.jsav'
        say('Decrypting with the save packer...')
        run_packer(packer, ['unpack', str(game_path), str(old_data), str(plain_jsav)])

        say('Editing in memory...')
        try:
            report = apply_motel_edit(plain_jsav.read_bytes())
        except LayoutError as problem:
            abort(str(problem))
        if not report.changed:
            say('')
            say(report.note)
            return  # nothing to do; the finally below removes the work folder
        say('Applied changes: ' + ', '.join(report.changes))
        edited_jsav.write_bytes(report.blob)

        # Re-encrypt, verify the round trip, then publish as a new version.
        packed_data, packed_head = work / 'packed0', work / 'packed1'
        say('Re-encrypting the edited save...')
        run_packer(packer, ['pack', str(game_path), str(edited_jsav), str(old_data), str(old_head),
                            str(packed_data), str(packed_head)])
        readback = work / 'readback.jsav'
        run_packer(packer, ['unpack', str(game_path), str(packed_data), str(readback)])
        if file_digest(edited_jsav) != file_digest(readback):
            abort('the re-encrypted save failed its read-back comparison')
        say('Read-back check: bytes are identical.')

        # Build the new version folder in a hidden staging folder and rename it
        # into place only after the checksum passes, so the saves folder never
        # contains a half-written version.
        highest = 0
        for child in s['dir'].iterdir():
            if child.is_dir():
                number = version_number(child.name)
                if number is not None:
                    highest = max(highest, number)
        nn = highest + 1
        staging = s['dir'] / f'.staging-{stamp}'
        final = s['dir'] / f'v{nn}'
        staging.mkdir()
        for f in s['ver'].iterdir():
            if f.is_file():
                shutil.copy2(f, staging / f.name)
        shutil.copy2(packed_data, staging / s['data'])
        shutil.copy2(packed_head, staging / s['head'])
        if file_digest(staging / s['data']) != file_digest(packed_data):
            shutil.rmtree(staging, ignore_errors=True)
            staging = None
            abort('the staged copy failed its checksum - nothing was published')
        staging.rename(final)
        staging = None
        say('')
        say(f"Finished. {s['name']} now owns the Starlet Motel. New version: {final}")
        say(f"Start the game and load '{s['title']}'. To undo, restore the backup taken "
            f'at {backup}.')
        say("(Don't delete the version folders by hand: PengVIn prunes older save versions "
            f'when it launches, so deleting the new folder {final.name} after a launch '
            'can leave the save slot empty.)')
    finally:
        # Success, abort() or an exception: leave no debris behind - the work
        # folder (unless --keep-work) and the staging folder, if we died before
        # the rename.
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)
        if staging is not None and staging.is_dir():
            shutil.rmtree(staging, ignore_errors=True)


if __name__ == '__main__':
    main()
