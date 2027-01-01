"""FNV challenges on FO4: each type's event, the records a kept challenge gets, its filters, the reward spell, the
challenge commands, and the census of FalloutNV.esm.

See: docs/fork/fo4_pipeline.md#challenges
"""

import collections
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.spike import challenge_totals as T9
from fo4_import.spike import challenges as C
from fo4_import.spike import pipboy_tabs as T
from fo4_import.spike import script_effects as SE
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.pipeline import pack_wstring
from record_convert.base.plugin_reader import subrecords

STATIC = Path(__file__).resolve().parents[1] / 'script_convert' / 'static_scripts' / 'fallout4'
DLL = Path(__file__).resolve().parents[1] / 'fo4_runtime' / 'fo4_condition'
EXPORT = Path(__file__).resolve().parents[1] / 'export' / 'FalloutNV.esm'


def _chal(kind: int, value1: int = 0, value2: int = 0, value3: int = 0, **extra) -> dict:
    """An exported CHAL of type `kind` with DATA values and `extra` keys."""
    return {'EditorID': f'C{kind}_{value1}_{value2}_{value3}', 'FormID': '0016BA4E', 'DATA.Type': str(kind),
            'DATA.Value1': str(value1), 'DATA.Value2': str(value2), 'DATA.Value3': str(value3),
            'DATA.Threshold': '10', 'DATA.Interval': '5', 'DATA.Flags': '0', **extra}


def _builder(written: list) -> SimpleNamespace:
    """A builder stand-in keeping (signature, record) in `written`; FormIDs from the key's length."""
    formid = lambda site, key: 0x01000000 + len(str(key))
    writer = SimpleNamespace(derive_formid=formid, own_formid=formid,
                             add_record=lambda sig, rec: written.append((sig, rec)), own_index=1)
    kills = SimpleNamespace(write=lambda made: None)
    return SimpleNamespace(writer=writer, counts=collections.Counter(), fnv_id=lambda f: 0x02000000 | int(f, 16),
                           hardcore=SimpleNamespace(on=0x0400),
                           scripts=SimpleNamespace(used=[], names={0x15EAAA: 'ChallengeLowXPSCRIPT'}, named={},
                                                   effects=SimpleNamespace(script_spell=lambda s, e: 0x0300,
                                                                           spell=lambda e: 0x0301)),
                           projectiles=SimpleNamespace(copies=SimpleNamespace(kills=kills)))


@pytest.mark.parametrize('rec,expected', [
    (_chal(0, 0, 34), (C.KILL, ())),
    (_chal(2, 0, 4), (C.KILL, ())),
    (_chal(3, 0, 1, 6), (C.CRITICAL, ())),
    (_chal(3, 1, 0), (C.HIT_DAMAGE, ())),
    (_chal(3, 0, 2), (C.KNOCKDOWN, ())),
    (_chal(3, 0, 3), (C.CRIPPLE, ())),
    (_chal(8, 0, 41), (C.DAMAGE, ())),
    (_chal(11, 26), (C.USE, ())),
    (_chal(11, 39), (C.STAT, ('Barter Amount Traded',))),
    (_chal(4), (C.MARKER, C.DISCOVERIES)),
    (_chal(5), (C.USE, ())),
    (_chal(9), (C.USE, ())),
    (_chal(11, 4), (C.STAT, ('Locks Picked',))),
    (_chal(11, 32), (C.STAT, ('Items Crafted',))),
    (_chal(11, 35), (C.KILL, ())),
    (_chal(11, 30), (C.CRIPPLED, ())),
    (_chal(11, 27), (C.COMPLETED, ())),
    (_chal(11, 37), (C.STAT, ('Caravan Games Won',))),
    (_chal(11, 41), (C.STAT, ('Blackjack Games Played',))),
    (_chal(6), (C.ACQUIRE, ())),
    (_chal(10), (C.ACQUIRE, ())),
    (_chal(12), (C.CRAFT, ())),
    (_chal(11, 29), (C.STAT, ('Disintegrations',))),
    (_chal(11, 36), (C.STAT, ('Dismembered Limbs',))),
    (_chal(13), (C.SCRIPTED, ())),
])
def test_each_counted_type_has_its_event(rec, expected):
    """Each counted type maps to its event and FO4 stats."""
    assert C.counting(rec) == expected


