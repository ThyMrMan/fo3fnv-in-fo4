"""FNV's random critical roll on FO4: weapon factors, the perk's additions, the folded multipliers, who holds it."""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike import combat_perk as CP
from fo4_import.spike import consumable_effects as CE
from fo4_import.spike import criticals as CR
from fo4_import.spike import weapon_skills as WS
from fo4_import.spike import requirement_spread as RS
from fo4_import.spike import npc_skills as NS
from fo4_import.spike import sneak_attacks as SA
from fo4_import.spike import sneak_skill as SK
from fo4_import.spike import weapon_poisons as WP
from fo4_import.spike import perks as PK
from fo4_import.spike import attack_spells as AS
from fo4_import.spike import equipment as EQ
from fo4_import.spike import derived_stats as DS
from script_convert.target import fallout4_actor_values
from fo4_import.spike.type_tests import FACTORED, crit_factor, requirement_names, weapon_names
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


def _weapon(mult: float, flags1: int = 0, rate: float = 8.0) -> dict:
    """Raw FNV WEAP subrecords: DNAM with Flags1 and Fire Rate, CRDT with Crit % Mult."""
    dnam = bytearray(108)
    dnam[12] = flags1
    struct.pack_into('<f', dnam, 64, rate)
    return {b'DNAM': bytes(dnam), b'CRDT': struct.pack('<HxxfB3xI', 16, mult, 0, 0)}


def test_the_factor_is_crit_mult_over_fire_rate_for_automatic_weapons_only():
    """An automatic divides by its fire rate (the assault rifle's 1/8); a semi-automatic does not; 1 gets none."""
    assert crit_factor(_weapon(1.0, 0x2, 8.0)) == ('FNV_CritFactor_1_8', 0.125)
    assert crit_factor(_weapon(2.0, 0x0, 8.0)) == ('FNV_CritFactor_2_1', 2.0)
    assert crit_factor(_weapon(1.0)) is None and crit_factor({b'DNAM': bytes(108)}) is None
    assert weapon_names(_weapon(0.0))[-2:] == (FACTORED, 'FNV_CritFactor_0_1')


def _criticals(factors: list, base: float = 0.0) -> CR.Criticals:
    """A Criticals with `factors`, Luck 0x2C8 and CritChance 0x0100081F, keywords numbered by name."""
    crit = CR.Criticals.__new__(CR.Criticals)
    names = {}
    keywords = SimpleNamespace(keyword=lambda edid: names.setdefault(edid, 0x100 + len(names)))
    crit.builder = SimpleNamespace(type_keywords=keywords, counts={'critical chance multiplier folded': 0})
    crit.base, crit.mult, crit.luck, crit.chance, crit.factors = base, 1.0, 0x2C8, 0x0100081F, factors
    return crit


def test_the_perk_adds_luck_and_crit_chance_times_each_factor():
    """Per factor (and 1 for an unmarked weapon): Luck x f x the Luck mult and CritChance x f, on entry point 1;
    the base only when it is not 0; a folded x1.15 adds 0.15 of the same, keeping its own tabs."""
    crit = _criticals([('FNV_CritFactor_1_8', 0.125)])
    adds = crit.adds(1.0, {})
    values = [struct.unpack('<If', dict(p)[b'EPFD']) for _, _, p in adds]
    assert [d for d, _, _ in adds] == [bytes([1, 5, 3])] * 4
    assert values == [(0x2C8, 1.0), (0x0100081F, 1.0), (0x2C8, 0.125), (0x0100081F, 0.125)]
    folded = crit.folded({1: b'melee'}, 1.15)
    assert abs(struct.unpack('<If', dict(folded[0][2])[b'EPFD'])[1] - 0.15) < 1e-6
    assert folded[0][1][1].endswith(b'melee') and len(_criticals([], base=2.0).adds(1.0, {})) == 3


def _npc(*subs) -> bytes:
    """An FO4 NPC_ record of `subs` (tag, data)."""
    return pack_fo4_record('NPC_', 0x1000, 0, b''.join(pack_subrecord(t, d) for t, d in subs))


