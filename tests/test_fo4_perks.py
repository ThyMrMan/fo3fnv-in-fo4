"""FNV perks as FO4 PERK records: rank chains, entry points, vanilla effects, abilities.

See: docs/fork/fo4_perks.md#records
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import consumable_effects as CE
from fo4_import.spike import perks as P
from fo4_import.spike import say_topics as ST
from fo4_import.spike.type_tests import FORM_KEY as TYPE_KEYWORDS
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


def _perks(**extra) -> P.Perks:
    """A Perks with a stand-in builder writing into a list, no Fallout4.esm read."""
    written = []
    perks = P.Perks.__new__(P.Perks)
    perks.builder = SimpleNamespace(counts=Counter(), writer=SimpleNamespace(add_record=lambda s, r: written.append(r)),
                                    new_id=lambda owner: 0x0B100000 + sum(map(ord, owner)), fnv_id=lambda f: 0x0B000000 | int(str(f), 16 if isinstance(f, str) else 10),
                                    scripts=SimpleNamespace(effects=SimpleNamespace(made={}, effect=lambda *_: None)))
    perks.forms, perks.script_vars, perks.tabs, perks.vanilla, perks.written = {}, {}, {35: 3, 123: 1}, {}, set()
    perks.written_records = written
    for k, v in extra.items():
        setattr(perks, k, v)
    return perks


def _effect(ep: int, rank: int, value: float, tabs: dict = None) -> dict:
    """An FNV export entry-point effect of rank `rank`: Multiply `value`, conditions per tab."""
    out = {'Type': 'EntryPoint', 'Rank': str(rank), 'Priority': '0', 'EntryPoint': str(ep), 'Function': '3',
           'ValueType': '1', 'Value': struct.pack('<f', value).hex()}
    for k, (tab, raws) in enumerate((tabs or {}).items()):
        out[f'Tab[{k}].RunOn'] = str(tab)
        out.update({f'Tab[{k}].Condition[{j}].Raw': raw for j, raw in enumerate(raws)})
    return out


def _rec(effects: list, ranks: int = 1) -> dict:
    """An FNV export PERK with `effects`."""
    rec = {'FormID': '0001ABCD', 'EditorID': 'SwiftLearner', 'DATA.Ranks': str(ranks), 'EffectCount': str(len(effects))}
    for i, e in enumerate(effects):
        rec.update({f'Effect[{i}].{k}': v for k, v in e.items()})
    return rec


def _parts(effects: bytes) -> list:
    """[(tag, data)] of packed perk effects."""
    return subrecords(effects)


def test_run_n_gun_cuts_only_movings_share_of_a_hip_fired_cone():
    """FNV move spread / 2: walking (0.3 + 0.05) / 0.4, running (0.3 + 0.1) / 0.5; moving, at the hip, varying cones."""
    perks = _perks()
    perks.builder.type_keywords = SimpleNamespace(keyword=lambda edid: 0x77)
    made = perks._entry_point(_rec([_effect(54, 0, 2.0)]), 'Effect[0]')
    assert [round(struct.unpack('<f', dict(p)[b'EPFD'])[0], 4) for _, _, p in made] == [0.875, 0.8]
    assert {d for d, _, _ in made} == {bytes([134, 3, 2])}
    assert [(len(t[0]) // 38, len(t[1]) // 38) for _, t, _ in made] == [(3, 1), (3, 1)]


def test_damage_effect_keeps_function_value_and_tabs_on_fo4_entry_point():
    """FNV Calculate Weapon Damage x1.25 becomes FO4 Mod Weapon Attack Damage (35), Multiply 1.25, 3 tabs."""
    perks = _perks()
    parts = _parts(perks._effects(_rec([_effect(0, 0, 1.25)]), 0, 0, 'FNV_X'))
    tags = dict(parts)
    assert tags[b'DATA'] == bytes([35, 3, 3]) and struct.unpack('<f', tags[b'EPFD'])[0] == 1.25
    assert [t for t, _ in parts] == [b'PRKE', b'DATA', b'EPFT', b'EPFB', b'EPFD', b'PRKF']


def test_fnv_damage_effect_also_goes_on_mod_ricochet_damage_for_the_armor_step():
    """FNV's damage perk: Mod Weapon Attack Damage and a copy on 45 (FalloutDamage's factor); others keep one."""
    perks = _perks(after_threshold=True)
    made = perks._entry_point(_rec([_effect(0, 0, 1.25)]), 'Effect[0]')
    assert [d for d, _, _ in made] == [bytes([35, 3, 3]), bytes([P.AFTER_THRESHOLD, 3, 3])]
    assert made[0][1:] == made[1][1:]
    assert perks._entry_point(_rec([_effect(9, 0, 1.1)]), 'Effect[0]')[0] == bytes([22, 3, 1])


def test_earlier_rank_is_off_once_the_next_rank_is_held():
    """Rank 1 of a two-rank perk tests HasPerk(rank 2) == 0 on its owner tab; rank 2 carries no such test."""
    perks = _perks()
    rec = _rec([_effect(9, 0, 1.1), _effect(9, 1, 1.2)], ranks=2)
    first = _parts(perks._effects(rec, 0, 0x0B100099, 'FNV_X'))
    ctda = next(d for t, d in first if t == b'CTDA')
    assert struct.unpack_from('<H', ctda, 8)[0] == C.FO4.index('HasPerk') and struct.unpack_from('<I', ctda, 12)[0] == 0x0B100099
    assert dict(first)[b'PRKC'] == b'\x00'
    second = _parts(perks._effects(rec, 1, 0, 'FNV_X'))
    assert b'CTDA' not in dict(second) and dict(second)[b'EPFD'] == struct.pack('<f', 1.2)


def test_effect_testing_a_tab_fo4_lacks_is_left_out():
    """FNV To Hit Chance with a weapon-tab condition: FO4's Mod VATS Hit Chance has the owner tab only."""
    perks = _perks()
    raw = '00000000000000006d01000000000000000000000000000000000000'
    assert perks._effects(_rec([_effect(8, 0, 1.25, {1: [raw]})]), 0, 0, 'FNV_X') == b''
    assert perks.builder.counts['perk effect left out (tab FO4 lacks)'] == 1