@pytest.mark.parametrize('rec,reason', [
    (_chal(3, 9, 0), 'hit (0, body part 9)'),
    (_chal(7), 'use a skill'),
])
def test_types_without_an_fo4_event_are_left_out(rec, reason):
    """Types with no FO4 event are left out, with why."""
    assert C.counting(rec) == reason


def test_the_hit_events_are_the_kinds_the_dll_hands_papyrus():
    """The player's hit events are hits.cpp's kinds, in its order."""
    source = (DLL / 'hits.cpp').read_text(encoding='utf-8')
    assert 'kDamage = 6, kHit, kCritical, kKnockdown, kCripple, kIneffective, kKnockedBack, kFollowerCrippled, kVATS' in source
    assert (C.DAMAGE, C.HIT_DAMAGE, C.CRITICAL, C.KNOCKDOWN, C.CRIPPLE) == (6, 7, 8, 9, 10)
    hits = (STATIC / 'F3NV_Challenges.psc').read_text(encoding='utf-8')
    assert 'VATSHit = 14' in hits and 'DamageEvent = 6' in hits and 'CrippleEvent = 10' in hits
    assert f'AcquireEvent = {C.ACQUIRE} ' in hits and f'CraftEvent = {C.CRAFT} ' in hits
    assert 'DismemberHit = 16' in hits and 'DisintegrateHit = 17' in hits
    assert f'ScriptedEvent = {C.SCRIPTED} ' in hits


def test_the_stat_groups_keep_their_numbers():
    """The totals come after every earlier group (a save's rows hold the numbers)."""
    assert C.STAT_GROUPS[-len(C.TOTALS):] == tuple((n,) for n in C.TOTALS) and C.CRITICALS in C.STAT_GROUPS
    assert list(C.STAT_GROUPS[:-len(C.TOTALS)]) == sorted(C.STAT_GROUPS[:-len(C.TOTALS)])


def test_a_hits_body_part_is_fo4_s_limb_condition():
    """Head is PerceptionCondition, the right arm RightAttackCondition."""
    assert (C.limb_value(_chal(3, 1, 0)), C.limb_value(_chal(3, 4, 3))) == (0x36C, 0x36F)
    assert C.limb_value(_chal(3, 0, 1)) == 0 and C.limb_value(_chal(11, 4)) == 0


@pytest.mark.parametrize('effects,expected', [
    ([(5, 6, 1.0), (30, 0, 0.0)], (30, 30)),
    ([(10, 3, None)], (30, 30)),
    ([(-5, 1, None)], (0, 0)),
])
def test_a_heal_is_its_magnitude_over_its_duration_per_mode(effects, expected):
    """The stimpak's 5 for 6 s in Hardcore and 30 at once outside it are 30 each; damage heals nothing."""
    rec = {'EffectCount': str(len(effects))}
    for i, (magnitude, duration, hardcore) in enumerate(effects):
        rec.update({f'Effect[{i}].EFID': 'RestoreHealth', f'Effect[{i}].Magnitude': str(magnitude),
                    f'Effect[{i}].Area': '0', f'Effect[{i}].Duration': str(duration),
                    f'Effect[{i}].ActorValue': '16', f'Effect[{i}].ConditionCount': str(int(hardcore is not None))})
        rec[f'Effect[{i}].Condition[0].Raw'] = struct.pack('<B3xfIIIII', 0, hardcore or 0.0, 0x24A, 0, 0, 0, 0).hex()
    assert T9.healing(rec) == expected


def test_fnv_stats_are_the_engine_s_43():
    """FalloutNV.exe has 43 misc stats; the maps name only those."""
    assert len(C.FNV_STATS) == 43 and C.FNV_STATS[27] == 'Challenges Completed'
    assert set(C.FO4_STATS) <= set(C.FNV_STATS) and set(C.STAT_EVENTS) <= set(C.FNV_STATS)


def test_creature_types_follow_use_traits_templates(monkeypatch):
    """A creature using its template's traits takes the template's type; one that does not keeps its own."""
    recs = [{'FormID': '00000001', 'DATA.CreatureType': '6'},
            {'FormID': '00000002', 'DATA.CreatureType': '0', 'TPLT.Template': '00000001', 'ACBS.TemplateFlags': '1'},
            {'FormID': '00000003', 'DATA.CreatureType': '2', 'TPLT.Template': '00000001', 'ACBS.TemplateFlags': '2'}]
    monkeypatch.setattr(C, 'export_records', lambda path, sig: recs)
    assert C.creature_types(Path('x')) == {1: 6, 2: 6, 3: 2}


