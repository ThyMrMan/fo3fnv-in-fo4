"""The FO4 asset audit fixes: materials and maps named by their contents, Elric one file at a time, the cache
tags, cache pruning, texture staging, weapon mesh names, Elric keyed without reading a NIF back, and a current
mesh written from its kept files.

See: docs/fork/fo4_tool_audit.md#meshes
"""

import os
import pathlib
import struct
import time
from types import SimpleNamespace

import pytest

from fo4_import.base import ba2_pack as BP
from fo4_import.base import papyrus, pinned_zlib
from fo4_import.base.ba2 import Archive
from fo4_import.base.ba2_textures import dds_info, expand_bgr, write_textures
from fo4_import.base.ba2_write import entry_names, write_general
from fo4_import.base.install import game_language
from fo4_import.nif import bgsm
from fo4_import.nif import convert_static as C
from fo4_import.nif import elric as E
from fo4_import.nif import file as F
from fo4_import.nif import hknp_write as W
from fo4_import.nif.blocks import NONE
from fo4_import.nif.file import NifFile
from fo4_import.nif.hair_mesh import CAST_SHADOWS
from fo4_import.pipeline import code_tag as CT
from fo4_import.pipeline import elric_cache as EC
from fo4_import.pipeline import mesh_cache as MC
from fo4_import.pipeline import work_cache as WC
from fo4_import.spike import statics as ST

DAY = 86400


def test_a_texture_fnv_lacks_is_left_out_of_the_material(tmp_path):
    """A diffuse or normal map missing from FNV's textures goes (FO4 would show it purple); one present stays, and
    a glow map is not checked."""
    (tmp_path / 'textures' / 'a').mkdir(parents=True)
    (tmp_path / 'textures' / 'a' / 'b.dds').write_bytes(b'dds')
    assert C.drawable(['a\\b.dds', 'a\\b_n.dds', 'a\\b_g.dds'], tmp_path) == ['a\\b.dds', '', 'a\\b_g.dds']
    assert C.drawable(['grey.bmp', 'map #164_sampled.nif'], tmp_path) == ['', '']
    assert C.drawable(['grey.bmp'], None) == ['grey.bmp']


def _lit(diffuse='fnv/a.dds', normal='fnv/a_n.dds', decal=False, spec='') -> dict:
    """A BGSM dict with the given diffuse, normal, decal flag and specular map."""
    mat = dict(C.MATERIAL, decal=decal, textures=dict.fromkeys(C.BGSM_TEXTURES, ''))
    mat['textures'].update(diffuse=diffuse, normal=normal, smooth_spec=spec)
    return mat


def test_a_material_path_names_every_field_its_plain_name_leaves_out():
    """The usual normal map (x_n beside x or x_d) adds nothing; another normal, none, a decal or a glossiness each
    give a different path, as lit_material writes it."""
    assert C.lit_tags(_lit()) == '' and C.lit_tags(_lit('fnv/a_d.dds', 'fnv/a_n.dds')) == ''
    tags = [C.lit_tags(m) for m in (_lit(normal='fnv/b_n.dds'), _lit(normal=''), _lit(decal=True),
                                    _lit(spec='fnv/a_s_g60.dds'))]
    assert len(set(tags)) == 4 and '' not in tags
    plain, decal = (C.lit_material(['a.dds', 'a_n.dds'], {}, None, False, d, None).path for d in (False, True))
    assert plain == 'materials\\fnv\\a.bgsm' and decal == 'materials\\fnv\\a_decal.bgsm'


def test_a_spec_map_is_named_for_its_glossiness_and_the_name_reads_back():
    """FNV's default glossiness keeps x_s.dds; any other is in the name and spec_glossiness() returns it exactly."""
    assert C.spec_map_path('textures\\x\\Foo_n.dds') == 'fnv\\x\\foo_s.dds'
    for glossiness in (60.0, 12.5, 0.0, 10.000000149011612):
        path = C.spec_map_path('textures\\x\\foo_n.dds', glossiness)
        assert path != 'fnv\\x\\foo_s.dds' and C.spec_glossiness(path) == glossiness
    assert C.spec_glossiness('fnv\\a_s_gb_s.dds') == C.GLOSSINESS


def test_an_effect_material_names_its_blend_normal_and_env_map():
    """Glass at the usual blend with its own normal map adds nothing; another alpha test or an env map is named."""
    base = dict(C.GLASS_EFFECT, alpha_blend=True, src_blend=6, dst_blend=7, alpha_test=False, alpha_test_ref=0,
                textures={'base': 'fnv/g.dds', 'grayscale': '', 'envmap': '', 'normal': 'fnv/g_n.dds', 'env_mask': ''})
    assert C.effect_tags(base) == ''
    tags = {C.effect_tags(v) for v in (dict(base, alpha_test_ref=60), dict(base, alpha_test=True),
                                       dict(base, textures=dict(base['textures'], envmap='fnv/e.dds')))}
    assert len(tags) == 3 and '' not in tags


