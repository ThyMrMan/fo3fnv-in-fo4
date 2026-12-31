"""What a route's lines and scripts test, read from conditions and script text, and the steps that set it.

See: docs/fork/fo4_test_layers_plan.md#stage-setup
"""
import struct
from types import SimpleNamespace

import pytest

from tools.live import fo4_route_gates as G
from tools.live import fo4_route_steps as S
from tools.validate.preflight.quest_source import Setter, SourceInfo, decode_condition

#: CTDA functions: GetStage, GetStageDone, GetItemCount, GetActorValue.
STAGE, DONE, ITEM, VALUE = 58, 59, 47, 14
#: Speech's place in the source game's actor value list.
SPEECH = 43


def ctda(kind: int, value: float, func: int, *params) -> bytes:
    """One CTDA: type byte, value, function, parameters, then run-on."""
    return struct.pack('<B3xfH2x4I', kind, value, func, *(params + (0, 0, 0, 0))[:4])


@pytest.fixture
def gates(tmp_path):
    """Gates over an export with one violin, quests MS16 and CG04 and cell OurLadyHope01."""
    folder = tmp_path / 'Fallout3.esm'
    folder.mkdir()
    (folder / 'MISC.txt').write_text('---RECORD_BEGIN---\nFormID=000033FF\nEditorID=MS17SoilStrad\n---RECORD_END---\n',
                                     encoding='utf-8')
    source = SimpleNamespace(quest_fids={0x90: 'MS16', 0x91: 'CG04'}, quests={'ms16': 'MS16', 'cg04': 'CG04'},
                             stages={'ms16': [0, 10, 160], 'cg04': [100, 200]}, variables={},
                             space_ids={0x80: 'OurLadyHope01'}, infos={})
    text = ('Begin GameMode\r\nif ( getStage CG04 >= 200 && Player.GetInCell OurLadyHope01 )\r\n'
            'if Player.GetItemCount MS17SoilStrad > 0 || Finish == 1\r\nsetStage MS16 0\r\nendif\r\nendif\r\nEnd')
    return G.Gates(source, {'ms16script': text}, folder)


def line(*raws, challenge: int = 0) -> SourceInfo:
    """A line with these CTDAs."""
    return SourceInfo(1, 0, 0, [decode_condition(raw) for raw in raws], [], [], raw=raws, challenge=challenge)


def test_a_lines_lone_tests_are_gates(gates):
    """A stage, a violin the player (run-on target) carries, Speech against a global, a challenge; a speaker's own
    count and an OR are not."""
    own = ctda(0x60, 1.0, ITEM, 0x33FF)
    either = ctda(0x01, 1.0, DONE, 0x90, 10), ctda(0x00, 1.0, DONE, 0x90, 160)
    found = gates.line(line(ctda(0x60, 150.0, STAGE, 0x91), ctda(0x60, 1.0, ITEM, 0x33FF, 0, 1),
                            ctda(0x64, 0.0, VALUE, SPEECH, 0, 1), own, *either, challenge=3))
    assert [gate for gate in found if gate] == [
        {'test': 'skill', 'name': 'TES4Speech', 'least': 1000},
        {'test': 'stage', 'quest': 'CG04', 'op': '>=', 'value': 150.0, 'set': 200},
        {'test': 'item', 'base': '000033FF', 'least': 1}, {'test': 'skill', 'name': 'TES4Speech', 'least': 100}]


def test_of_items_or_limbs_joined_by_or_the_first_is_a_gate(gates):
    """Moira's mine and broken limb: the first is given, crippled before the talk and healed after.
    See: docs/fork/fo4_test_layers_plan.md#any-of
    """
    mines = ctda(0x61, 1.0, ITEM, 0x33FF, 0, 1), ctda(0x60, 1.0, ITEM, 0x33FF, 0, 1)
    limbs = ctda(0x01, 0.0, VALUE, 25, 0, 1), ctda(0x00, 0.0, VALUE, 26, 0, 1)
    found = [gate for gate in gates.line(line(*mines, *limbs)) if gate]
    assert found == [{'test': 'item', 'base': '000033FF', 'least': 1}, {'test': 'limb', 'name': 'PerceptionCondition'}]
    assert G.set_up('Fallout3.esm', found[1:], 'MS03', 60) == ['run player.restoreav PerceptionCondition 100',
                                                               'run player.damageav PerceptionCondition 100']
    assert G.healed(found) == ['run player.restoreav PerceptionCondition 100']