def test_an_npc_gets_the_perk_in_its_perk_list_or_a_new_one_once():
    """A new PRKZ/PRKR before COCT; appended to an existing list with the count raised; never twice."""
    plain = CP.with_perk(_npc(('EDID', b'A\0'), ('RNAM', bytes(4)), ('COCT', bytes(4))), 0x0B000001)
    assert [t for t, _ in subrecords(plain[24:])] == [b'EDID', b'RNAM', b'PRKZ', b'PRKR', b'COCT']
    held = _npc(('EDID', b'A\0'), ('PRKZ', struct.pack('<I', 1)), ('PRKR', struct.pack('<IB', 5, 1)), ('AIDT', b'x'))
    got = list(subrecords(CP.with_perk(held, 0x0B000001)[24:]))
    assert got[1] == (b'PRKZ', struct.pack('<I', 2)) and got[3] == (b'PRKR', struct.pack('<IB', 0x0B000001, 1))
    assert CP.with_perk(plain, 0x0B000001) == plain
    assert struct.unpack_from('<I', plain, 4)[0] == len(plain) - 24


def test_a_weapon_skill_scales_damage_and_spread_for_an_attacker_holding_it(monkeypatch):
    """Per skill: damage x fDamageSkillBase then x (1 + skill x mult / (100 x base)), not on hand-to-hand
    weapons; spread x (1 - skill x fWobbleToSkillConversion / 100); each only when the attacker has the skill."""
    monkeypatch.setattr(WS, 'actor_value_form', lambda name, index: 0x01000819)
    names = {}
    skills = WS.WeaponSkills.__new__(WS.WeaponSkills)
    skills.builder = SimpleNamespace(type_keywords=SimpleNamespace(keyword=lambda e: names.setdefault(e, len(names))))
    skills.settings, skills.helper_index, skills.skills = {'fDamageSkillBase': 0.5, 'fDamageSkillMult': 0.5,
                                                           'fWobbleToSkillConversion': 0.5}, 1, ['Guns']
    damage, scale, spread, own, vats_base, vats_skill, sway_m, sway_k, *rest = skills.entries()
    assert len(rest) == 6
    assert (sway_m[0], sway_k[0]) == (bytes([102, 3, 1]), bytes([102, 14, 1]))
    assert len(spread[1][0]) == 2 * 38 and struct.unpack_from('<H', spread[1][0], 6 + 8)[0] == 136
    assert len(own[1][0]) == 4 * 38 and len(own[1][1]) == 2 * 38 and own[2] == spread[2] and 'FNV_FixedCone' in names
    assert (vats_base[0], vats_skill[0]) == (bytes([123, 3, 1]), bytes([123, 14, 1]))
    assert struct.unpack('<f', dict(vats_base[2])[b'EPFD'])[0] == 0.5 and len(vats_skill[1][0]) == 38
    assert abs(struct.unpack('<If', dict(vats_skill[2])[b'EPFD'])[1] - 0.01) < 1e-9
    assert (damage[0], scale[0], spread[0]) == (bytes([35, 3, 3]), bytes([35, 14, 3]), bytes([134, 14, 2]))
    assert struct.unpack('<f', dict(damage[2])[b'EPFD'])[0] == 0.5
    av, per_point = struct.unpack('<If', dict(scale[2])[b'EPFD'])
    assert av == 0x01000819 and abs(per_point - 0.01) < 1e-9
    assert abs(struct.unpack('<If', dict(spread[2])[b'EPFD'])[1] + 0.005) < 1e-9
    assert len(damage[1][1]) == 2 * 38 and 'FNV_WeaponAnimHandToHand' in names and 'FNV_WeaponSkillGuns' in names


