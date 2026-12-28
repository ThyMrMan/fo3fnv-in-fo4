"""FNV combat styles as FO4 CSTY records: FNV's per-decision chances inverted onto FO4's multipliers.

See: docs/fork/fo4_pipeline.md#combat-styles
"""

import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.base.master_ledgers import MasterLedgers
from fo4_import.base.ledger import Ledger, LedgerWriter
from fo4_import.spike import combat_styles as CS
from fo4_import.spike import creature_styles as CR
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: The FalloutNV.exe settings the conversion reads, at their defaults.
SETTINGS = {'fBlockScoreNoShieldMult': 0.5, 'fCombatMaxHoldScore': 30.0, 'fAIDodgeDecisionBase': 10.0}

#: An FNV style with DefaultCombatstyle's melee values.
STYLE = {'EditorID': 'CSTest', 'CSTD.AttackChance': '40', 'CSTD.BlockChance': '30', 'CSTD.DodgeChance': '75',
         'CSTD.LeftRightChance': '50', 'CSTD.PowerAttackChance': '25', 'CSTD.RecoilStaggerBonusToAttack': '5.0',
         'CSTD.RecoilStaggerBonusToPowerAttack': '5.0', 'CSTD.FalloutFlags': '449',
         'CSAD.AttackSkillModifierMult': '20.0', 'CSAD.BlockSkillModifierMult': '20.0',
         'CSAD.AttackNotUnderAttackMult': '1.0', 'CSAD.AttackWhileUnderAttackMult': '0.75',
         'CSAD.BlockNotUnderAttackMult': '1.0', 'CSAD.BlockWhileUnderAttackMult': '2.0',
         'CSAD.DodgeWhileUnderAttackMult': '1.0', 'CSAD.DodgeNotUnderAttackMult': '0.75',
         'CSAD.DodgeBackWhileUnderAttackMult': '1.0', 'CSAD.DodgeBackNotUnderAttackMult': '0.7',
         'CSAD.DodgeForwardNotAttackingMult': '0.5', 'CSAD.PowerAttackFatigueModBase': '5.0',
         'CSSD.CoverSearchRadius': '2048.0', 'CSSD.TakeCoverChance': '100.0', 'CSSD.WeaponRestrictions': '0',
         'CSSD.RangedWeaponRangeMultMin': '1.0', 'CSSD.RangedWeaponRangeMultMax': '1.0'}


def _default_body() -> bytes:
    """A short FO4 default style body: 9-float CSME, 3-float CSLR, as 46 and 33 vanilla styles have."""
    floats = lambda n, v: struct.pack(f'<{n}f', *[v] * n)
    return (pack_string_subrecord('EDID', CS.FO4_DEFAULT) + pack_subrecord('CSGD', floats(12, 0.5))
            + pack_subrecord('CSME', floats(9, 1.0)) + pack_subrecord('CSRA', floats(1, 0.75))
            + pack_subrecord('CSCR', floats(11, 0.2)) + pack_subrecord('CSLR', floats(3, 0.5))
            + pack_subrecord('CSCV', floats(1, 0.5)) + pack_subrecord('CSFL', floats(8, 0.5))
            + pack_subrecord('DATA', struct.pack('<I', 1)))


def test_attack_and_block_are_fnvs_shares_of_its_one_roll():
    """Attack 40 + 20 skill mult at skill 50 = 50, block (30 + 10) * 0.5 * 0.25 = 5, hold 45: attack 0.5, so
    Offensive (0.5 - 0.025) / 0.975. Under attack: attack 37.5, block 40, hold 30 of int(107.5): block 40/107."""
    values = CS.converted_values(STYLE, SETTINGS)
    assert values['offensive'] == pytest.approx(0.475 / 0.975)
    assert values['defensive'] == pytest.approx(40 / 107)


def test_a_counter_attacker_takes_its_under_attack_share():
    """FNV's ant worker attacks at 0.1x unless its target attacks (0.9x): Offensive is the under-attack share."""
    worker = {**STYLE, 'CSTD.AttackChance': '85', 'CSAD.AttackNotUnderAttackMult': '0.1',
              'CSAD.AttackWhileUnderAttackMult': '0.9'}
    attack, _ = CS.melee_shares(worker, SETTINGS, True)
    assert CS.converted_values(worker, SETTINGS)['offensive'] == pytest.approx(CS.mult(attack, CS.ATTACK))
    assert CS.converted_values(STYLE, SETTINGS)['offensive'] == pytest.approx(0.475 / 0.975)


