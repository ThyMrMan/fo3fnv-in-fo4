"""FNV's hair colours through FO4's own hair colouring: a grey texture looked up in a palette by the hair colour form.

FO4 draws hair in the palette texel at (the diffuse's grey, the hair colour
form's CNAM). FNV draws it as texture x 2 x HCLR, and FNV's hair textures are
one tint times grey, so each has a palette of its own holding exactly that for
every HCLR of a plugin. A colour's row lies within REACH of the vanilla row
nearest it: brows and vanilla beards, drawn in the vanilla palette, take that
vanilla colour from the same form. FO4 blends in linear light, FNV in the
colours as stored, so blended hair takes an alpha of its own (linear_alpha).

See: docs/fork/fo4_facegen_plan.md#hair-palette
"""

import io
import struct

import numpy as np
from PIL import Image

from fo4_import.face import hair

#: A palette's texels across (grey) and down (hair colours).
WIDTH, HEIGHT = 32, 8192
#: The greys at the middles of a palette's outer texels, past which a sampler that wraps would mix the two ends.
EDGES = 255 * 0.5 / WIDTH, 255 * (1 - 0.5 / WIDTH)
#: How far (of the palette's height) a colour's row may lie from its vanilla one: 4 of the vanilla palette's 512 rows.
REACH = 4 / 512
#: The greys (0..1) of the texels hair colours are compared on.
GREYS = np.linspace(0.16, 0.47, 8)
#: Alpha above which a hair texel counts towards its texture's tint, and the share of them its grey range holds.
SEEN, RANGE = 20, 99.9
#: The screen's gamma, and how bright FNV's hair is beside the skin it fades into.
GAMMA, DARK = 2.2, 0.3


def grey_texture(drawn: np.ndarray) -> tuple:
    """(RGBA uint8 with FNV hair texture `drawn`'s grey in every colour channel, spread over EDGES; the RGB
    the texture has at full grey). `drawn` is fnv_hair_rgb's at an HCLR of half."""
    seen = drawn[drawn[..., 3] > SEEN][:, :3]
    seen = seen if len(seen) else drawn[..., :3].reshape(-1, 3)
    grey = seen.mean(1)
    top = max(float(np.percentile(grey, RANGE)), 1.0)
    tint = (seen * grey[:, None]).sum(0) / max(float((grey ** 2).sum()), 1.0)
    level = np.clip(drawn[..., :3].mean(-1, keepdims=True) / top * 255, *EDGES)
    return np.rint(np.concatenate([np.repeat(level, 3, -1), drawn[..., 3:]], -1)).astype(np.uint8), tint * top


def linear_alpha(alpha: np.ndarray) -> np.ndarray:
    """The alpha (0..1) that blends in FO4 as `alpha` does in FNV.
    See: docs/fork/fo4_facegen_plan.md#own-hair-blend
    """
    return (1 - (1 - alpha * (1 - DARK)) ** GAMMA) / (1 - DARK ** GAMMA)


def blended(texture: np.ndarray) -> np.ndarray:
    """RGBA uint8 `texture` with linear_alpha's alpha."""
    return np.dstack([texture[..., :3], np.rint(linear_alpha(texture[..., 3] / 255) * 255).astype(np.uint8)])


def _look(rgb: np.ndarray) -> np.ndarray:
    """[colours, GREYS, 3] Lab of drawn colours `rgb` [colours, GREYS, 3]."""
    return hair.lab(rgb).reshape(rgb.shape)


class Rows:
    """The palette row of each of a plugin's hair colours."""

    def __init__(self, colours: list, vanilla: np.ndarray, indices: list):
        """For HCLR `colours` [(r, g, b)], given the vanilla palette's image `vanilla` and hair colour forms' CNAM
        `indices`."""
        colours, indices = sorted(set(colours)), np.array(sorted(indices))
        looks = _look(np.array(colours, float)[:, None] * 2 * GREYS[:, None])
        rows = np.minimum((indices * len(vanilla)).astype(int), len(vanilla) - 1)
        forms = _look(vanilla[rows][:, (GREYS * (vanilla.shape[1] - 1)).round().astype(int), :3].astype(float))
        nearest = np.linalg.norm(looks[:, None] - forms, axis=-1).mean(-1).argmin(1)
        self.row = {}
        for form, index in enumerate(indices):
            held = [i for i in np.argsort(looks[:, :, 0].mean(1), kind='stable') if nearest[i] == form]
            self.row.update(_spread([colours[i] for i in held], looks[held], int(index * HEIGHT)))
        kept = {row: colour for colour, row in sorted(self.row.items(), reverse=True)}
        self.rows = np.array(sorted(kept))
        self.colours = np.array([kept[r] for r in self.rows], float).reshape(-1, 3)

    def index(self, colour: tuple) -> float:
        """The hair colour form CNAM drawing HCLR `colour`."""
        return (self.row[tuple(colour)] + 0.5) / HEIGHT

    def palette(self, full: np.ndarray) -> bytes:
        """The DDS of the palette of a hair texture whose RGB at full grey is `full` (grey_texture), one level, raw;
        a row of no colour takes the nearest one's."""
        near = np.searchsorted((self.rows[1:] + self.rows[:-1]) / 2, np.arange(HEIGHT))
        across = (np.arange(WIDTH) + 0.5) / WIDTH
        rgb = across[None, :, None] * full * 2 * self.colours[near][:, None] / 255
        rgba = np.concatenate([np.clip(rgb, 0, 255), np.full((HEIGHT, WIDTH, 1), 255.0)], -1)
        out = io.BytesIO()
        Image.fromarray(np.rint(rgba).astype(np.uint8), 'RGBA').save(out, 'DDS')
        return out.getvalue()


def _spread(colours: list, looks: np.ndarray, middle: int) -> dict:
    """{colour: row} of `colours` (dark to light, `looks` their Lab) about row `middle`, one row each; past the rows
    in REACH, those standing farthest apart have one and the rest share the nearest's."""
    most = int(2 * REACH * HEIGHT)
    own = np.arange(len(colours))
    if len(colours) > most:
        flat = looks.reshape(len(looks), -1)
        chosen, gap = [0], np.linalg.norm(flat - flat[0], axis=1)
        while len(chosen) < most:
            chosen.append(int(gap.argmax()))
            gap = np.minimum(gap, np.linalg.norm(flat - flat[chosen[-1]], axis=1))
        chosen = np.array(sorted(chosen))
        own = np.linalg.norm(flat[:, None] - flat[chosen], axis=-1).argmin(1)
    first = middle - (int(own.max(initial=0)) + 1) // 2
    return {colour: first + int(at) for colour, at in zip(colours, own)}


def rows(assets: hair.Fo4Assets, colours: list) -> Rows:
    """Rows for HCLR `colours` beside Fallout4.esm's hair colour forms."""
    held = [struct.unpack('<f', s[b'CNAM'][0])[0] for s in assets.colours.values()
            if b'FNAM' in s and s[b'FNAM'][0][0] & hair.HAIR_COLOUR_FLAGS == hair.HAIR_COLOUR_FLAGS]
    return Rows(colours, hair.image(assets.archives.read(hair.HAIR_GRADIENT)), held)