def test_vats_and_sneak_attacks_add_to_the_critical_chance():
    """In V.A.T.S. + the bonus; a player's sneak attack adds (mult - 1) x the base terms and the V.A.T.S. bonus."""
    crit = _criticals([])
    crit.vats, crit.sneak = 5.0, 100.0
    entries = crit.entries()
    added = [struct.unpack('<f', dict(p)[b'EPFD'])[0] for d, _, p in entries if d[1] == CR.ADD_VALUE]
    assert len(entries) == 2 + 2 + 2 and added == [5.0, 99 * 5.0]
    sneak = [t for d, t, p in entries if d[1] == CR.ADD_AV_MULT and struct.unpack('<If', dict(p)[b'EPFD'])[1] == 99]
    assert sneak and CR.OWNER_TAB in sneak[0]


def test_sneak_attack_damage_is_fnvs_melee_value_unless_the_weapon_is_ranged():
    """Mod Sneak Attack Mult set: the other value with a ranged FNV animation keyword (OR'd), else melee's."""
    names = {}
    sneak = SA.SneakAttacks.__new__(SA.SneakAttacks)
    sneak.builder = SimpleNamespace(type_keywords=SimpleNamespace(keyword=lambda e: names.setdefault(e, len(names))))
    sneak.melee, sneak.other = 5.0, 1.0
    (ranged_data, ranged, ranged_p), (_, melee, melee_p) = sneak.entries()
    assert ranged_data == bytes([18, 1, 3]) and struct.unpack('<f', dict(ranged_p)[b'EPFD'])[0] == 1.0
    assert struct.unpack('<f', dict(melee_p)[b'EPFD'])[0] == 5.0 and 'FNV_WeaponAnimMelee1Hand' not in names
    assert len(ranged[1]) == len(melee[1]) == 11 * 38


def test_a_poison_is_an_ingestible_whose_every_effect_is_hostile():
    """FNV's IsPoison: all effects carry the hostile flag; one helpful effect (or none) is not a poison."""
    poisons = WP.WeaponPoisons.__new__(WP.WeaponPoisons)
    poisons.builder = SimpleNamespace(perks=SimpleNamespace(fnv_effects={'DamageHealth': {'DATA.Flags': '4'},
                                                                        'RestoreHealth': {'DATA.Flags': '0'}}))
    rec = {'EffectCount': '2', 'Effect[0].EFID': 'DamageHealth', 'Effect[1].EFID': 'DamageHealth'}
    assert poisons.is_poison(rec) and not poisons.is_poison({**rec, 'Effect[1].EFID': 'RestoreHealth'})
    assert not poisons.is_poison({'EffectCount': '0'})


def test_the_poison_confirmation_is_a_yes_no_box_with_fnvs_text():
    """write() adds FNV's sPoisonConfirmMessage (the exe default) as a message box, Yes then No."""
    written = []
    poisons = WP.WeaponPoisons.__new__(WP.WeaponPoisons)
    poisons.builder = SimpleNamespace(writer=SimpleNamespace(add_record=lambda sig, data: written.append((sig, data))))
    poisons.coats, poisons.list_fid, poisons.confirm_fid = [], 0x10, 0x11
    poisons.messages = {WP.CONFIRM: WP.DEFAULTS[WP.CONFIRM]}
    poisons.write()
    sig, data = written[-1]
    subs = list(subrecords(data[24:]))
    assert sig == 'MESG' and dict(subs)[b'DESC'] == b'Do you want to poison the weapon?\x00'
    assert dict(subs)[b'DNAM'] == struct.pack('<I', 1) and [d for t, d in subs if t == b'ITXT'] == [b'Yes\x00', b'No\x00']


def test_fnv_damage_threshold_is_fo4_damage_resist_and_fnv_dr_the_helpers():
    """FNV DT is FO4 DamageResist; FNV DR is the helper's FalloutDamageResist."""
    values = fallout4_actor_values()
    assert values['damagethreshold'] == ('DamageResist', 'Fallout4.esm', 0x2E3)
    assert values['damageresist'][:2] == ('FalloutDamageResist', 'FalloutHelpers.esl')