def test_better_healing_also_scales_a_medicine_or_food_items_health_effects():
    """FNV Mod Recovered Health (12) x1.2 with an owner test: Mod Recovered Health (6) and Mod Spell Magnitude (29),
    both Multiply 1.2 under the owner test, the second on the spell tab: (Medicine or food item) and a Health effect.
    See: docs/fork/fo4_combat_feel.md#better-healing
    """
    names = {'FNV_MedicineItem': 0x0B200001, 'FNV_FoodItem': 0x0B200002, 'FNV_HealthEffect': 0x0B200003}
    perks = _perks()
    perks.builder.type_keywords = SimpleNamespace(keyword=names.get)
    owner = (struct.pack('<B3xfH2xI', 0, 1.0, C.FNV.index('GetIsSex'), 0) + bytes(12)).hex()
    (data, tabs, params), (item, item_tabs, item_params) = perks._entry_point(
        _rec([_effect(12, 0, 1.2, {0: [owner]})]), 'Effect[0]')
    assert data == bytes([6, 3, 1]) and item == bytes([29, 3, 3]) and item_params == params
    assert item_tabs[0] == tabs[0] and list(item_tabs) == [0, 1]
    has = C.FO4.index('EPMagic_SpellHasKeyword')
    tests = [struct.unpack_from('<B3xfH2xI', item_tabs[1], i + 6) for i in range(0, len(item_tabs[1]), 38)]
    assert tests == [(C.OR_NEXT, 1.0, has, names['FNV_MedicineItem']), (0, 1.0, has, names['FNV_FoodItem']),
                     (0, 1.0, has, names['FNV_HealthEffect'])]


def test_master_trader_multiplies_fo4s_buy_prices():
    """FO3 Master Trader (17, x0.75): Mod Buy Prices (8), Multiply 0.75."""
    perks = _perks(tabs={8: 2})
    tags = dict(_parts(perks._effects(_rec([_effect(17, 0, 0.75)]), 0, 0, 'FNV_X')))
    assert tags[b'DATA'] == bytes([8, 3, 2]) and struct.unpack('<f', tags[b'EPFD'])[0] == 0.75


