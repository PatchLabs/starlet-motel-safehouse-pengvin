#!/usr/bin/env python3
"""Own-StarletMotel.py -- hand the Starlet Motel (Port Gellhorn) back as an
owned safehouse property in a GTA VI (VODKA) story save, on Linux / PengVIn.

Part of "Starlet Motel Safehouse - Restored, post-Chapter 2".
GPL-3.0-or-later (see LICENSE at the repository root).

This is an independent implementation. It edits the game's save files directly
using the save-format facts of the GTA VI (VODKA) container and inventory --
identifiers, offsets and layout that are facts about the game's files,
documented by the community save-format research lineage (Save Garage / Astra
XO and their forks; see THIRD-PARTY.md). It incorporates no code, structure or
text from any other project's ownership tool.

What it changes in the save you pick (nothing else):
  1. Adds the motel to Lucia's inventory as an owned property: property id
     0x2bfc1c7d placed under the property_storage container. The motel has no
     separate parking or garage containers, so exactly one row is added.
  2. Flips the motel's estate entry (0x25dab739) ownership flag 0x67d26872
     from 0 to 1, moving it from the "lost safehouse" state to "owned". The
     estate column 0x8c060170 (which is 1) is left as it is.

It only edits a save genuinely in the post-Chapter 2 lost-safehouse state (the
boarded-up motel, room 06 lost). On any other save it stops with a clear
message and writes nothing.

How it stays safe:
  * The save is decrypted and re-encrypted by jh-savepack, a GPL-3.0 C port of
    the save packer (built from tools/source/ next to this tool if needed). It
    uses your own game_scarlett_master.exe; no save editor is required.
  * A full backup of every save is taken before anything is touched.
  * The edited save is written as a NEW version folder (v<N+1>) next to the old
    one, so the previous version stays on disk. The copy is verified by hash
    after the round trip through the packer.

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

# ---------------------------------------------------------------------------
# Save-format facts.
#
# These identifiers and layout constants describe the GTA VI (VODKA) save
# container and inventory. They are facts about the game's files, documented by
# the community save-format research lineage (see THIRD-PARTY.md). Nothing here
# is copied from another project's tool.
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

# The motel's estate entry, in each state we care about.
ESTATE_KEY = '"$key":"0x25dab739"'                      # any state
ESTATE_LOST = '{"$key":"0x25dab739","$0x67d26872":0,'   # lost-safehouse state (flag 0)
ESTATE_LOST_OLD = '{"$key":"0x25dab739","$0x67d26872":0,"$0x8c060170":1}'
ESTATE_LOST_NEW = '{"$key":"0x25dab739","$0x67d26872":1,"$0x8c060170":1}'


def say(msg):
    print(msg)


def die(msg):
    print()
    print(f'STOPPED: {msg}', file=sys.stderr)
    print('Nothing was written to your saves.')
    sys.exit(1)


def read_u32(buf, offset):
    return struct.unpack_from('<I', buf, offset)[0]


# ---------------------------------------------------------------------------
# Where things live on this machine.
# ---------------------------------------------------------------------------

TOOL_DIR = Path(__file__).resolve().parent
PATHS_MEMORY_FILE = TOOL_DIR / 'jh-paths.json'


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception:
        return None


def data_dirs_with_saves():
    """Every data folder on the system that holds GTA VI saves, newest-saved
    first. A folder counts when it contains <folder>/7952987A/saves. Paths
    remembered from a previous run are included."""
    results = []
    seen = set()

    def consider(candidate):
        candidate = candidate.resolve() if candidate.exists() else None
        if candidate is None or candidate in seen:
            return
        if not (candidate / TITLE_ID / 'saves').is_dir():
            return
        seen.add(candidate)
        newest = 0.0
        for f in (candidate / TITLE_ID / 'saves').rglob('*'):
            try:
                if f.is_file():
                    newest = max(newest, f.stat().st_mtime)
            except OSError:
                pass
        results.append((candidate, newest))

    remembered = load_json(PATHS_MEMORY_FILE)
    if remembered and remembered.get('data'):
        consider(Path(str(remembered['data']).replace('\\', os.sep)))

    share = Path.home() / '.local' / 'share'
    if share.is_dir():
        for app in sorted(share.iterdir()):
            if not app.is_dir():
                continue
            nested = app / 'saves'
            consider(nested if (nested / TITLE_ID / 'saves').is_dir() else app)

    results.sort(key=lambda item: -item[1])
    return results


def game_path_from_config():
    """The game path recorded in PengVIn's config.toml, if any."""
    try:
        text = (Path.home() / '.config' / 'PengVIn' / 'config.toml').read_text(encoding='utf-8')
    except OSError:
        return None
    for line in text.splitlines():
        m = re.match(r'\s*game\s*=\s*"([^"]+)"', line)
        if m:
            return m.group(1)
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

