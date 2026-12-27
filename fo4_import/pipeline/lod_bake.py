"""Standalone load-order terrain and object LOD baker: merges WRLD, CELL, LAND, LTEX and object-LOD placement
lists across converted plugins in load order into one standalone mod (F3NV - LOD) with an ESL-flagged plugin,
Main/Textures BA2 archives, loose LODSettings and, when asked, loose terrain shadow maps.

    py -3.14 -m fo4_import.pipeline.lod_bake --out <mods>/F3NV - LOD --plugins <FalloutNV.esm> <DLC.esm> ...
    py -3.14 -m fo4_import.pipeline.lod_bake --out <mods>/F3NV - LOD --mods <mods>

See: docs/fork/fo4_terrain_lod_plan.md#p5
"""

import argparse
import collections
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

from core.heavy_lock import hold_heavy_lock
from core.mod_sources import mo2_layout, mo2_profiles
from fo4_import.base.ba2_pack import drop_packed, pack_main, pack_textures
from fo4_import.base.install import file_masters
from fo4_import.base.writer import FO4PluginWriter
from fo4_import.pipeline import object_lod
from fo4_import.pipeline.build_steps import source_state, stamp_flag, write_stamp
from fo4_import.pipeline.code_tag import ROOT
from fo4_import.pipeline.creation_kit import PROFILE_ENV
from fo4_import.pipeline.export_index import master_names, own_records
from fo4_import.pipeline.tree_cards import CARDS, TreeCards
from fo4_import.spike import terrain_land, terrain_lod
from fo4_import.spike.land_layers import blend_borders, limit_textures, quadrant_mix
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.text_reader import parse_export_file

#: Standalone LOD mod folder name and its ESL-flagged plugin (loads last, zero full slots).
LOD_MOD, LOD_PLUGIN = 'F3NV - LOD', 'F3NV - LOD.esp'
#: CELL persistent flag (skip persistent cells when indexing exterior grids).
PERSISTENT = 0x400
#: Plugin filenames that never carry FO3/FNV exports (skipped during discovery).
NON_SOURCE = frozenset({'fallouthelpers.esl', 'f3nv - cleanroom.esl', LOD_PLUGIN.lower()})
#: Synthetic ToggleRefID high byte (0x7F never collides with FO4 load-order slots) and loose table filename.
TOGGLE_MASK, TOGGLE_FILE = 0x7F000000, 'F3NV_lod_toggles.json'
#: Folder in Textures of the terrain shadow maps, never packed: Community Shaders reads them from disk only.
SHADOW_MAPS = 'Terrain/HeightMaps'
#: LODGenx64 row column holding EnableParent (first column after lod32 in spike.object_lod.ROW_TAIL).
ENABLE_PARENT_COL = 17


def canonical_id(fid: int, masters: tuple, plugin_name: str) -> tuple:
    """(owner filename lowercase, 24-bit object ID) of `fid` in `plugin_name`."""
    hi = fid >> 24
    owner = masters[hi].lower() if hi < len(masters) else plugin_name.lower()
    return owner, fid & 0x00FFFFFF


def export_of(plugin: Path, overrides: dict = None) -> 'Path | None':
    """Export folder of built FO4 `plugin`: `overrides`, else its build stamp's --export, else export/<name>."""
    key = plugin.name.lower()
    if overrides and key in overrides:
        return Path(overrides[key])
    if key in NON_SOURCE:
        return None
    recorded = stamp_flag(plugin, '--export')
    if recorded and Path(recorded[0]).is_dir():
        return Path(recorded[0])
    fallback = ROOT / 'export' / plugin.name
    return fallback if (fallback / '_HEADER.txt').is_file() else None


