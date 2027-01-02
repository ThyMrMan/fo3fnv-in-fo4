"""Which of a creature's FO4 attacks cast its FNV unarmed attack effect.

FNV casts the effect (CREA EITM) only while the creature plays the attack
animation group EAMT names, 0xFF meaning any: a scorpion's sting, a glowing
one's burst. An FO4 creature has other attacks, so the effect goes on as many
of them as gives it FNV's share of the attacks.

See: docs/fork/fo4_pipeline.md#effect-attacks
"""

import functools
from pathlib import Path
from typing import NamedTuple

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.creature_attacks import (ATKD, NORMAL_GROUPS, POWER_GROUPS, direction_chances, kind_of,
                                               power_share)
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: EAMT's animation group numbers creatures name -> the group (FalloutNV.exe 0x5C..0x60 are the power attacks).
EFFECT_GROUPS = {0x1A: 'attackleft', 0x20: 'attackright', **dict(enumerate(POWER_GROUPS, 0x5C))}


class Effect(NamedTuple):
    """Attack spell `spell`, cast by `group`'s attacks ('': every attack): `share` of the attacks of the group's kind
    (power or normal), a kind that is `part` of all attacks."""
    spell: int
    group: str = ''
    share: float = 1.0
    part: float = 1.0


def effect_of(spell: int, group: str, groups: frozenset, styles: list) -> 'Effect | None':
    """The Effect of `spell` on `group` for a creature with FNV animation groups `groups`, its shares the mean over
    the combat `styles` it can have; None without a spell, or when no style ever plays the group."""
    if not spell or not group:
        return Effect(spell) if spell else None
    parts = [_kind_part(group, groups, style) for style in styles]
    plays = sum(part * _group_share(group, groups, style) for part, style in zip(parts, styles))
    return Effect(spell, group, plays / sum(parts), sum(parts) / len(parts)) if plays else None


def _kind_part(group: str, groups: frozenset, style: dict) -> float:
    """The share of FNV's attacks that are of `group`'s kind, power or normal."""
    power = power_share(style, groups)
    return power if group in POWER_GROUPS else 1.0 - power


def _group_share(group: str, groups: frozenset, style: dict) -> float:
    """The share of the attacks of `group`'s kind, in `style`, that play it."""
    chances = (direction_chances(groups, style) if group in POWER_GROUPS
               else dict.fromkeys(groups & NORMAL_GROUPS, 1))
    return chances.get(POWER_GROUPS.get(group, group), 0) / (sum(chances.values()) or 1)


def casters(chances: list, kinds: list, marks: list, effect: Effect) -> tuple:
    """(attack weights, indices of the attacks casting `effect`) of attacks with weights `chances` (0: off) and
    creature_attacks `kinds`: in the group's kind (any kind when none is kept) those with a mark in `marks`, else the
    first ones, as many as its share; weighted to make up that share, no weight under 1."""
    if not effect.group:
        return chances, range(len(chances))
    on, wanted = [i for i, c in enumerate(chances) if c > 0], 'power' if effect.group in POWER_GROUPS else 'normal'
    pool, share = [i for i in on if kinds[i] == wanted], effect.share
    if not pool:
        pool, share = on, share * effect.part
    chosen = pool if share >= 1.0 else _chosen(pool, marks, share)
    rest, out, total = [i for i in pool if i not in chosen], list(chances), sum(chances[i] for i in pool)
    for part, some in ((share, chosen), (1.0 - share, rest)) if rest else ():
        for i in some:
            out[i] = part * total / len(some)
    least = min((out[i] for i in on), default=1.0)
    return [c / least for c in out] if least < 1.0 else out, chosen


def _chosen(pool: list, marks: list, share: float) -> list:
    """The attacks of `pool` with a mark, when only some have one; else the first `share` of them, at least one and
    not all (unless there is one)."""
    marked = [i for i in pool if marks[i]]
    if 0 < len(marked) < len(pool):
        return marked
    return pool[:max(1, min(len(pool) - 1, round(share * len(pool))))]


def with_effect(subs: bytes, effect: 'Effect | None', marks: list) -> bytes:
    """Attack subrecords `subs` with `effect`'s spell on the attacks casting it (casters, `marks` one per attack) and
    none on the others."""
    found = [ATKD.unpack_from(data) for tag, data in subrecords(subs) if tag == b'ATKD']
    chances, chosen = [values[1] for values in found], ()
    if effect:
        chances, chosen = casters(chances, [kind_of(values[3]) for values in found], marks, effect)
    out, at = b'', 0
    for tag, data in subrecords(subs):
        if tag == b'ATKD':
            damage, _, _, *rest = found[at]
            data = ATKD.pack(damage, chances[at], effect.spell if at in chosen else 0, *rest) + data[ATKD.size:]
            at += 1
        out += pack_subrecord(tag.decode(), data)
    return out


@functools.cache
def script_styles(export_dir: Path) -> dict:
    """{FNV script FormID: FormIDs of the combat styles it names}, which its actor switches to."""
    styles = {int(rec['FormID'], 16) for rec in export_records(export_dir, 'CSTY')}
    return {int(rec['FormID'], 16): named for rec in export_records(export_dir, 'SCPT')
            if (named := sorted(styles & {int(value, 16) for key, value in rec.items()
                                          if key.startswith('SCRO[') and value}))}
