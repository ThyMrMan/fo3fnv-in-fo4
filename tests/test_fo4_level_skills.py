"""A person's tag skills follow the level, and its own abilities come with it.

See: docs/fork/fo4_pipeline.md#level-skills
See: docs/fork/fo4_perks.md#actor-abilities
"""

import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.spike import level_skills as LS
from fo4_import.spike import npcs as N
from fo4_import.spike.perks import Perks
from record_convert.base.plugin_reader import subrecords

SETTINGS = {'fAVDSkillBarterBase': 2.0, 'fAVDSkillLuckBonusMult': 0.5, 'fAVDSkillPrimaryBonusMult': 2.0,
            'fAVDTagSkillBonus': 15.0, 'fAVDUnarmedDamageBase': 0.5, 'fAVDUnarmedDamageMult': 0.05,
            'fUnarmedDamageMult': 0.5, 'fDamageSkillMult': 0.5}


def fnv_class(tags, attributes, edid='Ranger'):
    """A class with tag skill actor values `tags` and the SPECIAL `attributes`."""
    tags = [*tags, -1, -1, -1, -1][:LS.SLOTS]
    return {'EditorID': edid, **{f'DATA.TagSkill[{i}]': str(tag) for i, tag in enumerate(tags)},
            **{f'ATTR.{name}': str(value) for name, value in zip(LS.SPECIAL, attributes)}}


#: FalloutNV.esm's NCRRanger (Guns, Unarmed, Sneak) and Settler (Barter, Unarmed, Guns), Fallout3.esm's TalonGunClass.
RANGER = fnv_class((41, 45, 42), (5, 6, 6, 4, 5, 6, 5))
SETTLER = fnv_class((32, 45, 41), (6, 5, 4, 4, 4, 6, 4), 'Settler')
TALON = fnv_class((41, 42, 34), (6, 7, 5, 3, 3, 6, 5), 'Talon')


@pytest.mark.parametrize('cls, level, game, stored', [
    (RANGER, 19, 'FalloutNV.esm', [100, 100, 100]), (SETTLER, 1, 'FalloutNV.esm', [27, 31, 27]),
    (TALON, 14, 'Fallout3.esm', [90, 88, 88]), (TALON, 11, 'Fallout3.esm', [77, 75, 75])])
def test_the_rule_gives_the_skills_the_games_store(monkeypatch, cls, level, game, stored):
    """As the source plugins' DNAM holds them, lowest actor value first."""
    monkeypatch.setattr(LS.C, 'FNV_AV_NAMES', LS.C.av_names('fo3' if game == 'Fallout3.esm' else 'fnv'))
    assert list(LS.tag_skills(cls, level, game, SETTINGS).values()) == stored


def test_half_of_what_passes_100_goes_to_the_next_tag_skill():
    """Energy Weapons reaches 104 with two tag skills left; Guns gets 2, Sneak nothing."""
    cls = fnv_class((34, 41, 42), (5, 10, 5, 5, 5, 1, 5))
    assert LS.tag_skills(cls, 14, 'FalloutNV.esm', SETTINGS) == {'EnergyWeapons': 92, 'Guns': 74, 'Sneak': 74}
    assert LS.tag_skills(cls, 17, 'FalloutNV.esm', SETTINGS) == {'EnergyWeapons': 100, 'Guns': 88, 'Sneak': 86}


class Built(SimpleNamespace):
    """A builder whose perks and script effects name what they are asked for."""

    def __init__(self):
        """Nothing made yet."""
        spells = {}
        effects = SimpleNamespace(made={}, ability=lambda edid, pairs: spells.setdefault(edid, pairs) and 0x900 + len(spells))
        perks = SimpleNamespace(raising=lambda name: {'Barter': 1, 'Guns': 2, 'Unarmed': 3}[name], vanilla_raise=lambda av: 4)
        super().__init__(export_dir='export', perks=perks, scripts=SimpleNamespace(effects=effects), counts=Counter(), spells=spells)


@pytest.fixture(name='builder')
def _builder(monkeypatch):
    """A Built on New Vegas's rules, whose level cap is 30."""
    monkeypatch.setattr(LS, 'rules_game', lambda _: 'FalloutNV.esm')
    monkeypatch.setattr(LS, 'top_level', lambda _, stats: int(stats['ACBS.CalcMax']) or 30)
    return Built()


