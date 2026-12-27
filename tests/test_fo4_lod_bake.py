"""Standalone load-order LOD baker (fo4_import.pipeline.lod_bake) and legacy per-plugin LOD cleanup
(build_finish.drop_legacy_lod): load-order sorting, multi-plugin LAND/LTEX layering, object-LOD row merging and
tombstones, standalone F3NV - LOD.esp + BA2 packaging, and stale worldspace pruning.

See: docs/fork/fo4_terrain_lod_plan.md#p5
"""

import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from fo4_import.base.ba2 import Archive
from fo4_import.base.dds_encode import BC1, encode
from fo4_import.base.writer import FLAG_ESL, FO4PluginWriter, pack_fo4_record
from fo4_import.nif import file as F
from fo4_import.pipeline import lod_atlas, lod_bake as LB
from fo4_import.pipeline import object_lod
from fo4_import.pipeline.build_steps import stamp_path
from fo4_import.spike.build_finish import drop_legacy_lod
from record_convert.base.writer import pack_string_subrecord


def _dds(path: Path, rgb: tuple) -> None:
    """Write a tiny solid-colour `rgb` DDS at `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode(np.full((8, 8, 4), (*rgb, 255), np.uint8), BC1, mips=False))


def _plugin(path: Path, wrlds: list = (), masters: tuple = ('Fallout4.esm',)) -> Path:
    """Write a minimal FO4 plugin at `path` holding WRLD `wrlds` [(fid, edid)] and `masters`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = FO4PluginWriter(masters=list(masters), is_esm=path.suffix == '.esm', is_esl=False)
    for fid, edid in wrlds:
        writer.add_record('WRLD', pack_fo4_record('WRLD', fid, 0, pack_string_subrecord('EDID', edid)))
    writer.write(str(path))
    return path


def _vhgt(height: float) -> str:
    """Flat VHGT hex string at world `height`."""
    return struct.pack('<f', height / 8.0).hex() + '00' * (33 * 33)


def test_load_order_sorts_masters_before_dependents_and_preserves_peer_order(tmp_path):
    """Masters always precede their dependents regardless of input order; unrelated peers keep input order."""
    base = _plugin(tmp_path / 'Base.esm')
    dlc = _plugin(tmp_path / 'DLC.esm', masters=('Fallout4.esm', 'Base.esm'))
    mod_a = _plugin(tmp_path / 'ModA.esp', masters=('Fallout4.esm', 'Base.esm'))
    mod_b = _plugin(tmp_path / 'ModB.esp', masters=('Fallout4.esm', 'DLC.esm'))
    ordered = LB.load_order([mod_b, mod_a, dlc, base])
    assert [p.name for p in ordered] == ['Base.esm', 'DLC.esm', 'ModB.esp', 'ModA.esp']


def test_played_order_follows_the_profiles_and_keeps_the_rest_last(tmp_path, monkeypatch):
    """The selected profile's load order comes first, then what the fullest other profile adds, then unlisted
    plugins as given; without an MO2 instance the order given stays."""
    monkeypatch.delenv(LB.PROFILE_ENV, raising=False)
    (tmp_path / 'ModOrganizer.ini').write_text('[General]\nselected_profile=@ByteArray(FO3)\n', encoding='utf-8')
    orders = {'FO3': ['Fallout3.esm'], 'Few': ['Mod.esp', 'Patch.esm'],
              'Most': ['Fallout4.esm', 'FalloutNV.esm', 'Patch.esm', 'Mod.esp', 'Other.esp']}
    for name, lines in orders.items():
        folder = tmp_path / 'profiles' / name
        folder.mkdir(parents=True)
        (folder / 'modlist.txt').write_text('', encoding='utf-8')
        (folder / 'loadorder.txt').write_text('\n'.join(lines), encoding='utf-8')
    given = [Path(n) for n in ('Loose.esp', 'FalloutNV.esm', 'mod.esp', 'Fallout3.esm', 'Patch.esm')]
    assert [p.name for p in LB.played_order(given, tmp_path)] == ['Fallout3.esm', 'FalloutNV.esm', 'Patch.esm',
                                                                  'mod.esp', 'Loose.esp']
    monkeypatch.setenv(LB.PROFILE_ENV, 'Few')
    assert [p.name for p in LB.played_order(given, tmp_path)][:2] == ['mod.esp', 'Patch.esm']
    assert LB.played_order(given, None) == LB.played_order(given, tmp_path / 'none') == given


