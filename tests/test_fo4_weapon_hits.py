"""What FNV weapons do to what they hit on Fallout 4: on-hit scripts converted as effect scripts and FNV's own
enchantments, both run by the weapon's enchantment; no stagger.

See: docs/fork/fo4_pipeline.md#weapon-hits
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.rig import records as RIG
from fo4_import.spike import attack_spells as AS
from fo4_import.spike import equipment as EQ
from fo4_import.spike import records as R
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV
from script_convert.weapon_hits import EFFECT, as_effect

#: FNV's BoxingTapeFatigueOnHitScript, as the export has it.
TAPE = ('scn BoxingTapeFatigueOnHitScript\nBegin OnHit\n\tRef BoxingTapeTarget\n\tSet BoxingTapeTarget to '
        'GetOwnerLastTarget\n\tIf (BoxingTapeTarget != PlayerRef)\n\t\tBoxingTapeTarget.damageav Fatigue 20\n'
        '\tElse\n\t\tBoxingTapeTarget.damageav Health 5\n\tEndIf\nEnd\n')


def _xref(sigs: set):
    """A cross-reference graph whose script is attached to records of `sigs`."""
    return SimpleNamespace(attached_signatures=lambda formid: sigs)


def test_a_weapons_on_hit_script_becomes_an_effect_on_what_it_hits(monkeypatch):
    """OnHit is the effect's start, GetOwnerLastTarget its target; the Fatigue damage lands on that target."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    extends, src = as_effect(_xref({'WEAP'}), '001489CF', TAPE, 'ObjectReference')
    assert extends == EFFECT and 'Begin ScriptEffectStart' in src and 'GetOwnerLastTarget' not in src
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, extends, 'T')
    assert 'extends ActiveMagicEffect' in out and 'Event OnEffectStart(Actor akTarget, Actor akCaster)' in out
    assert 'BoxingTapeTarget = akTarget' in out and 'GetTargetActor()' not in out
    assert 'RegisterForHitEvent' not in out


def test_who_holds_the_weapon_is_the_attacker(monkeypatch):
    """YUP's hit scripts ask GetContainer: the event's caster (an instant effect is unbound), not the actor hit."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    held = TAPE.replace('Ref BoxingTapeTarget\n', 'Ref BoxingTapeTarget\n\tRef Holder\n\tSet Holder to GetContainer\n')
    extends, src = as_effect(_xref({'WEAP'}), '001489CF', held, 'ObjectReference')
    assert 'Holder = akCaster' in ScriptConverter(CrossRefGraph()).convert_standalone('T', src, extends, 'T')


def test_a_hit_script_with_conditional_variables_is_still_one(tmp_path):
    """The build finds an effect script by its base, whatever flag follows; a weapon's own script is not one."""
    equipment = EQ.Equipment.__new__(EQ.Equipment)
    equipment.builder = SimpleNamespace(scripts=SimpleNamespace(dir=tmp_path, name=lambda fid: 'S'))
    rec = {'Signature': 'WEAP', 'SCRI': '001489CF'}
    for base, hit in ((f'{EFFECT}', 'S'), (f'{EFFECT} Conditional', 'S'), ('ObjectReference Conditional', None)):
        (tmp_path / 'S.psc').write_text(f'ScriptName S extends {base}\n', encoding='utf-8')
        assert equipment._on_hit(rec) == hit


def test_other_scripts_and_targets_are_left_alone(monkeypatch):
    """A script also on non-weapons, one without OnHit, and any script off Fallout 4 keep their base and text."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    assert as_effect(_xref({'WEAP', 'ACTI'}), 'x', TAPE, 'ObjectReference') == ('ObjectReference', TAPE)
    plain = 'scn T\nBegin OnEquip\nEnd\n'
    assert as_effect(_xref({'WEAP'}), 'x', plain, 'ObjectReference') == ('ObjectReference', plain)
    monkeypatch.delenv(TARGET_ENV)
    assert as_effect(_xref({'WEAP'}), 'x', TAPE, 'ObjectReference') == ('ObjectReference', TAPE)


#: A Fallout4.esm weapon's subrecords around its object effect (the template's EITM 0x999).
_WEAPON = [(b'EDID', b'W\0'), (b'EITM', struct.pack('<I', 0x999)), (b'ETYP', bytes(4)), (b'DNAM', bytes(4))]
#: The CTDA the stand-in perks give an enchantment effect.
_CTDA = pack_subrecord('CTDA', bytes(32))


def _hitting_equipment(written: list) -> 'EQ.Equipment':
    """An Equipment whose FNV enchantment 0x77 converts to effect 0x400 (with _CTDA); its weapon hits hash to 0x500."""
    equipment = EQ.Equipment.__new__(EQ.Equipment)
    equipment.enchantments, equipment.unwritten, equipment.hits = {0x77: {'EditorID': 'VLegateSwordEffect'}}, [], []
    equipment.perks_written, equipment._on_hit = False, lambda rec: None
    equipment.spells = SimpleNamespace(
        converts=lambda spell: spell is not None,
        effect_pairs=lambda spell, on_self, victim, conds: AS.effect_pair(0x400, 0.0, 0, 0) + conds(spell, 'Effect[0]'))
    equipment.builder = SimpleNamespace(
        counts=Counter(), perks=SimpleNamespace(effect_conditions=lambda spell, key: _CTDA),
        writer=SimpleNamespace(derive_formid=lambda site, key: {EQ.HIT_SITE: 0x500}[site],
                               add_record=lambda sig, data: written.append((sig, list(subrecords(data[24:]))))))
    return equipment


def test_a_weapons_own_enchantment_is_its_object_effect_once_perks_are_written():
    """FNV's EITM (the Legate's knockdown) replaces the template's, written as a weapon enchantment with each
    effect's conditions after perks are; a weapon with neither an on-hit script nor an enchantment keeps the
    template's."""
    written = []
    equipment = _hitting_equipment(written)
    out = equipment._hit_effect({'EditorID': 'WeapNVLegateSword', 'EITM': '00000077'}, _WEAPON)
    assert [s for s, _ in out] == [b'EDID', b'EITM', b'ETYP', b'DNAM'] and dict(out)[b'EITM'] == struct.pack('<I', 0x500)
    assert not written
    equipment.write_enchantments()
    (sig, ench), = written
    assert sig == 'ENCH' and dict(ench)[b'ENIT'] == AS.ENIT_WEAPON
    assert dict(ench)[b'EFID'] == struct.pack('<I', 0x400) and (b'CTDA', bytes(32)) in ench
    assert dict(ench)[b'EDID'] == b'FNV_WeapNVLegateSwordHit\0'
    assert equipment._hit_effect({'EditorID': 'WeapPlain'}, _WEAPON) == _WEAPON