def test_a_retextured_material_takes_the_new_diffuse_and_its_tags():
    """A swap keeps the rest of the name; the old normal map, not b's, is named."""
    old, new = _lit(), _lit(diffuse='fnv/b.dds')
    assert C.retextured('materials\\fnv\\a_2s.bgsm', old, new) == f'materials\\fnv\\b_2s{C.lit_tags(new)}.bgsm'
    assert C.lit_tags(new)


def _node(nif: NifFile, collision: int = NONE) -> dict:
    """A root NiNode dict with collision object `collision`."""
    return {'name': nif.string('root'), 'extra': [], 'controller': NONE, 'flags': 0, 'translation': (0.0,) * 3,
            'rotation': C.IDENTITY, 'scale': 1.0, 'collision': collision, 'children': []}


def test_without_havok_renumbers_a_block_after_the_havok_and_refuses_one_it_cannot():
    """A parsed static block after the Havok input moves up with its references; an animation block there raises."""
    nif = NifFile()
    nif.blocks = [('NiNode', _node(nif, 1)), ('bhkCollisionObject', b'raw'), ('BSShaderTextureSet', {'textures': []})]
    nif.blocks[0][1]['extra'] = [2]
    E.without_havok(nif)
    assert [k for k, _ in nif.blocks] == ['NiNode', 'BSShaderTextureSet']
    assert nif.blocks[0][1]['extra'] == [1] and nif.blocks[0][1]['collision'] == NONE
    bad = NifFile()
    bad.blocks = [('NiNode', _node(bad, 1)), ('bhkCollisionObject', b'raw'), ('NiFloatData', {'keys': []})]
    with pytest.raises(ValueError):
        E.without_havok(bad)


def test_a_text_tag_after_the_havok_is_read_and_kept():
    """A NiStringExtraData after the Havok input reads back parsed and moves up with the root's reference to it."""
    nif = NifFile()
    tag = {'name': nif.string('Prn'), 'text': nif.string('Weapon')}
    nif.blocks = [('NiNode', _node(nif, 1)), ('bhkCollisionObject', b'raw'), ('NiStringExtraData', tag)]
    nif.blocks[0][1]['extra'] = [2]
    read = E.without_havok(F.read(F.write(nif)))
    assert read.blocks[1] == ('NiStringExtraData', tag) and read.blocks[0][1]['extra'] == [1]


def test_replace_points_our_physics_at_a_collision_node_after_the_havok():
    """A node added after the Havok input (a terminal's moved root collision) moves up; its new collision object
    names it where it now is."""
    ours = NifFile()
    ours.blocks = [('NiNode', _node(ours)), ('bhkCollisionObject', b'raw'), ('NiNode', _node(ours, 1))]
    ours.blocks[0][1]['children'] = [2]
    W.replace(ours, [('bhkPhysicsSystem', b'sys', [2])])
    assert [k for k, _ in ours.blocks] == ['NiNode', 'NiNode', 'bhkPhysicsSystem', 'bhkNPCollisionObject']
    assert ours.blocks[1][1]['collision'] == 3 and struct.unpack('<iHiI', ours.blocks[3][1])[0] == 1


def test_finished_writes_a_mesh_our_writer_declines_without_havok_and_leaves_a_plain_one(monkeypatch):
    """A Havok NIF our writer does not cover loses its Havok and is not covered; one without Havok is kept as is."""
    monkeypatch.setattr(EC.hknp_write, 'finish', lambda nif: None)
    nif = NifFile()
    nif.blocks = [('NiNode', _node(nif, 1)), ('bhkCollisionObject', b'raw')]
    ok, out = EC.finished(F.write(nif))
    assert not ok and [k for k, _ in F.read(out).blocks] == ['NiNode']
    plain = F.write(NifFile(blocks=[('NiNode', _node(NifFile()))]))
    assert EC.finished(plain) == (True, plain)


def test_without_fo4s_compiler_its_fallback_does_nothing(tmp_path, monkeypatch):
    """With FO4's Papyrus compiler absent (off Windows), it compiles nothing."""
    monkeypatch.setattr(papyrus, 'FO4_COMPILER', tmp_path / 'PapyrusCompiler.exe')
    assert papyrus.compile_folder(tmp_path, tmp_path, '') == ''


