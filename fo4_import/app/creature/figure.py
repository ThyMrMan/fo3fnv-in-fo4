"""A converted creature and FNV's own, each posed by the same clip: ours from the hkx files the game loads, FNV's from
its own NIF and KF, worked out apart from the converter so a conversion fault shows.

Frames are row vectors (4x4): world = local @ parent's.

See: docs/fork/fo4_creature_viewer.md#sides
"""

import struct

import numpy as np

from asset_convert.havok.clip_retarget import compose, mat_to_quat_wxyz, quat_wxyz_to_mat
from asset_convert.havok.kf_decode import ACCUM_ROOT_BONES
from external.pynifly_hkx.anim_fo4 import parse_fo4_animation, parse_fo4_skeleton
from fo4_import.app.hold.figure import skins
from fo4_import.app.preview.scene import Part, face_normals
from fo4_import.havok import packfile
from fo4_import.havok.kf_cache import decoded, layered
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.outfit import fnv_nif, is_cap, prn_bone
from fo4_import.rig.assets import fo4_name, motion_samples

#: The class holding a clip's root motion, and its member.
MOTION, SAMPLES = 'hkaDefaultAnimatedReferenceFrame', 'referenceFrameSamples'


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------

def unit(vectors: np.ndarray) -> np.ndarray:
    """`vectors` at length 1 (zero ones kept)."""
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)


def local_frame(at, rotation, scale: float = 1.0) -> np.ndarray:
    """The frame of translation `at`, quaternion (w x y z) and scale."""
    return compose(np.asarray(at, float), quat_wxyz_to_mat(rotation), float(scale))


def channels(m: np.ndarray) -> tuple:
    """Frame `m` as (translation, quaternion w x y z, scale)."""
    scale = float(np.linalg.norm(m[0, :3]))
    return m[3, :3], mat_to_quat_wxyz(m[:3, :3] / scale), scale


def renamed(frames: dict) -> dict:
    """FNV node `frames` under our bone names."""
    return {fo4_name(name): frame for name, frame in frames.items()}


# ---------------------------------------------------------------------------
# Our files
# ---------------------------------------------------------------------------

class OurClip:
    """One of our hkx clips: its tracks and its root motion."""

    def __init__(self, raw: bytes):
        """Parse hkx bytes `raw`."""
        self.anim, self.motion = parse_fo4_animation(raw), hkx_motion(raw)
        self.count, self.duration = self.anim.num_frames, self.anim.duration

    def local(self, bone: int, frame: int) -> 'np.ndarray | None':
        """Bone `bone`'s local frame at `frame`; None where the clip has no track for it."""
        track = self.anim.tracks[bone] if bone < len(self.anim.tracks) else None
        if track is None or not track.rotations:
            return None
        pick = lambda held: held[min(frame, len(held) - 1)]
        x, y, z, w = pick(track.rotations)
        return local_frame(pick(track.translations), (w, x, y, z), pick(track.scales)[0] if track.scales else 1.0)


def hkx_motion(raw: bytes) -> np.ndarray:
    """The (x, y, z, yaw) root motion samples of hkx bytes `raw`; one zero sample for none."""
    pf = packfile.read(raw)
    at = next((s for s, c in pf.virtual if c == MOTION), None)
    if at is None:
        return np.zeros((1, 4))
    member = next(m for m in pf.cl.members(MOTION) if m.name == SAMPLES)
    count = struct.unpack_from('<i', raw, pf.base + at + member.offset + 8)[0]
    return np.array(struct.unpack_from(f'<{4 * count}f', raw, pf.base + pf.local[at + member.offset])).reshape(-1, 4)


