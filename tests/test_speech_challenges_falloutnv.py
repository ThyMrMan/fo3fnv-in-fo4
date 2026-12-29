"""FO3/FNV speech challenges: the rolled threshold, and the script that sets it as a talk opens."""

import re
from pathlib import Path

from record_convert.dialogue import speech_chance_falloutnv as chance
from script_convert import target

SCRIPTS = Path(__file__).resolve().parents[1] / 'script_convert' / 'static_scripts' / 'fallout4'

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


def _needed(rolled: float, liking: float, difficulty: float, s: dict) -> float:
    """F3NV_FalloutStandings.SetSpeech's `needed`, its Papyrus read as Python."""
    psc = (SCRIPTS / 'F3NV_FalloutStandings.psc').read_text(encoding='utf-8')
    share, needed = (re.search(found, psc)[1] for found in ('Float share = (.*)', 'needed = (SpeechBase.*)'))
    names = {'factor': liking, 'rolled': rolled, 'SpeechBase': s['fSpeechChallengeSpeechBase'],
             'SpeechMult': s['fSpeechChallengeMultiplier']}
    names['share'] = eval(share.replace('SpeechDifficulties[i]', str(difficulty)), names)
    return eval(needed, names)


def test_the_script_rolls_with_the_speakers_disposition():
    """At a neutral speaker SetSpeech's threshold is speech_needed's; one who likes the player needs less."""
    s = chance.chance_settings(FO3)
    for difficulty in chance.difficulties(s):
        assert abs(_needed(0.455, 1.0, difficulty, s) - chance.speech_needed(0.455, difficulty, s)) < 1e-6
        assert _needed(0.455, 1.7, difficulty, s) < _needed(0.455, 1.0, difficulty, s) < _needed(0.455, 0.7, difficulty, s)


def test_every_challenge_and_failure_line_rolls_the_next():
    """Their End fragment asks the standings quest, with the speaker."""
    assert target.ROLL_SPEECH == '  TES4Standings.RollSpeech(akSpeakerRef as Actor)'
    assert 'Function RollSpeech(Actor speaker)' in (SCRIPTS / 'F3NV_FalloutStandings.psc').read_text(encoding='utf-8')
