"""The layer 2 route sweep without a game: routes from the source model, and the case lines they become.

See: docs/fork/fo4_test_layers_plan.md#l2
"""
import struct
from collections import Counter
from types import SimpleNamespace

from tools.live import fo4_quest_plan as P
from tools.live import fo4_quest_routes as R
from tools.live import fo4_route_steps as S
from tools.live import fo4_stage_sweep as W
from tools.live import fo4_story_cases as C
from tools.validate.preflight.quest_source import (SourceGame, Setter, SourceInfo, decode_condition, find_fighting,
                                                    find_objectives, find_says, find_variables, line_needs)

#: Topics: greeting, a choice of it, top-level, the greeting's follow-up's, its choice, a choice followed by greeting.
GREET, ASK, TOP, MORE, END, PICK = 0x100, 0x200, 0x300, 0x400, 0x500, 0x600
#: The speaker's base and its placed reference.
SUNNY, SUNNY_REF = 0x50, 0x51


def stub(**fields) -> SimpleNamespace:
    """A source model of `fields`, with SourceGame's `switch`."""
    source = SimpleNamespace(**{'parents': {}, 'places': {}, 'ref_ids': {}, 'texts': [], 'stages': {}, 'space_ids': {},
                                'marked': Counter(), **fields})
    source.switch = lambda ref: SourceGame.switch(source, ref)
    return source


def is_sunny() -> tuple:
    """A decoded `GetIsID Sunny == 1` condition on the speaker."""
    return decode_condition(struct.pack('<B3xfH2xIII', 0, 1.0, 72, SUNNY, 0, 0))


#: `GetObjectiveCompleted Q 10 == 1` (quest Q is 0x90), as a CTDA.
OBJECTIVE_10 = struct.pack('<B3xfH2xIII', 0, 1.0, 420, 0x90, 10, 0)


def routes(monkeypatch) -> R.Routes:
    """Routes over a source where Sunny's greeting (once objective 10 is done) offers ASK, whose line sets a
    stage, beside a top-level line."""
    infos = {1: SourceInfo(1, GREET, 0, [is_sunny(), decode_condition(OBJECTIVE_10)], [ASK, PICK], [],
                           raw=(b'', OBJECTIVE_10), follow_ups=(4,)),
             8: SourceInfo(8, TOP, 0, [is_sunny()], [GREET], []),
             6: SourceInfo(6, GREET, 0, [is_sunny()], [], []),
             7: SourceInfo(7, PICK, 0, [is_sunny()], [], [], follow_ups=(6,)),
             2: SourceInfo(2, ASK, 0, [is_sunny()], [], []),
             3: SourceInfo(3, TOP, 0, [is_sunny()], [], []),
             4: SourceInfo(4, MORE, 0, [is_sunny()], [END], []),
             5: SourceInfo(5, END, 0, [is_sunny()], [], [])}
    source = stub(
        infos=infos, dials={GREET: ('GREETING', 0, 0), ASK: ('Ask', 0, 0), TOP: ('Top', 0, R.TOP_LEVEL),
                            MORE: ('More', 0, 0), END: ('End', 0, 0), PICK: ('Pick', 0, 0)},
        external_topics=set(), disabled={0x72}, prompts={2: 'Teach me.', 5: 'Sure.', 7: 'Enough.'},
        topic_names={TOP: 'Anything new?'},
        display_names={SUNNY: 'Sunny Smiles'}, placed={SUNNY: [SUNNY_REF], 0x70: [0x71], 0x74: [0x75]},
        quest_fids={0x90: 'Q'}, places={0x71: (0x80, 0x81, -68198.0, 5050.9, False),
                                         0x75: (0x80, 0x82, -68000.0, 5900.0, False)},
        space_ids={0x80: 'WastelandNV'}, parents={0x71: 0x72}, script_fids={'triggerscript': 0x60, 'targetscript': 0x61},
        fighting_sites=[Setter('script', 'TriggerScript', 'OnTriggerEnter player', '', 'fighting')], variables={})
    monkeypatch.setattr(R, 'script_bases', lambda export_dir: {0x60: {0x70: ('ACTI', '')},
                                                             0x61: {0x74: ('MISC', 'Bottle')}})
    return R.Routes(source, 'export')


def test_a_line_is_reached_by_its_speaker_and_the_prompts_from_the_greeting(monkeypatch):
    """A greeting line needs only the talk; a line its greeting offers, that line's prompt; a top-level line,
    its topic's name; each with the speaker its GetIsID allows."""
    found = routes(monkeypatch)
    assert found.line('00000001') == {'refs': ['00000051'], 'disabled': False, 'name': 'Sunny Smiles',
                                      'prompts': [], 'needs': [('completed', 'q', 10)], 'near': [],
                                      'path': ['00000001'], 'intros': ['Teach me.', 'Enough.']}
    assert found.line('00000002')['prompts'] == ['Teach me.']
    assert found.line('00000003')['prompts'] == ['Anything new?']


def test_a_way_needs_the_objectives_its_lines_test(monkeypatch):
    """The greeting's choice wants its objective; a top-level line, none."""
    found = routes(monkeypatch)
    assert (found.line('00000002')['needs'], found.line('00000003')['needs']) == ([('completed', 'q', 10)], [])


def test_of_the_ways_as_short_the_one_needing_least_is_taken(monkeypatch):
    """Moira's reports: two openers of one greeting offer the line; the one wanting objective 10 comes first, the
    other wants nothing and is taken.
    See: docs/fork/fo4_test_layers_plan.md#fewest-needs
    """
    found = routes(monkeypatch)
    infos = found.source.infos
    infos.clear()
    infos.update({1: SourceInfo(1, GREET, 0, [is_sunny()], [PICK], [], raw=(b'',)),
                  2: SourceInfo(2, PICK, 0, [decode_condition(OBJECTIVE_10)], [ASK], [], raw=(OBJECTIVE_10,)),
                  3: SourceInfo(3, PICK, 0, [is_sunny()], [ASK], [], raw=(b'',)),
                  4: SourceInfo(4, ASK, 0, [is_sunny()], [], [], raw=(b'',))})
    found.source.prompts.update({2: 'The food.', 3: 'The rads.', 4: 'It hurts.'})
    prompts, needs, _path = R.Routes(found.source, 'export').way(infos[4], {SUNNY})
    assert needs == [] and prompts == ['The rads. || The food.', 'It hurts.']


