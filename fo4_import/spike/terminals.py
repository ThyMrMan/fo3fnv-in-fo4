"""FNV terminals (TERM) as Fallout 4 terminals, for the cell spike.

Each FNV terminal keeps its FormID. Its welcome text (DESC) is the body
text (BTXT); each menu item keeps its text (ITXT), result text (RNAM) and
conditions, and takes FO4's item type: a sub-menu opens that TERM (4), a
displayed note shows its text (8, UNAM) or picture (16, VNAM), ForceTerminalBack returns
to the top level (5), Force Redraw redraws (6), anything else shows its
result (8). An item's script runs as the TERM's fragment
(script_convert.terminal_fragments). The mesh is FNV's with its screen made
FO4's (nif.terminal); the user stands where vanilla's desk terminal puts
them relative to its screen, with the template's keywords and marker
(DN054_ZekesTerminal). FNV locks the terminal on the base (difficulty,
Leveled, Unlocked); FO4 on each reference (XLOC level, as vanilla's). FNV's
looping sound (the computer hum) is not written: Fallout4.exe's furniture
loader, which terminals share (0x44B814), reads every SNAM as marker data,
so a Looping Sound SNAM ahead of the markers crashes the game on load.

See: docs/fork/fo4_pipeline.md#terminals
"""

import math
import re
import struct
from pathlib import Path

import numpy as np

from fo4_import.base.source_fault import without_fault
from fo4_import.base.vmad import object_scripts, terminal_fragments
from fo4_import.base.writer import pack_fo4_record
from fo4_import.nif.convert_static import fo4_texture, texture_source
from fo4_import.nif.texture_look import look_tag
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.alternates import placed_looks
from fo4_import.spike.say_topics import blocker, conditions_of, conditions_under
from fo4_import.spike.script import TERMINAL, record_name
from fo4_import.spike.statics import copy_texture, terminal_assets
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord
from script_convert.terminal_fragments import fragment_items, fragment_name

#: Vanilla DN054_ZekesTerminal (TerminalOn.nif on a desk) and the fields a converted terminal copies from it.
TEMPLATE, KEPT = 0x1F2B69, (b'KSIZ', b'KWDA', b'PNAM', b'FNAM', b'MNAM', b'WBDT', b'XMRK')
#: The user's spot from the screen's centre, out and down: TerminalOn.nif's screen (0, -5.8, 79.3), template's (0, -61, 0).
REACH, BELOW = 55.2, 79.3
#: A marker's entry sides and their 3 unused bytes, as all 777 vanilla terminal markers.
ENTRY = b'\xff' * 4
#: FO4 menu item types (ANAM): sub-menu, return to top level, force redraw, display text, display image.
SUBMENU, TOP_LEVEL, REDRAW, DISPLAY, PICTURE = 4, 5, 6, 8, 16
#: FNV item flag Force Redraw; TERM DNAM flags Leveled and Unlocked; difficulty Requires Key.
FORCE_REDRAW, LEVELED, UNLOCKED, REQUIRES_KEY = 0x2, 0x1, 0x2, 5
#: FO4 XLOC: lock level per FNV difficulty step (0 to 100, as vanilla's), the level only a key opens, Leveled.
LOCK_STEP, KEY_ONLY, LEVELED_LOCK = 25, 255, 0x4
#: FNV NOTE DATA types of a text and an image note.
TEXT_NOTE, IMAGE_NOTE = 1, 2
_BACK = re.compile(r'^\s*forceterminalback\b', re.I | re.M)


def marker(screen: 'tuple | None') -> bytes:
    """SNAM: the user's spot and heading before `screen` (centre, facing); the origin without a screen."""
    if screen is None:
        return pack_subrecord('SNAM', struct.pack('<4fI', 0.0, 0.0, 0.0, 0.0, 0) + ENTRY)
    centre, facing = screen[:2]
    length = math.hypot(facing[0], facing[1]) or 1.0
    fx, fy = facing[0] / length, facing[1] / length
    spot = (centre[0] + fx * REACH, centre[1] + fy * REACH, centre[2] - BELOW)
    return pack_subrecord('SNAM', struct.pack('<4fI', *spot, math.atan2(-fx, -fy) % math.tau, 0) + ENTRY)


def item_type(rec: dict, item: int, shown: int) -> int:
    """FO4 ANAM of FNV item `item` of `rec`; `shown`: that of the note it displays, 0 without one."""
    if rec.get(f'Item[{item}].SubMenu'):
        return SUBMENU
    if shown:
        return shown
    if _BACK.search(rec.get(f'Item[{item}].Script') or ''):
        return TOP_LEVEL
    return REDRAW if int(rec.get(f'Item[{item}].Flags') or 0) & FORCE_REDRAW else DISPLAY


