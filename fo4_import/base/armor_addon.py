"""Fallout 4 armor addons (ARMA): the races one draws on, and one more of them on an armor.

An armor shows only through an addon naming its wearer's race.
See: docs/fork/fo4_pipeline.md#child-bodies
"""

import struct

#: Fallout4.esm's HumanChildRace and GhoulChildRace: vanilla's child clothes draw on both.
CHILD_RACES = (0x0011D83F, 0x0011EB96)


def addon_races(subs: list) -> set:
    """The races an ARMA draws on: its race (RNAM) and additional races (MODL)."""
    return {struct.unpack('<I', d)[0] for t, d in subs if t in (b'RNAM', b'MODL') and len(d) == 4}


def with_addon(subs: list, addon: int) -> list:
    """An ARMO's subrecords with `addon` after its last one, in the first one's index."""
    pair = [(b'INDX', next(d for t, d in subs if t == b'INDX')), (b'MODL', struct.pack('<I', addon))]
    at = max(i for i, (tag, _) in enumerate(subs) if tag == b'MODL') + 1
    return [*subs[:at], *pair, *subs[at:]]


def child_addon(subs: list) -> list:
    """ARMA `subs` of an adult's addon with CHILD_RACES as its races."""
    race, more = (struct.pack('<I', fid) for fid in CHILD_RACES)
    kept = [(tag, race if tag == b'RNAM' else body) for tag, body in subs if tag != b'MODL']
    return kept + [(b'MODL', more)]
