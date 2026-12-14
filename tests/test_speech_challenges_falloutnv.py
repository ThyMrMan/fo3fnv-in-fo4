"""FO3/FNV speech challenges: the rolled threshold, the failure plan and the shared copies."""

from record_convert.dialogue import speech_chance_falloutnv as chance
from script_convert.speech_challenges_falloutnv import reroll_line, speech_helper_psc, speech_script_name

#: Fallout 3's own settings (Fallout3.esm GMSTs, the Speech base from Fallout3.exe).
FO3 = [{'EditorID': name, 'DATA.Value': value} for name, value in (
    ('fSpeechChallengeMultiplier', '2.0'), ('fSpeechAutoSuccessThreshold', '0.9'),
    ('iSpeechChallengeDifficultyVeryEasy', '10'), ('iSpeechChallengeDifficultyEasy', '40'),
    ('iSpeechChallengeDifficultyAverage', '55'), ('iSpeechChallengeDifficultyHard', '70'),
    ('iSpeechChallengeDifficultyVeryHard', '80'))]


def _chance(speech: float, difficulty: float, s: dict) -> int:
    """Fallout3.exe 0x601ef0's percent, disposition neutral."""
    point = (1 + (speech - s['fSpeechChallengeSpeechBase']) * s['fSpeechChallengeMultiplier'] / 100) \
        * (100 - difficulty) / 100
    return 100 if point > s['fSpeechAutoSuccessThreshold'] else int(point * 100 + 0.5)


def test_threshold_matches_the_exe_roll():
    """Speech reaching a roll's threshold wins exactly when the exe's roll beats its chance."""
    s = chance.chance_settings(FO3)
    for difficulty in chance.difficulties(s):
        for roll in range(100):
            need = chance.speech_needed(chance.roll_point(roll, s), difficulty, s)
            for speech in range(0, 101, 3):
                assert (speech >= need - 1e-9) == (roll < _chance(speech, difficulty, s)), (difficulty, roll, speech)


def test_helper_bakes_the_settings():
    """The roll helper carries the game's numbers and every fragment calls it with each threshold."""
    psc = speech_helper_psc(chance.chance_settings(FO3))
    assert psc.startswith(f'ScriptName {speech_script_name()} Hidden')
    assert 'If point > 0.900001' in psc and '100.0 / 2.000000' in psc and 'Needed(point, 55.000000)' in psc
    assert reroll_line().endswith(f"Reroll({', '.join(chance.NEED_GLOBALS)})")
