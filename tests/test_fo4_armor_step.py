"""FNV's armor step on Fallout 4: damage rounds after DT, no FO4 blocked share, the block DT values; none for FO3."""

import struct
from types import SimpleNamespace

from fo4_import.spike import armor_step
from fo4_import.spike import conditions as C
from fo4_import.spike.perks import AFTER_THRESHOLD, MULTIPLY, OWNER_TABS, SET_VALUE
from fo4_import.spike.type_tests import ANIM_TYPES
from fo4_import.spike.weapon_skills import DAMAGE_TABS, WEAPON_TAB

HOLLOW_MARK = 0x0B000123


def _step(monkeypatch, game: str) -> armor_step.ArmorStep:
    """An ArmorStep on `game` over one hollow point round (x1.75 on HOLLOW_MARK) and FNV's block settings."""
    monkeypatch.setattr(armor_step, 'source_game', lambda export_dir: game)
    builder = SimpleNamespace(export_dir=None, type_keywords=SimpleNamespace(keyword=lambda edid: 0x0B000900 + len(edid)),
                              equipment=SimpleNamespace(ammo_mods=SimpleNamespace(marked=lambda kind: [(HOLLOW_MARK, 1.75)])))
    return armor_step.ArmorStep(builder, {'fBlockSkillBase': 5.0, 'fBlockSkillMult': 0.3}, 2)


def test_fnv_rounds_multiply_after_dt_on_their_mod_keyword_and_fo4s_blocked_share_is_zero(monkeypatch):
    """A damage round: Mod Ricochet Damage x1.75 when the weapon has its keyword; Mod Percent Blocked Set 0."""
    (data, tabs, params), (blocked, none, zero) = _step(monkeypatch, 'fnv').entries()
    assert data == bytes([AFTER_THRESHOLD, MULTIPLY, DAMAGE_TABS]) and list(tabs) == [WEAPON_TAB]
    assert struct.unpack_from('<H', tabs[WEAPON_TAB], 14)[0] == C.FO4.index('HasKeyword')
    assert struct.unpack_from('<I', tabs[WEAPON_TAB], 18)[0] == HOLLOW_MARK
    assert struct.unpack('<f', dict(params)[b'EPFD'])[0] == 1.75
    assert blocked == bytes([armor_step.PERCENT_BLOCKED, SET_VALUE, OWNER_TABS]) and none == {}
    assert struct.unpack('<f', dict(zero)[b'EPFD'])[0] == 0.0


def test_fnv_hands_the_block_settings_skills_and_every_animation_keyword(monkeypatch):
    """BlockBase 5, BlockMult 0.3, one keyword per FNV animation type, Melee Weapons and Unarmed forms."""
    forms, values = _step(monkeypatch, 'fnv').rules()
    assert set(forms) == {'MeleeSkill', 'UnarmedSkill'} and all(forms.values())
    assert values['BlockBase'] == ('float', 5.0) and values['BlockMult'] == ('float', 0.3)
    assert values['WeaponAnims'][0] == 'objects' and len(values['WeaponAnims'][1]) == len(ANIM_TYPES)


def test_fallout_3_has_no_armor_step(monkeypatch):
    """Fallout 3 has no DT: no entries and no SetArmorStep values."""
    step = _step(monkeypatch, 'fo3')
    assert step.entries() == [] and step.rules() == ({}, {})
