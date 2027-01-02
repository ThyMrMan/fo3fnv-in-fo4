"""Every placed object of an export and the versions of it at hand: the game's, each base pack's, each replacer mod's
over the bases, and each object a mod's swap list puts in its place.

See: docs/fork/fo4_model_compare.md#versions
"""

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from fo3fnv_export.plugin_reader import get_string, get_subrecord, read_file
from fo4_import.pipeline.export_index import asset_root, export_records
from fo4_import.pipeline.texture_packs import KINDS, NAMED

#: The record types whose placed models are objects to compare.
TYPES = ('STAT', 'MSTT', 'FURN', 'CONT', 'DOOR', 'ACTI', 'TERM', 'TACT', 'LIGH', 'MISC', 'ALCH', 'BOOK', 'NOTE', 'KEYM',
         'AMMO', 'INGR', 'CHIP', 'CMNY', 'IMOD', 'WEAP', 'SCOL')
#: The name of the game's own version.
ORIGINAL = 'Original'
#: A swap list's folder, and the head of its sections that swap one base object for others.
SWAP_DIR, SWAP_FORMS = 'baseobjectswapper', '[forms'
#: Reflection maps and their masks, which many objects share.
REFLECTIONS = ('_e.dds', '_em.dds', '_m.dds')


# ---------------------------------------------------------------------------
# What the library holds
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Version:
    """One version of an object: its `name`, the asset folders searched before the export (`layers`), the `model`
    (under meshes/) drawn, and the trial `folder` name its layers share."""
    name: str
    layers: tuple
    model: str
    folder: str


@dataclass(frozen=True)
class Root:
    """A folder of a mod that holds assets: its `name`, the `layers` it is searched with, the `files` of its own."""
    name: str
    layers: tuple
    files: frozenset


# ---------------------------------------------------------------------------
# The export's objects
# ---------------------------------------------------------------------------

def slashed(path: str) -> str:
    """A model path as the library holds it: lowercase, '/', under meshes/."""
    return re.sub(r'[\\/]+', '/', path.lower()).lstrip('/').removeprefix('meshes/')


def models(export: Path) -> dict:
    """{FormID and lowercase EditorID: model} of `export`'s TYPES records."""
    found = {}
    for rec in (rec for sig in TYPES for rec in export_records(export, sig)):
        path = rec.get('Model.MODL') or ''
        if path.lower().endswith('.nif'):
            found.update({name: slashed(path) for name in (rec['FormID'].upper(), rec.get('EditorID', '').lower()) if name})
    return found


def placed(export: Path) -> Counter:
    """{base FormID: how many references `export` itself places}."""
    with open(Path(export) / 'REFR.txt', encoding='utf-8', errors='replace') as lines:
        return Counter(line[5:].strip().upper() for line in lines if line.startswith('NAME='))


def objects(export: Path, kept: Path) -> dict:
    """{model: {'placed': references, 'textures': [paths under textures/]}} of every placed model, read once and kept
    in file `kept`."""
    if kept.is_file():
        return json.loads(kept.read_text(encoding='utf-8'))
    named, found = models(export), {}
    for form, count in placed(export).items():
        if form in named:
            found.setdefault(named[form], {'placed': 0})['placed'] += count
    for model, entry in found.items():
        path = asset_root(export, 'meshes', model)
        entry['textures'] = named_textures(path) if path.is_file() else []
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps(found), encoding='utf-8')
    return found


def named_textures(mesh) -> list:
    """The textures (under textures/) the FNV mesh names, but REFLECTIONS."""
    named = {slashed(n.decode('ascii')).removeprefix('textures/') for n in NAMED.findall(mesh.read_bytes())}
    return sorted(n for n in named if not n.endswith(REFLECTIONS))


# ---------------------------------------------------------------------------
# The mods
# ---------------------------------------------------------------------------

def asset_roots(folder: Path) -> list:
    """The folders in `folder`, itself too, that hold meshes or textures."""
    found = {p.parent for p in Path(folder).rglob('*') if p.name.lower() in KINDS and p.is_dir()}
    return sorted(p for p in found if not any(part.lower() in KINDS for part in p.relative_to(folder).parts))


def root_files(root: Path) -> frozenset:
    """The meshes and textures under `root`, lowercase, '/'-separated."""
    return frozenset(p.relative_to(root).as_posix().lower() for kind, suffix in KINDS.items()
                     for p in (root / kind).rglob('*') if p.name.lower().endswith(suffix))


