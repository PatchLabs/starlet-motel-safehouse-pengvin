#!/usr/bin/env python3
# Own Starlet Motel - restores the Starlet Motel (Port Gellhorn) as an owned safehouse property in a
# GTA VI (VODKA) story save. Part of "Starlet Motel Safehouse - Restored, post-Chapter 2".
# GPL-3.0 (see LICENSE-GPL-3.0.txt). Adapted from the Jason's House ownership tool (same save format).
#
# What it changes in the save you pick (nothing else):
#   1. Adds the motel to Lucia's inventory as an owned property: property 0x2bfc1c7d under
#      property_storage (the motel has no parking/garage containers, unlike Jason's house).
#   2. Sets the motel's estate entry (0x25dab739) flag 0x67d26872 from 0 to 1 (the lost-safehouse
#      state -> owned). The estate column (0x8c060170 = 1) is left as-is.
# It only edits post-Chapter-2 saves (motel boarded up, room 06 lost): on any other save it stops
# with a clear message and writes nothing.
# The save is decrypted and encrypted again by jh-savepack (the Linux build of the C port from
# GTA6SaveEditor's xbox_crypt.py, GPL-3.0, built from source/ next to this tool if needed), which uses
# your own game_scarlett_master.exe. It is written as a NEW version of the slot (v<N+1>) next to the old
# one, so the old version stays on disk; a backup of every save is made first.
#
# Usage:
#   python3 Own-StarletMotel.py                       # list your saves, pick one
#   python3 Own-StarletMotel.py --slot SARC0012       # give the motel in that slot
#   python3 Own-StarletMotel.py --yes                 # same, for the newest save without the motel
# Options: --game <exe-or-folder>, --data <folder with 7952987A/saves inside>, --packer <jh-savepack>,
#          --keep-work (keep the temp folder), --yes (non-interactive).
import argparse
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

TITLE = '7952987A'
M32 = 0xFFFFFFFF
INV_HASH = 3556088414  # inventory section
MOTEL, SP, STORAGE = '737942653', '3919519363', '3134384386'  # 0x2bfc1c7d, slotid_property, property_storage
K_GUID = '$0xb4bfeab1'; K_PARENT = '$0xc5730137'; K_ITEM = '$0xbe8e255c'; K_SLOT = '$0x12ae4287'
K_QTY = '$0xe3fead7a'; K_FLAG = '$0x63b44f39'; K_ITEMS = '$0xabb1e011'; K_PARENTS = '$0xd558e4da'
ESTATE_KEY = '"$key":"0x25dab739"'                     # the motel's estate entry, in any state
ESTATE_LOST = '{"$key":"0x25dab739","$0x67d26872":0,'  # lost-safehouse state (flag 0), any estate column
ESTATE_OLD = '{"$key":"0x25dab739","$0x67d26872":0,"$0x8c060170":1}'
ESTATE_NEW = '{"$key":"0x25dab739","$0x67d26872":1,"$0x8c060170":1}'
GAME_EXE = 'game_scarlett_master.exe'

def say(t): print(t)
def fail(t):
    print(); print(f'STOPPED: {t}', file=sys.stderr); print('Nothing was written to your saves.'); sys.exit(1)

def u32(b, at): return struct.unpack_from('<I', b, at)[0]

# ---------------- where things are (Linux) ----------------
# PengVIn keeps its saves under ~/.local/share/PengVIn/saves/<TITLE>/saves and the game path in
# ~/.config/PengVIn/config.toml. Any other data folder on the system with <dir>/7952987A/saves inside is
# found too (newest save first, like the Windows tool). -Data / -Game override; a path typed once is
# remembered in jh-paths.json next to this tool.
def read_json(p):
    try: return json.loads(Path(p).read_text(encoding='utf-8'))
    except Exception: return None

HERE = Path(__file__).resolve().parent
REMEMBER = HERE / 'jh-paths.json'

