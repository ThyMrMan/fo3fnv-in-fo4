"""An FNV consumable effect no table lists, routed by its archetype, actor value and kind (consumable_effects)."""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import conditions as C
from fo4_import.spike import consumable_effects as CE
from fo4_import.spike import consumables as CS
from fo4_import.spike import script_effects as SE
from record_convert.base.plugin_reader import subrecords, walk
from script_convert.constants import FALLOUT4_OWN_EFFECTS

#: FO4 AVIF FormIDs the tests' actor values resolve to.
FO4_AVS = {'Health': 0x2D4, 'Guns': 0x0B000900}
HEALTH, GUNS = C.FNV_AV_NAMES.index('Health'), C.FNV_AV_NAMES.index('Guns')


def _fo4_effect(edid: str, flags: int, archetype: int = 0, cast: tuple = CE.CONSUMED, extra: tuple = ()) -> dict:
    """{tag: data} of a Fallout4.esm MGEF on Health with `flags`, `archetype`, `cast` and `extra` empty tags."""
    data = bytearray(0x60)
    struct.pack_into('<I', data, 0, flags)
    struct.pack_into('<II', data, CE.ARCHETYPE_AT, archetype, FO4_AVS['Health'])
    struct.pack_into('<II', data, CE.CAST_AT, *cast)
    return {b'EDID': edid.encode() + b'\0', b'DATA': bytes(data), **dict.fromkeys(extra, b'')}


def test_value_key_takes_only_a_plain_shown_value_effect_a_consumable_casts():
    """A fire-and-forget self Value/Peak Value Modifier keys by (actor value, lowers, recovers); others are None."""
    assert CE.value_key(_fo4_effect('DamageHealth', CE.DETRIMENTAL)) == (0x2D4, True, False)
    assert CE.value_key(_fo4_effect('FortifyHealth', CE.RECOVER, 34)) == (0x2D4, False, True)
    assert CE.value_key(_fo4_effect('FortifyHealthChem', CE.RECOVER, 34, extra=(b'KWDA',))) is None
    assert CE.value_key(_fo4_effect('FortifyHealthHIDDEN', CE.RECOVER | CE.HIDDEN, 34)) is None
    assert CE.value_key(_fo4_effect('AbFortifyHealth', CE.RECOVER, 34, (0, 0))) is None
    assert CE.value_key(_fo4_effect('DamageHealthAimed', CE.DETRIMENTAL, 0, (2, 2))) is None
    assert CE.value_key(_fo4_effect('FortifyHealthScript', 0, 1)) is None


def _effects(monkeypatch, fnv: dict) -> CE.Effects:
    """Effects knowing FNV effects `fnv` and Fallout4.esm's DamageHealth (0x55); copies are recorded, not written."""
    monkeypatch.setattr(CE, 'actor_value_form', lambda name, index: FO4_AVS.get(name))
    effects = CE.Effects(SimpleNamespace(counts=Counter()), 0xFE, {}, values={(0x2D4, True, False): 0x55})
    effects.fnv_values, effects.made, effects.tested = fnv, [], set()
    effects.copy = lambda *args: effects.made.append(args) or 0x77
    return effects


def test_an_unlisted_value_effect_is_fo4s_of_its_actor_value_and_kind_else_a_copy(monkeypatch):
    """FNV's damage of Health is Fallout4.esm's; a damage of a skill FO4 has no effect on copies DamageHealth."""
    effects = _effects(monkeypatch, {'Tremble': (CE.VALUE_MODIFIER, HEALTH, CE.DETRIMENTAL | 0x71),
                                     'DamageSkillGuns': (CE.VALUE_MODIFIER, GUNS, CE.DETRIMENTAL)})
    assert effects.by_value('Tremble', HEALTH) == [0x55]
    assert effects.by_value('DamageSkillGuns', GUNS) == [0x77]
    assert effects.made == [('DamageHealth', 'Guns', 'copy', 'DamageHealth Guns', 'FNV_DamageHealth_Guns')]