def read_manifest(path):
    """A save manifest is a sequence of length-prefixed UTF-8 strings."""
    data = path.read_bytes()
    at = 0
    names = []
    while at + 4 <= len(data):
        length = read_u32(data, at)
        at += 4
        if at + length > len(data):
            return None
        names.append(data[at:at + length].decode('utf-8', 'replace'))
        at += length
    return names


def list_save_slots(saves_root):
    """Find every story slot under <saves_root>/<user>/<container>/<slot>/v<N>/."""
    slots = []
    for user in sorted(saves_root.iterdir()):
        if not user.is_dir():
            continue
        for container in sorted(user.iterdir()):
            if not container.is_dir():
                continue
            for slot_dir in sorted(container.iterdir()):
                if not slot_dir.is_dir():
                    continue
                versions = sorted(
                    (v for v in slot_dir.iterdir()
                     if v.is_dir() and re.fullmatch(r'v[1-9][0-9]*', v.name)),
                    key=lambda v: -int(v.name[1:]))
                for version in versions:
                    manifest_file = version / 'manifest'
                    if not manifest_file.is_file():
                        continue
                    names = read_manifest(manifest_file)
                    if not names or len(names) < 4 or not re.fullmatch(r'SARC\d{4}', names[0]):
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
                    slots.append(dict(
                        name=names[0], title=title, pct=percent,
                        time=datetime.fromtimestamp(timestamp),
                        dir=slot_dir, ver=version, n=int(version.name[1:]),
                        data=data_blob, head=header_blob, manifest=names))
                    break
    slots.sort(key=lambda s: s['name'])
    return slots


# ---------------------------------------------------------------------------
# jh-savepack: the GPL-3.0 decrypt/encrypt helper.
# ---------------------------------------------------------------------------

def find_packer(spec):
    """Locate the jh-savepack binary, building it from source/ if necessary."""
    if spec:
        p = Path(spec)
        if p.is_file() and os.access(p, os.X_OK):
            return p
        die(f'jh-savepack not found at {spec}')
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
                die(f'{compiler} could not build jh-savepack: {result.stderr.strip()[:400]}')
    die('jh-savepack is missing (looked for ./jh-savepack, on PATH, and source/ to build '
        'from). Build it with: cc -O2 -o jh-savepack source/jh_savepack.c source/jh_call_x64.S')


def run_packer(packer, args, must_succeed=True):
    """Run jh-savepack and interpret its result. It prints a JSON line with an
    'ok' field; that field wins over the exit code."""
    result = subprocess.run([str(packer), *args], capture_output=True, text=True)
    text = (result.stdout + result.stderr).strip()
    ok = result.returncode == 0
    try:
        ok = bool(json.loads(result.stdout.strip().splitlines()[-1]).get('ok'))
    except Exception:
        pass
    if not ok and must_succeed:
        die('jh-savepack said: ' + text)
    return ok, text


# ---------------------------------------------------------------------------
# Reading a save's motel state (without changing it).
# ---------------------------------------------------------------------------

def column_values(section_text, key, from_offset):
    """Return the list stored in column <key>, or None if it isn't there."""
    k = section_text.find('"' + key + '":', from_offset)
    if k < 0:
        return None
    open_bracket = section_text.index('[', k)
    close_bracket = section_text.index(']', open_bracket)
    inner = section_text[open_bracket + 1:close_bracket].strip()
    return [] if not inner else [x.strip() for x in inner.split(',')]


