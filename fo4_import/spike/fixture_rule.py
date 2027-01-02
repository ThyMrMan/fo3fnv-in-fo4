"""Which lit fixtures of an FO3/FNV plugin get a light, and which light, from the lights its makers placed.

FO3 and FNV place a lamp and its light as two references. A model is a light giver when most of its interior
placements have a light at one spot in the lamp's own space (LightGiver), which a lamp has and a lit wall, a
screen or a switched-off lamp has not; so is a glowing model named a lamp (named_lamp) that its makers nearly always
gave a light where no other one reaches it. A placement of such a model that no light reaches gets the light its
nearest lit twin in the cell has, else the model's commonest one, at that spot. The first rule on Fallout4.esm
picks its lit lamps and signs and none of their Off or Broken copies.

See: docs/fork/fo4_look.md#fixture-lights
"""

import collections
import re
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree

from fo4_import.nif.lit_shapes import lit_box
from fo4_import.pipeline.export_index import export_file, export_records, script_words
from fo4_import.spike.placement import place
from fo4_import.spike.scol import rotation

#: A light this near a model's usual spot is its light; one this far from its lit box is still beside it.
SPOT, BESIDE = 64.0, 128.0
#: A light giver: this many interior placements have the light and this share of them; with fewer, a larger share.
SURE, SHARE = 10, 0.5
FEW, FEW_SHARE = 5, 0.75
#: A model file named for a lamp, and one named for a dark lamp.
LAMP_NAME, DARK_NAME = re.compile('light|lamp|sconce|chandelier|lantern|candle'), re.compile('off(?!rm|ice)|broken|dim|switch')
#: A named lamp's share of interior placements with their own light, of the ones no other light reaches.
ALONE_SHARE = 0.75
#: The longest lit part one light stands for: a string of bulbs or a rack of lamps is longer.
LONGEST = 256.0
#: Light (1 - (distance / radius)^2) from which a spot counts as lit already.
LIT = 0.5
#: Lights reaching one spot, the added one included: the median at Fallout4.esm's interior lit fixtures.
OVERLAP = 5
#: Largest radius of an added light: the 75th percentile at Fallout4.esm's lit fixtures (median 163).
RADIUS_MAX = 244.0
#: FNV LIGH flags that rule a light out for a steady lamp: negative, flicker, off by default, slow flicker, pulses.
UNSTEADY = 0x4 | 0x8 | 0x20 | 0x40 | 0x80 | 0x100
#: Base record types that are fixtures, and the reference flag Initially Disabled.
FIXTURES, DISABLED = ('STAT', 'MSTT', 'ACTI', 'FURN'), 0x800


@dataclass(frozen=True)
class Added:
    """A light to place for fixture reference `fixture`: `light` (LIGH) at `pos`, `radius`, `emittance` (LIGH or
    ''), FormIDs in the source plugin's numbering."""
    fixture: str
    light: str
    emittance: str
    pos: tuple
    radius: float


@dataclass
class LightGiver:
    """A model lit in most places: its light's `spot` in the lamp's space (unscaled), its commonest steady light
    (`look`: LIGH, emittance) and typical `radius`; `lit`: its lit placements, by space; `partly`: a named_lamp()'s."""
    spot: np.ndarray
    look: tuple
    radius: float
    lit: dict = field(default_factory=dict)
    partly: bool = False