def test_an_effects_own_actor_value_wins_over_its_items(monkeypatch):
    """The magic effect's, whatever the item says or leaves blank; the item's for an effect that has none.
    See: docs/fork/fo4_pipeline.md#effect-own-value
    """
    effects = _effects(monkeypatch, {'Tremble': (CE.VALUE_MODIFIER, HEALTH, CE.DETRIMENTAL), 'Any': (0, -1, 0)})
    effects.builder.scripts = SimpleNamespace(effects=SimpleNamespace(consumed=lambda edid: None))
    assert [effects.actor_value('Tremble', av) for av in (-1, HEALTH, GUNS)] == [HEALTH] * 3
    assert effects.actor_value('Any', GUNS) == effects.actor_value('Gone', GUNS) == GUNS
    assert effects._fo4('Tremble', -1) == effects._fo4('Tremble', GUNS) == [0x55]


def test_a_script_test_finds_what_the_effect_became(monkeypatch):
    """named(): a table's effect in any case, any withdrawal's the count every addiction carries, None for an effect
    that becomes nothing and one no script tests.
    See: docs/fork/fo4_pipeline.md#script-effect-tests
    """
    effects = _effects(monkeypatch, {'RestoreHealth': (CE.VALUE_MODIFIER, HEALTH, 0), 'Tremble': (
        CE.VALUE_MODIFIER, HEALTH, CE.DETRIMENTAL), 'MorphineEffect': (CE.VALUE_MODIFIER, 72, 0)})
    effects.vanilla = {'RestoreHealthFood': (0x99, {}), CE.ANY_ADDICTION: (0x1EB997, {})}
    effects.builder.scripts = SimpleNamespace(effects=SimpleNamespace(consumed=lambda edid: None))
    assert effects.named('restorehealth') == 0x99 and effects.named('Tremble') == 0x55
    assert effects.named('AddictRedAGTurbo') == effects.named('addictionEFFECT') == 0x1EB997
    assert effects.named('MorphineEffect') is None and effects.named('Gone') is None


def test_a_scripted_effect_asked_for_as_fallout_4s_own_becomes_one():
    """FALLOUT4_OWN_EFFECTS' names are EFFECTS', so named() answers each."""
    assert FALLOUT4_OWN_EFFECTS <= {name.lower() for name in CE.EFFECTS}


def test_an_effect_a_script_tests_is_told_from_every_other(monkeypatch):
    """One that becomes nothing is a hidden effect that does nothing, written once; one that would share Fallout4.esm's
    plain effect gets a copy of its own. The tests are the scripts' TES4Effect_ properties.
    See: docs/fork/fo4_pipeline.md#script-effect-tests
    """
    effects, written = _effects(monkeypatch, {'MorphineEffect': (CE.VALUE_MODIFIER, 72, 0), 'Tremble': (
        CE.VALUE_MODIFIER, HEALTH, CE.DETRIMENTAL)}), []
    facts = SimpleNamespace(properties=[('MagicEffect', 'TES4Effect_morphineeffect'), ('Quest', 'MS14'),
                                        ('MagicEffect', 'TES4Effect_tremble')])
    effects.tested = None
    effects.builder.scripts = SimpleNamespace(facts={'ms14powerarmorscript': facts}, effects=SimpleNamespace(
        consumed=lambda edid: None, vmad_effect=lambda *args, **more: written.append((args, more)) or 0x88))
    assert [effects._fo4('MorphineEffect', 72), effects.named('morphineeffect')] == [[0x88], 0x88]
    assert written == [(('FNV_MorphineEffect', b'', 0), {'flags': CE.HIDDEN})]
    assert effects.by_value('Tremble', HEALTH) == [0x77]
    assert effects.made == [('DamageHealth', 'Health', 'copy', 'Tremble Health', 'FNV_Tremble_Health')]


