"""FO3/FNV perk entry points D39 brought over: Activate, Add Leveled List On Death, Buy Price, skill points, carry weight.

See: docs/fork/fo4_perks.md#activate
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import perks as P
from fo4_import.spike.script import PERK, prefix
from fo4_import.spike.consumable_effects import CONSTANT, FIRE_AND_FORGET
from script_convert import pipeline
from script_convert.cross_ref import CrossRefGraph
from script_convert.perk_fragments import perk_fragments_psc, perk_script_name
from script_convert.target import FALLOUT4, TARGET_ENV
from record_convert.base.plugin_reader import subrecords

#: FNV IsSneaking == 1 (owner tab) and GetDead == 1 (target tab), as Cannibal's.
SNEAKING = '000000000000803f6d01000000000000000000000000000000000000'
DEAD = '000000000000803f2e00000000000000000000000000000000000000'
#: Cannibal's FNV result script, cut short.
CANNIBAL = 'StartCannibal Player\r\nPlayer.RestoreAv Health 25\r\nRewardKarma -1'
#: Cannibal's FNV FormID, and the name of its converted activate script.
CANNIBAL_ID = '00094EBC'


def _perks(scripts_dir=None) -> P.Perks:
    """A Perks over a stand-in builder: FO4 entries 8 and 14 with Fallout4.esm's 2 tabs, one leveled list converted."""
    written = []
    perks = P.Perks.__new__(P.Perks)
    perks.builder = SimpleNamespace(
        counts=Counter(), writer=SimpleNamespace(add_record=lambda s, r: written.append(r)),
        new_id=lambda owner: 0x0B100000 + sum(map(ord, owner)), fnv_id=lambda f: 0x0B000000 | int(str(f), 16),
        items=SimpleNamespace(item=lambda f: 0x0B000000 | f if f == 0x6CAC2 else None),
        scripts=SimpleNamespace(dir=scripts_dir, used=[], properties=lambda name: {}))
    perks.forms, perks.script_vars, perks.written, perks.activations = {}, {}, set(), []
    perks.tabs, perks.written_records = {14: 2, 8: 2}, written
    perks.vanilla = {P.SPELL_TEMPLATE: (0, {b'ETYP': bytes(4), b'SPIT': bytes(36)})}
    perks.raising = {'SkillPointsBonus': 0x0B300001, 'CarryWeight': 0x2DC}.get
    return perks


def _rec(effect: dict) -> dict:
    """An FNV export PERK (Cannibal's FormID) with one entry-point effect."""
    rec = {'FormID': CANNIBAL_ID, 'EditorID': 'Cannibal', 'DATA.Ranks': '1', 'EffectCount': '1'}
    rec.update({f'Effect[0].{k}': v for k, v in effect.items()})
    return rec


def _activate() -> dict:
    """Cannibal's FNV Activate effect: Add Activate Choice "Devour", owner and target tabs."""
    return {'Type': 'EntryPoint', 'Rank': '0', 'Priority': '0', 'EntryPoint': '27', 'Function': '9',
            'ValueType': '4', 'ButtonLabel': 'Devour', 'ScriptFlags': '0', 'ScriptText': CANNIBAL,
            'Tab[0].RunOn': '0', 'Tab[0].Condition[0].Raw': SNEAKING, 'Tab[1].RunOn': '1',
            'Tab[1].Condition[0].Raw': DEAD}


def _float_effect(ep: int, function: int, value: float) -> dict:
    """An FNV entry-point effect with one float value."""
    return {'Type': 'EntryPoint', 'Rank': '0', 'Priority': '0', 'EntryPoint': str(ep), 'Function': str(function),
            'ValueType': '1', 'Value': struct.pack('<f', value).hex()}


def test_activate_is_fo4s_activate_choice_as_vanilla_cannibal(tmp_path):
    """FNV 27: FO4 entry 14, function 9, 2 tabs, EPFT 4, EPFB, label and flags (Cannibal01's shape); the perk's
    VMAD binds entry 0 to Fragment_Entry_00 of its PK_ script."""
    name = f'{prefix(PERK)}{CANNIBAL_ID}'
    (tmp_path / f'{name}.psc').write_text('')
    perks, rec = _perks(tmp_path), _rec(_activate())
    parts = subrecords(perks._effects(rec, 0, 0, 'FNV_Cannibal'))
    assert dict(parts)[b'DATA'] == bytes([14, 9, 2])
    assert [t for t, _ in parts] == [b'PRKE', b'DATA', b'PRKC', b'CTDA', b'PRKC', b'CTDA', b'EPFT', b'EPFB', b'EPF2',
                                     b'EPF3', b'PRKF']
    assert dict(parts)[b'EPF2'] == b'Devour\0' and dict(parts)[b'EPF3'] == b'\0\0'
    vmad = perks._vmad(rec)
    assert vmad[:4] == b'VMAD' and perks.builder.scripts.used == [name]
    fragment = struct.pack('<HIB', 1, 0, 1) + pipeline.pack_wstring(name) + pipeline.pack_wstring('Fragment_Entry_00')
    assert vmad.endswith(fragment)