def test_a_variables_range_is_met_from_both_sides(gates):
    """Moira's archives, once the catalogue's report left MS03c3 at 4: the line takes 1 to 3; `< 4` alone is no gate.
    See: docs/fork/fo4_test_layers_plan.md#range
    """
    gates.source.variables[('ms16', 7)] = 'c3'
    low, high = ctda(0x60, 1.0, 79, 0x90, 7), ctda(0x80, 4.0, 79, 0x90, 7)
    found = gates.line(line(low, high))
    assert found == [{'test': 'variable', 'quest': 'MS16', 'name': 'c3', 'least': 1},
                     {'test': 'most', 'quest': 'MS16', 'name': 'c3', 'most': 3}]
    assert [gate for gate in gates.line(line(high)) if gate] == []
    lower = 'unless GetGlobalValue TES4QVar_MS16_c3 <= 3 | check run '
    assert G.set_up('Fallout3.esm', found[1:], 'MS16', 94) == [lower + 'setpqv FNV_MS16 c3 3',
                                                               lower + 'set TES4QVar_MS16_c3 to 3']


def test_a_scripts_branch_gives_its_gates(gates):
    """CG04 at 200 and the player in a cell; nothing from the OR."""
    site = Setter('script', 'MS16script', 'GameMode', 'MS16', 0, 'setStage MS16 0')
    assert gates.of(site, []) == [{'test': 'stage', 'quest': 'CG04', 'op': '>=', 'value': 200.0, 'set': 200},
                                  {'test': 'cell', 'cell': 'OurLadyHope01'}]


def test_a_masters_item_and_what_a_result_tests_are_gates(gates):
    """Plik's 1,000 caps come from Fallout3.esm. A result's `if` on another quest's variable counts unless the result
    sets it."""
    gates.masters, gates.source.quests = ['Fallout3.esm'], {'q': 'Q'}
    caps = ctda(0x60, 1000.0, ITEM, 0x0F, 0, 1)
    assert gates.line(line(caps)) == [{'test': 'item', 'base': '0000000F', 'least': 1000, 'plugin': 'Fallout3.esm'}]
    batteries = {'test': 'item', 'base': '00033BC6', 'least': 6, 'plugin': 'Fallout3.esm'}
    assert 'additem {Fallout3.esm:00033BC6} 6' in G.set_up('PointLookout.esm', [batteries], 'Q', 1)[0]
    result = ('set Q.fruit to 1\r\nif Q.active && Q.done == 0\r\nif Q.fruit == 1\r\nif Q.yeast == 1\r\n'
              'setStage Q 90\r\nendif\r\nendif\r\nendif')
    assert gates.resulted(result, 'setStage Q 90') == [
        {'test': 'variable', 'quest': 'Q', 'name': name, 'least': 1} for name in ('active', 'yeast')]


def test_the_steps_set_what_does_not_hold_and_never_this_stage_or_a_later_one():
    """Another quest's stage, the first of two; an own earlier stage; an item; the highest of two skill wants."""
    own = {'test': 'stage', 'quest': 'MS16', 'op': '>=', 'value': 20.0}
    other = {'test': 'stage', 'quest': 'CG04', 'op': '>=', 'value': 200.0}
    steps = G.set_up('Fallout3.esm', [
        own | {'set': 20}, other | {'set': 200}, other | {'set': 300},
        {'test': 'done', 'quest': 'MS16', 'stage': 160, 'set': 160}, {'test': 'item', 'base': '000033FF', 'least': 1},
        {'test': 'skill', 'name': 'TES4Speech', 'least': 100}, {'test': 'skill', 'name': 'TES4Speech', 'least': 30}],
        'MS16', 160)
    assert steps == ['unless GetStage FNV_MS16 >= 20 | check run setstage FNV_MS16 20',
                     'unless GetStage FNV_CG04 >= 200 | check run setstage FNV_CG04 200',
                     'unless player.GetItemCount {Fallout3.esm:000033FF} >= 1 | '
                     'check run player.additem {Fallout3.esm:000033FF} 1', 'run player.setav TES4Speech 100']


def test_a_variable_gate_sets_the_scripts_property_and_the_global():
    """MS03's food storage reads the property, its lines the global: both, the global (the test) last.
    See: docs/fork/fo4_test_layers_plan.md#quest-variable-fallback
    """
    gate = {'test': 'variable', 'quest': 'MS03', 'name': 'MS03a1', 'least': 1}
    unset = 'unless GetGlobalValue TES4QVar_MS03_MS03a1 >= 1 | check run '
    assert G.set_up('Fallout3.esm', [gate], 'MS03', 10) == [unset + 'setpqv FNV_MS03 MS03a1 1',
                                                           unset + 'set TES4QVar_MS03_MS03a1 to 1']