def _filters(written: list) -> C.Filters:
    """Filters over three FNV weapons (an energy pistol, a laser rifle, a power fist) the build made."""
    filters = C.Filters.__new__(C.Filters)
    made = {0x10: 0x5010, 0x11: 0x5011, 0x12: 0x5012}
    filters.builder = SimpleNamespace(**vars(_builder(written)), items=SimpleNamespace(shared={}, made=made),
                                      npcs=SimpleNamespace(built={0x20: 0x6020, 0x21: 0x6021}.get),
                                      ref_ids={'000CDF00': 0x7000})
    filters.weapon_recs = [{'FormID': '00000010', 'DNAM.Skill': '34', 'DNAM.FalloutAnimType': '4'},
                           {'FormID': '00000011', 'DNAM.Skill': '34', 'DNAM.FalloutAnimType': '7'},
                           {'FormID': '00000012', 'DNAM.Skill': '45', 'DNAM.FalloutAnimType': '0'}]
    filters.lists, filters.types, filters.fists = {0x30: [0x11]}, {0x20: 6, 0x21: 1}, 0x9999
    return filters


def _members(record: bytes) -> list:
    """The LNAM FormIDs of a written FLST."""
    return [struct.unpack('<I', data)[0] for tag, data in subrecords(record[24:]) if tag == b'LNAM']


def test_weapon_filters_take_skill_type_list_and_fists():
    """A kill's skill and type, a critical's type and list pick the made weapons; Unarmed adds the fists."""
    written = []
    filters = _filters(written)
    filters.weapons(_chal(0, 0, 34))
    filters.weapons(_chal(3, 0, 1, 5))
    filters.weapons(_chal(3, 0, 1, 0, XNAM='00000030'))
    filters.weapons(_chal(0, 0, 45))
    assert [_members(rec) for _, rec in written] == [[0x5010, 0x5011], [0x5010], [0x5011], [0x5012, 0x9999]]
    assert filters.weapons(_chal(2, 0, 7)) == 0 and filters.weapons(_chal(11, 4)) == 0


def test_kill_form_and_kill_type_challenges_filter_by_weapon_too():
    """A kill of one actor with a weapon type, and a kill of a creature type with a weapon list, pick the made
    weapons; a creature type's Value2 is not a skill."""
    written = []
    filters = _filters(written)
    filters.weapons(_chal(1, 0, 0, 5, SNAM='00000020'))
    filters.weapons(_chal(2, 0, 34, 0, XNAM='00000030'))
    assert [_members(rec) for _, rec in written] == [[0x5010], [0x5011]]


def test_victims_items_and_markers_are_the_build_s():
    """A creature type picks the creatures made of it; a use names the made item; a marker its placed reference."""
    written = []
    filters = _filters(written)
    filters.victims(_chal(2, 0, 7))
    filters.items(_chal(5, SNAM='00000010'))
    assert [_members(rec) for _, rec in written] == [[0x6020], [0x5010]]
    assert filters.marker(_chal(4, SNAM='000CDF00')) == 0x7000 and filters.marker(_chal(4, SNAM='00000001')) == 0


def test_a_discovery_challenge_of_a_list_names_its_placed_markers():
    """MT Space and Ends of the Earth name a list (XNAM) of map markers; one outside the build is left out."""
    written = []
    filters = _filters(written)
    filters.lists[0x33] = [0xCDF00, 0x1]
    filters.items(_chal(4, XNAM='00000033'))
    assert [_members(rec) for _, rec in written] == [[0x7000]] and filters.marker(_chal(4, XNAM='00000033')) == 0
    assert filters.items(_chal(4, SNAM='000CDF00')) == 0


def test_a_goal_of_0_is_reached_at_the_first_count():
    """Find Vault 34's threshold is 0 in FalloutNV.esm."""
    assert [C.goal({'DATA.Threshold': n}) for n in ('0', '1', '35')] == [1, 1, 35]


def test_a_kill_list_or_hit_victim_is_its_actor_or_list():
    """A kill-list challenge's SNAM list and a hit's SNAM actor pick the made actor bases; no SNAM is any victim."""
    written = []
    filters = _filters(written)
    filters.lists[0x31] = [0x20, 0x21, 0x99]
    filters.victims(_chal(0, SNAM='00000031'))
    filters.victims(_chal(3, 1, 3, SNAM='00000021'))
    assert [_members(rec) for _, rec in written] == [[0x6020, 0x6021], [0x6021]]
    assert filters.victims(_chal(0, 0, 34)) == 0