def test_an_attacker_dt_perk_becomes_fo4_target_resistance_less_the_ignored_dt():
    """FNV entry 58 Set Value 15 (Piercing Strike) is FO4 entry 37 Add Value -15."""
    perks = PK.Perks.__new__(PK.Perks)
    perks.tabs, perks.forms, perks.script_vars, perks.builder = {37: 3}, {}, {}, SimpleNamespace(counts=Counter())
    rec = {'Effect[0].EntryPoint': '58', 'Effect[0].Function': '1', 'Effect[0].ValueType': '1',
           'Effect[0].Value': struct.pack('<f', 15.0).hex()}
    data, _, params = perks._entry_point(rec, 'Effect[0]')
    assert data == bytes([37, 2, 3]) and struct.unpack('<f', dict(params)[b'EPFD'])[0] == -15.0


def _stat_perks(constants: dict) -> tuple:
    """A Perks with Fallout4.esm's `constants` and a writer that keeps its records; (perks, written)."""
    perks, written = PK.Perks.__new__(PK.Perks), []
    perks.constants, perks.forms, perks.script_vars, perks.helper_index = constants, {}, {}, 1
    perks.vanilla = {PK.SPELL_TEMPLATE: (0, {b'ETYP': bytes(4), b'SPIT': bytes(36)})}
    perks.builder = SimpleNamespace(counts=Counter(), new_id=lambda key: 0x0B000100,
                                    writer=SimpleNamespace(add_record=lambda sig, data: written.append(data)))
    return perks, written


def test_a_stat_entry_point_is_an_ability_on_fo4s_own_effect_in_its_units():
    """Rapid Reload (37 Multiply 1.25) is ReloadSpeedMult +0.25 on Fallout4.esm's effect; Nerves of Steel
    (39 x1.2) ActionPointRate +1.2; with no FO4 effect for a FormID value, left out and counted."""
    perks, written = _stat_perks({(0x2D3, False, False): 0xAAA, (0x2D8, False, True): 0xBBB})
    for ep, value in (('37', 1.25), ('39', 1.2)):
        rec = {'Effect[0].EntryPoint': ep, 'Effect[0].Function': '3', 'Effect[0].Value': struct.pack('<f', value).hex()}
        assert perks._stat_ability(rec, 'Effect[0]', b'', 'PERK 1') == 0x0B000100
    pairs = [dict(subrecords(r[24:])) for r in written]
    assert struct.unpack('<I', pairs[0][b'EFID'])[0] == 0xAAA and struct.unpack('<I', pairs[1][b'EFID'])[0] == 0xBBB
    assert abs(struct.unpack_from('<f', pairs[0][b'EFIT'])[0] - 0.25) < 1e-6
    assert abs(struct.unpack_from('<f', pairs[1][b'EFIT'])[0] - 1.2) < 1e-5
    perks.constants = {}
    assert perks._stat_ability(rec, 'Effect[0]', b'', 'PERK 1') is None
    assert perks.builder.counts['perk effect left out (stat entry: no FO4 effect)'] == 1


def test_raising_an_actor_value_takes_vanillas_constant_effect_else_a_copy(monkeypatch):
    """raising(): Fallout4.esm's raise of the actor value when it has one, else a copy of RAISE on it."""
    monkeypatch.setattr(PK, 'actor_value_form', lambda name, index: 0x01000820 if name == 'FalloutDamageResist' else 0x2C2)
    perks, _ = _stat_perks({(0x2C2, False, True): 0xAAA})
    copies = []
    perks.effects = SimpleNamespace(copy=lambda *args: copies.append(args) or 0xBBB)
    assert perks.raising('Strength') == 0xAAA and perks.raising('FalloutDamageResist') == 0xBBB
    assert copies == [(PK.RAISE, 'FalloutDamageResist', 'copy', f'{PK.RAISE} FalloutDamageResist',
                       f'FNV_{PK.RAISE}_FalloutDamageResist')]


