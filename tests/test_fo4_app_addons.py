"""The app converts a DLC or an imported mod besides the game: found in the game's Data folder or imported from a
mod folder, built into its own output with its masters' outputs as plugin folders, scoped from its export.

See: docs/fork/fo4_gui.md#addons
"""

import json
import struct
import time
from pathlib import Path

import pytest

from fo4_import.app import addons, new_mods
from fo4_import.app import settings as S
from fo4_import.app import stages as ST
from fo4_import.pipeline.export_index import export_records, own_records
from fo4_import.pipeline import build_steps as BS
from fo4_import.pipeline import run as RUN
from fo4_import.pipeline.run import edited_grids
from fo4_import.spike.exterior import PERSISTENT, grid_of
from fo4_import.spike.interiors import edited_interiors

EXPORT = Path('export')


def plugin(path: Path, *masters: str) -> Path:
    """A plugin file whose header lists `masters`."""
    body = b''.join(b'MAST' + struct.pack('<H', len(m) + 1) + m.encode() + b'\0' + b'DATA\x08\x00' + bytes(8)
                    for m in masters)
    path.write_bytes(b'TES4' + struct.pack('<III', len(body), 1, 0) + bytes(8) + body)
    return path


def _settings(tmp_path: Path, chosen: str = '') -> dict:
    """Settings over a game folder holding FalloutNV.esm and Honest Hearts, with `chosen` as the target."""
    s = S.defaults()
    data = tmp_path / 'falloutnv' / 'Data'
    data.mkdir(parents=True)
    plugin(data / 'FalloutNV.esm')
    plugin(data / 'HonestHearts.esm', 'FalloutNV.esm')
    for game in ('fallout4', 'falloutnv'):
        (tmp_path / game / 'Data').mkdir(parents=True, exist_ok=True)
        s['games'][game] = str(tmp_path / game)
    s['work_dir'] = str(tmp_path / 'work')
    addons.add(s, 'falloutnv', 'HonestHearts.esm')
    s['per_source']['falloutnv']['target'] = chosen
    return s


def test_dlc_are_found_by_their_master(tmp_path):
    """A plugin built on the game's master is a DLC; the master itself and unrelated plugins are not."""
    data = tmp_path / 'Data'
    data.mkdir()
    plugin(data / 'FalloutNV.esm')
    plugin(data / 'DeadMoney.esm', 'FalloutNV.esm')
    plugin(data / 'Other.esp', 'Fallout3.esm')
    assert addons.dlc(data, 'FalloutNV.esm') == ['DeadMoney.esm']


def test_a_dlc_builds_into_its_own_folder_on_the_game_output(tmp_path, monkeypatch):
    """The DLC's plugin goes to `F3NV FNV - <stem>` beside the game's output (FO3 for Fallout 3's); the game's output
    is its plugin folder."""
    s = _settings(tmp_path, 'HonestHearts.esm')
    game_out = S.output_dir(s, 'falloutnv')
    assert ST.plugin_path(s, 'falloutnv') == game_out.parent / 'F3NV FNV - HonestHearts' / 'HonestHearts.esm'
    assert addons.default_output(s, 'fallout3', 'BrokenSteel.esm').name == 'F3NV FO3 - BrokenSteel'
    assert ST.master_dirs(s, 'falloutnv') == [game_out]
    missing = 'convert its master FalloutNV.esm first, with this work folder'
    assert ST.unavailable(s, 'falloutnv', 'build') == missing
    game_out.mkdir(parents=True)
    (game_out / 'FalloutNV.esm').write_bytes(b'')
    assert ST.unavailable(s, 'falloutnv', 'update') == missing, 'built elsewhere, its export not in this work folder'
    (S.export_root(s) / 'FalloutNV.esm').mkdir(parents=True)
    monkeypatch.setattr(addons, 'build_scope', lambda export, region: ['--world', 'Zion', '--whole'])
    build = ST.command(s, 'falloutnv', 'build', ST.Scope('world'), tmp_path / 'x.json')
    argv = build()
    assert argv[argv.index('--plugin-dirs') + 1] == str(game_out) and argv[-3:] == ['--world', 'Zion', '--whole']
    assert argv[argv.index('--scripts') + 1] == str(tmp_path / 'work' / 'scripts' / 'HonestHearts.esm')