def _zstr(sig: str, text: str) -> bytes:
    """A null-terminated string subrecord."""
    return pack_string_subrecord(sig, text)


def note_picture(builder, rec: dict) -> str:
    """The FO4 texture path of FNV image note `rec`'s picture, copied into the data folder; '' for a note authored
    with none (Honest Hearts' Grand Staircase note)."""
    if not rec.get('XNAM'):
        return ''
    source = texture_source(rec['XNAM'])
    copy_texture(builder.export_dir, builder.data_dir, source)
    return fo4_texture(source)


class Terminals:
    """FO4 TERMs for FNV terminals, each made once (a sub-menu with the terminal that opens it)."""

    def __init__(self, builder, export_dir: Path):
        """Terminals written through `builder`; `held` are those made before its condition forms were known."""
        self.builder, self.export_dir, self.held = builder, export_dir, []
        self.records = {int(r['FormID'], 16): r for r in export_records(export_dir, 'TERM')}
        self.notes = {int(r['FormID'], 16): r for r in export_records(export_dir, 'NOTE')}
        self.made, self.looks = {}, {}
        found = next((r for r, _ in walk(builder.fo4, b'TERM') if r.form_id == TEMPLATE), None)
        self.template = {tag: data for tag, data in subrecords(found.body) if tag in KEPT}

    def term(self, fnv: int) -> 'int | None':
        """The FO4 TERM of FNV terminal `fnv`, made once (write_held); None when FNV has no such terminal."""
        if fnv not in self.made:
            rec = self.records.get(fnv)
            self.made[fnv] = self.builder.fnv_id(fnv) if rec else None
            if rec:
                self.held.append((self.made[fnv], rec, self._head(rec)))
                self.write_held()
        return self.made[fnv]

    def write_held(self) -> None:
        """Write the terminals made so far once the build's condition forms are known (scripts.gate_forms).
        See: docs/fork/fo4_pipeline.md#terminal-conditions
        """
        while self.held and self.builder.scripts.gate_forms:
            fid, rec, head = self.held.pop(0)
            self.builder.writer.add_record('TERM', pack_fo4_record('TERM', fid, 0, head + self._items(rec)))
            self.builder.counts['TERM'] += 1

    def move(self, ref: dict) -> 'np.ndarray | None':
        """The 4x4 `ref`'s terminal mesh was moved by (nif.terminal), or None."""
        rec = self.records.get(int(ref['NAME'], 16))
        screen = self.looks.get(self._key(rec), (None, None))[1] if rec else None
        return screen[2] if screen else None

    @staticmethod
    def _key(rec: dict) -> str:
        """`looks`' key of FNV terminal `rec`: its model in its look."""
        return rec.get('Model.MODL', '') + look_tag(placed_looks().get(int(rec['FormID'], 16), ()))

    def _look(self, rec: dict) -> tuple:
        """((FO4 model, bounds), screen) of FNV terminal `rec`'s mesh in its look (placed_looks), converted once;
        screen None without one. A source fault falls to builder.base_mesh(), which leaves it without the model."""
        key, model, look = self._key(rec), rec['Model.MODL'], placed_looks().get(int(rec['FormID'], 16), ())
        if key not in self.looks:
            made = without_fault(terminal_assets, self.export_dir, model, self.builder.data_dir, look)
            if made is not None:
                self.builder.meshes[f'{key}#terminal'] = made[0]
            self.looks[key] = made or (self.builder.base_mesh(rec), None)
        return self.looks[key]

    def _head(self, rec: dict) -> bytes:
        """The FO4 TERM of FNV terminal `rec` up to its menu items."""
        (path, bounds), screen = self._look(rec) if rec.get('Model.MODL') else (('', None), None)
        bounds = bounds or tuple(int(rec.get(f'OBND.{k}', 0)) for k in ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2'))
        subs = _zstr('EDID', f'FNV_{rec["EditorID"]}') + self._vmad(rec)
        subs += pack_subrecord('OBND', struct.pack('<6h', *bounds)) + _zstr('FULL', rec.get('FULL', ''))
        subs += _zstr('MODL', path) if path else b''
        subs += b''.join(pack_subrecord(tag.decode(), data) for tag, data in self.template.items()
                         if tag != b'XMRK' or path)
        return subs + marker(screen) + self._body(rec.get('DESC', ''))

    @staticmethod
    def _body(text: str) -> bytes:
        """BSIZ and the body text (BTXT); count 0 without text, as 368 vanilla."""
        if not text:
            return pack_subrecord('BSIZ', struct.pack('<I', 0))
        return pack_subrecord('BSIZ', struct.pack('<I', 1)) + _zstr('BTXT', text)

    def _items(self, rec: dict) -> bytes:
        """ISIZ and the menu items whose conditions convert."""
        items = [self._item(rec, i) for i in range(max(int(rec.get('ItemCount') or 0), 0))]
        kept = [item for item in items if item is not None]
        return pack_subrecord('ISIZ', struct.pack('<I', len(kept))) + b''.join(kept)

    def _item(self, rec: dict, item: int) -> 'bytes | None':
        """One menu item (ID item + 1); None, counted with the test that stops it, when its conditions cannot
        convert."""
        tests, known = conditions_under(rec, f'Item[{item}].'), self.builder.scripts.gate_forms
        conditions = conditions_of(tests, *known)
        if conditions is None:
            self.builder.counts[f'terminal item left out: {blocker(tests, *known)} ({rec["EditorID"]})'] += 1
            return None
        prefix, (note, shown) = f'Item[{item}].', self._shown(rec.get(f'Item[{item}].Note', ''))
        kind = item_type(rec, item, note)
        out = _zstr('ITXT', rec.get(prefix + 'Text', ''))
        out += _zstr('RNAM', rec[prefix + 'Result']) if rec.get(prefix + 'Result') else b''
        out += pack_subrecord('ANAM', bytes([kind])) + pack_subrecord('ITID', struct.pack('<H', item + 1))
        out += _zstr('VNAM' if kind == PICTURE else 'UNAM', shown) if kind == note and shown else b''
        sub = self.term(int(rec[prefix + 'SubMenu'], 16)) if kind == SUBMENU else None
        return out + (pack_subrecord('TNAM', struct.pack('<I', sub)) if sub else b'') + conditions

    def _shown(self, note: str) -> tuple:
        """(FO4 item type, text or picture path) a displayed FNV note shows on the terminal; (0, '') for no note, or
        one with neither (counted).
        See: docs/fork/fo4_pipeline.md#terminal-pictures
        """
        rec = self.notes.get(int(note, 16)) if note else None
        if rec is None:
            return 0, ''
        kind = int(rec.get('DATA.Type', -1))
        if kind == TEXT_NOTE:
            return DISPLAY, rec.get('TNAM.Text', '')
        picture = note_picture(self.builder, rec) if kind == IMAGE_NOTE else ''
        self.builder.counts['terminal note shown left out (no text or picture)'] += not picture
        return (PICTURE, picture) if picture else (0, '')

    def _vmad(self, rec: dict) -> bytes:
        """The VMAD attaching FNV terminal `rec`'s own script and binding its converted item scripts as its
        fragments; b'' without either."""
        scripts, name = self.builder.scripts, record_name(TERMINAL, rec['FormID'])
        plain = scripts.entries(int(rec.get('SCRI', '0'), 16))
        items = fragment_items(rec)
        if not items or not scripts.dir or not (scripts.dir / f'{name}.psc').exists():
            self.builder.counts['terminal fragments not converted'] += bool(items)
            return pack_subrecord('VMAD', object_scripts(plain)) if plain else b''
        scripts.used.append(name)
        vmad = terminal_fragments(name, [(i + 1, fragment_name(i)) for i in items], scripts.properties(name), plain)
        return pack_subrecord('VMAD', vmad)

    def lock_of(self, ref: dict) -> 'tuple | None':
        """(XLOC level, Leveled, password note FNV FormID or 0) of a placed FNV terminal its base locks; None for one
        it leaves open."""
        rec = self.records.get(int(ref['NAME'], 16))
        flags = int(rec.get('DNAM.Flags', 0)) if rec else UNLOCKED
        if flags & UNLOCKED:
            return None
        difficulty = int(rec.get('DNAM.Difficulty', 0))
        level = KEY_ONLY if difficulty >= REQUIRES_KEY else difficulty * LOCK_STEP
        return level, bool(flags & LEVELED), int(rec.get('PNAM', '0'), 16)

    def lock(self, ref: dict) -> bytes:
        """XLOC of a placed FNV terminal its base locks (FO4 locks the reference); b'' for one it leaves open."""
        lock = self.lock_of(ref)
        if lock is None:
            return b''
        self.builder.counts['locked terminals'] += 1
        return pack_subrecord('XLOC', struct.pack('<B3xIB3xI', lock[0], 0, LEVELED_LOCK if lock[1] else 0, 0))
