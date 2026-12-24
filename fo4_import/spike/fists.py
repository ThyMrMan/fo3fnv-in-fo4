"""FNV's fist weapons on their own meshes (nif.fist): which addon each wears, and its mesh made once.

See: docs/fork/fo4_spikes.md#spike-4-fists
"""

import hashlib
import struct
from functools import cached_property
from pathlib import Path

from fo4_import.base.install import game_archives, source_walk
from fo4_import.base.source_fault import SourceFault
from fo4_import.nif import fist, ground_model, weapon
from fo4_import.nif.convert_static import NifFormat
from fo4_import.nif.outfit import fnv_nif
from fo4_import.pipeline.export_index import export_file
from fo4_import.pipeline.mesh_cache import cached_files
from fo4_import.pipeline.work_cache import standing
from fo4_import.spike.statics import stage_files, write_files
from record_convert.base.plugin_reader import first_sub, subrecords, zstr

#: ARMA BMDT biped flag: the right hand.
RIGHT_HAND = 0x10


def worn_models() -> dict:
    """{FNV WEAP FormID: the model of the right-hand addon its biped model list (BIPL) shows}, of the source stack."""
    lists, hands = {}, {}
    for rec, _ in source_walk(b'FLST', b'ARMA'):
        if rec.sig == b'FLST':
            lists[rec.form_id] = [struct.unpack('<I', b)[0] for s, b in subrecords(rec.body) if s == b'LNAM']
            continue
        model, flags = first_sub(rec.body, b'MODL'), first_sub(rec.body, b'BMDT')
        if model and flags and struct.unpack_from('<I', flags)[0] & RIGHT_HAND:
            hands[rec.form_id] = zstr(model)
    out = {}
    for rec, _ in source_walk(b'WEAP'):
        worn = first_sub(rec.body, b'BIPL')
        model = next((hands[a] for a in lists.get(struct.unpack('<I', worn)[0], ()) if a in hands), None) if worn else None
        if model:
            out[rec.form_id] = model
    return out


class Fists:
    """A build's fist meshes."""

    def __init__(self, export_dir: Path, data_dir: Path, worn):
        """`worn`(converted static bytes, FNV path): outfit.worn() of it on the male body."""
        self.export_dir, self.data_dir, self.worn = export_dir, data_dir, worn

    @cached_property
    def models(self) -> dict:
        """worn_models(), read when the first fist is made."""
        return worn_models()

    @cached_property
    def frames(self) -> dict:
        """FO4's fist (fist.grip_frames)."""
        return fist.grip_frames(lambda path: game_archives().read(path.lower()))

    @cached_property
    def turn(self):
        """FNV's hand to FO4's (fist.hand_turn)."""
        return fist.hand_turn(self.export_dir, self.frames)

    @cached_property
    def template(self):
        """The collision object whose body settings a fist's takes."""
        return ground_model.body_template(self._path(str(ground_model.BODY_TEMPLATE)))

    @cached_property
    def hold(self) -> str:
        """A SHA-1 of what a fist is posed by: `frames`, `turn` and `template`'s file."""
        body = self._path(str(ground_model.BODY_TEMPLATE)).read_bytes()
        placed = b''.join(name.encode() + frame.tobytes() for name, frame in sorted(self.frames.items()))
        return hashlib.sha1(placed + self.turn.tobytes() + body).hexdigest()

    @cached_property
    def pose(self) -> dict:
        """FNV's fist hold (weapon.held_pose)."""
        return weapon.held_pose(self.export_dir, weapon.FIST)

    def _path(self, model: str) -> Path:
        """FNV `model`'s file; SourceFault when no export layer holds it."""
        path = export_file(self.export_dir, 'meshes', model.replace('\\', '/').lower())
        if not path.is_file():
            raise SourceFault(path, 'missing model (in no export layer)')
        return path

    def parts(self, fnv: int, rec: dict) -> 'tuple | None':
        """(addon model, rigid model or '') of FNV fist weapon `rec` (FormID `fnv`): its own model is a rigid part
        unless skinned (the addon again, or its left hand); None for one showing no addon."""
        worn, own = self.models.get(fnv), rec.get('Model.MODL', '').replace('\\\\', '\\')
        if worn is None:
            return None
        return worn, own if own and not skinned(self._path(own)) else ''

    def make(self, worn: str, own: str) -> 'tuple | None':
        """(FO4 model path, OBND) of the fist mesh of parts() `worn` and `own`, written as `<own or worn>_fist.nif`
        with its materials; None when nothing of it is left."""
        path = self._path(worn)
        files = cached_files(path, self.export_dir, None, False)
        part = cached_files(self._path(own), self.export_dir, self.pose, False) if own else None
        worn_nif, part_nif = self.worn(files.nif, path), part and part.nif
        made = standing('fist_mesh', fist.__name__, (worn_nif, part_nif, self.hold),
                        lambda: fist.fist(worn_nif, part_nif, self.frames, self.turn, self.template))
        if made is None:
            return None
        if part:
            stage_files(self.export_dir, part, self.data_dir)
        rel = (own or worn).replace('/', '\\').lower()[:-len('.nif')] + '_fist.nif'
        return write_files(self.export_dir, files._replace(nif=made[0], bounds=made[1]), rel, self.data_dir)


def skinned(path: Path) -> bool:
    """Whether the FNV mesh at `path` has a skinned shape."""
    return any(isinstance(b, NifFormat.NiTriBasedGeom) and b.skin_instance for b in fnv_nif(path).tree())
