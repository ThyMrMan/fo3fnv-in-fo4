"""FNV creature furniture (slot 22 markers a creature's idle names) and that creature's other idles, played by a
vanilla creature standing in for it (stand_ins.CREATURES).

FO3's Liberty Prime walks out of its own furniture markers (the cliff it climbs down). Fallout 4's Prime does the same
with single-play furniture: a keyword, the SingleAnimFurniture graph and one clip, Activate. FNV's clip is retargeted
onto the stand-in's skeleton (its Joints, feet kept where FNV's are), and an additive race on the stand-in's race
maps the furniture's own keyword to it. A creature's idles are dynamic idles on the stand-in's graph (idles.py),
converted the same way: over FNV's standing idle where a clip leaves bones alone, its loops played out.

See: docs/fork/fo4_pipeline.md#creature-furniture
See: docs/fork/fo4_idles.md#creatures
"""

import pickle
from dataclasses import replace
from pathlib import Path

import numpy as np

from asset_convert.havok.clip_retarget import (Skeleton, clip_worlds, compose, mat_to_quat_wxyz, quat_wxyz_to_mat,
                                              retarget_clip)
from asset_convert.havok.kf_decode import BoneTrack
from asset_convert.havok.pose_arrays import one_side, turns_between
from external.pynifly_hkx.anim_fo4 import parse_fo4_skeleton
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.anim_props import DRAW, DRAW_DELAY, LOAD, UNEQUIP
from fo4_import.havok.anim_text import entry_files_listed
from fo4_import.havok.gun_anim_text import ANIM_TEXT, entry_id
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS
from fo4_import.havok.human_clip import (FOREVER_LOOPS, SOUND_KEY, UNIT_SCALE, filled, leaning, looped, matching_pose,
                                         rooted, save_clip, spread)
from fo4_import.havok.kf_cache import RUN, decoded, over
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import asset_root, export_file, export_records
from fo4_import.pipeline.work_cache import cached
from fo4_import.spike import records as R
from fo4_import.spike.furniture import furniture_idles
from fo4_import.spike.mutant_subgraphs import additive_race
from fo4_import.spike.stand_ins import HEAD, TOES, StandIn, folder_of, stand_in
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: The graph vanilla's single-play furniture names (LibertyPrimeStepUp), its one clip, and its entries' SRAF.
GRAPH, CLIP = 'Actors\\Character\\Behaviors\\SingleAnimFurniture.hkx', 'Activate.hkx'
ENTRY = b'\x02\x00\x00\x00'
#: derive_formid site (keys: EditorIDs); the race's EditorID; the poses' folder under the stand-in's animations.
SITE, RACE_EDID, FOLDER = 'FNV creature furniture', 'FNV_CreatureFurnitureSubGraphDataAdditive', 'Furniture'
ANIMATIONS = 'Fallout4 - Animations.ba2'
#: FNV's standing idle in a creature's folder, which a clip plays over.
BASE = 'mtidle.kf'
#: The bone added to FNV's skeleton that carries a stand-in's body (carried).
BODY = 'Stand-in body'