def find_data_dirs():
    found = []  # (dir, newest_mtime)
    seen = set()
    def add(d):
        d = d.resolve() if d.exists() else None
        if not d or d in seen: return
        sr = d / TITLE / 'saves'
        if not sr.is_dir(): return
        seen.add(d)
        newest = 0.0
        for f in sr.rglob('*'):
            try:
                if f.is_file(): newest = max(newest, f.stat().st_mtime)
            except OSError: pass
        found.append((d, newest))
    kept = read_json(REMEMBER)
    if kept and kept.get('data'): add(Path(str(kept['data']).replace('\\', os.sep)))
    share = Path.home() / '.local' / 'share'
    if share.is_dir():
        for app in sorted(share.iterdir()):
            if app.is_dir(): add(app / 'saves' if (app / 'saves' / TITLE / 'saves').is_dir() else app)
    found.sort(key=lambda x: -x[1])
    return found

def config_game():
    try:
        for line in (Path.home() / '.config' / 'PengVIn' / 'config.toml').read_text(encoding='utf-8').splitlines():
            m = re.match(r'\s*game\s*=\s*"([^"]+)"', line)
            if m: return m.group(1)
    except OSError: pass
    return None

def resolve_game(g):
    if not g: return None
    p = Path(g)
    if p.is_dir(): p = p / GAME_EXE
    return p if p.is_file() else None

# ---------------- the story slots ----------------
def read_manifest(path):
    b = path.read_bytes(); at = 0; out = []
    while at + 4 <= len(b):
        n = u32(b, at); at += 4
        if at + n > len(b): return None
        out.append(b[at:at + n].decode('utf-8', 'replace')); at += n
    return out

def list_slots(saves_root):
    slots = []
    for user in sorted(saves_root.iterdir()):
        if not user.is_dir(): continue
        for cont in sorted(user.iterdir()):
            if not cont.is_dir(): continue
            for sdir in sorted(cont.iterdir()):
                if not sdir.is_dir(): continue
                vers = sorted((v for v in sdir.iterdir()
                               if v.is_dir() and re.fullmatch(r'v[1-9][0-9]*', v.name)),
                              key=lambda v: -int(v.name[1:]))
                for v in vers:
                    mf = v / 'manifest'
                    if not mf.is_file(): continue
                    m = read_manifest(mf)
                    if not m or len(m) < 4 or not re.fullmatch(r'SARC\d{4}', m[0]): break
                    blobs = m[2:]
                    if 'Save Game Data' not in blobs or 'Save Game Header' not in blobs: break
                    di, hi = str(blobs.index('Save Game Data')), str(blobs.index('Save Game Header'))
                    f0, f1 = v / di, v / hi
                    if not f0.is_file() or not f1.is_file(): break
                    h = f0.read_bytes()[:0x170]
                    if h[:4] != b'ASAV': break
                    title = h[0x28:0x128].decode('utf-16-le', 'replace').split('\0')[0]
                    pct = struct.unpack_from('<f', h, 0x158)[0]
                    ts = struct.unpack_from('<Q', h, 0x20)[0]
                    slots.append(dict(name=m[0], title=title, pct=pct, time=datetime.fromtimestamp(ts),
                                      dir=sdir, ver=v, n=int(v.name[1:]), data=di, head=hi, manifest=m))
                    break
    slots.sort(key=lambda s: s['name'])
    return slots

# ---------------- jh-savepack ----------------
def find_packer(arg):
    if arg:
        p = Path(arg)
        if p.is_file() and os.access(p, os.X_OK): return p
        fail(f'jh-savepack not found at {arg}')
    cand = HERE / 'jh-savepack'
    if cand.is_file() and os.access(cand, os.X_OK): return cand
    w = shutil.which('jh-savepack')
    if w: return Path(w)
    # build it from the source next to this tool
    src = HERE / 'source'
    if (src / 'jh_savepack.c').is_file() and (src / 'jh_call_x64.S').is_file():
        for cc in ('cc', 'gcc', 'clang'):
            if shutil.which(cc):
                say(f'Building jh-savepack with {cc} ...')
                r = subprocess.run([cc, '-O2', '-o', str(cand), str(src / 'jh_savepack.c'), str(src / 'jh_call_x64.S')],
                                   capture_output=True, text=True)
                if r.returncode == 0:
                    os.chmod(cand, 0o755)
                    return cand
                fail(f'{cc} could not build jh-savepack: {r.stderr.strip()[:400]}')
    fail('jh-savepack is missing (looked for ./jh-savepack, on PATH, and source/ to build from). '
         f'Build it with: cc -O2 -o jh-savepack source/jh_savepack.c source/jh_call_x64.S')

