"""FNV weapon skill, weapon animation, creature type and radiation tests as FO4 keyword tests.

See: docs/fork/fo4_perks.md#type-tests
"""

import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.spike import conditions as C
from fo4_import.spike import type_tests as T
from fo4_import.spike.say_topics import conditions_of
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


class _Keywords:
    """Stand-in TypeKeywords: one FormID per EditorID, nothing written."""

    def __init__(self):
        """No keyword handed out yet."""
        self.ids = {}

    def keyword(self, edid: str) -> int:
        """A stable FormID for `edid`."""
        return self.ids.setdefault(edid, 0x0B200000 + len(self.ids))


def _cond(func: str, op: int, value: float, p1: int = 0, or_next: bool = False) -> dict:
    """A parsed FNV condition: `func` `op` (0x00 ==, 0x20 !=) `value`."""
    return {'func': func, 'op_flags': op | (C.OR_NEXT if or_next else 0), 'value': value, 'p1': p1, 'p2': 0,
            'run_on': 0, 'ref': 0, 'global': 0}


def test_weapon_skill_on_a_weapon_tab_is_has_keyword():
    """IsWeaponSkillType Guns == 1 on a weapon subject: HasKeyword(FNV_WeaponSkillGuns) == 1, OR flag kept."""
    kw = _Keywords()
    guns = C.FNV_AV_NAMES.index('Guns')
    (out,) = T.translated([_cond(T.SKILL, 0x00, 1.0, guns, or_next=True)], kw, item=True)
    assert (out['func'], out['p1'], out['value'], out['op_flags']) == (
        T.HAS, kw.ids['FNV_WeaponSkillGuns'], 1.0, C.OR_NEXT)


def test_animation_range_on_an_actor_is_or_of_worn_keywords():
    """GetWeaponAnimType <= 3 (its groups: hand to hand, 1hm, 2hm) on an actor: WornHasKeyword of those types, OR'd;
    hand to hand is FO4's own GetWeaponAnimType 0, as no worn item stands for fists.
    See: docs/fork/fo4_perks.md#bare-hands
    """
    kw = _Keywords()
    out = T.translated([_cond(T.ANIM, 0xA0, 3.0)], kw, item=False)
    assert [(c['func'], c['p1'], c['value']) for c in out] == [
        (T.ANIM, 0, 0.0), *((T.WORN, kw.ids[T.anim_keyword(t)], 1.0) for t in (1, 2))]
    assert [c['op_flags'] & C.OR_NEXT for c in out] == [C.OR_NEXT] * 2 + [0]


def test_animation_not_equal_is_one_keyword_absent():
    """GetWeaponAnimType != 7 (the 2hh group): the Handle keyword absent (== 0)."""
    kw = _Keywords()
    (out,) = T.translated([_cond(T.ANIM, 0x20, 7.0)], kw, item=False)
    assert (out['p1'], out['value']) == (kw.ids['FNV_WeaponAnimHandle'], 0.0)


def test_a_pistol_group_is_both_pistol_types():
    """GetWeaponAnimType == 4 (the 1hp group): ballistic and energy pistols."""
    kw = _Keywords()
    out = T.translated([_cond(T.ANIM, 0x00, 4.0)], kw, item=False)
    assert [c['p1'] for c in out] == [kw.ids['FNV_WeaponAnimPistolBallistic'], kw.ids['FNV_WeaponAnimPistolEnergy']]


def test_holding_a_gun_is_no_melee_type_absent_and_no_grenade_slotted():
    """GetWeaponAnimType >= 4, a gun: of the ten types in hand seven pass, so the other three are absent, bare hands'
    among them; a grenade beside the gun counts for nothing."""
    kw = _Keywords()
    out = T.translated([_cond(T.ANIM, 0x60, 4.0)], kw, item=False)
    assert [(c['func'], c['p1'], c['value'], c['op_flags']) for c in out] == [
        (T.ANIM, 0, 0.0, 0x20), *((T.WORN, kw.ids[T.anim_keyword(t)], 0.0, 0) for t in (1, 2))]


def test_an_unarmed_weapon_on_its_tab_has_fo4s_keyword():
    """IsWeaponSkillType Unarmed on a weapon subject: FO4's WeaponTypeUnarmed."""
    (out,) = T.translated([_cond(T.SKILL, 0x00, 1.0, T.UNARMED)], _Keywords(), item=True)
    assert (out['func'], out['p1'], out['value']) == (T.HAS, 0x5240E, 1.0)


@pytest.mark.parametrize('func, op, value, p1, outcome', [
    (T.ANIM, 0x20, 0.0, 0, True), (T.ANIM, 0x40, 0.0, 0, True), (T.ANIM, 0x00, 0.0, 0, False),
    (T.ANIM, 0x00, 9.0, 0, False), (T.ANIM, 0x40, 1.0, 0, None), (T.SKILL, 0x40, 1.0, 45, False),
    (T.SKILL, 0x00, 1.0, 45, None), (T.CREATURE, 0x00, 6.0, 0, False), (T.RADIATION, 0x60, 0.0, 0, True)])
