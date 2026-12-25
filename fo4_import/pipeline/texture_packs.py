"""The replacer folders an asset overlay reads (pipeline.overlay): a texture pack the user downloaded, its loose files
and its `.bsa` archives, and which of its textures show another picture than the game they are meant for.

See: docs/fork/fo4_plugin_layout.md#asset-overlays
"""

import functools
import os
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

from asset_convert.sources.bsa_extract import iter_bsa, read_bsa_directory
from fo4_import.base.source import GAME_PLUGINS
from fo4_import.pipeline.export_index import asset_chain, source_game

#: The asset folders an overlay converts, each with the file ending it reads there.
KINDS = {'textures': '.dds', 'meshes': '.nif'}
#: A texture path in a mesh's bytes.
NAMED = re.compile(rb'textures[\\/][\x20-\x7e]+?\.dds', re.IGNORECASE)
#: The square size pictures are shrunk to before they are compared.
SMALL = 32
#: Mean color difference (0 to 255, at SMALL) from which the two games' originals are different pictures.
DIFFERENT = 6.0
#: The most a pack texture may differ from the other game's original to be that picture, and as a share of ours.
SAME, NEARER = 3.0, 0.5
#: Each source game's other one, and its name.
OTHER = {'fnv': ('fo3', 'Fallout 3'), 'fo3': ('fnv', 'Fallout: New Vegas')}


# ---------------------------------------------------------------------------
# A pack's files
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Pack:
    """An opened replacer: its `layers`, folders searched first to last, and the `files` it holds that an overlay can
    read (lowercase, '/'-separated, from `textures/` or `meshes/`)."""
    layers: tuple
    files: frozenset

    def held(self, kind: str) -> set:
        """The paths under folder `kind` (KINDS), without it."""
        return {f[len(kind) + 1:] for f in self.files if f.startswith(kind + '/')}

    def file(self, rel: str) -> 'Path | None':
        """The first layer's file at `rel`, or None."""
        return next((p for p in (layer / rel for layer in self.layers) if p.is_file()), None)


def pack_root(folder: Path) -> Path:
    """The folder of `folder` its assets are in: itself, or its Data folder when it holds none of its own."""
    folder = Path(folder)
    if _asset_folders(folder) or archives(folder):
        return folder
    return next((p for p in folder.iterdir() if p.is_dir() and p.name.lower() == 'data'), folder)


def archives(root: Path) -> list:
    """The `.bsa` files in `root`, by name."""
    return sorted((p for p in root.iterdir() if p.suffix.lower() == '.bsa'), key=lambda p: p.name.lower())


def _asset_folders(root: Path) -> list:
    """The KINDS folders in `root`."""
    return [p for p in root.iterdir() if p.is_dir() and p.name.lower() in KINDS]


def problem(folder: Path) -> str:
    """Why `folder` cannot be used as a texture pack; '' when it can."""
    if not Path(folder).is_dir():
        return 'the folder is gone'
    root = pack_root(folder)
    return '' if _asset_folders(root) or archives(root) else 'it holds no "textures" folder and no .bsa archive'


def open_pack(folder: Path, into: Path, wanted: set) -> Pack:
    """Replacer `folder` opened: its loose files, and out of its archives (unpacked below `into`) only the `wanted`
    paths (as Pack.files) no loose file or later-named archive holds, then the textures its wanted meshes name.
    See: docs/fork/fo4_plugin_layout.md#pack-archives
    """
    root = pack_root(folder)
    loose = {f'{base.name.lower()}/{p.relative_to(base).as_posix().lower()}' for base in _asset_folders(root)
             for p in base.rglob('*') if p.name.lower().endswith(KINDS[base.name.lower()])}
    found = [(archive, into / archive.stem, entries(archive)) for archive in reversed(archives(root))]
    pack = Pack((root, *(target for _, target, _ in found)), frozenset(loose.union(*(held for *_, held in found))))
    have = set(loose)
    for named in (False, True) if found else ():
        names = _named_textures(pack, wanted) if named else wanted
        for archive, target, held in found:
            have |= unpack(archive, target, (names & held) - have)
    return pack


