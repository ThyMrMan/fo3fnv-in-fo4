"""The converted and fitted meshes FNV's armor and weapons show, made from the export and the caches alone.

Equipment writes what this gives it, in the build's order; before it, a pool of workers (pipeline.work_pool) runs
prepare() for every armor and weapon the plugin holds whose meshes no cache keeps. So nothing here names a FormID,
counts anything or writes into the build's data folder.

See: docs/fork/fo4_build_speed.md#items-pool
"""

from pathlib import Path

from fo4_import.base.source_fault import SourceFault
from fo4_import.nif import ground_model, hair_mesh, headgear, outfit
from fo4_import.pipeline.export_index import export_file
from fo4_import.pipeline.mesh_cache import MeshFiles, files_of
from fo4_import.pipeline.player_body import BodyFiles
from fo4_import.pipeline.work_cache import cached, versioned
from fo4_import.spike.statics import ground_files

SEXES = ('male', 'female')
#: FNV biped flag of the upper body (an outfit).
UPPER_BODY = 0x4
#: FNV accessory biped bit -> FO4 slot. See: docs/fork/fo4_replacements.md#armor-rules
ACCESSORY_SLOTS = {0x100: 50, 0x8000: 50, 0x8: 51, 0x10: 51, 0x80: 54, 0x40: 55, 0x20000: 56, 0x40000: 57,
                   0x80000: 58, 0x20: 58, 0x1000: 59, 0x2000: 59}
#: The biped bit (PipBoy) an armor with none counts as covering. See: docs/fork/fo4_replacements.md#slotless-armor
SLOTLESS = 0x40
#: FNV biped bits of face jewelry (nose ring, earrings: ItemMeshes.headgear) and of the neck (necklace, choker).
FACE, NECK = 0x1000 | 0x2000, 0x100 | 0x8000
#: FNV Body AddOn bits: a piece in them alone is headgear when its mesh is on the head alone (headgear.head_only).
ADDONS = 0x20000 | 0x40000 | 0x80000
#: A worn mesh's file name suffix for an outfit with its own hands (headgear.whole_person).
WHOLE = '_whole'
#: prepare()'s jobs: armor's record; outfit's (model, sex[, own hands]); weapon's (model, pose); fist's (worn, own, pose).
ARMOR, OUTFIT, WEAPON, FIST = 'armor', 'outfit', 'weapon', 'fist'


def accessory_slots(flags: int) -> 'tuple | None':
    """FO4 slots of FNV biped `flags` all in ACCESSORY_SLOTS, sorted; else None."""
    if not flags or flags & ~sum(ACCESSORY_SLOTS):
        return None
    return tuple(sorted({slot for bit, slot in ACCESSORY_SLOTS.items() if flags & bit}))


def neck_slots(flags: int) -> 'tuple | None':
    """FO4 slots of FNV `flags` worn on the body as an accessory, or None."""
    if flags & FACE:
        return None
    return accessory_slots(flags) or (headgear.slots(flags) if flags & NECK else None)


def biped_flags(rec: dict) -> int:
    """FNV ARMO `rec`'s biped flags, SLOTLESS for none."""
    return int(rec.get('BMDT.BipedFlags', 0)) or SLOTLESS


def _model_of(rec: dict, sex: str) -> 'str | None':
    """The worn model armor `rec` lists for `sex`."""
    return rec.get(f'{sex.title()}.BipedModel.MODL')


def model_sexes(rec: dict) -> dict:
    """{sex: whose worn model and textures of armor `rec` it wears: its own first}.
    See: docs/fork/fo4_replacements.md#one-sex-armor
    """
    return {sex: next((s for s in (sex, *SEXES) if _model_of(rec, s)), sex) for sex in SEXES}


def worn_models(rec: dict) -> dict:
    """{sex: the FNV model it wears of armor `rec` (model_sexes), or None}."""
    return {sex: _model_of(rec, whose) for sex, whose in model_sexes(rec).items()}


def runner(export_dir, files: 'BodyFiles | None' = None, hung: frozenset = frozenset()) -> 'callable':
    """A worker's prepare() over ItemMeshes' arguments, its converted statics dropped after each job (work_pool)."""
    meshes = ItemMeshes(export_dir, files, hung)

    def run(job: tuple) -> None:
        """Prepare one job."""
        meshes.prepare(job)
        meshes.statics.clear()
    return run