def load_order(plugins: list) -> list:
    """`plugins` topologically sorted so every master precedes its dependents, preserving order among peers."""
    by_name = {p.name.lower(): p for p in plugins}
    deps = {p.name.lower(): [m.lower() for m in file_masters(p) if m.lower() in by_name] for p in plugins}
    out, seen = [], set()

    def visit(name: str) -> None:
        """Append `name`'s masters then `name` once."""
        if name in seen:
            return
        seen.add(name)
        for master in deps[name]:
            visit(master)
        out.append(by_name[name])

    for plugin in plugins:
        visit(plugin.name.lower())
    return out


def played_order(plugins: list, instance: 'Path | None') -> list:
    """`plugins` as MO2 `instance`'s profiles load them (loadorder.txt): the profile in use's first, then what each
    other profile adds, the one listing most of them first, then those none lists, as given. Unchanged without one.
    See: docs/fork/fo4_terrain_lod_plan.md#played-order
    """
    profiles, by_name = mo2_profiles(instance) if instance else [], {p.name.lower(): p for p in plugins}
    if not profiles:
        return plugins
    general, folders = mo2_layout(instance)
    used, listed = os.environ.get(PROFILE_ENV) or general.get('selected_profile', ''), {}
    for name in profiles:
        path = folders['profiles'] / name / 'loadorder.txt'
        lines = path.read_text(encoding='utf-8-sig').splitlines() if path.is_file() else []
        listed[name] = [line.lower() for line in lines if line.lower() in by_name]
    ranked = sorted(profiles, key=lambda name: (name != used, -len(listed[name]), name))
    return [by_name[n] for n in dict.fromkeys([n for name in ranked for n in listed[name]] + list(by_name))]


def discover_plugins(mods_dir: Path, skip: tuple = ('frontier',)) -> list:
    """Built converted plugins under `mods_dir` (by *.build.json stamps, excluding LOD_PLUGIN and `skip`), by
    mod folder name."""
    found = {}
    for stamp in Path(mods_dir).glob('*/**/*.build.json'):
        mod = stamp.relative_to(mods_dir).parts[0]
        name = stamp.name[:-len('.build.json')]
        if name.lower() in NON_SOURCE or any(part in mod.lower() for part in skip):
            continue
        plugin = Path(mods_dir) / mod / name
        if plugin.is_file():
            found.setdefault(plugin.name.lower(), plugin)
    return sorted(found.values())


def _edid(body: bytes) -> str:
    """EDID string of a packed FO4 record body, or ''."""
    for sig, raw in subrecords(body):
        if sig == b'EDID':
            return raw.rstrip(b'\0').decode('utf-8', errors='replace')
    return ''


def _own_wrlds(export_dir: Path) -> dict:
    """{24-bit object ID: FNV WRLD EditorID} for WRLD records owned by `export_dir`."""
    n_masters = len(master_names(export_dir))
    return {int(r['FormID'], 16) & 0x00FFFFFF: r.get('EditorID', '')
            for r in own_records(export_dir, 'WRLD') if (int(r['FormID'], 16) >> 24) >= n_masters}


def built_worlds(plugins: list, exports: dict) -> dict:
    """{canonical WRLD key: {owner, export, fnv, fo4}} of every worldspace written into `plugins`."""
    worlds = {}
    for plugin in plugins:
        masters, own = tuple(file_masters(plugin)), _own_wrlds(exports[plugin])
        for rec, _ in walk(plugin.read_bytes(), b'WRLD'):
            key = canonical_id(rec.form_id, masters, plugin.name)
            if key[0] != plugin.name.lower() or key in worlds:
                continue
            fo4 = _edid(rec.body)
            fnv = own.get(key[1]) or (fo4[4:] if fo4.startswith('FNV_') else fo4)
            if fo4 and fnv:
                worlds[key] = {'owner': plugin, 'export': exports[plugin], 'fnv': fnv, 'fo4': fo4}
    return worlds