def helper(packer, args, check=True):
    r = subprocess.run([str(packer), *args], capture_output=True, text=True)
    text = (r.stdout + r.stderr).strip()
    ok = r.returncode == 0
    try: ok = bool(json.loads(r.stdout.strip().splitlines()[-1]).get('ok'))
    except Exception: pass
    if not ok and check: fail('jh-savepack said: ' + text)
    return ok, text# ---------------- which saves already have the motel ----------------
# The same test as the edit below (motel property 0x2bfc1c7d in the property slot of the inventory's
# main list, and no estate entry 0x25dab739 left with its flag at 0), on each save's newest version,
# decrypted by jh-savepack into a temp file that is deleted right after.
def col(t, key, m0):
    k = t.find('"' + key + '":', m0)
    if k < 0: return None
    a = t.index('[', k); z = t.index(']', a)
    inner = t[a + 1:z].strip()
    return [] if not inner else [x.strip() for x in inner.split(',')]

def motel_mark(packer, game, s):
    tmp = Path(tempfile.gettempdir()) / f'jh-look-{os.urandom(8).hex()}.jsav'
    try:
        ok, _ = helper(packer, ['unpack', str(game), str(s['ver'] / s['data']), str(tmp)], check=False)
        if not ok or not tmp.is_file(): return '?'
        b = tmp.read_bytes()
        if b[:4] != b'JSAV': return '?'
        n = u32(b, 8) + u32(b, 12)
        inv = None; flag_off = False
        for i in range(n):
            o2 = 16 + 20 * i
            off, size = u32(b, o2 + 12), u32(b, o2 + 16)
            txt = b[off:off + size].decode('latin-1')
            if u32(b, o2) == INV_HASH: inv = txt
            if ESTATE_LOST in txt: flag_off = True
        if inv is None: return '?'
        p0 = inv.find('"$0x789bdd41":')
        if p0 < 0: return '?'
        m0 = inv.find('"$0xfc8f2620":', p0 + 1)
        if m0 < 0: return '?'
        it = col(inv, '$0xbe8e255c', m0); sl = col(inv, '$0x12ae4287', m0)
        if it is None or sl is None or len(it) != len(sl): return '?'
        for i in range(len(it)):
            if it[i] == MOTEL and sl[i] == SP: return 'part' if flag_off else 'yes'
        return 'no'
    except Exception:
        return '?'
    finally:
        tmp.unlink(missing_ok=True)

# ---------------- the edit (Own-JasonsHouse.ps1, same logic) ----------------
def arr_span(t, key, m0):
    k = t.find('"' + key + '":', m0)
    if k < 0: fail(f'column {key} not found')
    a = t.index('[', k); z = t.index(']', a)
    return a + 1, z

def arr(t, key, m0):
    s, z = arr_span(t, key, m0)
    inner = t[s:z].strip()
    return [] if not inner else [x.strip() for x in inner.split(',')]

def append(t, key, val, m0):
    s, z = arr_span(t, key, m0)
    sep = ',' if t[s:z].strip() else ''
    return t[:z] + sep + val + t[z:]

