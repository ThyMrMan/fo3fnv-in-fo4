"""Condition functions a script asks the game itself: F3NV.dll's Ask, TES4Polyfill's calls and the rows that write them.

See: docs/fork/fo4_pipeline.md#engine-checks
"""

import re
from pathlib import Path

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV

ROOT = Path(__file__).resolve().parents[1]
CHECKS_CPP = (ROOT / 'fo4_runtime/fo4_condition/checks.cpp').read_text(encoding='utf-8')
POLYFILL = (ROOT / 'script_convert/static_scripts/fallout4/overrides/TES4Polyfill.psc').read_text(encoding='utf-8')

#: (FormID, EditorID, signature) for the fixture's records.
RECORDS = (('00000001', 'BattleZone', 'ECZN'), ('00000002', 'GuardRef', 'ACHR'), ('00000003', 'VaultHall', 'CELL'))


@pytest.fixture
def check(monkeypatch):
    """The converted line of an actor script's one statement: its If, or its assignment to n or f."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'Fallout3.esm')
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig

    def convert(line: str) -> str:
        """`line` in a GameMode block, converted."""
        body = f'{line}\nset n to 9\nendif' if line.startswith('if') else line
        source = f'scn T\nshort n\nfloat f\nbegin GameMode\n{body}\nend\n'
        text = ScriptConverter(xref).convert_standalone('T', source, 'Actor', 'T')
        found = re.findall(r'^ *((?:If|n =|f =) (?!.*(?:SafeGameModeGate|TES4_))(?!9$).*)', text, re.M)
        assert len(found) == 1, text
        return found[0]
    return convert


@pytest.mark.parametrize(('line', 'want'), [
    ('if GuardRef.GetInZone BattleZone == 0', 'If !(TES4Polyfill.InZone(GuardRef, BattleZone))'),
    ('if GetInZone BattleZone && n == 2', 'If TES4Polyfill.InZone(Self, BattleZone) && n == 2'),
    ('if GuardRef.IsCombatTarget player == 1', 'If TES4Polyfill.InCombatWith(GuardRef, Game.GetPlayer())'),
    ('if GetInCellParam VaultHall GuardRef == 1', 'If (GuardRef.GetParentCell() == VaultHall)'),
    ('if GuardRef.IsInCriticalStage GooEnd == 1', 'If TES4Polyfill.InCritStage(GuardRef, GuardRef.CritStage_GooEnd)'),
    ('if IsInCriticalStage None != 1', 'If !(TES4Polyfill.InCritStage(Self, Self.CritStage_None))'),
])
def test_a_place_a_fight_and_a_critical_death_are_yes_or_no(check, line, want):
    """GetInZone, IsCombatTarget, GetInCellParam and IsInCriticalStage."""
    assert check(line) == want


@pytest.mark.parametrize(('line', 'want'), [
    ('if GetKillingBlowLimb == 1', 'If TES4Polyfill.HitPart(Self, "GetKillingBlowLimb") == 1'),
    ('set n to GetHitLocation', 'n = TES4Polyfill.HitPart(Self, "GetHitLocation")'),
    ('if n == 2 && GetCauseOfDeath == 0',
     'If n == 2 && TES4Polyfill.EngineAnswer(Self, "GetCauseofDeath", None, 0, -1.0) == 0'),
    ('if GuardRef.GetCauseOfDeath != -1',
     'If TES4Polyfill.EngineAnswer(GuardRef, "GetCauseofDeath", None, 0, -1.0) != -1'),
    ('if GetFriendHit > 3', 'If TES4Polyfill.EngineCheck(Self, "GetFriendHit") > 3'),
    ('if GuardRef.GetShouldAttack player > 0',
     'If TES4Polyfill.EngineCheck(GuardRef, "GetShouldAttack", Game.GetPlayer()) > 0'),
    ('if player.IsInWater', 'If TES4Polyfill.EngineCheck(Game.GetPlayer(), "IsInWater")'),
    ('set n to GuardRef.IsMoving', 'n = TES4Polyfill.EngineCheck(GuardRef, "IsMoving") as Int'),
    ('if GetRestrained != 1', 'If TES4Polyfill.EngineCheck(Self, "GetRestrained") != 1'),
    ('if GuardRef.GetRestrained == 1', 'If TES4Polyfill.EngineCheck(GuardRef, "GetRestrained") == 1'),
])
def test_an_actor_is_asked_about_itself(check, line, want):
    """The subject is the reference before the command, or the script's own."""
    assert check(line) == want