def _remap_mix(mix: dict, ltex: dict, tex_paths: dict) -> dict:
    """Remap one cell's quadrant_mix from plugin LTEX FormIDs to canonical path keys, recording paths in
    `tex_paths`."""
    default = ltex.get('')
    if default is not None:
        tex_paths.setdefault('', default)
    out = {}
    for quad, entries in mix.items():
        merged = {}
        for tex_id, shares in entries.items():
            path = ltex.get(tex_id, default)
            key = '' if path is None or path == default else str(path)
            if key:
                tex_paths[key] = path
            merged[key] = merged[key] + shares if key in merged else shares.copy()
        out[quad] = merged
    return out


def _index_cells(plugin: Path, exp: Path, worlds: dict, cell_world: dict, cells: dict) -> None:
    """Layer exterior non-persistent CELL records from `exp` into `cells` and `cell_world` for target `worlds`."""
    m_names = master_names(exp)
    for rec in own_records(exp, 'CELL'):
        if 'XCLC.X' not in rec or int(rec.get('RecordFlags', 0)) & PERSISTENT or 'ParentWRLD' not in rec:
            continue
        w_key = canonical_id(int(rec['ParentWRLD'], 16), m_names, plugin.name)
        if w_key not in worlds:
            continue
        c_key = canonical_id(int(rec['FormID'], 16), m_names, plugin.name)
        grid = (int(rec['XCLC.X']), int(rec['XCLC.Y']))
        c_id = f'{c_key[0]}:{c_key[1]:06X}'
        cell_world[c_key] = (w_key, grid, c_id)
        cells[w_key][grid] = {**rec, 'FormID': c_id}


def _index_land(plugin: Path, exp: Path, cell_world: dict, land: dict, raw_mixes: dict, tex_paths: dict) -> None:
    """Stream `exp`'s LAND.txt once and layer matching cells into `land`, `raw_mixes` and `tex_paths`."""
    land_file = exp / 'LAND.txt'
    if not land_file.is_file() or not cell_world:
        return
    m_names, ltex = master_names(exp), None
    for rec in parse_export_file(str(land_file)):
        parent = rec.get('ParentCELL')
        if not parent:
            continue
        info = cell_world.get(canonical_id(int(parent, 16), m_names, plugin.name))
        if info is None:
            continue
        w_key, grid, c_id = info
        land[w_key][c_id] = rec
        if ltex is None:
            ltex = terrain_lod.ltex_paths(exp)
        if '' in ltex:
            raw_mixes[w_key][grid] = _remap_mix(quadrant_mix(rec), ltex, tex_paths[w_key])


def layer_ground(plugins: list, exports: dict, worlds: dict) -> dict:
    """{canon_wrld: (cells, land, raw_mixes, tex_paths)} layered across `plugins` in load order."""
    cells = {k: {} for k in worlds}
    land = {k: {} for k in worlds}
    raw_mixes = {k: {} for k in worlds}
    tex_paths = {k: {} for k in worlds}
    cell_world = {}
    for plugin in plugins:
        exp = exports[plugin]
        _index_cells(plugin, exp, worlds, cell_world, cells)
        _index_land(plugin, exp, cell_world, land, raw_mixes, tex_paths)
    return {k: (cells[k], land[k], raw_mixes[k], tex_paths[k]) for k in worlds}


def _merged_object_map(plugins: list, fo4_world: str) -> dict:
    """{canonical REFR key: row tail} merged across `plugins` in load order (later wins; '-' tombstones delete)."""
    merged = {}
    for plugin in plugins:
        src = object_lod.list_path(plugin.parent, fo4_world)
        if not src.is_file():
            continue
        masters = tuple(file_masters(plugin))
        for line in src.read_text(encoding='utf-8').splitlines():
            if not line:
                continue
            if line.startswith('-'):
                merged.pop(canonical_id(int(line[1:], 16), masters, plugin.name), None)
            else:
                fid_hex, rest = line.split('\t', 1)
                merged[canonical_id(int(fid_hex, 16), masters, plugin.name)] = rest
    return merged