def motel_state(packer, game_exe, slot):
    """'yes' = owns the motel and it is finished; 'part' = the property is
    present but the estate is still lost; 'no' = no motel property;
    '?' = could not check."""
    tmp = Path(tempfile.gettempdir()) / f'starlet-inspect-{os.urandom(8).hex()}.jsav'
    try:
        ok, _ = run_packer(packer, ['unpack', str(game_exe), str(slot['ver'] / slot['data']), str(tmp)],
                           must_succeed=False)
        if not ok or not tmp.is_file():
            return '?'
        blob = tmp.read_bytes()
        if blob[:4] != b'JSAV':
            return '?'
        count = read_u32(blob, 8) + read_u32(blob, 12)
        inventory = None
        estate_lost = False
        for i in range(count):
            entry = 16 + 20 * i
            offset, size = read_u32(blob, entry + 12), read_u32(blob, entry + 16)
            text = blob[offset:offset + size].decode('latin-1')
            if read_u32(blob, entry) == INV_SECTION_HASH:
                inventory = text
            if ESTATE_LOST in text:
                estate_lost = True
        if inventory is None:
            return '?'
        list_at = inventory.find('"' + INV_LIST_KEY + '":')
        if list_at < 0:
            return '?'
        main_at = inventory.find('"' + MAIN_LIST_KEY + '":', list_at + 1)
        if main_at < 0:
            return '?'
        items = column_values(inventory, ITEM_COL, main_at)
        slots_col = column_values(inventory, SLOT_COL, main_at)
        if items is None or slots_col is None or len(items) != len(slots_col):
            return '?'
        for i in range(len(items)):
            if items[i] == MOTEL_PROPERTY and slots_col[i] == SLOTID_PROPERTY:
                return 'part' if estate_lost else 'yes'
        return 'no'
    except Exception:
        return '?'
    finally:
        tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# The edit itself.
# ---------------------------------------------------------------------------

def column_span(section_text, key, from_offset):
    """Return (start, end) offsets of the [ ... ] list for column <key>."""
    k = section_text.find('"' + key + '":', from_offset)
    if k < 0:
        die(f'column {key} not found')
    open_bracket = section_text.index('[', k)
    close_bracket = section_text.index(']', open_bracket)
    return open_bracket + 1, close_bracket


def read_column(section_text, key, from_offset):
    start, end = column_span(section_text, key, from_offset)
    inner = section_text[start:end].strip()
    return [] if not inner else [x.strip() for x in inner.split(',')]


def append_to_column(section_text, key, value, from_offset):
    start, end = column_span(section_text, key, from_offset)
    separator = ',' if section_text[start:end].strip() else ''
    return section_text[:end] + separator + value + section_text[end:]