def _armor_record(fid: int, dnam: bytes) -> SimpleNamespace:
    """An FNV ARMO of FormID `fid` with DATA and `dnam`, as source_walk yields it."""
    body = pack_subrecord('DATA', struct.pack('<iif', 10, 100, 1.0)) + pack_subrecord('DNAM', dnam)
    return SimpleNamespace(sig=b'ARMO', form_id=fid, body=body, flags=0)


def test_armor_dr_is_resist_and_only_fnvs_dt_field_is_the_fo4_rating(monkeypatch):
    """FNV's DNAM (DR x100, then DT): DR is `resist`, DT `dt` and `rating`; FO3's (DR only): DR is `resist` and
    `rating`, `dt` 0, as FO3 has no DT."""
    recs = [_armor_record(1, struct.pack('<hhfI', 300, 0, 2.0, 0)), _armor_record(2, struct.pack('<hh', 300, 0))]
    monkeypatch.setattr(EQ, 'source_walk', lambda *sigs: [(r, None) for r in recs if r.sig in sigs])
    fields = EQ._fnv_fields()
    assert (fields[1]['resist'], fields[1]['dt'], fields[1]['rating']) == (3.0, 2.0, 2.0)
    assert (fields[2]['resist'], fields[2]['dt'], fields[2]['rating']) == (3.0, 0.0, 3.0)


_ARMOR_SUBS = [(b'EDID', b'A\0'), (b'OBND', bytes(12)), (b'FULL', b'A\0'), (b'MOD2', b'm\0')]
#: An FNV apparel enchantment: Perception +1 (FO4 constant effect 0xDDD, with a condition) and an effect FO4 lacks.
_LUCKY = {'EffectCount': '2', 'Effect[0].EFID': 'IncreasePerception', 'Effect[1].EFID': 'WaterBreathing'}


def _enchanting_equipment(written: list) -> 'EQ.Equipment':
    """An Equipment whose perks raise FalloutDamageResist (0xCCC) and give a spell's first effect (the script
    effect Regen's 0xEE1, else 0xDDD), condition 'C'."""
    perks = SimpleNamespace(raising={'FalloutDamageResist': 0xCCC}.get,
                            constant_target=lambda spell, key: 0xDDD if key == 'Effect[0]' else None,
                            constant_effect=lambda spell, key: (CE.effect_pair(
                                0xEE1 if spell[f'{key}.EFID'] == 'Regen' else 0xDDD, 1.0, 0, 0), b'C')
                            if key == 'Effect[0]' else None)
    equipment = EQ.Equipment.__new__(EQ.Equipment)
    equipment.fnv = {1: {'resist': 3.0}, 2: {'resist': 0.0}, 3: {'resist': 0.0, 'ench': 0x77}}
    equipment.enchantments, equipment.unwritten, equipment.hits, equipment.perks_written = {0x77: _LUCKY}, [], [], False
    equipment.weight_speed = DS.WeightSpeed(None, {}, 'falloutnv')
    equipment.builder = SimpleNamespace(
        counts=Counter(), perks=perks, scripts=SimpleNamespace(effects=SimpleNamespace(
            runs=lambda edid: edid == 'Regen')),
        writer=SimpleNamespace(derive_formid=lambda site, key: {EQ.RESIST_SITE: 0x300, EQ.EFFECT_SITE: 0x400}[site],
                               add_record=lambda sig, data: written.append((sig, dict(subrecords(data[24:]))))))
    return equipment


