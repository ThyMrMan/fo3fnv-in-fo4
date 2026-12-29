"""FNV radio programs as Fallout 4 station scenes, for the cell spike.

An FNV station says its quest's radio lines: RadioHello first, then each
line's Choices name the topics that may follow (Radio New Vegas: intro,
news, sign-off, song intro, songs; Black Mountain: a song, then a segment
whose lines run in order and end on a song). A line whose response plays a
sound is a song.

On Fallout 4 the program is a scene per step: a step is the set of topics a
line chooses from (RadioHello the first). Its scene has a Radio phase per
topic, each after the first tried only while nothing is said yet
(`Said`), so the first topic with a passing line speaks, then a phase per
song of those topics, gated on `CurrentSong` and playing the song's sound
record. Each line carries F3NV_RadioLine, which tells F3NV_RadioPlaylist as
it begins that it was said, its song, its topic and the step its Choices make
(back to the first without any); a line whose Link From names topics tests the
last one said (`LastTopic`). Each scene's end fragment (F3NV_RadioScene) starts
that step when a line was said; a step with nothing to say ends there, and
the playlist's timer starts the first step again (RadioFailsafeScript's
role). Lines are said by speaker NPCs on the FNV voice types their
recordings are filed under, named on the Host alias's Voice Types, as
RadioSubway's announcer.

See: docs/fork/fo4_radio.md#steps-model
"""

import functools
import struct
from collections import Counter, deque
from pathlib import Path, PurePosixPath

from fo4_import.base.install import source_walk
from fo4_import.base.support_records import pack_mesg
from fo4_import.base.vmad import scene_fragments
from fo4_import.base.writer import pack_topic
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.holotapes import TOPIC, pack_scene, speaker_npc
from fo4_import.spike.say_topics import OR, VM_QUEST_VARIABLE, fids, follows, line_script
from fo4_import.spike.voice import fnv_folders, index_recordings
from fo4_import.spike.voice_types import fnv_voice_types
from fo4_import.pipeline.export_index import export_file, master_views
from record_convert.base.plugin_reader import first_sub
from record_convert.base.writer import pack_string_subrecord

#: FNV's radio topic every station's program starts at (RadioHello).
RADIO_HELLO = '00000126'
#: FNV topic type Radio.
RADIO_TOPIC = '7'
#: FNV INFO flag Goodbye: the line ends its station's run.
GOODBYE = 0x01
#: FNV voice type MaleAdult01Default, for a station whose lines all play sounds (Fallout 3's distress signals).
DEFAULT_VOICE = 0x2D
#: The station quest's transmitter alias; step scene flags (RadioSilverShroudQuest_Music's, started by script).
HOST_ALIAS, PLAYLIST_FLAGS = 2000, 0x104
#: The station quest's script, a line's script, and the step scenes' end fragment script and function.
PLAYLIST_SCRIPT, LINE_SCRIPT, SCENE_SCRIPT, SCENE_END = 'F3NV_RadioPlaylist', 'F3NV_RadioLine', 'F3NV_RadioScene', \
    'Fragment_End'
#: The playlist's conditional properties, as GetVMQuestVariable names them.
CURRENT_SONG, SAID, LAST_TOPIC = '::CurrentSong_var', '::Said_var', '::LastTopic_var'
#: Byte offset of a response's sound in FNV TRDT.
TRDT_SOUND = 16
#: A song's file as FNV ships it when its sound names another: .ogg for the .mp3 named, its mono copy for 3D.
SONG_FILES = ('.ogg', '_mono.ogg')


@functools.cache
def recorded_voices(export_dir: Path) -> dict:
    """{FNV INFO FormID: the FNV voice type whose recordings folder holds its first response}."""
    out = {}
    for fnv, (edid, _) in fnv_voice_types().items():
        for info, number in index_recordings(fnv_folders(export_dir, edid)):
            if number == 1:
                out.setdefault(info, fnv)
    return out