def variable_test(op: int, value: float) -> bytes:
    """CTDA `GetQuestVariable Q.done <op> value`, `op` its type byte."""
    return struct.pack('<B3xfH2xIII', op, value, 79, 0x90, 17, 0)


def reports(monkeypatch, *rows) -> R.Routes:
    """Routes over lines (topic, raw conditions, choices, result), numbered from 1, of a quest Q with a `done`."""
    source = routes(monkeypatch).source
    source.infos.clear()
    source.infos.update({fid: SourceInfo(fid, dial, 0, [decode_condition(raw) for raw in raws], choices, [],
                                         raw=tuple(raws), result=result)
                         for fid, (dial, raws, choices, result) in enumerate(rows, 1)})
    source.prompts.update({fid: 'Line %d.' % fid for fid in source.infos})
    source.variables = {('q', 17): 'done', ('q', 18): 'food'}
    return R.Routes(source, 'export')


def test_a_variable_a_line_on_the_way_sets_is_not_set_first(monkeypatch):
    """MS03 34: the opener wants 2 and its result sets 3, which the report wants: only 2 is needed, though an opener
    of another job, that needs its own variable, offers the report too; an opener that sets another number clashes.
    See: docs/fork/fo4_test_layers_plan.md#set-on-the-way
    """
    food = struct.pack('<B3xfH2xIII', 0, 3.0, 79, 0x90, 18, 0)
    found = reports(monkeypatch, (GREET, (), [PICK], ''), (PICK, (food,), [ASK], ''),
                    (PICK, (variable_test(0, 2.0),), [ASK], 'Set Q.done to 3'),
                    (PICK, (), [ASK], 'if x\nSet Q.done to 3\nendif\nSet Q.done to 4'),
                    (ASK, (variable_test(0, 3.0),), [], ''))
    _prompts, needs, path = found.way(found.source.infos[5], set())
    assert [info.fid for info in path] == [1, 3, 5] and needs == [('variable', 'q', 'done', 2.0)]
    assert found.clash([found.source.infos[i] for i in (1, 4, 5)]) == 1


def test_the_first_of_the_numbers_a_line_takes_is_needed():
    """`done == 1 OR done == 2`: 1; an OR with a range is no need."""
    names = {0x90: 'Q'}, {('q', 17): 'done'}
    either, above = (variable_test(1, 1.0), variable_test(0, 2.0)), (variable_test(1, 1.0), variable_test(0x40, 4.0))
    lines = [SourceInfo(9, TOP, 0, [decode_condition(raw) for raw in raws], [], [], raw=raws) for raws in (either, above)]
    assert [line_needs(line, *names) for line in lines] == [[('variable', 'q', 'done', 1.0)], []]


def test_an_objective_is_set_by_a_setobjective_without_a_zero_flag():
    """`SetObjectiveCompleted VCG02 10 1` sets it, block and all; a 0 flag clears one."""
    text = 'Begin OnHitWith\r\nSetObjectiveCompleted VCG02 10 1\r\nSetObjectiveDisplayed VCG02 20 0\r\nEnd'
    assert [(need, block) for need, _raw, block in find_objectives(text)] == [(('completed', 'vcg02', 10),
                                                                               'OnHitWith')]


def test_a_quest_variable_a_line_tests_is_a_need_set_by_its_set_lines():
    """Ringo's Powder Gangers line wants `GetQuestVariable VFreeformGoodsprings 17 == 1` (bKnowRingoHiding); Trudy's
    `set VFreeformGoodsprings.bKnowRingoHiding to 1` sets it. With no site to play, the case notes the mirror global unmet, then sets property and global."""
    raw = struct.pack('<B3xfH2xIII', 0, 1.0, 79, 0x90, 17, 0)
    info = SourceInfo(9, TOP, 0, [decode_condition(raw)], [], [], raw=(raw,))
    need = ('variable', 'q', 'bknowringohiding', 1.0)
    assert line_needs(info, {0x90: 'Q'}, {('q', 17): 'bKnowRingoHiding'}) == [need]
    text = 'set Q.bKnowRingoHiding to 1 ; Trudy told the player\r\nset Q.nCount to nCount + 1'
    assert [found for found, _raw, _block in find_variables(text)] == [need]
    talk = dict(TALK, live=True, route=dict(TALK['route'], needs=[{'need': 'variable Q bKnowRingoHiding 1',
                                                                   'by': []}]))
    done = 'GetGlobalValue TES4QVar_Q_bKnowRingoHiding == 1'
    assert S.need_steps([('talk', talk)]) == ['unmet expect ' + done,
                                              'unless %s | check run setpqv FNV_Q bKnowRingoHiding 1' % done,
                                              'unless %s | check run set TES4QVar_Q_bKnowRingoHiding to 1' % done]


def test_a_scripts_say_sites_keep_their_block():
    """A SayTo in OnTriggerEnter player is a site; a commented one isn't."""
    text = 'BEGIN OnTriggerEnter player\r\n\tSunnyREF.SayTo Player VCG02SunnyBark\r\n;\tSunnyREF.Say VCG02Other\r\nEND'
    assert [(words, block) for words, _raw, block in find_says(text)] == [(('player', 'vcg02sunnybark'),
                                                                          'OnTriggerEnter player')]


