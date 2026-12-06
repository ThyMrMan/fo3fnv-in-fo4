"""FNV's health of a creature whose level follows the player's: its health × its level, on Fallout 4.

FO3/FNV give a PC Level Mult creature DATA Health × max(1, level) (tescreature.cpp); FO4 gives an NPC its own
health at any level (Auto-calc adds at most 15 a level). The creature carries a constant ability of
AbFortifyHealth at its health once per level from 2 to its top level, each under GetLevel >= that level, so it
holds health × level as its level changes. Its top level is its Calc Max, else the game's level cap × its level
multiplier.

See: docs/fork/fo4_pipeline.md#creature-stats
"""

import math

from fo4_import.pipeline.export_index import setting
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.actor_data import PC_LEVEL_MULT
from fo4_import.spike.consumable_effects import effect_pair

#: Fallout4.esm's AbFortifyHealth: a constant Value Modifier raising Health (max) while it holds.
FORTIFY_HEALTH = 0x4A0D2
#: CTDA comparison >= and FO4's GetLevel.
AT_LEAST, GET_LEVEL = 0x60, C.FO4.index('GetLevel')
#: The player's level cap (GMST; Fallout3.exe's default, FNV and Broken Steel set 30).
LEVEL_CAP = ('iMaxCharacterLevel', 20)


def top_level(export_dir, stats: dict) -> int:
    """FNV creature `stats`' Calc Max, else LEVEL_CAP × its level multiplier."""
    calc_max = int(stats.get('ACBS.CalcMax', 0) or 0)
    return calc_max or math.ceil(setting(export_dir, *LEVEL_CAP) * int(stats.get('ACBS.Level', 0) or 0) / 1000)


def level_health(builder, rec: dict, stats: dict) -> 'int | None':
    """The ability giving FNV creature `rec` its health × its level (from `stats`, its Stats source); None when its
    level does not follow the player's or it has no health."""
    health = float(stats.get('DATA.Health', 0) or 0)
    if not health or not int(stats.get('ACBS.Flags', 0) or 0) & PC_LEVEL_MULT:
        return None
    levels = range(2, top_level(builder.export_dir, stats) + 1)
    if not levels:
        return None
    pairs = b''.join(effect_pair(FORTIFY_HEALTH, health, 0, 0) + R.pack_ctda(AT_LEAST, float(level), GET_LEVEL)
                     for level in levels)
    builder.counts['SPEL (creature level health)'] += 1
    return builder.scripts.effects.ability(f'FNV_{rec["EditorID"]}LevelHealth', pairs)
