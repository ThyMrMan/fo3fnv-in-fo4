"""FO3/FNV Speech challenges and tagged checks on FO4 answer lines: the roll's gate, and what saying a line counts.

A challenge line that can fail (ROLLS) passes while the player's Speech reaches its level's rolled threshold
global; right after it, a copy of each failure line answering it (FAILED, conversation.with_failures) passes below
it. A roll sets the thresholds for the speaker's disposition as a talk opens and at each challenge and failure line's
end (F3NV_FalloutStandings.RollSpeech). Such an answer starts with the game's word for its result. Said from
a menu, a won challenge gives FO3's XP for its level and a Speech Success, another tagged line with a GetActorValue
condition counts a Speech Success or Failure by the player's value against its number, and a failure copy counts a
Speech Failure and lowers the speaker's disposition toward the player as FO3 does; it keeps its challenge said too
(SayTopics.converted), which leaves the list as in FO3.

See: docs/fork/fo4_pipeline.md#speech-challenges
"""

import functools
import json
import struct

from fo4_import.pipeline.export_index import export_records, setting
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.challenges import counting_quest
from fo4_import.spike.skill_tags import shown
from fo4_import.spike.standings import quest_id as standings_quest
from record_convert.character_data_falloutnv import ENGINE_SETTINGS, game_of
from record_convert.dialogue.speech_chance_falloutnv import (CHANCE_GLOBALS, NEED_GLOBALS, XP_SETTINGS, chance_settings,
                                                          difficulties, is_challenge, is_failure)

#: Hub line keys: a challenge line followed by failure copies; a failure copy's challenge line.
ROLLS, FAILED = '_rolls', '_failed'
#: A failure copy's script (counts a Speech Failure); a tagged line's (XP, Speech Successes or Failures).
FAILED_SCRIPT, CHECK_SCRIPT = 'F3NV_SpeechFailed', 'F3NV_SpeechCheck'
#: The settings of the word before a lost and a won challenge's answer, and the exe's defaults (no plugin sets them).
OUTCOMES = (('sSpeechChallengeFailure', '[FAILED]'), ('sSpeechChallengeSuccess', '[SUCCESS]'))
#: The Speech actor value (FO3 and FNV both list it at this index).
SPEECH = C.FNV_AV_NAMES.index('Speech')
#: FO4 GetValue; the >= and < operators; FNV INFO DATA flag Say Once.
GET_VALUE, AT_LEAST, BELOW, SAY_ONCE = C.FO4.index('GetValue'), 0x60, 0x80, 0x04


def checked(rec: dict) -> dict:
    """The line whose tag `rec` shows: a failure copy's challenge, else `rec`."""
    return rec.get(FAILED) or rec


def level(rec: dict) -> int:
    """Challenge line `rec`'s DNAM difficulty, None (0) to Very Hard (5)."""
    return min(max(int(rec.get('DNAM.SpeechChallenge', 0) or 0), 0), len(NEED_GLOBALS) - 1)


def says_once(rec: dict) -> bool:
    """Whether FNV line `rec` is Say Once."""
    return bool(int(rec.get('DATA.Flags', 0) or 0) & SAY_ONCE)


def gate(rec: dict, speech: 'int | None', scripts) -> bytes:
    """The CTDA on Hub line `rec`: a rolling challenge's Speech (FO4 actor value `speech`) at least its threshold
    global (`scripts`.speech_need); a failure copy's below it; b'' on any other line."""
    challenge = rec.get(FAILED)
    if not (challenge or rec.get(ROLLS)) or speech is None:
        return b''
    op, challenge = (BELOW, challenge) if challenge else (AT_LEAST, rec)
    threshold = struct.unpack('<f', struct.pack('<I', scripts.speech_need(NEED_GLOBALS[level(challenge)])))[0]
    return R.pack_ctda(op | C.USE_GLOBAL, threshold, GET_VALUE, speech, run_on=R.RUN_REFERENCE, ref=C.PLAYER_REF)


@functools.cache
def outcomes(export_dir: str) -> tuple:
    """The words before a lost and a won challenge's answer."""
    return tuple(setting(export_dir, name, default) for name, default in OUTCOMES)


def outcome(export_dir, rec: dict) -> str:
    """The word and space FNV line `rec` starts with: its challenge's result, or ''.
    See: docs/reference/fallout_dialogue_checks.md#the-fo3-roll
    """
    lost = FAILED in rec or is_failure(rec)
    return f'{outcomes(str(export_dir))[not lost]} ' if lost or is_challenge(rec) else ''


@functools.cache
def challenge_xp(export_dir: str) -> tuple:
    """A won challenge's XP by DNAM level, from the game's settings or its exe's."""
    with open(ENGINE_SETTINGS[game_of(export_dir)], encoding='utf-8') as handle:
        defaults = json.load(handle)['settings']
    return (0, *(int(setting(export_dir, name, float(defaults.get(name, 0)))) for name in XP_SETTINGS))


@functools.cache
def difficulty(export_dir: str, rank: int) -> float:
    """DNAM level `rank`'s difficulty, from the game's settings or its exe's."""
    return difficulties(chance_settings(export_records(export_dir, 'GMST')))[rank]


def check_rows(fid: int, rec: dict, tag, form_map: dict, scripts) -> list:
    """[(answer INFO `fid`, FO4 actor value, number needed)]: the links file row of line `rec`'s `tag`'s number; of a
    challenge that rolls, (`fid`, its level's chance global of `scripts`, 0); [] without either.
    See: docs/fork/fo4_dialogue_menu_plan.md#converter
    """
    if tag and tag.challenge:
        rolls = rec.get(ROLLS) or rec.get(FAILED)
        return [(fid, scripts.speech_chance(CHANCE_GLOBALS[level(checked(rec))]), 0)] if rolls else []
    check = shown(tag)
    skill = form_map.get(('av', check[0])) if check else None
    return [(fid, skill, check[1])] if skill else []


def helpers(builder, rec: dict, tag, form_map: dict) -> list:
    """The scripts answer line `rec` (its `tag`, skill_tags.Tags.of) carries for what saying it counts.
    See: docs/reference/fallout_dialogue_checks.md#the-tag-both-games
    """
    challenges = getattr(builder, 'challenges', None)
    counter = {'Challenges': counting_quest(builder.writer)} if challenges and challenges.kept else {}
    challenge = rec.get(FAILED)
    if challenge:
        lost = {'Difficulty': ('float', difficulty(str(builder.export_dir), level(challenge)))}
        return [(FAILED_SCRIPT, {**counter, 'Standings': standings_quest(builder)}, lost)]
    if tag is None:
        return []
    if tag.challenge:
        return [(CHECK_SCRIPT, {}, {'Xp': ('int', challenge_xp(str(builder.export_dir))[level(rec)])})]
    skill = form_map.get(('av', tag.check[0])) if tag.check else None
    return [(CHECK_SCRIPT, {**counter, 'Skill': skill}, {'Required': ('int', tag.check[1])})] if skill else []