def test_dodge_is_the_roll_times_the_chance_a_direction_is_taken():
    """Dodge 75 passes rand() % 100 <= 75 76 times in 100; back wins 49 of the 125 draws (back >= forward,
    back > side), the rest go to the side on a 51-in-100 left/right roll."""
    back, side = CS.dodge_shares(STYLE, SETTINGS, True)
    assert back == pytest.approx(0.76 * 49 / 125) and side == pytest.approx(0.76 * (76 / 125) * 0.51)
    assert CS.converted_values(STYLE, SETTINGS)['dodge'] == pytest.approx(back + side)


def test_defensive_is_capped_at_offensive_for_a_style_that_attacks():
    """A blocker that rarely attacks keeps Defensive at most Offensive; one that never attacks keeps its block."""
    shy = {**STYLE, 'CSTD.AttackChance': '10', 'CSAD.AttackSkillModifierMult': '0.0', 'CSTD.BlockChance': '100'}
    values = CS.converted_values(shy, SETTINGS)
    assert 0.0 < values['defensive'] == pytest.approx(values['offensive'])
    never = {**shy, 'CSTD.AttackChance': '0'}
    assert CS.converted_values(never, SETTINGS)['offensive'] == 0.0
    assert CS.converted_values(never, SETTINGS)['defensive'] > 0.0


def test_ranged_only_never_dodges_and_scores_other_weapons_down():
    """FNV's ranged procedure never dodges; Ranged Only divides a non-gun's score by 10,000, Melee Only a gun's."""
    ranged = CS.converted_values({**STYLE, 'CSSD.WeaponRestrictions': '2'}, SETTINGS)
    assert (ranged['dodge'], ranged['circle'], ranged['fallback']) == (0.0, 0.0, 0.0)
    assert ranged['melee'] == ranged['unarmed'] == CS.RESTRICTED_SCORE and 'ranged' not in ranged
    melee = CS.converted_values({**STYLE, 'CSSD.WeaponRestrictions': '1'}, SETTINGS)
    assert melee['ranged'] == CS.RESTRICTED_SCORE and melee['dodge'] > 0.0


def test_cover_follows_the_search_radius_and_is_off_with_no_cover_chance():
    """Radius 2048 is (2048 - 128) / (4096 - 128); no take-cover chance writes 0, which FO4 reads as no cover."""
    assert CS.converted_values(STYLE, SETTINGS)['cover'] == pytest.approx(1920 / 3968)
    assert CS.converted_values({**STYLE, 'CSSD.TakeCoverChance': '0.0'}, SETTINGS)['cover'] == 0.0
    assert CS.converted_values({**STYLE, 'CSSD.CoverSearchRadius': '32.0'}, SETTINGS)['cover'] == CS.LEAST_COVER


def test_range_mult_inverts_fo4s_three_point_interpolation():
    """FNV's mult 1.0 is FO4's middle (0.5); 1.5 its top; 0.1 its bottom; beyond them clamps."""
    def at(value):
        return CS.converted_values({**STYLE, 'CSSD.RangedWeaponRangeMultMin': value,
                                    'CSSD.RangedWeaponRangeMultMax': value}, SETTINGS)['range']
    assert (at('1.0'), at('1.5'), at('0.1'), at('1000')) == (pytest.approx(0.5), 1.0, 0.0, 1.0)


def test_ignore_threats_turns_off_avoiding_and_evading():
    """Flag 0x10 writes avoid and evade 0; without it they keep FO4's default."""
    assert {'avoid': 0.0, 'evade': 0.0}.items() <= CS.converted_values({**STYLE, 'CSTD.FalloutFlags': '273'},
                                                                       SETTINGS).items()
    assert 'avoid' not in CS.converted_values(STYLE, SETTINGS)


def test_a_style_is_the_default_body_with_full_blocks_and_the_values_set():
    """CSME and CSLR are padded to 10 and 5 floats; each value lands in its field; EDID is the new name."""
    record = CS.pack_style(0x0300ABCD, 'FNV_CSTest', _default_body(), {'offensive': 0.25, 'range': 0.75,
                                                                        'cover': 0.0, 'circle': 0.1})
    subs = dict(subrecords(record[24:]))
    assert subs[b'EDID'] == b'FNV_CSTest\0' and struct.unpack('<I', record[12:16])[0] == 0x0300ABCD
    assert len(subs[b'CSME']) == 40 and len(subs[b'CSLR']) == 20
    assert struct.unpack('<f', subs[b'CSGD'][:4])[0] == 0.25 and struct.unpack('<5f', subs[b'CSLR'])[4] == 0.75
    assert struct.unpack('<f', subs[b'CSCV'])[0] == 0.0 and struct.unpack('<f', subs[b'CSCR'][:4])[0] == pytest.approx(0.1)