class Lamp:
    """One placed fixture: its reference, model, `space` and `box` (its mesh's lit part)."""

    def __init__(self, ref: dict, model: str, space: tuple, box: tuple):
        """Read `ref`'s place."""
        self.ref, self.model, self.space, self.box = ref, model, space, box
        pos, rot = place(ref)
        self.pos, self.turn, self.scale = np.array(pos), rotation(rot), float(ref.get('XSCL.Scale', 1.0))

    def local(self, point: np.ndarray) -> np.ndarray:
        """`point` in the lamp's space, unscaled."""
        return self.turn.T @ (point - self.pos) / self.scale

    def at(self, spot: np.ndarray, reach: float) -> np.ndarray:
        """`spot` in the world, moved out with an enlarged lamp only within `reach`.
        See: docs/fork/fo4_look.md#fixture-lights-enlarged
        """
        away = spot * self.scale
        return self.pos + self.turn @ (away if np.linalg.norm(away) < reach else spot * min(self.scale, 1.0))

    def gap(self, local: np.ndarray) -> float:
        """Distance from `local` to the lit box, in world units."""
        return float(np.linalg.norm(local - np.clip(local, *self.box))) * self.scale


class Lights:
    """The placed lights of one interior or worldspace: `refs` with their `points` and `radii`; add() appends."""

    def __init__(self, refs: list, bases: dict):
        """`refs`: LIGH references; `bases`: {LIGH FormID: record}."""
        self.refs = refs
        self.points = np.array([place(r)[0] for r in refs]).reshape(-1, 3)
        self.radii = np.array([radius(r, bases) for r in refs])
        self.tree = cKDTree(self.points) if refs else None

    def near(self, point: np.ndarray, reach: float) -> list:
        """Indexes of the source's lights within `reach` of `point`."""
        return self.tree.query_ball_point(point, reach) if self.tree else []

    def reaching(self, point: np.ndarray, but: tuple = ()) -> np.ndarray:
        """Each reaching light's strength at `point`, 1 - (d / r)^2, less the ones at indexes `but`; added ones too."""
        with np.errstate(divide='ignore', invalid='ignore'):
            strength = 1 - (np.linalg.norm(self.points - point, axis=1) / self.radii) ** 2
        strength[list(but)] = 0
        return strength[(self.radii > 0) & (strength > 0)]

    def add(self, point: np.ndarray, reach: float) -> None:
        """An added light joins the ones reaching() counts."""
        self.points, self.radii = np.vstack([self.points, point]), np.append(self.radii, reach)


def radius(ref: dict, bases: dict) -> float:
    """A LIGH reference's radius: its base's plus its own XRDS."""
    return float(bases[ref['NAME']]['DATA.Radius']) + float(ref.get('XRDS.Radius', 0))


def usable(light: dict) -> bool:
    """Whether LIGH `light` is steady, with no mesh, sound or script."""
    return not int(light['DATA.Flags']) & UNSTEADY and int(light['DATA.Radius']) > 0 \
        and not any(light.get(k) for k in ('Model.MODL', 'SNAM.Sound', 'SCRI'))


def named_lamp(model: str, box: tuple) -> bool:
    """Whether `model` is named for a lit lamp and its lit `box` is one lamp's size."""
    name = model.rsplit('\\', 1)[-1]
    return bool(LAMP_NAME.search(name)) and not DARK_NAME.search(name) and max(np.subtract(*box[::-1])) <= LONGEST


def common_spot(lamps: dict) -> tuple:
    """(spot, the lamps with a light within SPOT of it) for `lamps` {lamp: [a light's place in its space]}: the
    light position most of them share."""
    points = np.array([p for places in lamps.values() for p in places]).reshape(-1, 3)
    owner = np.array([i for i, places in enumerate(lamps.values()) for _ in places])
    if not len(points):
        return None, []
    tree = cKDTree(points)
    spot = points[max(tree.query_ball_point(points, SPOT), key=lambda near: (len(set(owner[near])), -min(near)))].mean(0)
    keys = list(lamps)
    return spot, [keys[i] for i in sorted(set(owner[tree.query_ball_point(spot, SPOT)]))]


