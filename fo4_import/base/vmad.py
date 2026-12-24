"""Fallout 4 VMAD: scripts attached to a record, and the INFO, PACK, QUST and TERM fragment blocks.

Fallout 4's VMAD is Skyrim's at version 6: the same object format 2, script
entries and property layout (`script_convert.pipeline.script_entry`). The
fragment blocks differ: bind data version 3, an INFO's block embeds the whole
script entry (its properties included) where Skyrim names only the file, and
a quest stage fragment's stage is 32 bits. Vanilla Fallout 4 INFOs and quests
with fragments attach no other scripts; the format lists plain scripts before the
fragment block, which the build uses for F3NV_SayOnce on Say Once lines.

See: docs/fork/fo4_spikes.md#spike-3-vmad
"""

import struct

from script_convert.pipeline import pack_wstring, script_entry

VERSION, OBJECT_FORMAT, BIND_DATA = 6, 2, 3
#: INFO fragment flags: OnBegin, OnEnd; a scene's OnEnd, the same bit.
INFO_BEGIN, INFO_END = 0x01, 0x02
SCENE_BEGIN, SCENE_END = INFO_BEGIN, INFO_END
#: A scene phase fragment's flag: when the phase starts, when it completes.
PHASE_START, PHASE_DONE = 0x01, 0x02
_PROP_OBJECT, _PROP_STRING, _PROP_INT, _PROP_FLOAT, _PROP_BOOL, _PROP_OBJECTS = 1, 2, 3, 4, 5, 11
_PROP_STRINGS, _PROP_INTS, _PROP_FLOATS = 12, 13, 14
_ARRAYS = (_PROP_STRINGS, _PROP_INTS, _PROP_FLOATS)


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _header(count: int = 0) -> bytes:
    """Version, object format and the count of plainly attached scripts."""
    return struct.pack('<HHH', VERSION, OBJECT_FORMAT, count)


def object_scripts(scripts: list) -> bytes:
    """An object's VMAD: [(script, {property: FormID}, {property: (kind, value)})]."""
    return _header(len(scripts)) + b''.join(script_entry(*s) for s in scripts)


def _fragment_block(script: str, flags: int, fragments: list, object_props: dict, value_props: dict,
                    scripts: list = ()) -> bytes:
    """A fragment VMAD: plainly attached `scripts`, then `script` and `fragments`, one per set bit of `flags`."""
    out = _header(len(scripts)) + b''.join(script_entry(*s) for s in scripts)
    out += struct.pack('<bB', BIND_DATA, flags) + script_entry(script, object_props, value_props)
    return out + b''.join(struct.pack('<B', 1) + pack_wstring(script) + pack_wstring(f) for f in fragments)


def info_fragments(script: str, object_props: dict = None, value_props: dict = None,
                   begin: str = 'Fragment_Begin', end: str = 'Fragment_End', scripts: list = ()) -> bytes:
    """An INFO's VMAD: plain `scripts`, then `script`'s OnBegin/OnEnd (None: left out)."""
    flags = (INFO_BEGIN if begin else 0) | (INFO_END if end else 0)
    return _fragment_block(script, flags, [f for f in (begin, end) if f], object_props, value_props, scripts)


def scene_fragments(script: str, end: 'str | None' = None, begin: 'str | None' = None, phases: tuple = ()) -> bytes:
    """A SCEN's VMAD: `script`'s `begin` (OnBegin) and `end` (OnEnd) fragments (None: none), then `phases`
    [(PHASE_START or PHASE_DONE, 0-based phase index, fragment)], as vanilla's (SF_JoeQuestScene_00123714)."""
    flags = (SCENE_BEGIN if begin else 0) | (SCENE_END if end else 0)
    out = _fragment_block(script, flags, [f for f in (begin, end) if f], None, None) + struct.pack('<H', len(phases))
    return out + b''.join(struct.pack('<BIb', flag, index, 1) + pack_wstring(script) + pack_wstring(name)
                          for flag, index, name in phases)


def package_fragments(script: str, flags: int, object_props: dict = None, value_props: dict = None) -> bytes:
    """A PACK's VMAD: Fragment_N for the Nth set bit (OnBegin, OnEnd, OnChange)."""
    names = [f'Fragment_{i}' for i in range(bin(flags).count('1'))]
    return _fragment_block(script, flags, names, object_props, value_props)


def terminal_fragments(script: str, fragments: list, object_props: dict = None, scripts: list = (),
                       value_props: dict = None) -> bytes:
    """A TERM's or PERK's VMAD (xEdit wbVMADFragmentedPERK): plain `scripts`, then `script`'s fragments [(menu item
    ID or perk entry ID, function)], as vanilla's."""
    out = _header(len(scripts)) + b''.join(script_entry(*s) for s in scripts)
    out += struct.pack('<b', BIND_DATA) + script_entry(script, object_props, value_props)
    out += struct.pack('<H', len(fragments))
    return out + b''.join(struct.pack('<IB', index, 1) + pack_wstring(script) + pack_wstring(name)
                          for index, name in fragments)


def quest_fragments(script: str, stages: list, object_props: dict = None, value_props: dict = None,
                    aliases: list = (), scripts: list = ()) -> bytes:
    """A QUST's VMAD: plainly attached `scripts`, stage fragments, then alias scripts.

    `stages` is [(stage, log index, fragment function)] of `script` ('' when
    none); `aliases` is [(alias id, quest FormID, [(script, object props, value props)])];
    `scripts` is [(script, object props, value props)].
    """
    out = _header(len(scripts)) + b''.join(script_entry(*s) for s in scripts)
    out += struct.pack('<bH', BIND_DATA, len(stages))
    out += script_entry(script, object_props, value_props) if script else pack_wstring('')
    for stage, index, fragment in stages:
        out += struct.pack('<IIB', stage, index, 1) + pack_wstring(script) + pack_wstring(fragment)
    out += struct.pack('<h', len(aliases))
    for alias, quest, scripts in aliases:
        out += struct.pack('<HhI', 0, alias, quest) + _header(len(scripts))
        out += b''.join(script_entry(*s) for s in scripts)
    return out


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


