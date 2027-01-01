"""The alternate textures of FNV records as looks (nif.texture_look), read from the source plugins: the export drops them.

See: docs/fork/fo4_pipeline.md#texture-looks
"""

import functools
import struct

from fo4_import.base.install import source_walk
from record_convert.base.plugin_reader import subrecords, zstr

#: TXST subrecords in a mesh's slot order: diffuse, normal, glow, height, environment map, environment mask.
SLOTS = (b'TX00', b'TX01', b'TX03', b'TX04', b'TX05', b'TX02')
#: The engine's NullTextureSet: its shape is not drawn.
NO_TEXTURES = 0x28
#: The placed records whose MODS changes their model's textures (armor has its own: spike.equipment).
PLACED = (b'ACTI', b'ALCH', b'BOOK', b'CONT', b'DOOR', b'FURN', b'KEYM', b'MISC', b'MSTT', b'STAT', b'TERM', b'WEAP')


@functools.cache
def texture_sets() -> dict:
    """{TXST FormID: its textures in slot order}, None for NO_TEXTURES."""
    out = {}
    for rec, _ in source_walk(b'TXST'):
        found = dict(subrecords(rec.body))
        out[rec.form_id] = tuple(zstr(found.get(slot, b'\0')) for slot in SLOTS)
    return {**out, NO_TEXTURES: None}


def look(body: bytes, sets: dict) -> tuple:
    """The look of an alternate-texture subrecord, by texture set (`sets`); a later entry for a shape wins, and one
    without a shape or a known set is left out, as in the engine."""
    count, at, out = struct.unpack_from('<I', body)[0], 4, {}
    for _ in range(count):
        at += 4 + struct.unpack_from('<I', body, at)[0]
        txst, index = struct.unpack_from('<Ii', body, at)
        at += 8
        if index >= 0 and txst in sets:
            out[index] = sets[txst]
    return tuple(sorted(out.items()))


@functools.cache
def placed_looks() -> dict:
    """{FNV base FormID: its look} of the PLACED records with one."""
    found = ((rec.form_id, dict(subrecords(rec.body)).get(b'MODS')) for rec, _ in source_walk(*PLACED))
    return {base: shown for base, body in found if body and (shown := look(body, texture_sets()))}
