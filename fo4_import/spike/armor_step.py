"""FNV's armor step on Fallout 4: the multipliers FNV applies after Damage Threshold, and a block's DT.

FalloutNV.exe (0x9B5A30) takes DT off a hit, then multiplies it by the round's damage effect and the attacker's
Calculate Weapon Damage perks; ours multiplies first (the ammo mod's AttackDamage, Mod Weapon Attack Damage), so
F3NV's FalloutDamage multiplies the DT by the same factor, read from Mod Ricochet Damage (AFTER_THRESHOLD): the damage
perks carry a copy there (spike.perks), each damage round one here, on the keyword its mods add. A block adds DT
(FalloutDamage, on SetArmorStep's values) in place of FO4's blocked share, set to 0. Fallout 3 has no DT: none of it.

See: docs/fork/fo4_pipeline.md#after-threshold
"""

import struct

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.pipeline.export_index import source_game
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.ammo_mods import DAMAGE
from fo4_import.spike.perks import AFTER_THRESHOLD, FLOAT_PARAM, MULTIPLY, OWNER_TABS, SET_VALUE
from fo4_import.spike.type_tests import ANIM_TYPES, anim_keyword
from fo4_import.spike.weapon_skills import DAMAGE_TABS, EQUAL, WEAPON_TAB

#: FO4's Mod Percent Blocked (one tab, the blocker's).
PERCENT_BLOCKED = 39


def float_param(value: float) -> list:
    """A float entry point parameter."""
    return [(b'EPFT', bytes([FLOAT_PARAM])), (b'EPFD', struct.pack('<f', value))]


class ArmorStep:
    """FNV's armor step: entries for FNV_CombatRules and F3NV_Damage.SetArmorStep's values; none for Fallout 3."""

    def __init__(self, builder, settings: dict, helper_index: int):
        """On `builder`'s source game and its `settings` (fnv_settings)."""
        self.builder, self.settings, self.helper_index = builder, settings, helper_index
        self.fnv = source_game(builder.export_dir) == 'fnv'

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: each damage round's multiplier on its mods' keyword, and no blocked share."""
        if not self.fnv:
            return []
        has = C.FO4.index('HasKeyword')
        out = [(bytes([AFTER_THRESHOLD, MULTIPLY, DAMAGE_TABS]), {WEAPON_TAB: R.pack_ctda(EQUAL, 1.0, has, keyword)},
                float_param(mult)) for keyword, mult in self.builder.equipment.ammo_mods.marked(DAMAGE)]
        return out + [(bytes([PERCENT_BLOCKED, SET_VALUE, OWNER_TABS]), {}, float_param(0.0))]

    def rules(self) -> tuple:
        """({property: FormID}, {property: (kind, value)}) F3NV_NewGame hands F3NV_Damage.SetArmorStep: FNV's block
        settings, the Melee Weapons and Unarmed skills, the animation type keywords in ANIM_TYPES' order; ({}, {})
        for Fallout 3."""
        if not self.fnv:
            return {}, {}
        forms = {'MeleeSkill': actor_value_form('MeleeWeapons', self.helper_index),
                 'UnarmedSkill': actor_value_form('Unarmed', self.helper_index)}
        anims = [self.builder.type_keywords.keyword(anim_keyword(i)) for i in range(len(ANIM_TYPES))]
        return forms, {'BlockBase': ('float', self.settings.get('fBlockSkillBase', 0.0)),
                       'BlockMult': ('float', self.settings.get('fBlockSkillMult', 1.0)),
                       'WeaponAnims': ('objects', anims)}
