"""FNV karma and infamy from the player's kills and crimes, on Fallout 4, for the cell spike.

FNV's engine scores these itself (read from FalloutNV.exe,
character_rules.md#fallout-karma-and-infamy): a
kill's karma by the victim's alignment when a crime-tracking faction claims
it, a theft's unless the owner is evil, and infamy with a reputation for a
reported murder (major) or a kill in a fight or reported theft (minor). The
same lists and amounts come from the character data (`character_data`,
`amount_table`): the actors of each alignment and the evil and
crime-tracking factions (as built here: FNV's NPCs, creatures and factions
on their FO4 records), each reputation's FormList (reputation.py) and the
crime-tracking factions answering to it, and the settings' amounts. Each
crime-tracking faction also gets two globals counting the player's major and
minor crimes against it, which FO3/FNV's crime-count tests read through the
NPCs' MajorCrimes and MinorCrimes helper actor values.

A start-game quest runs F3NV_FalloutStandings with them, its player alias
F3NV_FalloutStandingsPlayer (every item taken, every change of location).
Three event quests hear the Story Manager's kill (KILL), assault (ASSU) and
crime-gold (ADCR) events, from quest nodes added after the last child of
Fallout4.esm's own event nodes, sharing the event, so vanilla's still run.

See: docs/fork/fo4_pipeline.md#standings
See: docs/fork/fo4_pipeline.md#crime-counts
"""

import struct
from pathlib import Path

from fo4_import.base.source import plugin_name
from fo4_import.base.support_records import pack_event_quest, pack_global, pack_story_node
from fo4_import.base.vmad import object_scripts, quest_fragments
from fo4_import.pipeline.export_index import export_records, setting
from fo4_import.spike import records as R
from fo4_import.spike.combat_styles import fnv_settings
from fo4_import.spike.karma_amounts import ALIGNMENT_LISTS, amount_table
from fo4_import.spike.reputation import KARMA_KEY
from fo4_import.spike.setting_edits import changed
from fo4_import.spike.type_tests import MINOR_CRIME
from record_convert.base.plugin_reader import first_sub, walk
from record_convert.character_data_falloutnv import character_data, game_of
from record_convert.dialogue.speech_chance_falloutnv import (CHANCE_GLOBALS, DIFFICULTY_SETTINGS, NEED_GLOBALS,
                                                          chance_settings, difficulties)
from record_convert.record_types.crime_falloutnv import ENEMY_LIST_EDID

#: derive_formid site of this module's records (key: what each is).
SITE = 'FNV standings'
#: The scripts: the rules on the start-game quest and its player alias's.
SCRIPT, PLAYER_SCRIPT = 'F3NV_FalloutStandings', 'F3NV_FalloutStandingsPlayer'
#: Each event quest's script and Fallout4.esm's Story Manager event node: Kill Actor, AssualtActorEvent, CrimeGoldEvent.
EVENTS = {b'KILL': ('F3NV_FalloutKillEvent', 0x034A37), b'ASSU': ('F3NV_FalloutAssaultEvent', 0x245FCF),
          b'ADCR': ('F3NV_FalloutCrimeEvent', 0x245FD3)}
#: The crime counts each crime-tracking faction keeps (F3NV_FalloutStandings' MajorCounts and MinorCounts).
COUNTS = ('Major', 'Minor')
#: The list of crime-tracking factions: F3NV_FalloutStandings' property and its derive_formid key.
CRIME_LIST = 'CrimeFactions'
#: The player reference (alias forced to it).
PLAYER = 0x14
#: Fallout4.esm's keyword a person carries (a murder reads the NPC amount).
NPC_KEYWORD = 'ActorTypeNPC'
#: The export types the character data needs here.
DATA_TYPES = ('NPC_', 'CREA', 'LVLN', 'LVLC', 'FACT', 'REPU', 'GMST')
#: F3NV_FalloutStandings' disposition properties -> the game settings they hold (fo4_pipeline.md#disposition).
DISPOSITION_SETTINGS = {'DispositionBase': 'fDispActorCharBase', 'DispositionActorMult': 'fDispActorCharMult',
                        'DispositionPlayerMult': 'fDispTargetCharMult'}
#: F3NV_FalloutStandings' Speech challenge properties -> the settings they hold (speech_chance_falloutnv.chance_settings).
SPEECH_SETTINGS = {'SpeechBase': 'fSpeechChallengeSpeechBase', 'SpeechMult': 'fSpeechChallengeMultiplier',
                   'SpeechAutoSuccess': 'fSpeechAutoSuccessThreshold',
                   'SpeechDispositionBase': 'fSpeechChallengeDispositionBase',
                   'SpeechDispositionMult': 'fSpeechChallengeDispositionMultiplier',
                   'SpeechFailureBase': 'fSpeechChallengeFailureBase',
                   'SpeechFailureMult': 'fSpeechChallengeFailureMultiplier'}