def apply_motel_edit(input_jsav, output_jsav):
    """Edit the decrypted save, returning a description of the changes, or None
    if there was nothing to do."""
    blob = input_jsav.read_bytes()
    if blob[:4] != b'JSAV':
        die('not a JSAV save')
    count = read_u32(blob, 8) + read_u32(blob, 12)
    entries = [list(struct.unpack_from('<5I', blob, 16 + 20 * i)) for i in range(count)]

    sections, gaps = [], []
    for i in range(count):
        offset, size = entries[i][3], entries[i][4]
        sections.append(blob[offset:offset + size].decode('latin-1'))
        if i < count - 1:
            gaps.append(blob[offset + size:entries[i + 1][3]].decode('latin-1'))
    head = blob[:entries[0][3]].decode('latin-1')
    last_end = entries[-1][3] + entries[-1][4]
    tail = blob[last_end:last_end + 4].decode('latin-1')
    if tail != ']\r\n}':
        die('unexpected save layout (tail)')

    inv_index = -1
    for i in range(count):
        if entries[i][0] == INV_SECTION_HASH:
            inv_index = i
    if inv_index < 0:
        die('inventory section not found')
    inv = sections[inv_index]

    list_at = inv.find('"' + INV_LIST_KEY + '":')
    if list_at < 0:
        die('inventory list not found')
    main_at = inv.find('"' + MAIN_LIST_KEY + '":', list_at + 1)
    if main_at < 0:
        die('inventory main list not found')

    guids = read_column(inv, GUID_COL, main_at)
    items = read_column(inv, ITEM_COL, main_at)
    slot_col = read_column(inv, SLOT_COL, main_at)
    for col in (PARENT_COL, QTY_COL, FLAG_COL):
        if len(read_column(inv, col, main_at)) != len(guids):
            die('inventory columns differ in length')
    if len(items) != len(guids) or len(slot_col) != len(guids):
        die('inventory columns differ in length')

    owns_motel = False
    storage_guid = None
    storage_count = 0
    for i in range(len(guids)):
        if items[i] == MOTEL_PROPERTY and slot_col[i] == SLOTID_PROPERTY:
            owns_motel = True
        if items[i] == PROPERTY_STORAGE:
            storage_guid = int(guids[i])
            storage_count += 1

    # Post-Chapter-2 gate. Look for the lost-safehouse estate entry directly
    # instead of assuming the first section that mentions the estate key is the
    # one in the lost state. Only a save in that state is edited.
    lost_index = next((i for i in range(count) if ESTATE_LOST in sections[i]), None)
    any_key_index = next((i for i in range(count) if ESTATE_KEY in sections[i]), None)
    if lost_index is None:
        if any_key_index is None:
            die('this save has no Starlet Motel estate entry (0x25dab739) - it is not a '
                'post-Chapter 2 save (the motel is not boarded up / lost in it). Pick a '
                'save from after Chapter 2.')
        if owns_motel:
            say('')
            say('The Starlet Motel is already an owned property in this save. Nothing to do.')
        else:
            say('')
            say('The Starlet Motel estate entry in this save is not in the lost state (its '
                'ownership flag is not 0). Nothing to do; no save was changed.')
        return None
    estate_index = lost_index

    changes = []
    if not owns_motel:
        if storage_count != 1:
            die(f'property_storage found {storage_count} times (expected once)')
        used = set()
        for pattern in (r'"\$0xb4bfeab1":\{"\$content":"int64_array","\$data":\[([^\]]*)\]',
                        r'"\$0xd558e4da":\{"\$content":"int64_array","\$data":\[([^\]]*)\]'):
            for match in re.finditer(pattern, inv):
                for x in match.group(1).split(','):
                    if x.strip():
                        used.add(int(x.strip()))
        high = storage_guid >> 32
        max_low = -1
        for g in used:
            if (g >> 32) == high:
                max_low = max(max_low, g & MASK32)
        low = max_low + 1000
        if low + 2 > MASK32:
            die('no room for new ids')
        new_guid = (high << 32) | low
        if new_guid in used:
            die('new id already in use')
        parents = read_column(inv, PARENTS_COL, main_at)
        storage_str = str(storage_guid)
        if storage_str in parents:
            parent_index = parents.index(storage_str)
        else:
            inv = append_to_column(inv, PARENTS_COL, storage_str, main_at)
            parent_index = len(parents)
        # One row: the motel property under property_storage. The motel has no
        # parking/garage containers, so there is nothing else to add.
        row_index = len(guids)
        inv = append_to_column(inv, GUID_COL, str(new_guid), main_at)
        inv = append_to_column(inv, PARENT_COL, str(parent_index), main_at)
        inv = append_to_column(inv, ITEM_COL, MOTEL_PROPERTY, main_at)
        inv = append_to_column(inv, SLOT_COL, SLOTID_PROPERTY, main_at)
        inv = append_to_column(inv, QTY_COL, '1', main_at)
        inv = append_to_column(inv, FLAG_COL, 'false', main_at)
        inv = append_to_column(inv, ITEMS_COL, str((row_index << 4) | 1), main_at)
        sections[inv_index] = inv
        changes.append('motel added as an owned property (1 row)')

    if ESTATE_LOST_OLD in sections[estate_index]:
        sections[estate_index] = sections[estate_index].replace(ESTATE_LOST_OLD, ESTATE_LOST_NEW)
        changes.append('estate flag set')
    else:
        die('the motel estate entry is in the lost state but has an unexpected estate '
            'column (0x8c060170 is not 1); not touching it.')

    # Rebuild the JSAV container.
    body = head
    for i in range(count):
        entries[i][3] = len(body)
        entries[i][4] = len(sections[i])
        body += sections[i]
        if i < count - 1:
            body += gaps[i]
    body += tail
    pad = 2 + ((16 - ((len(body) + 2) % 16)) % 16)
    out = bytearray((body + '\0' * pad).encode('latin-1'))
    for i in range(count):
        for k in range(5):
            struct.pack_into('<I', out, 16 + 20 * i + 4 * k, entries[i][k])
    output_jsav.write_bytes(out)
    return ', '.join(changes)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Main.
# ---------------------------------------------------------------------------