def test_an_objective_a_talk_needs_is_set_first_by_its_site_else_from_the_console():
    """The bottles shot until objective 10 is done (VCG02TargetSCRIPT's OnHitWith, at 3 hits); its mirror global
    checked, the objective and global set when still 0; then Sunny's talk."""
    bottles = {'kind': 'object script', 'script': 'TargetScript', 'live': True,
               'route': {'step': 'shoot', 'refs': ['00000071', '00000072']}}
    talk = dict(TALK, live=True, route=dict(TALK['route'], needs=[{'need': 'completed Q 10', 'by': [bottles]}]))
    lines = S.stage_lines('FalloutNV.esm', quest({25: [talk]}), quest({25: [talk]})['stages'][0], set())
    steps = [line.split(' | ', 1)[1].rsplit(' | ', 1)[0].removeprefix('check ') for line in lines
             if line.startswith('unless')]
    unset = 'unless GetGlobalValue TES4ObjDone_Q_10 == 1 | check run '
    done = 'unless GetGlobalValue TES4ObjDone_Q_10 == 1 | check '
    assert steps[:7] == [done + 'walk 30 {FalloutNV.esm:00000071} 600', done + 'shoot 1 {FalloutNV.esm:00000071}',
                         done + 'shoot 1 {FalloutNV.esm:00000072}', 'until 10 GetGlobalValue TES4ObjDone_Q_10 == 1',
                         unset + 'setobjectivecompleted FNV_Q 10 1', unset + 'set TES4ObjDone_Q_10 to 1',
                         'run player.moveto {FalloutNV.esm:00000051}']


def test_a_line_an_objective_needs_is_said_in_a_talk_of_its_own_first():
    """Sunny's "Enough." sets the objective her "Teach me." greeting wants: two talks, "Enough." first, skipped
    once the objective is done."""
    first = dict(TALK, info='00000007', live=True, route=dict(TALK['route'], prompts=['Enough.'], near=[['Enough.']]))
    talk = dict(TALK, live=True, route=dict(TALK['route'], needs=[{'need': 'completed Q 10', 'by': [first]}]))
    guard = 'unless GetGlobalValue TES4ObjDone_Q_10 == 1 | check '
    steps = [s.removeprefix(guard) for s in talk_steps([talk])]
    assert [s for s in steps if s.startswith('steer')] == [STEER + 'Enough.', STEER + 'Teach me.']
    assert steps.count('bye') == 2 and guard + STEER + 'Enough.' in talk_steps([talk])


def test_a_follow_up_is_said_on_from_the_line_it_follows(monkeypatch):
    """A follow-up needs no pick; its choice needs its prompt."""
    found = routes(monkeypatch)
    assert (found.line('00000004')['prompts'], found.line('00000005')['prompts']) == ([], ['Sure.'])


def test_a_greeting_line_said_as_a_follow_up_is_reached_both_ways(monkeypatch):
    """A greeting line some line follows up: greeted, else that line picked."""
    route = routes(monkeypatch).line('00000006')
    assert (route['prompts'], route['near'][0]) == ([], ['Enough.'])


def test_a_line_is_near_the_prompts_that_bring_back_the_topic_list(monkeypatch):
    """Ringo's first greeting offers only its own choices; its answer with none brings back the topic list, where the
    wanted prompt is: the answer is one pick from it. A Goodbye answer ends the talk, so it isn't near."""
    infos = {1: SourceInfo(1, GREET, 0, [is_sunny()], [ASK, PICK], []),
             4: SourceInfo(4, PICK, 0, [is_sunny()], [], [], flags=R.INFO_GOODBYE),
             2: SourceInfo(2, ASK, 0, [is_sunny()], [], []), 3: SourceInfo(3, TOP, 0, [is_sunny()], [], [])}
    source = stub(
        infos=infos, dials={GREET: ('GREETING', 0, 0), ASK: ('Ask', 0, 0), TOP: ('Top', 0, R.TOP_LEVEL),
                            PICK: ('Pick', 0, 0)},
        external_topics=set(), disabled=set(), prompts={2: 'Not an enemy.', 4: 'Bye.'}, topic_names={TOP: 'Anything new?'},
        display_names={}, placed={SUNNY: [SUNNY_REF]}, quest_fids={}, script_fids={}, variables={})
    monkeypatch.setattr(R, 'script_bases', lambda export_dir: {})
    route = R.Routes(source, 'export').line('00000003')
    assert (route['prompts'], route['near']) == (['Anything new?'], [['Anything new?'], ['Not an enemy.']])
    assert route['intros'] == ['Not an enemy.', 'Bye.']


def test_a_line_is_near_the_prompt_that_adds_its_topic(monkeypatch):
    """Festus greets with "Pleased to meetcha." alone, whose answer has "Star Info." in its Add Topics list: that
    prompt leads to it. His card machine is not persistent, so a talk goes to its cell first.
    See: docs/fork/fo4_test_layers_plan.md#added-topics
    """
    infos = {1: SourceInfo(1, GREET, 0, [is_sunny()], [ASK], []),
             2: SourceInfo(2, ASK, 0, [is_sunny()], [], [], adds=(MORE,)),
             3: SourceInfo(3, MORE, 0, [is_sunny()], [], [])}
    source = stub(
        infos=infos, dials={GREET: ('GREETING', 0, 0), ASK: ('Ask', 0, 0), MORE: ('More', 0, 0)},
        external_topics={MORE}, disabled=set(), prompts={2: 'Pleased to meetcha.', 3: 'Star Info.'}, topic_names={},
        display_names={}, placed={SUNNY: [SUNNY_REF]}, quest_fids={}, script_fids={}, variables={},
        places={SUNNY_REF: (0, 0x81, 0.0, 0.0, False)}, space_ids={0x81: 'SSHQ'})
    monkeypatch.setattr(R, 'script_bases', lambda export_dir: {})
    route = R.Routes(source, 'export').line('00000003')
    assert route['near'] == [['Star Info.'], ['Pleased to meetcha.']]
    steps = S.route_steps('FalloutNV.esm', 'talk', {'info': '00000003', 'route': route})
    assert steps[:4] == ['run coc FNV_SSHQ', 'wait 2', 'ready 120', 'run player.moveto {FalloutNV.esm:00000051}']


