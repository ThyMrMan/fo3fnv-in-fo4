"""The source game's healing skills, melee damage, speed and poison resistance on the combat rules perk
(spike.healing_skills, spike.derived_stats)."""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import derived_stats as D
from fo4_import.spike import healing_skills as HS
from fo4_import.spike.perks import SPELL_TEMPLATE
from fo4_import.spike.weapon_skills import scaled

#: FalloutNV.esm's values (fnv_settings): Medicine and Survival x 2 / 100, melee Strength x 0.5, the move penalties.
FNV = {'fMagicMedicineSkillBase': 1.0, 'fMagicMedicineSkillMult': 2.0, 'fMagicSurvivalSkillBase': 1.0,
       'fMagicSurvivalSkillMult': 2.0, 'fAVDMeleeDamageStrengthMult': 0.5, 'fAVDMeleeDamageStrengthOffset': 0.0,
       'fAVDPoisonResistEnduranceMult': 5.0, 'fAVDPoisonResistEnduranceOffset': -1.0,
       'fMoveHeavyArmorPenalty': 0.15, 'fMoveMediumArmorPenalty': 0.075, 'fMove2HBigPenalty': 0.1,
       'fMove2HRPenalty': 0.1, 'fMoveNoWeaponMult': 1.1}
RADS = (0x24F34, 0x6FA1C)


def _builder() -> SimpleNamespace:
    """A builder whose keywords are numbered by EditorID and whose writes are kept."""
    names, written = {}, []
    keyword = SimpleNamespace(keyword=lambda edid: names.setdefault(edid, 0x01000800 + len(names)))
    perks = SimpleNamespace(raising=lambda name: 0xABC, vanilla={SPELL_TEMPLATE: (1, {b'ETYP': bytes(4),
                                                                                       b'SPIT': bytes(12)})})
    return SimpleNamespace(type_keywords=keyword, names=names, written=written, counts=Counter(), perks=perks,
                           consumables=SimpleNamespace(effects=SimpleNamespace(rads=set(RADS))),
                           writer=SimpleNamespace(derive_formid=lambda site, key: 0x01000900,
                                                  add_record=lambda sig, rec: written.append((sig, rec))))


def _ctdas(blob: bytes) -> list:
    """(operator, value, function, parameter 1) of each CTDA in `blob`."""
    return [struct.unpack_from('<B3xfH2xI', blob, i + 6) for i in range(0, len(blob), 38)]


def test_a_skill_at_base_one_is_one_multiply_one_plus_actor_value_entry():
    """1 + skill x 2 / 100 is one entry; base 0.5 keeps its Multiply Value."""
    (data, tabs, params), = scaled(29, 3, {}, 0x0500081D, 1.0, 2.0)
    assert data == bytes([29, 14, 3]) and params[1][1] == struct.pack('<If', 0x0500081D, 0.02)
    assert [e[0][1] for e in scaled(35, 3, {}, 1, 0.5, 0.5)] == [3, 14]


def test_new_vegas_scales_medicine_items_and_food_but_not_foods_rads():
    """Mod Spell Magnitude x (1 + Medicine x 0.02) on FNV_MedicineItem, x (1 + Survival x 0.02) on FNV_FoodItem with
    its Rads effects excepted (GetIsID == 0 on the effect tab).
    See: docs/fork/fo4_combat_feel.md#healing-skills
    """
    builder = _builder()
    (med, med_tabs, med_params), (food, food_tabs, food_params) = HS.HealingSkills(builder, FNV, 'falloutnv', 1).entries()
    assert med == food == bytes([29, 14, 3])
    assert med_params[1][1] == struct.pack('<If', actor_value_form('Medicine', 1), 0.02)
    assert food_params[1][1] == struct.pack('<If', actor_value_form('Survival', 1), 0.02)
    has = C.FO4.index('EPMagic_SpellHasKeyword')
    assert _ctdas(med_tabs[1]) == [(0, 1.0, has, builder.names['FNV_MedicineItem'])] and 2 not in med_tabs
    assert _ctdas(food_tabs[2]) == [(0, 0.0, C.FO4.index('GetIsID'), fid) for fid in RADS]


