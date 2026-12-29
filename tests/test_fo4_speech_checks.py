"""FO3/FNV dialogue tags from INFO KNAM, the Speech challenge roll's gate, and what saying a tagged line counts.

See: docs/reference/fallout_dialogue_checks.md#the-tag-both-games
See: docs/fork/fo4_pipeline.md#speech-challenges
"""

import struct
from types import SimpleNamespace

import pytest

from fo3fnv_export.plugin_reader import Record, Subrecord
from fo3fnv_export.record_types.falloutnv import export_deltas
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike import speech_checks as SC
from fo4_import.spike.skill_tags import KNAM, Tag, Tags, shown, tagged

#: FNV's Speech and Science AVIFs, a perk; their FO4 Speech actor value.
SPEECH_AVIF, SCIENCE_AVIF, PERK = '000004BB', '000004B8', '00094DD3'
NAMES = {SPEECH_AVIF: 'Speech', SCIENCE_AVIF: 'Science', PERK: 'Cherchez La Femme'}
FO4_SPEECH = 0x0100081C


def _check(op: int, value: float, av: int = SC.SPEECH, flags: int = 0) -> str:
    """One GetActorValue condition on the player (Target), raw hex."""
    return struct.pack('<B3xfIIIII', op | flags, value, C.FNV.index('GetActorValue'), av, 0, 1, 0).hex()


def _line(knam: str = '', *conds, **more) -> dict:
    """An FNV INFO with KNAM `knam` and raw conditions `conds`."""
    rec = {'FormID': '00000A01', 'ParentDIAL': '00000D01', 'DATA.Flags': '0', 'ConditionCount': str(len(conds)),
           **({KNAM: knam} if knam else {}), **more}
    return {**rec, **{f'Condition[{i}].Raw': raw for i, raw in enumerate(conds)}}


@pytest.mark.parametrize('op,value,text', [
    (0x60, 50.0, '[Speech 50] Hand it over.'), (0x40, 50.0, '[Speech 50] Hand it over.'),
    (0xA0, 49.0, '[Speech 49] Hand it over.'), (0x80, 50.0, '[Speech 50] Hand it over.')])
def test_fnv_tags_a_knam_line_with_its_conditions_raw_number(op, value, text):
    """int(value) whatever the operator: `> 50` shows 50, `<= 49` shows 49."""
    tag = Tags(NAMES, numbered=True).of(_line(SPEECH_AVIF, _check(op, value)))
    assert tagged('Hand it over.', tag) == text and shown(tag) == (SC.SPEECH, int(value))


def test_only_knam_tags_a_line_and_names_it():
    """No KNAM, no tag (a skill condition alone does not tag); a perk with no condition shows its name; a GetActorValue
    on a global shows no number."""
    tags = Tags(NAMES, numbered=True)
    assert tags.of(_line('', _check(0x60, 50.0))) is None
    assert tagged('Hi.', tags.of(_line(PERK))) == '[Cherchez La Femme] Hi.'
    assert tagged('Hi.', tags.of(_line(SPEECH_AVIF, _check(0x60, 0.0, flags=C.USE_GLOBAL)))) == '[Speech] Hi.'


def test_fo3_shows_the_name_alone_and_a_challenge_shows_no_number():
    """FO3: [Science] with no number and no check row, but the check is kept for the stats; a challenge in either
    game: [Speech] (its live chance has no row)."""
    tag = Tags(NAMES, numbered=False).of(_line(SCIENCE_AVIF, _check(0x60, 50.0, av=40)))
    assert tagged('Fix it.', tag) == '[Science] Fix it.' and shown(tag) is None and tag.check == (40, 50)
    challenge = Tags(NAMES, numbered=True).of(_line(SPEECH_AVIF, _check(0x60, 50.0), **{'DATA.Flags': '128'}))
    assert challenge == Tag('Speech', challenge=True) and tagged('Pay up.', challenge) == '[Speech] Pay up.'


class _Scripts:
    """The threshold globals: a FormID per name."""

    @staticmethod
    def speech_need(name: str) -> int:
        """Threshold global `name`'s FormID."""
        return 0x0A000100 + SC.NEED_GLOBALS.index(name)


def _ctdas(blob: bytes) -> list:
    """(op, value as FormID, function, param 1, run on, reference) per CTDA."""
    return [struct.unpack_from('<B3xIH2xIxxxxII', blob, at + 6) for at in range(0, len(blob), 38)]


def test_a_rolling_challenge_passes_at_its_threshold_and_its_failure_copy_below():
    """Average (DNAM 3): GetValue Speech >= TES4SpeechNeed3 on the player; the copy < it; any other line has no
    gate."""
    challenge = _line(**{'DNAM.SpeechChallenge': '3', 'DATA.Flags': str(0x80 | SC.SAY_ONCE)})
    rolls = SC.gate({**challenge, SC.ROLLS: True}, FO4_SPEECH, _Scripts)
    test = (SC.GET_VALUE, FO4_SPEECH, R.RUN_REFERENCE, C.PLAYER_REF)
    assert _ctdas(rolls) == [(SC.AT_LEAST | C.USE_GLOBAL, 0x0A000103, *test)]
    failed = SC.gate({**_line(), SC.FAILED: challenge}, FO4_SPEECH, _Scripts)
    assert _ctdas(failed) == [(SC.BELOW | C.USE_GLOBAL, 0x0A000103, *test)]
    assert SC.gate(challenge, FO4_SPEECH, _Scripts) == b''