def test_stages_follow_the_target(tmp_path):
    """A DLC exports with its archives from the game's Data; game-wide stages and the import are the game's."""
    s = _settings(tmp_path, 'HonestHearts.esm')
    export = ST.command(s, 'falloutnv', 'export', ST.Scope(), tmp_path / 'x.json')
    assert export[1:] == ['-m', 'fo3fnv_export', '--data-dir', str(tmp_path / 'falloutnv' / 'Data'),
                          '-f', 'HonestHearts.esm']
    assert ST.unavailable(s, 'falloutnv', 'helpers') == ST.unavailable(s, 'falloutnv', 'classic') != ''
    assert ST.unavailable(s, 'falloutnv', 'import') == 'only a mod folder is imported'
    s['per_source']['falloutnv']['target'] = ''
    assert ST.target(s, 'falloutnv').game and ST.unavailable(s, 'falloutnv', 'helpers') == ''


def test_a_mod_folder_is_imported_then_exported(tmp_path, monkeypatch):
    """A mod target imports its folder, exports its plugin by name, and reads its masters from the folder."""
    s = _settings(tmp_path)
    mod = tmp_path / 'mods' / 'Better Brotherhood'
    mod.mkdir(parents=True)
    plugin(mod / 'Better Brotherhood.esm', 'FalloutNV.esm', 'HonestHearts.esm')
    assert [p.name for p in addons.mod_plugins(mod)] == ['Better Brotherhood.esm']
    addons.add(s, 'falloutnv', 'Better Brotherhood.esm', str(mod))
    s['per_source']['falloutnv']['target'] = 'Better Brotherhood.esm'
    assert ST.command(s, 'falloutnv', 'import', ST.Scope(), tmp_path / 'x.json')[2:] == [
        'fo3fnv_export', '--import-mod', str(mod)]
    assert ST.command(s, 'falloutnv', 'export', ST.Scope(), tmp_path / 'x.json')[2:] == [
        'fo3fnv_export', '--records-only', '-f', 'Better Brotherhood.esm']
    out = S.output_dir(s, 'falloutnv')
    assert ST.master_dirs(s, 'falloutnv') == [out, out.parent / 'F3NV FNV - HonestHearts']
    built = out.parent / 'F3NV - Honest Hearts'
    built.mkdir(parents=True)
    (built / 'HonestHearts.esm.build.json').write_text('{}', encoding='utf-8')
    assert ST.master_dirs(s, 'falloutnv') == [out, built]


def test_a_mod_of_only_scripts_is_offered_as_the_plugin_its_import_makes(tmp_path):
    """New Vegas only: its folder has no plugin, so the name is the mod's; a folder of readmes offers nothing."""
    mod, other = tmp_path / 'Primm Karma', tmp_path / 'Notes'
    (mod / 'NVSE' / 'Plugins' / 'Scripts').mkdir(parents=True)
    (mod / 'NVSE' / 'Plugins' / 'Scripts' / 'gr_PrimmKarma.txt').write_text('RewardKarma 50')
    other.mkdir()
    (other / 'readme.txt').write_text('x')
    assert addons.convertible(mod, 'FalloutNV.esm', tmp_path) == ['Primm Karma.esp']
    assert addons.convertible(mod, 'Fallout3.esm', tmp_path) == []
    assert addons.convertible(other, 'FalloutNV.esm', tmp_path) == []


