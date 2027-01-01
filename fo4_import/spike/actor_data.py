"""FNV actor configuration (ACBS) and AI data (AIDT) on a converted NPC or creature, for the cell spike.

A converted actor is a copy of a vanilla body (DocWeathers, DoctorAmari,
Dogmeat, a creature template), whose ACBS and AIDT are that character's:
DocWeathers is Protected (only the player can kill him), DoctorAmari
Essential, both Unaggressive. The copy takes FNV's instead: the flags both
games define alike (Essential, Respawn, PC Level Mult; an NPC's Female and
Auto-calc too), the level band, and FNV's aggression, confidence, energy,
morality (from responsibility), assistance and aggro radius as the Skyrim
side reads them (record_convert actors_falloutnv). FNV loads an NPC or
creature of base health 0 dead (is_dead_base); FO4 marks the placed
actor (STARTS_DEAD). An actor whose FNV script resets its health when hit
(hit_proof_scripts) is Protected: FO4's hit lands before a script's reset.
FO4 adds its race's (and class's, or level) health to the actor's own
(added_health), which the converted actor's Health takes off.

See: docs/fork/fo4_pipeline.md#npcs
"""

import functools
import re
import struct
from pathlib import Path
from typing import NamedTuple

from fo4_import.pipeline.export_index import export_records
from record_convert.actors.starts_dead import is_dead_base
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord
from record_convert.record_types.actor_common import morality
from record_convert.record_types.actors_falloutnv import aggro_radius, aidt_tiers, assistance

#: FNV creature ACBS Is Ghost and Invulnerable (bits 29, 31; xEdit's FNV list repeats bit 27): FO4's same bits.
IS_GHOST, INVULNERABLE = 0x20000000, 0x80000000
#: FNV creature ACBS Allow PC Dialogue (bit 21); FO4 keeps it on the race.
ACBS_ALLOW_PC_DIALOGUE = 0x200000
#: FNV/FO3 actor ACBS flag (bits 26, 27), a race's in FO4 -> the keyword F3NV.dll reads it from (knockdown.cpp).
PUSH_KEYWORDS = {0x04000000: 'FNV_NoKnockdowns', 0x08000000: 'FNV_NotPushable'}
#: ACBS Auto-calc stats and PC Level Mult (the level is a multiplier of the player's), FNV's and FO4's alike.
AUTO_CALC, PC_LEVEL_MULT = 0x10, 0x80
#: FNV ACBS flags FO4 defines alike: an NPC's Female, Essential, Respawn, Auto-calc, PC Level Mult; a creature's 5.
NPC_FLAGS, CREATURE_FLAGS = 0x1 | 0x2 | 0x8 | AUTO_CALC | PC_LEVEL_MULT, 0x2 | 0x8 | 0x80 | IS_GHOST | INVULNERABLE
#: Fallout4.esm's Health actor value; the Health FO4 adds to an Auto-calc NPC per level past 1 (fNPCHealthLevelBonus).
HEALTH, LEVEL_HEALTH = 0x2D4, 5.0
#: Fallout4.esm's UnarmedDamage actor value, which an unarmed hit adds to its race's unarmed weapon's base damage.
UNARMED_DAMAGE = 0x2DF
#: A creature's flags FNV keeps under Base Data, not Stats: Essential, Respawn, Is Ghost, Invulnerable.
BASE_DATA_FLAGS = 0x2 | 0x8 | IS_GHOST | INVULNERABLE
#: The body's ACBS flags a copy drops besides those: Protected, and Unique, which FNV has no flag for.
PROTECTED, UNIQUE = 0x800, 0x20
#: FO4 ACBS offset of the template flags (u16).
ACBS_TEMPLATE = 14
#: FO4 ACHR record flag Starts Dead.
STARTS_DEAD = 0x200
#: FO4 ACBS offsets: flags, level, calc min, calc max (each after the last).
LEVEL_AT = 6
#: An FNV OnHit block (to its END) that resets the actor's health.
RESET_ON_HIT = re.compile(r'(?ims)^\s*begin\s+onhit\b(?:(?!^\s*end\b).)*\bresethealth\b')


class StatTables(NamedTuple):
    """Fallout4.esm's {RACE or CLAS: Health (PRPS)} and {RACE: its unarmed weapon's base damage}."""
    health: dict
    race_unarmed: dict


def added_health(subs: bytes, tables: StatTables) -> float:
    """The Health FO4 adds to NPC_ `subs`' own: its race's, then with Auto-calc the level bonus (none at PC Level
    Mult), else its class's.
    See: docs/fork/fo4_pipeline.md#npc-health
    """
    found = dict(subrecords(subs))
    race, cls = (struct.unpack('<I', found[tag])[0] if tag in found else None for tag in (b'RNAM', b'CNAM'))
    flags, _, level = struct.unpack_from('<IhH', found[b'ACBS']) if b'ACBS' in found else (0, 0, 1)
    if flags & AUTO_CALC:
        extra = 0.0 if flags & PC_LEVEL_MULT else LEVEL_HEALTH * (level - 1)
    else:
        extra = tables.health.get(cls, 0.0)
    return tables.health.get(race, 0.0) + extra


