"""FNV stat entries that test a weapon: DT bonuses against weapon skills, attack speed, Run 'n Gun's spread.

See: docs/fork/fo4_pipeline.md#dt-bonuses
See: docs/fork/fo4_perks.md#attack-speed
"""

import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.base.writer import pack_fo4_record
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import perks as PK
from fo4_import.spike import unarmed_moves as U
from fo4_import.spike import weapon_stats as W
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

SKILL_TEST, IN_LIST, GET_IS_ID, ANIM_TEST = 109, 372, 72, 108
MELEE, UNARMED, EXPLOSIVES = 38, 45, 35


def _raw(func: int, param: int, or_next: bool = False, value: float = 1.0) -> str:
    """A raw FNV condition: `func`(`param`) == `value`."""
    return struct.pack('<B3xfIIIII', int(or_next), value, func, param, 0, 0, 0).hex()


def _effect(ep: int, function: int, value: float, tabs: dict) -> dict:
    """An FNV perk effect of entry point `ep` with condition `tabs` {tab: [raw]}."""
    rec = {'Effect[0].EntryPoint': str(ep), 'Effect[0].Function': str(function), 'Effect[0].ValueType': '1',
           'Effect[0].Value': struct.pack('<f', value).hex()}
    for k, (tab, raws) in enumerate(tabs.items()):
        rec[f'Effect[0].Tab[{k}].RunOn'] = str(tab)
        rec.update({f'Effect[0].Tab[{k}].Condition[{j}].Raw': raw for j, raw in enumerate(raws)})
    return rec


def _perks(written: list) -> PK.Perks:
    """A Perks whose effects are copies numbered by actor value and whose records land in `written`."""
    perks = PK.Perks.__new__(PK.Perks)
    perks.constants, perks.script_vars, perks.helper_index, perks.tabs = {}, {}, 1, {134: 2}
    perks.forms = {'type keywords': SimpleNamespace(keyword=lambda edid: 0x0B200000)}
    perks.vanilla = {PK.SPELL_TEMPLATE: (0, {b'ETYP': bytes(4), b'SPIT': bytes(36)})}
    perks.effects = SimpleNamespace(copy=lambda template, name, *rest: actor_value_form(name, 1) | 0x0B000000)
    perks.builder = SimpleNamespace(counts=Counter(), new_id=lambda name, **kw: 0x0B000100,
                                    items=SimpleNamespace(item={0x16B00E: 0x0B00B00E}.get),
                                    writer=SimpleNamespace(add_record=lambda sig, data: written.append(data)))
    return perks


def _subs(record: bytes, tag: bytes) -> list:
    """The `tag` subrecords of a written record."""
    return [data for t, data in subrecords(record[24:]) if t == tag]


def test_stonewall_is_a_dt_value_per_weapon_skill():
    """Entry 56 +5 against melee or unarmed weapons: two effects, DTMeleeWeapons and DTUnarmed at 5."""
    written = []
    rec = _effect(56, 2, 5.0, {2: [_raw(SKILL_TEST, MELEE, True), _raw(SKILL_TEST, UNARMED, True)]})
    assert _perks(written)._stat_ability(rec, 'Effect[0]', b'', 'FNV_Stonewall 0')
    assert [struct.unpack('<I', d)[0] & 0xFFFF for d in _subs(written[0], b'EFID')] == [0x841, 0x842]
    assert [struct.unpack_from('<f', d)[0] for d in _subs(written[0], b'EFIT')] == [5.0, 5.0]
    assert not _subs(written[0], b'CTDA')


def test_a_dt_effect_testing_anything_else_is_left_out():
    """A weapon tab of an actor value that is no skill, or of anything but a skill, stays left out."""
    for raw in (_raw(SKILL_TEST, 2), _raw(GET_IS_ID, 0x123)):
        perks = _perks([])
        assert perks._stat_ability(_effect(56, 2, 2.0, {2: [raw]}), 'Effect[0]', b'', 'x 0') is None
        assert perks.builder.counts['perk effect left out (stat entry: another tab or condition)'] == 1