def test_a_conditioned_prompt_also_offers_its_topics_other_lines(monkeypatch):
    """Three Dog's "Whatever you say." prompt shows only past MQ03; before, the topic's unprompted line lists the
    topic's name, so a choice step takes either. Another speaker's line of the topic adds nothing.
    See: docs/fork/fo4_test_layers_plan.md#shown-prompts
    """
    other = decode_condition(struct.pack('<B3xfH2xIII', 0, 1.0, 72, 0x99, 0, 0))
    infos = {1: SourceInfo(1, TOP, 0, [is_sunny()], [ASK], []), 2: SourceInfo(2, ASK, 0, [is_sunny()], [], []),
             3: SourceInfo(3, ASK, 0, [is_sunny()], [], []), 4: SourceInfo(4, ASK, 0, [other], [], [])}
    source = stub(
        infos=infos, dials={ASK: ('Ask', 0, 0), TOP: ('Top', 0, R.TOP_LEVEL)}, external_topics=set(),
        disabled=set(), prompts={2: 'Whatever you say.', 4: 'Not mine.'},
        topic_names={TOP: 'Hi.', ASK: 'Whatever you want.'}, display_names={}, placed={SUNNY: [SUNNY_REF]},
        quest_fids={}, script_fids={}, variables={})
    monkeypatch.setattr(R, 'script_bases', lambda export_dir: {})
    assert R.Routes(source, 'export').line('00000002')['prompts'] == ['Hi.', 'Whatever you say. || Whatever you want.']


def test_the_switch_of_a_speaker_is_what_starts_disabled_above_it():
    """Itself, its parent's parent, or nothing; parents naming each other end."""
    source = stub(disabled={0x10, 0x23}, parents={0x21: 0x22, 0x22: 0x23, 0x31: 0x32, 0x32: 0x31})
    assert [source.switch(ref) for ref in (0x10, 0x21, 0x31, 0x40)] == [0x10, 0x23, 0, 0]


def test_a_speaker_that_starts_off_is_switched_on_before_the_talk():
    """By the stage the story does it with, then by the console on its enable parent; each only while off.
    See: docs/fork/fo4_test_layers_plan.md#speakers-off
    """
    stage = {'kind': 'stage', 'live': True, 'quest': 'MS08', 'stage': 4}
    route = dict(TALK['route'], disabled=True, enable='00000072', enabled_by=[stage])
    steps = talk_steps([dict(TALK, live=True, route=route)])
    on = 'unless {FalloutNV.esm:00000051}.GetDisabled == 0 | '
    assert steps[:4] == [on + 'check run setstage FNV_MS08 4', on + 'check wait %d' % S.SETTLE_SECONDS,
                         on + 'check run {FalloutNV.esm:00000072}.enable', 'run player.moveto {FalloutNV.esm:00000051}']


def test_a_talk_goes_to_the_copy_of_a_speaker_quest_markers_point_at(monkeypatch):
    """Yes Man's first copy is a tiny one under the Lucky 38; 25 markers point at the one that starts off.
    See: docs/fork/fo4_test_layers_plan.md#marked-speakers
    """
    found = routes(monkeypatch)
    found.source.placed[SUNNY], found.source.disabled = [0x52, SUNNY_REF, 0x53], {0x53}
    assert found.line_route('00000003')['refs'] == ['00000052', '00000051', '00000053']
    found.source.marked.update({0x53: 25, SUNNY_REF: 1})
    assert found.line_route('00000003')['refs'] == ['00000053', '00000051']
    del found.source.marked[SUNNY_REF]
    route = found.line_route('00000003')
    assert (route['refs'], route['disabled'], route['enable']) == (['00000053'], True, '00000053')


def test_a_topic_named_as_its_editor_id_is_never_picked(monkeypatch):
    """MQ01LyonsPrideA2's name is its EditorID, the editor's placeholder: no way picks it; a named sibling stays.
    See: docs/fork/fo4_test_layers_plan.md#placeholder-topics
    """
    infos = {1: SourceInfo(1, TOP, 0, [is_sunny()], [], []), 2: SourceInfo(2, ASK, 0, [is_sunny()], [], [])}
    source = stub(
        infos=infos, dials={TOP: ('Placeholder', 0, R.TOP_LEVEL), ASK: ('Named', 0, R.TOP_LEVEL)},
        external_topics=set(), disabled=set(), prompts={}, topic_names={TOP: 'Placeholder', ASK: 'Hello there.'},
        display_names={}, placed={SUNNY: [SUNNY_REF]}, quest_fids={}, script_fids={}, variables={})
    monkeypatch.setattr(R, 'script_bases', lambda export_dir: {})
    found = R.Routes(source, 'export')
    assert (found.line('00000001')['prompts'], found.line('00000002')['prompts']) == (None, ['Hello there.'])


def in_cell(cell: int, comparison: float = 1.0) -> tuple:
    """A decoded `GetInCell <cell> == comparison` condition on the speaker."""
    return decode_condition(struct.pack('<B3xfH2xIII', 0, comparison, 67, cell, 0, 0))


def test_a_way_whose_greeting_wants_a_cell_is_talked_in_that_cell(monkeypatch):
    """Doctor Li at MQ05 80: her greeting with choices wants `GetInCell TaftTunnel02 == 1`; the one elsewhere
    (`== 0`) has none. The route keeps the cell; the talk goes there and brings her to the player.
    See: docs/fork/fo4_test_layers_plan.md#talk-cell
    """
    infos = {1: SourceInfo(1, GREET, 0, [in_cell(0x99), is_sunny()], [ASK], []),
             9: SourceInfo(9, GREET, 0, [in_cell(0x99, 0.0), is_sunny()], [], []),
             2: SourceInfo(2, ASK, 0, [is_sunny()], [], [])}
    source = stub(
        infos=infos, dials={GREET: ('GREETING', 0, 0), ASK: ('Ask', 0, 0)}, external_topics=set(), disabled=set(),
        prompts={2: 'Excuse me?'}, topic_names={}, display_names={SUNNY: 'Doctor Li'}, placed={SUNNY: [SUNNY_REF]},
        quest_fids={}, script_fids={}, variables={}, space_ids={0x99: 'TaftTunnel02'})
    monkeypatch.setattr(R, 'script_bases', lambda export_dir: {})
    found = R.Routes(source, 'export')
    route = found.line('00000002')
    assert (route['prompts'], route['cell']) == (['Excuse me?'], 'FNV_TaftTunnel02')
    assert 'cell' not in found.line('00000009')
    steps = S.route_steps('Fallout3.esm', 'talk', {'info': '00000002', 'route': route})
    assert steps[:4] == ['run coc FNV_TaftTunnel02', 'wait 2', 'ready 120', 'run {Fallout3.esm:00000051}.moveto player']