def test_merge_object_rows_resolves_masters_overrides_and_tombstones(tmp_path):
    """Later plugins override master REFR rows across differing master orders; '-' tombstones delete master refs."""
    base = _plugin(tmp_path / 'base' / 'FalloutNV.esm')
    dlc = _plugin(tmp_path / 'dlc' / 'HonestHearts.esm', masters=('Fallout4.esm', 'FalloutNV.esm'))
    patch = _plugin(tmp_path / 'patch' / 'Patch.esp', masters=('Fallout4.esm', 'HonestHearts.esm', 'FalloutNV.esm'))
    p_base = object_lod.list_path(base.parent, 'FNV_WastelandNV')
    p_base.parent.mkdir(parents=True, exist_ok=True)
    p_base.write_text('01000100\t00008000\t1.0\n01000200\t00008000\t2.0\n', encoding='utf-8')
    p_dlc = object_lod.list_path(dlc.parent, 'FNV_WastelandNV')
    p_dlc.parent.mkdir(parents=True, exist_ok=True)
    p_dlc.write_text('02000300\t00008000\t3.0\n', encoding='utf-8')
    p_patch = object_lod.list_path(patch.parent, 'FNV_WastelandNV')
    p_patch.parent.mkdir(parents=True, exist_ok=True)
    p_patch.write_text('02000100\t00008000\t9.0\n-02000200\n03000400\t00008000\t4.0\n', encoding='utf-8')
    rows = LB.merge_object_rows([base, dlc, patch], 'FNV_WastelandNV')
    assert rows == ['01000100\t00008000\t9.0', '02000300\t00008000\t3.0', '03000400\t00008000\t4.0']


def _write_two_plugin_world(root: Path) -> tuple:
    """Create a base plugin owning ModWorld and a patch plugin overriding cell (0, 0) height and LTEX texture."""
    exp_root = root / 'export'
    exp_base = exp_root / 'Base.esm'
    _dds(exp_base / 'textures/landscape/dirtwasteland01.dds', (40, 40, 200))
    (exp_base / '_HEADER.txt').write_text('', encoding='utf-8')
    (exp_base / 'WRLD.txt').write_text(
        '---RECORD_BEGIN---\nFormID=00000800\nEditorID=ModWorld\nDNAM.DefaultLandHeight=0.0\n'
        'DNAM.DefaultWaterHeight=-100.0\n---RECORD_END---\n', encoding='utf-8')
    (exp_base / 'CELL.txt').write_text(
        '---RECORD_BEGIN---\nFormID=00001000\nParentWRLD=00000800\nRecordFlags=0\nXCLC.X=0\nXCLC.Y=0\n'
        '---RECORD_END---\n', encoding='utf-8')
    (exp_base / 'LAND.txt').write_text(
        f'---RECORD_BEGIN---\nFormID=00002000\nParentCELL=00001000\nVHGT={_vhgt(100.0)}\n---RECORD_END---\n',
        encoding='utf-8')
    (exp_base / 'LTEX.txt').write_text('', encoding='utf-8')

    exp_patch = exp_root / 'Patch.esp'
    _dds(exp_patch / 'textures/landscape/dirtwasteland01.dds', (40, 40, 200))
    _dds(exp_patch / 'textures/landscape/patch_red.dds', (220, 30, 30))
    (exp_patch / '_HEADER.txt').write_text('Master[0]=Base.esm\n', encoding='utf-8')
    (exp_patch / 'WRLD.txt').write_text('', encoding='utf-8')
    (exp_patch / 'CELL.txt').write_text(
        '---RECORD_BEGIN---\nFormID=00001000\nParentWRLD=00000800\nRecordFlags=0\nXCLC.X=0\nXCLC.Y=0\n'
        '---RECORD_END---\n', encoding='utf-8')
    (exp_patch / 'LTEX.txt').write_text(
        '---RECORD_BEGIN---\nSignature=LTEX\nFormID=01000900\nICON=patch_red.dds\n---RECORD_END---\n',
        encoding='utf-8')
    (exp_patch / 'LAND.txt').write_text(
        f'---RECORD_BEGIN---\nFormID=00002000\nParentCELL=00001000\nVHGT={_vhgt(400.0)}\n'
        'LayerCount=1\nLayer[0].Type=BASE\nLayer[0].BTXT.Quadrant=0\nLayer[0].BTXT.Texture=01000900\n'
        '---RECORD_END---\n', encoding='utf-8')

    base = _plugin(root / 'base' / 'Base.esm', [(0x01000800, 'FNV_ModWorld')])
    patch = _plugin(root / 'patch' / 'Patch.esp', masters=('Fallout4.esm', 'Base.esm'))
    return [base, patch], {'base.esm': exp_base, 'patch.esp': exp_patch}