def test_attack_speed_adds_to_weapon_speed_while_the_weapon_passes():
    """Entry 43 x1.3 on a weapon list: WeaponSpeedMult +0.3 under IsWeaponInList; a skill: WornHasKeyword."""
    written = []
    perks = _perks(written)
    perks.forms[0x16B00E] = 0x0B00B00E
    assert perks._stat_ability(_effect(43, 3, 1.3, {1: [_raw(IN_LIST, 0x16B00E)]}), 'Effect[0]', b'', 'x 0')
    assert perks._stat_ability(_effect(43, 3, 1.3, {1: [_raw(SKILL_TEST, MELEE)]}), 'Effect[0]', b'', 'y 0')
    assert struct.unpack('<I', _subs(written[0], b'EFID')[0])[0] & 0xFFF == 0x312
    assert abs(struct.unpack_from('<f', _subs(written[0], b'EFIT')[0])[0] - 0.3) < 1e-6
    funcs = [struct.unpack_from('<HxxI', _subs(r, b'CTDA')[0], 8) for r in written]
    assert funcs == [(C.FO4.index('IsWeaponInList'), 0x0B00B00E), (C.FO4.index('WornHasKeyword'), 0x0B200000)]


def test_attack_speed_asks_its_holder_two_lists_and_a_skill():
    """YUP's Old Vaquero, (list OR list) AND skill, keeps its grouping on the holder."""
    written, lists = [], (0x15D2BD, 0x138561)
    perks = _perks(written)
    perks.forms.update({fid: fid | 0x0B000000 for fid in lists})
    tests = [_raw(IN_LIST, lists[0], True), _raw(IN_LIST, lists[1]), _raw(SKILL_TEST, MELEE)]
    assert perks._stat_ability(_effect(43, 3, 1.3, {1: tests}), 'Effect[0]', b'', 'x 0')
    made = [struct.unpack_from('<B7xH', d) for d in _subs(written[0], b'CTDA')]
    listed = C.FO4.index('IsWeaponInList')
    assert made == [(1, listed), (0, listed), (0, C.FO4.index('WornHasKeyword'))]


def test_a_dt_bonus_against_an_attacker_is_an_entry_of_its_own():
    """Entry 56 testing the attacker (YUP's Fight the Power): FO4's 118, the attacker on tab 1, its weapon on 2.
    See: docs/fork/fo4_pipeline.md#dt-attacker
    """
    perks = _perks([])
    perks.forms[0x123], perks.tabs = 0x0B000123, {118: 3}
    rec = {'EffectCount': '1', 'Effect[0].Type': 'EntryPoint',
           **_effect(56, 2, 2.0, {1: [_raw(C.FNV.index('GetEquipped'), 0x123)], 2: [_raw(SKILL_TEST, MELEE)]})}
    made = dict.fromkeys(tag for tag, _ in subrecords(perks._effects(rec, 0, 0, 'FNV_Fight')))
    data, tabs, _ = perks._entry_point(rec, 'Effect[0]')
    tests = {tab: struct.unpack_from('<H', dict(subrecords(raw))[b'CTDA'], 8)[0] for tab, raw in tabs.items()}
    assert b'PRKE' in made and data == bytes([118, 2, 3])
    assert tests == {1: C.FO4.index('GetEquipped'), 2: C.FO4.index('HasKeyword')}


def test_enemy_critical_chance_tests_the_attacker():
    """Entry 36 on the target tab: FO4 17 has the three tabs of the engine."""
    data, tabs, _ = _perks([])._entry_point(_effect(36, 3, 0.5, {2: [_raw(C.FNV.index('GetIsCreature'), 0)]}), 'Effect[0]')
    assert data == bytes([17, 3, 3]) and list(tabs) == [2]