def test_a_talk_steers_to_its_line_by_the_nearest_prompts():
    """One steer: the prompts saying the line, and `-` as its greeting says it too, then the guides, nearest first."""
    setter = dict(TALK, route=dict(TALK['route'], prompts=[], near=[['Enough.'], ['Sure.', 'Enough.'], ['Okay.']]))
    steps = S.route_steps('FalloutNV.esm', 'talk', setter)
    assert steps.count('bye') == 1
    assert [s for s in steps if s.startswith('steer')] == [STEER + 'Enough. || - >> Sure. || Okay.']


def test_the_replies_to_a_greeting_are_the_last_guides():
    """Tried after the prompts leading to the line; none when a greeting may say the line itself.
    See: docs/fork/fo4_test_layers_plan.md#greeting-replies
    """
    near = {'near': [['Enough.'], ['Sure.']], 'intros': ['Nice curtains.', 'Sure.']}
    for prompts, guides in ((['Enough.'], 'Enough. >> Sure. || Nice curtains.'), ([], 'Enough. || - >> Sure.')):
        steps = S.route_steps('FalloutNV.esm', 'talk', dict(TALK, route=dict(TALK['route'], prompts=prompts, **near)))
        assert [s for s in steps if s.startswith('steer')] == [STEER + guides]


def test_an_object_scripts_route_is_the_players_part_only(monkeypatch):
    """A trigger the player walks into gets the trigger step, the placed references, the cell to load (not
    persistent) and the disabled enable parent to enable; one another actor must enter gets no step, its actor."""
    found = routes(monkeypatch)
    assert found.script('TriggerScript', 'OnTriggerEnter player') == {
        'step': 'trigger', 'refs': ['00000071'], 'bases': ['00000070'], 'name': '',
        'goto': {'world': 'FNV_WastelandNV', 'x': -17, 'y': 1}, 'enable': '00000072'}
    assert found.script('TriggerScript', 'OnTrigger SunnyREF') == {'step': None, 'refs': ['00000071'],
                                                                  'bases': ['00000070'], 'name': '', 'actor': 'SunnyREF'}


def test_the_bottles_wait_for_their_enabler_said_in_a_trigger():
    """Stage 25's talk needs objective 10, set by shooting the bottles, whose enable parent Sunny's bark enables,
    a bark only her trigger says: walk into the trigger, shoot, then talk; a trigger Sunny enters is waited for."""
    trigger = {'kind': 'object script', 'script': 'PatrolTrigger', 'live': True,
               'route': {'step': 'trigger', 'refs': ['00000073']}}
    bark = {'kind': 'info', 'info': '00000008', 'live': True, 'route': {'refs': ['00000051'], 'prompts': None,
                                                                         'said_by': [trigger]}}
    bottles = {'kind': 'object script', 'script': 'TargetScript', 'live': True,
               'route': {'step': 'shoot', 'refs': ['00000071'], 'enable': '00000072', 'enabled_by': [bark]}}
    talk = dict(TALK, live=True, route=dict(TALK['route'], needs=[{'need': 'completed Q 10', 'by': [bottles]}]))
    steps = talk_steps([talk])
    done = 'unless GetGlobalValue TES4ObjDone_Q_10 == 1 | check '
    assert steps[:4] == [done + 'run player.moveto {FalloutNV.esm:00000073}', done + 'walk 30 {FalloutNV.esm:00000073}',
                         done + 'walk 30 {FalloutNV.esm:00000071} 600', done + 'shoot 1 {FalloutNV.esm:00000071}']
    patrol = {'kind': 'object script', 'script': 'PatrolTrigger', 'live': True,
              'route': {'step': None, 'refs': ['00000073'], 'actor': 'SunnyREF'}}
    assert S.candidates(quest({}), [patrol, bark], set()) == [('trigger', trigger), ('wait', patrol)]


def test_fighting_is_turned_on_by_enableplayercontrols_unless_its_third_flag_is_0():
    """All 1s and a bare call enable fighting; `0 0 0 0 1` doesn't."""
    text = ('Begin OnTriggerEnter player\r\nEnablePlayerControls 1 1 1 1 1 1\r\nEnablePlayerControls\r\n'
            'EnablePlayerControls 0 0 0 0 1\r\n;EnablePlayerControls\r\nEnd')
    assert [block for _raw, block in find_fighting(text)] == ['OnTriggerEnter player'] * 2


def test_a_shot_needs_the_nearest_trigger_turning_fighting_on(monkeypatch):
    """The bottles' route keeps the route of the trigger enabling fighting in their world; another world's is
    none."""
    controls = routes(monkeypatch).script('TargetScript', 'OnHitWith')['controls']
    assert controls == {'step': 'trigger', 'refs': ['00000071'], 'bases': ['00000070'], 'name': '',
                        'goto': {'world': 'FNV_WastelandNV', 'x': -17, 'y': 1}, 'enable': '00000072',
                        'script': 'TriggerScript', 'block': 'OnTriggerEnter player'}
    assert R.gap((0x80, 1, 0.0, 0.0, False), (0x83, 1, 0.0, 0.0, False)) == float('inf')


def test_a_chain_turns_fighting_on_once_right_after_its_load(tmp_path):
    """A later quest's shot needs the trigger: the first case walks into it after `load`, before any quest."""
    trigger = {'step': 'trigger', 'refs': ['00000071'], 'goto': {'world': 'FNV_WastelandNV', 'x': -17, 'y': 1},
               'script': 'TriggerScript', 'block': 'OnTriggerEnter player'}
    shot = {'kind': 'object script', 'script': 'TargetScript',
            'route': {'step': 'shoot', 'refs': ['00000075'], 'controls': trigger}}
    first, second = quest({10: []}) | {'source': 'A', 'fo4': 'FNV_A'}, quest({5: [shot]}) | {'source': 'B'}
    W.write_sweep({'game': 'FalloutNV.esm', 'quests': [first, second]}, tmp_path, 'f3nvtest_start', ['a', 'b'],
                  False, True, True)
    lines = (tmp_path / 'q_01_A.f4test').read_text(encoding='utf-8').splitlines()
    assert lines[2:10] == ['load f3nvtest_start', W.SURVIVE, W.SETTLE, '# controls: TriggerScript OnTriggerEnter player',
                          'check run cow FNV_WastelandNV -17 1 | controls: TriggerScript',
                          'check wait 2 | controls: TriggerScript', 'check ready 120 | controls: TriggerScript',
                          'check run player.moveto {FalloutNV.esm:00000071} | controls: TriggerScript']
    assert '# controls' not in (tmp_path / 'q_02_B.f4test').read_text(encoding='utf-8')


