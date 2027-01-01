"""FNV chem addiction onto FO4's counterpart chems' spells, else its own addiction spells (spike.addiction)."""

import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.spike import addiction as A
from fo4_import.spike import consumable_effects as E
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

JET_SPELL, ODDS, KEYWORD, OTHER = 0x4BAE1, 0x245F06, 0x245F04, 0x96720
CA_EFFECT, COUNT, AGILITY = 0x2A74C, 0x1EB997, 0x17E601
NAMES = {ODDS: 'AddictionOddsJet', KEYWORD: 'AddictionKeywordJet', OTHER: 'ObjectTypeChem', 0x248900: 'Slow',
         CA_EFFECT: 'CA_AddictionEffect', COUNT: 'abAddictionCount', AGILITY: 'abReduceAgilityAddiction'}
JET = [(b'EDID', b'Jet\0'), (b'KWDA', struct.pack('<II', OTHER, KEYWORD)),
       (b'ENIT', struct.pack('<iIIfI', 50, 3, JET_SPELL, 0.1, 0)),
       (b'EFID', struct.pack('<I', 0x248900)), (b'EFIT', b'a' * 12),
       (b'EFID', struct.pack('<I', ODDS)), (b'EFIT', b'b' * 12)]
SHAPES = {'AbAddictionJet': [(b'ETYP', b'e' * 4), (b'SPIT', b's' * 36),
                             (b'EFID', struct.pack('<I', AGILITY)), (b'EFIT', b'x' * 12),
                             (b'EFID', struct.pack('<I', CA_EFFECT)), (b'EFIT', b'c' * 12),
                             (b'EFID', struct.pack('<I', COUNT)), (b'EFIT', b'n' * 12)]}
CTDA = pack_subrecord('CTDA', b't' * 32)
#: FNV's withdrawal test GetActorValue IgnoreCrippledLimbs == 0 (an actor value FO4 lacks), and one failing at 0.
IGNORES, IGNORED = ('00000000000000000E00000048000000000000000000000000000000',
                    '000000000000803F0E00000048000000000000000000000000000000')
#: FNV's Hydra withdrawal: Endurance -3 under a condition, and FNV's marker effect.
HYDRA = {'EditorID': 'WithdrawalHydra', 'FULL': 'Hydra Withdrawal', 'SPIT.Type': '10', 'EffectCount': '2',
         'Effect[0].EFID': 'AddictRedENHydra', 'Effect[0].ConditionCount': '1', 'Effect[0].Condition[0].Raw': IGNORES,
         'Effect[1].EFID': 'AddictionEFFECT'}


def _addictions(monkeypatch, written: list) -> 'A.Addictions':
    """Addictions over JET for every counterpart, FNV's Hydra withdrawal and SHAPES; records go to `written`."""
    monkeypatch.setattr(A, 'export_records', lambda folder, sig: (HYDRA, {'EditorID': 'Fireball', 'SPIT.Type': '0'}))
    perks = SimpleNamespace(helper_index=1, constant_effect=lambda rec, key: (pack_subrecord('EFID', struct.pack('<I', 0xE11))
                                                              + pack_subrecord('EFIT', b'h' * 12), CTDA))
    builder = SimpleNamespace(counts=Counter(), export_dir='x', perks=perks, writer=SimpleNamespace(
        derive_formid=lambda site, key: {'SPEL WithdrawalHydra': 0x100}[key],
        add_record=lambda sig, data: written.append((sig, list(subrecords(data[24:]))))))
    return A.Addictions(builder, {chem: JET for chem in set(A.COUNTERPARTS.values())}, NAMES, SHAPES)


def test_a_vanilla_chem_gives_its_addiction_spell():
    """ENIT's spell."""
    assert A.addiction_spell(JET) == JET_SPELL


def test_a_withdrawal_takes_its_counterparts_addiction_at_fnvs_chance_else_none(monkeypatch):
    """Ultrajet's is Jet's spell at FNV's 0.2, with no odds effect or keyword; a withdrawal naming no FNV addiction
    spell is counted; none, nothing.
    See: docs/fork/fo4_pipeline.md#chem-addiction
    """
    found = _addictions(monkeypatch, [])
    enit = found.apply('MS09WithdrawalUltrajet', 0.2)
    assert struct.unpack('<If', enit) == (JET_SPELL, struct.unpack('<f', struct.pack('<f', 0.2))[0])
    assert found.apply('Fireball', 0.1) is None and found.apply('', 0.0) is None
    assert found.builder.counts['ALCH addiction left out (no withdrawal spell)'] == 1