def merge_object_rows(plugins: list, fo4_world: str) -> list:
    """Merged LODGen reference rows for `fo4_world` across `plugins` in load order (later wins; '-' tombstones
    delete master references)."""
    index = {p.name.lower(): i + 1 for i, p in enumerate(plugins)}
    merged = _merged_object_map(plugins, fo4_world)
    return [f'{(index.get(owner, 0) << 24) | obj:08X}\t{rest}'
            for (owner, obj), rest in sorted(merged.items())]


def _commit_xesp(fid: str, ref: 'str | None', flags: int, masters: tuple, plugin_name: str,
                 wanted: set, out: dict) -> None:
    """Layer one parsed REFR's XESP enable parent into `out` when its canonical key is in `wanted`."""
    key = canonical_id(int(fid, 16), masters, plugin_name)
    if key not in wanted:
        return
    if ref:
        p_owner, p_obj = canonical_id(int(ref, 16), masters, plugin_name)
        if p_obj != 0x14:
            out[key] = (p_owner, p_obj, bool(flags & 1))
            return
    out.pop(key, None)


def _scan_xesp(path: Path, masters: tuple, plugin_name: str, wanted: set, out: dict) -> None:
    """Stream `path` (REFR.txt) once, recording XESP enable parents for references in `wanted`."""
    fid, ref, flags = None, None, 0
    with path.open(encoding='utf-8', errors='replace') as stream:
        for raw in stream:
            line = raw.strip()
            if line == '---RECORD_BEGIN---':
                fid, ref, flags = None, None, 0
                continue
            if line == '---RECORD_END---':
                if fid is not None:
                    _commit_xesp(fid, ref, flags, masters, plugin_name, wanted, out)
                continue
            if line.startswith('FormID='):
                fid = line[7:]
            if line.startswith('XESP.Reference='):
                ref = line[15:]
            if line.startswith('XESP.Flags='):
                flags = int(line[11:])


def xesp_parents(plugins: list, exports: dict, wanted: set) -> dict:
    """{canonical REFR key: (parent_owner_lower, parent_obj_24bit, opposite)} layered across `plugins`."""
    if not wanted:
        return {}
    out = {}
    for plugin in plugins:
        refr = exports[plugin] / 'REFR.txt'
        if refr.is_file():
            _scan_xesp(refr, master_names(exports[plugin]), plugin.name, wanted, out)
    return out


def toggle_id(owner: str, obj: int, opposite: bool, toggles: dict) -> int:
    """Deterministic 0x7Fxxxxxx synthetic ToggleRefID for `(owner, obj, opposite)`, probing on collision."""
    digest = hashlib.blake2b(f'{owner}|{obj:06X}|{int(opposite)}'.encode(), digest_size=4).digest()
    offset = (int.from_bytes(digest, 'big') & 0x00FFFFFF) or 1
    while True:
        cand = TOGGLE_MASK | offset
        existing = toggles.get(f'{cand:08X}')
        if existing is None or (existing['plugin'].lower(), int(existing['id'], 16), existing['opposite']) == (
                owner, obj, opposite):
            return cand
        offset = (offset + 1) & 0x00FFFFFF or 1


def apply_toggles(merged: dict, plugins: list, parents: dict, toggles: dict, names: dict) -> list:
    """Format `merged` rows, writing synthetic ToggleRefIDs into column 17 for refs in `parents` and recording
    their resolution metadata in `toggles`."""
    index = {p.name.lower(): i + 1 for i, p in enumerate(plugins)}
    rows = []
    for key, rest in sorted(merged.items()):
        owner, obj = key
        line = f'{(index.get(owner, 0) << 24) | obj:08X}\t{rest}'
        parent = parents.get(key)
        if parent is not None:
            p_owner, p_obj, opp = parent
            tid = toggle_id(p_owner, p_obj, opp, toggles)
            tid_hex = f'{tid:08X}'
            toggles[tid_hex] = {'plugin': names.get(p_owner, p_owner), 'id': f'{p_obj:06X}', 'opposite': opp}
            parts = line.split('\t')
            if len(parts) > ENABLE_PARENT_COL:
                parts[ENABLE_PARENT_COL] = tid_hex
                line = '\t'.join(parts)
        rows.append(line)
    return rows