def test_a_buy_price_item_condition_is_left_out():
    """FO3's buy price item tab is the vendor in FO4: an effect testing it is left out, not moved onto the vendor."""
    perks = _perks(tabs={8: 2})
    raw = '00000000000000006d01000000000000000000000000000000000000'
    assert perks._effects(_rec([_effect(17, 0, 0.75, {1: [raw]})]), 0, 0, 'FNV_X') == b''
    assert perks.builder.counts['perk effect left out (tab FO4 lacks)'] == 1


def test_weapon_skill_on_the_weapon_tab_is_a_keyword_test():
    """IsWeaponSkillType Guns on Calculate Weapon Damage's weapon tab: HasKeyword(FNV_WeaponSkillGuns) there."""
    keywords = SimpleNamespace(keyword=lambda edid: 0x0B200001 if edid == 'FNV_WeaponSkillGuns' else 0)
    perks = _perks(forms={TYPE_KEYWORDS: keywords})
    raw = (struct.pack('<B3xfH2xI', 0, 1.0, C.FNV.index('IsWeaponSkillType'), C.FNV_AV_NAMES.index('Guns'))
           + bytes(12)).hex()
    ctda = dict(_parts(perks._effects(_rec([_effect(0, 0, 1.25, {1: [raw]})]), 0, 0, 'FNV_X')))[b'CTDA']
    assert struct.unpack_from('<HxxI', ctda, 8) == (C.FO4.index('HasKeyword'), 0x0B200001)


def test_quest_stage_effect_keeps_the_low_byte_of_fnv_stage():
    """Scrounger's stage 0xCD46 is Generic's stage 70 (low byte)."""
    perks = _perks(forms={0x38B2: 0x020038B2})
    rec = _rec([{'Type': 'QuestStage', 'Rank': '0', 'Priority': '0', 'Quest': '000038B2', 'Stage': str(0xCD46)}])
    assert dict(_parts(perks._effects(rec, 0, 0, 'FNV_X')))[b'DATA'] == struct.pack('<IH', 0x020038B2, 70)


def test_unmapped_entry_point_is_counted():
    """FNV Modify Equip Speed (38) has no FO4 counterpart."""
    perks = _perks()
    assert perks._effects(_rec([_effect(38, 0, 1.2)]), 0, 0, 'FNV_X') == b''
    assert perks.builder.counts['perk effect left out (FNV entry point 38)'] == 1


def test_vanilla_effect_blocks_parse_and_repack():
    """effect_blocks reads a vanilla entry-point effect; it repacks with its tab and a fresh EPFB."""
    ctda = pack_subrecord('CTDA', bytes(32))
    body = (pack_subrecord('DATA', bytes(5)) + pack_subrecord('PRKE', bytes([2, 0, 0])) +
            pack_subrecord('DATA', bytes([155, 10, 3])) + pack_subrecord('PRKC', b'\x00') + ctda +
            pack_subrecord('EPFT', b'\x05') + pack_subrecord('EPFB', b'\x02\x00') +
            pack_subrecord('EPFD', struct.pack('<I', 0x5240D)) + pack_subrecord('PRKF', b''))
    (data, tabs, params), = P.effect_blocks(subrecords(body))
    assert data == bytes([155, 10, 3]) and tabs == {0: ctda}
    packed = dict(_parts(P.pack_effect(P.ENTRY_POINT, data, tabs, P._with_entry_id(params, 0))))
    assert packed[b'EPFB'] == b'\x00\x00' and packed[b'EPFD'] == struct.pack('<I', 0x5240D)


def test_rank_ids_keep_fnv_formid_for_the_first_rank():
    """A three-rank perk: FNV's FormID, then two generated ids."""
    perks = _perks()
    ids = perks._rank_ids(_rec([], ranks=3))
    assert ids[0] == 0x0B01ABCD and len(set(ids)) == 3