@pytest.fixture
def round_of_mods(tmp_path, monkeypatch) -> dict:
    """The game built from `checkout/export` into `mods/Game`, its saved settings, and three mods exported there: A on
    the game, B on it and A, C on the game and a DLC that is not converted; {name: path}."""
    s, export = _settings(tmp_path), tmp_path / 'checkout' / 'export'
    game = tmp_path / 'mods' / 'Game' / 'FalloutNV.esm'
    game.parent.mkdir(parents=True)
    game.write_bytes(b'')
    file = S.save(s, tmp_path / 'fo4_app.json')
    monkeypatch.setattr(S, 'settings_path', lambda: file)
    BS.write_stamp(game, 'finished', time.time(), {'argv': [
        '--export', str(export / 'FalloutNV.esm'), '--scripts', str(tmp_path / 'scripts' / 'FalloutNV.esm'),
        '--mod-sources', str(file)]})
    sources = {}
    for name, masters in (('A', []), ('B', ['A.esp']), ('C', ['HonestHearts.esm'])):
        folder, masters = export / f'Mod {name}', ['FalloutNV.esm', *masters]
        (folder / '_source').mkdir(parents=True)
        plugin(folder / '_source' / f'{name}.esp', *masters)
        (folder / '_HEADER.txt').write_text('\n'.join(f'Master[{i}]={m}' for i, m in enumerate(masters)))
        sources[f'{name}.esp'] = {'plugin': f'{name}.esp', 'group_dir': folder.name, 'group_label': folder.name,
                                  'group_id': name, 'group_plugins': [f'{name}.esp']}
    (export / 'FalloutNV.esm').mkdir()
    (export / 'FalloutNV.esm' / '_HEADER.txt').write_text('')
    (export / 'sources.json').write_text(json.dumps({'version': 2, 'sources': sources}), encoding='utf-8')
    return {'game': game, 'export': export, 'settings': s, 'file': file}


def test_a_new_mod_gets_the_build_the_app_gives_it(round_of_mods):
    """Found by its folder, plugin or path, a mod's command is Convert's with the folders of the game's last build;
    its masters are the game's plugin and the other new mod's."""
    game, export, s = (round_of_mods[k] for k in ('game', 'export', 'settings'))
    mods = game.parent.parent
    a, b = mods / 'F3NV FNV - A' / 'A.esp', mods / 'F3NV FNV - B' / 'B.esp'
    made = new_mods.planned([str(export / 'Mod B'), 'a.ESP'], [game], {})
    assert list(made) == [b, a] and new_mods.planned(['Mod A'], [game], {})[a] == made[a]
    assert not made[a].problem and made[b].masters == (game, a) and made[b].export == export / 'Mod B'
    s['work_dir'] = str(export.parent)
    s['per_source']['falloutnv'].update(output={'kind': 'folder', 'path': str(game.parent)}, target='B.esp',
                                        scripts=str(export.parent.parent / 'scripts' / 'FalloutNV.esm'))
    addons.add(s, 'falloutnv', 'B.esp', str(export / 'Mod B'))
    app = ST.command(s, 'falloutnv', 'build', ST.Scope('world'), round_of_mods['file'])()
    assert list(made[b].command) == app and app[app.index('--plugin-dirs') + 1:][:2] == [str(game.parent), str(a.parent)]


def test_a_new_mod_that_cannot_be_built_says_why(round_of_mods):
    """A master neither converted nor in the round, no export of the mod or of a master; an unknown name, or a game's,
    is refused."""
    game, export = round_of_mods['game'], round_of_mods['export']
    why = lambda name: next(iter(new_mods.planned([name], [game], {}).values())).problem
    assert why('Mod B').startswith('its master A.esp is neither converted')
    built = game.parent.parent / 'F3NV - HH' / 'HonestHearts.esm'
    assert why('Mod C').startswith('its master HonestHearts.esm is neither converted')
    BS.write_stamp(built, 'finished', time.time(), {})
    built.write_bytes(b'')
    assert 'export its masters first' in why('Mod C')
    (export / 'Mod A' / '_HEADER.txt').unlink()
    assert why('Mod A').startswith('it is imported but not exported')
    for name in ('Mod X', 'FalloutNV.esm'):
        with pytest.raises(ValueError, match='no export named Mod X|convert it in the app first'):
            new_mods.planned([name, 'Mod B'], [game], {})


