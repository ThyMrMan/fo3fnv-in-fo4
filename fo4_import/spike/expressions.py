"""The faces FNV people show: a line's emotions and a person's mood as FO4's face keywords.

See: docs/fork/fo4_pipeline.md#faces-shown
"""

#: TRDA's face keyword for none: the speaker's own face (resting_face), else a neutral one.
OWN_FACE = 0xFFFFFFFF
#: Fallout4.esm's AnimFaceArchetype keywords.
AFRAID, ANGRY, DISGUST, HAPPY, IN_PAIN, SAD, SURPRISED = 0xFA84B, 0xFA84A, 0xC8674, 0xFA847, 0x100286, 0xFA848, 0xC8672
CONFIDENT, FRIENDLY, IRRITATED, TIRED = 0xC866C, 0xC866F, 0xC8670, 0xFA850
#: The face of each FNV emotion (INFO TRDT) from 1 on; 0 is neutral.
EMOTIONS = (ANGRY, DISGUST, AFRAID, SAD, HAPPY, SURPRISED, IN_PAIN)
#: The face of each FNV mood (AIDT) from 1 on; 0 is neutral.
MOODS = (AFRAID, IRRITATED, CONFIDENT, TIRED, FRIENDLY, ANGRY, SAD)
#: An emotion weaker than this, of the GECK's default 50, leaves the speaker's own face.
WEAK = 25


def line_faces(rec: dict) -> tuple:
    """The face keyword (or OWN_FACE) of each response of FNV line `rec`."""
    return tuple(_face(rec, f'Response[{i}].') for i in range(int(rec.get('ResponseCount', 0) or 0)))


def _face(rec: dict, response: str) -> int:
    """line_faces of the one response whose keys start with `response`."""
    kind, strength = (int(rec.get(response + key, 0) or 0) for key in ('EmotionType', 'EmotionValue'))
    return EMOTIONS[kind - 1] if 0 < kind <= len(EMOTIONS) and strength >= WEAK else OWN_FACE


def resting_face(ai_data: dict) -> list:
    """[the face keyword] of AI data `ai_data`'s mood; [] when neutral."""
    mood = int(ai_data.get('AIDT.Mood', 0) or 0)
    return [MOODS[mood - 1]] if 0 < mood <= len(MOODS) else []
