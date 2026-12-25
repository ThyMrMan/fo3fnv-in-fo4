"""A weather's ambient light by direction (WTHR DALC): FO3/FNV's one ambient color on the ground, vanilla's shape around it.

A DALC names the ways light travels: X+ X- Y+ Y- Z+ Z-, so Z- is the sky's light on the ground. FO4 turns the six
into an average plus one slope per axis, adds them for the surface's normal as display colors, then goes to linear.

See: docs/fork/fo4_look.md#directional-ambient
"""

import numpy as np

from fo4_import.spike.imagespace import FNV_LUMA

#: Bytes of a DALC's six colors; its specular color and fresnel power follow.
FACES = 24
#: The directions lighting an underside and the ground.
UNDERSIDE, GROUND = 4, 5


def surface_light(dalc: bytes) -> np.ndarray:
    """The display color (0 to 255) DALC `dalc` gives the surface that squarely meets each of its six directions.

    See: docs/fork/fo4_look.md#directional-ambient-axis
    """
    faces = np.frombuffer(dalc[:FACES], np.uint8).reshape(6, 4)[:, :3].astype(float)
    pairs = faces.reshape(3, 2, 3)
    slope, mean = (pairs[:, 1] - pairs[:, 0]) / 2, faces.mean(0)
    return np.stack([mean - slope, mean + slope], 1).reshape(6, 3)


def contrast(ground: np.ndarray, lit: np.ndarray, night: np.ndarray) -> float:
    """The part (0 to 1) of the way from flat `ground` to `lit` that keeps every surface as bright as in vanilla's
    `night`, or as `ground` where that is dimmer."""
    level = ground @ FNV_LUMA
    drop = level - lit @ FNV_LUMA
    room = np.maximum(level - night @ FNV_LUMA, 0)
    return min((r / d for r, d in zip(room, drop) if d > r), default=1.0)


def directional_ambient(dalc: bytes, ambient: bytes, night: bytes) -> bytes:
    """Vanilla `dalc` giving the ground exactly source color `ambient` (RGB, unused), other surfaces vanilla's share
    of it, never under vanilla's night DALC `night` (contrast); specular kept.

    See: docs/fork/fo4_look.md#directional-ambient
    """
    ground, shape = np.array(list(ambient[:3]), float), surface_light(dalc)
    up = shape[GROUND]
    lit = np.where(up > 0, shape * ground / np.where(up > 0, up, 1), ground)
    lit = ground - contrast(ground, lit, surface_light(night)) * (ground - lit)
    pair = np.clip(np.rint(lit[UNDERSIDE] + ground), ground, 2 * ground)
    walls = np.clip(np.rint(lit[[0, 2]]), np.maximum(pair - 255, 0), np.minimum(pair, 255))
    faces = np.stack([walls[0], pair - walls[0], walls[1], pair - walls[1], pair - ground, ground]).astype(np.uint8)
    return b''.join(face.tobytes() + ambient[3:4] for face in faces) + dalc[FACES:]
