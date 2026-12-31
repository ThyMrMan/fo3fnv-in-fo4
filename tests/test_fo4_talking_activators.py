"""FNV talking activators on Fallout 4: line conditions, talking-as lists, the TACT record.

See: docs/fork/fo4_pipeline.md#talking-activators
"""
import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import conditions as C
from fo4_import.base.vmad import object_scripts
from fo4_import.spike.talking_activators import SCRIPT, Talkers, faction_members, greeters, pack_tact, speakers_of
from record_convert.base.plugin_reader import subrecords

RAMOS, BENNY, INTERCOM, LIST = 0x100, 0x200, 0x300, 0x900


def cond(func, p1=0, value=1.0, op=0x00):
    """A parsed FNV Subject condition."""
    return {'op_flags': op, 'value': value, 'func': func, 'p1': p1, 'p2': 0, 'run_on': 0, 'ref': 0, 'global': 0}


def outcome(conds, facts):
    """Whether `conds` (AND of OR groups) pass on a speaker whose GetIsID and IsInList results are `facts`."""
    def result(c):
        """One condition's outcome."""
        key = (c['func'], c['p1'])
        return C.compare(c, float(facts.get(key, 0.0)))
    return all(any(result(c) for c in group) for group in C.groups(conds))


def test_an_intercom_line_plays_through_the_talker_and_not_face_to_face():
    """GetIsID Ramos + talking through == 1: the talker in Ramos's list says it, Ramos himself does not."""
    form_map = {(C.TALKING_AS, RAMOS): LIST}
    conds = C.talking_through([cond('GetIsID', RAMOS), cond(C.THROUGH)], form_map)
    talker = {('IsInList', (C.TALKING_AS, RAMOS)): 1}
    ramos = {('GetIsID', RAMOS): 1, ('IsInList', (C.TALKING_AS, RAMOS)): 1}
    assert outcome(conds, talker) and not outcome(conds, ramos)


def test_a_face_to_face_line_stays_off_the_intercom():
    """GetIsID Benny + talking through == 0: Benny says it, his talker does not."""
    form_map = {(C.TALKING_AS, BENNY): LIST}
    conds = C.talking_through([cond('GetIsID', BENNY), cond(C.THROUGH, value=0.0)], form_map)
    assert outcome(conds, {('GetIsID', BENNY): 1, ('IsInList', (C.TALKING_AS, BENNY)): 1})
    assert not outcome(conds, {('IsInList', (C.TALKING_AS, BENNY)): 1})


def test_a_faction_line_plays_through_a_talker_speaking_as_a_member():
    """Tenpenny's intercom: GetInFaction guards + talking through == 1 plays for the talker in either guard's list,
    not for a guard in person, nor for a talker speaking as someone else."""
    guards = 0x19018
    form_map = {(C.TALKING_AS, RAMOS): LIST, (C.TALKING_AS, BENNY): LIST + 1, (C.TALKING_FACTION, guards): (RAMOS, BENNY)}
    conds = C.talking_through([cond('GetInFaction', guards), cond(C.THROUGH)], form_map)
    assert outcome(conds, {('IsInList', (C.TALKING_AS, BENNY)): 1})
    assert not outcome(conds, {('GetInFaction', guards): 1, ('IsInList', (C.TALKING_AS, RAMOS)): 1})
    assert not outcome(conds, {('IsInList', (C.TALKING_AS, 0x400)): 1})


def test_faction_members_group_the_spoken_as_actors_by_faction():
    """Each faction lists the actors in it, in FormID order."""
    recs = {RAMOS: {'FactionCount': '1', 'Faction[0].FormID': '00000050'},
            BENNY: {'FactionCount': '2', 'Faction[0].FormID': '00000050', 'Faction[1].FormID': '00000060'}}
    assert faction_members({BENNY, RAMOS}, recs.get) == {0x50: (RAMOS, BENNY), 0x60: (BENNY,)}


def test_a_line_naming_no_talked_through_actor_is_unchanged():
    """Without a talking-as list for the actor, the conditions stay as they are."""
    conds = [cond('GetIsID', BENNY), cond(C.THROUGH)]
    assert C.talking_through(conds, {}) == conds


def test_a_talker_speaking_as_one_actor_starts_in_its_list():
    """The list holds the actor's base, then the talkers that speak only as it."""
    talkers = Talkers.__new__(Talkers)
    talkers.made = {INTERCOM: (0x1300, '', (0,) * 6), INTERCOM + 1: (0x1301, '', (0,) * 6)}
    talkers.speaks_as = {INTERCOM: {RAMOS}, INTERCOM + 1: {RAMOS, BENNY}}
    assert talkers.members(RAMOS, {RAMOS: 0x1100}) == [0x1100, 0x1300]


