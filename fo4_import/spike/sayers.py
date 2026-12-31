"""Who converted scripts have say a topic, and which of its lines that can play.

An FNV topic holds the lines of every quest that has some; a script's Say plays the first whose conditions pass, the
highest quest priority first. FO4's topic belongs to one quest, so a Say of a topic several quests share needs one
topic of the lines its speakers could say.

See: docs/fork/fo4_pipeline.md#shared-said
"""

from collections import defaultdict
from pathlib import Path

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.script import PACKAGE, prefix, record_name
from script_convert.constants import papyrus_script_name, source_names

#: FNV base types a script runs on when placed (SCRI).
SCRIPTED_BASES = ('NPC_', 'CREA', 'ACTI', 'TACT', 'CONT', 'DOOR', 'FURN', 'MISC', 'BOOK', 'NOTE', 'TERM', 'LIGH',
                  'ARMO', 'WEAP', 'ALCH', 'AMMO', 'KEYM')
#: Speakers in a converted script (lower case): its own reference, a package's actor, the player.
SELF, PACKAGE_SPEAKER, PLAYER_WORDS = 'self', 'akspeakerref', ('player', 'game.getplayer()')
#: The player's base; the topic a Say GREETING names (lower case); a CTDA's comparison bits.
PLAYER_BASE, GREETING_NAME, COMPARE = 0x7, 'greeting', 0xE0


class Sayers:
    """The FNV bases converted scripts have say each topic."""

    def __init__(self, export_dir: Path, scripts: list):
        """`scripts`: [(name, script_facts.Facts)]."""
        self.calls = defaultdict(set)
        added = {word.lower() for _, found in scripts for kind, prop in found.properties if kind == 'Package'
                 for word in source_names(prop, True)}
        for name, found in scripts:
            for speaker, topic in found.sayers:
                for word in source_names(topic, True):
                    self.calls[word.lower()].add((speaker, name))
        calls = set().union(*self.calls.values())
        self.known = {(word, script): {PLAYER_BASE} for word, script in calls if word in PLAYER_WORDS}
        self._placed(export_dir, calls)
        self._carried(export_dir, {script for word, script in calls if word == SELF})
        self._packaged(export_dir, {script for word, script in calls if word == PACKAGE_SPEAKER}, added)

    def _placed(self, export_dir: Path, calls: set) -> None:
        """Know the base of each reference a call names."""
        words = {word for word, _ in calls}
        bases = {name: int(r['NAME'], 16) for sig in ('REFR', 'ACHR', 'ACRE') for r in export_records(export_dir, sig)
                 if (name := (r.get('EditorID') or '').lower()) in words}
        self.known.update({(word, script): {bases[word]} for word, script in calls if word in bases})

    def _carried(self, export_dir: Path, scripts: set) -> None:
        """Know the bases carrying (SCRI) each of `scripts`, which say on Self; one nobody carries never runs."""
        self.known.update({(SELF, name): set() for name in scripts})
        names = {r['FormID'].upper(): name for r in (export_records(export_dir, 'SCPT') if scripts else ())
                 if (name := papyrus_script_name(r.get('EditorID', ''), prefix()).lower()) in scripts}
        for rec in (r for sig in (SCRIPTED_BASES if names else ()) for r in export_records(export_dir, sig)):
            name = names.get(rec.get('SCRI', '').upper())
            if name:
                self.known[(SELF, name)].add(int(rec['FormID'], 16))

    def _packaged(self, export_dir: Path, scripts: set, added: set) -> None:
        """Know the actors listing the package of each of `scripts`, whose speaker says, unless a script adds it in
        play (`added`: EditorIDs, lower case); one nobody lists or adds never runs."""
        packs = {r['FormID'].upper(): name for r in (export_records(export_dir, 'PACK') if scripts else ())
                 if (name := record_name(PACKAGE, r['FormID']).lower()) in scripts
                 and (r.get('EditorID') or '').lower() not in added}
        self.known.update({(PACKAGE_SPEAKER, name): set() for name in packs.values()})
        for rec in (r for sig in (('NPC_', 'CREA') if packs else ()) for r in export_records(export_dir, sig)):
            for name in {packs[v.upper()] for k, v in rec.items() if k.startswith('AIPackage[') and v.upper() in packs}:
                self.known[(PACKAGE_SPEAKER, name)].add(int(rec['FormID'], 16))

    def bases(self, topic: str) -> tuple:
        """(the bases that say `topic` (lower case), whether every speaker is known)."""
        calls = self.calls.get(topic, set())
        return set().union(*(self.known.get(c, ()) for c in calls)), all(c in self.known for c in calls)


def said_greetings(sayers: Sayers, greetings: list) -> list:
    """The `greetings` lines (FNV GREETING, in topic order) whose GetIsID names a base the scripts of `sayers` have say
    GREETING: the lines such a Say plays.
    See: docs/fork/fo4_pipeline.md#said-greeting
    """
    bases = sayers.bases(GREETING_NAME)[0]
    return [rec for rec in greetings if any(c['func'] == 'GetIsID' and c['p1'] in bases and c['value'] == 1
                                            and not c['op_flags'] & COMPARE for c in map(C.parse, C.raws(rec)))]


def quest_of(line: dict) -> str:
    """The FormID (upper case) of FNV `line`'s quest."""
    return line.get('QSTI.Quest', '').upper()


def shared_lines(say, scope, quests: list) -> dict:
    """{topic EditorID: its FNV lines} of each topic the plugin's own scripts say (`say`, SayTopics) whose lines sit in
    several quests the game can run (the build's `quests`, records, or a built master's): those a speaker could say
    (`scope`, QuestScope; every one when a speaker is known only in play), highest quest priority first.
    See: docs/fork/fo4_pipeline.md#shared-said
    """
    runs = {q['FormID'].upper() for q in quests} | {quest for quest in say.theirs if say.in_master(quest)}
    rank = {q['FormID'].upper(): int(q.get('DATA.Priority', 0) or 0) for q in export_records(say.export_dir, 'QUST')}
    out = {}
    for dial, rec in say.dials.items():
        name = rec.get('EditorID') or ''
        if name.lower() not in say.sayers.calls or name.lower() == GREETING_NAME:
            continue
        lines = [line for line in say.every_line(dial) if quest_of(line) in runs]
        if len({quest_of(line) for line in lines}) < 2:
            continue
        bases, every = say.sayers.bases(name.lower())
        if every and all(scope.speakers(base) for base in bases):
            bases = scope.heirs(bases)
            lines = [line for line in lines if scope.says(line, bases)]
        if lines:
            out[name] = sorted(lines, key=lambda line: (-rank.get(quest_of(line), 0), say.position(line)))
    return out
