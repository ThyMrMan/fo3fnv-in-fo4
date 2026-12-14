"""Melee and unarmed weapons in the hold viewer: the record a build copies, FNV's mesh where it shows one, the FO4 clips
the game plays, and FNV's own grip to compare with.

See: docs/fork/fo4_gun_hold_viewer.md#melee
"""

import collections
import functools
import math
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from fo4_import.base.install import use_source
from fo4_import.base.source import source_plugin
from fo4_import.havok.gun_clips import HAND, WEAPON
from fo4_import.havok.human_clip import BONES
from fo4_import.nif import outfit
from fo4_import.nif.weapon import FIST, TURN, held_pose, hold_world, mesh_pose
from fo4_import.pipeline.elric_cache import mesh_bytes, write_new
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import replacements
from fo4_import.spike.fists import Fists
from fo4_import.spike.gun_choice import OBTS_DEFAULT, includes, weapon_model
from fo4_import.spike.statics import write_assets
from fo4_import.spike.weapon_routes import WeaponRoutes, anim_type, attack_gear
from record_convert.base.plugin_reader import first_sub, subrecords, walk, zstr

#: FNV WEAP animation types -> the viewer's class of the weapon.
CLASSES = {0: 'h2h', 1: '1hm', 2: '2hm'}
#: The clip a melee weapon is first shown in, and the one its grip is compared in.
READY = 'idle'
#: FNV's hand bones a grip is read from, and FO4's.
FNV_GRIP = ('Bip01 R Hand', 'Bip01 R Finger2')
GRIP = HAND, BONES[FNV_GRIP[1]]
#: A weapon rolled this many degrees from FNV's grip is turned, if its surface then lies this far (units) off itself.
ROLLED, UNLIKE = 30.0, 0.5
#: FO4's fist graph, and the clip it takes the hand from in every other.
FIST_GRAPH, FIST_BLEND = 'powerfistwrappingbehavior.hkx', 'powerfistrighthandblend'
#: Warning kind: the weapon turned about its length from FNV's grip.
TURNED = 'roll'
#: How many points of a mesh are compared with its turned self.
SAMPLES = 1500


# ---------------------------------------------------------------------------
# Weapons
# ---------------------------------------------------------------------------

def weapons(export: Path, names: list) -> list:
    """[(WEAP record, its Replacement)] of `export`'s melee and unarmed weapons a build copies a FO4 one for; those in
    `names` when it is given. Non-playable ones count: companions carry them."""
    records = export_records(export, 'WEAP')
    routes, out = WeaponRoutes(replacements.load(), records, collections.Counter()), []
    for rec in records:
        wanted = anim_type(rec) in CLASSES and not attack_gear(rec)
        if wanted and (not names or rec.get('EditorID') in names):
            entry = routes.entry(rec)
            if entry is not None and entry.base:
                out.append((rec, entry))
    return out


class Armory:
    """What every melee trial of a Workshop shares: Fallout4.esm's weapons and FNV's grips."""

    def __init__(self, fo4: bytes, choices, export: Path, out: Path):
        """`fo4`: Fallout4.esm; `choices`: its parts (GunChoices); meshes go under `out`."""
        self.choices, self.export, self.out, self.grips = choices, export, out, {}
        self.vanilla = {}
        use_source(source_plugin(export))
        self.fists = Fists(export, out, self.worn)
        for rec, _ in walk(fo4, b'WEAP'):
            self.vanilla[zstr(first_sub(rec.body, b'EDID'))] = list(subrecords(rec.body))

    def fields(self, rec: dict, entry) -> 'tuple | None':
        """(Trial's fields up to its template's models, its grip, the keywords it carries) of melee `rec` on `entry`
        (weapons()), its mesh converted; None without its template."""
        subs = self.vanilla.get(entry.edid)
        if subs is None:
            return None
        parts = next((includes(b) for s, b in subs if s == b'OBTS' and b[OBTS_DEFAULT]), ())
        kind, mesh = anim_type(rec), self.mesh(rec) if entry.mode == 'fnv' else ''
        own = bool(mesh)
        models = [weapon_model(subs), *(self.choices.model(fid) for fid in parts)]
        _, carried = self.choices.clip_keywords(subs, () if own else tuple(parts))
        fields = rec['EditorID'], CLASSES[kind], entry.edid, mesh, [m for m in dict.fromkeys(models) if m]
        return fields, list(self.grip(kind)) if own and kind != FIST else [], set(carried)

    @functools.cached_property
    def body(self):
        """The male body's fit (outfit.body_fit)."""
        return outfit.body_fit(self.export, 'male')

    def worn(self, static: bytes, path: Path) -> bytes:
        """outfit.worn() of converted `static` (of FNV `path`) on `body`."""
        return outfit.worn(static, path, self.body)

    def mesh(self, rec: dict) -> str:
        """FNV weapon `rec`'s mesh converted as a build does, its textures beside it; its path under Meshes, '' for a
        weapon without one of its own."""
        kind = anim_type(rec)
        if kind == FIST:
            parts = self.fists.parts(int(rec['FormID'], 16), rec)
            made = parts and self.fists.make(*parts)
        else:
            pose = mesh_pose(held_pose(self.export, kind), rec)
            made = write_assets(self.export, rec['Model.MODL'], self.out, pose, animated=False, suffix='_weapon')
        if not made:
            return ''
        path = made[0]
        file = self.out / 'Meshes' / path.replace('\\', '/')
        write_new(file, mesh_bytes(file))
        return path

    def grip(self, kind: int) -> tuple:
        """grip_of() FNV's hold animation for weapons of `kind`, as the converted mesh is turned."""
        if kind not in self.grips:
            world, skeleton = hold_world(self.export, kind)
            degrees, along = grip_of(world, skeleton.index, *FNV_GRIP)
            turned = TURN in mesh_pose({}, {'DNAM.FalloutAnimType': kind})
            self.grips[kind] = (180.0 - degrees if turned else degrees), along
        return self.grips[kind]


# ---------------------------------------------------------------------------
# The grip
# ---------------------------------------------------------------------------

def grip_of(world, index: dict, hand: str = GRIP[0], finger: str = GRIP[1]) -> tuple:
    """(degrees about the weapon `hand` points `finger`, its place along it)."""
    inverse = np.linalg.inv(world[index[WEAPON]])
    wrist, knuckle = ((np.append(world[index[b]][3, :3], 1.0) @ inverse)[:3] for b in (hand, finger))
    return math.degrees(math.atan2(knuckle[2] - wrist[2], knuckle[0] - wrist[0])), float(knuckle[1])


def rolled(grip: tuple, fnv: tuple) -> float:
    """The degrees (0 to 180) about the weapon's length between two grips."""
    return abs((grip[0] - fnv[0] + 180.0) % 360.0 - 180.0)


def unlike(points: np.ndarray, degrees: float) -> float:
    """How far (the mean, in units) a mesh's `points` lie from it turned `degrees` about its length."""
    if not len(points):
        return 0.0
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    x, y, z = points[::max(1, len(points) // SAMPLES)].T
    return float(cKDTree(points).query(np.stack([c * x + s * z, y, c * z - s * x], axis=1))[0].mean())


def roll_warning(grip: tuple, fnv: tuple, points: np.ndarray) -> list:
    """The warning (measure.warnings' form) when a mesh shows its roll."""
    turn = rolled(grip, fnv)
    off = unlike(points, turn) if turn > ROLLED else 0.0
    text = f'turned {turn:.0f} degrees from FNV\'s grip, {off:.1f} units off itself so turned'
    return [(TURNED, off, text)] if off > UNLIKE else []
