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
from fo4_import.spike import weapon_speeds as WS
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: FalloutNV.esm's values (fnv_settings): Medicine and Survival x 2 / 100, melee Strength x 0.5, the move penalties.
FNV = {'fMagicMedicineSkillBase': 1.0, 'fMagicMedicineSkillMult': 2.0, 'fMagicSurvivalSkillBase': 1.0,
       'fMagicSurvivalSkillMult': 2.0, 'fAVDMeleeDamageStrengthMult': 0.5, 'fAVDMeleeDamageStrengthOffset': 0.0,
       'fAVDPoisonResistEnduranceMult': 5.0, 'fAVDPoisonResistEnduranceOffset': -1.0,
       'fMoveHeavyArmorPenalty': 0.15, 'fMoveMediumArmorPenalty': 0.075, 'fMove2HBigPenalty': 0.1,
       'fMove2HRPenalty': 0.1, 'fMoveNoWeaponMult': 1.1}
RADS = (0x24F34, 0x6FA1C)
#: Keywords ChemEffect (on Rads and Health effects), HC_IngestedRads and ChemTypeRadaway (each on one Rads effect).
CHEM_EFFECT, INGESTED_RADS, RADAWAY = 0x1A, 0x2B, 0x3C
#: {effect: (actor value, keywords)}: DamageRadiationChem, RestoreRadsChem on Rads (0x2E1), a Health (0x2D4) effect.
KNOWN = {RADS[0]: (0x2E1, [CHEM_EFFECT, INGESTED_RADS]), RADS[1]: (0x2E1, [CHEM_EFFECT, RADAWAY]),
         0x4D: (0x2D4, [CHEM_EFFECT])}