@pytest.mark.parametrize('ep, value, first, step', [(37, 0x2D3, 0.15, 0.025), (38, 0x849, 0.15, 0.025)])
def test_a_reload_or_draw_perk_grows_with_agility(ep, value, first, step):
    """x1.25 on a speed of 0.6 at Agility 1 and 0.1 a point: 0.15, then 0.025 at Agility 2 to 10, all under the
    weapon's GetIsID, which its holder is asked as GetEquipped.
    See: docs/fork/fo4_combat_feel.md#agility-speeds
    """
    written = []
    perks = _perks(written)
    perks.agility, perks.forms, perks.constants = (0.6, 0.1), {0x123: 0x0B000123}, {(0x2D3, False, True): 0x2D3}
    assert perks._stat_ability(_effect(ep, 3, 1.25, {1: [_raw(GET_IS_ID, 0x123)]}), 'Effect[0]', b'', 'x 0')
    assert {struct.unpack('<I', d)[0] & 0xFFF for d in _subs(written[0], b'EFID')} == {value}
    adds = [round(struct.unpack_from('<f', d)[0], 4) for d in _subs(written[0], b'EFIT')]
    tests = [struct.unpack_from('<B3xfHxxI', d) for d in _subs(written[0], b'CTDA')]
    held = (0, 1.0, C.FO4.index('GetEquipped'), 0x0B000123)
    steps = [(0x60, float(n), C.FO4.index('GetValue'), actor_value_form('Agility', 1)) for n in range(2, 11)]
    assert adds == [first] + [step] * 9 and tests == [held] + [test for n in steps for test in (held, n)]


def test_a_companions_attack_speed_brings_its_own_base():
    """A companion has no base ability: its perk's value is the whole 1.3."""
    written = []
    _perks(written)._stat_ability(_effect(43, 3, 1.3, {}), 'Effect[0]', b'', 'x 0', True)
    assert abs(struct.unpack_from('<f', _subs(written[0], b'EFIT')[0])[0] - 1.3) < 1e-6


def test_a_vats_bonus_asks_for_the_weapon_its_owner_holds():
    """Entry 8 x0.8 under a weapon skill (Fast Shot): FO4's entry has the owner's tab alone, so WornHasKeyword there.
    See: docs/fork/fo4_perks.md#owner-only
    """
    rec = _effect(8, 3, 0.8, {0: [_raw(GET_IS_ID, 7)], 1: [_raw(SKILL_TEST, MELEE, True), _raw(SKILL_TEST, EXPLOSIVES)]})
    data, tabs, _ = _perks([])._entry_point(rec, 'Effect[0]')
    tests = [struct.unpack_from('<B3xfH', d) for _, d in subrecords(tabs[0])]
    worn = C.FO4.index('WornHasKeyword')
    assert (data[0], list(tabs)) == (123, [0]) and [(op, f) for op, _, f in tests] == [
        (0, C.FO4.index('GetIsID')), (1, worn), (0, worn)]


@pytest.mark.parametrize('ep, tab, raw, kept', [
    (59, 1, _raw(IN_LIST, 0x700), True), (59, 0, _raw(ANIM_TEST, 0, value=9.0), True), (59, 1, _raw(GET_IS_ID, 0x801), False),
    (59, 1, _raw(SKILL_TEST, MELEE), False), (72, 1, _raw(SKILL_TEST, EXPLOSIVES), True), (72, 1, _raw(GET_IS_ID, 0x803), False)])
def test_a_throws_weapon_test_goes_when_most_throws_pass_it(monkeypatch, ep, tab, raw, kept):
    """Loose Cannon's list of two of the three thrown weapons, Heave, Ho!'s thrown type and Splash Damage's Explosives
    cover FO4's whole entry; a test of one weapon or of a launcher's skill does not.
    See: docs/fork/fo4_perks.md#owner-only
    """
    kinds = {0x801: (10, EXPLOSIVES), 0x802: (13, 41), 0x803: (9, EXPLOSIVES), 0x804: (10, EXPLOSIVES)}
    weapons = [(SimpleNamespace(form_id=fid, body=pack_subrecord('DNAM', struct.pack('<I100xi', *kind))), ())
               for fid, kind in kinds.items()]
    monkeypatch.setattr(W, 'source_walk', lambda *_: iter(weapons))
    monkeypatch.setattr(W, 'export_records', lambda *_: [{'FormID': '00000700', 'LNAM[0]': '00000801', 'LNAM[1]': '00000802'}])
    perks = _perks([])
    perks.builder.export_dir = None
    made = perks._entry_point(_effect(ep, 3, 0.75, {tab: [raw]}), 'Effect[0]')
    assert made[1] == {0: b''} if kept else made is None