def test_a_rolling_challenge_shows_its_levels_live_chance():
    """The menu row of a challenge that rolls, and of its failure copy, names its level's chance global; one no failure
    line answers always succeeds and has none."""
    scripts = SimpleNamespace(speech_chance=lambda name: 0x0A000200 + SC.CHANCE_GLOBALS.index(name))
    tag, challenge = Tag('Speech', challenge=True), _line(**{'DNAM.SpeechChallenge': '4', 'DATA.Flags': '128'})
    for line in ({**challenge, SC.ROLLS: True}, {**_line(), SC.FAILED: challenge}):
        assert SC.check_rows(0x99, line, tag, {}, scripts) == [(0x99, 0x0A000204, 0)]
    assert SC.check_rows(0x99, challenge, tag, {}, scripts) == []


def test_a_challenges_answer_starts_with_its_result(monkeypatch):
    """FO3's exe words, or the game's own; a failure line keeps its word where a mod edits it (no FAILED key)."""
    monkeypatch.setattr(SC, 'setting', lambda d, name, default: default)
    SC.outcomes.cache_clear()
    challenge = _line(**{'DATA.Flags': '128'})
    said = [SC.outcome('X', rec) for rec in (challenge, {**_line(), SC.FAILED: challenge},
                                             _line(ParentDIAL='000000FD'), _line())]
    SC.outcomes.cache_clear()
    assert said == ['[SUCCESS] ', '[FAILED] ', '[FAILED] ', '']


def test_saying_a_line_counts_what_the_engine_counts(monkeypatch):
    """A won challenge: its level's XP (FO3's 5/10/20/30/50); a check line: its skill and number; a failure copy:
    a Speech Failure and FO3's disposition penalty for the challenge's difficulty (its level's, here Very Hard 80); an
    untagged line: nothing."""
    monkeypatch.setattr(SC, 'challenge_xp', lambda export_dir: (0, 5, 10, 20, 30, 50))
    monkeypatch.setattr(SC, 'difficulty', lambda export_dir, rank: (-1.0, 10.0, 40.0, 55.0, 70.0, 80.0)[rank])
    builder = SimpleNamespace(export_dir='X', challenges=SimpleNamespace(kept=[1]),
                              writer=SimpleNamespace(derive_formid=lambda site, key: 0x77))
    form_map = {('av', SC.SPEECH): FO4_SPEECH}
    challenge = _line(**{'DNAM.SpeechChallenge': '5', 'DATA.Flags': str(0x80 | SC.SAY_ONCE)})
    assert SC.helpers(builder, challenge, Tag('Speech', challenge=True), form_map) == [
        (SC.CHECK_SCRIPT, {}, {'Xp': ('int', 50)})]
    assert SC.helpers(builder, _line(), Tag('Speech', (SC.SPEECH, 50)), form_map) == [
        (SC.CHECK_SCRIPT, {'Challenges': 0x77, 'Skill': FO4_SPEECH}, {'Required': ('int', 50)})]
    assert SC.helpers(builder, {**_line(), SC.FAILED: challenge}, None, form_map) == [
        (SC.FAILED_SCRIPT, {'Challenges': 0x77, 'Standings': 0x77}, {'Difficulty': ('float', 80.0)})]
    assert SC.helpers(builder, _line(), None, form_map) == []


def test_challenge_xp_is_the_masters_setting_else_the_exes(monkeypatch):
    """Fallout3.esm sets Very Easy to 5; the rest are the exe's 10/20/30/50; None gives none."""
    monkeypatch.setattr(SC, 'game_of', lambda export_dir: 'fallout3')
    monkeypatch.setattr(SC, 'setting', lambda d, name, default: 5.0 if name.endswith('VeryEasy') else default)
    SC.challenge_xp.cache_clear()
    assert SC.challenge_xp('X') == (0, 5, 10, 20, 30, 50)
    SC.challenge_xp.cache_clear()


def test_a_failure_copys_difficulty_is_its_levels_setting(monkeypatch):
    """Fallout3.esm's Easy is 40; a level the game leaves unset is the exe's (Very Hard 100); None (0) is -1."""
    gmst = [{'EditorID': 'iSpeechChallengeDifficultyEasy', 'DATA.Value': '40'}]
    monkeypatch.setattr(SC, 'export_records', lambda export_dir, sig: gmst)
    SC.difficulty.cache_clear()
    assert [SC.difficulty('Y', rank) for rank in (0, 2, 5)] == [-1.0, 40.0, 100.0]
    SC.difficulty.cache_clear()


def test_the_export_writes_info_knam():
    """FO3/FNV INFO KNAM (ActorValue/Perk) is exported as a FormID."""
    rec = Record('INFO', 0, 0, 0xA01, [Subrecord('KNAM', struct.pack('<I', 0x4BB))])
    assert 'KNAM.ActorValuePerk=000004BB' in export_deltas(rec)
