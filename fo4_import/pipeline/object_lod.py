"""Object LOD of a build's worldspaces: the input list the build wrote (spike.object_lod), the atlas (lod_atlas),
then LODGenx64 in FO4 mode, unattended and bounded (lod_gen.run_lodgen), writing
Meshes/Terrain/<world>/Objects/*.bto into the Data folder.

A worldspace without terrain LOD has no LODSettings file and is skipped.
Each run is kept under the work folder by a key over everything LODGen
reads, so a build that changes none of it copies the kept tiles back.

    py -3.14 -m fo4_import.pipeline.object_lod --export export/FalloutNV.esm --data <Data> [WORLD ...]

See: docs/fork/fo4_pipeline.md#object-lod
"""

import argparse
import collections
import contextlib
import hashlib
import io
import shutil
import struct
import sys
import threading
import time
from pathlib import Path

from asset_convert.lod.lod_gen import LODGEN_EXE, run_lodgen
from fo4_import.base.ba2 import Archives
from fo4_import.base.ba2_pack import staging_root
from fo4_import.nif import file as F
from fo4_import.nif.convert_static import MATTE, SLOT_SPECULAR, height_only
from fo4_import.pipeline import lod_atlas
from fo4_import.pipeline.code_tag import code_tag

#: Seconds LODGen may take for one worldspace before it is killed (a whole WastelandNV run takes far less).
TIMEOUT = 900
#: The reference rows' columns holding the LOD meshes of levels 4, 8, 16 and 32 (xEdit's FO4 row layout).
LOD_COLUMNS = slice(13, 17)
#: The input file's settings past the worldspace and paths, as xEdit writes them for FO4 (defaults).
SETTINGS = ('RemoveUnseenFaces=True', 'IgnoreWater=False', 'DontGenerateVertexColors=False',
            'DontGenerateTangents=False', 'DefaultAlphaThreshold=128', 'UseAlphaThreshold=False',
            'UseBacklightPower=False', f'AtlasTolerance={lod_atlas.UV_RANGE - 1.0:.1f}')
#: The specular flag of a lighting shader's first flags.
SPECULAR = 0x1
#: The end of the atlas diffuse's path in a LODGen tile, lowercase.
ATLAS_DIFFUSE = '.objects.dds'
#: In the work folder: the master files a bake copied into the Data folder, until it removes them (unstage).
STAGED = 'staged_from_masters.txt'
#: Marks of LODGen run lines printed even when it succeeds (run_lodgen's warnings).
LOUD = ('WARNING', 'ERROR')


def work_dir(data_dir: Path) -> Path:
    """`data_dir`'s object LOD work folder, beside its texture staging."""
    staged = staging_root(data_dir)
    return staged.parent.parent / 'object_lod' / staged.name


def list_path(data_dir: Path, world: str) -> Path:
    """The input list (reference rows) the build writes for FO4 worldspace `world`."""
    return work_dir(data_dir) / f'{world}.txt'


def lod_settings(data_dir: Path, world: str) -> 'tuple | None':
    """`world`'s LODSettings (SW cell x, y, side, lowest, highest level) or None."""
    settings = Path(data_dir) / 'LODSettings' / f'{world}.lod'
    return struct.unpack_from('<2h3I', settings.read_bytes()) if settings.is_file() else None


def tile_level(name: str, world: str) -> int:
    """The LOD level of `world`'s tile file `name` (<world>.<level>.<x>.<y>.bto)."""
    return int(name[len(world) + 1:].split('.')[0])


def with_specular(data: bytes) -> bytes:
    """A LODGen .bto with every lit shape's specular as vanilla's: an atlas shape without a specular map names the
    atlas's; a shape of its own texture without one has specular off and is MATTE. A map holding only heights
    (height_only), which LODGen may take from the material, is none.
    See: docs/fork/fo4_pipeline.md#object-lod
    """
    nif = F.read(data)
    for kind, block in nif.blocks:
        if kind != 'BSLightingShaderProperty' or isinstance(block, bytes) or block['texture_set'] < 0:
            continue
        slots = nif.blocks[block['texture_set']][1]['textures']
        if slots[SLOT_SPECULAR] and not height_only(slots[SLOT_SPECULAR]):
            continue
        slots[SLOT_SPECULAR] = ''
        if slots[0].lower().endswith(ATLAS_DIFFUSE):
            slots[SLOT_SPECULAR] = f'{slots[0][:-len(ATLAS_DIFFUSE)]}.objects_s.dds'
        else:
            block.update(flags1=block['flags1'] & ~SPECULAR, smoothness=MATTE)
    return F.write(nif)


def master_file(rel: str, masters: list) -> 'bytes | None':
    """File `rel` (under Data) from the first of `masters` [(built folder, its Archives)] holding it, loose first."""
    for folder, archives in masters:
        key = rel.lower().replace('/', '\\')
        if (Path(folder) / rel).is_file():
            return (Path(folder) / rel).read_bytes()
        if key in archives.by_name:
            return archives.read(key)
    return None