def test_bake_layers_land_and_ltex_packs_ba2_and_prunes_stale_worlds(tmp_path):
    """lod_bake merges LAND heights and custom LTEX across plugins, packs Main/Textures BA2 behind an ESL-flagged
    plugin, leaves LODSettings loose, drops packed meshes, and prunes stale worlds."""
    plugins, exports = _write_two_plugin_world(tmp_path)
    out = tmp_path / LB.LOD_MOD
    stale = out / 'LODSettings' / 'FNV_RemovedWorld.lod'
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b'old')
    counts = LB.bake(plugins, out, exports, bake_objects=False)
    assert counts['terrain LOD tiles'] == 1 and counts['stale worldspaces removed'] == 1
    assert not stale.exists() and (out / 'LODSettings' / 'FNV_ModWorld.lod').is_file()
    assert not (out / 'Meshes' / 'Terrain').exists()
    esl = (out / LB.LOD_PLUGIN).read_bytes()
    assert struct.unpack_from('<I', esl, 8)[0] == FLAG_ESL
    main_a = Archive(out / 'F3NV - LOD - Main.ba2')
    btr4 = F.read(main_a.read('meshes\\terrain\\fnv_modworld\\fnv_modworld.4.0.0.btr'))
    land = btr4.blocks[1][1]
    assert max(v['position'][2] * land['scale'] for v in land['vertices']) == 400.0
    tex_a = Archive(out / 'F3NV - LOD - Textures.ba2')
    dds_path = tmp_path / 'out_l4.dds'
    dds_path.write_bytes(tex_a.read('textures\\terrain\\fnv_modworld\\fnv_modworld.4.0.0.dds'))
    img = np.asarray(Image.open(dds_path).convert('RGB'))
    assert img[-16, 16, 0] > 180 and img[-16, 16, 2] < 80


def _slope_vhgt(height: float) -> str:
    """VHGT hex string at world `height` in the south, rising 8 units a row northward."""
    return struct.pack('<f', height / 8.0).hex() + ('01' + '00' * 32) * 33 + '000000'


