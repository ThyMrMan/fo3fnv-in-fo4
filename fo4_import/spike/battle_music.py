"""FO3/FNV battle music as Fallout 4 music types, each listed with the places it plays in.

Fallout 4 plays one combat music type everywhere. FNV picks a battle set by place: a dungeon set's own battle loop,
else one of its media location controller's (GNAM), else one of those of the region heard there (RDSB), else none;
FO3 plays its DefaultBattle folder, a file ending in the one of its name in the folder's `finale`. So each
controller, each region and the default have a battle type, and a form list per plugin names each battle type (they
alone have BATTLE_PRIORITY) before the place types it plays over.
F3NV.dll reads the lists and starts the one of the place music playing (fo4_runtime/fo4_condition/music.cpp).

See: docs/fork/fo4_pipeline.md#battle-music
"""

import struct

from fo4_import.base.install import source_walk
from fo4_import.base.source import plugin_stem
from fo4_import.pipeline.export_index import export_file
from fo4_import.spike.acoustics import acoustics_of
from fo4_import.spike.stereo_files import seconds
from fo4_import.spike.records import pack_flst
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: ledger sites: a battle type (key: its controller or region, or 'default'), a plugin's list (key: its stem).
BATTLE_SITE, LIST_SITE = 'FNV battle music', 'FNV battle music list'
#: Fallout4.esm's MUSzCombat: its flags (cycle tracks, duck the music under it), priority and ducking.
BATTLE_FLAGS, BATTLE_PRIORITY, BATTLE_DUCKING = 0x24, 8, 10000
#: Seconds FNV's battle sets fade out over (ENAM: 3 in all 32).
BATTLE_FADE = 3.0
#: A media set's battle loop, its loudness in dB, and its intro and outro sounds; a controller's battle sets.
LOOP, LOUDNESS, INTRO, OUTRO, BATTLE_SETS = b'NAM2', b'NAM8', b'HNAM', b'INAM', b'GNAM'
#: The dB FNV's location and dungeon music plays at, which ours has at full level; a sound's attenuation in one dB.
PLACE_LOUDNESS, ATTENUATION = -6.0, 100
#: Times a track repeats its loop, over an hour of battle, and the seconds between points its outro may start at.
REPEATS, CUE = 100, 1.0
#: The Default Battle Music slot in DOBJ DATA's list of FormIDs, FNV and FO3.
DEFAULT_BATTLE_SLOT = 10


def ending(path: str, end: float, loop: bytes = b'') -> bytes:
    """Finale `path`, its cues up to `end` seconds, around the track's LNAM `loop`."""
    cues = [CUE * n for n in range(1, int(end / CUE) + 1)] + [end]
    finale = pack_subrecord('BNAM', path.encode('cp1252') + b'\0')
    return finale + loop + pack_subrecord('FNAM', struct.pack(f'<{len(cues)}f', *cues))