def test_victims_a_built_master_made_are_kept():
    """A DLC's victim list and creature type take the actors its master's build made (Npcs.built), once each."""
    written = []
    filters = _filters(written)
    master = {0x40: 0x01007040, 0x41: 0x01007040}
    filters.builder.npcs.built = lambda fnv: master.get(fnv) or {0x20: 0x6020}.get(fnv)
    filters.lists[0x32] = [0x40]
    filters.types.update({0x40: 6, 0x41: 6})
    filters.victims(_chal(0, SNAM='00000032'))
    filters.victims(_chal(2, 0, 7))
    assert [_members(rec) for _, rec in written] == [[0x01007040], [0x6020, 0x01007040]]


def test_a_kept_challenge_gets_its_row_state_quest_and_tab(monkeypatch):
    """The row is an actor value on the CHAL's FormID; the state global reads its flags; the quest carries the arrays
    and the tab comes after KARMA."""
    written = []
    builder = _builder(written)
    monkeypatch.setattr(C, 'Filters', lambda b, e: SimpleNamespace(weapons=lambda r: 0, victims=lambda r: 0,
                                                                   items=lambda r: 0, marker=lambda r: 0,
                                                                   made=lambda f: None))
    monkeypatch.setattr(C, 'fo4_weapon', lambda fo4, edid: 0x9999)
    builder.fo4 = b''
    shown, locked = _chal(11, 4, FULL='Locks', SCRI='0015EAAA', **{'DATA.Flags': '4'}), \
        _chal(11, 5, **{'DATA.Flags': '3', 'FormID': '00165779'})
    chal = C.Challenges.__new__(C.Challenges)
    chal.heals = {'HealItems': ('objects', [0x0500])}
    chal.builder, chal.export_dir, chal.kept = builder, Path('none'), [(shown, C.STAT, ('Locks Picked',)),
                                                                       (locked, C.STAT, ('Computers Hacked',))]
    chal.write()
    sigs = [sig for sig, _ in written]
    assert sigs.count('AVIF') == 2 and sigs.count('GLOB') == 2 and sigs.count('QUST') == 2
    assert struct.unpack_from('<I', written[0][1], 12)[0] == 0x0216BA4E
    values = [struct.unpack('<f', dict(subrecords(rec[24:]))[b'FLTV'])[0] for sig, rec in written if sig == 'GLOB']
    assert values == [1.0, -2.0]
    quest = next(rec for sig, rec in written if sig == 'QUST' and pack_wstring(C.SCRIPT) in rec)
    assert pack_wstring('Locks Picked') in quest and pack_wstring(C.PLAYER_SCRIPT) in quest
    assert pack_wstring('HealItems') in quest and pack_wstring('Barter Amount Traded') in quest
    assert pack_wstring('MissFortune') not in quest and C.HITS_SCRIPT in builder.scripts.used
    assert pack_wstring('GameStats') in quest and pack_wstring('Slots Games Played') in quest
    assert T.ORDER['CHALLENGES'] > T.ORDER['KARMA'] and builder.counts['CHAL kept'] == 2


def test_a_dlc_writes_only_its_own_challenges_adding_them_to_the_games_tab(monkeypatch):
    """A plugin (load byte 2) whose master holds the counting quest: only its own challenge is kept, on its own
    quest (F3NV_ChallengeSource) naming the master's tab lists; no tab or list of its own; the stat group is the
    fixed table's number."""
    written = []
    builder = _builder(written)
    builder.writer.own_index, builder.fo4 = 2, b''
    builder.ids = SimpleNamespace(is_own=lambda fid: fid >> 24 == 1)
    monkeypatch.setattr(C, 'Filters', lambda b, e: SimpleNamespace(weapons=lambda r: 0, victims=lambda r: 0,
                                                                   items=lambda r: 0, marker=lambda r: 0,
                                                                   made=lambda f: None))
    own, game = _chal(11, 4, FormID='01000900'), _chal(11, 5, FormID='00165779')
    chal = C.Challenges.__new__(C.Challenges)
    chal.builder, chal.export_dir, chal.heals = builder, Path('DeadMoney.esm'), {}
    chal.kept = [(own, C.STAT, ('Locks Picked',)), (game, C.STAT, ('Computers Hacked',))]
    assert chal.write() is None
    quests = [rec for sig, rec in written if sig == 'QUST']
    assert builder.counts['CHAL kept'] == 1 and len(quests) == 1 and not [s for s, _ in written if s == 'FLST']
    assert pack_wstring(C.SOURCE_SCRIPT) in quests[0] and pack_wstring(C.SCRIPT) not in quests[0]
    assert b'FNV_Challenges_DeadMoney\0' in quests[0] and pack_wstring('TabRows') in quests[0]
    assert struct.pack('<I', builder.writer.derive_formid(C.SITE, 'rows')) in quests[0]
    assert struct.pack('<i', C.STAT_GROUPS.index(('Locks Picked',))) in quests[0]