def test_a_type_test_no_result_changes_is_settled(func, op, value, p1, outcome):
    """A test every result of its function passes is true, one none passes false.
    See: docs/fork/fo4_perks.md#always-true
    """
    assert C.absent(_cond(func, op, value, p1), {}) is outcome


def test_a_blocking_target_is_fo4s_is_blocking():
    """Unstoppable Force's GetAnimAction == 7 is IsBlocking == 1, != 7 its opposite; a scripted idle's 13 has none.
    See: docs/fork/fo4_perks.md#blocking
    """
    def made(op, value):
        """The FO4 condition of GetAnimAction `op` `value`."""
        return conditions_of({'Condition[0].Raw': struct.pack('<B3xfIIIII', op, value, 219, 0, 0, 0, 0).hex()}, {}, {})
    tests = [struct.unpack_from('<B3xfH', made(op, 7.0), 6) for op in (0x00, 0x20)]
    assert tests == [(op, 1.0, C.FO4.index('IsBlocking')) for op in (0x00, 0x20)] and made(0x00, 13.0) is None


def test_several_absent_keywords_in_an_or_group_cannot_convert():
    """Absent keywords AND together, which an OR group cannot hold: None."""
    conds = [_cond(T.ANIM, 0x40, 3.0, or_next=True), _cond(T.SKILL, 0x00, 1.0, 41)]
    assert T.translated(conds, _Keywords(), item=False) is None


def test_creature_type_is_has_keyword_on_the_actor():
    """GetIsCreatureType 6 == 1: HasKeyword(FNV_CreatureTypeRobot)."""
    kw = _Keywords()
    (out,) = T.translated([_cond(T.CREATURE, 0x00, 1.0, 6)], kw, item=False)
    assert (out['func'], out['p1']) == (T.HAS, kw.ids['FNV_CreatureTypeRobot'])


def test_radiation_level_asks_for_an_effect_of_radiation():
    """GetRadiationLevel > 0 (or > 1): an effect of a radiation source or of irradiated water, needing no keywords
    of ours; == 0: neither.

    See: docs/fork/fo4_pipeline.md#radiation-level
    """
    for level in (0.0, 1.0):
        out = T.translated([_cond(T.RADIATION, 0x40, level)], None, item=False)
        assert [(c['func'], c['p1'], c['value'], c['op_flags']) for c in out] == [
            ('HasMagicEffectKeyword', T.IRRADIATED[0], 1.0, C.OR_NEXT), ('HasMagicEffectKeyword', T.IRRADIATED[1], 1.0, 0)]
    out = T.translated([_cond(T.RADIATION, 0x00, 0.0)], None, item=False)
    assert [(c['p1'], c['value'], c['op_flags']) for c in out] == [(kw, 0.0, 0) for kw in T.IRRADIATED]


def test_the_atomic_perks_test_converts():
    """NVDLC03AtomicStrBoostAE's GetRadiationLevel > 0, run on the player: two HasMagicEffectKeyword CTDAs."""
    got = conditions_of({'Condition[0].Raw': '4000000000000000F701000000000000000000000200000014000000'}, {}, {})
    rows = [struct.unpack_from('<BxxxfHxxIIII', data) for tag, data in subrecords(got) if tag == b'CTDA']
    index = C.FO4.index('HasMagicEffectKeyword')
    assert rows == [(C.OR_NEXT, 1.0, index, T.IRRADIATED[0], 0, 2, 0x14), (0, 1.0, index, T.IRRADIATED[1], 0, 2, 0x14)]


def test_without_keywords_a_type_test_cannot_convert():
    """A build with no TypeKeywords cannot write a type test."""
    assert T.translated([_cond(T.CREATURE, 0x00, 1.0, 6)], None, item=False) is None


def test_with_keywords_adds_to_ksiz_and_kwda():
    """Keywords 7, 8, 9 on a record holding 7: KSIZ 3, no 7 twice."""
    subs = [(b'EDID', b'x\0'), (b'KSIZ', struct.pack('<I', 1)), (b'KWDA', struct.pack('<I', 7))]
    out = dict(T.with_keywords(subs, [7, 8, 9]))
    assert out[b'KSIZ'] == struct.pack('<I', 3) and out[b'KWDA'] == struct.pack('<3I', 7, 8, 9)


def test_with_keywords_adds_kwda_after_the_given_tag():
    """An armor without keywords gains KSIZ/KWDA right after RNAM."""
    subs = [(b'EDID', b'x'), (b'RNAM', b'r'), (b'DATA', b'd')]
    out = T.with_keywords(subs, [7], T.ARMO_KEYWORDS_AFTER)
    assert [t for t, _ in out] == [b'EDID', b'RNAM', b'KSIZ', b'KWDA', b'DATA'] and out[3][1] == struct.pack('<I', 7)


