"""FNV's limb damage multiplier of a weapon (WEAP DNAM) as an entry of the combat rules perk, as FO4's own weapon mods
carry theirs (ModExtraLimbDamage).

See: docs/fork/fo4_pipeline.md#limb-damage
"""

from fo4_import.base.install import source_walk
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.type_tests import LIMB_MULT, limb_mult
from fo4_import.spike.weapon_skills import MULTIPLY, float_param
from record_convert.base.plugin_reader import first_sub

#: FO4 entry point Mod Outgoing Limb Damage; its tabs are the attacker, the target and the weapon.
LIMB_DAMAGE, LIMB_TABS, LIMB_WEAPON_TAB = 115, 3, 2


class LimbDamage:
    """The limb damage entries of the source game's weapons."""

    def __init__(self, builder):
        """Every multiplier but 1 of the source's weapons, read once."""
        self.builder = builder
        self.mults = sorted({limb_mult(first_sub(rec.body, b'DNAM') or b'') for rec, _ in source_walk(b'WEAP')} - {1.0})

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: each multiplier on the weapons carrying its keyword."""
        keyword, has = self.builder.type_keywords.keyword, C.FO4.index('HasKeyword')
        return [(bytes([LIMB_DAMAGE, MULTIPLY, LIMB_TABS]),
                 {LIMB_WEAPON_TAB: R.pack_ctda(0, 1.0, has, keyword(f'{LIMB_MULT}{mult:g}'))}, float_param(mult))
                for mult in self.mults]
