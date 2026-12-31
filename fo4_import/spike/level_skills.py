"""FNV's tag skills of a person whose level follows the player's, on Fallout 4.

FO3/FNV work an Auto-calc NPC's skills out of its class (TESNPC, 0x603be0), and do it again for every PC Level Mult
one when a save loads and at each level-up (0x4614e0; Fallout3.exe 0x734c30 the same). Only the class's tag skills
follow the level: each gets a third of the skill points of the levels past 1, and what passes 100, shared by the tag
skills left, goes to the next one. The NPC has the tag skills of its lowest level as its own and a constant ability
raising each by what a level adds, under GetLevel >= that level, as level_health does; Unarmed raises its fists too.

See: docs/fork/fo4_pipeline.md#level-skills
"""

import math
from typing import NamedTuple

from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.actor_data import PC_LEVEL_MULT, UNARMED_DAMAGE, fist_damage
from fo4_import.spike.character import GOVERNING, RATES, SKILL_POINTS_BASE, SPECIAL, rules_game
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.level_health import AT_LEAST, GET_LEVEL, top_level

#: The tag skills FNV shares a level's points between, a class's tag slots, the highest skill and class stat.
SHARED, SLOTS, MAX_SKILL, MAX_STAT = 3, 4, 100, 10


class LevelSkills(NamedTuple):
    """The tag skills of one person whose level follows the player's."""

    #: {actor value name: its value} at the person's lowest level.
    lowest: dict
    #: The ability raising them with the level; None when no level does.
    ability: 'int | None'


def tag_skills(cls: dict, level: int, game: str, settings: dict) -> dict:
    """{actor value name: value} of FNV class `cls`'s tag skills at `level` in `game` (a GOVERNING key)."""
    stats = [min(int(cls[f'ATTR.{stat}']), MAX_STAT) for stat in SPECIAL]
    governs = {skill: stat for stat, group in zip(stats, GOVERNING[game]) for skill in group}
    tags = sorted(int(cls[f'DATA.TagSkill[{i}]']) for i in range(SLOTS))
    points = SKILL_POINTS_BASE + math.floor(stats[SPECIAL.index('Intelligence')] * RATES[game][0])
    each = (settings['fAVDSkillBarterBase'] + math.ceil(stats[-1] * settings['fAVDSkillLuckBonusMult'])
            + settings['fAVDTagSkillBonus'] + (level - 1) * points // SHARED)
    out, spare, after = {}, 0.0, SHARED
    for name in (C.fnv_av_name(tag) for tag in tags if tag >= 0):
        if name in governs:
            value, after = each + math.floor(governs[name] * settings['fAVDSkillPrimaryBonusMult']) + spare, after - 1
            spare = max(0.0, value - MAX_SKILL) / max(after, 1)
            out[name] = int(min(value, MAX_SKILL))
    return out


def _raises(perks, before: dict, now: dict, settings: dict) -> list:
    """[(effect, magnitude)] raising the skills `before` to `now`, and the fists with Unarmed."""
    gains = {name: value - before[name] for name, value in now.items() if value != before[name]}
    out = [(perks.raising(name), gain) for name, gain in gains.items()]
    fists = perks.vanilla_raise(UNARMED_DAMAGE)
    if 'Unarmed' in gains and fists:
        out.append((fists, fist_damage(now['Unarmed'], settings) - fist_damage(before['Unarmed'], settings)))
    return out


def level_skills(builder, stats: dict, cls: dict, settings: dict) -> 'LevelSkills | None':
    """The LevelSkills of an FNV person of `stats` (its Stats source) and class `cls`, its ability shared by every
    person of the class whose skills rise over the same levels; None when its level does not follow the player's or
    the class has no tag skill."""
    if not int(stats.get('ACBS.Flags', 0) or 0) & PC_LEVEL_MULT:
        return None
    game, least = rules_game(builder.export_dir), max(1, int(stats.get('ACBS.CalcMin', 0) or 0))
    levels = range(least, max(least, top_level(builder.export_dir, stats)) + 1)
    skills = [tag_skills(cls, level, game, settings) for level in levels]
    raises = [(level, *each) for level, before, now in zip(levels[1:], skills, skills[1:])
              for each in _raises(builder.perks, before, now, settings)]
    if not raises:
        return LevelSkills(skills[0], None) if skills[0] else None
    effects, edid = builder.scripts.effects, f'FNV_{cls["EditorID"]}Skills{least}To{raises[-1][0]}'
    if edid not in effects.made:
        effects.made[edid] = effects.ability(edid, b''.join(
            effect_pair(effect, gain, 0, 0) + R.pack_ctda(AT_LEAST, float(level), GET_LEVEL)
            for level, effect, gain in raises))
        builder.counts['SPEL (skills by level)'] += 1
    return LevelSkills(skills[0], effects.made[edid])
