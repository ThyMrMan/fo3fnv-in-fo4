"""FNV's hair textures drawn finer: LARGER times the texels, with strands as thin as FO4's along the painted ones.

The painting is enlarged, evened out along its strands (which takes the steps of
its texels away), sharpened across them, and strands too thin for it are drawn
on. Evened back it is still the painting: the same look from afar. Its strands
are first made no darker and lighter than FO4's are (calmer).
Where they show no line, and all over cropped hair, it is only enlarged, with a
fine grain.

See: docs/fork/fo4_hair_shading.md#strands
"""

import numpy as np
from scipy.ndimage import gaussian_filter, sobel, zoom

#: The alpha of a seen texel; over what share of the width a strand's line is read.
SEEN, READ = 90, 4 / 512
#: How much strands differ at most, as a share of the mean grey, and the share of the side a wider shade has.
CALM, SHADE = 0.15, 1 / 40
#: How many times the texels each way, and the most a side has.
LARGER, LARGEST = 4, 2048
#: How far a strand is followed each way, in doublings of a texel: for the painting, and for the drawn ones.
EVENED, DRAWN = 2, 6
#: How wide the drawn strands are (texels, as a spread); how dark to light they, and the grain, are beside the painting.
WIDTHS, STRENGTH, GRAIN = (0.5, 1.1), 1.0, 0.4
#: The share of a hair's texels whose contrast a drawn strand may have: a hard edge (a hair tie's) has more.
USUAL = 90
#: How much the painting is sharpened across its strands, over how many texels.
SHARPER, ACROSS = 0.8, 2.5
#: How much of the painting's alpha edge a drawn strand may take or give.
FRAYED = 1.0
#: How plain a line (half a cropped hair's are not) has strands drawn at all, and at full strength; over what texels.
PLAIN, ABOUT = (0.2, 0.45), 3
#: How often the result is put back to the painting, and the texels of it that is evened out over.
ROUNDS, KEPT = 2, 0.8


