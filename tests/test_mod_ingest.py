"""Mod-archive ingest: layout rule, path safety, routing parity, idempotence.

Everything here builds synthetic archives in a tmp_path, so the whole module
runs in a couple of seconds and needs no real mod on disk.
"""
import os
import struct
import sys
import zipfile
from pathlib import Path

import lz4.frame
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from asset_convert.sources import archive
from asset_convert.sources import bsa_extract
from asset_convert.sources import mod_ingest
from asset_convert.sources import source_registry
from core import plugin_masters
from fo3fnv_export import mods


# ---------------------------------------------------------------------------
#  Helpers
# ---------------------------------------------------------------------------

def _tes4_plugin_bytes(masters=()):
    """A minimal but structurally real TES4 plugin header.

    get_masters_from_binary parses this, so the master-detection test needs it
    to be genuine rather than a stub string.
    """
    sub = b''
    sub += b'HEDR' + struct.pack('<H', 12) + struct.pack('<fiI', 1.0, 0, 1)
    for m in masters:
        raw = m.encode('ascii') + b'\x00'
        sub += b'MAST' + struct.pack('<H', len(raw)) + raw
        sub += b'DATA' + struct.pack('<H', 8) + struct.pack('<Q', 0)
    return b'TES4' + struct.pack('<I', len(sub)) + b'\x00' * 12 + sub


