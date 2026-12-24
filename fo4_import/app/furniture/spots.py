"""Every spot an NPC takes a pose at: each marker of each FNV furniture, each idle marker that stands in as furniture, and
each FNV human idle, with the marker and clips the converter gives it and FNV's own.

The FURN is the converter's own record (spike.furniture) read back; a vanilla keyword's clips are the folders
HumanRaceSubGraphData gives it, an own pose's are converted into the trial folder by the build's own code.

See: docs/fork/fo4_furniture_viewer.md#sides
"""

import struct
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace

from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR, FALLOUT4_ESM
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS, subgraph_entries
from fo4_import.havok.human_clip import HumanClips
from fo4_import.nif.outfit import fnv_nif
from fo4_import.pipeline.export_index import asset_root, export_file, export_records
from fo4_import.spike import furniture as F
from fo4_import.spike.furniture_poses import SPECIALS, FurniturePoses, PoseClip
from fo4_import.spike.idle_markers import POSED, IdleMarkers, listed_idles
from fo4_import.spike.idles import FNV_HUMAN, FO4_CLIPS, Idles, clip_loops
from record_convert.base.plugin_reader import first_sub, subrecords, walk, zstr

ANIMATIONS = 'Fallout4 - Animations.ba2'
#: The clip of a pose its actor holds, shown first.
HELD = 'PoseA_Idle1'
#: A spot's kinds.
FURNITURE, MARKER, IDLE = 'furniture', 'idle marker', 'idle'


@dataclass
class Spot:
    """One spot: its kind, name (a marker's number after #), FNV base FormID and model (under meshes), FNV's marker and
    ours (x, y, z, heading), our keywords, {clip: hkx path under Data} and {clip: FNV PoseClip}; the FNV clip a clip
    without one is held against (its last frame)."""
    kind: str
    name: str
    base: int = 0
    model: str = ''
    theirs: tuple = (0.0, 0.0, 0.0, 0.0)
    ours: tuple = (0.0, 0.0, 0.0, 0.0)
    words: tuple = ()
    clips: dict = field(default_factory=dict)
    fnv: dict = field(default_factory=dict)
    held: 'PoseClip | None' = None

    def first(self) -> str:
        """The clip shown first; '' for none."""
        return next((c for c in self.clips if c.lower() == HELD.lower()), next(iter(self.clips), ''))

    def fnv_clip(self, clip: str) -> 'PoseClip | None':
        """FNV's clip shown beside ours of `clip`."""
        return self.fnv.get(clip, self.held)


class _Writer:
    """The writer calls the converter's furniture code makes; nothing is kept."""

    @staticmethod
    def derive_formid(_site: str, key: str) -> int:
        """An id no vanilla keyword has."""
        return 0xFE000000 | hash(key) & 0xFFFFFF

    def add_record(self, _sig: str, _record: bytes) -> None:
        """Nothing is written."""


def stand_in_builder(fo4: bytes) -> SimpleNamespace:
    """The builder fields the converter's furniture, pose and idle code reads."""
    words = {zstr(first_sub(r.body, b'EDID') or b''): r.form_id for r, _ in walk(fo4, b'KYWD')}
    sounds = SimpleNamespace(named=lambda edid: f'SoundPlay.FNV_{edid}')
    return SimpleNamespace(writer=_Writer(), keywords=words, built=None, fo4=fo4, counts=Counter(), enter_motions={},
                           fnv_id=lambda fid: int(fid, 16) if isinstance(fid, str) else fid,
                           prop_mesh=lambda model, pose, bone: (model, None),
                           creatures=SimpleNamespace(routes=None, sounds=sounds))