def _plugin_names(plugins: list, exports: dict) -> dict:
    """{lowercase filename: original casing} across `plugins` and their masters."""
    names = {}
    for plugin in plugins:
        for master in (*master_names(exports[plugin]), plugin.name):
            names.setdefault(master.lower(), master)
    return names


def _load_toggles(out_dir: Path) -> dict:
    """Read existing loose LODSettings/F3NV_lod_toggles.json when present; else {}."""
    path = out_dir / 'LODSettings' / TOGGLE_FILE
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding='utf-8'))


def _write_toggles(out_dir: Path, toggles: dict) -> None:
    """Write loose LODSettings/F3NV_lod_toggles.json, or remove a stale file when `toggles` is empty."""
    path = out_dir / 'LODSettings' / TOGGLE_FILE
    if not toggles:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(sorted(toggles.items())), indent=2) + '\n', encoding='utf-8')


def _drop_shadow_maps(out_dir: Path, gone) -> int:
    """Delete `out_dir`'s terrain shadow maps of the worlds (EditorID in lowercase) `gone` accepts; how many."""
    folder = out_dir / 'Textures' / SHADOW_MAPS
    stale = [path for path in folder.glob('*.Terrain.HeightMap.*.dds') if gone(path.name.split('.')[0].lower())]
    for path in stale:
        path.unlink()
    return len(stale)


def _write_shadow_map(info: dict, cells: dict, land: dict, out_dir: Path) -> bool:
    """Replace world `info`'s terrain shadow map in `out_dir` with one of `land`; False when it gets none, as a child
    world on its parent's land, for which Community Shaders takes the parent's.
    See: docs/fork/fo4_terrain_lod_plan.md#shadow-maps
    """
    default, own = terrain_lod.world_land_height(info['export'], info['fnv']), info['fo4'].lower()
    heights = terrain_land.cell_heights(cells, land) if default is not None else {}
    made = terrain_land.heightmap(heights, default, info['fo4'])
    _drop_shadow_maps(out_dir, lambda world: world == own)
    if made is None:
        print(f'terrain shadow map {info["fo4"]}: none (its parent\'s land, no land, flat or too large)')
        return False
    target = out_dir / 'Textures' / SHADOW_MAPS / made[0]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(made[1])
    print(f'terrain shadow map {made[0]}: {len(made[1]) / 1e6:.1f} MB')
    return True


def _prune_worlds(out_dir: Path, keep: set) -> int:
    """Delete loose LODSettings/*.lod, Meshes/Terrain/<world> and terrain shadow maps outside `keep`; count
    removed."""
    removed = _drop_shadow_maps(out_dir, lambda world: world not in keep)
    settings_dir = out_dir / 'LODSettings'
    for lod in settings_dir.glob('*.lod') if settings_dir.is_dir() else ():
        if lod.stem.lower() not in keep:
            lod.unlink()
            removed += 1
    terrain_dir = out_dir / 'Meshes' / 'Terrain'
    for folder in terrain_dir.iterdir() if terrain_dir.is_dir() else ():
        if folder.is_dir() and folder.name.lower() not in keep:
            shutil.rmtree(folder)
            removed += 1
    return removed


def _filter_worlds(worlds: dict, wanted: tuple) -> dict:
    """Subset of `worlds` matching FNV or FO4 EditorIDs in `wanted` (all when empty)."""
    if not wanted:
        return worlds
    low = {w.lower() for w in wanted}
    return {k: v for k, v in worlds.items() if v['fnv'].lower() in low or v['fo4'].lower() in low}