def test_an_armors_dr_is_a_constant_enchantment_raising_fnvs_dr():
    """An armor with a DR gets an EITM after FULL, in place of the template's own: a Constant Effect, Self
    enchantment raising FalloutDamageResist by it, written once perks are."""
    written = []
    equipment = _enchanting_equipment(written)
    enchanted = _ARMOR_SUBS[:3] + [(b'EITM', bytes(4))] + _ARMOR_SUBS[3:]
    out = equipment._enchant(1, {'EditorID': 'VaultSuit11'}, enchanted)
    assert [s for s, _ in out] == [b'EDID', b'OBND', b'FULL', b'EITM', b'MOD2']
    assert dict(out)[b'EITM'] == struct.pack('<I', 0x300) and not written
    equipment.write_enchantments()
    sig, ench = written[0]
    assert sig == 'ENCH' and ench[b'ENIT'] == AS.ENIT_ARMOR and ench[b'EFID'] == struct.pack('<I', 0xCCC)
    assert struct.unpack_from('<f', ench[b'EFIT'])[0] == 3.0 and ench[b'EDID'] == b'FNV_VaultSuit11Ench\0'


def test_a_stand_in_drops_fo4s_clothing_bonus_and_carries_fnvs_own_effects():
    """The template's EITM (EnchClothingLuck) goes without a replacement when FNV gives none; an FNV enchantment's
    convertible effects, conditions kept, make the armor's own; once perks are written it is written at once."""
    written = []
    equipment = _enchanting_equipment(written)
    enchanted = _ARMOR_SUBS[:3] + [(b'EITM', bytes(4))] + _ARMOR_SUBS[3:]
    assert equipment._enchant(2, {'EditorID': 'Plain'}, enchanted) == _ARMOR_SUBS
    equipment.write_enchantments()
    out = equipment._enchant(3, {'EditorID': 'LuckyShades'}, enchanted)
    assert dict(out)[b'EITM'] == struct.pack('<I', 0x400)
    (sig, ench), = written
    assert ench[b'EFID'] == struct.pack('<I', 0xDDD) and ench[b'EDID'] == b'FNV_LuckyShadesEnch\0'
    assert equipment.builder.counts['armor effect left out (WaterBreathing)'] == 1
    assert equipment.builder.counts['ARMO template enchantment dropped'] == 2


def test_an_armors_script_effect_is_held_by_its_wearer():
    """An enchantment of one script effect (Old World Blues' healing helmets) is a constant effect on the wearer.
    See: docs/fork/fo4_pipeline.md#worn-scripts
    """
    written = []
    equipment = _enchanting_equipment(written)
    equipment.enchantments[0x77] = {'EffectCount': '1', 'Effect[0].EFID': 'Regen'}
    out = equipment._enchant(3, {'EditorID': 'Oscillator'}, _ARMOR_SUBS)
    equipment.write_enchantments()
    assert dict(out)[b'EITM'] == struct.pack('<I', 0x400) and written[0][1][b'EFID'] == struct.pack('<I', 0xEE1)


def test_a_fo3_armors_weight_slows_its_wearer_from_its_enchantment():
    """FO3: an armor of weight 15 with no DR or effect still gets an enchantment: SpeedMult -0.4 x 15 / 150 of the
    player's 82.6 or anyone else's 100 drawn; -0.3 x 15 / 150 holstered, x 1.1 but for creatures.
    See: docs/reference/fallout_player_stats.md#speed-ours
    """
    raw = []
    equipment = _enchanting_equipment([])
    equipment.builder.writer.add_record = lambda sig, data: raw.extend(subrecords(data[24:]))
    equipment.fnv[2]['weight'] = 15.0
    equipment.builder.perks.vanilla_raise = {0x2DA: 0xEEE}.get
    equipment.weight_speed = DS.WeightSpeed(equipment.builder, FO3_WEIGHT, 'fallout3')
    equipment.weight_speed.speed = 82.6
    out = equipment._enchant(2, {'EditorID': 'Leather'}, _ARMOR_SUBS)
    assert dict(out)[b'EITM'] == struct.pack('<I', 0x400)
    equipment.write_enchantments()
    magnitudes = [round(struct.unpack_from('<f', body)[0], 3) for sig, body in raw if sig == b'EFIT']
    assert magnitudes == [-3.304, -4.0, -4.0, -2.726, -3.3, -3.0]
    assert sum(sig == b'CTDA' for sig, _ in raw) == 16