def test_code_tag_hashes_a_named_native_extension_and_reads_crlf_as_lf(tmp_path, monkeypatch):
    """A source naming native/dist/<name><suffix> is tagged with its bytes; a CRLF copy of a source keeps the tag;
    an IGNORED edge is not followed."""
    monkeypatch.setattr(CT, 'ROOT', tmp_path)
    monkeypatch.setattr(CT, 'NATIVE', tmp_path / 'native')
    (tmp_path / 'native').mkdir()
    (tmp_path / 'pkg').mkdir()
    extension = tmp_path / 'native' / f'_fake_native{CT.EXT_SUFFIX}'
    extension.write_bytes(b'one')
    (tmp_path / 'pkg' / '__init__.py').write_bytes(b'')
    (tmp_path / 'pkg' / 'other.py').write_bytes(b'X = 1\n')
    source = tmp_path / 'pkg' / 'mod.py'
    source.write_bytes(b"import pkg.other\nNAME = '_fake_native'\n")
    tags = []
    for change in (lambda: None, lambda: source.write_bytes(source.read_bytes().replace(b'\n', b'\r\n')),
                   lambda: extension.write_bytes(b'two')):
        change()
        CT.code_tag.cache_clear()
        tags.append(CT.code_tag('pkg.mod'))
    CT.code_tag.cache_clear()
    assert tags[0] == tags[1] != tags[2]
    monkeypatch.setattr(CT, 'IGNORED', {('pkg.mod', 'pkg.other'): 'nothing'})
    assert 'pkg.other' not in CT.tagged_files('pkg.mod') and extension.name in CT.tagged_files('pkg.mod')