class Unsupported(ValueError):
    """A VMAD part the packers do not write (strings, structs, alias-bound objects, other arrays)."""


def read_wstring(data: bytes, pos: int) -> tuple:
    """(text, position after) of one length-prefixed string."""
    n = struct.unpack_from('<H', data, pos)[0]
    return data[pos + 2:pos + 2 + n].decode('utf-8'), pos + 2 + n


def _property(data: bytes, pos: int) -> tuple:
    """(kind, value, position after) of one property's type, status and payload."""
    kind, status = struct.unpack_from('<BB', data, pos)
    pos += 2
    if status != 1:
        raise Unsupported(f'property status {status}')
    if kind == _PROP_OBJECT:
        _, alias, fid = struct.unpack_from('<HhI', data, pos)
        if alias != -1:
            raise Unsupported('alias-bound object')
        return 'object', fid, pos + 8
    if kind in (_PROP_INT, _PROP_FLOAT, _PROP_BOOL):
        fmt, name = {_PROP_INT: ('<i', 'int'), _PROP_FLOAT: ('<f', 'float'), _PROP_BOOL: ('<B', 'bool')}[kind]
        return name, struct.unpack_from(fmt, data, pos)[0], pos + struct.calcsize(fmt)
    if kind == _PROP_OBJECTS:
        count = struct.unpack_from('<I', data, pos)[0]
        items = [struct.unpack_from('<HhI', data, pos + 4 + 8 * i) for i in range(count)]
        if any(alias != -1 for _, alias, _ in items):
            raise Unsupported('alias-bound object array')
        return 'objects', [fid for _, _, fid in items], pos + 4 + 8 * count
    return _text_or_numbers(data, kind, pos)


def _text_or_numbers(data: bytes, kind: int, pos: int) -> tuple:
    """(kind, value, position after) of a string, string array, int array or float array property's payload."""
    if kind == _PROP_STRING:
        text, pos = read_wstring(data, pos)
        return 'string', text, pos
    count = struct.unpack_from('<I', data, pos)[0] if kind in _ARRAYS else 0
    pos += 4
    if kind == _PROP_STRINGS:
        texts = []
        for _ in range(count):
            text, pos = read_wstring(data, pos)
            texts.append(text)
        return 'strings', texts, pos
    if kind in (_PROP_INTS, _PROP_FLOATS):
        fmt, name = ('i', 'ints') if kind == _PROP_INTS else ('f', 'floats')
        return name, list(struct.unpack_from(f'<{count}{fmt}', data, pos)), pos + 4 * count
    raise Unsupported(f'property type {kind}')


def _entries(data: bytes, pos: int) -> tuple:
    """([script entry], position after) of a header (version, format, count) and its script entries."""
    count, out = struct.unpack_from('<H', data, pos + 4)[0], []
    pos += 6
    for _ in range(count):
        entry, pos = read_entry(data, pos)
        out.append(entry)
    return out, pos


def read_quest(data: bytes) -> tuple:
    """(scripts, aliases) of a QUST VMAD quest_fragments wrote without fragments, its arguments again: `scripts`
    [(script, object props, value props)], `aliases` [(alias id, quest FormID, [script entry])]."""
    scripts, pos = _entries(data, 0)
    bind, stages = struct.unpack_from('<bH', data, pos)
    fragment, pos = read_wstring(data, pos + 3)
    if bind != BIND_DATA or stages or fragment:
        raise Unsupported('quest stage fragments')
    aliases, count = [], struct.unpack_from('<h', data, pos)[0]
    pos += 2
    for _ in range(count):
        _, alias, quest = struct.unpack_from('<HhI', data, pos)
        entries, pos = _entries(data, pos + 8)
        aliases.append((alias, quest, entries))
    return scripts, aliases


def _read_info(data: bytes) -> tuple:
    """([script entry], fragment block bytes) of an INFO VMAD; none for b''."""
    entries, pos = _entries(data, 0) if data else ([], 0)
    return entries, data[pos:]


def info_with(kept: bytes, ours: bytes, managed: frozenset, ran: bool) -> bytes:
    """INFO VMAD `kept` with the plain scripts of VMAD `ours` in place of its `managed` ones, and `ours`' fragments in
    place of its own when `ran`; b'' when nothing is left."""
    (mine, block), (theirs, old) = _read_info(ours), _read_info(kept)
    names = managed | {entry[0] for entry in mine}
    entries, block = [entry for entry in theirs if entry[0] not in names] + mine, block if ran else old
    return object_scripts(entries) + block if entries or block else b''


def read_entry(data: bytes, pos: int) -> tuple:
    """((script, {property: FormID}, {property: (kind, value)}), position after) of one script entry."""
    name, pos = read_wstring(data, pos)
    flags, count = struct.unpack_from('<BH', data, pos)
    pos += 3
    if flags:
        raise Unsupported(f'script flags {flags}')
    objects, values = {}, {}
    for _ in range(count):
        prop, pos = read_wstring(data, pos)
        kind, value, pos = _property(data, pos)
        if kind == 'object':
            objects[prop] = value
        else:
            values[prop] = (kind, value)
    return (name, objects, values), pos