class FixtureLights:
    """The rule over one export: its light givers and the lights to add."""

    def __init__(self, export_dir):
        """Read the export's placed lights and lit fixtures."""
        self.export_dir, self.counts = export_dir, collections.Counter()
        self.lights = {r['FormID']: r for r in export_records(export_dir, 'LIGH')}
        self.cells = {r['FormID']: r for r in export_records(export_dir, 'CELL')}
        refs = [r for r in export_records(export_dir, 'REFR') if r.get('ParentCELL') in self.cells]
        self.linked = {r['XLKR.LinkedRef'] for r in refs if 'XLKR.LinkedRef' in r}
        placed = collections.defaultdict(list)
        for ref in (r for r in refs if r['NAME'] in self.lights):
            placed[self.space(ref)].append(ref)
        self.spaces = collections.defaultdict(lambda: Lights([], {}),
                                              {space: Lights(found, self.lights) for space, found in placed.items()})
        self.bases = {r['FormID']: r for sig in FIXTURES for r in export_records(export_dir, sig) if r.get('Model.MODL')}
        self.lamps = self._lamps(refs)
        self.givers = {m: g for m, lamps in self.lamps.items() if (g := self._giver(lamps))}

    def space(self, ref: dict) -> tuple:
        """('', interior CELL) or (WRLD, '') of `ref`: where positions compare."""
        world = self.cells[ref['ParentCELL']].get('ParentWRLD')
        return (world, '') if world else ('', ref['ParentCELL'])

    def _lamps(self, refs: list) -> dict:
        """{model: its placed Lamps} of the models with a lit box and enough interior placements to judge."""
        by_model = collections.defaultdict(list)
        for ref in (r for r in refs if r['NAME'] in self.bases):
            by_model[self.bases[ref['NAME']]['Model.MODL'].replace('\\\\', '\\').replace('/', '\\').lower()].append(ref)
        out = {}
        for model, found in sorted(by_model.items()):
            path = export_file(self.export_dir, 'meshes', model)
            box = lit_box(path) if sum(self.space(r)[1] != '' for r in found) >= FEW and path.is_file() else None
            if box:
                out[model] = [Lamp(r, model, self.space(r), box) for r in found]
        return out

    def beside(self, lamp: Lamp) -> dict:
        """{index of a light in the lamp's space: its place in it} of the lights within BESIDE + SPOT of its box."""
        lights, reach = self.spaces[lamp.space], BESIDE + SPOT
        corner = float(np.linalg.norm(np.abs(lamp.box).max(0))) * lamp.scale
        found = ((i, lamp.local(lights.points[i])) for i in lights.near(lamp.pos, corner + reach))
        return {i: at for i, at in found if lamp.gap(at) <= reach}

    def _giver(self, lamps: list) -> 'LightGiver | None':
        """The LightGiver of a model's `lamps`, judged on its interior ones; None when it is none."""
        inside = {lamp: self.beside(lamp) for lamp in lamps if lamp.space[1]}
        spot, lit = common_spot({lamp: list(found.values()) for lamp, found in inside.items()})
        partly = len(lit) < FEW or len(lit) < (SHARE if len(lit) >= SURE else FEW_SHARE) * len(inside)
        if partly:
            if not self._partly_lit(list(inside)):
                return None
            if len(lit) < FEW:
                spot, lit = np.mean(lamps[0].box, 0), [lamp for lamp, found in inside.items() if found]
        looks, radii, by_space = collections.Counter(), [], collections.defaultdict(list)
        for lamp in lit:
            index = min(inside[lamp], key=lambda i: np.linalg.norm(inside[lamp][i] - spot))
            ref = self.spaces[lamp.space].refs[index]
            radii.append(radius(ref, self.lights))
            if look := self.look(ref):
                looks[look] += 1
                by_space[lamp.space].append((lamp, look))
        if not looks:
            return None
        return LightGiver(spot, min(looks, key=lambda k: (-looks[k], k)), min(float(np.median(radii)), RADIUS_MAX), by_space, partly)

    def _partly_lit(self, inside: list) -> bool:
        """Whether named_lamp()s `inside` have their own light where no other reaches.
        See: docs/fork/fo4_look.md#fixture-lights-named
        """
        alone = [bool(own) for lamp in inside if not self._reaching(lamp, own := self._own(lamp)).size]
        return named_lamp(inside[0].model, inside[0].box) and sum(alone) >= max(FEW, ALONE_SHARE * len(alone))

    def _own(self, lamp: Lamp) -> list:
        """Indexes of the lights within BESIDE of `lamp`."""
        return [i for i, at in self.beside(lamp).items() if lamp.gap(at) <= BESIDE]

    def _reaching(self, lamp: Lamp, own: list) -> np.ndarray:
        """Strengths of the lights reaching the middle of `lamp`, less its `own`."""
        return self.spaces[lamp.space].reaching(lamp.at(np.mean(lamp.box, 0), LONGEST), own)

    def _reached(self, lamp: Lamp, spot: np.ndarray, partly: bool) -> str:
        """How light reaches `lamp`, whose own would be at `spot`; '' when none does. Any light is enough for a
        `partly` lit model's: its makers let one light serve several."""
        if self._own(lamp):
            return 'has a light beside it'
        reaching = self.spaces[lamp.space].reaching(spot)
        return 'stands in another light' if reaching.size and (partly or reaching.max() >= LIT) else \
            'at the overlap limit' if reaching.size >= OVERLAP else ''

    def look(self, ref: dict) -> 'tuple | None':
        """(LIGH, emittance LIGH or '') of light reference `ref`; None when it can't be reused: unusable(), or lit
        by a region's daylight."""
        emittance = ref.get('XEMI.Emittance', '')
        if not usable(self.lights[ref['NAME']]) or emittance and emittance not in self.lights:
            return None
        return ref['NAME'], emittance

    def refused(self, lamp: Lamp) -> str:
        """Why `lamp` can't get a light that follows its state ('' when it can): placed disabled, scripted, named
        by a script, another reference's link, or glowing with a region's daylight."""
        ref, emittance = lamp.ref, lamp.ref.get('XEMI.Emittance')
        if int(ref['RecordFlags']) & DISABLED:
            return 'placed disabled'
        if self.bases[ref['NAME']].get('SCRI') or ref['FormID'] in self.linked or \
                ref.get('EditorID', '').lower() in script_words(self.export_dir):
            return 'may be switched by a script'
        return 'lit by daylight' if emittance and emittance not in self.lights else ''

    def added(self, wanted) -> list:
        """The lights to add at the fixture references `wanted`(ref) passes, in FormID order, partly lit models
        last: none beside a light or where one already shines (LIT), nor past OVERLAP; `counts` says what became of each."""
        out = []
        lamps = [lamp for model in self.givers for lamp in self.lamps[model] if wanted(lamp.ref)]
        for lamp in sorted(lamps, key=lambda lamp: (self.givers[lamp.model].partly, lamp.ref['FormID'])):
            giver, lights = self.givers[lamp.model], self.spaces[lamp.space]
            spot = lamp.at(giver.spot, giver.radius)
            state = self._reached(lamp, spot, giver.partly) or self.refused(lamp) or 'added'
            self.counts[state] += 1
            if state == 'added':
                lights.add(spot, giver.radius)
                out.append(self._light(lamp, giver, spot))
        return out

    def _light(self, lamp: Lamp, giver: LightGiver, spot: np.ndarray) -> Added:
        """`lamp`'s light at `spot`: the look of its nearest lit twin in the same space, else its model's; the
        lamp's own emittance light goes first."""
        twins = giver.lit.get(lamp.space, []) if lamp.space[1] else []
        light, emittance = min(twins, key=lambda t: np.linalg.norm(t[0].pos - lamp.pos))[1] if twins else giver.look
        return Added(lamp.ref['FormID'], light, lamp.ref.get('XEMI.Emittance') or emittance,
                     tuple(float(v) for v in spot), giver.radius)