def test_biped_slots_mark_each_set_flag():
    """Biped flags 0x401 (Head, Hat) give FNV_BipedSlot0 and FNV_BipedSlot10."""
    kw = _Keywords()
    T.TypeKeywords.slots(kw, 0x401)
    assert sorted(kw.ids) == ['FNV_BipedSlot0', 'FNV_BipedSlot10']
    assert (T.equipped_slot(' 10'), T.equipped_slot('iSlot'), T.equipped_slot('20')) == (10, None, None)


def test_weapon_fields_name_animation_and_skill():
    """An FNV DNAM with animation type 5 and skill Guns names RifleBallistic and Guns."""
    dnam = bytearray(140)
    struct.pack_into('<I', dnam, T.DNAM_ANIM, 5)
    struct.pack_into('<i', dnam, T.DNAM_SKILL, C.FNV_AV_NAMES.index('Guns'))
    struct.pack_into('<f', dnam, T.DNAM_LIMB_MULT, 1.0)
    assert T.weapon_names({b'DNAM': bytes(dnam)}) == ('FNV_WeaponAnimRifleBallistic', 'FNV_WeaponSkillGuns')
    dnam[42] = 7
    assert T.weapon_names({b'DNAM': bytes(dnam)})[0] == 'FNV_FixedCone'


@pytest.mark.parametrize('version, marks', [('1.34', ('FNV_KillImpulse_45',)), ('0.94', ())])
def test_a_new_vegas_weapon_names_its_kill_impulse(tmp_path, monkeypatch, version, marks):
    """DNAM 180 at 45 names FNV_KillImpulse_45, a short DNAM 0; a Fallout 3 plugin's weapon names none, and pushes by
    its damage. F3NV.dll reads the same prefix.
    See: docs/reference/fallout_hit_reactions.md#kill-push
    """
    dnam = bytearray(204)
    struct.pack_into('<I', dnam, T.DNAM_ANIM, 99)
    struct.pack_into('<i', dnam, T.DNAM_SKILL, -1)
    struct.pack_into('<f', dnam, 180, 45.0)
    struct.pack_into('<f', dnam, T.DNAM_LIMB_MULT, 1.0)
    weapon = SimpleNamespace(sig=b'WEAP', form_id=0x801, body=pack_subrecord('DNAM', bytes(dnam)))
    monkeypatch.setattr(T, 'source_walk', lambda *sigs: [(weapon, None)])
    (tmp_path / '_HEADER.txt').write_text(f'HEDR.Version={version}\n', encoding='utf-8')
    assert T.TypeKeywords(None, tmp_path)._fields() == {0x801: marks}
    assert T.impulse_names(bytes(136)) == ('FNV_KillImpulse_0',)
    dll = Path(__file__).resolve().parents[1] / 'fo4_runtime' / 'fo4_condition' / 'kill_push.cpp'
    assert f'"{T.KILL_IMPULSE}"' in dll.read_text(encoding='utf-8')


def _sourced(fid: int, anim: int) -> SimpleNamespace:
    """A source weapon `fid` of animation type `anim`."""
    return SimpleNamespace(form_id=fid, sig=b'WEAP', body=pack_subrecord('DNAM', struct.pack('<I', anim) + bytes(136)))


def test_a_dlc_weapon_is_marked_by_its_own_fields(tmp_path, monkeypatch):
    """Weapon 0x123 of a DLC and of its master each carry their own animation type; an unknown id none."""
    monkeypatch.setattr(T, 'source_walk', lambda *_: [(_sourced(0x01000123, 5), ()), (_sourced(0x123, 1), ())])
    (tmp_path / '_HEADER.txt').write_text('HEDR.Version=0.94', encoding='utf-8')
    marks, kw = T.TypeKeywords(None, tmp_path), _Keywords()
    marks.keyword = kw.keyword
    own, masters = marks.of(0x01000123), marks.of(0x123)
    assert kw.ids[T.anim_keyword(5)] in own and kw.ids[T.anim_keyword(1)] in masters
    assert kw.ids[T.anim_keyword(1)] not in own and marks.of(0x02000123) == []


def test_a_minor_crime_weapon_carries_its_keyword():
    """DNAM Flags2 0x10 (Minor Crime: MisterGutsyPlasma1HP, WeapMesmetron) names FNV_MinorCrime; 0x8 does not.
    See: docs/fork/fo4_pipeline.md#crime-faction
    """
    dnam = bytearray(140)
    struct.pack_into('<I', dnam, 56, 0x10)
    assert T.weapon_names({b'DNAM': bytes(dnam)})[-1] == T.MINOR_CRIME == 'FNV_MinorCrime'
    struct.pack_into('<I', dnam, 56, 0x8)
    assert T.MINOR_CRIME not in T.weapon_names({b'DNAM': bytes(dnam)})
