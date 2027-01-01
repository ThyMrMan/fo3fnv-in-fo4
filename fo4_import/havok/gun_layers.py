"""The clips a converted gun writes in place of its template's first-person additive layers: FNV's scope sway, else
clips moving nothing.

FO4's scoped and crippled-arm sway is one additive clip per gun, WPNIdleSightedWobble, turning the COM and Camera
bones by the same rotation in the world. FNV's scoped sway is ScopeWobble's Camera1st node, an authored loop of pitch
(X) and yaw (Z) in a frame facing +Y, as FO4's first-person skeleton faces; each bone takes it in its own frame.

See: docs/fork/fo4_plan_aim_sway.md#opt-3
"""

import functools
import io

import numpy as np

from asset_convert.havok.clip_retarget import mat_to_quat_wxyz
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.shader_anim import hermite

#: FO4's sway clip, lower case; the bones it turns; FNV's scope sway under an export's meshes.
SWAY_CLIP, SWAY_BONES, SCOPE_WOBBLE = 'wpnidlesightedwobble', ('COM', 'Camera'), 'characters/weaponwobbles/scopewobble.nif'
#: Frames a second the sway is sampled at.
SWAY_FPS = 30


def neutral_clip(bones: list, length: float) -> DecodedClip:
    """A two-key clip of `length` seconds holding every one of `bones` at identity (an additive layer's no-op)."""
    times = np.array([0.0, length])
    return DecodedClip(name='neutral', duration=length, cycle_type=0, frequency=1.0, times=times,
                       tracks=[BoneTrack(bone=b, rotations=np.tile((1.0, 0.0, 0.0, 0.0), (2, 1)),
                                         translations=np.zeros((2, 3))) for b in bones])


@functools.lru_cache(maxsize=4)
def scope_wobble(raw: bytes) -> tuple:
    """(times, pitch, yaw), seconds and radians, of a ScopeWobble NIF's bytes over its loop."""
    data = NifFormat.Data()
    data.read(io.BytesIO(raw))
    control = next(b for b in data.blocks if isinstance(b, NifFormat.NiTransformController))
    length = control.stop_time - control.start_time
    times = np.linspace(0.0, length, round(length * SWAY_FPS) + 1)
    axes = control.interpolator.data.xyz_rotations
    return times, hermite(list(axes[0].keys), times), hermite(list(axes[2].keys), times)


def sway_clip(raw: bytes, dst) -> DecodedClip:
    """The additive sway clip on FO4 skeleton `dst` (clip_retarget.Skeleton) of ScopeWobble's bytes `raw`."""
    times, pitch, yaw = scope_wobble(raw)
    clip = neutral_clip(dst.names, float(times[-1]))
    clip.times, tracks = times, {t.bone: t for t in clip.tracks}
    for track in clip.tracks:
        track.rotations = np.tile((1.0, 0.0, 0.0, 0.0), (len(times), 1))
        track.translations = np.zeros((len(times), 3))
    for bone in SWAY_BONES:
        rest = dst.world[dst.index[bone]][:3, :3]
        tracks[bone].rotations = np.array([mat_to_quat_wxyz(rest @ _turn(x, z) @ rest.T) for x, z in zip(pitch, yaw)])
    return clip


def _turn(x: float, z: float) -> np.ndarray:
    """The row-vector rotation by `x` about X, then `z` about Z."""
    (cx, sx), (cz, sz) = (np.cos(x), np.sin(x)), (np.cos(z), np.sin(z))
    return (np.array([[1, 0, 0], [0, cx, sx], [0, -sx, cx]])
            @ np.array([[cz, sz, 0], [-sz, cz, 0], [0, 0, 1]]))