def test_a_reward_script_becomes_a_self_fire_and_forget_spell():
    """The reward is one Script effect carrying the converted script, cast fire and forget on self; written once."""
    written = []
    builder = SimpleNamespace(counts=collections.Counter(), writer=_builder(written).writer,
                              scripts=SimpleNamespace(name=lambda scpt: 'X', vmad=lambda scpt: b'vmad'))
    fx = SE.ScriptEffects.__new__(SE.ScriptEffects)
    fx.builder, fx.made, fx.made_effects = builder, {}, {}
    fx.templates = ({b'DATA': bytes(152), b'ETYP': bytes(4)}, {b'ETYP': bytes(4)})
    assert fx.script_spell(0x15EAAA, 'FNV_RewardA') == fx.script_spell(0x15EAAA, 'FNV_RewardA')
    (_, mgef), (_, spel) = written
    assert dict(subrecords(mgef[24:]))[b'VMAD'] == b'vmad'
    cast, delivery = struct.unpack_from('<II', dict(subrecords(mgef[24:]))[b'DATA'], SE.CAST_AT)
    assert (cast, delivery) == (SE.FIRE_AND_FORGET, SE.DELIVERY['Self'])
    assert struct.unpack_from('<IIIfII', dict(subrecords(spel[24:]))[b'SPIT'])[4:] == (SE.FIRE_AND_FORGET, 0)


def test_challenge_commands_call_the_challenges_quest_on_fallout4(monkeypatch):
    """UnlockChallenge, RemoveRecurringFromChallenge and GetChallengeCompleted call F3NV_Challenges on the
    challenge's state global."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    src = ('scn T\nbegin ScriptEffectStart\n  UnlockChallenge NVChallengeBug\n  RemoveRecurringFromChallenge NVChallengeBug\n'
           '  if GetChallengeCompleted NVChallengeBug\n    player.RewardXP 5\n  endif\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ActiveMagicEffect', 'T')
    assert 'F3NV_Challenges.Unlock(NVChallengeBug)' in out and 'F3NV_Challenges.StopRecurring(NVChallengeBug)' in out
    assert 'F3NV_Challenges.Completed(NVChallengeBug)' in out
    assert 'GlobalVariable Property NVChallengeBug' in out and 'TODO' not in out


def test_increment_scripted_challenge_calls_the_counting_quest(monkeypatch):
    """IncrementScriptedChallenge counts the state global's challenge through the game's challenges quest."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    src = 'scn T\nbegin ScriptEffectStart\n  IncrementScriptedChallenge NVChallengeBug\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ActiveMagicEffect', 'T')
    assert f'{C.HUB_PROPERTY}.Scripted(NVChallengeBug)' in out and 'TODO' not in out
    assert f'F3NV_Challenges Property {C.HUB_PROPERTY}' in out


@pytest.mark.skipif(not (EXPORT / 'CHAL.txt').exists(), reason='needs the FalloutNV.esm export')
def test_census_of_falloutnv():
    """FalloutNV.esm's 105 challenges: all 105 counted (6 casino and Caravan games, 18 damage, 16 hits)."""
    recs = C.export_records(EXPORT, 'CHAL')
    how = [C.counting(r) for r in recs]
    assert len(recs) == 105 and sum(not isinstance(h, str) for h in how) == 105
    assert sum(not isinstance(h, str) and set(h[1]) <= set(C.GAME_STATS) and bool(h[1]) for h in how) == 6
    assert how.count((C.DAMAGE, ())) == 18
    assert sum(h[0] in C.HIT_KINDS for h in how if not isinstance(h, str)) == 16