def person(least, most, flags=0x90):
    """The stats of a person between levels `least` and `most` (0: none)."""
    return {'ACBS.Flags': str(flags), 'ACBS.CalcMin': str(least), 'ACBS.CalcMax': str(most)}


@pytest.mark.parametrize('player', [5, 7, 12, 40])
def test_the_ability_adds_up_to_the_skill_of_every_level(builder, player):
    """The lowest level's skills and each effect whose level is reached give the rule's skills and fists."""
    made = LS.level_skills(builder, person(5, 0), SETTLER, SETTINGS)
    sums, effect, gain = Counter({1: made.lowest['Barter'], 2: made.lowest['Guns'], 3: made.lowest['Unarmed']}), 0, 0.0
    (pairs,) = builder.spells.values()
    for tag, data in subrecords(pairs):
        if tag == b'EFID':
            effect = struct.unpack('<I', data)[0]
        elif tag == b'EFIT':
            gain = struct.unpack_from('<f', data)[0]
        elif player >= struct.unpack_from('<f', data, 4)[0]:
            sums[effect] += gain
    want = LS.tag_skills(SETTLER, min(player, 30), 'FalloutNV.esm', SETTINGS)
    assert [sums[1], sums[2], sums[3]] == [want['Barter'], want['Guns'], want['Unarmed']]
    assert sums[4] == pytest.approx(LS.fist_damage(want['Unarmed'], SETTINGS)
                                    - LS.fist_damage(made.lowest['Unarmed'], SETTINGS), abs=1e-4)


def test_people_of_a_class_share_an_ability(builder):
    """Bands that end past the last level that raises a skill share it; a fixed level has none, one level no ability."""
    first, second = (LS.level_skills(builder, person(5, top), SETTLER, SETTINGS) for top in (24, 0))
    assert first == second and first.ability and len(builder.spells) == 1
    assert LS.level_skills(builder, person(5, 10, flags=0x10), SETTLER, SETTINGS) is None
    assert LS.level_skills(builder, person(6, 6), SETTLER, SETTINGS).ability is None


def people(records, leveled=None):
    """An Npcs of `records` whose level skills are `leveled`."""
    npcs = object.__new__(N.Npcs)
    npcs.records, npcs.lists, npcs.creatures = records, {}, SimpleNamespace(records={})
    npcs._leveled = lambda fnv: leveled
    npcs._pose_words = npcs._no_knockdowns = lambda fnv: []
    npcs.builder = SimpleNamespace(perks=SimpleNamespace(actor_abilities=lambda rec: [7] if rec.get('SpellCount') else []))
    return npcs


def test_a_person_carries_its_templates_abilities_and_its_levels():
    """The list comes from the record its chain names; the level's ability follows it."""
    flags = str(N.USE_TRAITS | N.USE_SPELLS)
    records = {1: {'FormID': '00000001', 'TPLT.Template': '00000002', 'ACBS.TemplateFlags': flags},
               2: {'FormID': '00000002', 'SpellCount': '1'}, 3: {'FormID': '00000003'}}
    npcs = people(records, LS.LevelSkills({}, 9))
    spells = [d for t, d in subrecords(npcs._spells(1)(b'RNAM\x04\x00\x05\x00\x00\x00')) if t == b'SPLO']
    assert spells == [struct.pack('<I', 7), struct.pack('<I', 9)]
    assert not npcs._template_flags(records[1]) & N.USE_SPELLS
    plain = people(records)
    assert plain._spells(3) is None and plain._template_flags(records[1]) & N.USE_SPELLS


def test_only_abilities_are_cast_from_an_actors_list():
    """A spell of another type waits for a script to cast it."""
    perks = object.__new__(Perks)
    perks.spells = {5: {'SPIT.Type': '4'}, 6: {'SPIT.Type': '0'}}
    perks.ability = lambda fnv: 0x100 + fnv
    rec = {'SpellCount': '3', 'Spell[0]': '00000005', 'Spell[1]': '00000006', 'Spell[2]': '00000007'}
    assert perks.actor_abilities(rec) == [0x105]