def _zip(path, entries):
    """entries: {member_path: bytes}"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, 'w') as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return path


def _mod_entries(prefix=''):
    """A typical small mod payload under an optional prefix."""
    p = prefix
    return {
        f'{p}MyMod.esp': _tes4_plugin_bytes(),
        f'{p}Meshes/clutter/thing.nif': b'NIF-DATA',
        f'{p}Textures/clutter/thing.dds': b'DDS-DATA',
        f'{p}Sound/fx/noise.wav': b'WAV-DATA',
        f'{p}DistantLOD/Tamriel_0_0.lod': b'LOD-DATA',
        f'{p}readme.txt': b'hello',
    }


# ---------------------------------------------------------------------------
#  1. Layout rule
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('prefix,expect_root', [
    ('', []),                                   # Elsweyr: payload at root
    ('MyMod/Data/', ['MyMod/Data']),            # TWMP: nested Data
    ('A/B/Data/', ['A/B/Data']),                # deeply nested Data
    ('Data/', ['Data']),                        # Data at top level
])
def test_layout_rule(tmp_path, prefix, expect_root):
    arc = _zip(tmp_path / 'mod.zip', _mod_entries(prefix))
    man = mod_ingest.inspect(arc)
    assert man.payload_root == expect_root
    assert man.plugins == ['MyMod.esp']
    assert man.counts.get('meshes') == 1
    assert man.counts.get('textures') == 1


def test_shallowest_data_folder_wins(tmp_path):
    entries = _mod_entries('Data/')
    entries['Docs/Data/notes.txt'] = b'x'
    arc = _zip(tmp_path / 'mod.zip', entries)
    man = mod_ingest.inspect(arc)
    assert man.payload_root == ['Data']
    assert man.ambiguous_data == []


def test_bain_subpackages_are_all_payload_roots(tmp_path):
    """A complex BAIN archive installs every sub-package, in name order.

    Tamriel Data (HD) ships `00 Data Files` and `01 Data Files - Normal Maps`
    and no folder named Data; treating it as archive-root put all 46,863 files
    under `misc/` where no asset stage could see them.
    See: docs/commentary/asset_convert_mod_ingest.md#payload-roots
    """
    arc = _zip(tmp_path / 'mod.zip', {
        '00 Core/MyMod.esp': _tes4_plugin_bytes(),
        '00 Core/Meshes/a.nif': b'N',
        '01 Textures - 4X/Textures/b.dds': b'D',
        'ReadMe-Quests-Guide/readme.txt': b'x',
    })
    man = mod_ingest.inspect(arc)
    assert man.payload_root == ['00 Core', '01 Textures - 4X']
    assert man.plugins == ['MyMod.esp']
    assert man.counts.get('meshes') == 1
    assert man.counts.get('textures') == 1


def test_numbers_do_not_make_a_bain_subpackage(tmp_path):
    """BAIN never parses the numeric prefix; structure alone decides.

    A numbered folder holding only docs is not a sub-package, and an
    unnumbered folder holding a data dir is.
    """
    arc = _zip(tmp_path / 'mod.zip', {
        'Core Files/Meshes/a.nif': b'N',
        '99 Documentation/manual.txt': b'x',
    })
    assert mod_ingest.inspect(arc).payload_root == ['Core Files']


def test_loose_data_at_root_beats_subpackages(tmp_path):
    """A simple package stays simple even beside a would-be sub-package."""
    arc = _zip(tmp_path / 'mod.zip', {
        'MyMod.esp': _tes4_plugin_bytes(),
        'Meshes/a.nif': b'N',
        '01 Optional/Textures/b.dds': b'D',
    })
    assert mod_ingest.inspect(arc).payload_root == []


def test_equal_depth_data_folders_reported_ambiguous(tmp_path):
    entries = {
        'A/Data/MyMod.esp': _tes4_plugin_bytes(),
        'A/Data/Meshes/a.nif': b'N',
        'B/Data/Other.esp': _tes4_plugin_bytes(),
    }
    arc = _zip(tmp_path / 'mod.zip', entries)
    man = mod_ingest.inspect(arc)
    assert len(man.ambiguous_data) == 2


def test_archive_without_plugin_is_accepted_as_asset_only(tmp_path):
    """A texture replacer has no plugin and is still perfectly convertible."""
    arc = _zip(tmp_path / 'tex.zip', {'Textures/a.dds': b'D'})
    man = mod_ingest.inspect(arc)
    assert man.plugins == []
    assert man.asset_only is True
    assert man.counts.get('textures') == 1


# ---------------------------------------------------------------------------
#  2. Path traversal
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('bad', [
    '../../evil.dll',
    'foo/../../evil.dll',
    '/abs/evil.dll',
    'C:/evil.dll',
    'C:evil.dll',
    '//server/share/evil.dll',
    '..\\..\\evil.dll',
])
def test_unsafe_paths_rejected(bad):
    with pytest.raises(archive.UnsafeMemberError):
        archive.safe_relpath(bad)


@pytest.mark.parametrize('good,want', [
    ('Data/meshes/a.nif', 'Data/meshes/a.nif'),
    ('a\\b\\c.nif', 'a/b/c.nif'),
    ('./x/./y.nif', 'x/y.nif'),
    ('a/b/../c.nif', 'a/c.nif'),
])
def test_safe_paths_normalized(good, want):
    """safe_relpath returns the forward-slashed, dot-collapsed relative path."""
    assert archive.safe_relpath(good) == want


def test_safe_join_stays_inside_destination(tmp_path):
    with pytest.raises(archive.UnsafeMemberError):
        archive.safe_join(tmp_path, '../escape.txt')
    inside = archive.safe_join(tmp_path, 'a/b.txt')
    assert tmp_path.resolve() in inside.parents


def test_traversal_member_never_written(tmp_path):
    """A hostile member must not appear anywhere, inside or outside dest."""
    arc = tmp_path / 'evil.zip'
    with zipfile.ZipFile(arc, 'w') as zf:
        zf.writestr('MyMod.esp', _tes4_plugin_bytes())
        zf.writestr('Meshes/ok.nif', b'OK')
        zf.writestr('../../evil.dll', b'PWNED')
    dest = tmp_path / 'out'
    archive.extract_all(arc, dest)
    assert not (tmp_path.parent / 'evil.dll').exists()
    assert not list(dest.rglob('evil.dll'))
    assert (dest / 'Meshes' / 'ok.nif').is_file()


# ---------------------------------------------------------------------------
#  3. Category routing parity with the BSA extractor
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('path,expect', [
    (r'meshes\architecture\a.nif', 'meshes/architecture/a.nif'),
    (r'Meshes\Landscape\LOD\60.nif', 'meshes/Landscape/LOD/60.nif'),
    (r'MESHES\x.nif', 'meshes/x.nif'),
    (r'Textures\LandscapeLOD\g.dds', 'textures/LandscapeLOD/g.dds'),
    (r'sound\voice\a.mp3', 'sound/voice/a.mp3'),
    (r'trees\tree.spt', 'trees/tree.spt'),
    (r'DistantLOD\Tamriel_0_0.lod', 'misc/DistantLOD/Tamriel_0_0.lod'),
    (r'meshesnotacat\x.nif', 'misc/meshesnotacat/x.nif'),
])
def test_categorize_matches_bsa_layout(path, expect):
    assert bsa_extract.categorize(path) == expect


def test_lip_files_kept_like_bsa(tmp_path, capsys):
    """A mod's .lip lands beside its recordings, as BSA extraction keeps them (Fallout 4 reuses them)."""
    entries = _mod_entries()
    entries['Sound/voice/line.lip'] = b'LIP'
    arc = _zip(tmp_path / 'mod.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)
    assert (source_registry.asset_root(export, 'MyMod.esp') / 'sound' / 'voice' / 'line.lip').read_bytes() == b'LIP'
    assert (source_registry.asset_root(export, 'MyMod.esp')
            / 'sound' / 'fx' / 'noise.wav').is_file()


# ---------------------------------------------------------------------------
#  4. Ingest end to end
# ---------------------------------------------------------------------------

def test_ingest_produces_bsa_shaped_tree(tmp_path):
    arc = _zip(tmp_path / 'mod.zip', _mod_entries('MyMod/Data/'))
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)

    root = source_registry.asset_root(export, 'MyMod.esp')
    assert (root / 'meshes' / 'clutter' / 'thing.nif').read_bytes() == b'NIF-DATA'
    assert (root / 'textures' / 'clutter' / 'thing.dds').read_bytes() == b'DDS-DATA'
    assert (root / 'sound' / 'fx' / 'noise.wav').is_file()
    assert (root / 'misc' / 'DistantLOD' / 'Tamriel_0_0.lod').is_file()
    # The plugin binary is kept out of the asset tree.
    assert (root / '_source' / 'MyMod.esp').is_file()
    assert not (root / 'meshes' / 'MyMod.esp').exists()