class CreatureFurniture:
    """The build's creature furniture: `keyword` hands one out, `write` converts its clip and writes its records."""

    def __init__(self, builder, export_dir: Path):
        """Furniture of `export_dir`'s creature idles for `builder`."""
        self.builder, self.export_dir, self.meshes = builder, export_dir, asset_root(export_dir, 'meshes')
        self.plugin, self.used, self.groups = plugin_stem(export_dir), {}, None

    def keyword(self, furniture: int) -> 'str | None':
        """The keyword EditorID of FNV `furniture` (FormID) a CREATURES creature plays an idle on; None for others."""
        found = self._idle(furniture)
        if found is None:
            return None
        name = found['EditorID'] + (f'_{self.plugin}' if self.builder.built else '')
        edid = f'FNV_AnimFurn{name}'
        self.builder.keywords[edid] = self.builder.writer.derive_formid(SITE, edid)
        self.used[edid] = found
        return edid

    def _idle(self, furniture: int) -> 'dict | None':
        """The idle a CREATURES creature plays on `furniture`."""
        idles = self.builder.idles
        if idles is None:
            return None
        self.groups = self.groups if self.groups is not None else furniture_idles(list(idles.records.values()))
        named = [idles.records[idles.names[g.lower()]] for g in self.groups.get(f'{furniture:08X}', ()) if g]
        return next((r for r in named if stand_in(r) and self._clip(r).is_file()), None)

    def _clip(self, rec: dict) -> Path:
        """FNV IDLE `rec`'s clip."""
        return export_file(self.export_dir, 'meshes', rec['Model.MODL'].lower())

    def write(self, data_dir: Path) -> None:
        """Convert each handed-out furniture's clip into `data_dir`, and write its keyword, its entry's list of files
        and, per stand-in, the race mapping them."""
        builder, entries = self.builder, {}
        for edid, rec in sorted(self.used.items()):
            actor = stand_in(rec)
            folder = f'{actor.folder}\\{FOLDER}\\{edid}'
            convert(builder, self.export_dir, rec, data_dir / 'Meshes' / folder / CLIP)
            keyword = builder.keywords[edid]
            builder.writer.add_record('KYWD', R.pack_kywd(keyword, edid, 0))
            entries.setdefault(actor.race, []).append(
                {'actor': [], 'graph': GRAPH, 'paths': [folder], 'target': [keyword], 'flags': ENTRY})
            entry = entry_id([folder], GRAPH)
            write_new(data_dir / ANIM_TEXT / 'AnimationFileData' / f'{entry}.txt',
                      entry_files_listed(entry, [f'{folder}\\{CLIP}']))
            builder.counts['creature furniture (own clip)'] += 1
        human = next(list(subrecords(r.body)) for r, _ in walk(builder.fo4, b'RACE')
                     if r.form_id == HUMAN_SUBGRAPHS) if entries else []
        for race, added in sorted(entries.items()):
            edid = f'{RACE_EDID}_{race:06X}' + (f'_{self.plugin}' if builder.built else '')
            subs = additive_race(edid, human, added, race)
            builder.writer.add_record('RACE', pack_fo4_record(
                'RACE', builder.writer.derive_formid(SITE, edid), 0,
                b''.join(pack_subrecord(s.decode(), b) for s, b in subs)))


def convert(builder, export_dir: Path, rec: dict, out: Path, travels: bool = False, loops: int = 0) -> None:
    """FNV IDLE `rec`'s clip of `export_dir` on its stand-in's skeleton, over the creature's standing idle, its `Sound:`
    keys and props as `builder`'s events, its loop section played `loops` times (FOREVER_LOOPS: filled()), written to
    `out`, its travel as root motion when it `travels`, else in the body; work-cached."""
    actor, folder = stand_in(rec), folder_of(rec)
    files = [export_file(export_dir, 'meshes', *parts) for parts in
             ((rec['Model.MODL'].lower(),), (folder, BASE), (folder, 'skeleton.nif'))]
    skeleton = Archives(FALLOUT4_DIR / 'Data', ANIMATIONS).read(actor.skeleton)
    clip, idle = (decoded(str(f))[0] for f in files[:2])
    over(clip, idle, RUN)
    clip, motion = rooted(clip) if travels else (leaning(clip), None)
    motion = motion and [(*(actor.scale * v for v in sample[:3]), sample[3]) for sample in motion]
    repeat = looped(clip, filled(clip) if loops == FOREVER_LOOPS else loops)
    events = [(t, event) for t, edid in sounds_of(clip.text_keys) if (event := builder.creatures.sounds.named(edid))]
    events = each_time(events, repeat)
    events += spread(prop_events(rec, export_records(export_dir, 'ANIO'), actor, float(clip.duration)), repeat)
    inputs = (*(f.read_bytes() for f in files), skeleton, pickle.dumps((actor, events, motion, repeat), protocol=5))
    write_new(out, cached('creature_pose', __name__, inputs,
                          lambda: _converted((clip, idle), actor, (skeleton, files[2]), events, (repeat, motion), out)))


def each_time(events: list, repeat: 'tuple | None') -> list:
    """`events` [(time, text)], those in `repeat` (start, end, times) every time."""
    start, end, times = repeat or (0.0, 0.0, 1)
    again = [(t + k * (end - start), text) for k in range(1, times) for t, text in events if start <= t < end]
    return sorted(spread(events, repeat) + again) if repeat else events


def sounds_of(text_keys) -> list:
    """[(seconds, SOUN EditorID)] of a clip's `Sound:` keys, one key line each."""
    lines = [(float(t), line.partition(':')) for t, text in text_keys for line in text.splitlines()]
    return [(t, name.strip()) for t, (kind, _, name) in lines if kind.strip().lower() == SOUND_KEY]


def prop_events(rec: dict, anios, actor: StandIn, duration: float) -> list:
    """[(seconds, event)] showing `actor`'s own prop for IDLE `rec`'s one of `anios`."""
    models = [a.get('Model.MODL', '').lower() for a in anios if a.get('DATA.Idle') == rec['FormID']]
    names = [anio for model, anio in actor.props if model in models]
    return [e for n in names for e in ((0.0, LOAD + n), (DRAW_DELAY, DRAW + n), (duration, UNEQUIP))]