def test_the_mesh_key_covers_the_addon_mapping(tmp_path, monkeypatch):
    """The same NIF with another ADDN mapping converts again; a hit marks its entry used."""
    calls = []
    monkeypatch.setattr(MC, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(MC, 'convert', lambda *a, **_: calls.append(a) or C.Converted(NifFile()))
    nif = tmp_path / 'a.nif'
    nif.write_bytes(b'nif bytes')
    MC.cached_convert(nif, addons={14: 4})
    entry = next(p for p in (tmp_path / 'cache').rglob('*.pkl'))
    os.utime(entry, (time.time() - 30 * DAY,) * 2)
    MC.cached_convert(nif, addons={14: 4})
    MC.cached_convert(nif, addons={14: 5})
    assert len(calls) == 2 and calls[0][4] == {14: 4} and entry.stat().st_mtime > time.time() - DAY


def test_a_used_entry_is_touched_and_prune_drops_only_long_unused_files(tmp_path, monkeypatch):
    """lookup() marks an entry used; prune() deletes files unused for 14 days and keeps the rest, at most once a
    day."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'work')
    monkeypatch.setattr(WC, 'PRUNED', tmp_path / 'pruned')
    WC.store('site', 'fo4_import.pipeline.work_cache', (b'a',), 1)
    used = next(p for p in (tmp_path / 'work').rglob('*') if p.is_file())
    stale, recent = tmp_path / 'work' / 'site' / 'zz' / 'stale', tmp_path / 'elric' / 'recent'
    for path, age in ((used, 30), (stale, 15), (recent, 13)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(path.read_bytes() if path.exists() else b'x')
        os.utime(path, (time.time() - age * DAY,) * 2)
    assert WC.lookup('site', 'fo4_import.pipeline.work_cache', (b'a',)) == 1
    assert WC.prune((tmp_path / 'work', tmp_path / 'elric', tmp_path / 'missing')) == 1
    assert used.exists() and recent.exists() and not stale.exists()
    stale.write_bytes(b'x')
    os.utime(stale, (time.time() - 15 * DAY,) * 2)
    assert WC.prune((tmp_path / 'work',)) == 0 and stale.exists()


def fake_textures(named: dict, archive: pathlib.Path, packs: list) -> None:
    """Texture writer stand-in: log the names packed, write a placeholder `archive`."""
    packs.append(sorted(named))
    archive.write_bytes(str(len(packs)).encode())


def test_a_texture_is_staged_once_per_run_and_not_rewritten_or_repacked_while_current(tmp_path, monkeypatch):
    """A second call this run is skipped; the next run skips a current staged copy and the pack; a staged own
    texture no build wrote is pruned, FaceGen kept; a changed source is written and repacked."""
    packs = []
    monkeypatch.setattr(BP, 'write_textures', lambda named, archive, _kept: fake_textures(named, archive, packs))
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    data, source = tmp_path / 'data', tmp_path / 'src.dds'
    source.write_bytes(b'dds')
    plan = lambda: (f'copy {source.read_bytes()}', lambda target: target.write_bytes(source.read_bytes()))
    face = data / 'Textures' / 'Actors' / 'Character' / 'FaceCustomization' / 'P.esp' / 'x_d.dds'
    stale = BP.staging_root(data) / 'Textures' / 'fnv' / 'old.dds'
    for path in (face, stale):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x')
    assert BP.stage_texture(data, 'fnv\\a.dds', plan) and not BP.stage_texture(data, 'fnv\\a.dds', plan)
    assert BP.pack_textures(data, 'P.esp') == 2 and not stale.exists() and len(packs) == 1
    assert packs[0] == ['Textures/actors/character/facecustomization/p.esp/x_d.dds', 'Textures/fnv/a.dds']
    assert not BP.stage_texture(data, 'fnv\\a.dds', plan)
    assert BP.pack_textures(data, 'P.esp') == 2 and len(packs) == 1
    source.write_bytes(b'new dds')
    assert BP.stage_texture(data, 'fnv\\a.dds', plan) and BP.pack_textures(data, 'P.esp') == 2 and len(packs) == 2
    assert (BP.staging_root(data) / 'Textures' / 'fnv' / 'a.dds').read_bytes() == b'new dds'


def test_a_kept_loose_folder_an_older_build_staged_goes_back_loose_and_is_not_packed(tmp_path, monkeypatch):
    """A LUT an older build staged moves back to the Data folder (a loose copy wins and the staged one goes); the
    pack names neither."""
    packs = []
    monkeypatch.setattr(BP, 'write_textures', lambda named, archive, _kept: fake_textures(named, archive, packs))
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    data = tmp_path / 'data'
    staged = BP.staging_root(data) / 'Textures' / 'Effects' / 'LUTs' / 'FNVClassic'
    loose = data / 'Textures' / 'Effects' / 'LUTs' / 'FNVClassic'
    for path, payload in ((staged / 'a.dds', b'old a'), (staged / 'b.dds', b'old b'), (loose / 'b.dds', b'new b'),
                          (data / 'Textures' / 'fnv' / 'c.dds', b'c')):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    assert BP.pack_textures(data, 'P.esp', ('Effects\\LUTs\\FNVClassic',)) == 1
    assert packs == [['Textures/fnv/c.dds']] and not any(staged.rglob('*.dds'))
    assert (loose / 'a.dds').read_bytes() == b'old a' and (loose / 'b.dds').read_bytes() == b'new b'


def test_loose_sounds_are_staged_and_packed_into_the_voices_archive(tmp_path, monkeypatch):
    """An older build's loose voice moves to the staging folder (others' sounds stay); the staged voice packs
    once as `<plugin> - Voices_<language>.ba2`, a general archive the reader reads back, and not again while
    unchanged; no Main archive is written without other files."""
    packs = []
    monkeypatch.setattr(BP, 'write_general', lambda *a: packs.append(a) or write_general(*a))
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    monkeypatch.setattr(BP, 'game_language', lambda: 'en')
    data = tmp_path / 'data'
    ours, theirs = data / 'Sound' / 'Voice' / 'P.esp' / 'V' / 'a.fuz', data / 'Sound' / 'Voice' / 'O.esp' / 'b.fuz'
    for path in (ours, theirs):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'x')
    assert BP.stage_loose_sounds(data, ('Voice/P.esp',)) == 1 and theirs.exists() and not ours.exists()
    assert (BP.sound_root(data) / 'Sound' / 'Voice' / 'P.esp' / 'V' / 'a.fuz').is_file()
    assert BP.pack_main(data, 'P.esp') == 1 and BP.pack_main(data, 'P.esp') == 1 and len(packs) == 1
    assert Archive(data / 'P - Voices_en.ba2').read('Sound/Voice/P.esp/V/a.fuz') == b'x'
    assert not (data / 'P - Main.ba2').exists()


def test_a_renamed_data_folder_gets_its_sounds_back_without_a_repack(tmp_path, monkeypatch):
    """After the Data folder is renamed (a new, empty staging folder), restore_sounds writes the archived sounds
    back at their packed sizes and times, so pack_main writes neither archive; with a Sound folder it does
    nothing."""
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    monkeypatch.setattr(BP, 'game_language', lambda: 'en')
    data, root = tmp_path / 'data', BP.sound_root(tmp_path / 'data')
    data.mkdir()
    for path, payload in {root / 'Sound/FX/b.xwm': b'fx', root / 'Sound/Voice/P.esp/V/c.fuz': b'v'}.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    BP.pack_main(data, 'P.esp')
    renamed = data.rename(tmp_path / 'renamed')
    assert not (BP.sound_root(renamed) / 'Sound').exists() and BP.restore_sounds(renamed, 'P.esp') == 2
    assert (BP.sound_root(renamed) / 'Sound/Voice/P.esp/V/c.fuz').read_bytes() == b'v'
    packs = []
    monkeypatch.setattr(BP, 'write_general', lambda *a: packs.append(a[1]) or write_general(*a))
    assert BP.pack_main(renamed, 'P.esp') == 2 and packs == [] and BP.restore_sounds(renamed, 'P.esp') == 0


def test_voices_pack_apart_and_stay_untouched_while_unchanged(tmp_path, monkeypatch):
    """Voices go to the voices archive, other sounds and meshes to Main; a changed mesh repacks Main only; a new
    game language replaces the voices archive and drops the old one with its record; drop_packed removes a loose
    voice copy the voices archive holds."""
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    monkeypatch.setattr(BP, 'game_language', lambda: 'en')
    data, root = tmp_path / 'data', BP.sound_root(tmp_path / 'data')
    files = {data / 'Meshes/a.nif': b'mesh', root / 'Sound/FX/b.xwm': b'fx', root / 'Sound/Voice/P.esp/V/c.fuz': b'v'}
    for path, payload in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    assert BP.pack_main(data, 'P.esp') == 3
    main, voices = data / 'P - Main.ba2', data / 'P - Voices_en.ba2'
    assert sorted(Archive(main).entries) == ['meshes\\a.nif', 'sound\\fx\\b.xwm']
    assert sorted(Archive(voices).entries) == ['sound\\voice\\p.esp\\v\\c.fuz']
    voiced = voices.stat().st_mtime_ns
    (data / 'Meshes/a.nif').write_bytes(b'new mesh')
    packs = []
    monkeypatch.setattr(BP, 'write_general', lambda *a: packs.append(a[1]) or write_general(*a))
    assert BP.pack_main(data, 'P.esp') == 3 and packs == [main] and voices.stat().st_mtime_ns == voiced
    monkeypatch.setattr(BP, 'game_language', lambda: 'fr')
    assert BP.pack_main(data, 'P.esp') == 3 and packs == [main, data / 'P - Voices_fr.ba2']
    assert not voices.exists() and not BP.pack_record(voices).exists()
    loose = data / 'Sound/Voice/P.esp/V/c.fuz'
    loose.parent.mkdir(parents=True)
    loose.write_bytes(b'v')
    assert BP.drop_packed(data, 'P.esp') == 2 and not loose.exists()


def test_the_game_language_is_the_install_ini_s(tmp_path):
    """game_language reads sLanguage from the install's Fallout4_Default.ini; 'en' without the ini or the key."""
    (tmp_path / 'fr').mkdir()
    (tmp_path / 'fr' / 'Fallout4_Default.ini').write_text('[General]\nsLanguage=fr\nsIntroSequence=\n')
    (tmp_path / 'none').mkdir()
    (tmp_path / 'none' / 'Fallout4_Default.ini').write_text('[General]\nsIntroSequence=\n')
    assert [game_language(tmp_path / f) for f in ('fr', 'none', 'missing')] == ['fr', 'en', 'en']