def edit_jsav(in_j, out_j):
    b = in_j.read_bytes()
    if b[:4] != b'JSAV': fail('not a JSAV save')
    n = u32(b, 8) + u32(b, 12)
    ents = [list(struct.unpack_from('<5I', b, 16 + 20 * i)) for i in range(n)]
    secs, gaps = [], []
    for i in range(n):
        secs.append(b[ents[i][3]:ents[i][3] + ents[i][4]].decode('latin-1'))
        if i < n - 1:
            e = ents[i][3] + ents[i][4]
            gaps.append(b[e:ents[i + 1][3]].decode('latin-1'))
    head = b[:ents[0][3]].decode('latin-1')
    end = ents[-1][3] + ents[-1][4]
    tail = b[end:end + 4].decode('latin-1')
    if tail != ']\r\n}': fail('unexpected save layout (tail)')

    iv = -1
    for i in range(n):
        if ents[i][0] == INV_HASH: iv = i
    if iv < 0: fail('inventory section not found')
    t = secs[iv]
    p0 = t.find('"$0x789bdd41":')
    if p0 < 0: fail('inventory list not found')
    m0 = t.find('"$0xfc8f2620":', p0 + 1)
    if m0 < 0: fail('inventory main list not found')
    guids = arr(t, K_GUID, m0); items = arr(t, K_ITEM, m0); slots_col = arr(t, K_SLOT, m0)
    for c in (K_PARENT, K_QTY, K_FLAG):
        if len(arr(t, c, m0)) != len(guids): fail('inventory columns differ in length')
    if len(items) != len(guids) or len(slots_col) != len(guids): fail('inventory columns differ in length')

    owned = False; sg = None; n_store = 0
    for i in range(len(guids)):
        if items[i] == MOTEL and slots_col[i] == SP: owned = True
        if items[i] == STORAGE: sg = int(guids[i]); n_store += 1

    # Post-Chapter-2 gate: only edit a save actually in the lost-safehouse state. The estate entry
    # must exist (a save from before Chapter 2 has no boarded-up motel to hand back), and its
    # ownership flag must still be 0. Anything else stops here, before any change is made.
    estate_idx = -1
    for i in range(n):
        if ESTATE_KEY in secs[i]: estate_idx = i; break
    if estate_idx < 0:
        fail('this save has no Starlet Motel estate entry (0x25dab739) - it is not a post-Chapter 2 '
             'save (the motel is not boarded up / lost in it). Pick a save from after Chapter 2.')
    if ESTATE_LOST not in secs[estate_idx]:
        if owned:
            say(''); say('The Starlet Motel is already an owned property in this save. Nothing to do.')
        else:
            say(''); say('The Starlet Motel estate entry in this save is not in the lost state '
                         '(its ownership flag is not 0). Nothing to do; no save was changed.')
        return None  # caller cleans up the work folder and exits 0

    changes = []
    if not owned:
        if n_store != 1: fail(f'property_storage found {n_store} times (expected once)')
        used = set()  # every GUID in use, in all inventories
        for rx in (r'"\$0xb4bfeab1":\{"\$content":"int64_array","\$data":\[([^\]]*)\]',
                   r'"\$0xd558e4da":\{"\$content":"int64_array","\$data":\[([^\]]*)\]'):
            for mm in re.finditer(rx, t):
                for x in mm.group(1).split(','):
                    if x.strip(): used.add(int(x.strip()))
        hi = sg >> 32
        max_low = -1
        for g in used:
            if (g >> 32) == hi: max_low = max(max_low, g & M32)
        lo0 = max_low + 1000
        if lo0 + 2 > M32: fail('no room for new ids')
        new = [(hi << 32) | (lo0 + k) for k in range(1)]
        for g in new:
            if g in used: fail('new id already in use')
        pg, = new
        parents = arr(t, K_PARENTS, m0)
        sg_s = str(sg)
        if sg_s in parents:
            p_store = parents.index(sg_s)
        else:
            t = append(t, K_PARENTS, sg_s, m0); p_store = len(parents); parents = arr(t, K_PARENTS, m0)
        # one row: the motel property under property_storage (no parking/garage containers - the motel has none)
        rows = [(pg, p_store, MOTEL, SP)]
        row = len(guids)
        for r in rows:
            t = append(t, K_GUID, str(r[0]), m0); t = append(t, K_PARENT, str(r[1]), m0)
            t = append(t, K_ITEM, r[2], m0); t = append(t, K_SLOT, r[3], m0)
            t = append(t, K_QTY, '1', m0); t = append(t, K_FLAG, 'false', m0)
            t = append(t, K_ITEMS, str((row << 4) | 1), m0); row += 1
        secs[iv] = t
        changes.append('motel added as an owned property (1 row)')
    if ESTATE_OLD in secs[estate_idx]:
        secs[estate_idx] = secs[estate_idx].replace(ESTATE_OLD, ESTATE_NEW)
        changes.append('estate flag set')
    else:
        fail('the motel estate entry is in the lost state but has an unexpected estate column '
             '(0x8c060170 is not 1); not touching it.')

    # rebuild the JSAV
    body = head
    for i in range(n):
        ents[i][3] = len(body); ents[i][4] = len(secs[i])
        body += secs[i]
        if i < n - 1: body += gaps[i]
    body += tail
    pad = 2 + ((16 - ((len(body) + 2) % 16)) % 16)
    nb = bytearray((body + '\0' * pad).encode('latin-1'))
    for i in range(n):
        for k in range(5):
            struct.pack_into('<I', nb, 16 + 20 * i + 4 * k, ents[i][k])
    out_j.write_bytes(nb)
    return ', '.join(changes)