def times(shape: tuple) -> int:
    """How many times larger a texture of `shape` is drawn."""
    return max(1, min(LARGER, LARGEST // max(shape[:2])))


def finer(texture: np.ndarray) -> np.ndarray:
    """RGBA uint8 grey hair `texture` times() larger, with finer strands."""
    by = times(texture.shape)
    if by == 1:
        return texture
    paint = np.dstack([calmer(texture), texture[..., 3]]).astype(np.float32)
    noise = np.random.default_rng(0).standard_normal((texture.shape[0] * by, texture.shape[1] * by)).astype(np.float32)
    large = [_enlarged(paint[..., k], by, 3) for k in (0, 1)]
    line = strands(texture)
    clear = _enlarged(_clear(line, texture[..., 3] >= SEEN), by)
    even = _along(large + [_plain(_soft(noise, width)) for width in WIDTHS], line, by)
    grey, alpha = (w + clear * (v - w + SHARPER * (v - _soft(v, ACROSS))) for v, w in zip(even, large))
    drawn = _fine(sum(_plain(v) for v in even[2:]), by) * clear + GRAIN * _fine(_soft(noise, WIDTHS[0]), by) * (1 - clear)
    part = np.clip(alpha / 255, 0, 1)
    seen = paint[..., 1] / 255 + 1e-3
    differ = _contrast(paint[..., 0], seen, by)
    grey += STRENGTH * drawn * np.minimum(differ, np.percentile(differ[alpha >= SEEN], USUAL) if (alpha >= SEEN).any() else 0)
    alpha += FRAYED * drawn * 4 * part * (1 - part) * _contrast(paint[..., 1], np.ones_like(seen), by)
    grey, alpha = _held(grey, paint[..., 0], by), _held(alpha, paint[..., 1], by)
    return np.dstack([grey, grey, grey, alpha])


def strands(texture: np.ndarray) -> np.ndarray:
    """Per texel of RGBA hair `texture`, the line of its strands: (cos, sin) of twice its angle from U to V, as long
    (0 to 1) as it is plain."""
    grey = texture[..., :3].astype(float).mean(-1) * (texture[..., 3] / 255)
    across, down = sobel(grey, 1), sobel(grey, 0)
    xx, yy, xy = (_soft(v, READ * texture.shape[1]) for v in (across * across, down * down, across * down))
    return np.dstack([yy - xx, -2 * xy]) / np.maximum(xx + yy, 1e-6)[..., None]


def calmer(texture: np.ndarray) -> np.ndarray:
    """The grey of RGBA hair `texture`, its strands' spread at most CALM of its mean; shades wider than a strand stay."""
    grey, seen = texture[..., 0].astype(np.float32), texture[..., 3] >= SEEN
    if not seen.any():
        return grey
    weight, size = texture[..., 3] / 255 + 1e-3, SHADE * texture.shape[1]
    shade = _soft(grey * weight, size) / _soft(weight, size)
    spread = float((grey - shade)[seen].std()) / max(float(grey[seen].mean()), 1.0)
    return np.clip(shade + (grey - shade) * min(1.0, CALM / max(spread, 1e-6)), 0, 255)


def _clear(line: np.ndarray, seen: np.ndarray) -> np.ndarray:
    """How much of a drawn strand each texel of `line` has, 0 to 1: none when most `seen` ones show no line."""
    plain = _soft(np.linalg.norm(line, axis=-1), ABOUT)
    if seen.any() and np.median(plain[seen]) < PLAIN[0]:
        return np.zeros_like(plain)
    return np.clip((plain - PLAIN[0]) / (PLAIN[1] - PLAIN[0]), 0, 1)


def _along(images: list, line: np.ndarray, by: int) -> list:
    """`images` evened out along the strands of `line`, `by` times larger: the first two (the painting's) over EVENED
    doublings, the rest over DRAWN. Each doubling joins two walks: on from where the first ended, its way round there."""
    line = np.dstack([_enlarged(line[..., k], by) for k in (0, 1)])
    reach = np.clip(np.linalg.norm(line, axis=-1) * 2, 0.15, 1).astype(np.float32)
    (rows, columns), angle = reach.shape, np.arctan2(line[..., 1], line[..., 0]) / 2
    way = np.stack([np.sin(angle), np.cos(angle)]).astype(np.float32)
    walked, turned = [np.stack([w * reach, -w * reach]) for w in way], None
    here = np.arange(rows, dtype=np.int32)[:, None], np.arange(columns, dtype=np.int32)
    ahead = np.array([0, 1], np.int32)[:, None, None]
    even, done = [np.stack([v, v]) for v in images], []
    for doubling in range(DRAWN + 1):
        if doubling == EVENED + 1:
            done, even = even[:2], even[2:]
        row, column = ((h + np.rint(w).astype(np.int32)) % n for h, w, n in zip(here, walked, (rows, columns)))
        at = row * columns + column
        if turned is None:
            turned = sum(w.take(at) * w for w in way) < 0
        at += (turned ^ ahead) * (rows * columns)
        even = [(v + v.take(at)) / 2 for v in even]
        walked = [w + w.take(at) for w in walked]
        turned = turned ^ turned.take(at)
    return [v.mean(0) for v in done + even]


def _fine(values: np.ndarray, by: int) -> np.ndarray:
    """What of `values` the painting, `by` times smaller, can't show; spread 1."""
    return np.clip(_plain(values - _soft(values, by * 0.6)), -2.5, 2.5)


def _contrast(values: np.ndarray, weight: np.ndarray, by: int) -> np.ndarray:
    """How much `values` differ about each texel, `by` times larger; not by a fade."""
    near = values - _soft(values, ABOUT)
    return _enlarged(np.sqrt(np.maximum(_soft(near ** 2 * weight, ABOUT) / _soft(weight, ABOUT), 0)), by)


def _held(values: np.ndarray, paint: np.ndarray, by: int) -> np.ndarray:
    """`values` as uint8, still evening out to `paint` over KEPT of its texels."""
    rows, columns = paint.shape
    for _ in range(ROUNDS):
        mean = values.reshape(rows, by, columns, by).mean((1, 3))
        values = np.clip(values + _enlarged(_soft(paint - mean, KEPT), by), 0, 255)
    return np.rint(values).astype(np.uint8)


def _enlarged(values: np.ndarray, by: int, order: int = 1) -> np.ndarray:
    """Wrapping `values` `by` times larger, each texel's middle kept; see zoom."""
    return zoom(values.astype(np.float32), by, order=order, mode='grid-wrap', grid_mode=True)


def _soft(values: np.ndarray, size: float) -> np.ndarray:
    """Wrapping `values` evened out over `size` texels."""
    return gaussian_filter(values, size, mode='wrap')


def _plain(values: np.ndarray) -> np.ndarray:
    """`values` about 0, spread 1."""
    return (values - values.mean()) / max(float(values.std()), 1e-6)