def _bake_world(info: dict, ground: tuple, plugins: list, exports: dict, out_dir: Path,
                rows: list, cfg: terrain_land.LodPreset, counts: collections.Counter, shadows: bool) -> bool:
    """Bake one worldspace's terrain LOD, optional object LOD `rows` and, with `shadows`, terrain shadow map into
    `out_dir` at preset `cfg`; whether written."""
    cells, land, raw_mixes, tex_paths = ground
    mixes = limit_textures(blend_borders(raw_mixes)) if raw_mixes else {}
    started = time.perf_counter()
    tiles = terrain_lod.write(info['export'], out_dir, info['fnv'], info['fo4'],
                              (cells, land, mixes, tex_paths), cfg)
    print(f'terrain LOD {info["fo4"]} ({cfg.name}): {tiles} tiles, {time.perf_counter() - started:.1f}s')
    if not tiles:
        return False
    counts['terrain LOD worldspaces'] += 1
    counts['terrain LOD tiles'] += tiles
    if shadows:
        counts['terrain shadow maps'] += _write_shadow_map(info, cells, land, out_dir)
    if not rows:
        return True
    target = object_lod.list_path(out_dir, info['fo4'])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(''.join(f'{row}\n' for row in rows), encoding='utf-8')
    master_dirs = [CARDS, *dict.fromkeys(p.parent for p in reversed(plugins))]
    extra = tuple(dict.fromkeys(exports[p] for p in reversed(plugins) if exports[p] != info['export']))
    outcome, obj_tiles = object_lod.bake(info['export'], out_dir, info['fo4'], master_dirs, extra,
                                         cfg.atlas_tile_max, cfg.atlas_sides)
    print(f'object LOD {info["fo4"]}: {outcome}, {obj_tiles} tiles ({len(rows)} refs)')
    counts[f'object LOD worldspaces {outcome}'] += 1
    counts['object LOD tiles'] += obj_tiles
    return True


def _write_plugin(out_dir: Path) -> Path:
    """Write the 0-record ESL-flagged LOD_PLUGIN into `out_dir` so FO4 mounts its BA2 archives."""
    path = out_dir / LOD_PLUGIN
    FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False, is_esl=True,
                    description='Merged terrain and object LOD for the FO3/FNV load order.').write(str(path))
    return path


def _world_object_rows(ordered: list, exports: dict, worlds: dict, toggles: dict) -> dict:
    """Merged object-LOD rows per worldspace with synthetic ToggleRefIDs stamped into `toggles`."""
    merged = {k: _merged_object_map(ordered, info['fo4']) for k, info in worlds.items()}
    wanted = {ref for m in merged.values() for ref in m}
    parents = xesp_parents(ordered, exports, wanted)
    names = _plugin_names(ordered, exports)
    return {k: apply_toggles(m, ordered, parents, toggles, names) for k, m in merged.items()}


