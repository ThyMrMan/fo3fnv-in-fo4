"""The picks gathered as one texture and mesh pack, which pipeline.overlay converts like any other.

See: docs/fork/fo4_model_compare.md#stage
"""

import hashlib
import shutil
from collections import Counter
from pathlib import Path

from fo4_import.app.compare.library import Library, slashed
from fo4_import.nif import height
from fo4_import.pipeline.texture_packs import NAMED

#: How many characters of a texture's name say whose it is.
TAG = 4


def own_name(texture: str, mod: str) -> str:
    """`texture`'s path as `mod`'s own: as long as it was, its first TAG characters a hash of the mod and the name
    before its last `_`, so that a normal map and the maps beside it stay beside each other."""
    folder, cut, name = texture.rpartition('/')
    stem = name[:-4].rpartition('_')[0] or name[:-4]
    size = min(TAG, len(stem))
    return f'{folder}{cut}{hashlib.sha1(f"{mod}|{folder}/{stem}".encode()).hexdigest()[:size]}{name[size:]}'


def found_in(layers: tuple, path: str) -> 'Path | None':
    """The first of `layers`' file at `path`, or None."""
    return next((layer / path for layer in layers if (layer / path).is_file()), None)


class Stage:
    """The pack being gathered in folder `out`: where each of its files came from, and counts."""

    def __init__(self, out: Path):
        """A pack in `out`, which must be empty or not there."""
        if out.is_dir() and any(out.iterdir()):
            raise ValueError(f'{out} is not empty')
        self.out, self.sources, self.counts = out, {}, Counter()

    def _put(self, path: str, source: Path) -> None:
        """Copy `source` to `path` once; another file already there is an error."""
        if self.sources.setdefault(path, source) != source:
            raise ValueError(f'{path} is both {source} and {self.sources[path]}')
        if not (self.out / path).is_file():
            (self.out / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, self.out / path)

    def _texture(self, texture: str, mod: str, layers: tuple, bases: tuple) -> str:
        """Stage `texture` from mod `layers` under its own_name(), its height map too, or from `bases` under its own
        path; the path the mesh should name."""
        source = found_in(layers, f'textures/{texture}')
        if not source:
            source = found_in(bases, f'textures/{texture}')
            if source:
                self._put(f'textures/{texture}', source)
            return texture
        name, beside = own_name(texture, mod), height.beside(texture)
        self._put(f'textures/{name}', source)
        if beside and (high := found_in(layers, f'textures/{beside}')):
            self._put(f'textures/{own_name(beside, mod)}', high)
        return name

    def add(self, model: str, version, bases: tuple) -> None:
        """Stage `version` (library.Version) as placed `model`; its mesh is the first of its layers' or is counted."""
        layers = tuple(layer for layer in version.layers if layer not in bases)
        mesh = found_in(version.layers, f'meshes/{version.model}')
        if not mesh:
            self.counts['picks left out: no mesh of their own'] += 1
            return

        def renamed(match) -> bytes:
            """The mesh's texture path with its file name as staged, as long as it was."""
            old = match[0].decode('ascii')
            new = self._texture(slashed(old).removeprefix('textures/'), version.folder, layers, bases)
            name = new.rpartition('/')[2]
            return (old[:-len(name)] + name).encode('ascii')

        target = self.out / 'meshes' / model
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(NAMED.sub(renamed, mesh.read_bytes()))
        self.counts['picks staged'] += 1


def stage(library: Library, picks: dict, out: Path) -> Counter:
    """Gather each of `picks` that is a mod's version, over the library's bases, into pack folder `out`; counts."""
    made = Stage(out)
    for model, name in sorted(picks.items()):
        version = next((v for v in library.versions(model) if v.name == name), None)
        if version is None:
            made.counts['picks left out: no such version'] += 1
        elif any(layer not in library.bases for layer in version.layers):
            made.add(model, version, library.bases)
        else:
            made.counts["picks that keep the game's or the base pack's"] += 1
    made.counts['textures staged'] = len(made.sources)
    return made.counts