def song_file(export_dir: Path, name: str) -> 'str | None':
    """FNV sound file `name` as the export holds it, under its sound folder: as named, else as FNV ships its
    songs (SONG_FILES); None if none exists."""
    if not name:
        return None
    rel = PurePosixPath(name.replace('\\', '/').lower())
    tried = [rel] + [rel.with_name(rel.stem + end) for end in SONG_FILES]
    return next((r.as_posix() for r in tried if export_file(export_dir, 'sound', r).is_file()), None)


@functools.cache
def song_sounds(skip: int = 0) -> dict:
    """{FNV INFO FormID: its first response's sound (TRDT Sound)} of the source's lines playing one, as the source
    stack after its first `skip` plugins reads them (source_walk)."""
    out = {}
    for rec, _ in source_walk(b'DIAL', b'INFO', bodies=(b'INFO',), skip=skip):
        trdt = first_sub(rec.body, b'TRDT') if rec.sig == b'INFO' else None
        sound = struct.unpack_from('<I', trdt, TRDT_SOUND)[0] if trdt and len(trdt) >= TRDT_SOUND + 4 else 0
        if sound:
            out[rec.form_id] = sound
    return out


def quest_var(quest: int, variable: str, value: int, flags: int = 0) -> bytes:
    """A condition: the playlist property `variable` (CIS2) equals `value`."""
    return R.pack_ctda(flags, float(value), C.FO4.index(VM_QUEST_VARIABLE), quest) + pack_string_subrecord('CIS2', variable)


def transmitter_aliases(refs: list, display: int) -> list:
    """An alias after Host on each of `refs` when there are several; none for one.
    See: docs/fork/fo4_radio.md#transmitter-aliases
    """
    return [(HOST_ALIAS + 1 + i, f'Transmitter{i + 1}', ref, None, display)
            for i, ref in enumerate(refs)] if len(refs) > 1 else []


def step_files(files: list) -> dict:
    """StepFile, the plugin of each step scene (`files`); StepFiles if they differ.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    return {'StepFile': ('string', files[0])} if len(set(files)) == 1 else {'StepFiles': ('strings', files)}


def radio_lines(say, rec: dict) -> list:
    """FNV quest `rec`'s Radio lines, its masters' too (`say`: with_masters)."""
    return [r for r in say.with_masters(rec['FormID'])
            if say.dials.get(r['ParentDIAL'].upper(), {}).get('DATA.Type') == RADIO_TOPIC]


def older_lines(say, rec: dict) -> list:
    """radio_lines of FNV quest `rec` as each master's own build read them (master_views), oldest first; [] for
    a build without masters.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    quest = rec['FormID'].upper()
    return list(master_views(say.export_dir, 'INFO', lambda r: r.get('QSTI.Quest', '').upper() == quest
                             and say.dials.get(r['ParentDIAL'].upper(), {}).get('DATA.Type') == RADIO_TOPIC))


def by_topic(lines: list) -> dict:
    """{FNV topic (upper): its `lines`, in order}."""
    out = {}
    for line in lines:
        out.setdefault(line['ParentDIAL'].upper(), []).append(line)
    return out


def ends_run(line: dict) -> bool:
    """Whether FNV radio `line` is flagged Goodbye (it ends its station's run)."""
    return bool(int(line.get('DATA.Flags', 0) or 0) & GOODBYE)


def choices(line: dict, topics: dict) -> tuple:
    """FNV `line`'s Choices the station has lines in; RadioHello for none."""
    return tuple(c for c in fids(line, 'Choice') if c in topics) or (RADIO_HELLO,)


def topic_number(topic: str) -> int:
    """FNV `topic` as F3NV_RadioPlaylist's LastTopic holds it: its object id."""
    return int(topic, 16) & 0xFFFFFF


def after(quest: int, line: dict, topics: dict) -> bytes:
    """The test of what station `quest` said before FNV radio `line`: nothing (it starts), or one of `topics` its
    Link From names; b'' for a line that may follow any.
    See: docs/fork/fo4_radio.md#last-topic
    """
    if follows(line, ''):
        return b''
    said = [0, *(topic_number(t) for t in dict.fromkeys(fids(line, 'LinkFrom')) if t in topics)]
    return b''.join(quest_var(quest, LAST_TOPIC, n, OR if i < len(said) - 1 else 0) for i, n in enumerate(said))