def entries(archive: Path) -> set:
    """The paths in `archive` an overlay can read (as Pack.files)."""
    with open(archive, 'rb') as handle:
        names = {path.lower().replace('\\', '/') for path, *_ in read_bsa_directory(handle)[2]}
    return {n for n in names if n.endswith(KINDS.get(n.split('/')[0], '\0')) and '..' not in n.split('/')}


def unpack(archive: Path, target: Path, wanted: set) -> set:
    """Write the `wanted` paths of `archive` below `target`, dated as the archive so an unchanged one stages the same
    textures again; the paths written."""
    when, written = archive.stat().st_mtime_ns, set()
    for path, data in iter_bsa(archive, {w.replace('/', '\\') for w in wanted}) if wanted else ():
        rel = path.lower().replace('\\', '/')
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        os.utime(out, ns=(when, when))
        written.add(rel)
    return written


def _named_textures(pack: Pack, wanted: set) -> set:
    """The textures (as Pack.files) `pack`'s `wanted` meshes name."""
    paths = [pack.file(rel) for rel in sorted(pack.files & wanted) if rel.startswith('meshes/')]
    return {name.decode('ascii').lower().replace('\\', '/') for path in paths if path
            for name in NAMED.findall(path.read_bytes())}


# ---------------------------------------------------------------------------
# The same picture in both games
# ---------------------------------------------------------------------------

def other_exports(export_root: Path, export_dir: Path) -> list:
    """The other game's exports with textures (`export_dir`'s is this one's)."""
    folders = (Path(export_root) / name for name in GAME_PLUGINS[OTHER[source_game(export_dir)][0]])
    return [folder for folder in folders if (folder / 'textures').is_dir()]


def other_pictures(pack: Pack, rels: set, export_dir: Path, others: list) -> list:
    """The texture paths of `rels` (under textures/) where `pack` holds the picture of the other game (its exports
    `others`), not the one `export_dir`'s game has there: the two originals differ (different) and the pack's is the
    other game's (follows). Sorted; a path only one game has is never one.
    See: docs/fork/fo4_plugin_layout.md#other-picture
    """
    out = []
    for rel in sorted(rels):
        ours, theirs = (next((p for p in (Path(f) / 'textures' / rel for f in folders) if p.is_file()), None)
                        for folders in (asset_chain(export_dir), others))
        if ours and theirs and different(ours, theirs) and follows(pack.file(f'textures/{rel}'), theirs, ours):
            out.append(rel)
    return out


def different(ours: Path, theirs: Path) -> bool:
    """Whether two games' originals of one path are different pictures: as they are, and in what their alpha shows
    (color under clear alpha differs in some the games share)."""
    if ours.read_bytes() == theirs.read_bytes() or _apart(shrunk(ours), shrunk(theirs)) < DIFFERENT:
        return False
    shown = np.mean([Image.open(p).convert('RGBA').resize((SMALL, SMALL), Image.BOX).getchannel('A') for p in (ours, theirs)])
    return _apart(shrunk(ours, True), shrunk(theirs, True)) * 255 >= DIFFERENT * shown


def follows(replacer: Path, theirs: Path, ours: Path) -> bool:
    """Whether `replacer`, straight or premultiplied, is made from `theirs`."""
    mine = shrunk(replacer)
    near, far = (min(_apart(mine, shrunk(original)), _apart(mine, shrunk(original, True))) for original in (theirs, ours))
    return near < min(SAME, far * NEARER)


def _apart(one: np.ndarray, other: np.ndarray) -> float:
    """The mean difference of two shrunk pictures."""
    return float(np.abs(one - other).mean())


@functools.lru_cache(maxsize=8)
def shrunk(path: Path, premultiplied: bool = False) -> np.ndarray:
    """Texture `path`'s color at SMALL, `premultiplied` by its alpha when asked."""
    image = Image.open(path).convert('RGBA')
    color, alpha = image.convert('RGB'), image.getchannel('A')
    if premultiplied:
        color = ImageChops.multiply(color, Image.merge('RGB', (alpha,) * 3))
    return np.asarray(color.resize((SMALL, SMALL), Image.BOX), np.float32)
