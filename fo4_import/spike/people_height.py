"""How tall FNV's people are on their Fallout 4 body.

See: docs/fork/fo4_pipeline.md#people-heights
"""

import functools
import struct

from fo4_import.base.install import source_walk
from fo4_import.spike.creature_speed import with_height
from record_convert.base.plugin_reader import first_sub

#: FNV ACBS Female.
FEMALE = 0x1


@functools.cache
def own_heights() -> dict:
    """{FNV NPC_ FormID: its own height (NAM6)}, without those at 0 (its race's)."""
    found = ((rec.form_id, first_sub(rec.body, b'NAM6')) for rec, _ in source_walk(b'NPC_'))
    sizes = ((fid, struct.unpack('<f', data)[0]) for fid, data in found if data)
    return {fid: size for fid, size in sizes if size > 0}


def race_heights(races: list) -> dict:
    """{FNV RACE FormID: its (male, female) height} of the exported `races`."""
    return {int(r['FormID'], 16): tuple(float(r.get(f'DATA.{sex}Height', 1)) for sex in ('Male', 'Female'))
            for r in races}


def with_own_height(traits: dict, races: dict):
    """The height edit of a person whose Traits are FNV NPC_ `traits`: its own height over its race's (`races`:
    race_heights), which the Fallout 4 body already has; None when they are the same."""
    own = own_heights().get(int(traits['FormID'], 16))
    race = races.get(int(traits.get('RNAM.Race', '0'), 16), (1.0, 1.0))[int(traits.get('ACBS.Flags', 0)) & FEMALE]
    size = round(own / race, 4) if own and race else 1.0
    return with_height(size, size) if size != 1 else None