def test_fallout_3_scales_only_medicine_items():
    """Fallout3.exe scales Medicine-flagged items only: one entry."""
    entries = HS.HealingSkills(_builder(), FNV, 'fallout3', 1).entries()
    assert len(entries) == 1 and struct.unpack('<If', entries[0][2][1][1])[0] == actor_value_form('Medicine', 1)


def test_an_alchs_flags_name_its_keywords():
    """Medicine (0x4) and Food (0x2) each their keyword; a chem none."""
    assert HS.flag_keywords(0x5) == ['FNV_MedicineItem'] and HS.flag_keywords(0x3) == ['FNV_FoodItem']
    assert HS.flag_keywords(0x1) == []


def test_melee_adds_strength_times_half_and_new_vegas_turns_off_weapon_weight_slowdown():
    """Mod Weapon Attack Damage + Strength x 0.5 on a Melee1Hand, Melee2Hand or Thrown weapon (ORed); FNV also Set
    Value 0 on Mod Drawn Weapon Weight Speed Effect, which FO3 keeps.
    See: docs/fork/fo4_combat_feel.md#derived-stats
    """
    builder = _builder()
    (melee, tabs, params), (weight, weight_tabs, weight_params) = D.SourceStats(builder, FNV, 'falloutnv', 1).entries()
    assert melee == bytes([35, 5, 3]) and struct.unpack('<If', params[1][1]) == (actor_value_form('Strength', 1), 0.5)
    ops = [op for op, *_ in _ctdas(tabs[1])]
    assert ops == [1, 1, 0] and {'FNV_WeaponAnimMelee1Hand', 'FNV_WeaponAnimThrown'} <= set(builder.names)
    assert weight == bytes([97, 1, 1]) and weight_tabs == {} and struct.unpack('<f', weight_params[1][1]) == (0.0,)
    assert len(D.SourceStats(_builder(), FNV, 'fallout3', 1).entries()) == 1


def test_poison_resistance_adds_five_per_endurance_point_above_one():
    """(END - 1) x 5: no base effect, then + 5 at Endurance >= 2 .. 10, on the PoisonResist raise."""
    builder = _builder()
    assert D.SourceStats(builder, FNV, 'falloutnv', 1).ability() == 0x01000900
    record = builder.written[0][1]
    tests = [_ctdas(record[i:i + 38])[0] for i in range(len(record)) if record[i:i + 4] == b'CTDA']
    assert tests == [(0x60, float(n), C.FO4.index('GetValue'), actor_value_form('Endurance', 1)) for n in range(2, 11)]
    assert record.count(struct.pack('<fII', 5.0, 0, 0)) == 9


def test_speed_follows_new_vegas_armor_gun_and_holster_terms_on_the_players_speed_mult():
    """At SpeedMult 82.6: holstered x 1.1 (+8.26; heavy -> 1.1 x 0.85), drawn heavy -12.39, medium -6.195, big
    guns and rifles -8.26 each."""
    out = D.speed_pairs(_builder(), FNV, 0xABC, 82.6)
    values = [struct.unpack_from('<f', out, i + 6)[0] for i in range(len(out)) if out[i:i + 4] == b'EFIT']
    expected = [82.6 * 0.1, 82.6 * (1.1 * 0.85 - 1), 82.6 * (1.1 * 0.925 - 1), -82.6 * 0.15, -82.6 * 0.075,
                -8.26, -8.26]
    assert [round(v, 3) for v in values] == [round(v, 3) for v in expected]


def test_only_body_armor_takes_its_weight_class_keyword():
    """Heavy (0x80) before Medium (0x08), on armor covering UpperBody (biped 0x4) only."""
    assert D.body_armor_keyword(0x4, 0x80 | 0x08) == 'FNV_BodyArmorHeavy'
    assert D.body_armor_keyword(0x4, 0x08) == 'FNV_BodyArmorMedium'
    assert D.body_armor_keyword(0x1, 0x80) is None and D.body_armor_keyword(0x4, 0x20) is None