def test_an_enchantment_a_script_puts_on_an_item_is_written_once():
    """A named apparel enchantment with an effect FO4 has is one armor enchantment; a weapon's is none."""
    written, speech = [], {'EFID': 'IncreaseSkillSpeech'}
    suit = {'EditorID': 'EnchSuit', 'ENIT.Type': '3', 'EffectCount': '1', 'Effect[0].EFID': speech['EFID']}
    equipment = _hitting_equipment(written)
    equipment.enchantments = {0x10: suit, 0x11: {**suit, 'EditorID': 'EnchBlade', 'ENIT.Type': '2'}}
    equipment.scripted, equipment.weight_speed = {}, SimpleNamespace(armor_pairs=lambda weight: b'')
    equipment.builder.scripts = SimpleNamespace(effects=SimpleNamespace(runs=lambda edid: False))
    equipment.builder.perks = SimpleNamespace(
        constant_target=lambda spell, key: spell[f'{key}.EFID'] == speech['EFID'],
        constant_effect=lambda spell, key: (AS.effect_pair(0x600, 5.0, 0, 0), b''))
    equipment.builder.writer.derive_formid = lambda site, key: {(EQ.EFFECT_SITE, 0x10): 0x700}[site, key]
    assert equipment.object_effect('enchsuit') == equipment.object_effect('EnchSuit') == 0x700
    assert equipment.object_effect('EnchBlade') is None and equipment.object_effect('Nothing') is None
    equipment.write_enchantments()
    (sig, ench), = written
    assert sig == 'ENCH' and dict(ench)[b'EDID'] == b'FNV_EnchSuit\0' and dict(ench)[b'ENIT'] == AS.ENIT_ARMOR
    assert dict(ench)[b'EFID'] == struct.pack('<I', 0x600)


def test_a_weapon_copy_never_staggers():
    """FNV's WEAP has no stagger and no hit staggers: every copy's DNAM Stagger is None, whatever the template's.
    A damage below 0 (Freepost's courier blocker weapon) is 0."""
    equipment = EQ.Equipment.__new__(EQ.Equipment)
    equipment.reach_scale, equipment.fnv = 1.0, {}
    dnam = bytearray(132)
    struct.pack_into('<I', dnam, EQ.DNAM_STAGGER, 2)
    out = equipment._stats({'FormID': '00000010', 'DATA.Weight': '1.0', 'DATA.Value': '5', 'DATA.Damage': '9'}, bytes(dnam))
    assert struct.unpack_from('<I', out, EQ.DNAM_STAGGER)[0] == EQ.NO_STAGGER
    assert struct.unpack_from('<H', out, EQ.DNAM_DAMAGE)[0] == 9
    blocker = equipment._stats({'FormID': '00000011', 'DATA.Damage': '-1'}, bytes(dnam))
    assert struct.unpack_from('<H', blocker, EQ.DNAM_DAMAGE)[0] == 0


def test_a_weapon_copy_maims_as_the_source_does():
    """On Hit is the source weapon's whatever the template's; 0, the formula, for a weapon without the field."""
    equipment = EQ.Equipment.__new__(EQ.Equipment)
    equipment.reach_scale, equipment.fnv = 1.0, {0x10: {'on hit': R.NO_GORE}}
    dnam = bytearray(132)
    struct.pack_into('<I', dnam, R.ON_HIT_AT, 2)
    for fid, wanted in (('00000010', R.NO_GORE), ('00000011', 0)):
        assert struct.unpack_from('<I', equipment._stats({'FormID': fid}, bytes(dnam)), R.ON_HIT_AT)[0] == wanted


def test_an_own_rig_creatures_bite_cuts_off_no_limb():
    """Its unarmed weapon is the template race's with On Hit 3, as the source's Fists."""
    dnam = bytearray(132)
    struct.pack_into('<I', dnam, R.ON_HIT_AT, 2)
    weapon = SimpleNamespace(flags=0, sig=b'WEAP', body=pack_subrecord('EDID', b'crUnarmed\0')
                             + pack_subrecord('DNAM', bytes(dnam)))
    templates = SimpleNamespace(weapons={0x50: weapon}, get=lambda *_: (0, [(b'UNWP', struct.pack('<I', 0x50))]))
    record = RIG.unarmed(0x800, SimpleNamespace(template={'race': 'X'}, project='Gecko'), templates)
    subs = dict(subrecords(record[24:]))
    assert subs[b'EDID'] == b'GeckoUnarmed\0'
    assert struct.unpack_from('<I', subs[b'DNAM'], R.ON_HIT_AT)[0] == R.NO_GORE