def test_a_body_count_kills_its_carriers_before_the_console_sets_it(tmp_path):
    """MQ03's mutants raise bodyCount on death: Dad's "Everything in there is dead." line wants 14. The gate kills the
    persistent carriers that start on (not the plain or disabled one), then sets the count.
    See: docs/fork/fo4_test_layers_plan.md#body-counts
    """
    places = {0x9AF53: (0, 1, 0.0, 0.0, True), 0x9AF54: (0, 1, 0.0, 0.0, True), 0x111: (0, 1, 0.0, 0.0, False),
              0x222: (0, 1, 0.0, 0.0, True)}
    source = SimpleNamespace(quest_fids={0x14E89: 'MQ03'}, quests={'mq03': 'MQ03'}, stages={}, space_ids={},
                             infos={}, variables={('mq03', 4): 'bodyCount'}, quest_script_of={'mq03script': 'mq03'},
                             places=places, switch=lambda ref: ref if ref == 0x222 else 0)
    routes = SimpleNamespace(bases={}, script=lambda script, block: {
        'step': 'kill', 'refs': ['00111', '0009AF53', '0009AF54', '00000222']})
    text = 'scn MQ03purityMutantsSCRIPT\r\nbegin onDeath\r\n\tset MQ03.bodyCount to (MQ03.bodyCount + 1)\r\nend'
    gates = G.Gates(source, {'mq03puritymutantsscript': text, 'mq03script': 'set MQ03.bodyCount to MQ03.bodyCount + 1'},
                    tmp_path, routes)
    gate = gates.line(line(ctda(0x60, 14.0, 79, 0x14E89, 4)))[0]
    assert gate == {'test': 'variable', 'quest': 'MQ03', 'name': 'bodyCount', 'least': 14,
                    'kill': ['0009AF53', '0009AF54']}
    held = 'unless GetGlobalValue TES4QVar_MQ03_bodyCount >= 14 | '
    first = held + 'unless {Fallout3.esm:0009AF53}.GetDead == 1 | check '
    steps = G.set_up('Fallout3.esm', [gate], 'MQ05', 27)
    assert steps[:4] == [first + 'run player.moveto {Fallout3.esm:0009AF53}', first + 'settle 5',
                         first + 'run {Fallout3.esm:0009AF53}.setghost 0',
                         first + 'run {Fallout3.esm:0009AF53}.kill']
    assert len(steps) == 10 and steps[-1] == held + 'check run set TES4QVar_MQ03_bodyCount to 14'


def test_a_body_count_spares_someone_the_block_talks_to():
    """MS12 200 tries Roy's own line first and Gustavo's (the ghouls dead) second: Roy stays alive, the console sets
    the count. Gustavo alone gets the kills.
    See: docs/fork/fo4_test_layers_plan.md#body-counts
    """
    gate = {'test': 'variable', 'quest': 'MS12', 'name': 'countGhoulsDead', 'least': 3, 'kill': ['0001F983', '0001F981']}
    roy = {'kind': 'info', 'route': {'refs': ['0001F983']}}
    gustavo = {'kind': 'info', 'route': {'refs': ['00020680']}, 'gates': [gate]}
    assert S.tried_gates([('talk', roy), ('talk', gustavo)]) == [{k: v for k, v in gate.items() if k != 'kill'}]
    assert S.tried_gates([('talk', gustavo)]) == [gate]


def test_a_waiting_script_gets_the_player_into_its_cell_last():
    """MS18 20's timer wants the player in OurLadyHope01: coc there right before the wait."""
    timer = {'kind': 'timer', 'script': 'MS18QuestScript', 'live': True, 'quest': 'MS18',
             'gates': [{'test': 'cell', 'cell': 'OurLadyHope01'}]}
    assert [step for step, _part in S.block_steps('Fallout3.esm', [('wait', timer)], 'MS18', 20)] == [
        'run coc FNV_OurLadyHope01', 'wait 2', 'ready 120']