def test_registry_records_and_resolves(tmp_path):
    arc = _zip(tmp_path / 'mod.zip', _mod_entries())
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)

    entry = source_registry.get(export, 'MyMod.esp')
    assert entry and entry['kind'] == 'archive'
    assert entry['payload_root'] == []
    binary = source_registry.plugin_binary(export, 'MyMod.esp')
    assert binary and binary.is_file()
    assert source_registry.get(export, 'mymod.esp') is not None
    assert list(source_registry.load(export)['sources']) == ['MyMod.esp']


def test_unregistered_plugin_resolves_to_none(tmp_path):
    """The additive guarantee: an empty registry changes nothing."""
    export = tmp_path / 'export'
    export.mkdir()
    assert source_registry.get(export, 'Oblivion.esm') is None
    assert source_registry.plugin_binary(export, 'Oblivion.esm') is None
    assert not source_registry.load(export).get('sources')


def test_ingest_is_idempotent(tmp_path):
    arc = _zip(tmp_path / 'mod.zip', _mod_entries())
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)
    nif = (source_registry.asset_root(export, 'MyMod.esp')
           / 'meshes' / 'clutter' / 'thing.nif')
    stamp = nif.stat().st_mtime_ns

    res = mod_ingest.ingest(arc, export, log=lambda *a: None)
    assert res['MyMod.esp']['cached'] is True
    assert nif.stat().st_mtime_ns == stamp


def test_multiple_plugins_share_one_payload(tmp_path):
    entries = _mod_entries('TWMP/Data/')
    entries['TWMP/Data/MapMarkers.esp'] = _tes4_plugin_bytes()
    arc = _zip(tmp_path / 'twmp.zip', entries)
    export = tmp_path / 'export'
    res = mod_ingest.ingest(arc, export, log=lambda *a: None)

    assert set(res) == {'MyMod.esp', 'MapMarkers.esp'}

    # ONE asset tree, shared -- not a copy or a hard-link farm per plugin.
    roots = {source_registry.asset_root(export, n)
             for n in ('MyMod.esp', 'MapMarkers.esp')}
    assert len(roots) == 1
    root = roots.pop()
    assert (root / 'meshes' / 'clutter' / 'thing.nif').is_file()

    # The payload exists exactly once on disk.
    assert len(list(export.rglob('meshes/clutter/thing.nif'))) == 1

    # Both binaries live in that one tree's _source/, and each plugin keeps
    # its own identity.
    for name in ('MyMod.esp', 'MapMarkers.esp'):
        assert (root / '_source' / name).is_file()
        assert source_registry.record_dir(export, name) == root / name

    gids = {source_registry.get(export, n)['group_id']
            for n in ('MyMod.esp', 'MapMarkers.esp')}
    assert len(gids) == 1

    # group_plugins records the whole archive, so a later partial import
    # cannot silently disagree with a full one.
    for name in ('MyMod.esp', 'MapMarkers.esp'):
        assert set(source_registry.get(export, name)['group_plugins']) == {
            'MyMod.esp', 'MapMarkers.esp'}


@pytest.mark.parametrize('spelling', [
    'MyMod.esp',                       # payload-relative (what inspect lists)
    'TWMP/Data/MyMod.esp',             # full archive path (what a user types)
    'TWMP\\Data\\MyMod.esp',           # ...with Windows separators
    'mymod.esp',                       # bare name, wrong case
])
def test_plugin_member_accepts_any_spelling(tmp_path, spelling):
    """--plugin-member must not fail on a technicality: the path a listing
    prints and the path inspect stores differ by the payload root."""
    entries = _mod_entries('TWMP/Data/')
    entries['TWMP/Data/Other.esp'] = _tes4_plugin_bytes()
    arc = _zip(tmp_path / 'twmp.zip', entries)
    export = tmp_path / 'export'
    res = mod_ingest.ingest(arc, export, plugin_members=[spelling],
                            log=lambda *a: None)
    assert set(res) == {'MyMod.esp'}


def test_unknown_plugin_member_lists_alternatives(tmp_path):
    arc = _zip(tmp_path / 'mod.zip', _mod_entries())
    with pytest.raises(mod_ingest.IngestError, match='available: MyMod.esp'):
        mod_ingest.ingest(arc, tmp_path / 'export',
                          plugin_members=['NotHere.esp'],
                          log=lambda *a: None)