def test_long_haul_sets_fast_travel_over_encumbered():
    """Entry 51 Set Value 1: FastTravelOverEncumbered 1; a set on another stat is left out."""
    written = []
    perks = _perks(written)
    assert perks._stat_ability(_effect(51, 1, 1.0, {}), 'Effect[0]', b'', 'x 0')
    assert struct.unpack_from('<f', _subs(written[0], b'EFIT')[0])[0] == 1.0
    assert perks._stat_ability(_effect(56, 1, 1.0, {}), 'Effect[0]', b'', 'x 0') is None


def test_enhanced_sensors_sets_the_vats_sees_cloaked_value():
    """Entry 69 Set Value 1 (Enhanced Sensors): the helper's VatsSeesCloaked 1, which F3NV's V.A.T.S. rule reads.
    See: docs/reference/fallout_vats.md#vats-ours
    """
    written = []
    assert _perks(written)._stat_ability(_effect(69, 1, 1.0, {}), 'Effect[0]', b'', 'x 0')
    assert struct.unpack('<I', _subs(written[0], b'EFID')[0])[0] & 0xFFFF == 0x846
    assert struct.unpack_from('<f', _subs(written[0], b'EFIT')[0])[0] == 1.0


def test_the_khan_trick_staggers_on_a_sideways_unarmed_power_attack():
    """Entries 65 and 66: FO4's stagger spell on right and left unarmed power attacks."""
    moving, attacking = C.FO4.index('GetMovementDirection'), C.FO4.index('IsPowerAttacking')
    for ep, direction in ((65, 2.0), (66, 4.0)):
        data, tabs, params = _perks([])._entry_point(_effect(ep, 1, 1.0, {}), 'Effect[0]')
        assert (data[0], dict(params)[b'EPFD']) == (51, struct.pack('<I', U.STAGGER))
        funcs = [(tabs[0][6 + i * 38], struct.unpack_from('<fHxx', tabs[0], 10 + i * 38)) for i in range(2)]
        assert funcs == [(0, (1.0, attacking)), (0, (direction, moving))]
        assert struct.unpack_from('<I', tabs[1], 6 + 12)[0] == U.UNARMED_KEYWORD and len(tabs[1]) == 38


def test_the_ranger_takedown_fells_for_two_seconds():
    """Entry 62: a spell of FO4's paralysis for 2 seconds, shaped as its stagger spell."""
    written = []
    perks = _perks(written)
    spell = pack_fo4_record('SPEL', U.STAGGER, 0, pack_subrecord('ETYP', bytes(4)) + pack_subrecord('SPIT', bytes(36)))
    perks.builder.fo4 = pack_fo4_record('TES4', 0, 0, b'') + struct.pack('<4sI4sI8x', b'GRUP', 24 + len(spell), b'SPEL', 0) + spell
    perks._entry_point(_effect(62, 1, 1.0, {}), 'Effect[0]')
    assert struct.unpack('<I', _subs(written[0], b'EFID')[0])[0] == U.PARALYZE
    assert struct.unpack_from('<fII', _subs(written[0], b'EFIT')[0]) == (0.0, 0, 2)


def test_the_owner_tabs_last_condition_ands_with_the_weapons():
    """The owner's last OR flag is cleared; the weapon's conditions follow."""
    joined = list(W._joined({'a': _raw(GET_IS_ID, 1, True)}, {'b': _raw(SKILL_TEST, MELEE)}).values())
    assert joined == [_raw(GET_IS_ID, 1), _raw(SKILL_TEST, MELEE)]


def test_the_bonuses_pair_each_skill_keyword_with_its_value():
    """SetBonuses' arrays are parallel: FNV's five weapon skills, Unarmed by FO4's own keyword and last, and their
    helper actor values."""
    edids = []
    builder = SimpleNamespace(type_keywords=SimpleNamespace(keyword=lambda edid: edids.append(edid) or len(edids)))
    values = W.bonus_values(builder, 1)
    assert values['BonusWeapons'][1] == [1, 2, 3, 4, U.UNARMED_KEYWORD] and len(values['BonusThresholds'][1]) == 5
    assert values['BonusThresholds'][1][edids.index('FNV_WeaponSkillExplosives')] == actor_value_form('DTExplosives', 1)