def test_a_withdrawal_names_its_fo4_addiction_spell_for_a_cure_script(monkeypatch):
    """Jet's is FO4's Jet addiction, Hydra's its own, in any case of the name; another spell none.
    See: docs/fork/fo4_pipeline.md#chem-addiction"""
    found = _addictions(monkeypatch, [])
    assert found.spell('WithdrawalJet') == JET_SPELL and found.spell('WithdrawalHydra') == 0x100
    assert found.spell('MS09WithdrawalUltraJet') == JET_SPELL and found.spell('withdrawalHYDRA') == 0x100
    assert found.spell('Fireball') is None


def test_hydra_gets_an_fo4_style_addiction_spell_of_its_own(monkeypatch):
    """Hydra's chem takes its own spell, written after perks and nothing else: Jet's SPIT, FNV's effects with
    conditions, FO4's two marker effects for FNV's marker."""
    written = []
    found = _addictions(monkeypatch, written)
    enit = found.apply('WithdrawalHydra', 0.1)
    assert found.apply('WithdrawalHydra', 0.1) == enit and struct.unpack_from('<I', enit)[0] == 0x100
    assert written == []
    found.write_spells()
    sig, spell = written[0]
    effects = [struct.unpack('<I', b)[0] for s, b in spell if s == b'EFID']
    assert sig == 'SPEL' and dict(spell)[b'SPIT'] == b's' * 36 and effects == [0xE11, CA_EFFECT, COUNT]
    assert spell[spell.index((b'EFID', struct.pack('<I', 0xE11))) + 2] == (b'CTDA', b't' * 32)
    assert found.builder.counts['ALCH addiction (own)'] == 2 and found.builder.counts['addiction (own)'] == 1


@pytest.mark.parametrize('withdrawal', ['WithdrawalHydra'])
def test_an_own_addiction_made_after_perks_is_written_at_once(monkeypatch, withdrawal):
    """Once write_spells ran, a newly made addiction's spell is written with it."""
    written = []
    found = _addictions(monkeypatch, written)
    found.write_spells()
    found.spell(withdrawal)
    assert [s for s, _ in written] == ['SPEL']


def test_a_withdrawal_test_of_an_actor_value_fo4_lacks_reads_0(monkeypatch):
    """IgnoreCrippledLimbs == 0 passes and is left out; == 1 never passes, so the effect is dropped."""
    found = _addictions(monkeypatch, [])
    settled = found._settled(HYDRA, 'Effect[0]')
    assert settled['Effect[0].ConditionCount'] == '0' and 'Effect[0].Condition[0].Raw' not in settled
    assert found._settled({**HYDRA, 'Effect[0].Condition[0].Raw': IGNORED}, 'Effect[0]') is None


def test_fnvs_usage_monitor_becomes_fallout4s_at_fnvs_magnitude_and_duration():
    """The unnamed effect (FNV 0x14F) on Jet maps to Fallout4.esm's UMON, 30 for 108000 s, so FO4's roll sums it.
    See: docs/reference/fallout_chems_radiation.md#addiction-ours
    """
    builder = SimpleNamespace(counts=Counter(), perks=SimpleNamespace(form_map=dict))
    effects = E.Effects(builder, 1, {'UMON': (0x14B, {}), 'FortifyActionPointsJet': (0x77, {})})
    jet = {'Signature': 'ALCH', 'EffectCount': '2', 'Effect[0].EFID': 'ChemIncAPJet', 'Effect[0].Magnitude': '15',
           'Effect[0].Area': '0', 'Effect[0].Duration': '240', 'Effect[0].ActorValue': '12',
           'Effect[1].EFID': '', 'Effect[1].Magnitude': '30', 'Effect[1].Area': '0', 'Effect[1].Duration': '108000',
           'Effect[1].ActorValue': '-1'}
    effects.fnv_values = {}
    out = b''.join(pair for _, pair in effects.pairs(jet))
    assert out.endswith(E.effect_pair(0x14B, 30.0, 0, 108000)) and E.effect_pair(0x77, 15.0, 0, 240) in out
