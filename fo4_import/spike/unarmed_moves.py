"""FNV's unarmed special moves as a spell on the actor an unarmed power attack hits, by which way the player moves.

FNV swaps the attack's animation for the move's; FO4 has no such animations, so the move's effect is cast instead
(entry point Apply Combat Hit Spell). FO4's own power-attack idles read the direction the same way.

See: docs/fork/fo4_perks.md#unarmed-moves
"""

import struct

from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.type_tests import FORM_KEY, skill_keyword
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: FO4 entry point Apply Combat Hit Spell, function Select Spell, its tabs (owner, weapon, target), EPFT of a spell.
HIT_SPELL, SELECT_SPELL, HIT_TABS, WEAPON_TAB, SPELL_PARAM = 51, 10, 3, 1, 5
#: CTDA operators equal, with the OR flag.
EQUAL, OR = 0x00, 0x01
#: Fallout4.esm's spell that staggers (its SPIT the shape of ours), its paralysis effect and the unarmed keyword.
STAGGER, PARALYZE, UNARMED_KEYWORD = 0x1D33D6, 0x18526E, 0x5240E
#: GetMovementDirection: forward, right, back, left (Fallout4.esm's power-attack idles).
FORWARD, RIGHT, BACK, LEFT = 1, 2, 3, 4
#: Entry point of each move (Legion Assault, Ranger Takedown, Khan Trick right/left) -> (directions, fells).
MOVES = {61: ((FORWARD,), False), 62: ((BACK,), True), 65: ((RIGHT,), False), 66: ((LEFT,), False)}
#: Seconds a felled target is down (FNV's knockdown spells', MissFortuneKnockdownSpell).
DOWN_SECONDS = 2
#: derive_formid key of the spell that fells.
KEY = 'SPEL FNV unarmed takedown'


def entry(perks, ep: int) -> tuple:
    """(DATA, {tab: conditions}, parameters) of FNV special move `ep` (MOVES) for `perks`' build."""
    directions, fells = MOVES[ep]
    owner = R.pack_ctda(EQUAL, 1.0, C.FO4.index('IsPowerAttacking'), 0)
    owner += b''.join(R.pack_ctda(EQUAL | OR * (i < len(directions) - 1), float(d),
                                  C.FO4.index('GetMovementDirection'), 0) for i, d in enumerate(directions))
    skill = perks.forms[FORM_KEY].keyword(skill_keyword(C.FNV_AV_NAMES.index('Unarmed')))
    has = C.FO4.index('HasKeyword')
    weapon = R.pack_ctda(EQUAL | OR, 1.0, has, UNARMED_KEYWORD) + R.pack_ctda(EQUAL, 1.0, has, skill)
    spell = takedown_spell(perks.builder) if fells else STAGGER
    return (bytes([HIT_SPELL, SELECT_SPELL, HIT_TABS]), {0: owner, WEAPON_TAB: weapon},
            [(b'EPFT', bytes([SPELL_PARAM])), (b'EPFD', struct.pack('<I', spell))])


def takedown_spell(builder) -> int:
    """The spell that fells the actor hit: FO4's paralysis for DOWN_SECONDS, written once per build."""
    made = getattr(builder, '_takedown_spell', None)
    if made is not None:
        return made
    fid = builder.new_id(KEY, key=KEY)
    shape = next(dict(subrecords(r.body)) for r, _ in walk(builder.fo4, b'SPEL') if r.form_id == STAGGER)
    body = pack_string_subrecord('EDID', 'FNV_UnarmedTakedown') + pack_subrecord('OBND', bytes(12))
    body += pack_subrecord('ETYP', shape[b'ETYP']) + pack_string_subrecord('DESC', '')
    body += pack_subrecord('SPIT', shape[b'SPIT']) + effect_pair(PARALYZE, 0.0, 0, DOWN_SECONDS)
    builder.writer.add_record('SPEL', pack_fo4_record('SPEL', fid, 0, body))
    builder._takedown_spell = fid
    return fid