def test_opening_lines_follow_every_load(tmp_path):
    """New Vegas's side quests stop VCG04 first, whose box comes up on leaving Goodsprings; again at each new load."""
    entry = quest({10: [], 20: []}) | {'source': 'A', 'fo4': 'FNV_A'}
    entry['stages'][0]['stops'] = True
    W.write_sweep({'game': 'FalloutNV.esm', 'quests': [entry]}, tmp_path, 'f3nvtest_start', ['a'], False, True,
                  opening=('run stopquest FNV_VCG04',))
    lines = (tmp_path / 'q_A.f4test').read_text(encoding='utf-8').splitlines()
    loads = [i for i, line in enumerate(lines) if line.startswith('load ')]
    assert len(loads) == 2 and all(lines[i + 3] == 'run stopquest FNV_VCG04' for i in loads)


def test_an_enabling_step_of_a_guarded_talk_keeps_its_own_condition():
    """Walter Phebus (VMS25 29): `check unless ...` is no step, so he stayed off and nobody was there to talk to."""
    talk = {'ref': '00000061', 'name': 'Walter', 'cell': '', 'near': [], 'intros': [], 'greeted': True, 'infos': [],
            'needs': '', 'skip': 'GetStage FNV_Q >= 5', 'enable': S.enabling('FalloutNV.esm', {'refs': ['00000061'],
                                                                                            'enable': '00000061'})}
    steps = S.conversation_steps('FalloutNV.esm', talk)
    on = '{FalloutNV.esm:00000061}.GetDisabled == 0'
    assert steps[0] == 'unless GetStage FNV_Q >= 5 | unless %s | check run {FalloutNV.esm:00000061}.enable' % on
    assert steps[1] == 'unless GetStage FNV_Q >= 5 | check run player.moveto {FalloutNV.esm:00000061}'


def test_a_temporary_targets_cell_is_loaded_before_its_step():
    """The bottles (not persistent, cell -17,1 of WastelandNV): cow there, wait for the load, walk near, shoot."""
    route = {'step': 'shoot', 'refs': ['00000071'], 'goto': {'world': 'FNV_WastelandNV', 'x': -17, 'y': 1}}
    assert S.route_steps('FalloutNV.esm', 'shoot', {'route': route}) == [
        'run cow FNV_WastelandNV -17 1', 'wait 2', 'ready 120', 'walk 30 {FalloutNV.esm:00000071} 600',
        'shoot 1 {FalloutNV.esm:00000071}']


def quest(setters_by_stage: dict, starts=()) -> dict:
    """A plan quest Q (FO4 FNV_Q) whose stages have these setters, all live."""
    return {'source': 'Q', 'fo4': 'FNV_Q', 'built': True, 'starts': list(starts), 'start_enabled': False,
            'started': bool(starts),
            'stages': [{'stage': n, 'reached': True, 'built': True,
                        'setters': [dict(s, live=True) for s in setters]} for n, setters in setters_by_stage.items()]}


TALK = {'kind': 'info', 'info': '00000002',
        'route': {'refs': ['00000051'], 'name': 'Sunny Smiles', 'prompts': ['Teach me.'], 'near': [['Teach me.']]}}
#: A steer step of Sunny's talk, up to its prompts.
STEER = 'steer 20 {FalloutNV.esm:00000051} '


def test_a_stage_set_by_a_line_is_talked_to_then_checked_with_setstage_after():
    """A line's stage: moveto, wait, look, talk, steer, hear (each soft, skipped once the stage is done), a bye that
    is never skipped, the stage checked, a setstage that keeps the case going; the same line setting a later stage is waited for, a
    stage with no route is a gap."""
    q = quest({10: [TALK], 20: [TALK], 30: [{'kind': 'object script', 'script': 'X', 'route': {'step': None}}]})
    lines = C.parse('\n'.join(['case Q'] + [line for e in q['stages'] for line in
                                            S.stage_lines('FalloutNV.esm', q, e, set())] + ['end']), {})
    guarded = [rest.split(' | ') if verb == 'unless' else ['', rest.split(' | ')[0]] for _n, verb, rest in lines[0].steps
               if verb == 'unless' or rest.startswith('bye | ')]
    assert [g[0] for g in guarded[:8]] == ['GetStageDone FNV_Q 10 == 1'] * 7 + ['']
    steps = [g[1].removeprefix('check ') for g in guarded]
    assert steps[:8] == ['run player.moveto {FalloutNV.esm:00000051}', 'wait 5',
                         'look {FalloutNV.esm:00000051}', 'talk 30 {FalloutNV.esm:00000051} Sunny Smiles',
                         'look {FalloutNV.esm:00000051}', STEER + 'Teach me.',
                         'heard 60 Sunny Smiles 00000002', 'bye']
    before = set()
    kinds = [S.ROUTE.match(S.stage_lines('FalloutNV.esm', q, e, before)[0]).group(1) for e in q['stages']]
    assert kinds == ['talk', 'wait', 'gap']


TRUDY = {'kind': 'info', 'info': '00000003', 'live': True,
         'route': {'refs': ['00000061'], 'disabled': True, 'name': 'Trudy', 'prompts': [],
                   'enabled_by': [dict(TALK, live=True)]}}


def test_a_line_whose_speaker_starts_disabled_is_tried_last():
    """Trudy (disabled until VCG02 ends) after Sunny, for VCG02's end."""
    sunny = dict(TALK, live=True)
    assert S.candidates(quest({}), [TRUDY, sunny], set()) == [('talk', sunny), ('talk', TRUDY)]