def test_a_new_mod_already_built_is_not_new(round_of_mods, monkeypatch):
    """One with a finished build recorded has no first build; the round's --export-root and --scripts-root move the
    others' folders."""
    game, export = round_of_mods['game'], round_of_mods['export']
    monkeypatch.setattr(new_mods.build_plan, 'record', lambda p: {} if p.name == 'A.esp' else None)
    roots = {'--export': str(export), '--scripts': str(export.parent / 'other')}
    made = {p.name: first for p, first in new_mods.planned(['Mod A', 'Mod B'], [game], roots).items()}
    assert made['A.esp'] is None
    assert made['B.esp'].command[made['B.esp'].command.index('--scripts') + 1] == str(export.parent / 'other' / 'B.esp')
    with pytest.raises(ValueError, match='is not an export folder'):
        new_mods.planned(['Mod A'], [game], {'--export': str(export.parent)})


@pytest.mark.parametrize('name, want', [
    ('HonestHearts.esm', ['--world', 'WastelandNV', 'NVDLC02ZionCanyon', '--region', '-6', '32', '-6', '32']),
    ('GunRunnersArsenal.esm', ['NVDLC05VendorChestsCell']),
    ('CaravanPack.esm', []),
    ('Landscape Disposition Fix', ['--world', 'WastelandNV', '--region', '-22', '-16', '-22', '-16']),
])
def test_build_scope_matches_the_hand_made_dlc_builds(name, want):
    """The derived scope; a master worldspace's region is one changed cell.
    See: docs/fork/fo4_gui.md#addons
    """
    if not (EXPORT / name / '_HEADER.txt').is_file():
        pytest.skip(f'{name} is not exported here')
    assert addons.build_scope(EXPORT / name) == want


def test_a_deleted_persistent_reference_has_no_grid(tmp_path, monkeypatch):
    """A master's persistent reference the add-on deletes (no position) adds no edited cell; a placed one does."""
    cell = {'FormID': '00002DB4', 'ParentWRLD': '0000003C', 'RecordFlags': str(PERSISTENT)}
    refs = [{'FormID': '000C0184', 'ParentCELL': '00002DB4', 'RecordFlags': '1056'},
            {'FormID': '01000800', 'ParentCELL': '00002DB4', 'RecordFlags': '1024', 'PosX': '5000', 'PosY': '-10'}]
    monkeypatch.setattr(RUN, 'export_masters', lambda folder: ('Fallout3.esm',))
    monkeypatch.setattr(RUN, 'export_records', lambda folder, sig: [cell] if sig == 'CELL' else [])
    monkeypatch.setattr(RUN, 'own_records', lambda folder, sig: refs if sig == 'ACHR' else [])
    assert edited_grids(tmp_path) == {'0000003C': {(1, -1)}}


def test_an_addon_scope_covers_its_persistent_references_and_every_interior_it_edits():
    """edited_grids holds the grid of each own reference in a worldspace's persistent cell; edited_interiors holds
    every interior the add-on holds.
    See: docs/fork/fo4_plugin_layout.md#edited-cells
    """
    folder = EXPORT / 'NVBI Version 1 dot 55'
    if not (folder / '_HEADER.txt').is_file():
        pytest.skip('NVBI is not exported here')
    persistent = {c['FormID']: c['ParentWRLD'] for c in export_records(folder, 'CELL')
                  if int(c.get('RecordFlags', 0)) & PERSISTENT and c.get('ParentWRLD')}
    refs = [r for sig in ('REFR', 'ACHR', 'ACRE') for r in own_records(folder, sig) if r.get('ParentCELL') in persistent]
    grids = edited_grids(folder)
    assert refs and all(grid_of(r) in grids[persistent[r['ParentCELL']]] for r in refs)
    inside = {c['FormID'] for c in own_records(folder, 'CELL') if int(c.get('DATA.Flags', 0)) & addons.INTERIOR}
    assert inside and edited_interiors(folder) == inside