def test_meshes_materials_and_scripts_join_the_sounds_in_the_main_archive_and_stay_loose(tmp_path, monkeypatch):
    """pack_main: loose meshes, materials and compiled scripts pack with the staged sounds and stay loose (the build
    reads them); a script folder's other files stay out; one changed mesh repacks, copying the rest out of the old
    archive."""
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    data = tmp_path / 'data'
    files = {'Meshes/fnv/Cup.nif': b'cup', 'Meshes/Actors/Rig/skeleton.nif': b'rig', 'Materials/fnv/a.bgsm': b'm',
             'Scripts/A.pex': b'pex', 'Scripts/compile_state.json': b'{}'}
    for name, payload in files.items():
        (data / name).parent.mkdir(parents=True, exist_ok=True)
        (data / name).write_bytes(payload)
    sound = BP.sound_root(data) / 'Sound' / 'FX' / 'b.xwm'
    sound.parent.mkdir(parents=True)
    sound.write_bytes(b'snd')
    assert BP.pack_main(data, 'P.esm') == 5 and all((data / name).is_file() for name in files)
    read = Archive(data / 'P - Main.ba2')
    assert sorted(read.entries) == ['materials\\fnv\\a.bgsm', 'meshes\\actors\\rig\\skeleton.nif',
                                    'meshes\\fnv\\cup.nif', 'scripts\\a.pex', 'sound\\fx\\b.xwm']
    (data / 'Meshes/fnv/Cup.nif').write_bytes(b'new cup')
    kept = []
    monkeypatch.setattr(BP, 'write_general', lambda *a: kept.append(a[2]) or write_general(*a))
    assert BP.pack_main(data, 'P.esm') == 5 and len(kept[0]) == 4 and 'meshes/fnv/cup.nif' not in kept[0]
    read = Archive(data / 'P - Main.ba2')
    assert read.read('Meshes/fnv/Cup.nif') == b'new cup' and read.read('Sound/FX/b.xwm') == b'snd'