def test_terrain_shadow_maps_stay_loose_and_follow_the_land_and_the_switch(tmp_path):
    """With the switch the bake writes one loose map a world, in no archive, in place of the world's old one and
    without a removed world's; a changed height renames it; without the switch every map goes."""
    plugins, exports = _write_two_plugin_world(tmp_path)
    land = exports['patch.esp'] / 'LAND.txt'
    first = land.read_text(encoding='utf-8').replace(_vhgt(400.0), _slope_vhgt(400.0))
    land.write_text(first, encoding='utf-8')
    out = tmp_path / LB.LOD_MOD
    maps = out / 'Textures' / LB.SHADOW_MAPS
    maps.mkdir(parents=True)
    for name in ('fnv_modworld.Terrain.HeightMap.0.0.0.0.1.2.dds', 'FNV_Gone.Terrain.HeightMap.0.0.0.0.1.2.dds'):
        (maps / name).write_bytes(b'old')
    found = lambda: sorted(path.name for path in maps.glob('*'))
    counts = LB.bake(plugins, out, exports, bake_objects=False, terrain_shadows=True)
    assert counts['terrain shadow maps'] == 1
    assert found() == ['FNV_ModWorld.Terrain.HeightMap.0.0.0.0.51.82.dds']
    for archive in out.glob('*.ba2'):
        assert not any('heightmap' in name.lower() for name in Archive(archive).entries)
    assert json.loads(stamp_path(out / LB.LOD_PLUGIN).read_text(encoding='utf-8'))['terrain shadows'] is True
    land.write_text(first.replace(_slope_vhgt(400.0), _slope_vhgt(800.0)), encoding='utf-8')
    LB.bake(plugins, out, exports, bake_objects=False, terrain_shadows=True)
    assert found() == ['FNV_ModWorld.Terrain.HeightMap.0.0.0.0.101.132.dds']
    counts = LB.bake(plugins, out, exports, bake_objects=False)
    assert counts['terrain shadow maps removed'] == 1 and not maps.exists()
    assert json.loads(stamp_path(out / LB.LOD_PLUGIN).read_text(encoding='utf-8'))['terrain shadows'] is False


def test_a_child_world_on_its_parents_land_gets_no_shadow_map(tmp_path):
    """PNAM bit 0 (Use Land Data): no map of its own, and an old one goes."""
    _write_two_plugin_world(tmp_path)
    export = tmp_path / 'export' / 'Base.esm'
    wrld = export / 'WRLD.txt'
    land = {'c': {'VHGT': _slope_vhgt(400.0)}}
    info = {'export': export, 'fnv': 'ModWorld', 'fo4': 'FNV_ModWorld'}
    assert LB._write_shadow_map(info, {(0, 0): {'FormID': 'c'}}, land, tmp_path / 'own')
    child = tmp_path / 'child' / 'Base.esm'
    child.mkdir(parents=True)
    (child / 'WRLD.txt').write_text(wrld.read_text(encoding='utf-8').replace(
        'EditorID=ModWorld\n', 'EditorID=ModWorld\nPNAM.Flags=5\n'), encoding='utf-8')
    assert not LB._write_shadow_map({**info, 'export': child}, {(0, 0): {'FormID': 'c'}}, land, tmp_path / 'own')
    assert not list((tmp_path / 'own').rglob('*.dds'))


def test_drop_legacy_lod_removes_old_per_plugin_terrain_and_lodsettings(tmp_path):
    """Per-plugin rebuilds drop legacy Meshes/Terrain and LODSettings while keeping unrelated folders."""
    for rel in ('Meshes/Terrain/FNV_WastelandNV/a.btr', 'LODSettings/FNV_WastelandNV.lod', 'Meshes/fnv/keep.nif'):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'x')
    assert drop_legacy_lod(tmp_path) == 2
    assert not (tmp_path / 'Meshes/Terrain').exists() and not (tmp_path / 'LODSettings').exists()
    assert (tmp_path / 'Meshes/fnv/keep.nif').is_file()


def test_bake_quality_presets_scale_textures_and_lod_atlas_resolves_d_normals(tmp_path):
    """vanilla writes 512/256 L4 textures while ultra writes 2048/1024; lod_atlas finds _n.dds for _d.dds and
    packs up to 8192 when sides includes it."""
    plugins, exports = _write_two_plugin_world(tmp_path)
    for quality, d_exp, n_exp in (('vanilla', 512, 256), ('ultra', 2048, 1024)):
        out = tmp_path / f'lod_{quality}'
        LB.bake(plugins, out, exports, bake_objects=False, quality=quality)
        tex_a = Archive(out / 'F3NV - LOD - Textures.ba2')
        d_raw = tex_a.read('textures\\terrain\\fnv_modworld\\fnv_modworld.4.0.0.dds')
        n_raw = tex_a.read('textures\\terrain\\fnv_modworld\\fnv_modworld.4.0.0_msn.dds')
        assert struct.unpack_from('<II', d_raw, 12) == (d_exp, d_exp)
        assert struct.unpack_from('<II', n_raw, 12) == (n_exp, n_exp)
    diff_d = tmp_path / 'rock_d.dds'
    norm_n = tmp_path / 'rock_n.dds'
    _dds(diff_d, (100, 100, 100))
    _dds(norm_n, (128, 128, 255))
    assert lod_atlas._normal_file(diff_d) == norm_n
    assert lod_atlas.pack({'big': (5000, 5000)}, (4096, 8192))[0] == 8192


