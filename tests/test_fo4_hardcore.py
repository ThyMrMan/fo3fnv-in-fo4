"""FNV's Hardcore mode on Fallout 4: script rows, need effects, conditions, stages.

See: docs/fork/fo4_hardcore.md#built
"""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import consumable_effects as CE
from fo4_import.spike import hardcore as H
from fo4_import.spike import perks as P
from fo4_import.spike.say_topics import HARDCORE_KEY
from record_convert.base.plugin_reader import subrecords
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV, fallout4_actor_values

#: FalloutNV.esm's IsHardcore == 1 and == 0 conditions, as its stimpak carries them.
IS_HARDCORE = '000000000000803F4A02000000000000000000000000000000000000'
NOT_HARDCORE = '00000000000000004A02000000000000000000000000000000000000'
EXPORT = Path(__file__).resolve().parents[1] / 'export' / 'FalloutNV.esm'
#: FNV points per game hour: 120 real seconds per hour over 10, 25 and 50 seconds per point.
PER_HOUR = [12.0, 4.8, 2.4]
GLOBAL = 0x05000A00


def _convert(monkeypatch, body: str) -> str:
    """A one-block FNV script as its Fallout 4 conversion."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    src = f'scn T\nshort x\nbegin GameMode\n{body}\nend\n'
    return ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ObjectReference', 'T')


def test_scripts_read_and_set_hardcore_through_its_quest(monkeypatch):
    """IsHardcore, IsAlwaysHardcore (FNV's short name behemoth) and SetHardcore call the Hardcore quest."""
    out = _convert(monkeypatch, 'if player.IsHardcore\n  set x to 1\nendif\nif player.behemoth == 1\n  set x to 2\n'
                                'endif\nSetHardcore 1\nSetHardcore 0')
    assert 'TES4Hardcore.IsOn()' in out and 'TES4Hardcore.IsAlways()' in out
    assert 'TES4Hardcore.SetHardcore(true)' in out and 'TES4Hardcore.SetHardcore(false)' in out
    assert 'F3NV_Hardcore Property TES4Hardcore' in out and 'TODO' not in out


def test_the_hardcore_achievement_is_the_ending_notice(monkeypatch):
    """AddAchievement 30 shows the quest's notice; 12 stays a marker."""
    out = _convert(monkeypatch, 'AddAchievement 30\nAddAchievement 12')
    assert out.count('F3NV_Hardcore.Reward(TES4Hardcore)') == 1 and 'F3NV_Hardcore Property TES4Hardcore' in out


def test_needs_are_helper_actor_values_under_fnvs_spellings():
    """The needs are helper actor values, under FNV's spellings too."""
    avs = fallout4_actor_values()
    assert avs['sleepdeprevation'] == avs['sleepdeprivation'] and avs['starvation'] == avs['hunger']
    assert {avs[n][2] for n in ('dehydration', 'hunger', 'sleepdeprivation')} == {0x823, 0x824, 0x825}


def _rec(*effects) -> dict:
    """An FNV export ALCH with (EFID, magnitude, conditions) effects."""
    rec = {'EditorID': 'Test', 'EffectCount': str(len(effects))}
    for i, (edid, magnitude, conds) in enumerate(effects):
        key = f'Effect[{i}]'
        rec.update({f'{key}.EFID': edid, f'{key}.Magnitude': str(magnitude), f'{key}.Area': '0',
                    f'{key}.Duration': '0', f'{key}.ActorValue': '73', f'{key}.ConditionCount': str(len(conds))})
        rec.update({f'{key}.Condition[{j}].Raw': raw for j, raw in enumerate(conds)})
    return rec


def _tests(rec: dict, forms: dict, variables: 'dict | None' = None) -> list:
    """[(FO4 effect, [(operator, value, function, parameter 1)])] of `rec`'s effects on a build of `forms`."""
    perks = P.Perks.__new__(P.Perks)
    perks.forms, perks.script_vars = forms, variables or {}
    vanilla = {name: (fid, {}) for fid, name in enumerate((n for names in CE.EFFECTS.values() for n in names), 0x100)}
    effects = CE.Effects(SimpleNamespace(counts=Counter(), perks=perks), 1, vanilla)
    effects.fnv_values, out = {}, []
    for tag, data in subrecords(effects.tests(rec, effects.pairs(rec))):
        if tag == b'EFID':
            out.append((next(n for n, (fid, _) in vanilla.items() if fid == struct.unpack('<I', data)[0]), []))
        elif tag == b'CTDA':
            out[-1][1].append(struct.unpack_from('<B3xfH2xI', data))
    return out


def test_hardcore_variants_are_kept_each_reading_the_hardcore_global():
    """Both of the stimpak's variants are kept, each with its IsHardcore test on the Hardcore global."""
    rec = _rec(('RestoreHealth', 5, [IS_HARDCORE]), ('RestoreHealthStimpak', 30, [NOT_HARDCORE]))
    reads = C.FO4.index('GetGlobalValue'), GLOBAL
    assert _tests(rec, {HARDCORE_KEY: GLOBAL}) == [('RestoreHealthFood', [(0, 1.0, *reads)]),
                                                   ('RestoreHealthGeneric', [(0, 0.0, *reads)])]


def test_an_effects_tests_are_converted_as_a_perk_abilitys():
    """Fallout3.esm's PlayerConcussed (PerceptionCondition <= 0), its food (the Food Sanitizer held) and Broken
    Steel's Aqua Pura (a poisoned purifier) keep their tests; with no Food Sanitizer in the build its effect goes.
    See: docs/fork/fo4_pipeline.md#effect-conditions
    """
    concussed = _rec(('ReducePerception', 4, ['A0000000000000000E00000019000000000000000000000000000000']))
    brain = actor_value_form('PerceptionCondition', 1)
    forms = {('av', 25): brain, 0x2D3A5: 0x0102D3A5, 0x1000801: 0x0200801}
    assert _tests(concussed, forms) == [('ReducePerception', [(0xA0, 0.0, C.FO4.index('GetValue'), brain)])]
    food = _rec(('RestoreHealth', 5, []), ('RestoreHealth', 1, ['000000000000803F2F000000A5D30200000000000000000000000000']))
    held = 0, 1.0, C.FO4.index('GetItemCount'), 0x0102D3A5
    assert _tests(food, forms) == [('RestoreHealthFood', []), ('RestoreHealthFood', [held])]
    assert _tests(food, {C.UNMADE: 0, (C.UNMADE, 0x2D3A5): 0}) == [('RestoreHealthFood', [])]
    water = _rec(('ReduceStrength', 2, ['00000000000000404F00000001080001050000000000000000000000']))
    (_, [(_, value, _, quest)]), = _tests(water, forms, {0x1000801: ('Water', {5: 'state'})})
    assert (value, quest) == (2.0, 0x0200801)


def test_a_record_of_tested_effects_waits_for_the_forms_they_name():
    """One made before write_waiting() is written by it, a later one at once."""
    effects, written = CE.Effects(SimpleNamespace(), 1, {}), []
    effects.when_ready(lambda: written.append('chem'))
    assert written == []
    effects.write_waiting()
    effects.when_ready(lambda: written.append('late'))
    assert written == ['chem', 'late']


def _hardcore(monkeypatch) -> tuple:
    """A Hardcore on stand-in records, and the [(edid, VMAD)] of the effects it writes."""
    written = []
    monkeypatch.setattr(H, 'hotkey_effect', lambda b, fid, edid, name, vmad: written.append((edid, vmad)))
    builder = SimpleNamespace(counts=Counter(), scripts=SimpleNamespace(used=[]),
                              writer=SimpleNamespace(derive_formid=lambda site, key: hash(key) & 0xFFFFFF),
                              combat=SimpleNamespace(settings={'fMagicSurvivalSkillMult': 2.0}))
    hardcore = H.Hardcore.__new__(H.Hardcore)
    hardcore.builder, hardcore.quest, hardcore.made, hardcore.helper_index = builder, 0x123, {}, 1
    hardcore.food_keys = frozenset()
    return hardcore, written


def test_need_effects_carry_fnvs_own_amount(monkeypatch):
    """One effect per FNV effect and amount, the amount FNV's own; lowering a need is negative."""
    hardcore, written = _hardcore(monkeypatch)
    assert hardcore.need_effects('RestoreDehydrationLevel', 50)[0][1] == 50.0
    hardcore.need_effects('RestoreDehydrationLevel', 50)
    hardcore.need_effects('DamageDehydrationLevel', 25)
    hardcore.need_effects('RestoreSleepDeprivationLevel', 15)
    assert len(written) == 3 and hardcore.builder.scripts.used == [H.NEED_SCRIPT] * 3
    vmads = dict(written)
    assert struct.pack('<f', -50.0) in vmads['FNV_Hardcore_RestoreDehydrationLevel_50']
    assert struct.pack('<f', 25.0) in vmads['FNV_Hardcore_DamageDehydrationLevel_25']


def test_a_foods_need_scales_with_survival_and_another_items_use_gets_its_own_key(monkeypatch):
    """A key a source food uses carries Survival and FNV's 2 / 100; a non-food user of it (Nuka-Cola beside Wine)
    gets an unscaled key, and the food key's record is still written, so no FormID moves.
    See: docs/fork/fo4_hardcore.md#survival
    """
    hardcore, written = _hardcore(monkeypatch)
    hardcore.food_keys = frozenset({'DamageDehydrationLevel 15'})
    food = hardcore.need_effects('DamageDehydrationLevel', 15, food=True)[0][0]
    other = hardcore.need_effects('DamageDehydrationLevel', 15)[0][0]
    plain = hardcore.need_effects('DamageDehydrationLevel', 10)[0][0]
    vmads = dict(written)
    assert food != other and len({food, other, plain}) == 3 and len(written) == 3
    scaled = vmads['FNV_Hardcore_DamageDehydrationLevel_15']
    assert b'Skill' in scaled and struct.pack('<I', actor_value_form('Survival', 1)) in scaled
    assert struct.pack('<f', 0.02) in scaled
    assert b'Skill' not in vmads['FNV_Hardcore_DamageDehydrationLevel_15_unscaled']
    assert b'Skill' not in vmads['FNV_Hardcore_DamageDehydrationLevel_10']


def test_a_stage_holds_while_its_need_is_in_range():
    """A stage's effects run from its threshold to the next one's."""
    tests = H.range_tests(0x823, 200, 400)
    ops = [struct.unpack_from('<B3xf', tests, 6 + i * 38) for i in range(2)]
    assert ops == [(0x60, 200.0), (0x80, 400.0)]


@pytest.mark.skipif(not (EXPORT / 'GMST.txt').exists(), reason='needs the FalloutNV.esm export')
def test_fnv_rates_come_from_its_settings_and_timescale():
    """The exe's 10 s thirst, the ESM's 25 s hunger and 50 s sleep, TimeScale 30."""
    assert H.per_hour(EXPORT) == pytest.approx(PER_HOUR)