def test_a_general_archive_matches_archive2_and_reuses_unchanged_files(tmp_path):
    """Entries carry Archive2's hashes (measured on its own archive) and fields; a repack copies the files named
    unchanged out of the previous archive (a's old byte, though its loose copy now differs), reads the rest."""
    assert entry_names('Sound/FX/FNV/fx/sfx_boulder_roll_loop.xwm') == (0x26474121, b'xwm\0', 0xE268B1EF)
    root = tmp_path / 'root'
    files = [root / 'Sound' / f'{name}.fuz' for name in 'abcd']
    for i, path in enumerate(files):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes([i]) * (i + 1))
    archive = tmp_path / 'P - Main.ba2'
    named = {path.relative_to(root).as_posix(): path for path in files}
    write_general(named, archive)
    files[2].write_bytes(b'new')
    files[0].write_bytes(b'Z')
    write_general(named, archive, {'sound/a.fuz', 'sound/b.fuz', 'sound/d.fuz'})
    read = Archive(archive)
    assert [read.read(f'Sound/{n}.fuz') for n in 'abcd'] == [b'\0', b'\1\1', b'new', b'\3\3\3\3']


def _dds(fourcc: bytes, width: int, height: int, body: bytes, pixel: tuple = (0,) * 5, dx10: int = 0,
         cube: bool = False) -> bytes:
    """A one-mip DDS: legacy `fourcc` (or raw `pixel` bits and masks when empty, or a DX10 header of `dx10`)."""
    head = bytearray(128)
    head[:4] = b'DDS '
    struct.pack_into('<II', head, 12, height, width)
    head[84:88] = (b'DX10' if dx10 else fourcc).ljust(4, b'\0')
    struct.pack_into('<5I', head, 88, *pixel)
    struct.pack_into('<I', head, 112, 0xFE00 if cube else 0)
    extra = struct.pack('<5I', dx10, 3, 0, 1, 0) if dx10 else b''
    return bytes(head) + extra + body


def test_dds_info_names_the_formats_archive2_writes():
    """FourCC, raw 32-bit masks and DX10 headers give Archive2's DXGI formats; a cube map is flagged; 24-bit BGR
    is stored as opaque B8G8R8A8; a format with no DXGI name is refused."""
    assert dds_info(_dds(b'DXT1', 8, 4, b''))[:5] == (4, 8, 1, 71, 0)
    assert dds_info(_dds(b'', 4, 4, b'', (32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)))[3] == 87
    assert dds_info(_dds(b'', 4, 4, b'', dx10=98, cube=True))[3:] == (98, 1, 148)
    assert dds_info(_dds(b'', 4, 4, b'', (24, 0xFF0000, 0xFF00, 0xFF, 0)))[3] == 87
    assert expand_bgr(b'\1\2\3\4\5\6') == b'\1\2\3\xff\4\5\6\xff'
    with pytest.raises(ValueError):
        dds_info(_dds(b'', 4, 4, b'', (16, 0xF800, 0x7E0, 0x1F, 0)))


def test_a_texture_archive_is_laid_out_as_archive2_writes_it_and_reuses_unchanged_textures(tmp_path):
    """Version 8 DX10, one zlib-6 chunk per texture, tile 8; the reader gives back each texture's pixels; a repack
    copies a texture named unchanged out of the previous archive though its loose copy now differs."""
    root, archive = tmp_path / 'root', tmp_path / 'P - Textures.ba2'
    bodies = {'a': bytes(range(8)), 'b': bytes(range(16, 80))}
    named = {}
    for name, body in bodies.items():
        path = root / 'Textures' / 'fnv' / f'{name}.dds'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_dds(b'DXT1', 4, 4, body) if name == 'a' else
                         _dds(b'', 4, 4, body, (32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000)))
        named[f'Textures/fnv/{name}.dds'] = path
    write_textures(named, archive)
    raw = archive.read_bytes()
    assert raw[:12] == b'BTDX\x08\x00\x00\x00DX10'
    record = struct.unpack_from('<I4sIBBHHHBBBB', raw, 24)
    assert record[1:] == (b'dds\0', record[2], 0, 1, 24, 4, 4, 1, 71, 0, 8)
    assert pinned_zlib.compress(bodies['a'], 6) in raw
    read = Archive(archive)
    assert read.read('Textures/fnv/a.dds').endswith(bodies['a'])
    named['Textures/fnv/a.dds'].write_bytes(_dds(b'DXT1', 4, 4, bytes(8)))
    write_textures(named, archive, {'textures/fnv/a.dds', 'textures/fnv/b.dds'})
    read = Archive(archive)
    assert read.read('Textures/fnv/a.dds').endswith(bodies['a']) and read.read('Textures/fnv/b.dds').endswith(
        bodies['b'])