class Ours:
    """Our skeleton.hkx and one body."""

    def __init__(self, skeleton: bytes, body: list):
        """`skeleton`: skeleton.hkx bytes; `body`: the bytes of the body's NIFs (None for a missing one)."""
        fo4 = parse_fo4_skeleton(skeleton)
        self.names, self.parents = fo4.bones, fo4.parents
        self.rest = [local_frame(p.translation, (p.rotation[3], *p.rotation[:3]), p.scale[0])
                     for p in fo4.reference_pose]
        self.skins = [s for raw in body for s in skins(raw)]

    def frames(self, clip: 'OurClip | None', frame: int) -> dict:
        """{bone: world frame} at `frame` of `clip` (None: at rest), a repeated name's first."""
        out = []
        for i, p in enumerate(self.parents):
            local = clip.local(i, frame) if clip else None
            local = self.rest[i] if local is None else local
            out.append(local if p < 0 else local @ out[p])
        return dict(reversed(list(zip(self.names, out))))

    def pose(self, frames: dict, shift: np.ndarray) -> None:
        """Move the body to `frames`, then by `shift`."""
        moved = {n: f.copy() for n, f in frames.items()}
        for f in moved.values():
            f[3, :3] += shift
        for skin in self.skins:
            skin.pose(moved)

    def parts(self) -> list:
        """The body's Parts."""
        return [s.part for s in self.skins]


# ---------------------------------------------------------------------------
# FNV's files
# ---------------------------------------------------------------------------

class FnvClip:
    """One of FNV's KF clips over the one below it: its tracks (`own`: the KF's), the root motion taken out, its keys."""

    def __init__(self, path, under=()):
        """Decode `path`, over `under` (layered())."""
        clip, motion = layered(path, under)
        self.own = {t.bone for t in decoded(path)[0].tracks}
        self.motion = np.array(motion_samples(motion, len(clip.times)))
        self.count, self.duration, self.keys = len(clip.times), clip.duration, clip.text_keys
        self.tracks = {t.bone: t for t in clip.tracks}

    def local(self, bone: str, frame: int, rest: np.ndarray) -> np.ndarray:
        """Node `bone`'s local frame at `frame`, its channels the clip lacks from frame `rest`; the accumulation root
        without a track is unmoved.
        See: docs/commentary/asset_convert_falloutnv.md#accum-root-identity
        """
        track, at, held = self.tracks.get(bone), min(frame, self.count - 1), channels(rest)
        if track is None:
            return np.eye(4) if bone == ACCUM_ROOT_BONES[0] else rest
        moved = (track.translations, track.rotations, track.scales)
        return local_frame(*(own if keys is None else keys[at] for keys, own in zip(moved, held)))


def partition_weights(skin, count: int) -> np.ndarray:
    """Per vertex (of `count`) and bone of NiSkinInstance `skin`, the weight FNV draws with: its partitions' (four a
    vertex), else NiSkinData's."""
    out, parts = np.zeros((count, len(skin.bones))), getattr(skin.skin_partition, 'skin_partition_blocks', ())
    for part in parts:
        for at, bones, weights in zip(part.vertex_map, part.bone_indices, part.vertex_weights):
            out[at] = 0.0
            for bone, weight in zip(bones, weights):
                out[at, part.bones[bone]] += weight
    if not out.any():
        for k, held in enumerate(skin.data.bone_list):
            np.add.at(out[:, k], [w.index for w in held.vertex_weights], [w.weight for w in held.vertex_weights])
    return out