def test_activate_without_its_converted_script_is_left_out(tmp_path):
    """No PK_ script from the script stage: the choice is left out, counted."""
    perks = _perks(tmp_path)
    assert perks._effects(_rec(_activate()), 0, 0, 'FNV_Cannibal') == b'' and perks._vmad({}) == b''
    assert perks.builder.counts['perk effect left out (activate: no converted script)'] == 1


def test_leveled_list_on_death_is_fo4_entry_9_on_the_victims_tab():
    """Contract Killer: FNV 21 Add Leveled List (8) becomes FO4 entry 9 with FO4's list; its victim tab stays, as
    Fallout4.exe gives entry 9 two tabs; an unconverted list is left out."""
    effect = {'Type': 'EntryPoint', 'Rank': '0', 'Priority': '0', 'EntryPoint': '21', 'Function': '8',
              'ValueType': '3', 'Value': struct.pack('<I', 0x6CAC2).hex(), 'Tab[0].RunOn': '1',
              'Tab[0].Condition[0].Raw': DEAD}
    perks = _perks()
    parts = dict(subrecords(perks._effects(_rec(effect), 0, 0, 'FNV_ContractKiller')))
    assert parts[b'DATA'] == bytes([9, 8, 2]) and parts[b'PRKC'] == b'\x01'
    assert parts[b'EPFT'] == b'\x03' and parts[b'EPFD'] == struct.pack('<I', 0x0B06CAC2)
    effect['Value'] = struct.pack('<I', 0x123).hex()
    assert perks._effects(_rec(effect), 0, 0, 'FNV_ContractKiller') == b''
    assert perks.builder.counts['perk effect left out (leveled list not converted)'] == 1


def test_buy_price_is_fo4s_mod_buy_prices():
    """Master Trader: FNV 17 Multiply 0.75 becomes FO4 Mod Buy Prices (8)."""
    parts = dict(subrecords(_perks()._effects(_rec(_float_effect(17, 3, 0.75)), 0, 0, 'FNV_MasterTrader')))
    assert parts[b'DATA'] == bytes([8, 3, 2]) and parts[b'EPFD'] == struct.pack('<f', 0.75)


def test_gained_skill_points_and_carry_weight_add_to_an_actor_value():
    """Educated (10, Add 2) raises SkillPointsBonus, which the level-up adds; Hoarder (22, Add 25) CarryWeight, as
    vanilla Strong Back's ability; a Multiply on either is left out."""
    for ep, value, effect_form in ((10, 2.0, 0x0B300001), (22, 25.0, 0x2DC)):
        perks = _perks()
        parts = dict(subrecords(perks._effects(_rec(_float_effect(ep, 2, value)), 0, 0, 'FNV_X')))
        assert parts[b'PRKE'][0] == P.ABILITY
        spell = dict(subrecords(perks.written_records[-1][24:]))
        assert struct.unpack_from('<f', spell[b'EFIT'])[0] == value
        assert struct.unpack('<I', spell[b'EFID'])[0] == effect_form
        assert perks._effects(_rec(_float_effect(ep, 3, value)), 0, 0, 'FNV_X') == b''


def test_activate_script_runs_fnvs_result_script_on_the_activated_reference(monkeypatch):
    """The PK_ script extends Perk; Fragment_Entry_00(akTargetRef, akActor) converts Cannibal's script with the
    activated corpse as its subject, as vanilla PRKF_Cannibal_0004B259."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    psc = perk_fragments_psc(_rec(_activate()), CrossRefGraph())
    assert psc.startswith(f'ScriptName {perk_script_name(CANNIBAL_ID)} extends Perk Hidden')
    assert 'Function Fragment_Entry_00(ObjectReference akTargetRef, Actor akActor)' in psc
    assert 'ObjectReference akSpeakerRef = akTargetRef' in psc
    assert 'TES4Polyfill.StartCannibal(Game.GetPlayer() as Actor, akSpeakerRef)' in psc


def test_mister_sandman_kills_through_the_polyfill(monkeypatch):
    """StartMisterSandman is TES4Polyfill.StartMisterSandman on the sleeper."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    rec = _rec({**_activate(), 'ScriptText': 'StartMisterSandman Player'})
    psc = perk_fragments_psc(rec, CrossRefGraph())
    assert 'TES4Polyfill.StartMisterSandman(Game.GetPlayer() as Actor, akSpeakerRef)' in psc