class Shop:
    """An export's spots; own clips go under `out` as they are asked for."""

    def __init__(self, export: Path, out: Path):
        """Read `export`'s furniture and idles and Fallout4.esm's furniture subgraphs."""
        self.export, self.out, self.meshes = export, out, asset_root(export, 'meshes')
        self.builder = stand_in_builder(FALLOUT4_ESM.read_bytes())
        self.builder.enter_motions = F.enter_motions(self.meshes)
        self.builder.idles = self.idles = Idles(self.builder, export)
        self.idles.clips = HumanClips(self.meshes)
        self.builder.furniture_poses = self.poses = FurniturePoses(self.builder, export)
        self.groups = F.furniture_idles(export_records(export, 'IDLE'))
        self.archives = Archives(FALLOUT4_DIR / 'Data', ANIMATIONS)
        self.paths, self.spots = vanilla_paths(self.builder.fo4), {}
        for spot in (*self._furniture(), *self._markers(), *self._idles()):
            self.spots[f'{spot.kind}: {spot.name}'] = spot

    def made(self, spot: Spot) -> Spot:
        """`spot` with its own clips converted into the trial folder."""
        for edid, pose in self.poses.used.items():
            for clip, source in pose.clips.items() if edid in spot.words else ():
                self.poses.write_clip(source, self.out / 'Meshes' / self.poses.folder(pose.name) / clip)
        if spot.kind == IDLE:
            (clip, path), = spot.clips.items()
            rec = self.idles.records[spot.base]
            self.idles.clips.write(spot.fnv[clip].kf, self.out / path, loops=clip_loops(rec),
                                   travels=self.idles.travels(rec))
        return spot

    def _furniture(self) -> list:
        """Each FNV furniture's spots."""
        out = []
        for rec in export_records(self.export, 'FURN'):
            path = export_file(self.export, 'meshes', model_of(rec)) if model_of(rec) else None
            marks = F.markers(str(path)) if path and path.is_file() else []
            out += self._spots(rec, marks) if marks else []
        return out

    def _spots(self, rec: dict, marks: list) -> list:
        """FNV furniture `rec`'s spots: its active markers with the seat of ours nearest where FNV's clip lands."""
        fid, idles = int(rec['FormID'], 16), self.groups.get(rec['FormID'].upper(), ())
        bounds = tuple(int(rec.get(f'OBND.{k}', 0) or 0) for k in ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2'))
        made = F.furniture(fid, rec, model_of(rec), bounds, marks, self.builder.keywords, idles,
                           self.builder.enter_motions, b'', self.poses)
        seats, words = seats_of(made[24:]), self._words(made[24:])
        clips, fnv, out = self.clips_of(words) if seats else {}, self._pose_clips(words), []
        for i, mark in enumerate(marks):
            if not int(rec.get('MNAM.Flags', 0) or 0) >> i & 1:
                continue
            at = F.landing(mark, self.builder.enter_motions.get(mark[4], (0.0, 0.0, 0.0)))
            theirs = [v for w in words for v in self.poses.variants(w)]
            seat = min(seats, key=lambda s: (s[0] - at[0]) ** 2 + (s[1] - at[1]) ** 2, default=mark[:4])
            own = next((self.poses.motion(w) for w in words if w in self.poses.used), None)
            spot = Spot(FURNITURE, f'{rec["EditorID"]}#{i} (slot {mark[4]})', fid, model_of(rec),
                        F.landing(mark, own) if own else tuple(mark[:4]), seat, words, clips, fnv,
                        self._held(mark[4], idles))
            out += [spot] if clips or not theirs else []
            out += [self._variant(spot, edid) for edid in theirs]
        return out

    def _variant(self, spot: Spot, edid: str) -> Spot:
        """`spot` with single actors' pose `edid`."""
        return replace(spot, name=f'{spot.name} {self.poses.used[edid].name}', words=(edid, *spot.words),
                       clips=self.clips_of((edid,)), fnv=self._pose_clips((edid,)))

    def _words(self, body: bytes) -> tuple:
        """The EditorIDs of the keywords of a packed FURN's `body`."""
        names = {fid: edid for edid, fid in self.builder.keywords.items()}
        return tuple(names.get(w, hex(w)) for w, in struct.iter_unpack('<I', first_sub(body, b'KWDA') or b''))

    def clips_of(self, words: tuple) -> dict:
        """{clip: hkx path under Data} of the first of keywords `words` that picks animations, the first folder's
        winning."""
        for word in words:
            if word in self.poses.used:
                pose = self.poses.used[word]
                return {clip[:-4]: f'Meshes\\{self.poses.folder(pose.name)}\\{clip}' for clip in pose.clips}
            found = self._folders(self.paths.get(self.builder.keywords.get(word), ()))
            if found:
                return found
        return {}

    def _folders(self, paths) -> dict:
        """{clip: hkx path} of folders `paths`."""
        out = {}
        for folder in paths:
            for name in self.archives.names(f'meshes\\{folder}\\'):
                if name.count('\\') == folder.count('\\') + 2:
                    out.setdefault(name.rsplit('\\', 1)[1][:-4], name)
        return out

    def _pose_clips(self, words: tuple) -> dict:
        """{clip: FNV PoseClip} of the own pose among keywords `words`."""
        return next(({clip[:-4]: source for clip, source in self.poses.used[w].clips.items()} for w in words
                     if w in self.poses.used), {})

    def _held(self, slot: int, idles: tuple) -> 'PoseClip | None':
        """The FNV clip a human at marker `slot` ends in: its enter animation, or its special idle's."""
        if slot in F.ENTER_ANIMS:
            return PoseClip(F.ENTER_ANIMS[slot])
        tried = [self.idles.names.get(n.lower()) for g in idles for n in (SPECIALS.get(g, ('',))[0], g)]
        tried += [kid for g in idles for kid in sorted(self.idles.kids.get(self.idles.names.get(g.lower(), 0), ()))]
        models = [model_of(self.idles.records.get(fid, {})) for fid in tried]
        return next((PoseClip(m) for m in models if m.startswith(FNV_HUMAN) and m.endswith('.kf') and (self.meshes / m).is_file()), None)

    def _markers(self) -> list:
        """The idle markers standing in as posed furniture (idle_markers.POSED)."""
        markers, out = IdleMarkers(self.builder.fo4, self.export), []
        for rec in export_records(self.export, 'IDLM'):
            group, _ = POSED.get(markers.of(rec)[1], (None, None)) if listed_idles(rec) else (None, None)
            own = self.poses.marker(group, listed_idles(rec)) if group else None
            if own:
                out.append(Spot(MARKER, rec['EditorID'], int(rec['FormID'], 16), words=(own,),
                                clips=self.clips_of((own,)), fnv=self._pose_clips((own,))))
        return out

    def _idles(self) -> list:
        """Each FNV idle of a human clip, as the converter's dynamic idles."""
        out = []
        for rec in export_records(self.export, 'IDLE'):
            model = model_of(rec)
            if rec.get('EditorID') and model.startswith(FNV_HUMAN) and (self.meshes / model).is_file():
                path = f'Meshes\\{FO4_CLIPS}\\{self.poses.plugin}\\{model[len(FNV_HUMAN):-3]}.hkx'
                name = Path(model.replace('\\', '/')).stem
                out.append(Spot(IDLE, rec['EditorID'], int(rec['FormID'], 16), clips={name: path},
                                fnv={name: PoseClip(model, loops=clip_loops(rec))}))
        return out

    def fnv_root(self, model: str):
        """The FNV NIF root of `model` (under meshes); None when the export lacks it."""
        path = export_file(self.export, 'meshes', model) if model else None
        return fnv_nif(path) if path and path.is_file() else None


def model_of(rec: dict) -> str:
    """FNV record `rec`'s model, lower case."""
    return rec.get('Model.MODL', '').lower()


def vanilla_paths(fo4: bytes) -> dict:
    """{keyword FormID: folders} of HumanRaceSubGraphData's entries for one keyword and any actor."""
    human = next(list(subrecords(r.body)) for r, _ in walk(fo4, b'RACE') if r.form_id == HUMAN_SUBGRAPHS)
    out = {}
    for entry in subgraph_entries(human):
        if len(entry['target']) == 1 and not entry['actor'] and 'furniture' in entry.get('graph', '').lower():
            out.setdefault(entry['target'][0], [p.lower() for p in entry['paths']])
    return out


def seats_of(body: bytes) -> list:
    """[(x, y, z, heading)] of a packed FURN's SNAM markers."""
    raw = first_sub(body, b'SNAM') or b''
    return [struct.unpack_from('<4f', raw, i) for i in range(0, len(raw), 24)]
