"""One FNV weapon converted as a build converts it, without a build, and the third-person clips the game would play with
it: per kind of actor, the subgraph entry that wins and each whole-pose clip's file, ours or FO4's.

A trial folder holds the gun's mesh and clips as a build's data folder does, and <EditorID>.hold.json (Trial).

See: docs/fork/fo4_gun_hold_viewer.md#clips
"""

import functools
import json
import shutil
import struct
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import SimpleNamespace

from asset_convert.havok.gun_vocabulary_falloutnv import ANIM_TYPE_CLASS
from fo4_import.app.hold import first, melee
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR, FALLOUT4_ESM
from fo4_import.havok.gun_anim_text import entry_id
from fo4_import.havok.gun_clips import (ASSEMBLY, CARRIED as LEFT_CARRIED, NORMAL, PAIRED, ROLE_WEAPON, VIEWS, GunClips,
                                        clip_names, owned, perspective)
from fo4_import.havok.melee_clips import MeleeClips
from fo4_import.nif import gun
from fo4_import.pipeline.export_index import asset_root, export_records
from fo4_import.spike.melee_anims import spec_of
from fo4_import.spike import replacements
from fo4_import.spike.gun_choice import DNAM_FLAGS, built_in_scope
from fo4_import.spike.guns import Guns, gun_mesh
from fo4_import.spike.weapon_checks import WeaponChecks
from fo4_import.spike.weapon_routes import WeaponRoutes
from record_convert.base.plugin_reader import first_sub, walk
from record_convert.base.text_reader import parse_export_file

B = chr(92)
#: FNV WEAP DNAM.Flags1's Non-Playable bit (creature and turret guns).
NON_PLAYABLE = 0x80
#: The kinds of actor shown: the keywords each carries (an NPC none).
ACTORS = {'NPC': (), 'Confident NPC': ('AnimArchetypeConfident',), 'Player': ('AnimArchetypePlayer',),
          'Synth': ('AnimSynth',), first.FIRST: ('AnimArchetypePlayer',)}
#: Where a clip comes from: FNV's motion, FO4's with the left hand moved, FO4's own.
FNV, CARRIED, VANILLA = 'FNV', 'left hand moved', 'FO4'
SUFFIX = '.hold.json'
#: Which weapons converted() lists.
KINDS = ('all', 'guns', 'melee')


# ---------------------------------------------------------------------------
# Guns
# ---------------------------------------------------------------------------

@dataclass
class Trial:
    """One converted weapon: its EditorID, clip class and FO4 template, its mesh under `Meshes` ('': the template's),
    the template's own meshes, {actor: {clip name: [path under Meshes, FNV/CARRIED/VANILLA, FO4's own path]}}, {actor:
    [the graph its entry names, FO4's]}, a melee weapon's FNV grip (melee.grip_of), and a gun's sighted camera heights
    (first.lifts) and eye point (first.eye_point)."""
    gun: str
    cls: str
    template: str
    mesh: str
    template_models: list
    actors: dict = field(default_factory=dict)
    graphs: dict = field(default_factory=dict)
    grip: list = field(default_factory=list)
    lifts: list = field(default_factory=list)
    eye: list = field(default_factory=list)

    @classmethod
    def load(cls, out: Path, edid: str) -> 'Trial | None':
        """Gun `edid`'s trial in folder `out`, None without one."""
        path = out / (edid + SUFFIX)
        return cls(**json.loads(path.read_text(encoding='utf-8'))) if path.is_file() else None

    def save(self, out: Path) -> None:
        """Write the trial in folder `out`."""
        (out / (self.gun + SUFFIX)).write_text(json.dumps(asdict(self), indent=1), encoding='utf-8')