def _builder(known: dict = None) -> SimpleNamespace:
    """A builder whose keywords are numbered by EditorID and whose writes are kept; `known` its effects' keywords."""
    names, written = {}, []
    keyword = SimpleNamespace(keyword=lambda edid: names.setdefault(edid, 0x01000800 + len(names)), written=set())
    perks = SimpleNamespace(raising=lambda name: 0xABC, vanilla={SPELL_TEMPLATE: (1, {b'ETYP': bytes(4),
                                                                                       b'SPIT': bytes(12)})})
    consumables = SimpleNamespace(effects=SimpleNamespace(rads=set(RADS), health={0x4D, 0x0B000077}),
                                  effect_keywords=KNOWN if known is None else known)
    return SimpleNamespace(type_keywords=keyword, names=names, written=written, counts=Counter(), perks=perks,
                           consumables=consumables,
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
    """Mod Spell Magnitude x (1 + Medicine x 0.02) on FNV_MedicineItem, x (1 + Survival x 0.02) on FNV_FoodItem
    lacking the keywords only Rads effects carry (ChemEffect, on a Health effect too, is not one), on the spell tab.
    See: docs/fork/fo4_combat_feel.md#healing-skills
    """
    builder = _builder()
    (med, med_tabs, med_params), (food, food_tabs, food_params) = HS.HealingSkills(builder, FNV, 'falloutnv', 1).entries()
    assert med == food == bytes([29, 14, 3])
    assert med_params[1][1] == struct.pack('<If', actor_value_form('Medicine', 1), 0.02)
    assert food_params[1][1] == struct.pack('<If', actor_value_form('Survival', 1), 0.02)
    has = C.FO4.index('EPMagic_SpellHasKeyword')
    assert _ctdas(med_tabs[1]) == [(0, 1.0, has, builder.names['FNV_MedicineItem'])] and list(med_tabs) == [1]
    assert _ctdas(food_tabs[1]) == [(0, 1.0, has, builder.names['FNV_FoodItem']), (0, 0.0, has, INGESTED_RADS),
                                    (0, 0.0, has, RADAWAY)] and list(food_tabs) == [1]
    assert not builder.counts['food Rads effect scaled (no keyword of its own)']


def test_a_rads_effect_without_a_keyword_of_its_own_is_counted():
    """A Rads effect with only a shared keyword, or none known, goes uncovered."""
    builder = _builder({RADS[0]: (0x2E1, [CHEM_EFFECT]), 0x4D: (0x2D4, [CHEM_EFFECT])})
    food_tabs = HS.HealingSkills(builder, FNV, 'falloutnv', 1).entries()[1][1]
    assert len(_ctdas(food_tabs[1])) == 1 and builder.counts['food Rads effect scaled (no keyword of its own)'] == 2


def test_fallout_3_scales_only_medicine_items():
    """Fallout3.exe scales Medicine-flagged items only: one entry."""
    entries = HS.HealingSkills(_builder(), FNV, 'fallout3', 1).entries()
    assert len(entries) == 1 and struct.unpack('<If', entries[0][2][1][1])[0] == actor_value_form('Medicine', 1)


def test_the_health_effects_carry_their_keyword_only_once_a_perk_tests_it(monkeypatch):
    """Fallout4.esm's effect a Health effect became (0x4D) is overridden with FNV_HealthEffect after its FULL, the
    rest kept; ours (0x0B000077) is counted; nothing is written while no perk made the keyword.
    See: docs/fork/fo4_combat_feel.md#better-healing
    """
    body = b''.join(pack_subrecord(t, d) for t, d in (('EDID', b'RestoreHealthFood\0'), ('FULL', b'Heal\0'),
                                                       ('DATA', bytes(8))))
    monkeypatch.setattr(HS, 'walk', lambda raw, sig: [(SimpleNamespace(form_id=0x4D, flags=0x40000, body=body), None)])
    builder = _builder()
    builder.fo4 = b''
    HS.mark_health_effects(builder)
    assert builder.written == []
    builder.type_keywords.written.add(builder.writer.derive_formid('', HS.HEALTH_EFFECT))
    HS.mark_health_effects(builder)
    (sig, rec), = builder.written
    assert sig == 'MGEF' and struct.unpack_from('<4sIII', rec) [2:] == (0, 0x4D)
    subs = list(subrecords(rec[24:]))
    assert [t for t, _ in subs] == [b'EDID', b'FULL', b'KSIZ', b'KWDA', b'DATA']
    assert dict(subs)[b'KWDA'] == struct.pack('<I', 0x01000900)
    assert builder.counts['Health effect left unmarked (not Fallout4.esm\'s)'] == 1


def test_an_alchs_flags_name_its_keywords():
    """Medicine (0x4) and Food (0x2) each their keyword; a chem none."""
    assert HS.flag_keywords(0x5) == ['FNV_MedicineItem'] and HS.flag_keywords(0x3) == ['FNV_FoodItem']
    assert HS.flag_keywords(0x1) == []


def test_melee_adds_strength_times_half_and_new_vegas_turns_off_weapon_weight_slowdown():
    """Mod Weapon Attack Damage + the helper's MeleeDamage (Samurai Armor 10) and + Strength x 0.5 on a Melee1Hand,
    Melee2Hand or Thrown weapon (ORed); FNV also Set Value 0 on Mod Drawn Weapon Weight Speed Effect, which FO3 keeps.
    See: docs/fork/fo4_combat_feel.md#derived-stats
    """
    builder = _builder()
    bonus, (melee, tabs, params), (weight, weight_tabs, weight_params) = D.SourceStats(
        builder, FNV, 'falloutnv', 1).entries()
    assert melee == bytes([35, 5, 3]) and struct.unpack('<If', params[1][1]) == (actor_value_form('Strength', 1), 0.5)
    assert bonus[:2] == (melee, tabs) and struct.unpack('<If', bonus[2][1][1]) == (0x01000847, 1.0)
    ops = [op for op, *_ in _ctdas(tabs[1])]
    assert ops == [1, 1, 0] and {'FNV_WeaponAnimMelee1Hand', 'FNV_WeaponAnimThrown'} <= set(builder.names)
    assert weight == bytes([97, 1, 1]) and weight_tabs == {} and struct.unpack('<f', weight_params[1][1]) == (0.0,)
    assert len(D.SourceStats(_builder(), FNV, 'fallout3', 1).entries()) == 2


def test_poison_resistance_adds_five_per_endurance_point_above_one():
    """(END - 1) x 5: no base effect, then + 5 at Endurance >= 2 .. 10, on the PoisonResist raise."""
    builder = _builder()
    assert D.SourceStats(builder, FNV, 'falloutnv', 1).ability() == 0x01000900
    record = builder.written[0][1]
    tests = [_ctdas(record[i:i + 38])[0] for i in range(len(record)) if record[i:i + 4] == b'CTDA']
    assert tests == [(0x60, float(n), C.FO4.index('GetValue'), actor_value_form('Endurance', 1)) for n in range(2, 11)]
    assert record.count(struct.pack('<fII', 5.0, 0, 0)) == 9


def test_rad_resistance_adds_two_per_endurance_point_above_one():
    """(END - 1) x 2 on the RadResist raise, after poison's nine steps.
    See: docs/reference/fallout_chems_radiation.md#sickness-ours
    """
    builder = _builder()
    rads = {**FNV, 'fAVDRadResistEnduranceMult': 2.0, 'fAVDRadResistEnduranceOffset': -1.0}
    D.SourceStats(builder, rads, 'falloutnv', 1).ability()
    record = builder.written[0][1]
    assert record.count(struct.pack('<fII', 5.0, 0, 0)) == 9 and record.count(struct.pack('<fII', 2.0, 0, 0)) == 9


def test_agility_sets_reload_and_equip_speed_in_new_vegas_alone():
    """1 + (Agility - 5) x 0.1 as what each value adds to 1: -0.4, then 0.1 at Agility 2 to 10; Fallout 3, whose exe
    lacks the rule, adds nothing.
    See: docs/fork/fo4_combat_feel.md#agility-speeds
    """
    rule, raised = {'fAgilityReloadBase': 5.0, 'fAgilityReloadModifier': 0.1}, []
    perks = SimpleNamespace(raise_of=lambda value: raised.append(value) or 0xABC)
    pairs = WS.agility_pairs(perks, WS.agility_speed(rule, 'falloutnv'))
    adds = [round(struct.unpack_from('<f', pairs, i + 6)[0], 4) for i in range(len(pairs)) if pairs[i:i + 4] == b'EFIT']
    assert raised == [0x2D3, 'EquipSpeedMult'] and adds == ([-0.4] + [0.1] * 9) * 2
    assert pairs.count(struct.pack('<HxxI', C.FO4.index('GetValue'), actor_value_form('Agility', 1))) == 18
    assert WS.agility_speed(rule, 'fallout3') == (1.0, 0.0) and not WS.agility_pairs(perks, (1.0, 0.0))


def test_speed_follows_new_vegas_armor_gun_and_holster_terms_on_the_players_speed_mult():
    """At SpeedMult 82.6 (player) and 100.0 (humanoid NPCs): holstered x 1.1, armor classes, and 2H weapons."""
    out = D.speed_pairs(_builder(), FNV, 0xABC, 82.6)
    values = [struct.unpack_from('<f', out, i + 6)[0] for i in range(len(out)) if out[i:i + 4] == b'EFIT']
    expected = [v for base in (82.6, 100.0) for v in (
        base * 0.1, base * (1.1 * 0.85 - 1), base * (1.1 * 0.925 - 1),
        -base * 0.15, -base * 0.075, -base * 0.1, -base * 0.1)]
    assert [round(v, 3) for v in values] == [round(v, 3) for v in expected]


FO3 = {'fMoveWeightMin': 0.0, 'fMoveWeightMax': 150.0, 'fMoveEncumEffect': 0.4, 'fMoveEncumEffectNoWea': 0.3,
       'fMoveNoWeaponMult': 1.1}


def _fo3_weight() -> 'D.WeightSpeed':
    """Fallout 3's weight rule on a _builder() whose SpeedMult effect is 0xEEE, the player at SpeedMult 82.6."""
    builder = _builder()
    builder.perks.vanilla_raise = {0x2DA: 0xEEE}.get
    weight = D.WeightSpeed(builder, FO3, 'fallout3')
    weight.speed = 82.6
    return weight


def test_a_fo3_weapons_weight_is_its_binary_digit_keywords():
    """7.5 is 4 + 2 + 1 + 0.5; 300 caps at 150 = 128 + 16 + 4 + 2; New Vegas marks none.
    See: docs/reference/fallout_player_stats.md#speed-ours
    """
    weight = _fo3_weight()
    seven, heavy = weight.keywords(7.5), weight.keywords(300.0)
    names = {fid: edid for edid, fid in weight.builder.names.items()}
    assert [names[k] for k in seven] == ['FO3_WeaponWeight0_5', 'FO3_WeaponWeight1', 'FO3_WeaponWeight2',
                                         'FO3_WeaponWeight4']
    assert [names[k][16:] for k in heavy] == ['2', '4', '16', '128']
    assert D.WeightSpeed(_builder(), FNV, 'falloutnv').keywords(7.5) == []


def test_fo3s_holstered_weapon_slows_by_each_weight_digit_and_the_player_gains_the_holster_bonus():
    """Per digit b: player, human NPC (holstered x 1.1), creature (x 1.0); holstered +8.26 (player) and +10.0 (NPC).
    See: docs/reference/fallout_player_stats.md#speed-ours
    """
    out = _fo3_weight().ability_pairs()
    values = [round(struct.unpack_from('<f', out, i + 6)[0], 4) for i in range(len(out)) if out[i:i + 4] == b'EFIT']
    expected = [v for b in D.WEIGHT_BITS for v in (
        -82.6 * 1.1 * 0.3 * b / 150, -100 * 1.1 * 0.3 * b / 150, -100 * 0.3 * b / 150)] + [8.26, 10.0]
    assert values == [round(v, 4) for v in expected]
    assert D.WeightSpeed(_builder(), FNV, 'falloutnv').ability_pairs() == b''


def test_only_body_armor_takes_its_weight_class_keyword():
    """Heavy (0x80) before Medium (0x08), on armor covering UpperBody (biped 0x4) only."""
    assert D.body_armor_keyword(0x4, 0x80 | 0x08) == 'FNV_BodyArmorHeavy'
    assert D.body_armor_keyword(0x4, 0x08) == 'FNV_BodyArmorMedium'
    assert D.body_armor_keyword(0x1, 0x80) is None and D.body_armor_keyword(0x4, 0x20) is None
