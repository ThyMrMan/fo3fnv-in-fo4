"""One FNV creature skeleton folder converted to its own rig as a build converts it, without a build: skeleton, clips,
graph and bodies in a trial folder, and <project>.creature.json (Trial) naming what FNV made them from.

See: docs/fork/fo4_creature_viewer.md#trial
"""

import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from types import SimpleNamespace

from fo4_import.base.install import FALLOUT4_ESM, use_source
from fo4_import.base.source import source_plugin
from fo4_import.havok.kf_cache import decoded
from fo4_import.pipeline.export_index import asset_root, export_records, own_records
from fo4_import.rig import assets, behavior, reactions, records
from fo4_import.rig.build import Rigs, body_name, body_parts, gun_nodes
from fo4_import.spike import replacements
from fo4_import.spike.creature_attacks import clip_groups
from fo4_import.spike.creature_routes import Routes
from fo4_import.spike.creature_sounds import TYPES
from fo4_import.spike.creatures import ACBS_ALLOW_PC_DIALOGUE, fnv_ranged, members

SUFFIX = '.creature.json'
#: How FNV's sound text keys start.
SOUND_KEYS = ('sound:', 'enum:')
#: The clip roles the graph plays round and round; every other role plays once.
LOOPED = ('Idle', 'TurnLeft', 'TurnRight', 'WalkForward', 'RunForward', 'WalkBackward', 'CombatIdle', 'Talk')


# ---------------------------------------------------------------------------
# What a trial holds
# ---------------------------------------------------------------------------

@dataclass
class Trial:
    """One converted folder: its project, {clip role: .kf under the folder}, {body name: its creatures' names}, the
    attack roles and gun roles, the ragdoll's {bone: index}, the pose bones, the FNV clips nothing plays ({group:
    [.kf]}), the sound keys FNV has no sound for ({role: [key]}) and the clips that failed ({role: error})."""
    folder: str
    project: str
    clips: dict
    bodies: dict
    attacks: list = field(default_factory=list)
    guns: list = field(default_factory=list)
    ragdoll: dict = field(default_factory=dict)
    pose_bones: list = field(default_factory=list)
    unused: dict = field(default_factory=dict)
    silent: dict = field(default_factory=dict)
    failed: dict = field(default_factory=dict)

    @classmethod
    def load(cls, out: Path, project: str) -> 'Trial | None':
        """Project `project`'s trial in folder `out`, None without one."""
        path = out / (project + SUFFIX)
        return cls(**json.loads(path.read_text(encoding='utf-8'))) if path.is_file() else None

    def save(self, out: Path) -> None:
        """Write the trial in folder `out`."""
        (out / (self.project + SUFFIX)).write_text(json.dumps(asdict(self), indent=1), encoding='utf-8')

    def path(self, *parts: str) -> str:
        """A path in its folder under Data, as the game names it."""
        return '\\'.join(('meshes', 'actors', self.project, *parts))


class Sounds:
    """RigSounds' stand-in: an event for every sound key FNV can play, none written."""

    def __init__(self, sounds: set):
        """`sounds`: the EditorIDs, lower case, of FNV's SOUN records."""
        self.sounds, self.death, self.feet = sounds, None, False

    def of(self, key: str) -> 'str | None':
        """The event of FNV text key `key`, None when FNV has no such sound."""
        kind, _, value = (p.strip() for p in key.partition(':'))
        known = value.lower() in self.sounds if kind.lower() == 'sound' else value in TYPES
        return f'SoundPlay.{value}' if known and kind.lower() in ('sound', 'enum') else None

    def unknown(self, kf) -> list:
        """The sound keys of FNV clip `kf` that play nothing."""
        keys = [key.strip() for _, key in decoded(str(kf))[0].text_keys]
        return sorted({k for k in keys if k.lower().startswith(SOUND_KEYS) and self.of(k) is None})


# ---------------------------------------------------------------------------
# Converting
# ---------------------------------------------------------------------------