def test_a_template_actor_takes_the_style_its_traits_chain_reaches_and_none_through_a_list():
    """A Use Traits chain ending at an NPC gives that NPC's style; one leaving for a leveled list gives no edit."""
    from fo4_import.spike import npcs as N
    npcs = N.Npcs.__new__(N.Npcs)
    named = []
    npcs.builder = SimpleNamespace(combat_styles=SimpleNamespace(edit=lambda traits: named.append(traits) or 'edit'))
    base = {'FormID': '00000B01', 'ZNAM.CombatStyle': '0003BC67'}
    npcs.records = {0xB01: base, 0xB02: {'FormID': '00000B02', 'ACBS.TemplateFlags': '1', 'TPLT.Template': '00000B01'},
                    0xB03: {'FormID': '00000B03', 'ACBS.TemplateFlags': '1', 'TPLT.Template': '00000C00'}}
    npcs.creatures = SimpleNamespace(records={}, combat_style=lambda traits: ('stand-in', traits))
    assert npcs._template_style(npcs.records[0xB02]) == 'edit' and named == [base]
    assert npcs._template_style(npcs.records[0xB03]) is None
    crea = {'FormID': '00000C01', 'ACBS.TemplateFlags': '1', 'TPLT.Template': '00000C02'}
    npcs.creatures.records.update({0xC01: crea, 0xC02: {'FormID': '00000C02'}})
    assert npcs._template_style(crea) == ('stand-in', {'FormID': '00000C02'})


def test_an_actor_without_a_style_gets_fnvs_default_and_each_style_is_written_once():
    """No ZNAM or a style not exported means form 0x3D; ZNAM lands before NAM5."""
    written = []
    styles = CS.CombatStyles.__new__(CS.CombatStyles)
    styles.builder = SimpleNamespace(counts=Counter(), writer=SimpleNamespace(
        derive_formid=lambda site, key, legacy=None: 0x03000000 | int(key, 16),
        add_record=lambda sig, rec: written.append(rec)))
    styles.records = {CS.FNV_DEFAULT: {**STYLE, 'EditorID': 'DefaultCombatstyle'}, 0xBC67: STYLE}
    styles.settings, styles.bodies, styles.default, styles.made = SETTINGS, {1: (CS.FO4_DEFAULT, _default_body())}, 1, {}
    out = styles.edit({})(pack_subrecord('ACBS', b'\0' * 4) + pack_subrecord('NAM5', b'\0\0'))
    assert [t for t, _ in subrecords(out)] == [b'ACBS', b'ZNAM', b'NAM5']
    assert dict(subrecords(out))[b'ZNAM'] == struct.pack('<I', 0x0300003D)
    assert styles.of(0x12345) == styles.of(0) == 0x0300003D and styles.of(0xBC67) == 0x0300BC67
    assert len(written) == 2 and styles.builder.counts['CSTY'] == 2


#: Fallout4.esm style ids of the creature tests: the default, a charging deathclaw's.
DEFAULT_ID, DEATHCLAW_ID = 0x3D, 0x9990E


def test_a_style_a_script_names_is_the_one_actors_get():
    """In any case, written once; a name no style has gives none."""
    written = []
    writer = SimpleNamespace(derive_formid=lambda _site, key, legacy=None: 0x03000000 + int(key, 16),
                             add_record=lambda sig, record: written.append(record))
    styles = CS.CombatStyles.__new__(CS.CombatStyles)
    styles.builder, styles.settings = SimpleNamespace(writer=writer, counts=Counter()), SETTINGS
    styles.records = {0xA1: {**STYLE, 'EditorID': 'FollowersCombatStyleMelee'}}
    styles.bodies, styles.default, styles.made = {1: (CS.FO4_DEFAULT, _default_body())}, 1, {}
    assert styles.named('followerscombatstylemelee') == styles.of(0xA1) == 0x030000A1
    assert styles.named('Missing') is None and len(written) == 1


def _charging_body() -> bytes:
    """The default body renamed csDeathclaw, its DATA flags Charging (0x8)."""
    return b''.join(pack_string_subrecord('EDID', 'csDeathclaw') if t == b'EDID' else pack_subrecord(
        t.decode(), struct.pack('<I', 8) if t == b'DATA' else d) for t, d in subrecords(_default_body()))