def opened(folder: Path, bases: tuple) -> list:
    """Mod `folder`'s Roots, each before the mod's others, then the `bases`."""
    roots = asset_roots(folder)
    return [Root(folder.name if len(roots) == 1 else f'{folder.name}: {root.relative_to(folder).as_posix()}',
                 (root, *(r for r in roots if r != root), *bases), root_files(root)) for root in roots]


def plugin_models(plugin: Path) -> dict:
    """{lowercase EditorID: model} of the records `plugin` holds."""
    found = {}
    for rec in read_file(str(plugin))[1]:
        path, name = get_string(get_subrecord(rec, 'MODL')), get_string(get_subrecord(rec, 'EDID'))
        if name and path.lower().endswith('.nif'):
            found[name.lower()] = slashed(path)
    return found


def swaps(text: str) -> list:
    """[(base object, [what takes its place])] of a Base Object Swapper list's [Forms] sections, as it names them."""
    found, forms = [], False
    for line in (raw.split(';')[0].strip() for raw in text.splitlines()):
        if line.startswith('['):
            forms = line.lower().startswith(SWAP_FORMS)
        elif forms and '|' in line:
            bases, others = (part.split(',') for part in line.split('|')[:2])
            found += [(base.strip(), [o.strip() for o in others]) for base in bases]
    return found


def form_name(name: str) -> str:
    """A swap list's `name` as models() has it: eight digits or an EditorID."""
    number = re.fullmatch(r'0x([0-9a-f]+)(?:~falloutnv\.esm)?', name.strip(), re.IGNORECASE)
    return f'{int(number[1], 16) & 0xFFFFFF:08X}' if number else name.lower()


# ---------------------------------------------------------------------------
# The library
# ---------------------------------------------------------------------------

class Library:
    """The objects of one export some version of which is at hand, and their versions."""

    def __init__(self, export: Path, out: Path, mods: Path, bases: tuple):
        """`mods` holds a folder per mod; `bases` are packs every mod lies over, the winning one first. The export's
        object list is kept in `out`."""
        self.bases = tuple(Path(b) for b in bases)
        folders = sorted(p for p in Path(mods).iterdir() if p.is_dir()) if Path(mods).is_dir() else []
        self.objects = objects(export, Path(out) / 'objects.json')
        self.roots = [root for folder in folders for root in opened(folder, self.bases)]
        self.holders = defaultdict(list)
        for root in self.roots:
            for path in root.files:
                self.holders[path].append(root)
        self.swapped = self._swapped(export, folders)

    def _swapped(self, export: Path, folders: list) -> dict:
        """{model: [(mod Root, name, model in its place)]} of every swap list in `folders`."""
        lists = [(folder, path) for folder in folders for path in folder.rglob('*.ini')
                 if path.parent.name.lower() == SWAP_DIR]
        if not lists:
            return {}
        known, found = models(export), defaultdict(list)
        for plugin in (p for folder in folders for p in folder.rglob('*.es[pm]')):
            known.update(plugin_models(plugin))
        for folder, path in lists:
            root = next((r for r in self.roots if r.layers[0].is_relative_to(folder)), None)
            for base, others in swaps(path.read_text(encoding='utf-8', errors='replace')) if root else ():
                mine = known.get(form_name(base))
                found[mine] += [(root, o, known[form_name(o)]) for o in others
                                if known.get(form_name(o)) not in (None, mine)]
        return found

    def versions(self, model: str) -> list:
        """The Versions of `model`: the game's, with the bases when they change it, then each mod's."""
        paths = [f'meshes/{model}', *(f'textures/{t}' for t in self.objects[model]['textures'])]
        found = [Version(ORIGINAL, (), model, ORIGINAL)]
        if any((base / path).is_file() for base in self.bases for path in paths):
            found.append(Version(self.bases[0].name, self.bases, model, 'Base'))
        roots = dict.fromkeys(root for path in paths for root in self.holders.get(path, ()))
        found += [Version(r.name, r.layers, model, r.name) for r in roots]
        return found + [Version(f'{r.name}: {name}', r.layers, other, r.name)
                        for r, name, other in dict.fromkeys(self.swapped.get(model, ()))]

    def changed(self) -> list:
        """The models a mod has a version of, the most placed first."""
        having = {m for m in self.objects if self.swapped.get(m) or f'meshes/{m}' in self.holders
                  or any(f'textures/{t}' in self.holders for t in self.objects[m]['textures'])}
        return sorted(having, key=lambda m: (-self.objects[m]['placed'], m))
