"""The sounds of picking an item up and putting it down (YNAM, ZNAM), as the source engine chooses them.

See: docs/fork/fo4_pipeline.md#item-sounds
"""

import struct

from fo4_import.base.install import source_walk
from fo4_import.base.quest_tree import record_id
from fo4_import.spike import records as R
from record_convert.base.plugin_reader import subrecords

#: Source item types that name their sounds or get the engine's defaults, and the FO4 types they become.
SOURCE_TYPES = (b'ALCH', b'AMMO', b'ARMO', b'CCRD', b'CHIP', b'CMNY', b'IMOD', b'KEYM', b'MISC', b'WEAP')
FO4_TYPES = ('ALCH', 'AMMO', 'ARMO', 'KEYM', 'MISC', 'WEAP')
#: The engine's default sounds' names before Up or Down: by a weapon's equipment type (ETYP), and any other item's.
WEAPON_DEFAULTS, DEFAULT = {0: 'UIItemGunsBig', 2: 'UIItemGunsSmall', 3: 'UIItemMelee'}, 'UIItemGeneric'
#: (subrecord, default's ending) of the two sounds.
SOUNDS = ((b'YNAM', 'Up'), (b'ZNAM', 'Down'))
#: The subrecords after ZNAM in FO4 items; ALCH and ARMO have ETYP and ARMO its slots there, WEAP before them.
AFTER = (b'KSIZ', b'KWDA', b'CUSD', b'DESC', b'INRD', b'INDX', b'FIMD', b'APPR', b'OBTE', b'NNAM', b'DNAM', b'DATA')
AFTER_WORN = (b'ETYP', b'BIDS', b'BAMT', b'RNAM', *AFTER)


def chosen(sounds, rec) -> list:
    """[(subrecord, descriptor)] of source item `rec`: its own sound, else the engine's default for its kind."""
    subs = dict(subrecords(rec.body))
    kind = struct.unpack('<i', subs[b'ETYP'])[0] if rec.sig == b'WEAP' and b'ETYP' in subs else None
    name = WEAPON_DEFAULTS.get(kind, DEFAULT)
    return [(tag, sounds.descriptor(struct.unpack('<I', subs[tag])[0]) if tag in subs else sounds.named(name + ending))
            for tag, ending in SOUNDS]


def write(builder) -> int:
    """Give every item record this build wrote its source item's sounds; how many changed."""
    items = {builder.items.made.get(rec.form_id): rec for rec, _ in source_walk(*SOURCE_TYPES)}
    written, found = set(), {}
    for sig in FO4_TYPES:
        builder.writer.patch_records(sig, lambda record: written.add(record_id(record)) or record)
    for fid in sorted(written & (items.keys() - {None})):
        found[fid] = chosen(builder.sounds, items[fid])

    def patched(record: bytes) -> bytes:
        """`record` with its sounds."""
        before = AFTER_WORN if record[:4] in (b'ALCH', b'ARMO') else AFTER
        for tag, sound in found.get(record_id(record), ()):
            record = R.edited(record, R.with_sub(tag, struct.pack('<I', sound), before)) if sound else record
        return record
    return sum(builder.writer.patch_records(sig, patched) for sig in FO4_TYPES)
