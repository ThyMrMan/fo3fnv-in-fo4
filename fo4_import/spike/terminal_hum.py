"""The looping sound of an FNV terminal (TERM SNAM, the computer hum) as a sound marker placed with its reference.

FO4's terminal cannot hold it (terminals.py: the field crashes the game), so
a marker of FNV's sound stands where the terminal stands. A terminal scripts
can disable is persistent: the marker is enable-parented to it. A temporary
one is named by nothing, so its marker keeps the terminal's own enable
parent, if any (every one of Fallout4.esm's 22,038 enable parents is
persistent).

See: docs/fork/fo4_pipeline.md#terminal-hum
"""

import struct

from fo4_import.spike import records as R
from fo4_import.spike.placement import fields, starts_disabled
from record_convert.base.writer import pack_subrecord

#: ledger site of a hum's placed marker (key: the FNV reference).
HUM_SITE = 'FNV terminal hum'


def enable_parent(builder, ref: dict, placed: int, persistent: bool) -> bytes:
    """The XESP of terminal `ref`'s marker (module docstring): the terminal `placed`, else the terminal's own parent."""
    if persistent:
        return pack_subrecord('XESP', struct.pack('<II', placed, 0))
    own = dict(fields().get(int(ref['FormID'], 16), ())).get(b'XESP')
    parent = builder.ref_ids.get(f'{struct.unpack_from("<I", own)[0]:08X}', 0) if own else 0
    return pack_subrecord('XESP', struct.pack('<I', parent) + own[4:]) if parent else b''


def hum_ref(builder, ref: dict, placed: int, position: tuple, persistent: bool) -> bytes:
    """The REFR of FNV terminal `ref`'s hum at `position`, `persistent` as the terminal (`placed`, its FO4 FormID) is;
    b'' for another base, or a terminal without a looping sound.
    """
    sig, base = builder.bases.get(int(ref['NAME'], 16), (None, {}))
    marker = builder.sounds.marker(int(base['SNAM'], 16)) if sig == 'TERM' and base.get('SNAM') else None
    if not marker:
        return b''
    builder.counts['terminal hums'] += 1
    return R.pack_refr(builder.writer.derive_formid(HUM_SITE, ref['FormID']), marker, position, (0.0, 0.0, 0.0),
                       persistent=persistent, placement=enable_parent(builder, ref, placed, persistent),
                       disabled=starts_disabled(ref, builder.ref_ids))