def test_loose_files_win_over_bsa(tmp_path):
    """The engine's own precedence rule."""
    bsa = _make_bsa(tmp_path / 'MyMod.bsa',
                    {r'meshes\clutter\thing.nif': b'FROM-BSA',
                     r'meshes\only\in\bsa.nif': b'BSA-ONLY'})
    entries = {
        'MyMod.esp': _tes4_plugin_bytes(),
        'MyMod.bsa': bsa.read_bytes(),
        'Meshes/clutter/thing.nif': b'FROM-LOOSE',
    }
    arc = _zip(tmp_path / 'mod.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)

    root = source_registry.asset_root(export, 'MyMod.esp')
    assert (root / 'meshes' / 'clutter' / 'thing.nif').read_bytes() == b'FROM-LOOSE'
    # ...and BSA-only content still survives.
    assert (root / 'meshes' / 'only' / 'in' / 'bsa.nif').read_bytes() == b'BSA-ONLY'


def test_nested_archive_is_ingested(tmp_path):
    inner = _zip(tmp_path / 'inner.zip',
                 {'Meshes/nested/deep.nif': b'NESTED'})
    entries = _mod_entries()
    entries['inner.zip'] = inner.read_bytes()
    arc = _zip(tmp_path / 'outer.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)

    root = source_registry.asset_root(export, 'MyMod.esp')
    assert (root / 'meshes' / 'nested' / 'deep.nif').read_bytes() == b'NESTED'
    assert (root / 'meshes' / 'clutter' / 'thing.nif').is_file()
    assert not list(root.rglob('inner.zip'))


def test_outer_archive_wins_over_nested(tmp_path):
    inner = _zip(tmp_path / 'inner.zip',
                 {'Meshes/clutter/thing.nif': b'FROM-NESTED'})
    entries = _mod_entries()
    entries['inner.zip'] = inner.read_bytes()
    arc = _zip(tmp_path / 'outer.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)
    thing = (source_registry.asset_root(export, 'MyMod.esp')
             / 'meshes' / 'clutter' / 'thing.nif')
    assert thing.read_bytes() == b'NIF-DATA'


def test_folder_import(tmp_path):
    src = tmp_path / 'ExtractedMod'
    for name, data in _mod_entries('Data/').items():
        p = src / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    export = tmp_path / 'export'
    mod_ingest.ingest(src, export, log=lambda *a: None)

    root = source_registry.asset_root(export, 'MyMod.esp')
    assert (root / 'meshes' / 'clutter' / 'thing.nif').is_file()
    assert source_registry.get(export, 'MyMod.esp')['kind'] == 'folder'


def test_reingest_uses_retained_archive(tmp_path):
    arc = _zip(tmp_path / 'mod.zip', _mod_entries())
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)

    # The original download disappears; re-import must still work.
    arc.unlink()
    assert source_registry.retained_archive(export, 'MyMod.esp') is not None
    res = mod_ingest.reingest('MyMod.esp', export, log=lambda *a: None,
                              force=True)
    assert res['MyMod.esp']['cached'] is False
    assert (source_registry.asset_root(export, 'MyMod.esp')
            / 'meshes' / 'clutter' / 'thing.nif').is_file()


def test_secondary_plugin_can_reingest(tmp_path):
    """Only ONE archive copy is kept, under the primary plugin -- a secondary
    plugin must still resolve it, or re-running it reports the archive gone."""
    entries = _mod_entries('TWMP/Data/')
    entries['TWMP/Data/MapMarkers.esp'] = _tes4_plugin_bytes()
    arc = _zip(tmp_path / 'twmp.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)
    arc.unlink()

    for name in ('MyMod.esp', 'MapMarkers.esp'):
        assert source_registry.retained_archive(export, name) is not None
    res = mod_ingest.reingest('MapMarkers.esp', export,
                              log=lambda *a: None, force=True)
    assert set(res) == {'MyMod.esp', 'MapMarkers.esp'}


def test_label_prefers_folder_when_filename_uninformative(tmp_path):
    """'Skyrim esp-40005-0-1.rar' must not become the label 'Skyrim esp'."""
    arc = _zip(tmp_path / 'Skyrim esp-40005-0-1.zip',
               _mod_entries('TWMP_Skyrim/Data/'))
    assert mod_ingest.inspect(arc).label == 'TWMP_Skyrim'

    named = _zip(tmp_path / 'Elsweyr Anequina-25023-March-2014-15617.zip',
                 _mod_entries())
    assert mod_ingest.inspect(named).label == 'Elsweyr Anequina'


def test_remove_deletes_tree_and_entry(tmp_path):
    arc = _zip(tmp_path / 'mod.zip', _mod_entries())
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)
    root = source_registry.asset_root(export, 'MyMod.esp')
    assert mod_ingest.remove('MyMod.esp', export, log=lambda *a: None)
    assert not root.exists()
    assert source_registry.get(export, 'MyMod.esp') is None


# ---------------------------------------------------------------------------
#  Asset-only mods (texture/mesh replacers, resource packs -- no plugin)
# ---------------------------------------------------------------------------

def _asset_only_entries(prefix=''):
    return {
        f'{prefix}Meshes/clutter/thing.nif': b'NIF',
        f'{prefix}Textures/clutter/thing.dds': b'DDS',
        f'{prefix}Trees/pine.spt': b'SPT',
        f'{prefix}readme.txt': b'hi',
    }


def test_asset_only_archive_imports(tmp_path):
    """A mod with no plugin is still a mod (Tamriel Landscape Pack = one BSA
    of 2,018 meshes/textures/trees, zero plugins)."""
    arc = _zip(tmp_path / 'Landscape Pack.zip', _asset_only_entries('data/'))
    export = tmp_path / 'export'
    res = mod_ingest.ingest(arc, export, log=lambda *a: None)

    name = next(iter(res))
    assert (export / name / 'meshes' / 'clutter' / 'thing.nif').is_file()
    assert (export / name / 'textures' / 'clutter' / 'thing.dds').is_file()
    assert (export / name / 'trees' / 'pine.spt').is_file()

    entry = source_registry.get(export, name)
    assert entry['plugin'] == ''
    assert entry['group_plugins'] == []
    caps = entry['capabilities']
    assert caps['plugin'] is False
    assert caps['meshes'] and caps['textures'] and caps['trees']
    assert caps['sound'] is False


def test_asset_only_bsa_only_archive(tmp_path):
    """The real shape: a `data/` folder holding nothing but a BSA."""
    bsa = _make_bsa(tmp_path / 'Pack.bsa',
                    {r'meshes\rock.nif': b'NIF',
                     r'textures\rock.dds': b'DDS'})
    arc = _zip(tmp_path / 'pack.zip', {'data/Pack.bsa': bsa.read_bytes()})
    export = tmp_path / 'export'
    res = mod_ingest.ingest(arc, export, log=lambda *a: None)

    name = next(iter(res))
    assert (export / name / 'meshes' / 'rock.nif').read_bytes() == b'NIF'
    assert (export / name / 'textures' / 'rock.dds').read_bytes() == b'DDS'
    # Counts come from the finished tree, so BSA content is included.
    assert sum(source_registry.get(export, name)['counts'].values()) == 2


def test_asset_only_reingest(tmp_path):
    arc = _zip(tmp_path / 'pack.zip', _asset_only_entries())
    export = tmp_path / 'export'
    res = mod_ingest.ingest(arc, export, log=lambda *a: None)
    name = next(iter(res))
    arc.unlink()
    again = mod_ingest.reingest(name, export, log=lambda *a: None, force=True)
    assert name in again
    assert (export / name / 'meshes' / 'clutter' / 'thing.nif').is_file()


def test_truly_empty_archive_still_rejected(tmp_path):
    arc = _zip(tmp_path / 'empty.zip', {'readme.txt': b'nothing here'})
    with pytest.raises(mod_ingest.IngestError, match='no plugin and no assets'):
        mod_ingest.inspect(arc)


def test_label_drops_packaging_suffix(tmp_path):
    """'Tamriel Landscape Pack bsa -36887-1.rar' -> 'Tamriel Landscape Pack'."""
    arc = _zip(tmp_path / 'Tamriel Landscape Pack bsa -36887-1.zip',
               _asset_only_entries('data/'))
    assert mod_ingest.inspect(arc).label == 'Tamriel Landscape Pack'


# ---------------------------------------------------------------------------
#  Unified sources: game folders and imported mods are the same concept
# ---------------------------------------------------------------------------


def test_directory_label_names_the_install_not_data(tmp_path):
    """Two folders both called 'Data' must not both read as 'Data'."""
    assert source_registry.label_for_directory(
        "D:/Other Games/Nehrim At Fate's Edge/Data") == "Nehrim At Fate's Edge"
    assert source_registry.label_for_directory(
        'C:/Steam/common/Oblivion/Data') == 'Oblivion'
    assert source_registry.label_for_directory(
        'D:/Games/Oblivion/Data/') == 'Oblivion'


# ---------------------------------------------------------------------------
#  BSA builder (mirrors the layout bsa_extract.read_bsa_directory reads)
# ---------------------------------------------------------------------------

def _bsa_hash(name):
    """Bethesda's BSA name hash. Only uniqueness matters to the reader here."""
    name = name.lower()
    root, ext = os.path.splitext(name)
    if not root:
        root, ext = ext, ''
    low = bytes(root, 'latin-1')
    h1 = 0
    if low:
        h1 = (low[-1] | ((low[-2] << 8) if len(low) > 2 else 0)
              | (len(low) << 16) | (low[0] << 24))
    h2 = 0
    for c in low[1:-2] if len(low) > 3 else b'':
        h2 = (h2 * 0x1003F + c) & 0xFFFFFFFF
    for c in bytes(ext, 'latin-1'):
        h2 = (h2 * 0x1003F + c) & 0xFFFFFFFF
    return ((h2 & 0xFFFFFFFF) << 32) | (h1 & 0xFFFFFFFF)


def _make_bsa(path, files, version=103, compress=False):
    """Write a v103 or v105 BSA of `files`; `compress` stores each file LZ4-framed."""
    by_folder = {}
    for full, data in files.items():
        folder, _, fname = full.replace('/', '\\').rpartition('\\')
        if compress:
            data = struct.pack('<I', len(data)) + lz4.frame.compress(data)
        by_folder.setdefault(folder, []).append((fname, data))
    folders = sorted(by_folder)
    record_size = 24 if version >= 105 else 16
    name_block = b''.join(
        bytes(fn, 'latin-1') + b'\x00'
        for f in folders for fn, _ in sorted(by_folder[f]))
    folder_blocks = sum(2 + len(f) + len(by_folder[f]) * 16 for f in folders)
    offset = 36 + len(folders) * record_size + folder_blocks + len(name_block)

    out = bytearray(b'BSA\x00')
    out += struct.pack('<8I', version, 36, 0x0003 | (0x0004 if compress else 0),
                       len(folders), len(files), sum(len(f) + 1 for f in folders),
                       len(name_block), 0)
    for f in folders:
        out += struct.pack('<QII', _bsa_hash(f), len(by_folder[f]), 0)
        out += b'\x00' * (record_size - 16)
    payload = bytearray()
    for f in folders:
        raw = bytes(f, 'latin-1') + b'\x00'
        out += bytes([len(raw)]) + raw
        for fn, data in sorted(by_folder[f]):
            out += struct.pack('<QII', _bsa_hash(fn), len(data), offset)
            offset += len(data)
            payload += data
    path.write_bytes(bytes(out + name_block + payload))
    return path


@pytest.mark.parametrize('version, compress', [(103, False), (105, False), (105, True)])
def test_iter_bsa_reads_every_version(tmp_path, version, compress):
    """v105's 24-byte folder records and LZ4 payloads read back like v103's."""
    files = {r'meshes\a\one.nif': b'ONE' * 50, r'textures\b\two.dds': b'TWO' * 70}
    bsa = _make_bsa(tmp_path / 'x.bsa', files, version, compress)
    assert dict(bsa_extract.iter_bsa(bsa)) == files


# ---------------------------------------------------------------------------
#  Group folders and the output-side scanners
# ---------------------------------------------------------------------------


def test_removing_one_plugin_keeps_the_shared_assets(tmp_path):
    """Deleting one of three plugins must not delete the other two's meshes."""
    entries = _mod_entries('TWMP/Data/')
    entries['TWMP/Data/MapMarkers.esp'] = _tes4_plugin_bytes()
    arc = _zip(tmp_path / 'twmp.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)
    root = source_registry.asset_root(export, 'MyMod.esp')

    assert mod_ingest.remove('MapMarkers.esp', export, log=lambda *a: None)
    assert (root / 'meshes' / 'clutter' / 'thing.nif').is_file()
    assert (root / '_source' / 'MyMod.esp').is_file()
    assert not (root / '_source' / 'MapMarkers.esp').exists()
    assert source_registry.get(export, 'MyMod.esp') is not None

    # The last one out takes the tree with it.
    assert mod_ingest.remove('MyMod.esp', export, log=lambda *a: None)
    assert not root.exists()


# ---------------------------------------------------------------------------
#  The migration tool agrees with the resolver
# ---------------------------------------------------------------------------


def test_shared_counts_land_on_every_group_member(tmp_path):
    """`counts` describes the shared tree, so a partial import must not leave
    siblings reading zero -- that made --list-mods show one plugin's files."""
    entries = _mod_entries('TWMP/Data/')
    entries['TWMP/Data/MapMarkers.esp'] = _tes4_plugin_bytes()
    arc = _zip(tmp_path / 'twmp.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)

    totals = {n: sum((source_registry.get(export, n) or {}).get('counts', {})
                     .values())
              for n in ('MyMod.esp', 'MapMarkers.esp')}
    assert totals['MyMod.esp'] > 0
    assert totals['MyMod.esp'] == totals['MapMarkers.esp']


def test_a_master_inside_a_group_folder_still_resolves(tmp_path):
    """A plugin can master an imported mod's ESM.

    Masters used to resolve as sibling directories under export/. Once an
    imported mod's plugins moved into their mod's shared folder, every such
    master read as MISSING -- the importer warned "master export not found" and
    diffed the overrides against nothing, which is this project's classic
    silent-failure mode.
    """
    import os
    from core.plugin_masters import export_root, master_export_dir

    # A two-plugin mod, so its members nest inside the group folder.
    entries = _mod_entries('TWMP/Data/')
    entries['TWMP/Data/MapMarkers.esp'] = _tes4_plugin_bytes()
    arc = _zip(tmp_path / 'twmp.zip', entries)
    export = tmp_path / 'export'
    mod_ingest.ingest(arc, export, log=lambda *a: None)

    # Give the master a record dump, as an export would.
    rec = source_registry.record_dir(export, 'MyMod.esp')
    rec.mkdir(parents=True, exist_ok=True)
    (rec / '_HEADER.txt').write_text('', encoding='utf-8')

    # From a top-level plugin's record dir AND from a nested one, the master
    # must be found.
    for start in (export / 'Oblivion.esm',
                  source_registry.record_dir(export, 'MapMarkers.esp')):
        root = export_root(str(start))
        assert os.path.isfile(os.path.join(root, 'sources.json')), start
        found = master_export_dir(root, 'MyMod.esp')
        assert os.path.isdir(found), f'{start}: master not found at {found}'


# ---------------------------------------------------------------------------
#  Several downloads of one mod, and two mods with one name
# ---------------------------------------------------------------------------

def test_an_installed_root_beats_an_option_folder(tmp_path):
    """The files at the top are the mod, not the option folders below them."""
    arc = _zip(tmp_path / 'mod.zip', {'textures/a.dds': b'D', 'Darker/Data/textures/a.dds': b'X'})
    assert mod_ingest.inspect(arc).payload_root == []


def _folder(root, files):
    """Folder `root` holding `files` ({path: bytes})."""
    for name, data in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    return root


def test_a_patch_is_laid_over_its_main_file(tmp_path):
    """Main file and patch import as one mod: every file kept, the patch's own winning, each by its own layout."""
    main = _folder(tmp_path / 'Vault 691-19433-v1', {'V.esm': _tes4_plugin_bytes(), 'meshes/a.nif': b'A',
                                                     'textures/t.dds': b'OLD'})
    patch = _zip(tmp_path / 'Vault 691 Scrubbed-25283.zip', {
        'Data/V.esm': _tes4_plugin_bytes(('Fallout3.esm',)), 'Data/textures/t.dds': b'NEW'})
    exp = tmp_path / 'export'
    mod_ingest.ingest_stack([main, patch], exp, log=lambda *a: None)
    root = source_registry.asset_root(exp, 'V.esm')
    assert root.name == 'Vault 691'
    assert ((root / 'meshes/a.nif').read_bytes(), (root / 'textures/t.dds').read_bytes()) == (b'A', b'NEW')
    assert source_registry.plugin_binary(exp, 'V.esm').read_bytes() == _tes4_plugin_bytes(('Fallout3.esm',))
    (main / 'meshes/a.nif').write_bytes(b'AGAIN')
    mod_ingest.reingest('V.esm', exp, log=lambda *a: None)
    assert (root / 'meshes/a.nif').read_bytes() == b'AGAIN'
    assert source_registry.get(exp, 'V.esm')['stacked'] == [str(main), str(patch)]


@pytest.mark.parametrize('patched', (False, True))
def test_a_plugin_left_out_stays_out_when_imported_again(tmp_path, patched):
    """One download or several: the option not picked is not registered, and the records keep their folder."""
    exp = tmp_path / 'export'
    main = _zip(tmp_path / 'Guns.zip', {name: _tes4_plugin_bytes() for name in ('Guns.esp', 'Option.esp')})
    sources = [main, _zip(tmp_path / 'Guns Patch.zip', {'textures/t.dds': b'NEW'})] if patched else [main]
    mod_ingest.ingest_stack(sources, exp, log=lambda *a: None, plugin_members=['Guns.esp']) if patched else         mod_ingest.ingest(main, exp, log=lambda *a: None, plugin_members=['Guns.esp'])
    records = source_registry.record_dir(exp, 'Guns.esp')
    again = mod_ingest.reingest('Guns.esp', exp, log=lambda *a: None, force=True)
    assert (list(again), source_registry.get(exp, 'Option.esp')) == (['Guns.esp'], None)
    assert source_registry.record_dir(exp, 'Guns.esp') == records


def test_two_mods_of_one_name_keep_their_own_files(tmp_path):
    """The second gets a folder of its own, at every import; an update sharing a plugin keeps the folder."""
    exp = tmp_path / 'export'
    exp.mkdir()
    first = _folder(tmp_path / 'nv/Goodies', {'Goodies.esp': _tes4_plugin_bytes(), 'meshes/a.nif': b'NV'})
    other = _folder(tmp_path / 'fo3/Goodies-25239', {'Goodies.esm': _tes4_plugin_bytes(), 'meshes/a.nif': b'FO3'})
    for source in (first, other, other, first):
        assert mods.import_source([str(source)], str(exp), None, True) == 0
    mod_ingest.reingest('Goodies.esm', exp, log=lambda *a: None, force=True)
    names = [source_registry.asset_root(exp, plugin) for plugin in ('Goodies.esp', 'Goodies.esm')]
    assert [root.name for root in names] == ['Goodies', 'Goodies (Goodies.esm)']
    assert [(root / 'meshes/a.nif').read_bytes() for root in names] == [b'NV', b'FO3']


# ---------------------------------------------------------------------------
#  Mods with only script files
# ---------------------------------------------------------------------------

def _script_mod(root, name, text):
    """A mod folder `root/name` holding one ScriptRunner file."""
    return _folder(root / name, {'NVSE/Plugins/Scripts/gr_Start.txt': text.encode()})


def _exported(export, plugin, *editor_ids):
    """An export of `plugin` with records named `editor_ids`."""
    (export / plugin).mkdir(parents=True)
    (export / plugin / 'NPC_.txt').write_text(''.join(f'EditorID={e}\n' for e in editor_ids))


def test_a_mod_of_only_scripts_gets_a_plugin(tmp_path):
    """It masters the game and the DLC its code names (not its comments, its strings or a one-letter EditorID)."""
    export = tmp_path / 'export'
    _exported(export, 'FalloutNV.esm', 'Player', 'Shared')
    _exported(export, 'OldWorldBlues.esm', 'NVDLC03Doctor', 'z', 'Shared')
    _exported(export, 'DeadMoney.esm', 'NVDLC01Dean')
    text = 'set z to Shared\nNVDLC03Doctor.Kill ; NVDLC01Dean\nprint "NVDLC01Dean"\n'
    mod = _script_mod(tmp_path, 'Unique Doctors', text)
    assert list(mod_ingest.ingest(mod, export, log=lambda *_: None)) == ['Unique Doctors.esp']
    binary = source_registry.plugin_binary(export, 'Unique Doctors.esp')
    assert plugin_masters.get_masters_from_binary(str(binary)) == ['FalloutNV.esm', 'OldWorldBlues.esm']
    assert source_registry.record_dir(export, 'Unique Doctors.esp') == export / 'Unique Doctors'
    assert (export / 'Unique Doctors' / 'misc' / 'nvse' / 'plugins' / 'scripts').is_dir()
    assert mod_ingest.ingest(mod, export, log=lambda *_: None) == {'Unique Doctors.esp': {'cached': True}}
    assert not mod_ingest.reingest('Unique Doctors.esp', export, log=lambda *_: None, force=True)['Unique Doctors.esp']['cached']


def test_a_mod_of_only_scripts_loses_its_old_entry_without_a_plugin(tmp_path):
    """Imported as assets only by an earlier version, it is listed once, under its plugin."""
    export = tmp_path / 'export'
    mod = _script_mod(tmp_path, 'Doctors', 'Player.Kill')
    source_registry.put(export, 'Doctors', {'plugin': '', 'group_label': 'Doctors', 'group_plugins': []})
    mod_ingest.ingest(mod, export, log=lambda *_: None)
    assert [row[2] for row in source_registry.groups(export)] == [['Doctors.esp']]


def test_a_script_mod_does_not_take_the_folder_of_a_mod_with_its_name(tmp_path):
    """An add-on of only scripts named as an imported mod with a plugin is told apart; importing it again is not."""
    export = tmp_path / 'export'
    main = _folder(tmp_path / 'a' / 'Goodies', {'Goodies.esp': _tes4_plugin_bytes()})
    mod_ingest.ingest(main, export, log=lambda *_: None)
    man = mod_ingest.inspect(_script_mod(tmp_path / 'b', 'Goodies', 'Player.Kill'))
    assert mod_ingest.own_label(man, export) == 'Goodies (scripts)'
    lone = mod_ingest.inspect(_script_mod(tmp_path, 'Lone', 'Player.Kill'))
    mod_ingest.ingest(lone.path, export, log=lambda *_: None)
    assert mod_ingest.own_label(mod_ingest.inspect(lone.path), export) == 'Lone'


def test_a_plugin_switched_off_in_mod_organizer_is_not_the_mods(tmp_path):
    """Mod Organizer keeps it in `optional/`; without its `meta.ini` that folder is the mod's own."""
    mod = _folder(tmp_path / 'Suits', {'NVSE/Plugins/Scripts/gr_Suits.txt': b'x', 'optional/Suits.esp': b'x'})
    assert mod_ingest.inspect(mod).plugins == ['optional/Suits.esp']
    (mod / 'meta.ini').write_text('[General]')
    man = mod_ingest.inspect(mod)
    assert (man.plugins, man.script_plugin) == ([], 'Suits.esp')