def test_pairs_name_talkers_by_their_editor_ids():
    """scan_pairs' pairs map to {talker: {actors}}; a station is not a talker."""
    talkers = {INTERCOM: {'EditorID': 'HVIntercomUseless'}}
    pairs = {('hvintercomuseless', '00000100'), ('somestation', '00000200')}
    assert speakers_of(pairs, talkers) == {INTERCOM: {RAMOS}}


def _names(talker: int) -> str:
    """A raw FNV `GetIsID talker == 1` condition."""
    return (struct.pack('<B3xfHHI', 0, 1.0, C.FNV.index('GetIsID'), 0, talker) + bytes(12)).hex()


def test_a_talker_a_greeting_names_opens_it_unless_its_script_answers():
    """No script (the cathedral intercom) or one with no OnActivate block (President Eden's): the game's activation
    opened the talk. A script's own block does it itself; a line of another topic is no greeting."""
    talkers = {INTERCOM: {}, INTERCOM + 1: {'SCRI': '00000A01'}, INTERCOM + 2: {'SCRI': '00000A02'}, INTERCOM + 3: {}}
    lines = [{'ParentDIAL': dial, 'ConditionCount': '1', 'Condition[0].Raw': _names(talker)} for dial, talker in (
        ('000000c8', INTERCOM), ('000000C8', INTERCOM + 1), ('000000C8', INTERCOM + 2), ('000000D0', INTERCOM + 3))]
    scripts = [{'FormID': '00000A01', 'SCTX': 'scn EdenScript\nBegin OnLoad\nEnd\n;begin onactivate\n'},
               {'FormID': '00000A02', 'SCTX': 'scn Own\n\tbegin OnActivate\nEnd\n'}]
    assert greeters({'INFO': lines, 'SCPT': scripts}, talkers) == {INTERCOM, INTERCOM + 1}


def test_the_opening_script_joins_the_talkers_own():
    """A greeter's VMAD holds its own script, if any, then F3NV_Talker with the greeting's scene; a talker that is
    none, or a build without a greeting, keeps its own alone."""
    talkers, used = Talkers.__new__(Talkers), []
    talkers.greeters = {INTERCOM}
    talkers.builder = SimpleNamespace(counts=Counter(), scripts=SimpleNamespace(
        used=used, vmad=lambda scpt, extra=(): object_scripts([(f'S{scpt}', {}, {})] * bool(scpt) + list(extra))))
    opens = [(SCRIPT, {'Greeting': 0x5AFE5A}, {})]
    assert talkers.scripts(INTERCOM, {}, 0x5AFE5A) == object_scripts(opens)
    assert talkers.scripts(INTERCOM, {'SCRI': '00000007'}, 0x5AFE5A) == object_scripts([('S7', {}, {})] + opens)
    assert used == [SCRIPT, SCRIPT]
    own = object_scripts([('S7', {}, {})])
    assert talkers.scripts(INTERCOM + 1, {'SCRI': '00000007'}, 0x5AFE5A) == own
    assert talkers.scripts(INTERCOM, {'SCRI': '00000007'}, 0) == own and used == [SCRIPT, SCRIPT]


def test_a_talker_is_written_in_vanillas_order_with_its_voice():
    """EDID VMAD OBND FULL MODL PNAM FNAM VNAM, as vanilla's scripted intercoms."""
    rec = pack_tact(0x1300, 'FNV_X', 'Intercom', 'x.nif', (0,) * 6, b'v', 0x77)
    tags = [t for t, _ in subrecords(rec[24:])]
    assert tags == [b'EDID', b'VMAD', b'OBND', b'FULL', b'MODL', b'PNAM', b'FNAM', b'VNAM']


def test_the_talkers_voice_is_its_actors_when_they_share_one():
    """One shared actor voice wins; otherwise the talker's own VNAM."""
    talkers = Talkers.__new__(Talkers)
    talkers.builder = SimpleNamespace(npcs=SimpleNamespace(voices=SimpleNamespace(of=lambda v: v + 1)),
                                      counts=Counter())
    talkers.voices, talkers.speaks_as = {RAMOS: 0x50, BENNY: 0x60}, {INTERCOM: {RAMOS}, INTERCOM + 1: {RAMOS, BENNY}}
    assert talkers.voice(INTERCOM, {'VNAM': '00000070'}) == 0x51
    assert talkers.voice(INTERCOM + 1, {'VNAM': '00000070'}) == 0x71