class FnvSkin:
    """One FNV body shape: a Part moved by the bones its NiSkinData names, or by the bone its part attaches to; `bound`
    its points as its own file poses them, None for a shape without a skin."""

    def __init__(self, geom, root, bone: str):
        """Shape `geom` of part `root`; `bone`: the node a shape without a skin follows."""
        data, count = geom.data, geom.data.num_vertices
        self.name = geom.name.decode('cp1252')
        self.points = np.array([(v.x, v.y, v.z, 1.0) for v in data.vertices])
        self.weights, self.binds, self.bound = {}, {}, None
        if geom.skin_instance:
            drawn = partition_weights(geom.skin_instance, count)
            for k, (node, held) in enumerate(zip(geom.skin_instance.bones, geom.skin_instance.data.bone_list)):
                name = node.name.decode('cp1252')
                self.weights[name], self.binds[name] = drawn[:, k], np.array(held.get_transform().as_list())
            own = {n.name.decode('cp1252'): np.array(n.get_transform(root).as_list()) for n in geom.skin_instance.bones}
            self.bound = self.placed(own)
        else:
            self.weights[bone], self.binds[bone] = np.ones(count), np.array(geom.get_transform(root).as_list())
        uv = np.array([(t.u, t.v) for t in data.uv_sets[0]]) if len(data.uv_sets) else np.zeros((count, 2))
        tris = np.array(data.get_triangles(), np.uint32).reshape(-1, 3)
        self.part = Part(self.name, np.zeros((count, 3), np.float32), np.zeros((count, 3), np.float32),
                         uv.astype(np.float32), tris)

    def placed(self, frames: dict) -> np.ndarray:
        """The shape's points at node `frames`; a missing bone's weight goes to the vertex's others."""
        out, total = np.zeros((len(self.points), 3)), np.zeros(len(self.points))
        for name, weights in self.weights.items():
            if name in frames:
                out += weights[:, None] * (self.points @ self.binds[name] @ frames[name])[:, :3]
                total += weights
        return out / np.maximum(total, 1e-9)[:, None]

    def pose(self, frames: dict, shift: np.ndarray) -> None:
        """Move the Part to `frames`, then by `shift`."""
        self.part.positions = (self.placed(frames) + shift).astype(np.float32)
        self.part.normals = unit(face_normals(self.part.positions, self.part.triangles)).astype(np.float32)


def shown(geom) -> bool:
    """Whether FNV draws shape `geom`: not hidden, and with a shader."""
    return not geom.flags & 1 and any(isinstance(p, NifFormat.BSShaderProperty) for p in geom.get_properties())


class Theirs:
    """FNV's skeleton NIF and one body's parts; `dropped` names the shapes FNV draws that hang on no bone."""

    def __init__(self, skeleton: str, parts: list):
        """`skeleton` and `parts`: FNV NIF paths."""
        self.nodes, self.skins, self.dropped = {}, [], []
        self._walk(fnv_nif(skeleton), '')
        for path in parts:
            self._part(fnv_nif(path))

    def _walk(self, node, parent: str) -> None:
        """Keep every NiNode under `node` (a repeated name's first): its parent and rest transform."""
        for child in node.children:
            if isinstance(child, NifFormat.NiNode):
                name = child.name.decode('cp1252')
                self.nodes.setdefault(name, (parent, np.array(child.get_transform().as_list())))
                self._walk(child, name)

    def _part(self, root) -> None:
        """Keep body part `root`'s drawn shapes."""
        bone = prn_bone(root) or ''
        for geom in root.tree():
            if not isinstance(geom, NifFormat.NiTriBasedGeom) or is_cap(geom) or not shown(geom):
                continue
            if geom.skin_instance or bone in self.nodes:
                self.skins.append(FnvSkin(geom, root, bone))
            else:
                self.dropped.append(geom.name.decode('cp1252'))

    def drawn(self) -> set:
        """The nodes the body's shapes hang on, and every node above one."""
        out = {bone for skin in self.skins for bone, weights in skin.weights.items() if weights.any()} & set(self.nodes)
        for name in list(out):
            while (name := self.nodes[name][0]) and name not in out:
                out.add(name)
        return out

    def frames(self, clip: 'FnvClip | None', frame: int) -> dict:
        """{node: world frame} at `frame` of `clip`; the rest pose for None."""
        out = {}
        for name, (parent, rest) in self.nodes.items():
            local = rest if clip is None else clip.local(name, frame, rest)
            out[name] = local @ out[parent] if parent else local
        return out

    def pose(self, frames: dict, shift: np.ndarray) -> None:
        """Move the body to `frames`, then by `shift`."""
        for skin in self.skins:
            skin.pose(frames, shift)

    def parts(self) -> list:
        """The body's Parts."""
        return [s.part for s in self.skins]