def test_write_assets_names_a_weapon_mesh_apart_and_keeps_load_doors(tmp_path, monkeypatch):
    """`suffix` names the mesh `<name><suffix>.nif`; a load door is still `<name>load.nif`."""
    names = []
    monkeypatch.setattr(ST, 'cached_files', lambda *a: SimpleNamespace(animatable=True))
    monkeypatch.setattr(ST, 'write_files', lambda root, files, rel, data: names.append(rel) or (rel, None))
    ST.write_assets(tmp_path, 'Weapons\\Knife.nif', tmp_path, {}, animated=False, suffix='_weapon')
    ST.write_assets(tmp_path, 'Doors\\Door.nif', tmp_path, load=True)
    ST.write_assets(tmp_path, 'Clutter\\Cup.nif', tmp_path)
    monkeypatch.setattr(ST, 'unshadowed', lambda files: files)
    ST.write_assets(tmp_path, 'Strip\\Sign.nif', tmp_path, shadows=False)
    assert names == ['weapons\\knife_weapon.nif', 'doors\\doorload.nif', 'clutter\\cup.nif', 'strip\\sign_unshadowed.nif']


def test_an_unshadowed_mesh_casts_no_shadow_and_leaves_the_plain_materials_alone():
    """Each lit shape loses Cast Shadows and names a copy of its material without it; a black fill names none; an
    effect material stays."""
    nif = NifFile()
    names = 'materials\\fnv\\sign.bgsm', C.BLACK_FLAT, ''
    nif.blocks = [('NiNode', _node(nif))]
    nif.blocks += [('BSLightingShaderProperty', C.lighting_shader(nif, name, -1, 0)) for name in names]
    plain = MC.mesh_files(C.Converted(nif, materials={names[0]: dict(_lit(), root_material='')}))
    files = ST.unshadowed(plain._replace(materials=(*plain.materials, ('materials\\fnv\\beam.bgem', b'glow'))))
    made = F.read(files.nif)
    lit = [b for kind, b in made.blocks if kind == 'BSLightingShaderProperty']
    copy = 'materials\\fnv\\sign_unshadowed.bgsm'
    assert [made.strings[b['name']] if b['name'] >= 0 else '' for b in lit] == [copy, '', '']
    assert not any(b['flags1'] & CAST_SHADOWS for b in lit)
    assert [path for path, _ in files.materials] == [copy, 'materials\\fnv\\beam.bgem']
    before, after = (bgsm.read(m.materials[0][1]) for m in (plain, files))
    assert before == {**after, 'cast_shadows': True} and not after['cast_shadows']


def _cup() -> C.Converted:
    """A converted mesh: one root node, one BGSM, the FNV texture textures\\a.dds."""
    nif = NifFile()
    nif.blocks = [('NiNode', _node(nif))]
    return C.Converted(nif, materials={'materials\\fnv\\a.bgsm': dict(_lit(), root_material='')},
                       textures={'textures\\a.dds'})


def test_a_current_mesh_is_written_from_its_kept_files_and_a_file_holding_its_bytes_is_left_alone(tmp_path,
                                                                                                     monkeypatch):
    """Writing an unchanged mesh again neither converts, unpickles nor serializes it, and only touches a material
    already holding its bytes; a NIF Elric rewrote is written again; a changed texture or a pose converts again."""
    for module in (MC, WC):
        monkeypatch.setattr(module, 'CACHE', tmp_path / module.__name__)
    calls, real = [], (F.write, MC.cached_convert)
    monkeypatch.setattr(MC, 'convert', lambda *a, **_: calls.append(a) or _cup())
    export, data = tmp_path / 'export', tmp_path / 'data'
    for rel, payload in (('meshes/clutter/cup.nif', b'fnv nif'), ('textures/a.dds', b'dds')):
        (export / rel).parent.mkdir(parents=True, exist_ok=True)
        (export / rel).write_bytes(payload)
    first = ST.write_assets(export, 'Clutter\\Cup.nif', data)
    nif, material = data / 'Meshes' / first[0], data / 'Materials' / 'fnv' / 'a.bgsm'
    raw = nif.read_bytes()
    nif.write_bytes(b'finished by Elric')
    os.utime(material, (time.time() - 30 * DAY,) * 2)
    monkeypatch.setattr(F, 'write', lambda *a: pytest.fail('serialized again'))
    monkeypatch.setattr(MC, 'cached_convert', lambda *a: pytest.fail('Converted read again'))
    assert ST.write_assets(export, 'Clutter\\Cup.nif', data) == first and nif.read_bytes() == raw
    assert material.stat().st_mtime > time.time() - DAY and len(calls) == 1
    monkeypatch.setattr(F, 'write', real[0])
    monkeypatch.setattr(MC, 'cached_convert', real[1])
    (export / 'textures' / 'a.dds').write_bytes(b'new dds')
    ST.write_assets(export, 'Clutter\\Cup.nif', data)
    ST.write_assets(export, 'Clutter\\Cup.nif', data, {'Cup': ((0.0, 0.0, 1.0), None)}, False, suffix='_weapon')
    assert len(calls) == 3


