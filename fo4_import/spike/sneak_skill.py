"""FNV's Sneak skill as what a sneaking actor hides with, on Fallout 4.

Fallout4.exe's detection (0xcc00c0) takes a sneaking actor's stealth as 5 x Agility plus its Sneak actor value
(0x37F), which perk entry Mod Detection Sneak Skill (57) changes and nothing else sets. FO3/FNV use the Sneak skill
alone. The combat rules perk adds the actor's FNV Sneak (the helper's) and takes off 5 x Agility, so the player and
every NPC hide on their FNV skill; a creature, whose FNV Sneak is its unset actor value, on 0.

See: docs/fork/fo4_pipeline.md#sneak-skill
"""

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike.weapon_skills import av_param

#: FO4 entry point Mod Detection Sneak Skill, its tab count (sneaker, detector); Add Actor Value Mult.
SNEAK_SKILL, SNEAK_TABS, ADD_AV = 57, 2, 5
#: FO4's Agility term per point, (fSneakAgilitySkillMax 50 - fSneakAgilitySkillMin 0) x 0.1 (Fallout4.exe).
AGILITY_TERM = 5.0
#: FO4 detection setting <- the source's read alike: pass interval, range, sound without sight, movement (combat_feel).
DETECTION = {'fDetectionUpdateTimeMin': 'fDetectionTimerSetting', 'fDetectionUpdateTimeMax': 'fDetectionTimerSetting',
             **{name: name for name in ('fSneakMaxDistance', 'fSneakExteriorDistanceMult', 'fSneakSoundLosMult',
                                        'fSneakRunningMult', 'fSneakLightMoveMult', 'fSneakLightRunMult',
                                        'fSneakLightMult', 'fDetectionSneakLightMod')},
             'fSneakLightExteriorMult': 'fSneakLightMult'}
#: The light level as the source's exe takes it: at most 100, an interior's ambient light counted whole.
LIGHT_LEVEL = {'iLightLevelMax': 100, 'iLightLevelInteriorMod': 0}


class SneakSkill:
    """The combat rules perk's Mod Detection Sneak Skill entries."""

    def __init__(self, helper_index: int):
        """FNV Sneak's actor value (helper plugin `helper_index`) and FO4's Agility."""
        self.sneak = actor_value_form('Sneak', helper_index)
        self.agility = actor_value_form('Agility', helper_index)

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: + FNV Sneak, - AGILITY_TERM x Agility; none without the helper's Sneak."""
        if self.sneak is None:
            return []
        data = bytes([SNEAK_SKILL, ADD_AV, SNEAK_TABS])
        return [(data, {}, av_param(self.sneak, 1.0)), (data, {}, av_param(self.agility, -AGILITY_TERM))]
