"""FO3/FNV's actor alignment (GetIsAlignment) on Fallout 4, as keyword and karma tests.

FO3/FNV sort an actor into very evil, evil, neutral, good or very good by its
karma (ACBS, through Use Traits templates: character_data_falloutnv's
actor_alignments) and GetIsAlignment tests it. A Fallout 4 NPC has no karma, so
the build stamps a keyword per alignment other than neutral on the NPCs and
creatures it converts (template actors take it with their template's keywords),
and a test becomes HasKeyword (neutral: none of the four). The player carries
no keyword: a test on the player, or on a line's target (the player FO3/FNV
dialogue speaks to), reads the karma global by the game's fAlign thresholds.

See: docs/fork/fo4_perks.md#alignment
"""

import json
from pathlib import Path

from fo4_import.pipeline.export_index import export_records, setting
from fo4_import.spike import conditions as C
from fo4_import.spike.records import RUN_REFERENCE, RUN_TARGET
from record_convert.character_data_falloutnv import ALIGNMENTS, ENGINE_SETTINGS, actor_alignments, game_of
from record_convert.record_types.reputation_falloutnv import KARMA_AV

#: form_map key of the build's Alignments (say_topics.conditions_of).
FORM_KEY = 'alignments'
#: The FNV and FO3 condition function, and its parameter's alignments in enum order (xEdit wbAlignmentEnum).
ALIGNMENT = 'GetIsAlignment'
PARAMS = ('good', None, 'evil', 'very_good', 'very_evil')
#: EditorID of each alignment's keyword (character_data's names).
KEYWORDS = {'very_evil': 'FNV_AlignmentVeryEvil', 'evil': 'FNV_AlignmentEvil', 'good': 'FNV_AlignmentGood',
            'very_good': 'FNV_AlignmentVeryGood'}
#: The export types an actor's alignment is resolved from.
ACTOR_TYPES = ('NPC_', 'CREA', 'LVLN', 'LVLC')
#: CTDA comparisons and each one's opposite.
EQUAL, GREATER, AT_LEAST, BELOW, AT_MOST = 0x00, 0x40, 0x60, 0x80, 0xA0
OPPOSITE = {0x00: 0x20, 0x20: 0x00, 0x40: 0xA0, 0xA0: 0x40, 0x60: 0x80, 0x80: 0x60}
COMPARE = 0xE0
#: The player reference.
PLAYER_REF = 0x14


class Alignments:
    """Each converted actor's alignment keyword, and the game's alignment thresholds."""

    def __init__(self, keywords, export_dir: Path):
        """Keywords via `keywords` (TypeKeywords) for `export_dir`'s actors."""
        self.keywords, self.export_dir, self.actors, self.settings = keywords, export_dir, None, None

    def _settings(self) -> dict:
        """The four fAlign thresholds: the plugin's (masters' too), else the engine's."""
        if self.settings is None:
            with open(ENGINE_SETTINGS[game_of(str(self.export_dir))], encoding='utf-8') as handle:
                engine = json.load(handle)['settings']
            self.settings = {name: setting(self.export_dir, name, engine[name]) for _, name, _ in ALIGNMENTS}
        return self.settings

    def of(self, fnv: int) -> list:
        """The keyword of FNV actor `fnv`'s alignment; [] when neutral or unresolved."""
        if self.actors is None:
            by_type = {sig: export_records(self.export_dir, sig) for sig in ACTOR_TYPES}
            self.actors = actor_alignments(by_type, self._settings())
        name = self.actors.get(fnv)
        return [self.keywords.keyword(KEYWORDS[name])] if name else []

    def tests(self, cond: dict) -> 'tuple | None':
        """(FNV conditions, joined by OR) that hold when GetIsAlignment `cond` does; None when it settles."""
        holds, fails = C.compare(cond, 1.0), C.compare(cond, 0.0)
        if holds == fails or cond['op_flags'] & C.USE_GLOBAL or not 0 <= cond['p1'] < len(PARAMS):
            return None
        name = PARAMS[cond['p1']]
        on_player = cond['run_on'] == RUN_TARGET or cond['run_on'] == RUN_REFERENCE and cond['ref'] == PLAYER_REF
        if on_player:
            atoms = [{**cond, 'func': 'GetActorValue', 'p1': KARMA_AV, 'p2': 0, 'op_flags': op, 'value': value}
                     for op, value in self._band(name)]
        else:
            names = [name] if name else list(KEYWORDS)
            atoms = [{**cond, 'func': 'HasKeyword', 'p1': self.keywords.keyword(KEYWORDS[n]), 'p2': 0,
                      'op_flags': EQUAL, 'value': 1.0 if name else 0.0} for n in names]
        if holds:
            return atoms, False
        return [{**a, 'op_flags': OPPOSITE[a['op_flags']]} for a in atoms], True

    def _band(self, name: 'str | None') -> list:
        """[(comparison, karma)] all holding for alignment `name` (None: neutral), as Fallout sorts karma."""
        s = self._settings()
        very_evil, evil = s['fAlignVeryEvilMaxKarma'], s['fAlignEvilMaxKarma']
        good, very_good = s['fAlignGoodMinKarma'], s['fAlignVeryGoodMinKarma']
        return {'very_evil': [(AT_MOST, very_evil)], 'evil': [(GREATER, very_evil), (AT_MOST, evil)],
                'very_good': [(AT_LEAST, very_good)], 'good': [(AT_LEAST, good), (BELOW, very_good)],
                None: [(GREATER, evil), (BELOW, good)]}[name]


def aligned(conds: list, alignments: 'Alignments | None') -> 'list | None':
    """Parsed FNV conditions with each GetIsAlignment as Alignments.tests; None when one cannot be (no alignments,
    settles to a constant, or several conditions that must all hold inside an OR group)."""
    out = []
    for i, cond in enumerate(conds):
        if cond['func'] != ALIGNMENT:
            out.append(cond)
            continue
        found = alignments.tests(cond) if alignments else None
        if found is None:
            return None
        atoms, either = found
        grouped = cond['op_flags'] & C.OR_NEXT or (i and conds[i - 1]['op_flags'] & C.OR_NEXT)
        if len(atoms) > 1 and grouped and not either:
            return None
        for j, atom in enumerate(atoms):
            joined = cond['op_flags'] & C.OR_NEXT if j == len(atoms) - 1 else (C.OR_NEXT if either else 0)
            out.append({**atom, 'op_flags': atom['op_flags'] & COMPARE | joined})
    return out