@pytest.mark.parametrize('name', ['GetLastPlayerAction', 'GetVATSMode', 'IsGoreDisabled', 'IsPC1stPerson',
                                  'IsPlayerMovingIntoNewSpace', 'IsPleasant'])
def test_a_check_with_no_subject_is_asked_of_the_player(check, name):
    """`IsGoreDisabled == 0` was written `If false`, so its lines never ran."""
    assert check(f'if {name} == 0') == f'If TES4Polyfill.EngineCheck(Game.GetPlayer(), "{name}") == 0'


@pytest.mark.parametrize(('action', 'fo4'), [('1', 1), ('4', 2), ('5', 4), ('9', 8), ('10', 9)])
def test_a_player_action_by_fallout_4s_number(check, action, fo4):
    """Fallout 4 throws a mine like a grenade and has no laying of one (4)."""
    want = f'If TES4Polyfill.EngineCheck(Game.GetPlayer(), "IsPlayerActionActive", None, {fo4})'
    assert check(f'if IsPlayerActionActive {action}') == want


@pytest.mark.parametrize(('line', 'want'), [
    ('if GuardRef.IsIdlePlaying != 1', 'If !(F3NV_Extender.IdlePlaying(GuardRef))'),
    ('if IsIdlePlaying == 0', 'If !(F3NV_Extender.IdlePlaying(Self))'),
    ('if IsIdlePlaying && n == 2', 'If F3NV_Extender.IdlePlaying(Self) && n == 2'),
    ('if GetFurnitureMarkerID == 0', 'If (Self.GetSitState() + Self.GetSleepState()) == 0'),
])
def test_an_idle_and_a_seat_are_read(check, line, want):
    """A test against none used to be `If false`, so what it guards never ran."""
    assert check(line) == want


def test_a_player_action_of_no_known_number_stays_out(check):
    """Its number is known only at run time."""
    assert check('if IsPlayerActionActive n').startswith('If 0  ;NE:')


def test_the_dll_asks_only_what_can_be_asked():
    """No subject for a check that needs one: no answer, and the scripts' own."""
    assert 'if (!found || (found->needsParent && !ref)) return out;' in CHECKS_CPP
    answer = POLYFILL.split('Float Function EngineAnswer(')[1].split('EndFunction')[0]
    assert answer.index('Return answer[0]') < answer.index('Return afWithout')
    zone = POLYFILL.split('Bool Function InZone(')[1].split('EndFunction')[0]
    assert 'papyrusZone = akRef && akRef.GetEncounterZone() == akZone' in zone
    assert 'EngineAnswer(akRef, "GetInZone", akZone, 0, papyrusZone as Float) != 0.0' in zone
    stat = POLYFILL.split('Float Function PermanentStat(')[1].split('EndFunction')[0]
    assert 'EngineAnswer(akActor, "GetPermanentValue", stat, 0, akActor.GetValue(stat))' in stat
    stage = POLYFILL.split('Bool Function InCritStage(')[1].split('EndFunction')[0]
    assert stage.index('answer[0] != 0.0') < stage.index('Return aiStage == 0')


def test_a_body_part_is_named_by_the_old_number():
    """Fallout 4 has three more parts on the head, 2 to 4."""
    part = POLYFILL.split('Int Function HitPart(')[1].split('EndFunction')[0]
    assert re.search(r'If part >= 5\s+Return part - 3\s+ElseIf part > 1\s+Return 1', part)