def _has_perk(perk: int, value: float = 1.0, or_next: bool = False) -> dict:
    """A parsed FNV condition: HasPerk `perk` == `value`."""
    return {'func': 'HasPerk', 'op_flags': C.OR_NEXT if or_next else 0, 'value': value, 'p1': perk, 'p2': 0,
            'run_on': 0, 'ref': 0, 'global': 0}


def test_level_up_offers_playable_perks_by_level_not_traits_or_hidden():
    """Playable perks by level then name; a trait, a hidden and an unplayable perk are left off."""
    perks = _perks()
    perks.records = [{'FormID': '01', 'FULL': 'B', 'DATA.Playable': '1', 'DATA.MinLevel': '4'},
                     {'FormID': '02', 'FULL': 'A', 'DATA.Playable': '1', 'DATA.MinLevel': '4'},
                     {'FormID': '03', 'FULL': 'C', 'DATA.Playable': '1', 'DATA.MinLevel': '2'},
                     {'FormID': '04', 'FULL': 'T', 'DATA.Playable': '1', 'DATA.Trait': '1'},
                     {'FormID': '05', 'FULL': 'H', 'DATA.Playable': '1', 'DATA.Hidden': '1'},
                     {'FormID': '06', 'FULL': 'U', 'DATA.Playable': '0'}]
    perks.ids = {int(r['FormID'], 16): [0x0B000000 | int(r['FormID'], 16)] for r in perks.records}
    assert perks.playable() == [0x0B000003, 0x0B000002, 0x0B000001]


def test_consumable_effect_carries_its_perk_test_and_an_unknown_perk_counts_as_not_held():
    """An effect needing a known perk gets FO4 HasPerk; one needing a perk the build lacks never runs."""
    effects = CE.Effects.__new__(CE.Effects)
    effects.builder = SimpleNamespace(perks=SimpleNamespace(form_map=lambda: {0x1234: 0x0B001234}), counts=Counter())
    ctda = effects._perk_tests([_has_perk(0x1234)])
    assert struct.unpack_from('<HxxI', ctda, 14) == (C.FO4.index('HasPerk'), 0x0B001234)
    assert effects._perk_tests([_has_perk(0x9999)]) is None
    assert effects._perk_tests([_has_perk(0x9999, 0.0)]) == b''


def test_skill_gates_set_each_minigame_gate_by_its_skill_with_the_higher_tier_later():
    """Lockpick and Science each set their FO4 gate (62, 98) to 1, 2, 3 at 50, 75, 100, priority rising with tier."""
    raw = P.gate_effects(1)
    blocks = P.effect_blocks(subrecords(P.pack_subrecord('DATA', bytes(5)) + raw))
    assert [b[0] for b in blocks] == [bytes([ep, P.SET_VALUE, 1]) for ep in (62, 98) for _ in range(3)]
    values = [struct.unpack('<f', dict(b[2])[b'EPFD'])[0] for b in blocks]
    levels = [struct.unpack_from('<f', b[1][0], 10)[0] for b in blocks]
    assert values == [1.0, 2.0, 3.0] * 2 and levels == [50.0, 75.0, 100.0] * 2
    priorities = [p[2] for t, p in subrecords(raw) if t == b'PRKE']
    assert priorities == [1, 2, 3] * 2


def _ability_perks(flags: int) -> P.Perks:
    """Perks knowing one FNV ability (Health +10 by effect `E`, magic effect flags `flags`) and FO4's AbFortifyHealth."""
    spell = {'FormID': '00000AB0', 'EditorID': 'Heal', 'EffectCount': '1', 'Effect[0].EFID': 'E',
             'Effect[0].ActorValue': str(C.FNV_AV_NAMES.index('Health')), 'Effect[0].Magnitude': '10'}
    copies, template = [], {b'ETYP': bytes(4), b'SPIT': bytes(36)}
    effects = SimpleNamespace(copy=lambda template, *rest: copies.append(template) or 0x77,
                              actor_value=lambda edid, av: C.FNV_AV_NAMES.index('Health') if edid == 'E' else av,
                              paralyzes=lambda edid: edid == 'Paralysis')
    perks = _perks(vanilla={P.SPELL_TEMPLATE: (1, template)}, spells={0xAB0: spell}, fnv_effects={'E': {'DATA.Flags': str(flags)}}, pending=set(),
                   effects=effects, helper_index=0xFE, constants={(0x2D4, False, True): 0x55})
    perks.copies = copies
    return perks