def fo4_skeleton(raw: bytes) -> tuple:
    """(Skeleton, {bone: rest translation, rotation wxyz, scale}) of skeleton.hkx bytes `raw`."""
    found = parse_fo4_skeleton(raw)
    pose = {b: (tuple(p.translation), (p.rotation[3], *p.rotation[:3]), UNIT_SCALE)
            for b, p in zip(found.bones, found.reference_pose)}
    local = [compose(t, quat_wxyz_to_mat(q), s) for t, q, s in pose.values()]
    return Skeleton(found.bones, found.parents, local), pose


def moved_clip(clip, actor: StandIn, fo4: Skeleton, fnv: Skeleton, idle):
    """Decoded FNV `clip` on stand-in `actor`'s skeleton: FNV's clip and skeleton grown to its legs' length, its hips
    and feet where FNV's are, as much higher as its ankles rest over the floor FNV's stand on in standing `idle` (one of
    FNV's own distances: its body as far from its rest as FNV's), its head level where FNV's is in `idle`, its twins
    and rods (Joints) following."""
    parts, legs = actor.joints, actor.legs
    clip, fnv = grown(clip, actor.scale), Skeleton(fnv.names, fnv.parents, resized(fnv.local, actor.scale))
    bones, deltas = parts.bones, matching_pose(fnv, fo4, parts.bones, parts.ends, parts.follow, parts.sides)
    rise = joint(fo4, parts.bones[legs[0][-1]])[2] - joint(fnv, legs[0][-1])[2] if legs else actor.lift
    if legs and actor.size:
        stood = clip_worlds(grown(leaning(idle), actor.scale), fnv)
        deltas[HEAD] = level(fnv, stood)
        fnv, bones, deltas[BODY] = carried(fnv, fo4, actor)
        fnv, legs = footed(fnv, fo4, legs, bones, deltas, rise)
        rise -= sunk(fnv, stood)
    moved = retarget_clip(clip, fnv, fo4, bones, deltas, translated=(actor.com,), ik_chains=legs)
    com = next(t for t in moved.tracks if t.bone == actor.com)
    turned = fo4.world[fo4.parents[fo4.index[actor.com]]][:3, :3]
    com.translations = com.translations + np.array([0.0, actor.ahead, rise]) @ np.linalg.inv(turned)
    turns = {b: np.empty((len(clip.times), 4)) for b in (*parts.twins, *(b for rod in parts.rods for b in rod))}
    for f in range(len(clip.times) if turns else 0):
        for bone, turn in _followers(parts, fo4, posed(moved, fo4, f)).items():
            turns[bone][f] = turn
    return replace(moved, tracks=moved.tracks + [BoneTrack(bone=b, rotations=one_side(q)) for b, q in turns.items()])


def joint(skeleton: Skeleton, bone: str) -> np.ndarray:
    """Where `bone` of `skeleton` rests in the world."""
    return skeleton.world[skeleton.index[bone]][3, :3]


def sunk(fnv: Skeleton, stood: np.ndarray) -> float:
    """How much higher `fnv`'s toes are in clip_worlds `stood` than at rest."""
    toes = [fnv.index[toe] for toe in TOES]
    return float(stood[toes][:, :, 3, 2].mean() - fnv.world[toes][:, 3, 2].mean())


def level(fnv: Skeleton, stood: np.ndarray) -> np.ndarray:
    """The world delta tipping `fnv`'s HEAD from rest to its mean pitch in its standing idle's matrices `stood`."""
    rest, posed_at = fnv.world[fnv.index[HEAD]], stood[fnv.index[HEAD]]
    x, y, z = (np.array([0.0, 1.0, 0.0]) @ np.linalg.inv(rest[:3, :3]) @ posed_at[:, :3, :3]).mean(axis=0)
    turn = turns_between(np.array([0.0, 1.0, 0.0]), np.array([0.0, np.hypot(x, y), z]), np.array([1.0, 0.0, 0.0]))[0]
    return compose(rest[3, :3] - rest[3, :3] @ turn, turn)