def talk_steps(completes: list) -> list:
    """The checked steps of quest Q's completion block over `completes`."""
    lines = S.complete_lines('FalloutNV.esm', quest({}) | {'completes': completes}, set())
    return ['bye' if line.startswith('check bye | ') else
            line.split(' | ', 1)[1].rsplit(' | ', 1)[0].removeprefix('check ') for line in lines
            if line.startswith(('unless', 'check bye | '))][:-1]


def test_a_disabled_speaker_is_enabled_first_by_the_line_that_enables_her():
    """Sunny's line enables Trudy: talk to Sunny (unless Trudy is enabled already), wait for Trudy, then talk to
    her."""
    steps = talk_steps([TRUDY, dict(TRUDY, info='00000009')])
    enabled = 'unless {FalloutNV.esm:00000061}.GetDisabled == 0 | check '
    assert steps[5:8] == [enabled + STEER + 'Teach me.', enabled + 'heard 60 Sunny Smiles 00000002', 'bye']
    assert steps[8:10] == ['until 60 {FalloutNV.esm:00000061}.GetDisabled == 0',
                          'run player.moveto {FalloutNV.esm:00000061}']
    assert steps[-3:] == ['heard 60 Trudy 00000003,00000009', 'bye', 'until 10 GetQuestCompleted FNV_Q == 1']


def test_lines_of_one_speaker_share_one_conversation():
    """Two of Sunny's lines: one talk, either prompt, either line heard."""
    other = dict(TALK, info='00000004', live=True, route=dict(TALK['route'], prompts=['Enough.'], near=[['Enough.']]))
    steps = talk_steps([dict(TALK, live=True), other])
    assert steps.count('bye') == 1 and STEER + 'Teach me. || Enough.' in steps
    assert 'heard 60 Sunny Smiles 00000002,00000004' in steps


def test_a_kill_route_kills_every_carrier():
    """A death count (VCG02's three geckos) wants every carrier dead, each killed with the player beside it and no
    box open: killed from another cell, MS02's AntAgonizer never ran its OnDeath.
    See: docs/fork/fo4_test_layers_plan.md#kill-near
    """
    setter = {'kind': 'object script', 'route': {'step': 'kill', 'refs': ['00000071', '00000072']}}
    one, two = '{FalloutNV.esm:00000071}', '{FalloutNV.esm:00000072}'
    assert S.route_steps('FalloutNV.esm', 'kill', setter) == [
        'run player.moveto ' + one, 'settle 5', 'run %s.setghost 0' % one, 'run %s.kill' % one,
        'run player.moveto ' + two, 'settle 5', 'run %s.setghost 0' % two, 'run %s.kill' % two]


def test_a_talks_need_is_never_met_by_a_kill():
    """MS18's BrickDead: Brick stays alive, the console sets the variable.
    See: docs/fork/fo4_test_layers_plan.md#kill-near
    """
    brick = {'kind': 'object script', 'script': 'BrickScript', 'live': True,
             'route': {'step': 'kill', 'refs': ['00000071']}}
    talk = dict(TALK, live=True, route=dict(TALK['route'], needs=[{'need': 'variable Q BrickDead 1', 'by': [brick]}]))
    steps = talk_steps([talk])
    assert not any('.kill' in step for step in steps)
    assert any(step.endswith('run set TES4QVar_Q_BrickDead to 1') for step in steps)


def test_lines_whose_needs_only_the_console_sets_are_tried_last():
    """MQ05 100: three replies want GarzaSit 100, which only Garza's death sets; the one needing nothing goes first.
    See: docs/fork/fo4_test_layers_plan.md#playable-first
    """
    garza = {'kind': 'object script', 'script': 'GarzaScript', 'live': True,
             'route': {'step': 'kill', 'refs': ['00000071']}}
    killed = [dict(TALK, info='0000000%d' % n, live=True,
                   route=dict(TALK['route'], needs=[{'need': 'variable Q GarzaSit 100', 'by': [garza]}]))
              for n in (1, 2, 3)]
    plain = dict(TALK, info='00000009', live=True)
    assert S.candidates(quest({}), killed + [plain], set()) == [('talk', plain)] + [('talk', s) for s in killed]


def test_all_the_answers_to_one_choice_are_one_try():
    """Walter says one of five to "I have 10 to sell.": each is heard, and other ways still count to TRIES."""
    answers = [dict(TALK, info='0000001%d' % n, live=True) for n in range(5)]
    others = [dict(TALK, info='0000002%d' % n, live=True, route=dict(TALK['route'], prompts=['Way %d' % n]))
              for n in range(S.TRIES)]
    assert S.candidates(quest({}), answers + others, set()) == [('talk', s) for s in answers + others[:S.TRIES - 1]]


def test_a_line_that_attacks_the_player_is_no_way_while_another_is():
    """DLC01Quest03 20: "I'm the hero who's going to kill you" sets it too, and Ashur then fights to the end.
    See: docs/fork/fo4_test_layers_plan.md#peaceful-first
    """
    fights = [dict(TALK, info='0000000%d' % n, live=True, attacks=True) for n in (1, 2)]
    calm = dict(TALK, info='00000009', live=True)
    assert S.candidates(quest({}), fights + [calm], set()) == [('talk', calm)]
    assert S.candidates(quest({}), fights, set()) == [('talk', one) for one in fights]


def test_a_line_whose_result_has_its_speaker_attack_the_player_says_so():
    """A commented-out startcombat, or one at someone else, is no attack."""
    source = SimpleNamespace(infos={n: SourceInfo(n, 0, 0, [], [], [], result=text) for n, text in enumerate(
        ('startcombat player\\r\\nsetStage Q 20', ';startcombat player\\r\\nsetStage Q 20', 'StartCombat RaiderREF'))},
        dials={}, quest_fids={}, actor_names={})
    assert [P.info_fields('%08X' % n, source).get('attacks') for n in range(3)] == [True, None, None]


def test_stages_set_again_after_a_reload_start_their_quest_first():
    """VMS13 is started by a line: its stage scripts found their own quest None after the reload. No stage, no start.
    See: docs/fork/fo4_test_layers_plan.md#stopped-quest-catch-up
    """
    vms13, before = {'source': 'VMS13', 'fo4': 'FNV_VMS13'}, set()
    assert W.catch_up(vms13, [{'stage': 10}, {'stage': 100, 'stops': True}], before) == [
        'unless GetQuestRunning FNV_VMS13 == 1 | run startquest FNV_VMS13', 'run setstage FNV_VMS13 10',
        'check errors | FNV_VMS13 stages set again']
    assert before == {('vms13', 10)}
    assert W.catch_up(vms13, [{'stage': 100, 'stops': True}], before) == []