def test_an_ability_effect_keeps_fnvs_recover_kind():
    """Recover: vanilla's fortify; no Recover (heal per second): the restore copy."""
    assert _ability_perks(P.RECOVER).constant_target(_ability_perks(0).spells[0xAB0], 'Effect[0]') == 0x55
    healing = _ability_perks(0)
    assert healing.constant_target(healing.spells[0xAB0], 'Effect[0]') == 0x77 and healing.copies == [P.RESTORE]


def test_an_ability_effect_whose_item_names_no_actor_value_has_its_effects():
    """The Enclave helmets' Charisma: blank (-1) on the item, on the effect itself."""
    perks = _ability_perks(P.RECOVER)
    blank = {**perks.spells[0xAB0], 'Effect[0].ActorValue': '-1'}
    assert perks.constant_target(blank, 'Effect[0]') == 0x55


def test_an_actors_effect_a_script_casts_is_not_written_again():
    """SporeCarrierRegen, on the carriers' list, is cast when one is first hit: the cast spell is the record, and one
    written here is what a script then names."""
    perks = _ability_perks(P.RECOVER)
    perks.builder.scripts.effects.made['heal'] = 0x0B000AB0
    assert perks._ability(0xAB0, b'', '') == 0x0B000AB0 and not perks.written_records
    perks.builder.scripts.effects.made.clear()
    assert perks._ability(0xAB0, b'', '') == perks._ability(0xAB0, b'', '') == 0x0B000AB0
    assert len(perks.written_records) == 1 and perks.builder.scripts.effects.made == {'heal': 0x0B000AB0}


def test_an_ability_runs_its_script_effect_beside_its_values():
    """Solar Powered: Strength, and a script that heals in sunlight as a constant effect on its holder."""
    perks, asked = _ability_perks(P.RECOVER), []
    perks.spells[0xAB0].update({'EffectCount': '2', 'Effect[1].EFID': 'SolarPoweredRegen', 'Effect[1].Magnitude': '0'})
    perks.builder.scripts.effects.effect = lambda *use: asked.append(use) or (0x99 if use[0] != 'E' else None)
    perks._ability(0xAB0, b'', '')
    body = subrecords(perks.written_records[0][24:])
    assert [struct.unpack('<I', d)[0] for tag, d in body if tag == b'EFID'] == [0x55, 0x99]
    assert asked[1] == ('SolarPoweredRegen', CE.CONSTANT, CE.DELIVERY['Self'])


def test_bloody_mess_raises_the_engines_own_value():
    """FO4's BloodyMess has no record in Fallout4.esm, only the exe's number, as vanilla's PerksQuest names it."""
    perks = _ability_perks(P.RECOVER)
    perks.constants = {}
    perks.effects.actor_value = lambda edid, av: av
    mess = {**perks.spells[0xAB0], 'Effect[0].ActorValue': str(C.FNV_AV_NAMES.index('Bloody Mess'))}
    assert perks.constant_target(mess, 'Effect[0]') == 0x77 and actor_value_form('BloodyMess', 1) == 0x2ED


def test_an_actor_ability_is_named_now_and_written_with_the_perks():
    """ability() gives the FNV FormID and queues the spell; unknown is counted."""
    perks = _ability_perks(P.RECOVER)
    assert perks.ability(0xAB0) == 0x0B000AB0 and perks.pending == {0xAB0}
    assert perks.ability(0xAB1) is None and perks.builder.counts['actor ability left out'] == 1


