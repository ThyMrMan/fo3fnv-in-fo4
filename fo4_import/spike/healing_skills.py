"""The source game's healing skills: a consumable's effects scaled by the consumer's skill.

Both engines multiply every effect of a Medicine-flagged consumable (ALCH ENIT flag 0x4) by fMagicMedicineSkillBase
+ Medicine / 100 x fMagicMedicineSkillMult; FalloutNV.exe also every effect of a food (0x2) but Rads by the
Survival pair. Fallout 4's own Medic perks scale stimpaks on Mod Spell Magnitude (29) by a keyword of the item, so
the combat rules perk does the same: consumables stamps each flag's keyword (FLAGS), and an entry per scaled flag
multiplies by the skill. Hardcore's need amounts are script properties, which hardcore scales itself.

See: docs/fork/fo4_combat_feel.md#healing-skills
"""

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.weapon_skills import EQUAL, scaled

#: FO4 entry point Mod Spell Magnitude, its tab count (owner, spell, effect) and its spell and effect tabs.
SPELL_MAGNITUDE, MAGNITUDE_TABS, SPELL_TAB, EFFECT_TAB = 29, 3, 1, 2
#: FNV ALCH ENIT flag -> (the keyword consumables stamps, the skill scaling it, its settings' prefix).
FLAGS = {0x4: ('FNV_MedicineItem', 'Medicine', 'fMagicMedicineSkill'),
         0x2: ('FNV_FoodItem', 'Survival', 'fMagicSurvivalSkill')}
MEDICINE, FOOD = 0x4, 0x2
#: The flags each game's engine scales: Fallout3.exe only Medicine (docs/reference/fallout_healing.md).
SCALED = {'falloutnv': (MEDICINE, FOOD), 'fallout3': (MEDICINE,)}


def flag_keywords(flags: int) -> list:
    """EditorIDs of the FLAGS keywords an ALCH with ENIT `flags` carries."""
    return [edid for flag, (edid, _, _) in FLAGS.items() if flags & flag]


def skill_terms(settings: dict, flag: int, helper_index: int) -> tuple:
    """(skill actor value, base, mult): `flag`'s scale, base + skill / 100 x mult."""
    _, skill, prefix = FLAGS[flag]
    return actor_value_form(skill, helper_index), settings.get(f'{prefix}Base', 1.0), settings.get(f'{prefix}Mult', 0.5)


class HealingSkills:
    """The combat rules perk's Mod Spell Magnitude entries of the source game's healing skills."""

    def __init__(self, builder, settings: dict, game: str, helper_index: int):
        """`settings` (fnv_settings) of `game` ('falloutnv' or 'fallout3')."""
        self.builder, self.settings, self.game, self.helper_index = builder, settings, game, helper_index

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: per scaled flag, an item with its keyword x the skill; food's Rads unscaled."""
        has, is_id, out = C.FO4.index('EPMagic_SpellHasKeyword'), C.FO4.index('GetIsID'), []
        consumables = getattr(self.builder, 'consumables', None)
        rads = sorted(consumables.effects.rads) if consumables else []
        for flag in SCALED[self.game]:
            av, base, mult = skill_terms(self.settings, flag, self.helper_index)
            tabs = {SPELL_TAB: R.pack_ctda(EQUAL, 1.0, has, self.builder.type_keywords.keyword(FLAGS[flag][0]))}
            if flag == FOOD and rads:
                tabs[EFFECT_TAB] = b''.join(R.pack_ctda(EQUAL, 0.0, is_id, fid) for fid in rads)
            out += scaled(SPELL_MAGNITUDE, MAGNITUDE_TABS, tabs, av, base, mult) if av is not None else []
        return out