def steps(topics: dict, before: tuple = ()) -> list:
    """The station's steps (tuples of FNV topics) along its lines' Choices, first-found order: from RadioHello, then
    from each topic no line chooses (one only a script starts) in line order; none without RadioHello lines. The
    steps `before` (a master build's of the station) come first, in their places, then the new ones.
    See: docs/fork/fo4_radio.md#script-topics
    """
    found = []
    for seed in [RADIO_HELLO, *topics] if RADIO_HELLO in topics else []:
        queue = deque([] if any(seed in step for step in found) else [(seed,)])
        while queue:
            step = queue.popleft()
            if step not in found:
                found.append(step)
                queue.extend(choices(line, topics) for topic in step for line in topics[topic])
    return [*before, *(s for s in found if s not in before)]


def reached_topics(topics: dict, steps_of: list) -> list:
    """The `topics` (by_topic) the steps `steps_of` name, in their order, each once."""
    return [t for t in dict.fromkeys(topic for step in steps_of for topic in step) if t in topics]


def views(older: list, lines: list) -> list:
    """[(by_topic of a view's lines, its steps)] of each master build's view (`older`, oldest first) and this
    build's `lines`, each view's steps after the one before's.
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    out, before = [], ()
    for view in (*older, lines):
        topics = by_topic(view)
        before = tuple(steps(topics, before))
        out.append((topics, list(before)))
    return out


class Speakers:
    """A station program's speaker NPCs, one per FNV voice type its lines are recorded under (made on first use)."""

    def __init__(self, builder, quest: dict, station: dict):
        """Speakers for station quest `quest`; `station`'s VNAM is the default voice."""
        self.builder, self.quest, self.name, self.made = builder, quest, station.get('FULL', ''), {}
        self.station_voice = int(station.get('VNAM', '0'), 16)

    def of(self, voice: int) -> 'int | None':
        """The speaker NPC on FNV voice type `voice`; None when it does not convert."""
        if voice not in self.made:
            key, edid = f'NPC_ radio {self.quest["FormID"]} {voice:08X}', f'FNV_{self.quest["EditorID"]}Speaker'
            self.made[voice] = speaker_npc(self.builder, key, f'{edid}{len(self.made) or ""}', self.name, voice)
        return self.made[voice]

    def voices(self) -> int:
        """The Host alias's voices (VTCK): the one speaker NPC, or a list of them; 0 with none."""
        made = [npc for npc in self.made.values() if npc]
        if len(made) < 2:
            return made[0] if made else 0
        fid = self.builder.new_id(f'FLST radio {self.quest["FormID"]} speakers')
        self.builder.writer.add_record('FLST', R.pack_flst(fid, f'FNV_{self.quest["EditorID"]}Speakers', made))
        return fid


