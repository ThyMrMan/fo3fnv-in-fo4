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
        {'test': 'skill', 'name': 'TES4Speech', 'least': 100},
        {'test': 'stage', 'quest': 'CG04', 'op': '>=', 'value': 150.0, 'set': 200},
        {'test': 'item', 'base': '000033FF', 'least': 1}, {'test': 'skill', 'name': 'TES4Speech', 'least': 100}]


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


def test_a_tagged_special_is_raised_to_ten_and_a_limbs_condition_is_left(gates):
    """Strength against a global: 10. PerceptionCondition 1 would cripple."""
    found = gates.line(line(ctda(0x64, 0.0, VALUE, 5, 0, 1), ctda(0x40, 0.0, VALUE, 25, 0, 1)))
    assert [gate for gate in found if gate] == [{'test': 'skill', 'name': 'Strength', 'least': 10}]