def _creatures(monkeypatch, writer, creatures: dict, npcs: list, entries: dict) -> tuple:
    """(CreatureStyles, CSTY records written) over FNV `creatures` and `npcs`, `entries` {folder EditorID: entry}."""
    monkeypatch.setattr(CR, 'export_records', lambda _dir, sig: npcs if sig == 'NPC_' else [])
    styles, written = CS.CombatStyles.__new__(CS.CombatStyles), []
    monkeypatch.setattr(writer, 'add_record', lambda sig, rec: written.append(rec))
    styles.builder = SimpleNamespace(counts=Counter(), writer=writer)
    styles.records = {CS.FNV_DEFAULT: {**STYLE, 'EditorID': 'DefaultCombatstyle'}, 0xA1: STYLE, 0xA2: STYLE}
    styles.settings, styles.made, styles.default = SETTINGS, {}, DEFAULT_ID
    styles.bodies = {DEFAULT_ID: (CS.FO4_DEFAULT, _default_body()), DEATHCLAW_ID: ('csDeathclaw', _charging_body())}
    stand = SimpleNamespace(body=pack_subrecord('ZNAM', struct.pack('<I', DEATHCLAW_ID)))
    return CR.CreatureStyles(SimpleNamespace(builder=SimpleNamespace(combat_styles=styles), records=creatures,
                                             npcs={'claw': stand}, table_entry=lambda r: (entries[r['EditorID']], '')),
                             None), written


def _crea(fid: int, edid: str, style: int) -> dict:
    """An FNV creature naming combat style `style`."""
    return {'FormID': f'{fid:08X}', 'EditorID': edid, 'ZNAM.CombatStyle': f'{style:08X}'}


def test_a_stand_in_creature_starts_from_its_stand_ins_style_and_takes_over_the_id(monkeypatch):
    """A `stats` deathclaw's style keeps csDeathclaw's Charging under FNV's chances, on the FormID its FNV style had;
    the style an NPC shares (A2) keeps its id and the creature's pair gets its own; a `rig` copy of the same stand-in
    keeps the default body."""
    writer = LedgerWriter.__new__(LedgerWriter)
    entry = SimpleNamespace(mode='stats', edid='Claw')
    creatures = {1: _crea(1, 'Claw', 0xA1), 2: _crea(2, 'Shared', 0xA2), 3: _crea(3, 'Rig', 0xA2)}
    entries = {'Claw': entry, 'Shared': entry, 'Rig': SimpleNamespace(mode='rig', edid='Claw')}
    calls = []
    monkeypatch.setattr(writer, 'derive_formid', lambda site, key, legacy=None: calls.append((key, legacy)) or
                        0x03000000 + len(calls), raising=False)
    styles, written = _creatures(monkeypatch, writer, creatures, [_crea(9, 'Npc', 0xA2)], entries)
    for rec in creatures.values():
        styles.edit(rec, entries[rec['EditorID']])
    assert styles.heirs() == {0xA1: DEATHCLAW_ID}
    assert calls == [('000000A1 csDeathclaw', '000000A1'), ('000000A2 csDeathclaw', None), ('000000A2', None)]
    subs = [dict(subrecords(r[24:])) for r in written]
    assert [s[b'DATA'][0] for s in subs] == [8, 8, 1]
    assert subs[0][b'EDID'] == b'FNV_CSTest_csDeathclaw\0' and subs[0][b'CSGD'] == subs[2][b'CSGD']


def test_a_style_a_default_body_creature_needs_is_not_handed_over(monkeypatch):
    """An FNV style a `rig` creature has too stays where it is, so nothing inherits its id."""
    writer = LedgerWriter.__new__(LedgerWriter)
    entries = {'Claw': SimpleNamespace(mode='fnv', edid='Claw'), 'Rig': SimpleNamespace(mode='rig', edid='Claw')}
    styles, _ = _creatures(monkeypatch, writer, {1: _crea(1, 'Claw', 0xA1), 3: _crea(3, 'Rig', 0xA1)}, [], entries)
    assert styles.heirs() == {}


def test_the_ledger_moves_a_handed_over_style_id_to_its_pair():
    """The pair's key takes the id the ledger kept for the FNV style's own key, whose entry goes."""
    ledger = Ledger()
    ledger.put('id', CS.SITE, CS.style_key(0xA1), 0x123456)
    writer = LedgerWriter.__new__(LedgerWriter)
    writer.ledger, writer._derived, writer.own_index = ledger, {}, 3
    writer.master_ledgers, writer.light = MasterLedgers(), False
    pair = CS.style_key(0xA1, 'csDeathclaw')
    assert writer.derive_formid(CS.SITE, pair, legacy=CS.style_key(0xA1)) == 0x03123456
    assert ledger.get('id', CS.SITE, CS.style_key(0xA1)) is None and ledger.get('id', CS.SITE, pair) == 0x123456