def test_a_variable_two_lines_want_apart_is_set_for_the_first():
    """MS16 190's lines want AmataKilled 0, then 1: only 0 is set."""
    lines = [dict(TALK, live=True, route=dict(TALK['route'], needs=[{'need': 'variable Q AmataKilled %d' % n,
                                                                     'by': []}])) for n in (0, 1)]
    steps = S.need_steps([('talk', line) for line in lines])
    assert steps == ['unmet expect GetGlobalValue TES4QVar_Q_AmataKilled == 0',
                     'unless GetGlobalValue TES4QVar_Q_AmataKilled == 0 | check run setpqv FNV_Q AmataKilled 0',
                     'unless GetGlobalValue TES4QVar_Q_AmataKilled == 0 | check run set TES4QVar_Q_AmataKilled to 0']


def test_the_reference_a_script_names_and_the_base_that_can_be_carried_come_first(monkeypatch):
    """MS16 20's pods: a script arms the second one placed. MS17 50's violin: the activator on its script can't be
    taken.
    See: docs/fork/fo4_test_layers_plan.md#named-refs
    """
    found = routes(monkeypatch)
    found.source.placed.update({0x70: [0x71, 0x73], 0x78: [], 0x79: [0x7A]})
    found.source.ref_ids, found.source.texts = {'armedpod': 0x73, 'otherpod': 0x71}, ['ArmedPod.Activate ; OtherPod']
    found.source.script_fids['violinscript'] = 0x62
    bases = {0x60: {0x70: ('ACTI', 'Pod')}, 0x62: {0x77: ('ACTI', ''), 0x78: ('MISC', ''), 0x79: ('MISC', 'Violin')}}
    monkeypatch.setattr(R, 'script_bases', lambda export_dir: bases)
    found = R.Routes(found.source, 'export')
    assert found.script('TriggerScript', 'OnActivate')['refs'] == ['00000073', '00000071']
    assert found.script('TriggerScript', 'OnActivate')['name'] == 'Pod'
    assert found.script('ViolinScript', 'OnAdd player')['bases'] == ['00000079', '00000078']
    assert R.Routes.prompt_name('DOOR', 'Door to Rivet City') == ''


def stage_test(op: int, value: float) -> bytes:
    """CTDA `GetStage Q <op> value` (quest Q is 0x90), `op` its type byte."""
    return struct.pack('<B3xfH2xIII', op, value, R.GET_STAGE, 0x90, 0, 0)


def test_a_way_wanting_two_stages_at_once_is_taken_last(monkeypatch):
    """MS16 190: the line wants stage 160; the greeting for stages under 100 leads there in one pick, the greeting
    for 160 in two, and is taken.
    See: docs/fork/fo4_test_layers_plan.md#fresh-save
    """
    found = routes(monkeypatch)
    below, at = stage_test(0x80, 100.0), stage_test(0x00, 160.0)
    found.source.infos.clear()
    found.source.infos.update({
        1: SourceInfo(1, GREET, 0, [decode_condition(below)], [ASK], [], raw=(below,)),
        2: SourceInfo(2, GREET, 0, [decode_condition(at)], [PICK], [], raw=(at,)),
        3: SourceInfo(3, PICK, 0, [is_sunny()], [ASK], [], raw=(b'',)),
        4: SourceInfo(4, ASK, 0, [decode_condition(at)], [], [], raw=(at,))})
    found.source.prompts.update({3: 'On.', 4: 'Goodbye.'})
    found.source.stages = {'q': [10, 90, 160]}
    _prompts, _needs, path = R.Routes(found.source, 'export').way(found.source.infos[4], {SUNNY})
    assert [info.fid for info in path] == [2, 3, 4]


def test_a_chain_runs_its_quests_in_story_order_in_one_game(tmp_path):
    """--chain: files numbered in the given order, only the first loads the save, a stage that fails its quest is
    left out, a quest ends by its completing line, and a stage an earlier quest's stage sets is waited for."""
    first = quest({10: [], 20: []}) | {'source': 'A', 'fo4': 'FNV_A', 'completes': [dict(TALK, live=True)]}
    first['stages'][1]['ends'] = 'fail'
    second = quest({5: [{'kind': 'stage', 'quest': 'A', 'stage': 10}]}) | {'source': 'B', 'fo4': 'FNV_B'}
    plan = {'game': 'FalloutNV.esm', 'quests': [second, first]}
    assert W.write_sweep(plan, tmp_path, 'f3nvtest_start', ['a', 'b'], False, True, True)[:2] == (2, 2)
    cases = C.parse(C.case_text([tmp_path]), {})
    assert [c.name for c in cases] == ['A', 'B', 'zz_report']
    verbs = [[(verb, rest.split(' | ')[0]) for _n, verb, rest in c.steps] for c in cases[:2]]
    assert verbs[0][0] == ('load', 'f3nvtest_start') and all(verb != 'load' for verb, _ in verbs[1])
    assert not any('FNV_A 20' in rest for _, rest in verbs[0])
    first_case = (tmp_path / 'q_01_A.f4test').read_text(encoding='utf-8')
    assert '# complete route talk' in first_case and 'unless GetQuestCompleted FNV_A == 1 | run completequest FNV_A' \
        in first_case
    assert (tmp_path / 'q_02_B.f4test').read_text(encoding='utf-8').count('# stage 5 route wait') == 1


def test_a_quest_a_line_starts_is_started_by_its_route():
    """The start runs the starting line's route; startquest after."""
    lines = S.start_lines('FalloutNV.esm', quest({}, starts=[dict(TALK, live=True)]), set())
    assert lines[0].startswith('# start route talk')
    assert 'unless GetQuestRunning FNV_Q == 1 | run startquest FNV_Q' in lines
    assert any(line.startswith('check until 10 GetQuestRunning FNV_Q == 1') for line in lines)