class ItemMeshes:
    """One build's (or worker's) item meshes, FO4's head and body fits made once."""

    def __init__(self, export_dir, files: 'BodyFiles | None' = None, hung: frozenset = frozenset()):
        """Meshes of `export_dir`, on the body of `files`; `hung`: equipment.unfitted."""
        self.export_dir, self.files, self.hung = export_dir, files or BodyFiles(), hung
        self.statics, self.frames, self.caps_of, self.fits, self.body_reads, self.bodies = {}, {}, {}, {}, {}, {}

    def path(self, model: str) -> Path:
        """FNV model `model`'s file in the export; SourceFault when no export layer holds it."""
        path = export_file(self.export_dir, 'meshes', model.replace('\\', '/').lower())
        if not path.is_file():
            raise SourceFault(path, 'missing model (in no export layer)')
        return path

    def static(self, model: str) -> MeshFiles:
        """FNV `model` converted as a static, read once."""
        if model not in self.statics:
            self.statics[model] = files_of(self.path(model), self.export_dir, None, False)
        return self.statics[model]

    def rigid(self, model: str) -> bool:
        """headgear.rigid() of FNV `model`, cached."""
        path = self.path(model)
        return cached('rigid', headgear.__name__, (path.read_bytes(),), lambda: headgear.rigid(path))

    def on_head(self, model: str, sex: str) -> tuple:
        """_on_head(), read once."""
        if (model, sex) not in self.frames:
            self.frames[model, sex] = self._on_head(model, sex)
        return self.frames[model, sex]

    def _on_head(self, model: str, sex: str) -> tuple:
        """(whether FNV headgear `model` is drawn on `sex`'s head: rigid, or skinned to its head bone; the matrix
        moving a skinned one, or one hung from the bone (_hangs), into the head's frame: headgear.head_frame,
        headgear.bone_frame)."""
        if self.rigid(model):
            return True, headgear.bone_frame(self.path(headgear.FNV_HEADS[sex])) if self._hangs(model) else None
        path, head = self.path(model), self.path(headgear.FNV_HEADS[sex])
        frame = cached('head_frame', headgear.__name__, (path.read_bytes(), head.read_bytes()),
                       lambda: headgear.head_frame(path, head))
        return frame is not None, frame

    def _hangs(self, model: str) -> bool:
        """Whether FNV hangs rigid headgear `model` from the head bone.
        See: docs/fork/fo4_spikes.md#hung-headgear
        """
        shapes = str(Path(model.replace('\\', '/').lower()).with_suffix('.egm'))
        return model.lower() in self.hung and not export_file(self.export_dir, 'meshes', shapes).is_file()

    def caps(self, model: str) -> frozenset:
        """Names of FNV worn `model`'s shapes shown only once a limb is cut."""
        if model not in self.caps_of:
            path = self.path(model)
            self.caps_of[model] = cached('worn_caps', ground_model.__name__, (path.read_bytes(),),
                                         lambda: ground_model.not_worn(path, skin=False))
        return self.caps_of[model]

    def fit(self, sex: str, model: str = None) -> headgear.HeadFit:
        """headgear.head_fit() of `sex` (onto FNV head mesh `model`), made once."""
        if (sex, model) not in self.fits:
            self.fits[sex, model] = headgear.head_fit(self.export_dir, sex, model=model)
        return self.fits[sex, model]

    def body_fit(self, sex: str):
        """outfit.body_fit() of `sex`, made once."""
        if sex not in self.bodies:
            self.bodies[sex] = outfit.body_fit(self.export_dir, sex, self.files)
        return self.bodies[sex]

    def headgear(self, rec: dict) -> 'tuple | None':
        """(FO4 slots, whether the hair top is left out of them (_above_hair), {sex: FNV model}) of FNV headgear `rec`
        (or face jewelry alone: FACE, or a Body AddOn's on the head alone); None when it is not headgear drawn on
        every sex's head."""
        flags, models = biped_flags(rec), worn_models(rec)
        alone = not flags & ~FACE or not flags & ~ADDONS and self._head_only(models)
        slots = headgear.slots(flags) or (accessory_slots(flags) if alone else None)
        if not slots or not models[SEXES[0]] or not all([self.on_head(models[sex], sex)[0] for sex in SEXES]):
            return None
        above = self._above_hair(slots, models)
        return tuple(s for s in slots if s != headgear.HAIR_SLOT) if above else slots, above, models

    def _head_only(self, models: dict) -> bool:
        """Whether each of worn `models` is headgear.head_only()."""
        return all(model and headgear.head_only(self.path(model)) for model in models.values())

    def _above_hair(self, slots: tuple, models: dict) -> bool:
        """Whether a hat in `slots` hiding the hair top sits on the hair on every sex (hair_mesh.sits_on_hair).
        See: docs/fork/fo4_spikes.md#hat-above-hair
        """
        if headgear.HAIR_SLOT not in slots or headgear.FACE_SLOT in slots:
            return False
        return all(self._sits_on_hair(models[sex], sex) for sex in SEXES)

    def _sits_on_hair(self, model: str, sex: str) -> bool:
        """hair_mesh.sits_on_hair() of FNV hat `model` placed on `sex`'s head."""
        field, field_key = hair_mesh.fallout4_hat_field()
        static, fit, frame, caps = self._placing(model, sex)
        return cached('sits_on_hair', hair_mesh.__name__, (*self._place_key(model, sex), field_key),
                      lambda: hair_mesh.sits_on_hair(headgear.placed(static, fit, frame, caps), field))

    def _placing(self, model: str, sex: str) -> tuple:
        """(converted NIF, head fit, head frame, caps) `model` is placed by."""
        return self.static(model).nif, self.fit(sex), self.on_head(model, sex)[1], self.caps(model)

    def _place_key(self, model: str, sex: str) -> tuple:
        """_placing() as work-cache inputs."""
        static, fit, frame, caps = self._placing(model, sex)
        return static, fit.digest, None if frame is None else frame.tobytes(), tuple(sorted(caps))

    def worn_head(self, model: str, sex: str, slots: tuple, read: bool = True) -> 'bytes | None':
        """headgear.worn() of `model`; `read` False: only kept (cached)."""
        static, fit, frame, caps = self._placing(model, sex)
        return cached('headgear_worn', headgear.__name__, (*self._place_key(model, sex), slots),
                      lambda: headgear.worn(static, fit, slots, frame, caps), read)

    def outfit(self, rec: dict) -> 'tuple | None':
        """(FO4 slots of an accessory or None (neck_slots), {sex: FNV model}) of FNV outfit `rec` (upper body, or
        accessories only; skinned); None when it is not one, or has no biped slot (FNV draws it nowhere)."""
        flags, models = biped_flags(rec), worn_models(rec)
        neck = neck_slots(flags)
        if not int(rec.get('BMDT.BipedFlags', 0)) or not (flags & UPPER_BODY or neck):
            return None
        if not models[SEXES[0]] or self.rigid(models[SEXES[0]]):
            return None
        return neck, models

    def for_child(self, rec: dict) -> bool:
        """Whether a child wears FNV armor `rec` on its own meshes: headgear, an accessory, or an outfit that leaves
        no torso bare.
        See: docs/fork/fo4_pipeline.md#child-bodies
        """
        if self.headgear(rec):
            return True
        neck, models = self.outfit(rec) or (None, {})
        if neck or not models:
            return bool(neck)
        path = self.path(models[SEXES[0]])
        return not cached('bares_torso', ground_model.__name__, (path.read_bytes(),),
                          lambda: ground_model.bares_torso(path))

    def worn_body(self, static: bytes, fnv_path: Path, sex: str, first: bool, own_hands: bool = False,
                  read: bool = True) -> 'bytes | None':
        """outfit.worn() of converted `static` (of FNV `fnv_path`) on `sex`'s body; `read` False: only kept."""
        if sex not in self.body_reads:
            self.body_reads[sex] = outfit.body_reads(self.export_dir, sex) + self.files.stamp(sex)
        return versioned(outfit.WORN_SITE, outfit.OUTFIT_VERSION,
                         outfit.worn_key(static, fnv_path, sex, first, self.body_reads[sex], own_hands),
                         lambda: outfit.worn(static, fnv_path, self.body_fit(sex), first, own_hands), read)

    def prepare(self, job: tuple) -> None:
        """Have every mesh `job` (kind, *its parts: ARMOR and the rest) needs kept."""
        {ARMOR: self._armor, OUTFIT: self._worn, WEAPON: self._weapon, FIST: self._fist}[job[0]](*job[1:])

    def _worn(self, model: str, sex: str, own_hands: bool = False) -> None:
        """Outfit `model` on `sex`'s body, in both views."""
        for first in (False, True):
            self.worn_body(self.static(model).nif, self.path(model), sex, first, own_hands, read=False)

    def _weapon(self, model: str, pose: 'dict | None') -> None:
        """Weapon `model`, converted in `pose`."""
        files_of(self.path(model), self.export_dir, pose, False)

    def _fist(self, worn: str, own: str, pose: dict) -> None:
        """A fist's addon `worn` on the body and its rigid part `own` ('' without)."""
        path = self.path(worn)
        self.worn_body(files_of(path, self.export_dir, None, False).nif, path, SEXES[0], False, read=False)
        if own:
            self._weapon(own, pose)

    def _armor(self, rec: dict) -> None:
        """What armor `rec` wears, then what it lies on the ground as (none when it keeps its template's models)."""
        head = self.headgear(rec)
        body = None if head else self.outfit(rec)
        for sex, model in {**head[2], headgear.CHILD: head[2][SEXES[0]]}.items() if head else ():
            self.worn_head(model, sex, head[0], read=False)
        for sex, model in (body[1] if body else {}).items():
            self._worn(model, sex, headgear.whole_person(biped_flags(rec)))
        if head or body or accessory_slots(biped_flags(rec)):
            self._lying(rec)

    def _lying(self, rec: dict) -> None:
        """Armor `rec`'s world model, else the ground model of its worn mesh."""
        world, worn = rec.get('Male.WorldModel.MODL'), worn_models(rec)[SEXES[0]]
        if world:
            files_of(self.path(world), self.export_dir)
        elif worn:
            ground_files(self.export_dir, worn, read=False)
