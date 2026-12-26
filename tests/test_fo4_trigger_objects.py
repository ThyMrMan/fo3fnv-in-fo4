"""A trigger's block on a loose object inside it: nothing is asked of None (#294).

See: docs/fork/fo4_pipeline.md#trigger-objects
"""

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV
from script_convert.trigger_objects import guarded

#: Lonesome Road's NVDLC04KillTriggerSCRIPT, its last branch.
KILL = ('scn T\nref rEnteringRef\nBegin OnTrigger\n\tSet rEnteringRef to GetActionRef\n'
        '\tIf ( rEnteringRef.GetDead == 0 )\n\t\trEnteringRef.KillActor\n\tEndIf\nEnd\n')


def _body(*lines) -> list:
    """guarded() of `lines` inside a trigger function, without its first and last line."""
    return guarded(['Function TES4_OnTriggerBody(ObjectReference akActionRef)', *lines, 'EndFunction'])[1:-1]


def test_a_kill_trigger_asks_nothing_of_a_loose_object(monkeypatch):
    """The converted kill trigger tests the person before IsDead and before Kill."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', KILL, 'ObjectReference', 'T').split('\n')
    lines = [line.strip().split('  ;')[0] for line in out]
    assert any('(rEnteringRef && rEnteringRef.IsDead())' in line for line in lines)
    at = lines.index('rEnteringRef.Kill()')
    assert (lines[at - 1], lines[at + 1]) == ('If rEnteringRef', 'EndIf')


def test_a_question_answers_no_and_the_rest_of_the_branch_still_runs():
    """Each Bool call is false on None, its arguments kept; other names, and calls that are not Bool, are left."""
    cast = '  X = akActionRef as Actor  ;'
    assert _body(cast, '  If X.IsInFaction(F(1)) == 0 && !(X.IsDead()) && Y.IsDead()', '    Q.SetStage(5)', '  EndIf') == [
        cast, '  If (X && X.IsInFaction(F(1))) == 0 && !((X && X.IsDead())) && Y.IsDead()', '    Q.SetStage(5)', '  EndIf']
    assert _body(cast, '  If X.GetCurrentPackage() == P', '  EndIf')[1] == '  If X.GetCurrentPackage() == P'


def test_only_what_entered_a_trigger_is_guarded():
    """A variable set to something else, and any other function, stay as they are."""
    lines = ['  X = akActionRef as Actor', '  X = Game.GetPlayer()', '  X.Kill()']
    assert _body(*lines) == lines
    other = ['Event OnActivate(ObjectReference akActionRef)', '  X = akActionRef as Actor', '  X.Kill()', 'EndEvent']
    assert guarded(other) == other