FO3_WEIGHT = {'fMoveWeightMin': 0.0, 'fMoveWeightMax': 150.0, 'fMoveEncumEffect': 0.4, 'fMoveEncumEffectNoWea': 0.3,
              'fMoveNoWeaponMult': 1.1}


def test_a_consumable_effect_with_no_fo4_match_falls_back_to_its_converted_script():
    """An unmapped FNV effect is its script effect when the script converted, else nothing."""
    effects = CE.Effects.__new__(CE.Effects)
    effects.fnv_values, effects.tested = {}, set()
    scripted = {'StealthBoyEffect': 0x0B000200}
    effects.builder = SimpleNamespace(scripts=SimpleNamespace(effects=SimpleNamespace(consumed=scripted.get)))
    assert effects._fo4('StealthBoyEffect', -1) == [0x0B000200] and effects._fo4('NothingEffect', -1) == []


def test_a_weapon_carries_its_strength_and_skill_requirement_keywords():
    """DNAM +168 Strength (above 1) and +200 skill requirement (above 0) as keywords."""
    dnam = bytearray(204)
    struct.pack_into('<I', dnam, 168, 6)
    struct.pack_into('<I', dnam, 200, 50)
    assert requirement_names(bytes(dnam)) == ('FNV_StrengthReq_6', 'FNV_SkillReq_50')
    assert requirement_names(bytes(204)) == () and requirement_names(b'') == ()