def test_a_stealth_boy_ability_cloaks_with_vanillas_constant_chameleon():
    """StealthBoyInvis (FNV Chameleon) is AssaultronStealthEFFECT; a script's Spell property finds an ability by
    EditorID in any case, and only an ability."""
    cloak = {'FormID': '00000AB2', 'EditorID': 'StealthBoyInvisibilitySpell', 'SPIT.Type': '4', 'EffectCount': '1',
             'Effect[0].EFID': 'StealthBoyInvis', 'Effect[0].ActorValue': '49', 'Effect[0].Magnitude': '95'}
    perks = _ability_perks(P.RECOVER)
    perks.vanilla = {'AssaultronStealthEFFECT': (0x1CFB16, {})}
    perks.spells[0xAB2] = cloak
    perks.abilities = {'stealthboyinvisibilityspell': cloak}
    assert perks.constant_target(cloak, 'Effect[0]') == 0x1CFB16
    assert perks.named_ability('STEALTHBOYINVISIBILITYSPELL') == 0x0B000AB2 and 0xAB2 in perks.pending
    assert perks.named_ability('Heal') is None
    pair = perks.constant_effect(cloak, 'Effect[0]')[0]
    assert struct.unpack_from('<f', dict(subrecords(pair))[b'EFIT'])[0] == CE.FULL_CLOAK


def test_a_cloak_at_any_magnitude_hides_fully_and_other_effects_keep_theirs():
    """A cloak above 0 is FO4's full cloak; Turbo keeps its flag value, others FNV's."""
    assert [CE.fo4_magnitude(CE.CLOAK, m) for m in (5.0, 75.0, 0.0)] == [100.0, 100.0, 0.0]
    assert CE.fo4_magnitude('TurboEffect', 1.0) == 0.3 and CE.fo4_magnitude('RestoreHealth', 7.0) == 7.0


def test_a_script_effect_ability_is_script_effects():
    """An ability no effect of which converts is ScriptEffects' when it makes one (the glowing one's glow)."""
    glow = {'FormID': '00000AB3', 'EditorID': 'GlowingOneGlowSpell', 'SPIT.Type': '4', 'EffectCount': '1',
            'Effect[0].EFID': 'GlowingOneGlowEffect', 'Effect[0].ActorValue': '-1'}
    perks = _ability_perks(P.RECOVER)
    perks.spells[0xAB3] = glow
    made = {'GlowingOneGlowSpell': 0x0B000AB3}
    perks.builder.scripts = SimpleNamespace(effects=SimpleNamespace(spell=made.get))
    assert perks.ability(0xAB3) == 0x0B000AB3 and perks.builder.counts['actor ability (script effect)'] == 1


def test_an_actors_own_spells_never_paralyze_it():
    """Ranger Stella lists Paralyzing Palm: left out, though the spell itself converts for a script.
    See: docs/fork/fo4_pipeline.md#paralysis
    """
    perks = _ability_perks(P.RECOVER)
    perks.spells[0xAB4] = {'FormID': '00000AB4', 'EditorID': 'PerkParalyzingPalm', 'SPIT.Type': '0', 'EffectCount': '1',
                           'Effect[0].EFID': 'Paralysis', 'Effect[0].ActorValue': '-1'}
    perks.builder.scripts = SimpleNamespace(effects=SimpleNamespace(spell=lambda edid: 0x0B000AB4))
    assert perks.ability(0xAB4) is None and perks.builder.counts['actor ability left out'] == 1


def test_radiation_level_is_fo4s_rads_value():
    """GetRadiationLevel > 0 is GetValue Rads > 0."""
    cond = C.parse('4000000000000000F701000000000000000000000000000000000000')
    form_map = {('av', C.AS_VALUE['GetRadiationLevel']): 0x2E1}
    assert ST._fo4_condition(cond, form_map, {}) == (C.FO4.index('GetValue'), 0x2E1, 0, '', '')


def test_base_actor_value_is_fo4s_base_value():
    """GetBaseActorValue (FNV 277) is FO4's GetBaseValue of the converted actor value."""
    cond = C.parse(struct.pack('<B3xfIIIII', 0x60, 50.0, C.FNV.index('GetBaseActorValue'), 5, 0, 0, 0).hex())
    assert ST._fo4_condition(cond, {('av', 5): 0x2C5}, {}) == (C.FO4.index('GetBaseValue'), 0x2C5, 0, '', '')