class Program:
    """One FNV station quest's program on its FO4 quest: topics, lines, songs and step scenes."""

    def __init__(self, radio, rec: dict, quest: int, station: dict, lines: list, on_demand: bool = False,
                 older: list = ()):
        """Station `station`'s (its TACT record) radio `lines` on FO4 `quest`, through `radio` (a radio.Radio);
        `rec`'s FormID and EditorID name the program's forms; `on_demand`: only a script starts it; `older`: the
        lines as each master build read them (older_lines), whose steps and songs keep their numbers. Its default
        voice is the station's VNAM, else the oldest view's most common recorded one, else DEFAULT_VOICE."""
        self.radio, self.builder, self.rec, self.quest = radio, radio.builder, rec, quest
        self.on_demand = on_demand
        self.speakers, self.songs, self.numbers = Speakers(self.builder, rec, station), {}, {}
        recorded = Counter(v for v in (recorded_voices(radio.export_dir).get(int(r['FormID'], 16))
                                       for r in [*older, lines][0]) if v)
        if not self.speakers.station_voice:
            self.speakers.station_voice = recorded.most_common(1)[0][0] if recorded else DEFAULT_VOICE
        self.views = views(older, lines)
        self.topics, self.steps = self.views[-1]
        reached = {topic for step in self.steps for topic in step}
        self.builder.counts['radio line left out (topic not reached from RadioHello)'] += sum(
            len(v) for k, v in self.topics.items() if k not in reached)

    def build(self, form_map: dict, hosts: list, station: dict, receivers: tuple = ((), 0)) -> 'tuple | None':
        """(aliases, topic blobs, scenes, quest scripts): the Host alias on `hosts`' first (the station's references)
        and transmitter_aliases, a topic per FNV topic reached, a scene per step and F3NV_RadioPlaylist; `receivers`
        is (the station's placed receivers, which it is heard through and an on-demand program switches on; the
        receiver activator SetNPCRadio places, or 0). None when no line converts.
        """
        ids = [self.builder.new_id(self._scene_key(step)) for step in self.steps]
        self._number()
        reached = reached_topics(self.topics, self.steps)
        infos = {line['FormID']: self._line(line, form_map) for topic in reached for line in self.topics[topic]}
        made = {topic: blob for topic in reached for blob in [self._topic(topic, infos)] if blob}
        if not made:
            return None
        scenes = [self._scene(fid, step, made) for fid, step in zip(ids, self.steps)]
        self.builder.scripts.used += [s for s in (PLAYLIST_SCRIPT, LINE_SCRIPT, SCENE_SCRIPT)
                                      if s not in self.builder.scripts.used]
        self.builder.counts['radio programs'] += 1
        display = self._display(station)
        host_alias = (HOST_ALIAS, 'Host', hosts[0], None, display, self.speakers.voices())
        own = transmitter_aliases(hosts, display)
        names = [self.builder.say.dials.get(step[0], {}).get('EditorID', step[0]) for step in self.steps]
        values = {'StepIds': ('ints', [fid & 0xFFFFFF for fid in ids]),
                  **step_files([self.builder.scripts.owner_file(fid) for fid in ids]), 'StepTopics': ('strings', names)}
        placed, npc = receivers
        values.update({'OnDemand': ('bool', True)} if self.on_demand else {})
        values.update({'Receivers': ('objects', list(placed))} if placed else {})
        values.update({'Transmitters': ('objects', list(hosts))} if own else {})
        runner = (PLAYLIST_SCRIPT, {'NPCReceiver': npc} if npc else {}, values)
        return [host_alias, *own], [blob for blob, _ in made.values()], scenes, [runner]

    def _scene_key(self, step: tuple) -> str:
        """A step scene's FormID key; the first step keeps the first programs' key."""
        return f'SCEN radio {self.rec["FormID"]}' + ('' if step == (RADIO_HELLO,) else ' ' + ' '.join(step))

    def _topic(self, topic: str, converted: dict) -> 'tuple | None':
        """(blob, FO4 topic FormID) of FNV `topic`'s lines (`converted`: {FNV line: its INFO, or b''}); None when
        none converts. RadioHello keeps the key the first programs gave their topic."""
        infos = [converted[line['FormID']] for line in self.topics[topic] if converted[line['FormID']]]
        if not infos:
            return None
        key = 'pick' if topic == RADIO_HELLO else topic
        fid = self.builder.new_id(f'DIAL radio {self.rec["FormID"]} {key}')
        name = f'FNV_{self.rec["EditorID"]}_{self.builder.say.dials.get(topic, {}).get("EditorID", topic)}'
        return pack_topic(R.pack_dial(fid, name, self.quest, TOPIC, len(infos)), fid, infos), fid

    def _line(self, line: dict, form_map: dict) -> bytes:
        """FNV radio `line` as an FO4 line said by the speaker of its voice after a topic it may follow (after),
        telling the playlist its song, next step and topic as it begins (F3NV_RadioLine; no topic when RadioHello is
        next, as the station then starts over); b'' with nothing to play (_voice), no speaker or a condition not
        converting.
        See: docs/fork/fo4_radio.md#silent-script-lines
        """
        speaker, soun, path = self._voice(line)
        if not speaker:
            self.builder.counts['radio line left out (no voice type)' if speaker is None else
                                'radio line left out (no recording or song)'] += 1
            return b''
        song = self._song(line, soun, path) if path else 0
        said = 0 if choices(line, self.topics) == (RADIO_HELLO,) else topic_number(line['ParentDIAL'])
        tells = ((LINE_SCRIPT, {}, {'Song': ('int', song), 'NextStep': ('int', self.next_step(line)),
                                    'SaidTopic': ('int', said)}),)
        return self.builder.say.info(line, form_map, speaker=speaker, owner=self.quest, helpers=tells,
                                     place=f'radio {line["FormID"]}', extra=after(self.quest, line, self.topics))

    def _voice(self, line: dict, skip: int = 0) -> tuple:
        """(speaker NPC, SOUN, song file or None) of FNV radio `line`; the speaker 0 with no recording, song, result
        script or Choice past RadioHello, None with no voice type; its song as the source stack after `skip` plugins
        has it.
        See: docs/fork/fo4_radio.md#relay-lines
        """
        recorded = recorded_voices(self.radio.export_dir).get(int(line['FormID'], 16))
        soun, path = self._song_file(line, skip)
        if (recorded is None and path is None and choices(line, self.topics) == (RADIO_HELLO,)
                and not line_script(self.builder.scripts, line)):
            return 0, soun, path
        return self.speakers.of(recorded or self.speakers.station_voice), soun, path

    def _number(self) -> None:
        """Number the songs (`numbers`) in the order each view (oldest first) converts its reached lines, each with
        its plugin's songs, so a master build's songs keep their numbers and this build's new ones follow.
        See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
        """
        for depth, (topics, steps_of) in enumerate(self.views):
            for line in (line for topic in reached_topics(topics, steps_of) for line in topics[topic]):
                speaker, _, path = self._voice(line, len(self.views) - 1 - depth)
                if speaker and path:
                    self.numbers.setdefault(line['FormID'], len(self.numbers) + 1)

    def next_step(self, line: dict) -> int:
        """The 1-based step `line` leads to; 0 for an on-demand Goodbye line."""
        return 0 if self.on_demand and ends_run(line) else self.steps.index(choices(line, self.topics)) + 1

    def _song_file(self, line: dict, skip: int = 0) -> tuple:
        """(SOUN, export file) of `line`'s song (song_sounds); file None for none."""
        soun = song_sounds(skip).get(int(line['FormID'], 16), 0)
        return soun, song_file(self.radio.export_dir, self.radio.sounds.get(soun, ''))

    def _song(self, line: dict, soun: int, path: Path) -> int:
        """`line`'s song number (`numbers`); its SNDR (`songs`) plays `path`."""
        number = self.numbers[line['FormID']]
        self.songs[line['FormID']] = (number, self.builder.sounds.song(soun, path))
        self.builder.counts['radio songs'] += 1
        return number

    def _scene(self, fid: int, step: tuple, made: dict) -> bytes:
        """A step's scene: a Radio phase per topic with lines (after the first, only while nothing is said), then a
        phase per song of those topics on its CurrentSong; its end fragment moves the playlist on."""
        topics = [made[t][1] for t in step if t in made]
        songs = [self.songs[line['FormID']] for t in step if t in made for line in self.topics[t]
                 if line['FormID'] in self.songs]
        gates = [b''] + [quest_var(self.quest, SAID, 0)] * (len(topics) - 1)
        gates += [quest_var(self.quest, CURRENT_SONG, number) for number, _ in songs]
        name = f'FNV_{self.rec["EditorID"]}Step{self.steps.index(step) + 1}'
        return pack_scene(fid, name, self.quest, topics + [0] * len(songs), PLAYLIST_FLAGS, HOST_ALIAS, 0,
                          sounds=[0] * len(topics) + [sndr for _, sndr in songs], conditions=gates,
                          vmad=scene_fragments(SCENE_SCRIPT, SCENE_END))

    def _display(self, station: dict) -> int:
        """The Host alias's display name: a message naming the station, the name the Pip-Boy lists."""
        fid = self.builder.new_id(f'MESG radio {self.rec["FormID"]}')
        name = station.get('FULL', '')
        self.builder.writer.add_record('MESG', pack_mesg(fid, f'FNV_{self.rec["EditorID"]}Display', name, name, 0, []))
        return fid