def test_a_havok_nif_reaches_disk_only_finished_and_an_unchanged_one_is_not_rewritten(tmp_path, monkeypatch):
    """write_mesh() holds a Havok NIF (mesh_bytes() gives it back) and writes nothing; finish() writes it finished;
    a rebuild of the same NIF does not rewrite the file, only touches it; a NIF without Havok is written at once."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(EC.elric, 'has_havok', lambda data: data != b'plain')
    monkeypatch.setattr(EC, 'finished', lambda data: (True, data + b'+'))
    path, plain = tmp_path / 'a.nif', tmp_path / 'b.nif'
    EC.write_mesh(path, b'one')
    assert not path.exists() and EC.mesh_bytes(path) == b'one'
    assert EC.finish([path]) == [] and path.read_bytes() == b'one+'
    os.utime(path, (1, 1))
    EC.write_mesh(path, b'one')
    real = pathlib.Path.write_bytes
    monkeypatch.setattr(pathlib.Path, 'write_bytes', lambda p, d: pytest.fail('rewritten') if p == path else real(p, d))
    assert path.read_bytes() == b'one+' and EC.finish([path]) == [] and path.stat().st_mtime > 1
    monkeypatch.setattr(pathlib.Path, 'write_bytes', real)
    EC.write_mesh(plain, b'plain')
    assert plain.read_bytes() == b'plain'


def test_an_old_staging_folder_moves_out_of_the_data_folder(tmp_path, monkeypatch):
    """<data>/_ba2 moves to the cache on first use, files kept; a later one is dropped when the cache has one."""
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    data = tmp_path / 'mod'
    old = data / BP.STAGING / 'Sound' / 'a.fuz'
    old.parent.mkdir(parents=True)
    old.write_bytes(b'x')
    root = BP.staging_root(data)
    assert not (data / BP.STAGING).exists() and (root / 'Sound' / 'a.fuz').read_bytes() == b'x'
    assert root.is_relative_to(tmp_path / 'cache')
    BP._staging.cache_clear()
    old.parent.mkdir(parents=True)
    assert BP.staging_root(data) == root and not (data / BP.STAGING).exists()


def test_a_build_with_no_sounds_left_deletes_its_old_sound_archives(tmp_path, monkeypatch):
    """A plugin whose staged sounds are all gone (a pack's stale silent lines set aside) loses its old
    `<plugin> - Main.ba2`, voices archive and their records, which would ship those sounds."""
    monkeypatch.setattr(BP, 'STAGING_CACHE', tmp_path / 'cache')
    monkeypatch.setattr(BP, 'game_language', lambda: 'en')
    data = tmp_path / 'data'
    staged = [BP.sound_root(data) / 'Sound' / folder / 'a.xwm' for folder in ('Voice/P.esp/V', 'FX/P')]
    data.mkdir()
    for path in staged:
        path.parent.mkdir(parents=True)
        path.write_bytes(b'x')
    archives = [data / 'P - Main.ba2', data / 'P - Voices_en.ba2']
    assert BP.pack_main(data, 'P.esp') == 2 and all(a.is_file() for a in archives)
    for path in staged:
        path.unlink()
    assert BP.pack_main(data, 'P.esp') == 0
    assert not any(a.exists() or BP.pack_record(a).exists() for a in archives)


def test_a_worldspace_lod_texture_no_longer_written_is_dropped_from_the_staging(tmp_path):
    """_staged_files: an own texture or own worldspace LOD texture this run did not keep goes; one it kept and a
    texture outside both (FaceGen) stay."""
    staged = tmp_path / 'Textures'
    keys = ('fnv/a.dds', 'terrain/fnv_wastelandnv/objects/x.dds', 'terrain/fnv_zion/z.dds', 'actors/facegen/f.dds')
    for key in keys:
        (staged / key).parent.mkdir(parents=True, exist_ok=True)
        (staged / key).write_bytes(b'x')
    kept = BP._staged_files(staged, {'terrain/fnv_zion/z.dds'})
    assert sorted(kept) == ['actors/facegen/f.dds', 'terrain/fnv_zion/z.dds']