def running_game_process():
    """Return the command line of a running game process, or None."""
    me = os.getpid()
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit() or int(proc.name) == me:
            continue
        try:
            blob = (proc.joinpath('cmdline').read_bytes().decode('utf-8', 'replace') + ' ' +
                    proc.joinpath('comm').read_text(encoding='utf-8', errors='replace')).lower()
        except OSError:
            continue
        if 'game_scarlett_master' in blob or 'vodka' in blob:
            return blob.strip()
    return None


def main():
    parser = argparse.ArgumentParser(
        description='Restore the Starlet Motel as an owned safehouse in a GTA VI story save (Linux / PengVIn).')
    parser.add_argument('--slot', default='', help='story save to edit, e.g. SARC0012')
    parser.add_argument('--game', default='', help='game_scarlett_master.exe or its folder')
    parser.add_argument('--data', default='',
                        help='folder with 7952987A/saves inside (PengVIn: ~/.local/share/PengVIn/saves)')
    parser.add_argument('--packer', default='', help='jh-savepack binary')
    parser.add_argument('--keep-work', action='store_true', help='keep the temporary work folder')
    parser.add_argument('--yes', action='store_true',
                        help='non-interactive: use the newest save without the motel')
    args = parser.parse_args()

    running = running_game_process()
    if running:
        die(f'{running} is running. Close the game first.')

    data_dir = args.data
    game = args.game
    prompted = False
    if not data_dir:
        candidates = data_dirs_with_saves()
        if len(candidates) == 1:
            data_dir = str(candidates[0][0])
        elif len(candidates) > 1:
            say('Found GTA VI saves in more than one place (newest first):')
            for i, (d, mtime) in enumerate(candidates):
                say(f'  {i + 1}. {d}   (last save {datetime.fromtimestamp(mtime):%Y-%m-%d %H:%M})')
            if not args.yes:
                answer = input('Press Enter for 1 (the one you played last), or type another number: ').strip()
                choice = int(answer) - 1 if re.fullmatch(r'\d+', answer) and 1 <= int(answer) <= len(candidates) else 0
            else:
                choice = 0
            data_dir = str(candidates[choice][0])
    if not data_dir:
        if not sys.stdin.isatty():
            die('no saves found; pass --data <folder with 7952987A/saves inside>')
        data_dir = input('PengVIn data folder (the one with 7952987A/saves inside, '
                         'usually ~/.local/share/PengVIn/saves): ').strip()
        prompted = True
    data_path = Path(data_dir).expanduser()
    saves_root = data_path / TITLE_ID / 'saves'
    if not saves_root.is_dir():
        die(f'no saves found in {saves_root}')

    if not game:
        remembered = load_json(PATHS_MEMORY_FILE)
        sources = ([str(remembered['game'])] if remembered and remembered.get('game') else [])
        sources.append(game_path_from_config())
        for source in sources:
            resolved = resolve_game_exe(source)
            if resolved:
                game = str(resolved)
                break
    if not game:
        if not sys.stdin.isatty():
            die(f'game exe not found; pass --game <path to {GAME_EXE_NAME}>')
        game = input(f'Full path of {GAME_EXE_NAME}: ').strip()
        prompted = True
    game_path = resolve_game_exe(game)
    if not game_path:
        die(f'game exe not found: {game}')
    if prompted:
        try:
            PATHS_MEMORY_FILE.write_text(json.dumps({'data': str(data_path), 'game': str(game_path)}),
                                         encoding='utf-8')
        except OSError:
            pass

    packer = find_packer(args.packer)
    say(f'Saves : {saves_root}')
    say(f'Game  : {game_path}')
    say(f'Packer: {packer}')

    slots = list_save_slots(saves_root)
    if not slots:
        die('no story saves found')

    if not args.slot:
        say('')
        print(f'Checking which of your {len(slots)} saves already have the motel', end='', flush=True)
        for s in slots:
            s['motel'] = motel_state(packer, game_path, s)
            print('.', end='', flush=True)
        print('\n')
        say('Your story saves:')
        green = '\033[32m' if sys.stdout.isatty() else ''
        reset = '\033[0m' if green else ''
        for i, s in enumerate(slots, 1):
            mark = {'yes': '[has the motel]', 'part': '[motel, not finished]',
                    '?': '[could not check]'}.get(s['motel'], '')
            line = (f'  {i:2}. {s["name"]}  {s["title"]:<40} {s["pct"]:5.1f}%  '
                    f'{s["time"]:%Y-%m-%d %H:%M}  {mark}')
            say(green + line + reset if s['motel'] == 'yes' else line)
        say('')
        say('Tip: when the game starts it loads your newest save (often the autosave). '
            'Pick that one, or pick any save and load it from the Load menu.')
        if args.yes:
            candidates = [s for s in sorted(slots, key=lambda s: -s['time'].timestamp())
                          if s['motel'] != 'yes']
            if not candidates:
                die('every save already has the motel')
            s = candidates[0]
        else:
            if not sys.stdin.isatty():
                die('no save picked; pass --slot SARC#### or --yes')
            pick = input('Number of the save to restore the Starlet Motel in: ').strip()
            if not re.fullmatch(r'\d+', pick) or not (1 <= int(pick) <= len(slots)):
                die('no such number')
            s = slots[int(pick) - 1]
    else:
        s = next((x for x in slots if x['name'] == args.slot), None)
        if not s:
            die(f'no story save named {args.slot}')
    say(f"Save: {s['name']}  {s['title']}  ({s['ver']})")

    # Work folder, backup, edit, verify, write as a new version.
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    work = Path(tempfile.mkdtemp(prefix=f'StarletMotel-{stamp}-'))
    staged = None  # the save-folder staging dir; cleaned up below if we die mid-way
    try:
        docs = Path.home() / 'Documents'
        if not docs.is_dir():
            docs = Path.home()
        backup = docs / 'StarletMotel-backups' / f'saves-{stamp}'
        say(f'Backing up all saves to {backup} ...')
        shutil.copytree(saves_root, backup)
        if not (backup / s['dir'].parent.parent.name).is_dir():
            die('the backup did not complete')

        old_data = s['ver'] / s['data']
        old_head = s['ver'] / s['head']
        in_jsav, out_jsav = work / 'in.jsav', work / 'out.jsav'
        say('Decrypting the save...')
        run_packer(packer, ['unpack', str(game_path), str(old_data), str(in_jsav)])

        say('Editing...')
        changes = apply_motel_edit(in_jsav, out_jsav)
        if changes is None:
            sys.exit(0)  # nothing to do; the finally below removes the work folder
        say('Edited: ' + changes)

        # Encrypt, read back, write as a new version.
        new_data, new_head, back_jsav = work / 'new0', work / 'new1', work / 'back.jsav'
        say('Encrypting with the save packer...')
        run_packer(packer, ['pack', str(game_path), str(out_jsav), str(old_data), str(old_head),
                            str(new_data), str(new_head)])
        run_packer(packer, ['unpack', str(game_path), str(new_data), str(back_jsav)])
        if sha256_of(out_jsav) != sha256_of(back_jsav):
            die('the encrypted save did not read back the same')
        say('Read back: identical.')

        nn = max([int(m.group(1)) for d in s['dir'].iterdir() if d.is_dir()
                  for m in [re.fullmatch(r'v([1-9][0-9]*)(\.new)?', d.name)] if m] or [0]) + 1
        staged, final = s['dir'] / f'v{nn}.new', s['dir'] / f'v{nn}'
        staged.mkdir()
        for f in s['ver'].iterdir():
            if not f.is_file():
                continue
            dst = staged / f.name
            if f.name == s['data']:
                shutil.copy2(new_data, dst)
            elif f.name == s['head']:
                shutil.copy2(new_head, dst)
            else:
                shutil.copy2(f, dst)
        if sha256_of(staged / s['data']) != sha256_of(new_data):
            shutil.rmtree(staged, ignore_errors=True)
            die('the copy into the save folder did not check out')
        staged.rename(final)
        say('')
        say(f"DONE. {s['name']} now owns the Starlet Motel: {final}")
        say(f"Load '{s['title']}' in game. To undo, delete the folder v{nn} (the old "
            f"version {s['ver'].name} is still there),")
        say(f'or put back the backup in {backup}.')
    finally:
        # Success, die() or an exception: leave no debris behind - the work
        # folder (unless --keep-work) and the staged v<N>.new folder, if we
        # died before the rename.
        if not args.keep_work:
            shutil.rmtree(work, ignore_errors=True)
        if staged is not None and staged.is_dir():
            shutil.rmtree(staged, ignore_errors=True)


if __name__ == '__main__':
    main()