def test_a_paralysis_is_vanillas_effect_cast_on_self_written_once(monkeypatch):
    """ParalyzeEffect's copy: delivery Self, plain text names, both tests and the keyword kept in place.
    See: docs/fork/fo4_pipeline.md#paralysis
    """
    effects, written = _effects(monkeypatch, {'ParalyzeSelf': (CE.PARALYSIS, 47, 0x13)}), []
    tests = [(b'CTDA', bytes([i]) * 32) for i in (1, 2)]
    subs = [(b'EDID', b'ParalyzeEffect\0'), (b'FULL', bytes(4)), (b'KSIZ', b'\1\0\0\0'), (b'KWDA', bytes(4)),
            (b'DATA', bytes(0x50) + struct.pack('<II', 1, 1) + bytes(8)), (b'SNDD', b''), (b'DNAM', bytes(4)), *tests]
    body = b''.join(CE.pack_subrecord(tag.decode(), data) for tag, data in subs)
    monkeypatch.setattr(CE, 'walk', lambda raw, sig: [(SimpleNamespace(form_id=CE.PARALYZE, body=body), None)])
    effects.builder.fo4 = b''
    effects.builder.writer = SimpleNamespace(derive_formid=lambda site, key: 0x900,
                                             add_record=lambda sig, rec: written.append(list(CE.subrecords(rec[24:]))))
    assert effects.by_value('ParalyzeSelf', 47) == [0x900] == effects.by_value('ParalyzeSelf', 47)
    [made] = written
    assert [tag for tag, _ in made] == [tag for tag, _ in subs] and made[-2:] == tests
    found = dict(made)
    assert struct.unpack_from('<II', found[b'DATA'], CE.CAST_AT) == (1, 0)
    assert found[b'FULL'] == b'Paralysis\0' and found[b'DNAM'] == b'\0'


def test_an_effect_of_another_archetype_or_actor_value_is_left_out_with_why(monkeypatch):
    """A script effect whose script did not convert, a value FO4 lacks, an unknown effect: [] and the reason."""
    effects = _effects(monkeypatch, {'Steady': (1, -1, 0), 'Odd': (CE.VALUE_MODIFIER, 0, 0), 'Lock': (16, -1, 0)})
    assert effects.by_value('Steady', -1) == effects.by_value('Odd', 0) == effects.by_value('Gone', -1) == []
    reasons = [effects.drop_reason(e) for e in ('Steady', 'Odd', 'Lock', 'Gone', 'RestoreDehydrationLevel')]
    assert reasons == ['script did not convert', 'actor value FO4 lacks', 'archetype 16', 'no record', 'Hardcore off']


def test_an_addiction_spell_is_never_a_consumables_fire_and_forget_spell():
    """A withdrawal (FNV Addiction) of value effects is left out; an Actor Effect of them goes to _plain_spell."""
    effects = SE.ScriptEffects.__new__(SE.ScriptEffects)
    effects.effects, plain = {}, []
    effects.builder = SimpleNamespace(counts=Counter(), consumables=SimpleNamespace(
        effects=SimpleNamespace(pairs=lambda rec: plain.append(rec['EditorID']) or b'')))
    spell = {'EffectCount': '1', 'Effect[0].EFID': 'AddictRedAGJet', 'Effect[0].ConditionCount': '0'}
    assert effects._spell({**spell, 'EditorID': 'WithdrawalJet', 'SPIT.Type': str(SE.ADDICTION)}) is None
    assert effects._spell({**spell, 'EditorID': 'Burn', 'SPIT.Type': '0'}) is None and plain == ['Burn']


def test_a_listed_effect_keeps_its_table_entry(monkeypatch):
    """EFFECTS first: FNV's RestoreHealth stays RestoreHealthFood."""
    effects = _effects(monkeypatch, {'RestoreHealth': (CE.VALUE_MODIFIER, HEALTH, CE.DETRIMENTAL)})
    effects.vanilla = {'RestoreHealthFood': (0x99, {})}
    assert effects._fo4('RestoreHealth', HEALTH) == [0x99]


