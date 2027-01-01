"""The sounds of placed FNV objects that FO4's record cannot hold, as sound markers placed with their references.

A terminal's hum (TERM SNAM: the field crashes FO4, terminals.py), a container's loop (CONT RNAM: FO4's has no slot),
and a sound a static, movable static, activator or container makes now and then (Sounds.marker's REPT). A marker of
FNV's sound stands where the object stands. An object scripts can disable is persistent: the marker is
enable-parented to it. A temporary one is named by nothing, so its marker keeps the object's own enable parent, if any
(every one of Fallout4.esm's 22,038 enable parents is persistent).

See: docs/fork/fo4_pipeline.md#terminal-hum, docs/fork/fo4_pipeline.md#random-sounds
"""

import struct

from fo4_import.spike import records as R
from fo4_import.spike.placement import fields, starts_disabled
from fo4_import.spike.sounds import base_sounds, chances
from record_convert.base.writer import pack_subrecord

#: Ledger sites of a placed marker (key: the FNV reference): a terminal's, and any other object's.
HUM_SITE, SOUND_SITE = 'FNV terminal hum', 'FNV object sound'
#: The FNV base types besides the terminal whose sound a marker may play.
TYPES = frozenset({'STAT', 'MSTT', 'ACTI', 'CONT'})


def enable_parent(builder, ref: dict, placed: int, persistent: bool) -> bytes:
    """The XESP of object `ref`'s marker (module docstring): the object `placed`, else the object's own parent."""
    if persistent:
        return pack_subrecord('XESP', struct.pack('<II', placed, 0))
    own = dict(fields().get(int(ref['FormID'], 16), ())).get(b'XESP')
    parent = builder.ref_ids.get(f'{struct.unpack_from("<I", own)[0]:08X}', 0) if own else 0
    return pack_subrecord('XESP', struct.pack('<I', parent) + own[4:]) if parent else b''


def _sound(sig: str, fnv: int, base: dict) -> int:
    """The FNV SOUN a marker plays beside base `fnv` (type `sig`, record `base`); 0 for none."""
    if sig == 'TERM':
        return int(base.get('SNAM') or '0', 16)
    sound = int(base.get('SNAM') or '0', 16) if sig == 'ACTI' else base_sounds().get(fnv, 0) if sig in TYPES else 0
    return sound if chances().get(sound, sig == 'CONT') else 0


def sound_ref(builder, ref: dict, placed: int, position: tuple, persistent: bool) -> bytes:
    """The REFR of the sound marker beside FNV reference `ref` at `position`, `persistent` as the reference (`placed`,
    its FO4 FormID) is; b'' without one."""
    fnv = int(ref['NAME'], 16)
    sig, base = builder.bases.get(fnv, (None, {}))
    sound = _sound(sig, fnv, base)
    marker = builder.sounds.marker(sound) if sound else None
    if not marker:
        return b''
    builder.counts['terminal hums' if sig == 'TERM' else f'sound markers beside their {sig}'] += 1
    site = HUM_SITE if sig == 'TERM' else SOUND_SITE
    return R.pack_refr(builder.writer.derive_formid(site, ref['FormID']), marker, position, (0.0, 0.0, 0.0),
                       persistent=persistent, placement=enable_parent(builder, ref, placed, persistent),
                       disabled=starts_disabled(ref, builder.ref_ids))