def test_kept_drops_only_the_stages_a_route_excludes():
    """Under 100 drops 140; 10 not done drops 10 alone; nothing to fit leaves all; another quest's gate is none."""
    below = {'test': 'stage', 'quest': 'MS16', 'op': '<', 'value': 100.0, 'set': 0}
    assert G.kept([below], 'ms16', {10, 90, 140}) == {10, 90}
    assert G.kept([{'test': 'done', 'quest': 'MS16', 'stage': 10, 'set': 0}], 'MS16', {10, 90}) == {90}
    assert G.kept([below | {'op': '==', 'value': 7.0}], 'MS16', {10, 90}) == {10, 90}
    assert G.kept([below | {'quest': 'CG04'}], 'MS16', {10, 140}) == {10, 140}


def test_a_chains_later_quest_and_an_engine_form_are_left_as_they_are():
    """MQ06 50's line wants MQ07 at 200, which the chain plays next: not set. Caps are the engine's own form."""
    gates = [{'test': 'stage', 'quest': 'MQ07', 'op': '==', 'value': 200.0, 'set': 200},
             {'test': 'item', 'base': '0000000F', 'least': 100}]
    caps = ['unless player.GetItemCount 0000000F >= 100 | check run player.additem 0000000F 100']
    assert G.set_up('Fallout3.esm', gates, 'MQ06', 50, frozenset({'mq07'})) == caps
    assert len(G.set_up('Fallout3.esm', gates, 'MQ06', 50)) == 2


def test_a_line_of_a_quest_that_does_not_start_by_itself_gets_it_started(gates):
    """The Gala panel's lines belong to a quest the tower's door starts; the route's own quest is started already.
    See: docs/fork/fo4_test_layers_plan.md#line-quest
    """
    gates.source.start_enabled, gates.source.stops = {'ms16'}, set()
    assert [gates.started(fid, 'MQ02') for fid in (0x90, 0x92)] == [[], []]
    assert gates.started(0x91, 'CG04') == []
    gala = gates.started(0x91, 'MQ02')
    assert G.set_up('DeadMoney.esm', gala, 'MQ02', 50) == [
        'unless GetQuestRunning FNV_CG04 == 1 | check run startquest FNV_CG04']
    assert G.set_up('DeadMoney.esm', gala, 'MQ02', 50, frozenset({'cg04'})) == []


def test_a_line_of_a_quest_one_of_its_stages_stops_gets_it_started(gates):
    """Mex speaks for The Pitt's first quest, which starts by itself and which its last stage has stopped by then.
    See: docs/fork/fo4_test_layers_plan.md#line-quest
    """
    gates.source.start_enabled, gates.source.stops = {'ms16', 'cg04'}, {('ms16', 160)}
    assert gates.started(0x90, 'MQ02') == [{'test': 'running', 'quest': 'MS16'}]
    assert gates.started(0x90, 'MS16') == gates.started(0x91, 'MQ02') == []


def test_a_placed_persons_variable_is_set_through_our_own_helper(tmp_path):
    """Wernher says his line at the tunnel once the trigger there has set his variable; one wanted at 0 needs no step,
    and of two values the first counts.
    See: docs/fork/fo4_test_layers_plan.md#reference-variables
    """
    folder = tmp_path / 'ThePitt.esm'
    folder.mkdir()
    (folder / '_HEADER.txt').write_text('Master[0]=Fallout3.esm\n', encoding='utf-8')
    source = SimpleNamespace(quest_fids={0x0100108C: 'DLC01Quest01'}, quests={}, stages={}, space_ids={}, infos={},
                             quest_script_of={}, variables={}, placed={0x01001082: [0x01001081]},
                             script_vars={0x01001209: ('DC01WernerSCRIPT', {3: 'WernherGreetPlayerAtGate'})})
    gates = G.Gates(source, {}, folder, SimpleNamespace(bases={0x01001209: {0x01001082: ('NPC_', 'Wernher')}}))
    met, unmet, more = (gates.line(line(ctda(0x00, value, 53, 0x01001081, 3)))[0] for value in (1.0, 0.0, 2.0))
    assert unmet == {}
    assert G.set_up('ThePitt.esm', [met, more], 'DLC01Quest01', 150) == [
        'run cgf "TES4Polyfill.SetScriptVariable" {ThePitt.esm:01001081} "FALLOUT3_DC01WernerSCRIPT" '
        '"WernherGreetPlayerAtGate" 1.0']


def test_a_tagged_special_is_raised_to_ten_and_a_limbs_condition_is_left(gates):
    """Strength against a global: 10. PerceptionCondition 1 would cripple."""
    found = gates.line(line(ctda(0x64, 0.0, VALUE, 5, 0, 1), ctda(0x40, 0.0, VALUE, 25, 0, 1)))
    assert [gate for gate in found if gate] == [{'test': 'skill', 'name': 'Strength', 'least': 10}]