class BattleMusic:
    """The battle types of one build's controllers and regions, and the place types each plays over."""

    def __init__(self, music):
        """For Music `music`: the source's regions with battle sets."""
        self.music, self.made, self.places, self.heard, self.regions = music, {}, {}, {}, {}
        for rec, _ in source_walk(b'REGN'):
            sets = [struct.unpack('<I', v)[0] for t, v in subrecords(rec.body) if t == b'RDSB']
            self.regions.update({rec.form_id: sets} if sets else {})

    def region(self, cell: int) -> int:
        """The region giving FNV cell `cell` its battle music: the first heard there that has any; 0 for none."""
        if cell not in self.heard:
            found = acoustics_of(self.music.builder).regions_at(cell) if cell and self.regions else ()
            self.heard[cell] = next((r for r in found if self.of(r)), 0)
        return self.heard[cell]

    def owner(self, controller: int, cell: int) -> int:
        """`controller` if it has battle music, else region(`cell`)."""
        return controller if self.of(controller) else self.region(cell)

    def of(self, owner: int) -> int:
        """The battle type of FNV controller or region `owner`, written once, 0 for one without battle music; of 0,
        the default's (silent when the game ships none)."""
        if owner not in self.made:
            tracks, key = self._tracks_of(owner), f'{owner:08X}' if owner else 'default'
            fid = self.music.builder.writer.derive_formid(BATTLE_SITE, key) if tracks else 0
            self.made[owner] = self.music.write_type(fid, f'FNV_Battle_{key}', tracks, BATTLE_FLAGS, BATTLE_PRIORITY,
                                                     BATTLE_FADE, BATTLE_DUCKING) if tracks else 0
        return self.made[owner]

    def _tracks_of(self, owner: int) -> list:
        """The tracks of `owner`'s battle type: a region's sets, DOBJ's files (else silence) for 0, or a controller's:
        its dungeon sets, each under the reaction it plays under, and its battle sets when it plays another kind."""
        music = self.music
        if not owner:
            files = music.files(music.musc.get(music.default(DEFAULT_BATTLE_SLOT), {}).get('FNAM.FileName', ''))
            return [self._ended(name) for name in files] or [music.quiet()]
        if owner in self.regions:
            return self._tracks(self.regions[owner])
        chosen, out = music.chosen(owner), []
        for sets, tests, faction in music.standing(owner):
            out += self._tracks(filter(music.is_dungeon, sets), tests, faction)
        if not chosen or not all(map(music.is_dungeon, chosen)):
            out += self._tracks(music.sets(owner, BATTLE_SETS))
        return list(dict.fromkeys(out))

    def _tracks(self, sets, tests: tuple = (), faction: int = 0) -> list:
        """The tracks (_track) of media `sets` with a shipped loop."""
        return [track for track in (self._track(s, tests, faction) for s in sets) if track]

    def _track(self, fnv: int, tests: tuple, faction: int) -> int:
        """The battle track of media set `fnv` under reaction `tests` of `faction`: its loop with its intro over its
        start, repeating what follows the intro and ending in its outro; 0 without a shipped loop.
        See: docs/fork/fo4_pipeline.md#battle-tracks
        """
        music, subs = self.music, self.music.media(fnv)
        name = subs.get(LOOP, b'').rstrip(b'\0').decode('cp1252')
        intro, outro = (self._sound(subs, tag, fnv) for tag in (INTRO, OUTRO))
        if not (intro and music.files(name)):
            return music.file_track(name, tests=tests, faction=faction) if music.files(name) else 0
        source, begin = music.source(name), seconds(intro[0])
        end, gain = begin + seconds(source), struct.unpack('<f', subs[LOUDNESS])[0] - PLACE_LOUDNESS
        extra = pack_subrecord('LNAM', struct.pack('<ffI', begin, end, REPEATS))
        if outro:
            extra = ending(music.file(outro[0], f'battle\\{outro[0].stem}', outro[1]), end, extra)
        path = music.file(source, f'battle\\{source.stem}_{intro[0].stem}', gain, *intro)
        return music.track(f'battle {fnv:08X}', path, tests=tests, faction=faction, extra=extra)

    def _ended(self, name: str) -> int:
        """The battle track of music file `name`, ending in the file of its name in `finale` beside it, if shipped."""
        music, (folder, _, file) = self.music, name.rpartition('\\')
        finale = music.files(f'{folder}\\finale\\{file}')
        if not finale:
            return music.file_track(name)
        extra = ending(music.file(music.source(finale[0]), finale[0].rsplit('.', 1)[0]), seconds(music.source(name)))
        stem = name.rsplit('.', 1)[0]
        return music.track(f'battle {stem}', music.file(music.source(name), stem), extra=extra)

    def _sound(self, subs: dict, tag: bytes, fnv: int) -> 'tuple | None':
        """(recording, its change in dB) of the sound in `tag` of media set `fnv`, whose number picks one of a
        folder's; None for none."""
        sounds = self.music.builder.sounds
        rec = sounds.records.get(struct.unpack('<I', subs[tag])[0] if tag in subs else 0)
        files = sounds.files(rec) if rec else []
        if not files:
            return None
        gain = -int(rec.get('SNDD.StaticAttenuation', 0) or 0) / ATTENUATION - PLACE_LOUDNESS
        return export_file(sounds.export_dir, 'sound', files[fnv % len(files)]), gain

    def write(self) -> None:
        """The plugin's form list: each battle type, then the place types it plays over; none without a place."""
        groups = {}
        for place, owner in sorted(self.places.items()):
            groups.setdefault(self.of(owner), []).append(place)
        if not groups:
            return
        plugin, writer = plugin_stem(self.music.builder.export_dir), self.music.builder.writer
        forms = [form for battle, places in sorted(groups.items()) for form in (battle, *places)]
        writer.add_record('FLST', pack_flst(writer.own_formid(LIST_SITE, plugin), f'FNV_BattleMusic_{plugin}', forms))
        self.music.builder.counts['place music types listed by battle music'] = len(self.places)