#: F3NV_FalloutStandings' karma change texts -> the game settings they hold.
KARMA_TEXTS = {prop: f's{prop}' for prop in ('KarmaMajorGained', 'KarmaMajorLost', 'KarmaMinorGained', 'KarmaMinorLost')}
#: The change past which karma is major (iKarmaChangeThreshold, the engine's default); the sounds a change plays.
KARMA_MAJOR = ('iKarmaChangeThreshold', 250)
KARMA_SOUNDS = {'KarmaUp': 'UIKarmaUp', 'KarmaDown': 'UIKarmaDown'}
#: F3NV_FalloutStandings' CrimeDays <- the game's setting: the days a crime keeps its factions hostile.
CRIME_DAYS = ('CrimeDays', 'iCoolDownTimerSetting')


def quest_id(builder) -> int:
    """The standings quest's FormID (STANDINGS_PROPERTY in converted scripts)."""
    return builder.writer.derive_formid(SITE, 'quest')


def crime_list_id(builder) -> int:
    """The FormID of the CRIME_LIST FormList (scripts' TES4TrackCrimeFactions)."""
    return builder.writer.derive_formid(SITE, CRIME_LIST)


def last_child(fo4: bytes, parent: int) -> int:
    """The last of Fallout4.esm Story Manager node `parent`'s children (none naming it as its previous); 0 if none."""
    children = {rec.form_id: struct.unpack('<I', first_sub(rec.body, b'SNAM') or bytes(4))[0]
                for rec, _ in walk(fo4, b'SMQN', b'SMBN', b'SMEN')
                if struct.unpack('<I', first_sub(rec.body, b'PNAM') or bytes(4))[0] == parent}
    previous = set(children.values())
    return next((fid for fid in sorted(children) if fid not in previous), 0)


