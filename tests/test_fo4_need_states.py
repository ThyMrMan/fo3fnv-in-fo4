"""The player's state a quest script holds a variable by, and the steps that meet it.

See: docs/fork/fo4_test_layers_plan.md#held-states
"""
import struct

from tools.live import fo4_route_steps as S
from tools.live.fo4_need_states import enter_steps, held_state, leave_steps
from tools.validate.preflight.quest_source import SourceInfo, decode_condition, line_needs

#: MS03's two held variables, as its GameMode block tests them.
MS03 = """BEGIN GameMode
  if (MS03a2 >= 1 && MS03a2 < 4 && MS03a2TurnIn == 0)
    if (MS03a2 == 1)
      if (player.GetAV radiationrads >= 200)
        Set MS03a2 to 2
      endif
    elseif (MS03a2 == 2)
      if (player.GetAV radiationrads >= 600)
        Set MS03a2 to 3
      elseif (player.GetAV radiationrads < 150)
        Set MS03a2 to 1
      endif
    elseif (MS03a2 == 3)
      if (player.GetAV radiationrads < 600)
        Set MS03a2 to 2
      endif
    endif
  endif
  if (MS03b3 == 1 || MS03b3 == 2  && MS03b3TurnIn == 0)
    if (MS03b3 == 1)
      if (player.getHealthPercentage <= 0.5)
        Set MS03b3 to 2
      endif
    elseif (MS03b3 == 2)
      if (player.getHealthPercentage > 0.5)
        Set MS03b3 to 1
      endif
    endif
  endif
END"""


def test_a_held_state_is_read_with_room_on_both_sides():
    """225 rads for the job, 625 for its bonus, 40 % health; a value the script only falls back to, or one no state
    reaches, has none."""
    assert held_state(MS03, 'MS03a2', 2) == {'state': 'rads', 'at': 225, 'from': 1}
    assert held_state(MS03, 'MS03a2', 3) == {'state': 'rads', 'at': 625, 'from': 2}
    assert held_state(MS03, 'MS03b3', 2) == {'state': 'health', 'at': 0.4, 'from': 1}
    assert held_state(MS03, 'MS03a2', 1) == held_state(MS03, 'MS03a2', 4) == held_state('', 'MS03a2', 2) == {}


def test_the_state_is_entered_and_left():
    """Half the health goes by damage, so the player's most stays what the run set."""
    health = {'state': 'health', 'at': 0.4, 'from': 1}
    assert enter_steps(health) == ['run player.restoreav health 100000', 'run player.damageav health 60000']
    assert leave_steps(health) == ['run player.restoreav health 100000']
    assert enter_steps({'state': 'rads', 'at': 225, 'from': 1}) == ['run player.setav rads 225']


def talk(need: dict, **more) -> tuple:
    """A talk with one need."""
    return 'talk', {'kind': 'info', 'info': '0002F047', 'live': True,
                    'route': {'refs': ['0002D2BC'], 'name': 'Moira', 'prompts': ['Yes.'], 'needs': [need]}} | more


def test_the_script_moves_a_held_variable_itself_before_the_talk():
    """Rads first, the variable to 1, the wait for 2; the rads go after the talk."""
    need = {'need': 'variable MS03 MS03a2 2', 'by': [], 'held': {'state': 'rads', 'at': 225, 'from': 1}}
    steps = [step for step, _part in S.block_steps('Fallout3.esm', [talk(need)], 'MS03', 20)]
    low = 'unless GetGlobalValue TES4QVar_MS03_MS03a2 >= 1 | check run '
    assert steps[:4] == ['run player.setav rads 225', low + 'setpqv FNV_MS03 MS03a2 1',
                         low + 'set TES4QVar_MS03_MS03a2 to 1', 'until 10 GetGlobalValue TES4QVar_MS03_MS03a2 == 2']
    assert steps.index('bye') < steps.index('run player.setav rads 0') == len(steps) - 1


def test_a_variable_an_earlier_stage_moved_on_is_unmet():
    """MS03 14 after stage 10, whose result set MS03a1 to 4: noted apart, still set back; without stage 10, checked.
    With no site the test plays, noted apart too.
    See: docs/fork/fo4_test_layers_plan.md#unplayed-needs
    """
    site = {'kind': 'info', 'live': True, 'route': {'refs': ['0002D2BC'], 'prompts': ['Done.']}}
    need = {'need': 'variable MS03 MS03a1 3', 'by': [site], 'moved': [['ms03', 10]]}
    holds = 'GetGlobalValue TES4QVar_MS03_MS03a1 == 3'
    assert S.need_steps([talk(need)], frozenset({('ms03', 10)}))[0] == 'unmet expect ' + holds
    assert S.need_steps([talk(need)], frozenset({('ms03', 5)}))[0] == 'until 10 ' + holds
    assert (S.needed([talk(need)], before=frozenset({('ms03', 10)})), len(S.needed([talk(need)]))) == ([], 1)
    assert S.need_steps([talk(need | {'by': []})])[0] == 'unmet expect ' + holds


def test_a_talk_needing_a_variable_lower_than_an_earlier_one_set_it_is_left_out():
    """Marguerite: the fruit wants the batteries handed in, the batteries' own line wants them not: the first stays.
    See: docs/fork/fo4_test_layers_plan.md#one-setup
    """
    batteries = {'test': 'variable', 'quest': 'DLC04FF03a', 'name': 'batteriesDone', 'least': 1}
    fruit = talk({'need': 'variable DLC04FF03a fruitDone 0', 'by': []}, gates=[batteries])
    own = talk({'need': 'variable DLC04FF03a batteriesDone 0', 'by': []})
    assert S.agreeing([fruit, own]) == [fruit] and S.agreeing([own, fruit]) == [own]


def test_two_variables_wanted_at_one_number_are_two_needs():
    """Marguerite's batchActive == 1 and brewReady == 1 decode alike but for the variable."""
    raws = [struct.pack('<B3xfH2xIII', 0, 1.0, 79, 0x90, variable, 0) for variable in (9, 8)]
    info = SourceInfo(9, 1, 0, [decode_condition(raw) for raw in raws], [], [], raw=tuple(raws))
    assert line_needs(info, {0x90: 'Q'}, {('q', 9): 'batchActive', ('q', 8): 'brewReady'}) == [
        ('variable', 'q', 'batchactive', 1.0), ('variable', 'q', 'brewready', 1.0)]
