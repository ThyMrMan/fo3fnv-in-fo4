"""FO3/FNV reputation and karma: FormLists of globals, commands on them, conditions reading them.

See: docs/commentary/record_convert_character_data.md#fallout-reputation
"""

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph


def test_reputation_and_karma_commands_call_the_globals():
    """Commands pass the REPU as a FormList to TES4_Reputation; karma is the TES4Karma global."""
    src = ('scn T\nbegin GameMode\n  AddReputation RepNVNCR 1 3\n'
           '  if GetReputationThreshold RepNVNCR 1 >= 4\n    RewardKarma -50\n  endif\n'
           '  if player.GetAV Karma > 250\n    SetReputation RepNVNCR 0 0\n  endif\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Quest', 'T')
    assert 'FormList Property RepNVNCR Auto' in out
    assert 'TES4_Reputation.Add(RepNVNCR, 1, 3' in out
    assert 'TES4_Reputation.Threshold(RepNVNCR, 1) >= 4' in out
    assert 'TES4Karma.Mod(-50' in out and 'TES4Karma.GetValue() > 250' in out
    assert 'TES4_Reputation.Set(RepNVNCR, 0, 0' in out
