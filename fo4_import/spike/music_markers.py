"""Outdoor audio markers a script turns on and off, which a music region cannot be.

Each is placed as an XMarker on its own FormID, so scripts, enable parents and its starting state work on it as on any
reference. A start-game quest's `F3NV_MusicMarkers` plays the music of the nearest enabled one the player is within,
over the music regions and under Fallout 4's combat music.

See: docs/fork/fo4_pipeline.md#music-switches
"""

import functools

from fo4_import.base.source import plugin_stem
from fo4_import.base.support_records import pack_script_quest
from fo4_import.base.vmad import quest_fragments
from fo4_import.pipeline.export_index import export_masters, script_words
from fo4_import.spike.placement import INITIALLY_DISABLED

#: derive_formid sites: a marker's music types (key: the marker, its boundary), a plugin's quest (key: its stem).
MUSIC_SITE, QUEST_SITE = 'FNV music marker', 'FNV music markers'
#: The quest's script and the most rows a Papyrus array holds.
SCRIPT, LIMIT = 'F3NV_MusicMarkers', 128
#: The markers' music type priority: over a music region's (80), under combat music's (8).
PRIORITY = 75
#: Fallout4.esm's XMarker.
XMARKER = 0x3B
#: The group type of a worldspace's children.
WORLD_CHILDREN = 1


def _master_words(export_dir) -> frozenset:
    """script_words() of the masters of `export_dir`."""
    return frozenset().union(*(script_words(folder) for folder in export_masters(str(export_dir))))


class MusicMarkers:
    """The switched audio markers of one build: which they are, their music and the quest playing it."""

    def __init__(self, builder):
        """For cell builder `builder`; markers join as the source is walked (takes)."""
        self.builder, self.refs, self.rows = builder, {}, []

    @functools.cached_property
    def words(self) -> tuple:
        """The words of the masters' scripts, then those of this plugin's and its masters'."""
        folder = self.builder.export_dir
        return _master_words(folder), script_words(folder)

    def takes(self, rec, subs: dict, stack) -> bool:
        """Whether audio marker `rec` is a switched one, which it then keeps: outdoors, and starting disabled, with an
        enable parent, or named by a script. One this plugin does not change is as its master's build saw it."""
        if not any(group.type == WORLD_CHILDREN for group in stack.groups):
            return False
        written = self.builder.placing({'FormID': f'{rec.form_id:08X}'})
        name = subs.get(b'EDID', b'').rstrip(b'\0').decode('cp1252').lower()
        if rec.flags & INITIALLY_DISABLED or b'XESP' in subs or name and name in self.words[written]:
            self.refs[rec.form_id] = written and self.builder.ids.held(rec.form_id) not in (self.builder.in_masters or ())
        return rec.form_id in self.refs

    def holds(self, ref: dict) -> bool:
        """Whether export reference `ref` is a switched marker."""
        return int(ref['FormID'], 16) in self.refs

    def add(self, music, world: int, ref: int, rings: list) -> bool:
        """Queue marker `ref` of FO4 worldspace `world`: `rings` [(key, (x, y, radius), music type)], widest first,
        each played by a copy of its type at PRIORITY; one a master placed is left to the master's quest. Whether
        `ref` is a master's marker, which that master built as music regions."""
        if not self.refs[ref]:
            return False
        types = [music.copy_of(kind, MUSIC_SITE, key, PRIORITY) for key, _, kind in rings]
        self.rows.append((ref, world, [circle for _, circle, _ in rings], types))
        return not self.builder.ids.is_own(ref)

    def write(self) -> None:
        """The quest over the queued markers; nothing without any."""
        props = self.properties()
        if not props:
            return
        plugin = plugin_stem(self.builder.export_dir)
        fid = self.builder.writer.derive_formid(QUEST_SITE, plugin)
        vmad = quest_fragments('', [], scripts=[(SCRIPT, {}, props)])
        self.builder.writer.add_record('QUST', pack_script_quest(fid, f'FNV_MusicMarkers_{plugin}', vmad))
        self.builder.scripts.used.append(SCRIPT)
        self.builder.counts['music markers scripts switch'] = len(props['Markers'][1])

    def properties(self) -> dict:
        """F3NV_MusicMarkers' value properties; {} for no marker. One not placed, or past LIMIT rows, is left out and
        counted."""
        rows = {key: [] for key in ('Markers', 'Worlds', 'X', 'Y', 'First', 'Reach', 'Music')}
        for ref, world, circles, types in self.rows:
            placed = self.builder.ref_ids.get(f'{ref:08X}')
            if not placed or len(rows['Music']) + len(types) > LIMIT or len(rows['First']) == LIMIT - 1:
                self.builder.counts['music marker left out (not placed, or arrays full)'] += 1
                continue
            for key, value in (('Markers', placed), ('Worlds', world), ('X', circles[0][0]), ('Y', circles[0][1]),
                               ('First', len(rows['Music']))):
                rows[key].append(value)
            rows['Reach'] += [radius for _, _, radius in circles]
            rows['Music'] += types
        if not rows['Markers']:
            return {}
        rows['First'].append(len(rows['Music']))
        kinds = {'First': 'ints', **dict.fromkeys(('Markers', 'Worlds', 'Music'), 'objects')}
        return {key: (kinds.get(key, 'floats'), values) for key, values in rows.items()}