def test_an_items_health_and_rads_effects_gather_by_fnv_actor_value(monkeypatch):
    """pairs() gathers the FO4 effects of FNV Health effects in `health` and of Rad Level ones in `rads`.
    See: docs/fork/fo4_combat_feel.md#better-healing
    """
    effects = _effects(monkeypatch, {'RestoreHealthStimpak': (CE.VALUE_MODIFIER, HEALTH, 0)})
    effects.vanilla = {'RestoreHealthFood': (0x99, {}), 'RestoreHealthGeneric': (0x98, {}),
                       'DamageRadiationChem': (0x97, {})}
    effects.builder.perks = SimpleNamespace(form_map=dict)
    rec = {'Signature': 'ALCH', 'ENIT.Flags': '3', 'EffectCount': '3'}
    for i, (edid, av) in enumerate((('RestoreHealth', HEALTH), ('RestoreHealthStimpak', -1),
                                    ('DamageRadiationLevel', CE.RAD_LEVEL))):
        rec.update({f'Effect[{i}].{k}': v for k, v in (('EFID', edid), ('Magnitude', '5'), ('Area', '0'),
                                                       ('Duration', '1'), ('ActorValue', str(av)))})
    assert effects.pairs(rec) and effects.health == {0x99, 0x98} and effects.rads == {0x97}


def test_value_and_parts_heals_its_value_in_full_and_each_part_by_the_no_part_share(monkeypatch):
    """FNV's stimpak (Value and Parts) heals Health 30 and each part 30 x fMagicVACNoPartTargetedMult; a Limb
    Condition effect (the Doctor's Bag's) only the parts; the share is the source's setting.
    See: docs/reference/fallout_injury.md#limb-healing
    """
    effects = _effects(monkeypatch, {'RestoreHealthStimpak': (CE.VALUE_AND_PARTS, HEALTH, 0x70),
                                     'NVRestoreLimbs': (CE.LIMB_CONDITION, -1, 0x2070)})
    monkeypatch.setattr(CE, 'actor_value_form', lambda name, index: 0x100 if name.endswith('Condition') else None)
    effects.vanilla = {'RestoreHealthGeneric': (0x99, {})}
    effects.builder.scripts = SimpleNamespace(effects=SimpleNamespace(consumed=lambda edid: None))
    assert effects.targets('RestoreHealthStimpak', HEALTH, 30.0) == [(0x99, 30.0)] + [(0x77, 3.0)] * 7
    assert [m[3] for m in effects.made][:2] == ['RestoreHealthStimpak PerceptionCondition',
                                                'RestoreHealthStimpak EnduranceCondition']
    effects.builder.combat = SimpleNamespace(settings={CE.NO_PART[0]: 0.5})
    assert effects.targets('NVRestoreLimbs', -1, 36.0) == [(0x77, 18.0)] * 7
    assert effects.made[-1] == ('RestoreHealthFood', 'BrainCondition', 'copy', 'NVRestoreLimbs BrainCondition',
                                'FNV_NVRestoreLimbs_BrainCondition')


def test_a_default_object_names_fnvs_item_once_it_is_made():
    """The Stimpak's default object names FNV's; RadAway's, not made (or FO4's own by the table), stays FO4's.
    See: docs/fork/fo4_replacements.md#engine-items
    """
    cons, records = CS.Consumables.__new__(CS.Consumables), []
    cons.defaults = {'StimpackObject_DO': 0x23739, 'RadAwayObject_DO': 0x23741}
    items = SimpleNamespace(names={'stimpak': 0x15169, 'radaway': 0x1516A}, made={0x15169: 0x01ABCDEF})
    writer = SimpleNamespace(add_record=lambda sig, blob: records.append((sig, blob)))
    cons.builder = SimpleNamespace(items=items, writer=writer, counts=Counter())
    cons.write_default_objects()
    (sig, blob), = records
    (rec, _), = walk(blob, b'DFOB', span=(0, len(blob)))
    assert (sig, rec.form_id) == ('DFOB', 0x23739)
    assert dict(subrecords(rec.body))[b'DATA'] == struct.pack('<I', 0x01ABCDEF)