def test_xesp_parents_and_apply_toggles_stamp_column_17_and_write_json(tmp_path):
    """xesp_parents layers XESP across load order (skipping PlayerRef 0x14); apply_toggles stamps distinct 0x7F
    synthetic ToggleRefIDs into column 17 for same vs opposite enable parents and writes loose JSON."""
    exp_base = tmp_path / 'export' / 'Fallout3.esm'
    exp_base.mkdir(parents=True)
    (exp_base / '_HEADER.txt').write_text('', encoding='utf-8')
    (exp_base / 'REFR.txt').write_text(
        '---RECORD_BEGIN---\nFormID=00010001\nXESP.Reference=0006D4AE\nXESP.Flags=0\n---RECORD_END---\n'
        '---RECORD_BEGIN---\nFormID=00010002\nXESP.Reference=0006D4AE\nXESP.Flags=3\n---RECORD_END---\n'
        '---RECORD_BEGIN---\nFormID=00010003\nXESP.Reference=00000014\nXESP.Flags=0\n---RECORD_END---\n',
        encoding='utf-8')
    exp_patch = tmp_path / 'export' / 'Patch.esp'
    exp_patch.mkdir(parents=True)
    (exp_patch / '_HEADER.txt').write_text('Master[0]=Fallout3.esm\n', encoding='utf-8')
    (exp_patch / 'REFR.txt').write_text(
        '---RECORD_BEGIN---\nFormID=00010002\nXESP.Reference=0006D4AE\nXESP.Flags=1\n---RECORD_END---\n',
        encoding='utf-8')
    base = _plugin(tmp_path / 'base' / 'Fallout3.esm')
    patch = _plugin(tmp_path / 'patch' / 'Patch.esp', masters=('Fallout4.esm', 'Fallout3.esm'))
    exports = {base: exp_base, patch: exp_patch}
    wanted = {('fallout3.esm', 0x10001), ('fallout3.esm', 0x10002), ('fallout3.esm', 0x10003)}
    parents = LB.xesp_parents([base, patch], exports, wanted)
    assert parents == {
        ('fallout3.esm', 0x10001): ('fallout3.esm', 0x6D4AE, False),
        ('fallout3.esm', 0x10002): ('fallout3.esm', 0x6D4AE, True),
    }
    tail = '\t'.join(['00008000', '0', '0', '0', '0', '0', '0', '1', 'S', '00008000', '', 'm', 'l', 'l', '', '']
                     + [''] * 10)
    merged = {('fallout3.esm', 0x10001): tail, ('fallout3.esm', 0x10002): tail, ('fallout3.esm', 0x10003): tail}
    toggles = {}
    rows = LB.apply_toggles(merged, [base, patch], parents, toggles, {'fallout3.esm': 'Fallout3.esm'})
    cols = [row.split('\t') for row in rows]
    assert len(cols[0]) == 27 and cols[0][17].startswith('7F') and cols[1][17].startswith('7F')
    assert cols[0][17] != cols[1][17] and cols[2][17] == ''
    assert toggles[cols[0][17]] == {'plugin': 'Fallout3.esm', 'id': '06D4AE', 'opposite': False}
    assert toggles[cols[1][17]] == {'plugin': 'Fallout3.esm', 'id': '06D4AE', 'opposite': True}
    out = tmp_path / LB.LOD_MOD
    LB._write_toggles(out, toggles)
    loaded = json.loads((out / 'LODSettings' / LB.TOGGLE_FILE).read_text(encoding='utf-8'))
    assert loaded == toggles
    LB._write_toggles(out, {})
    assert not (out / 'LODSettings' / LB.TOGGLE_FILE).exists()