def race_unarmed(subs: bytes, tables: StatTables) -> float:
    """Base damage of actor `subs`' race's unarmed weapon (0: none)."""
    race = dict(subrecords(subs)).get(b'RNAM')
    return float(tables.race_unarmed.get(struct.unpack('<I', race)[0] if race else None, 0))


def fist_damage(unarmed: float, settings: dict) -> float:
    """An FNV NPC's unarmed hit at Unarmed skill `unarmed`.
    See: docs/fork/fo4_pipeline.md#npc-fists
    """
    derived = settings['fAVDUnarmedDamageBase'] + settings['fAVDUnarmedDamageMult'] * unarmed
    return settings['fUnarmedDamageMult'] * derived + settings['fDamageSkillMult'] * unarmed / 100


def with_spells(spells: list):
    """An NPC edit adding `spells` to its spell list (SPCT, SPLO), which FO4 keeps right after RNAM."""
    def edit(subs: bytes) -> bytes:
        """The subrecords with the spells added."""
        found = list(subrecords(subs))
        have = [struct.unpack('<I', d)[0] for t, d in found if t == b'SPLO']
        ids = have + [s for s in spells if s not in have]
        block = pack_subrecord('SPCT', struct.pack('<I', len(ids))) + b''.join(
            pack_subrecord('SPLO', struct.pack('<I', s)) for s in ids)
        return b''.join(pack_subrecord(t.decode(), d) + (block if t == b'RNAM' else b'')
                        for t, d in found if t not in (b'SPCT', b'SPLO'))
    return edit


def push_words(base_data: dict, builder) -> list:
    """The PUSH_KEYWORDS of the actor whose base-data source is `base_data`."""
    flags = int(base_data.get('ACBS.Flags', 0) or 0)
    return [builder.type_keywords.keyword(name) for flag, name in PUSH_KEYWORDS.items() if flags & flag]


@functools.cache
def hit_proof_scripts(export_dir: Path) -> frozenset:
    """FormIDs of FNV scripts whose OnHit block resets health.

    See: docs/fork/fo4_pipeline.md#hit-proof
    """
    return frozenset(int(r['FormID'], 16) for r in export_records(export_dir, 'SCPT')
                     if RESET_ON_HIT.search(r.get('SCTX', '')))


def hit_proof(export_dir: Path, rec: dict) -> bool:
    """Whether FNV actor `rec`'s script is one of hit_proof_scripts."""
    return int(rec.get('SCRI', '0'), 16) in hit_proof_scripts(export_dir)


def acbs(body: bytes, rec: dict, kept: int, protected: bool = False) -> bytes:
    """`body` ACBS with `rec`'s `kept` flags and level band, never Unique; Protected only when `protected`.
    See: docs/fork/fo4_creature_audit.md#unique
    """
    flags = struct.unpack_from('<I', body)[0] & ~(kept | PROTECTED | UNIQUE) | int(rec.get('ACBS.Flags', 0) or 0) & kept
    flags |= PROTECTED if protected else 0
    band = (int(rec.get(k, 0) or 0) for k in ('ACBS.Level', 'ACBS.CalcMin', 'ACBS.CalcMax'))
    return struct.pack('<I', flags) + body[4:LEVEL_AT] + struct.pack('<3H', *band) + body[LEVEL_AT + 6:]


def aidt(rec: dict, settings: dict) -> bytes:
    """FO4 AIDT of FNV `rec`'s AI data (aggro radii from FNV `settings`): neutral mood, no slow approach flag."""
    aggression, confidence = aidt_tiers(rec)
    behavior, radii = aggro_radius(rec, settings.__getitem__)
    return struct.pack('<BBBBBBBBIIIB3x', aggression, confidence, int(rec.get('AIDT.EnergyLevel', 50) or 50),
                       morality(rec), 0, assistance(rec), behavior, 0, *radii, 0)


def with_actor_data(stats: dict, ai: dict, settings: dict, kept: int, protected: bool = False):
    """A record edit giving an actor FNV `stats`' ACBS flags and level (`kept` flags; Protected when
    `protected`) and `ai`'s AIDT (aidt, with FNV `settings`)."""
    def edit(subs: bytes) -> bytes:
        """The subrecords with ACBS and AIDT replaced."""
        out = b''
        for tag, data in subrecords(subs):
            if tag in (b'ACBS', b'AIDT'):
                data = acbs(data, stats, kept, protected) if tag == b'ACBS' else aidt(ai, settings)
            out += pack_subrecord(tag.decode(), data)
        return out
    return edit


def starts_dead(stats: 'dict | None') -> int:
    """FO4's Starts Dead flag for a dead base's `stats` (None: a list's), else 0."""
    return STARTS_DEAD if stats and is_dead_base(stats) else 0