def unstage(data_dir: Path) -> int:
    """Delete the master files the last bake copied into `data_dir` (STAGED lists them); how many."""
    listed = work_dir(data_dir) / STAGED
    paths = listed.read_text(encoding='utf-8').splitlines() if listed.is_file() else []
    for path in paths:
        Path(path).unlink(missing_ok=True)
    listed.unlink(missing_ok=True)
    return len(paths)


def stage_masters(data_dir: Path, meshes: list, master_dirs: list) -> int:
    """Copy into `data_dir` each LOD mesh of `meshes` it lacks, then each material those name it lacks, from its
    built masters' folders (master_file), listed in STAGED for unstage(); how many. LODGen reads every file under
    its one PathData.
    See: docs/fork/fo4_pipeline.md#object-lod-masters
    """
    masters, listed, written = [(d, Archives(d, '*.ba2')) for d in master_dirs], work_dir(data_dir) / STAGED, []
    wanted = [f'Meshes/{mesh}' for mesh in meshes]
    while wanted:
        rel = wanted.pop(0)
        raw = None if (data_dir / rel).is_file() else master_file(rel, masters)
        if raw is None:
            continue
        (data_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (data_dir / rel).write_bytes(raw)
        written.append(str(data_dir / rel))
        listed.write_text('\n'.join(written) + '\n', encoding='utf-8')
        wanted += [s for s in F.read(raw).strings if s.lower().endswith('.bgsm')] if rel.endswith('.nif') else []
    return len(written)


def lod_meshes(rows: list) -> list:
    """The LOD meshes (paths under Meshes) the reference rows name, each once."""
    names = {name for row in rows for name in row.split('\t')[LOD_COLUMNS] if name}
    return sorted(name.split('\\', 1)[1] for name in names)


def _bytes_named(data_dir: Path, meshes: list, world: str) -> list:
    """Bytes of every file a run reads: the LOD meshes, the materials they name, and `world`'s .btr tiles."""
    files = [Path(data_dir) / 'Meshes' / mesh for mesh in meshes]
    names = (s.lower() for f in files if f.is_file() for s in F.read(f.read_bytes()).strings)
    materials = {name for name in names if name.endswith('.bgsm')}
    files += [Path(data_dir) / m for m in sorted(materials)]
    files += sorted((Path(data_dir) / 'Meshes' / 'Terrain' / world).glob('*.btr'))
    return [f.read_bytes() if f.is_file() else b'' for f in files]


def run_key(text: str, data_dir: Path, meshes: list, world: str) -> str:
    """The key of a LODGen run: this code, LODGen's size, the input and atlas map text, and _bytes_named()."""
    digest = hashlib.sha1(f'{code_tag(__name__)}\0{LODGEN_EXE.stat().st_size}\0{text}'.encode())
    for data in _bytes_named(data_dir, meshes, world):
        digest.update(hashlib.sha1(data).digest())
    return digest.hexdigest()[:16]


def header(world: str, sw: tuple, data_dir: Path, atlas_map: 'Path | None') -> list:
    """LODGen's input header, its output folder aside."""
    head = ['GameMode=FO4', f'Worldspace={world}', f'CellSW={sw[0]} {sw[1]}', *SETTINGS,
            f'PathData={Path(data_dir).resolve()}\\']
    return head + ([f'TextureAtlasMap={atlas_map}'] if atlas_map else [])


def _baked(folder: Path, head: list, rows: list, key: str) -> 'Path | None':
    """The folder of the .bto LODGen writes for input header `head` and `rows`: kept under `folder` as `key`, run
    when missing (quiet_lodgen); None when the run fails. Other keys' runs are dropped."""
    kept = folder / key
    if kept.is_dir():
        return kept
    for old in (p for p in folder.iterdir() if p.is_dir()):
        shutil.rmtree(old)
    out, lodgen_input = folder / 'out', folder / 'LODGen.txt'
    out.mkdir()
    lodgen_input.write_text('\n'.join([*head, f'PathOutput={out}', *rows]) + '\n', encoding='utf-8')
    if not quiet_lodgen(lodgen_input, out):
        return None
    out.rename(kept)
    return kept


class Held(io.StringIO):
    """A stdout keeping what the thread that made it writes; other threads' writes go on to `real`."""

    def __init__(self, real):
        """Hold this thread's writes, passing the rest to `real`."""
        super().__init__()
        self.real, self.owner = real, threading.get_ident()

    def write(self, text: str) -> int:
        """Keep `text` from the owner thread, else write it on."""
        return super().write(text) if threading.get_ident() == self.owner else self.real.write(text)

    def flush(self) -> None:
        """Flush the real stdout."""
        self.real.flush()


def quiet_lodgen(lodgen_input: Path, out: Path) -> bool:
    """run_lodgen() with its output held: all of it printed when it fails, else only its WARNING and ERROR lines.
    See: docs/fork/fo4_pipeline.md#object-lod
    """
    held = Held(sys.stdout)
    with contextlib.redirect_stdout(held):
        ok = run_lodgen(lodgen_input, out, TIMEOUT)
    lines = held.getvalue().splitlines()
    for line in lines if not ok else [x for x in lines if any(mark in x for mark in LOUD)]:
        print(line)
    return ok


def install(kept: Path, data_dir: Path, world: str, levels: tuple) -> int:
    """Replace `world`'s .bto in `data_dir` with the kept run's tiles of LOD `levels` (lowest, highest), each
    with_specular(); how many.
    See: docs/fork/fo4_pipeline.md#object-lod
    """
    target = Path(data_dir) / 'Meshes' / 'Terrain' / world / 'Objects'
    target.mkdir(parents=True, exist_ok=True)
    for old in target.glob('*.bto'):
        old.unlink()
    tiles = [t for t in sorted(kept.glob('*.bto')) if levels[0] <= tile_level(t.name, world) <= levels[1]]
    for tile in tiles:
        (target / tile.name).write_bytes(with_specular(tile.read_bytes()))
    return len(tiles)


def bake(export_dir: Path, data_dir: Path, world: str, master_dirs: list = (),
         extra_exports: tuple = (), tile_max: int = lod_atlas.TILE_MAX, sides: tuple = lod_atlas.SIDES) -> tuple:
    """Write FO4 worldspace `world`'s object LOD from the build's list (module notes), the masters' LOD meshes it
    names staged for the run (stage_masters, then unstage); (outcome, tiles)."""
    grid = lod_settings(data_dir, world)
    rows = [r for r in list_path(data_dir, world).read_text(encoding='utf-8').splitlines() if r and not r.startswith('-')]
    if grid is None or not rows:
        return ('skipped, no terrain LOD' if grid is None else 'skipped, no references'), 0
    meshes = lod_meshes(rows)
    stage_masters(data_dir, meshes, master_dirs)
    try:
        return _bake(export_dir, data_dir, world, grid, rows, meshes, extra_exports, tile_max, sides)
    finally:
        unstage(data_dir)


def _bake(export_dir: Path, data_dir: Path, world: str, grid: tuple, rows: list, meshes: list,
          extra_exports: tuple = (), tile_max: int = lod_atlas.TILE_MAX, sides: tuple = lod_atlas.SIDES) -> tuple:
    """bake()'s atlas, LODGen run (kept by its key) and install; (outcome, tiles)."""
    folder = work_dir(data_dir) / world
    folder.mkdir(parents=True, exist_ok=True)
    atlas = lod_atlas.build(export_dir, data_dir, world, [m.replace('\\', '/') for m in meshes],
                            extra_exports, tile_max, sides)
    atlas_map = folder / 'atlas.txt' if atlas else None
    if atlas_map:
        atlas_map.write_text('\n'.join(atlas) + '\n', encoding='utf-8')
    head = header(world, grid[:2], data_dir, atlas_map)
    kept = _baked(folder, head, rows, run_key('\n'.join([*head, *rows, *atlas]), data_dir, meshes, world))
    return ('LODGen failed', 0) if kept is None else ('baked', install(kept, data_dir, world, grid[3:]))


def bake_all(export_dir: Path, data_dir: Path, worlds: list, master_dirs: list = (),
             extra_exports: tuple = (), tile_max: int = lod_atlas.TILE_MAX,
             sides: tuple = lod_atlas.SIDES) -> collections.Counter:
    """bake() each of `worlds` with a list, reading LOD meshes from `master_dirs` too (a killed run's copies
    removed first); counts per outcome."""
    counts = collections.Counter({'object LOD master files left by a killed run, removed': unstage(data_dir)})
    for world in worlds:
        started = time.perf_counter()
        outcome, tiles = bake(export_dir, data_dir, world, master_dirs, extra_exports, tile_max, sides)
        print(f'object LOD {world}: {outcome}, {tiles} tiles, {time.perf_counter() - started:.1f}s')
        counts[f'object LOD worldspaces {outcome}'] += 1
        counts['object LOD tiles'] += tiles
    return counts


def main() -> None:
    """Bake the named worldspaces (all with a list by default) from the command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--export', required=True, type=Path, help='FNV export folder (the textures for the atlas)')
    ap.add_argument('--data', required=True, type=Path, help='The built Data folder')
    ap.add_argument('worlds', nargs='*', help='FO4 worldspace EditorIDs (default: every list the build wrote)')
    args = ap.parse_args()
    worlds = args.worlds or sorted(p.stem for p in work_dir(args.data).glob('*.txt'))
    for key, count in sorted(bake_all(args.export, args.data, worlds).items()):
        print(f'{key}: {count}')


if __name__ == '__main__':
    main()
