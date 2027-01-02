"""A replacer's clothes and headgear, fitted as a build fits the game's own (ItemMeshes), at every worn path the built
plugin ships of the same model.

See: docs/fork/fo4_plugin_layout.md#worn-replacers
"""

import re
from pathlib import Path
from typing import NamedTuple

from fo4_import.base.source_fault import without_fault
from fo4_import.nif.convert_static import PREFIX
from fo4_import.nif.headgear import CHILD
from fo4_import.pipeline import player_body
from fo4_import.pipeline.build_steps import stamp_flag
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.export_index import export_file
from fo4_import.spike.item_meshes import SEXES, WHOLE, ItemMeshes
from fo4_import.spike.statics import stage_files

#: What follows a model's name in its worn headgear (its FO4 slots), and in its first person outfit.
HEAD = re.compile(rf'_worn((?:_\d+)+)(?:_({SEXES[1]}|{CHILD}))?\.nif$')
BODY = re.compile(rf'({WHOLE})?(?:_({SEXES[1]}))?(_1stperson)\.nif$')


class Piece(NamedTuple):
    """One worn mesh a build ships of a model: its `name` under meshes/, `sex`, FO4 `slots` (none: an outfit), and an
    outfit's view (`first` person) and whether it has its `own_hands`."""
    name: str
    sex: str
    slots: tuple = ()
    first: bool = False
    own_hands: bool = False


def worn_pieces(ships: set) -> dict:
    """{FNV mesh path (under meshes/): its Pieces} among shipped paths `ships`."""
    out, root = {}, f'meshes/{PREFIX}/'
    for path in sorted(p for p in ships if p.startswith(root)):
        name, head, body = path[len('meshes/'):], HEAD.search(path), BODY.search(path)
        if head:
            made = [Piece(name, head[2] or SEXES[0], tuple(map(int, head[1].split('_')[1:])))]
        elif body:
            sex, own = body[2] or SEXES[0], bool(body[1])
            made = [Piece(name, sex, (), True, own), Piece(name.replace(body[3], ''), sex, (), False, own)]
        else:
            continue
        out.setdefault(f'{path[len(root):(head or body).start()]}.nif', []).extend(made)
    return out


def refused(meshes: ItemMeshes, rel: str, worn: list) -> str:
    """Why model `rel` cannot be fitted as its `worn` Pieces; '' when it can."""
    rigid, head = meshes.rigid(rel), [p for p in worn if p.slots]
    if rigid and len(head) < len(worn):
        return 'an outfit with no bones'
    if rigid and not export_file(meshes.export_dir, 'meshes', f'{rel[:-len(".nif")]}.egm').is_file():
        return 'headgear with neither bones nor head shapes (.egm)'
    return '' if all(meshes.on_head(rel, p.sex)[0] for p in head) else 'headgear not on the head'


def fitter(export_dir: Path, plugin: Path) -> ItemMeshes:
    """ItemMeshes of `export_dir` on the women's body built `plugin` was fitted to (its stamp's app settings)."""
    settings = stamp_flag(plugin, '--mod-sources')
    for line in player_body.choose(export_dir, Path(settings[0]) if settings else None):
        print(line)
    return ItemMeshes(export_dir, player_body.files())


def split(meshes: ItemMeshes, worn: dict) -> tuple:
    """({model: its Pieces} of `worn` that can be fitted, {the models that cannot}, each printed)."""
    why = {rel: without_fault(refused, meshes, rel, made) for rel, made in worn.items()}
    left = {rel for rel, reason in why.items() if reason != ''}
    for rel in sorted(left):
        print(f'left out, {why[rel] or "a fault in its mesh"}: meshes/{rel}')
    return {rel: made for rel, made in worn.items() if rel not in left}, left


def write_worn(meshes: ItemMeshes, data_dir: Path, rel: str, worn: list) -> int:
    """Write model `rel`'s `worn` Pieces and their materials and textures under `data_dir`; how many Pieces."""
    static, path = meshes.static(rel), meshes.path(rel)
    made = {p.name: meshes.worn_head(rel, p.sex, p.slots) if p.slots else
            meshes.worn_body(static.nif, path, p.sex, p.first, p.own_hands) for p in worn}
    for name, data in made.items():
        write_new(data_dir / 'Meshes' / name, data)
    stage_files(meshes.export_dir, static, data_dir)
    return len(made)