def bake(plugins: list, out_dir: Path, export_overrides: dict = None, worlds_filter: tuple = (),
         keep_loose: bool = False, bake_objects: bool = True,
         quality: str = terrain_land.DEFAULT_PRESET, terrain_shadows: bool = False) -> collections.Counter:
    """Bake merged terrain and object LOD for `plugins` into standalone mod folder `out_dir` at preset `quality`
    (vanilla, high or ultra), with a terrain shadow map per world when `terrain_shadows`, else none; counts."""
    cfg = terrain_land.preset(quality)
    started, out_dir, counts = time.time(), Path(out_dir), collections.Counter()
    out_dir.mkdir(parents=True, exist_ok=True)
    ordered = load_order([Path(p) for p in plugins if Path(p).is_file()])
    exports = {p: exp for p in ordered if (exp := export_of(p, export_overrides)) is not None}
    ordered = [p for p in ordered if p in exports]
    worlds = _filter_worlds(built_worlds(ordered, exports), worlds_filter)
    layered = layer_ground(ordered, exports, worlds)
    toggles = _load_toggles(out_dir) if worlds_filter else {}
    obj_rows = _world_object_rows(ordered, exports, worlds, toggles) if bake_objects else {}
    if not terrain_shadows:
        counts['terrain shadow maps removed'] = _drop_shadow_maps(out_dir, lambda world: True)
    baked, trees = set(), TreeCards(ordered, exports, cfg.name)
    for key, info in worlds.items():
        rows = trees.swap(obj_rows.get(key, ()))
        if _bake_world(info, layered.pop(key), ordered, exports, out_dir, rows, cfg, counts, terrain_shadows):
            baked.add(info['fo4'].lower())
    if bake_objects:
        _write_toggles(out_dir, toggles)
        counts['LOD toggle parents'] = len(toggles)
    if not worlds_filter:
        counts['stale worldspaces removed'] = _prune_worlds(out_dir, baked)
    plugin_path = _write_plugin(out_dir)
    if baked:
        counts['textures packed'] = pack_textures(out_dir, plugin_path.name, (SHADOW_MAPS,), not worlds_filter)
    counts['files packed into the Main archive'] = pack_main(out_dir, plugin_path.name)
    if not keep_loose:
        counts['loose files dropped after packing'] = drop_packed(out_dir, plugin_path.name)
    write_stamp(plugin_path, 'finished', started, {'quality': cfg.name, 'terrain shadows': terrain_shadows,
                                                   'worlds': sorted(baked),
                                                   'plugins': [str(p) for p in ordered], **source_state()})
    return counts


def _parse_exports(items: list) -> dict:
    """Parse ['Plugin.esm=path/to/export', ...] into {lowercase plugin: Path}."""
    out = {}
    for item in items or ():
        name, path = item.split('=', 1)
        out[name.lower()] = Path(path)
    return out


def main() -> None:
    """Bake merged terrain and object LOD from the command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', required=True, type=Path, help='Standalone LOD mod output folder (e.g. F3NV - LOD)')
    ap.add_argument('--plugins', nargs='+', type=Path, help='Built FO4 plugins, in load order where MO2 lists none')
    ap.add_argument('--mods', type=Path, help='MO2 mods folder to discover built plugins from')
    ap.add_argument('--mo2', type=Path, default=os.environ.get('F3NV_MO2'),
                    help='MO2 instance whose profiles give the load order (default: F3NV_MO2, else --mods beside it)')
    ap.add_argument('--export', action='append', default=[], help='Override export folder: PLUGIN=PATH')
    ap.add_argument('--world', nargs='*', default=[], help='Bake only these FNV or FO4 worldspace EditorIDs')
    ap.add_argument('--quality', choices=tuple(terrain_land.PRESETS), default=terrain_land.DEFAULT_PRESET,
                    help='LOD quality preset (default: high)')
    ap.add_argument('--keep-loose', action='store_true', help='Keep loose .btr/.bto alongside the Main BA2')
    ap.add_argument('--no-objects', action='store_true', help='Skip object LOD (bake terrain LOD only)')
    ap.add_argument('--terrain-shadows', action='store_true',
                    help='Write a loose terrain shadow map per world for Community Shaders (default: off)')
    ap.add_argument('--no-lock', action='store_true', help='Do not acquire the heavy-job lock')
    args = ap.parse_args()
    plugins = args.plugins or (discover_plugins(args.mods) if args.mods else [])
    if not plugins:
        ap.error('pass --plugins or --mods with at least one built plugin')
    plugins = load_order(played_order(plugins, args.mo2 or (args.mods.parent if args.mods else None)))
    print('Load order: ' + ', '.join(p.name for p in plugins), flush=True)
    if not args.no_lock:
        hold_heavy_lock(f'fo4_import.pipeline.lod_bake --out {args.out}')
    counts = bake(plugins, args.out, _parse_exports(args.export), tuple(args.world), args.keep_loose,
                  not args.no_objects, args.quality, args.terrain_shadows)
    for key, value in sorted(counts.items()):
        print(f'{key}: {value}')


if __name__ == '__main__':
    main()