def sha256(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
    return h.hexdigest()

# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser(description="Restore the Starlet Motel as an owned safehouse in a GTA VI story save (Linux / PengVIn).")
    ap.add_argument('--slot', default='', help='story save to edit, e.g. SARC0012')
    ap.add_argument('--game', default='', help='game_scarlett_master.exe or its folder')
    ap.add_argument('--data', default='', help='folder with 7952987A/saves inside (PengVIn: ~/.local/share/PengVIn/saves)')
    ap.add_argument('--packer', default='', help='jh-savepack binary')
    ap.add_argument('--keep-work', action='store_true', help='keep the temporary work folder')
    ap.add_argument('--yes', action='store_true', help='non-interactive: use the newest save without the motel')
    a = ap.parse_args()

    # the game must not be running
    me = os.getpid()
    for p in Path('/proc').iterdir():
        if not p.name.isdigit() or int(p.name) == me: continue
        try:
            blob = ((p / 'cmdline').read_bytes().decode('utf-8', 'replace') + ' ' +
                    (p / 'comm').read_text(encoding='utf-8', errors='replace')).lower()
        except OSError: continue
        if 'game_scarlett_master' in blob or 'vodka' in blob:
            fail(f'{blob.strip()} is running. Close the game first.')

    data = a.data; game = a.game; asked = False
    if not data:
        found = find_data_dirs()
        if len(found) == 1:
            data = str(found[0][0])
        elif len(found) > 1:
            say('Found GTA VI saves in more than one place (newest first):')
            for i, (d, mt) in enumerate(found):
                say(f'  {i + 1}. {d}   (last save {datetime.fromtimestamp(mt):%Y-%m-%d %H:%M})')
            if not a.yes:
                ans = input('Press Enter for 1 (the one you played last), or type another number: ').strip()
                k = int(ans) - 1 if re.fullmatch(r'\d+', ans) and 1 <= int(ans) <= len(found) else 0
            else: k = 0
            data = str(found[k][0])
    if not data:
        if not sys.stdin.isatty(): fail('no saves found; pass --data <folder with 7952987A/saves inside>')
        data = input('PengVIn data folder (the one with 7952987A/saves inside, usually ~/.local/share/PengVIn/saves): ').strip()
        asked = True
    data_p = Path(data).expanduser()
    saves_root = data_p / TITLE / 'saves'
    if not saves_root.is_dir(): fail(f'no saves found in {saves_root}')

    if not game:
        kept = read_json(REMEMBER)
        for t in ([str(kept['game'])] if kept and kept.get('game') else []) + [config_game()]:
            g = resolve_game(t)
            if g: game = str(g); break
    if not game:
        if not sys.stdin.isatty(): fail(f'game exe not found; pass --game <path to {GAME_EXE}>')
        game = input(f'Full path of {GAME_EXE}: ').strip()
        asked = True
    game_p = resolve_game(game)
    if not game_p: fail(f'game exe not found: {game}')
    if asked:
        try: REMEMBER.write_text(json.dumps({'data': str(data_p), 'game': str(game_p)}), encoding='utf-8')
        except OSError: pass

    packer = find_packer(a.packer)
    say(f'Saves : {saves_root}')
    say(f'Game  : {game_p}')
    say(f'Packer: {packer}')

    slots = list_slots(saves_root)
    if not slots: fail('no story saves found')

    if not a.slot:
        say(''); print(f'Checking which of your {len(slots)} saves already have the motel', end='', flush=True)
        for s in slots:
            s['motel'] = motel_mark(packer, game_p, s); print('.', end='', flush=True)
        print('\n')
        say('Your story saves:')
        green = '\033[32m' if sys.stdout.isatty() else ''
        reset = '\033[0m' if green else ''
        for i, s in enumerate(slots, 1):
            mark = {'yes': '[has the motel]', 'part': '[motel, not finished]', '?' : '[could not check]'}.get(s['motel'], '')
            line = f'  {i:2}. {s["name"]}  {s["title"]:<40} {s["pct"]:5.1f}%  {s["time"]:%Y-%m-%d %H:%M}  {mark}'
            say(green + line + reset if s['motel'] == 'yes' else line)
        say('')
        say("Tip: when the game starts it loads your newest save (often the autosave). Pick that one, or pick any save and load it from the Load menu.")
        if a.yes:
            cand = [s for s in sorted(slots, key=lambda s: -s['time'].timestamp()) if s['motel'] != 'yes']
            if not cand: fail('every save already has the motel')
            s = cand[0]
        else:
            if not sys.stdin.isatty(): fail('no save picked; pass --slot SARC#### or --yes')
            pick = input('Number of the save to restore the Starlet Motel in: ').strip()
            if not re.fullmatch(r'\d+', pick) or not (1 <= int(pick) <= len(slots)): fail('no such number')
            s = slots[int(pick) - 1]
    else:
        s = next((x for x in slots if x['name'] == a.slot), None)
        if not s: fail(f'no story save named {a.slot}')
    say(f"Save: {s['name']}  {s['title']}  ({s['ver']})")

    # work folder, backup
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    work = Path(tempfile.mkdtemp(prefix=f'StarletMotel-{stamp}-'))
    staged = None  # save-folder staging dir; the finally below removes it if we die mid-way
    try:
        docs = Path.home() / 'Documents'
        if not docs.is_dir(): docs = Path.home()
        backup = docs / 'StarletMotel-backups' / f'saves-{stamp}'
        say(f'Backing up all saves to {backup} ...')
        shutil.copytree(saves_root, backup)
        if not (backup / s['dir'].parent.parent.name).is_dir(): fail('the backup did not complete')

        old0 = s['ver'] / s['data']; old1 = s['ver'] / s['head']
        in_j, out_j = work / 'in.jsav', work / 'out.jsav'
        say('Decrypting the save...')
        helper(packer, ['unpack', str(game_p), str(old0), str(in_j)])

        say('Editing...')
        changes = edit_jsav(in_j, out_j)
        if changes is None:
            sys.exit(0)  # nothing to do; the finally below removes the work folder
        say('Edited: ' + changes)

        # encrypt, read back, write as a new version
        new0, new1, back = work / 'new0', work / 'new1', work / 'back.jsav'
        say('Encrypting with the save packer...')
        helper(packer, ['pack', str(game_p), str(out_j), str(old0), str(old1), str(new0), str(new1)])
        helper(packer, ['unpack', str(game_p), str(new0), str(back)])
        if sha256(out_j) != sha256(back): fail('the encrypted save did not read back the same')
        say('Read back: identical.')

        nn = max([int(m.group(1)) for d in s['dir'].iterdir() if d.is_dir()
                  for m in [re.fullmatch(r'v([1-9][0-9]*)(\.new)?', d.name)] if m] or [0]) + 1
        staged, final = s['dir'] / f'v{nn}.new', s['dir'] / f'v{nn}'
        staged.mkdir()
        for f in s['ver'].iterdir():
            if not f.is_file(): continue
            dst = staged / f.name
            if f.name == s['data']: shutil.copy2(new0, dst)
            elif f.name == s['head']: shutil.copy2(new1, dst)
            else: shutil.copy2(f, dst)
        if sha256(staged / s['data']) != sha256(new0):
            shutil.rmtree(staged, ignore_errors=True); fail('the copy into the save folder did not check out')
        staged.rename(final)
        say('')
        say(f"DONE. {s['name']} now owns the Starlet Motel: {final}")
        say(f"Load '{s['title']}' in game. To undo, delete the folder v{nn} (the old version {s['ver'].name} is still there),")
        say(f'or put back the backup in {backup}.')
    finally:
        # success, fail() or an exception: leave no debris behind - the work folder (unless
        # --keep-work) and the staged v<N>.new folder, if we died before the rename.
        if not a.keep_work:
            shutil.rmtree(work, ignore_errors=True)
        if staged is not None and staged.is_dir():
            shutil.rmtree(staged, ignore_errors=True)

if __name__ == '__main__':
    main()