def test_perk_batch_writes_each_perks_script(tmp_path, monkeypatch):
    """The script stage's perk batch writes one PK_ script per perk with an activate choice."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    stats = pipeline._new_stats()
    pipeline._perk_batch([_rec(_activate())], str(tmp_path), CrossRefGraph(), stats)
    assert stats['perk_ok'] == 1 and (tmp_path / f'{perk_script_name(CANNIBAL_ID)}.psc').is_file()


def _special_perks() -> P.Perks:
    """A Perks stand-in with script effects, type keywords and a minimal FO4 SPEL for perk_specials tests."""
    perks = _perks()
    body = b'ETYP' + struct.pack('<H', 4) + bytes(4) + b'SPIT' + struct.pack('<H', 36) + bytes(36)
    rec = struct.pack('<4sIIIII', b'SPEL', len(body), 0, 0x1D33D6, 0, 0) + body
    tes4 = struct.pack('<4sIIIII', b'TES4', 0, 0, 0, 0, 0)
    grup = struct.pack('<4sI4sIII', b'GRUP', 24 + len(rec), b'SPEL', 0, 0, 0)
    perks.builder.fo4 = tes4 + grup + rec
    perks.builder.new_id = lambda owner, key=None: 0x0B200000 + sum(map(ord, str(key or owner)))
    perks.casts = []
    perks.builder.scripts.effects = SimpleNamespace(
        vmad_effect=lambda name, vmad, delivery, cast=FIRE_AND_FORGET: perks.casts.append(cast) or 0x0B400000 + len(name))
    perks.builder.destruction = SimpleNamespace(explosion=lambda fnv: 0x0B500000 | fnv)
    perks.vanilla_raise = {0x2E9: 0x00090001}.get
    from fo4_import.spike.type_tests import FORM_KEY
    perks.forms[FORM_KEY] = SimpleNamespace(keyword=lambda name: 0x0B600000)
    return perks


def test_water_radiation_entry_26_maps_to_rad_resist_ingestion():
    """Lead Belly (FO3) and Implant Y-3 (OWB) map entry 26 Multiply Value onto FO4 RadResistIngestion."""
    perks = _special_perks()
    parts = dict(subrecords(perks._effects(_rec(_float_effect(26, 3, 0.5)), 0, 0, 'FNV_LeadBelly')))
    assert parts[b'PRKE'][0] == P.ABILITY
    spell = dict(subrecords(perks.written_records[-1][24:]))
    assert struct.unpack('<I', spell[b'EFID'])[0] == 0x00090001
    assert struct.unpack_from('<f', spell[b'EFIT'])[0] == 50.0


def test_special_abilities_convert_mysterious_stranger_pack_rat_heavyweight_and_spotter():
    """Entries 28, 55, 73 and 70 each emit a perk ability SPEL and register their static scripts, whose effects are
    constant as their ability is.
    See: docs/fork/fo4_perks.md#scripted-abilities
    """
    for ep, val, expected_script in ((28, 1.0, 'F3NV_GrantPerk'), (55, 1.0, 'F3NV_WeightMod'),
                                     (73, 0.5, 'F3NV_WeightMod'), (70, 1.0, None)):
        perks = _special_perks()
        parts = dict(subrecords(perks._effects(_rec(_float_effect(ep, 1 if ep != 73 else 3, val)), 0, 0, f'FNV_P{ep}')))
        assert parts[b'PRKE'][0] == P.ABILITY
        if expected_script:
            assert expected_script in perks.builder.scripts.used and perks.casts == [CONSTANT]
        else:
            spell = dict(subrecords(perks.written_records[-1][24:]))
            assert struct.unpack('<I', spell[b'EFID'])[0] == 0x0022517D


def test_knockdown_chance_52_and_meltdown_46_emit_apply_combat_hit_spell():
    """Entry 52 emits Apply Combat Hit Spell with GetRandomPercent < chance*100; entry 46 targets Energy Weapons."""
    perks = _special_perks()
    kd = dict(subrecords(perks._effects(_rec(_float_effect(52, 1, 0.15)), 0, 0, 'FNV_SuperSlam')))
    assert kd[b'DATA'] == bytes([51, 10, 3]) and kd[b'EPFT'] == b'\x05'
    assert abs(struct.unpack_from('<f', kd[b'CTDA'], 4)[0] - 15.0) < 1e-4
    md = dict(subrecords(perks._effects(_rec(_float_effect(46, 1, 1.0)), 0, 0, 'FNV_Meltdown')))
    assert md[b'DATA'] == bytes([51, 10, 3]) and md[b'EPFT'] == b'\x05'
    assert 'F3NV_Meltdown' in perks.builder.scripts.used and perks.casts == [FIRE_AND_FORGET]