class Workshop:
    """What every trial of one export shares: its creatures, the own-rig writer and the routes."""

    def __init__(self, export: Path, out: Path):
        """Read `export`'s creatures and Fallout4.esm; trials go under `out`."""
        out.mkdir(parents=True, exist_ok=True)
        use_source(source_plugin(export))
        self.export, self.out = export, out
        base = SimpleNamespace(fo4=FALLOUT4_ESM.read_bytes(), counts=Counter(), built=(), data_dir=out)
        self.rigs = Rigs(base, export, out)
        self.sounds = Sounds({r['EditorID'].lower() for r in export_records(export, 'SOUN') if r.get('EditorID')})
        self.weapons = {int(r['FormID'], 16): r for r in export_records(export, 'WEAP')}
        self.members = members(export_records(export, 'CREA'))
        rules = replacements.load().rules.creature
        self.routes = Routes(export, rules, self.members, self.people, base.counts)
        self.ruled = {f for f, e in rules.items() if e.mode == 'rig'}

    def people(self, recs: list) -> tuple:
        """(one of `recs` may talk, one carries a ranged weapon), as a derived rig is chosen by."""
        carried = [self.weapons.get(int(r[f'Item[{i}].FormID'], 16))
                   for r in recs for i in range(int(r.get('ItemCount', 0) or 0))]
        return (any(int(r.get('ACBS.Flags', 0) or 0) & ACBS_ALLOW_PC_DIALOGUE for r in recs),
                any(w is not None and fnv_ranged('WEAP', w) for w in carried))

    def projects(self) -> dict:
        """{project: Rig} of every own rig, ruled or derived, the export's own creatures use."""
        found = {}
        for folder in sorted(members(own_records(self.export, 'CREA'))):
            route = self.routes.of(folder)
            rig = self.routes.rig(folder) if folder in self.ruled or (route and route.rig) else None
            found.update({rig.project: rig} if rig else {})
        return found

    def trial(self, rig) -> Trial:
        """Convert `rig` afresh and save its Trial."""
        fnv_dir, bones = asset_root(self.export, 'meshes', rig.folder), self.rigs.rig_bones(rig)
        rig = reactions.with_hits(records.with_slots(rig, self.rigs.templates), self.rigs.templates,
                                  export_records(self.export, 'IDLE'), bones, fnv_dir)
        out = Trial(rig.folder, rig.project, dict(rig.clips), self.bodies(rig.folder), list(rig.attacks),
                    [gun[0] for gun in rig.guns], pose_bones=list(rig.pose_bones),
                    unused=unused(Path(str(fnv_dir)), rig.clips.values()))
        self.write(rig, out, (fnv_dir, bones))
        for body in out.bodies:
            self.rigs.write_body(rig, body)
        out.save(self.out)
        return out

    def write(self, rig, trial: Trial, read: tuple) -> None:
        """Write `rig`'s skeleton, clips (a failing one told in `trial`), skeleton.nif and graph; `read` is (its FNV
        files, its bones)."""
        fnv_dir, bones = read
        fires = gun_nodes(rig, fnv_dir)
        assets.write_skeleton(self.rigs.out(rig, 'CharacterAssets', 'skeleton.hkx'), bones)
        for role, kf in rig.clips.items():
            try:
                assets.write_clip(fnv_dir / kf, self.rigs.out(rig, 'Animations', f'{role}.hkx'), bones,
                                  (assets.WEAPON,) if 0 in fires else ())
            except (ValueError, IndexError, KeyError, OSError) as error:
                trial.failed[role] = f'{type(error).__name__}: {error}'
            else:
                trial.silent.update({role: keys} if (keys := self.sounds.unknown(fnv_dir / kf)) else {})
        trial.ragdoll = self.rigs.skeleton_nif(fnv_dir, rig, fires)
        if not trial.failed:
            maker = behavior.Builder(rig, fnv_dir, trial.ragdoll, self.sounds, bones)
            self.rigs.write_behavior(rig, maker, [b.name for b in bones])

    def bodies(self, folder: str) -> dict:
        """{body name: [its creatures' names]} of `folder`'s creatures with a body of their own."""
        out, files = {}, asset_root(self.export, 'meshes', folder)
        for rec in self.members.get(folder, ()):
            body = body_name(rec) if int(rec.get('NIFZCount', 0) or 0) else ''
            if body and all((files / part).is_file() for part in body_parts(body)):
                kept = next((b for b in out if b.lower() == body.lower()), body)
                out.setdefault(kept, []).append(rec.get('FULL') or rec['EditorID'])
        return {body: sorted(set(names)) for body, names in out.items()}


def unused(root: Path, played) -> dict:
    """{animation group: [.kf under `root`]} of FNV's clips not among `played` (paths under it)."""
    kept, out = {str(p).lower() for p in played}, {}
    for group, files in clip_groups(root).items():
        names = [str(kf.relative_to(root)).replace('/', '\\').lower() for kf in files]
        out.update({group: rest} if (rest := [n for n in names if n not in kept]) else {})
    return out