def test_a_requirement_shortfall_multiplies_the_cone_per_band(monkeypatch):
    """Strength 3: 1 and 2 short (x1.25, x1.5); skill 25: 3 started steps of 10 (x1.25 to x1.75), for an NPC and the
    player in the sights; a third of the addition for the player at the hip."""
    monkeypatch.setattr(RS, 'actor_value_form', lambda name, index: 0x2C2 if name == 'Strength' else 0x0100081A)
    req = RS.RequirementSpread.__new__(RS.RequirementSpread)
    req.builder = SimpleNamespace(type_keywords=SimpleNamespace(keyword=lambda e: 0x100),
                                  perks=SimpleNamespace(strength_help=lambda: None))
    req.helper_index, req.step, req.strengths, req.skills = 1, 0.25, [3], [(41, 25)]
    entries = req.entries()
    values = [round(struct.unpack('<f', dict(p)[b'EPFD'])[0], 4) for _, _, p in entries]
    assert values[::3] == values[1::3] == [1.25, 1.5, 1.25, 1.5, 1.75] and {d for d, _, _ in entries} == {bytes([134, 3, 2])}
    assert values[2::3] == [1.0833, 1.1667, 1.0833, 1.1667, 1.25]
    assert len(entries[6][1][0]) == 3 * 38 and len(entries[6][1][1]) == 2 * 38 and len(entries[0][1][0]) == 2 * 38
    assert [len(e[1][0]) // 38 for e in entries[:3]] == [2, 5, 3] and [len(e[1][1]) // 38 for e in entries[:3]] == [1, 2, 2]


def test_weapon_handling_lowers_its_holders_strength_bands(monkeypatch):
    """Requirement 3 under Weapon Handling's 2 points: 1 short is Strength 2 without the perk or 0 with it.
    See: docs/fork/fo4_pipeline.md#requirement-spread
    """
    monkeypatch.setattr(RS, 'actor_value_form', lambda *_: 0x2C2)
    req = RS.RequirementSpread.__new__(RS.RequirementSpread)
    req.builder = SimpleNamespace(type_keywords=SimpleNamespace(keyword=lambda e: 0x100),
                                  perks=SimpleNamespace(strength_help=lambda: (0x0B000097, 2.0)))
    req.helper_index, req.step, req.strengths, req.skills = 1, 0.25, [3], []
    owner = req.entries()[0][1][0]
    tests = [struct.unpack_from('<B3xfH2xI', d) for _, d in subrecords(owner)][-4:]
    value, holds = RS.C.FO4.index('GetValue'), RS.C.FO4.index('HasPerk')
    assert tests == [(1, 2.0, value, 0x2C2), (0, 1.0, holds, 0x0B000097), (1, 0.0, value, 0x2C2), (0, 0.0, holds, 0x0B000097)]


def test_scoped_sway_is_fnvs_sum_per_stance_at_skill_0_and_100():
    """FO4's scoped sway 1 - stability (0.5, x1.05 crouched): standing 0.1 and 0.05, walking 0.2 and 0.1, crouched
    0.01, crouched and walking 0.1 and 0.05."""
    entries, found = WS.sway_entries(0x01000819, b'', 0.5), []
    for i, stability in zip(range(0, 8, 2), (0.5, 0.5, 0.525, 0.525)):
        m = struct.unpack('<f', dict(entries[i][2])[b'EPFD'])[0]
        k = struct.unpack('<If', dict(entries[i + 1][2])[b'EPFD'])[1]
        assert entries[i][1] == entries[i + 1][1] and len(entries[i][1][0]) == 2 * 38
        found.append((round(1 - stability * m, 4), round(1 - stability * m * (1 + 100 * k), 4)))
    assert found == [(0.1, 0.05), (0.2, 0.1), (0.01, 0.01), (0.1, 0.05)]


def test_a_creatures_combat_skill_is_every_combat_skill(monkeypatch):
    """Combat Skill 55 on Energy Weapons, Explosives, Melee Weapons, Guns and Unarmed, not the master record of the
    same number; none without one."""
    monkeypatch.setattr(NS, 'creature_combat', lambda: {0x123: 20, 0x01000123: 55})
    monkeypatch.setattr(NS, 'actor_value_form', lambda name, index: 0x01000800 + NS.COMBAT_SKILLS.index(name))
    edit = NS.with_creature_skills(0x01000123, 1)
    prps = dict(subrecords(edit(pack_subrecord('AIDT', bytes(4)))))[b'PRPS']
    assert [struct.unpack_from('<If', prps, i) for i in range(0, len(prps), 8)] == [
        (0x01000800 + i, 55.0) for i in range(5)]
    assert NS.with_creature_skills(0x999, 1) is None


def test_the_level_term_ability_is_written_once_over_the_combat_skills(monkeypatch):
    """One ability of LEVEL_SCRIPT, its Skills the five COMBAT_SKILLS actor values, written on first use only.
    See: docs/fork/fo4_build_next.md#creature-skill
    """
    monkeypatch.setattr(NS, 'actor_value_form', lambda name, index: 0x01000800 + NS.COMBAT_SKILLS.index(name))
    written = []
    effects = SimpleNamespace(made={}, vmad_effect=lambda edid, vmad, *_: written.append(vmad) or 0x0300AAAA,
                              ability=lambda edid, pairs: 0x0300BBBB)
    scripts = SimpleNamespace(effects=effects, helper_index=1, used=[])
    assert NS.level_combat_ability(scripts) == NS.level_combat_ability(scripts) == 0x0300BBBB
    assert len(written) == 1 and scripts.used == [NS.LEVEL_SCRIPT]
    assert all(struct.pack('<I', 0x01000800 + i) in written[0] for i in range(5))


def test_a_sneaker_hides_on_its_fnv_sneak_skill_not_fo4s_agility(monkeypatch):
    """Mod Detection Sneak Skill (57), Add Actor Value Mult on two tabs: + the helper's Sneak, - 5 x Agility; none
    without the helper's Sneak."""
    forms = {'Sneak': 0x0100081B, 'Agility': 0x2C7}
    monkeypatch.setattr(SK, 'actor_value_form', lambda name, index: forms.get(name))
    entries = SK.SneakSkill(1).entries()
    assert [(data, tabs) for data, tabs, _ in entries] == [(bytes([57, 5, 2]), {})] * 2
    assert [struct.unpack('<If', params[1][1]) for *_, params in entries] == [(0x0100081B, 1.0), (0x2C7, -5.0)]
    forms.pop('Sneak')
    assert SK.SneakSkill(1).entries() == []