def builder(export: Path) -> SimpleNamespace:
    """What Guns reads of the build: Fallout4.esm, its keywords, `export`."""
    fo4 = FALLOUT4_ESM.read_bytes()
    keywords = {(first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode(): r.form_id for r, _ in walk(fo4, b'KYWD')}
    return SimpleNamespace(fo4=fo4, keywords=keywords, export_dir=export)


def gun_records(export: Path, names: list) -> list:
    """`export`'s playable guns of a clip class with a model; those in `names` when it is given."""
    out = []
    for rec in parse_export_file(str(export / 'WEAP.txt')):
        if names and rec.get('EditorID') not in names:
            continue
        playable = not int(rec.get('DNAM.Flags1', 0)) & NON_PLAYABLE
        if rec.get('Model.MODL') and int(rec.get('DNAM.FalloutAnimType', -1)) in ANIM_TYPE_CLASS and playable:
            out.append(rec)
    return out


def gun_checks(export: Path, out: Path) -> WeaponChecks:
    """The build's gun choice (`guns`) and checks over `export`, no other gun's clips made ahead; data folder `out`."""
    base = builder(export)
    base.built, base.counts, base.table, base.data_dir = (), Counter(), replacements.load(), out
    guns = Guns(base, {})
    guns.warmed = True
    return WeaponChecks(guns)


def build_choice(checks: WeaponChecks, rec: dict, only: tuple) -> 'tuple | None':
    """Guns.choose()'s answer a build makes FNV gun `rec` on; None without one."""
    chosen = checks.guns.choose(rec, *only)
    return chosen if chosen is None or only[0] else checks.settled(rec, chosen)[0] or chosen


def converted_guns(export: Path, names: list) -> list:
    """[(gun record, (FO4 gun or None for the build's choice, its parts))] of the guns the default chart converts, a
    gun with a listed one's model on that one's."""
    routes, out = WeaponRoutes(replacements.load(), export_records(export, 'WEAP'), Counter()), []
    for rec in gun_records(export, names):
        entry = (routes.listed(rec) or (None,))[0]
        if entry is None or entry.mode == 'fnv':
            out.append((rec, (entry.edid, entry.mods) if entry and entry.base else (None, ())))
    return out


def converted(export: Path, names: list, kind: str = 'all') -> list:
    """[(record, how Workshop.trial converts it)] of `kind`'s (KINDS) weapons."""
    guns = converted_guns(export, names) if kind != 'melee' else []
    return guns + (melee.weapons(export, names) if kind != 'guns' else [])


def model_path(rec: dict) -> str:
    """FNV gun `rec`'s model path, forward slashes, lower case."""
    return rec['Model.MODL'].replace(B + B, '/').replace(B, '/').lower()


def prepared(checks: WeaponChecks, rec: dict, only: tuple, out: Path) -> 'tuple | None':
    """FNV gun `rec` on `only` (build_choice), its mesh written under `out`: (the Choice, its record's subrecords,
    GunClips' conversion arguments); None without a template."""
    chosen, guns = build_choice(checks, rec, only), checks.guns
    if chosen is None:
        return None
    choice, subs, (_, fnv_path, static, nodes, _) = chosen
    receiver = Archives(FALLOUT4_DIR / 'Data').read('meshes' + B + choice.model.lower())
    matrix, made = gun.built(static, nodes, receiver)
    mesh = out / 'Meshes' / 'fnv' / gun_mesh(model_path(rec), rec['EditorID'])
    mesh.parent.mkdir(parents=True, exist_ok=True)
    mesh.write_bytes(made)
    return choice, subs, (rec, guns.choices.clip_keywords(subs, choice.includes), fnv_path, gun.receiver_bones(receiver),
                    matrix, (gun.pieces(made), gun.pieces(receiver)))


# ---------------------------------------------------------------------------
# Clips
# ---------------------------------------------------------------------------

def played(clips: GunClips, entry: dict) -> dict:
    """{clip name, lower case: path} of vanilla `entry`'s own file data, the graphs it names left out; {} for none."""
    name = clips.anim_text.get(entry_id(entry['paths'], entry['graph']))
    if name is None:
        return {}
    files = clips.clip_paths([(0, clips.archives.read(name).decode('cp1252').splitlines())])
    return {name: path for name, path in files.items() if B + 'behaviors' + B not in path.lower()}


def view_of(actor: str) -> int:
    """The perspective (SRAF's) `actor` is shown in."""
    return int(actor == first.FIRST)


def winner(entries: list, actor: set, carried: set, view: int = 0) -> 'dict | None':
    """The weapon entry of `entries` an actor with keywords `actor` plays in `view` for a gun carrying `carried`: most actor keywords, then most targets, the first on a tie.
    See: docs/fork/fo4_gun_animation.md#mechanism
    """
    fits = [e for e in entries if perspective(e) == view and e['target'] and set(e['actor']) <= actor
            and set(e['target']) <= carried and struct.unpack_from('<H', e['flags'])[0] == ROLE_WEAPON]
    return max(fits, key=lambda e: (len(e['actor']), len(e['target'])), default=None)


def found_in(entry: dict, name: str, out: Path, vanilla: set) -> 'str | None':
    """Where `entry`'s folders find clip `name` first: its path under Meshes, in `out` or the game's archives."""
    for folder in entry['paths']:
        path = f'{folder}{B}{name}.hkx'
        if (out / 'Meshes' / path.replace(B, '/')).is_file() or f'meshes{B}{path}'.lower() in vanilla:
            return path
    return None


class Workshop:
    """What every trial of one export shares: Fallout4.esm, its archives, the gun choices, the clip converter."""

    def __init__(self, export: Path, out: Path):
        """Read Fallout4.esm; trials go under `out`."""
        out.mkdir(parents=True, exist_ok=True)
        self.checks, self.out = gun_checks(export, out), out
        self.guns = self.checks.guns
        self.base = self.guns.builder
        self.clips = GunClips(self.base.fo4, asset_root(export, 'meshes'), out)
        self.melee_clips, self._melee = MeleeClips(self.clips), {}
        self.vanilla = set(self.clips.archives.names(f'meshes{B}actors{B}character'))

    @functools.cached_property
    def armory(self) -> melee.Armory:
        """What the melee trials share."""
        return melee.Armory(self.base.fo4, self.guns.choices, self.base.export_dir, self.out)

    def trial(self, rec: dict, only) -> 'Trial | None':
        """Weapon `rec` (converted()) made afresh, its Trial saved; None for none."""
        return self.gun(rec, only) if int(rec['DNAM.FalloutAnimType']) in ANIM_TYPE_CLASS else self.blade(rec, only)

    def blade(self, rec: dict, entry) -> 'Trial | None':
        """trial() of a melee or unarmed weapon on Replacement `entry`."""
        found = self.armory.fields(rec, entry)
        if found is None:
            return None
        fields, grip, carried = found
        out = Trial(*fields, grip=grip)
        spec = spec_of(rec)
        old = self.base.keywords.get(spec.vanilla) if spec else None
        ours, made = self.melee_for(spec) if spec and old in carried else ([], SimpleNamespace(replaces={}, clips={}))
        for actor, names in ACTORS.items():
            view = view_of(actor)
            entries = self.entries(ours, made, {self.base.keywords[n] for n in names}, carried, view)
            clips = self.actor_clips(*entries, made, view)
            out.actors[actor] = {name: files for name, files in clips.items() if name != ASSEMBLY.lower()}
            out.graphs[actor] = [e['graph'] if e else '' for e in entries]
        out.save(self.out)
        return out

    def melee_for(self, spec) -> tuple:
        """(entries, SimpleNamespace(replaces, clips)) for MeleeSpec `spec`, built once per spec."""
        if spec.tag not in self._melee:
            old, start = self.base.keywords[spec.vanilla], len(self.clips.added)
            self.melee_clips.add(old, old, spec)
            ours, self.clips.added = self.clips.added[start:], self.clips.added[:start]
            made = SimpleNamespace(replaces={old: old}, clips=self.melee_clips.view_clips(spec, old))
            self._melee[spec.tag] = (ours, made)
        return self._melee[spec.tag]

    def gun(self, rec: dict, only: tuple) -> 'Trial | None':
        """trial() of a gun on `only` (converted_guns)."""
        ready = prepared(self.checks, rec, only, self.out)
        if ready is None:
            return None
        choice, subs, args = ready
        for view in VIEWS:
            shutil.rmtree(self.out / 'Meshes' / view.folder.replace(B, '/') / rec['EditorID'], ignore_errors=True)
        made, added, files = self.clips.recorded(args)
        if made is None:
            return None
        self.clips.put(files)
        _, names = clip_names(rec)
        ours = [owned(e, {k: k for k in made.replaces}) for e in added]
        out = Trial(rec['EditorID'], ANIM_TYPE_CLASS[int(rec['DNAM.FalloutAnimType'])], choice.weapon,
                    f'fnv/{gun_mesh(model_path(rec), rec["EditorID"])}', self.parts(choice),
                    lifts=first.lifts(self.guns, rec, choice, subs, made.lift),
                    eye=first.eye_point(args[2], args[4]) if names['sights'] and not built_in_scope(rec) else [])
        bolt = struct.unpack_from('<I', dict(subs)[b'DNAM'], DNAM_FLAGS)[0] & first.BOLT_ACTION
        for actor, carries in ACTORS.items():
            keywords, view = {self.base.keywords[n] for n in carries}, view_of(actor)
            entries = self.entries(ours, made, keywords, set(args[1][1]) | set(args[1][0]), view)
            clips = self.actor_clips(*entries, made, view)
            out.actors[actor] = {n: c for n, c in clips.items() if not first.unplayed(n, names['auto'], bool(bolt))}
            out.graphs[actor] = [e['graph'] if e else '' for e in entries]
        out.save(self.out)
        return out

    def parts(self, choice) -> list:
        """The FO4 gun's own meshes: its receiver and its default parts."""
        models = [choice.model, *(self.guns.choices.model(fid) for fid in choice.includes)]
        return [m for m in dict.fromkeys(models) if m]

    def entries(self, ours: list, made, actor: set, carried: set, view: int) -> tuple:
        """(the entry an actor plays in `view` with the gun's own `ours`, FO4's)."""
        kept = [e for e in self.clips.entries if not set(made.replaces) & set(e['target'])]
        return winner(ours + kept, actor, carried, view), winner(self.clips.entries, actor, carried, view)

    def actor_clips(self, entry: 'dict | None', theirs: 'dict | None', made, view: int = 0) -> dict:
        """Trial.actors' clips for an actor playing `entry` (entries()) in `view` of conversion `made`."""
        if theirs is None or entry is None:
            return {}
        written, out, root = made.clips.get(view, {}), {}, next(v.folder for v in VIEWS if v.perspective == view)
        fnv = {name.lower() for name in written if written[name] != LEFT_CARRIED}
        for name, path in sorted({ASSEMBLY.lower(): '', **played(self.clips, theirs)}.items()):
            own, at = found_in(theirs, name, self.out, self.vanilla), found_in(entry, name, self.out, self.vanilla)
            if own is None or at is None or path.lower().rsplit(B, 2)[-2:-1] == [PAIRED]:
                continue
            header = self.clips.header(own)
            if header is not None and (header.blend_hint == NORMAL or name == ASSEMBLY.lower()):
                mine = at.lower().startswith(root.lower())
                out[name] = [at, (FNV if name in fnv else CARRIED) if mine else VANILLA, own]
        return out