def carried(fnv: Skeleton, fo4: Skeleton, actor: StandIn) -> tuple:
    """(`fnv` with the bone BODY on its pelvis, as far from its hips as `actor`'s body bone is from its own; its bones
    as `actor`'s, BODY the body's; BODY's world delta putting `actor`'s hips where FNV's are)."""
    bones = {bone: own for bone, own in actor.joints.bones.items() if own != actor.com}
    pelvis = fnv.index[next(bone for bone, own in actor.joints.bones.items() if own == actor.com)]
    hips = np.mean([joint(fnv, leg[0]) for leg in actor.legs], axis=0)
    apart = np.mean([joint(fo4, bones[leg[0]]) for leg in actor.legs], axis=0) - hips
    body = compose(joint(fo4, actor.com) - apart, fnv.world[pelvis][:3, :3])
    local = [*fnv.local, body @ np.linalg.inv(fnv.world[pelvis])]
    return (Skeleton([*fnv.names, BODY], [*fnv.parents, pelvis], local), {**bones, BODY: actor.com},
            compose(apart, np.eye(3)))


def footed(fnv: Skeleton, fo4: Skeleton, legs: tuple, bones: dict, deltas: dict, rise: float) -> tuple:
    """(`fnv`, `legs`) with a bone in each foot's place as high as `fo4`'s ankle rests once the body has its `rise`;
    `bones` and `deltas` (by FNV bone) name it for the foot."""
    names, parents, local, out = [*fnv.names], [*fnv.parents], [*fnv.local], []
    for *upper, foot in legs:
        name, at = f'Stand-in {foot}', fnv.world[fnv.index[foot]]
        higher = joint(fo4, bones[foot])[2] - at[3, 2] - rise
        names, parents = [*names, name], [*parents, fnv.index[foot]]
        local.append(at @ compose((0.0, 0.0, higher), np.eye(3)) @ np.linalg.inv(at))
        bones[name] = bones.pop(foot)
        deltas.update({name: deltas[foot]} if foot in deltas else {})
        out.append((*upper, name))
    return Skeleton(names, parents, local), tuple(out)


def grown(clip, scale: float):
    """Decoded `clip` with its bones moved `scale` times as far."""
    return replace(clip, tracks=[t if t.translations is None else replace(t, translations=t.translations * scale)
                                 for t in clip.tracks])


def resized(local: np.ndarray, scale: float) -> np.ndarray:
    """Local matrices `local` with their translations `scale` times as long."""
    return local * np.array([[1.0], [1.0], [1.0], [scale]]) + np.diag((0.0, 0.0, 0.0, 1.0 - scale))


def posed(clip, skeleton: Skeleton, frame: int) -> np.ndarray:
    """`skeleton`'s local matrices at `frame` of `clip`, rest where it has no track."""
    local = skeleton.local.copy()
    for track in clip.tracks:
        i = skeleton.index[track.bone]
        at = local[i][3, :3] if track.translations is None else track.translations[frame]
        local[i] = compose(at, quat_wxyz_to_mat(track.rotations[frame]), UNIT_SCALE)
    return local


def _followers(parts, fo4: Skeleton, local: np.ndarray) -> dict:
    """{bone: local rotation wxyz} of Joints `parts`' twins, each turned from rest as its leader, and rods, each
    pointing at its partner as at rest, over the pose `local`."""
    world, out = fo4.fk(local), {}
    for bone, leader in parts.twins.items():
        i, k = fo4.index[bone], fo4.index[leader]
        turn = fo4.world[i][:3, :3] @ np.linalg.inv(fo4.world[k][:3, :3]) @ world[k][:3, :3]
        local[i][:3, :3] = turn @ np.linalg.inv(world[fo4.parents[i]][:3, :3])
        out[bone] = mat_to_quat_wxyz(local[i][:3, :3])
    world = fo4.fk(local)
    for bone, end in ((a, b) for rod in parts.rods for a, b in (rod, rod[::-1])):
        i, k = fo4.index[bone], fo4.index[end]
        rest = (fo4.world[k][3, :3] - fo4.world[i][3, :3]) @ np.linalg.inv(fo4.world[i][:3, :3])
        turn = turns_between(rest @ world[i][:3, :3], world[k][3, :3] - world[i][3, :3], np.array([0.0, 0.0, 1.0]))[0]
        out[bone] = mat_to_quat_wxyz(world[i][:3, :3] @ turn @ np.linalg.inv(world[fo4.parents[i]][:3, :3]))
    return out


def _converted(clips: tuple, actor: StandIn, skeletons: tuple, events: list, played: tuple, out: Path) -> bytes:
    """moved_clip() of `clips` (one, its standing idle) between `skeletons` (the stand-in's hkx bytes, FNV's NIF) with
    `events`, `played` (repeated section, root motion samples; None: none) written to `out`; its bytes."""
    fo4, pose = fo4_skeleton(skeletons[0])
    moved = moved_clip(clips[0], actor, fo4, Skeleton.from_nif(str(skeletons[1])), clips[1])
    save_clip(moved, (fo4.names, pose), events, out, *played)
    return out.read_bytes()