def keyword(fo4: bytes, edid: str) -> int:
    """The FormID of Fallout4.esm's keyword `edid`."""
    return next(r.form_id for r, _ in walk(fo4, b'KYWD') if (first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode() == edid)


class Standings:
    """The records of FNV's karma and infamy rules, written through a cell builder."""

    def __init__(self, builder, export_dir: Path):
        """The character data of `export_dir`'s game, for `builder`."""
        self.builder, self.game, self.export_dir = builder, game_of(str(export_dir)), export_dir
        by_type = {sig: list(export_records(export_dir, sig)) for sig in DATA_TYPES}
        self.doc = character_data(by_type, [], plugin_name(export_dir), self.game)
        self.gmsts = by_type['GMST']
        self.settings = {r.get('EditorID'): r.get('DATA.Value') for r in self.gmsts}

    def build(self) -> None:
        """Write the lists, the rules quest and its player alias, the event quests and their Story Manager nodes."""
        writer = self.builder.writer
        quest = quest_id(self.builder)
        objects, values = self._lists(), self._amounts()
        objects.update(Karma=self.builder.reputation_slots[KARMA_KEY], ActorTypeNPC=keyword(self.builder.fo4, NPC_KEYWORD),
                       PlayerEnemyFactions=self.builder.scripts.form_list(ENEMY_LIST_EDID),
                       MinorCrimeWeapon=self.builder.type_keywords.keyword(MINOR_CRIME))
        objects.update({prop: self.builder.sounds.named(edid) for prop, edid in KARMA_SOUNDS.items()})
        values.update({**self._karma_texts(), **self._speech_levels()})
        vmad = quest_fragments('', [], aliases=[(0, quest, [(PLAYER_SCRIPT, {}, {})])], scripts=[(SCRIPT, objects, values)])
        writer.add_record('QUST', R.pack_qust(quest, 'FNV_Standings', '', 0, [], 'Player', PLAYER, vmad))
        self.builder.held.update({quest} if changed(self.builder, self._numbers) or self.adds_reputation else ())
        for event, (script, parent) in EVENTS.items():
            name = event.decode().title()
            fid, node = writer.derive_formid(SITE, f'{name} quest'), writer.derive_formid(SITE, f'{name} node')
            writer.add_record('QUST', pack_event_quest(fid, f'FNV_Standings{name}', event,
                                                       object_scripts([(script, {'Standings': quest}, {})])))
            writer.add_record('SMQN', pack_story_node(node, f'FNV_Standings{name}Node', parent,
                                                      last_child(self.builder.fo4, parent), (fid,)))
        used = (SCRIPT, PLAYER_SCRIPT, *(script for script, _ in EVENTS.values()))
        self.builder.scripts.used += [s for s in used if s not in self.builder.scripts.used]
        self.builder.counts['standings quests'] = 1 + len(EVENTS)

    def _actor(self, fnv: int) -> 'int | None':
        """FNV actor base `fnv`'s FO4 record when the build made it."""
        return self.builder.npc_ids.get(fnv) or self.builder.creatures.made.get(fnv)

    def _lists(self) -> dict:
        """{property: FormList} of the alignment, crime and evil faction lists, and Reputations/ReputationFactions.
        See: docs/fork/fo4_pipeline.md#standings-mods
        """
        out, alignments, factions = {}, self.doc.get('alignments', {}), self.doc.get('factions', [])
        for prop, name in ALIGNMENT_LISTS:
            out[prop] = self._list(prop, [f for _, fnv in alignments.get(name, []) for f in [self._actor(fnv)] if f])
        crime = [r['form'][1] for r in factions if r['crime']]
        out[CRIME_LIST] = self._list(CRIME_LIST, [self.builder.fnv_id(fnv) for fnv in crime])
        out.update({f'{kind}Counts': self._list(f'{kind}Counts', [self._count(kind, fnv) for fnv in crime])
                    for kind in COUNTS})
        out['EvilFactions'] = self._list('EvilFactions', [self.builder.fnv_id(r['form'][1]) for r in factions if r['evil']])
        answering = {}
        for row in factions:
            if row['crime'] and row['reputation']:
                answering.setdefault(row['reputation'][1], []).append(self.builder.fnv_id(row['form'][1]))
        reputations = sorted(answering)
        self.adds_reputation = bool(self.builder.built) and any(map(self.builder.ids.is_own, reputations))
        self.reputations = ([self.builder.fnv_id(r) for r in reputations],
                            [self._list(f'ReputationFactions{r & 0xFFFFFF:08X}', answering[r]) for r in reputations])
        return out

    def _count(self, kind: str, fnv: int) -> int:
        """Write the global counting the player's `kind` crimes against crime-tracking FNV faction `fnv`; its FormID.
        See: docs/fork/fo4_pipeline.md#crime-counts
        """
        local = fnv & 0xFFFFFF
        fid = self.builder.writer.derive_formid(SITE, f'{kind} crimes {local:06X}')
        self.builder.writer.add_record('GLOB', pack_global(fid, f'FNV_Standings{kind}Crimes{local:06X}', 'l'))
        return fid

    def _list(self, name: str, forms: list) -> int:
        """Write form list FNV_Standings`name` of `forms`; its FormID."""
        fid = self.builder.writer.derive_formid(SITE, name)
        self.builder.writer.add_record('FLST', R.pack_flst(fid, f'FNV_Standings{name}', forms))
        return fid

    def _numbers(self, settings: dict) -> dict:
        """What the quest's numbers are made from under `settings` (setting_edits.changed)."""
        names = (*DISPOSITION_SETTINGS.values(), *SPEECH_SETTINGS.values(), *DIFFICULTY_SETTINGS, CRIME_DAYS[1],
                 KARMA_MAJOR[0])
        return {**amount_table(settings, self.game), **{name: settings.get(name) for name in names}}

    def _speech_levels(self) -> dict:
        """Each Speech challenge level's difficulty and the globals the script sets for it: the Speech the roll needs, the
        chance in percent.
        See: docs/fork/fo4_pipeline.md#speech-challenges
        """
        scripts = self.builder.scripts
        return {'SpeechDifficulties': ('floats', difficulties(chance_settings(self.gmsts))),
                'SpeechNeeds': ('objects', [scripts.speech_need(name) for name in NEED_GLOBALS]),
                'SpeechChances': ('objects', [scripts.speech_chance(name) for name in CHANCE_GLOBALS])}

    def _karma_texts(self) -> dict:
        """The KARMA_TEXTS strings and KARMA_MAJOR, masters' settings too."""
        out = {prop: ('string', setting(self.export_dir, edid, '')) for prop, edid in KARMA_TEXTS.items()}
        return {**out, 'KarmaMajorChange': ('float', setting(self.export_dir, *KARMA_MAJOR))}

    def _amounts(self) -> dict:
        """The script's value properties: the amounts (amount_table), the disposition settings the game has
        (DISPOSITION_SETTINGS), the Speech challenge settings (SPEECH_SETTINGS), CRIME_DAYS and the reputation lists."""
        table, out = amount_table(self.doc.get('settings', {}), self.game), {}
        for prop, value in table.items():
            out[prop] = ('floats', value) if prop.startswith('KillKarma') else ('ints', value) if isinstance(value, list) \
                else ('float', value)
        out.update({prop: ('float', float(self.settings[edid])) for prop, edid in DISPOSITION_SETTINGS.items()
                    if self.settings.get(edid) is not None})
        speech = chance_settings(self.gmsts)
        out.update({prop: ('float', speech[edid]) for prop, edid in SPEECH_SETTINGS.items()})
        out[CRIME_DAYS[0]] = ('int', int(fnv_settings(self.export_dir)[CRIME_DAYS[1]]))
        reputations, answering = self.reputations
        out.update(Reputations=('objects', reputations), ReputationFactions=('objects', answering))
        return out
