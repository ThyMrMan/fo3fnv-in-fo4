"""The masters' weapons a plugin uses as their builds made them.

A mod handing out or placing the game's weapons needs their FormIDs, and little else: making one again builds its
mesh, its parts and its clips, and every record of it is then dropped as the master's (master_overrides). A weapon
that names no record the plugin holds or changes (held_keys.Holds), itself among them, and that the plugin brings no
file of (its mesh, a texture, a clip) stays the master's, as in FO3/FNV, where a mod changes only what it holds.

See: docs/fork/fo4_build_speed.md#master-weapons
"""

import re

from fo4_import.base.master_overrides import of_type
from fo4_import.havok.gun_clips import VIEWS, clip_names, clip_stems
from fo4_import.havok.gun_layers import SCOPE_WOBBLE
from fo4_import.havok.melee_clips import spec_files
from fo4_import.nif.weapon import HOLD_ANIMS
from fo4_import.pipeline.build_inputs import MASTERS
from fo4_import.pipeline.export_index import asset_root
from fo4_import.spike.master_bases import brings_any
from fo4_import.spike.melee_anims import spec_of
from fo4_import.spike.weapon_routes import anim_type
from record_convert.base.plugin_reader import subrecords

#: An export field naming a record.
FORM_ID = re.compile('[0-9A-Fa-f]{8}')


def named(rec: dict) -> set:
    """The FormIDs export record `rec` names, its own among them."""
    return {int(value, 16) for value in rec.values() if FORM_ID.fullmatch(value)}


def clip_files(rec: dict, meshes) -> list:
    """The files FNV WEAP `rec`'s hold and clips are made from, as paths under `meshes`, the plugin's layered meshes
    folder (whether it has a sighted clip decides which is read)."""
    gun, spec, hold = clip_names(rec), spec_of(rec), HOLD_ANIMS.get(anim_type(rec))
    out = [f'{VIEWS[1].fnv}\\{hold}'] if hold else []
    if gun:
        out += [SCOPE_WOBBLE] + [f'{view.fnv}\\{name}' for view in VIEWS for name in (
            'skeleton.nif', *(f'{stem}.kf' for stem in clip_stems(meshes / view.fnv, *gun, view.perspective)))]
    return out + (spec_files(spec) if spec else [])


class MasterWeapons:
    """The weapons a build takes from its built masters, their records read when one is first asked for."""

    def __init__(self, builder, site: str, worn: dict):
        """`site`: weapons' ledger site; `worn` {FNV WEAP: its worn model}."""
        self.builder, self.site, self.worn, self.records = builder, site, worn, None

    def subs(self, fnv: int, rec: dict) -> 'list | None':
        """The subrecords of the FO4 weapon the masters made of FNV WEAP `rec` (FormID `fnv`), which this build leaves
        as it is; None for one it makes: no master's, one the plugin holds or edits, or one it brings a file of."""
        builder = self.builder
        fid = builder.writer.from_master(self.site, fnv)
        if fid is None or not builder.writer.holds.ids.isdisjoint(named(rec)):
            return None
        models = [model for model in (rec.get('Model.MODL'), self.worn.get(fnv)) if model]
        if brings_any(builder.export_dir, clip_files(rec, asset_root(builder.export_dir, 'meshes')), models):
            return None
        if self.records is None:
            self.records = of_type(builder.built, b'WEAP', builder.masters)
        body = self.records[fid][1]
        MASTERS.record(fid, b'WEAP', body)
        return list(subrecords(body))
