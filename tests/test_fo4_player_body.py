"""The women's body choice: found in the player's mods, asked again by a later build, kept out of a vanilla build's
cache keys, and a warning when the body the game draws is laid out unlike the one outfits are fitted to.

See: docs/fork/fo4_bodies_cbbe.md#body-choice
"""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from fo4_import.app import settings as S
from fo4_import.app import stages as ST
from fo4_import.nif.outfit import FO4_BODIES, FO4_HANDS
from fo4_import.pipeline import player_body as P
from fo4_import.spike.race_skins import KINDS
from tools.nif import outfit_test_mod as T

#: Made-up body files: the UV shift of each (_surface).
VANILLA, MOVED, NEAR = b'0.0', b'0.3', b'0.01'


def _surface(data: bytes) -> tuple:
    """Ten points in a row, their UVs shifted by the file's number."""
    line = np.linspace(0, 1, 10)[:, None]
    return line * (1, 0, 0), line * (1, 0) + float(data)


class _Archive:
    """The game's meshes archive, holding only the vanilla body."""

    def __init__(self, *_args):
        """Any folder and pattern."""
        self.by_name = {FO4_BODIES['female']: self}

    def read(self, _path: str) -> bytes:
        """The vanilla body."""
        return VANILLA


@pytest.fixture(autouse=True)
def bodies(monkeypatch):
    """Made-up body NIFs and archive, and the running build's body put back."""
    monkeypatch.setattr(P, 'body_surface', _surface)
    monkeypatch.setattr(P, 'Archives', _Archive)
    yield
    P._differs.cache_clear()
    P.use(None)


def _put(root: Path, path: str, data: bytes) -> Path:
    """Write `data` at Data path `path` of mod folder `root`."""
    target = root / path.replace('\\', '/')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def _settings(tmp_path: Path, body: str = 'vanilla') -> dict:
    """App settings with a Fallout 4 folder, one mod folder `mod` and the women's body `body` for New Vegas."""
    s = S.defaults()
    (tmp_path / 'game' / 'Data').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'mod').mkdir(exist_ok=True)
    s['games']['fallout4'] = str(tmp_path / 'game')
    s['mod_sources'] = [{'folder': str(tmp_path / 'mod'), 'kind': 'flat', 'profile': '', 'enabled': True}]
    s['per_source']['falloutnv']['female_body'] = body
    return s


def test_a_body_with_moved_uvs_warns_until_the_choice_matches_it(tmp_path):
    """Vanilla fit: silent without a body mod or with one on vanilla's layout; CBBE's warns; choosing CBBE ends it."""
    s = _settings(tmp_path)
    assert P.warning(s, 'falloutnv') == ''
    _put(tmp_path / 'mod', FO4_BODIES['female'], NEAR)
    assert P.warning(s, 'falloutnv') == ''
    os.utime(_put(tmp_path / 'mod', FO4_BODIES['female'], MOVED + b'0'), ns=(1, 1))
    _put(tmp_path / 'mod', P.REFERENCE, MOVED)
    assert "choose CBBE as the women's body" in P.warning(s, 'falloutnv')
    assert P.warning(_settings(tmp_path, 'cbbe'), 'falloutnv') == ''


def test_cbbe_chosen_without_its_body_in_the_game_warns(tmp_path):
    """The reference shape alone is not a body the game draws."""
    _put(tmp_path / 'mod', P.REFERENCE, MOVED)
    assert "no mod gives the game CBBE's body" in P.warning(_settings(tmp_path, 'cbbe'), 'falloutnv')


def test_the_app_refuses_a_build_for_a_body_no_mod_holds(tmp_path):
    """CBBE chosen but gone stops the build stages; found, it does not."""
    s = _settings(tmp_path, 'cbbe')
    assert 'none of your mods holds it' in ST.build_problem(s, 'falloutnv', 'build')
    assert not ST.build_problem(s, 'fallout3', 'build')
    _put(tmp_path / 'mod', P.REFERENCE, MOVED)
    assert not ST.build_problem(s, 'falloutnv', 'build')


def test_a_build_takes_the_choice_and_asks_it_again(tmp_path, monkeypatch):
    """choose() uses and logs the settings' body; the logged question answers anew once the settings change."""
    logged = []
    monkeypatch.setattr(P, 'source_game', lambda _export: 'fnv')
    monkeypatch.setattr(P, 'asked', lambda kind, arg, answer: logged.append((kind, arg, answer)))
    path, cbbe = tmp_path / S.FILE_NAME, _put(tmp_path / 'mod', P.REFERENCE, MOVED)
    S.save(_settings(tmp_path, 'cbbe'), path)
    assert any('fitted to CBBE' in line for line in P.choose(tmp_path, path))
    assert P.files().reference == cbbe
    (kind, arg, answer), = logged
    assert kind == P.ASKED and P.ask(arg) == answer and Path(answer) == cbbe
    S.save(_settings(tmp_path), path)
    assert P.ask(arg) is None
    assert P.choose(tmp_path, path) == [] and P.files().reference is None


def test_a_build_with_cbbe_missing_stops(tmp_path, monkeypatch):
    """No silent fall back to the vanilla body."""
    monkeypatch.setattr(P, 'source_game', lambda _export: 'fnv')
    path = tmp_path / S.FILE_NAME
    S.save(_settings(tmp_path, 'cbbe'), path)
    with pytest.raises(SystemExit):
        P.choose(tmp_path, path)


def test_the_settings_file_keeps_the_body(tmp_path):
    """The choice survives a save; an unknown body is refused, and a file without one means vanilla."""
    path = tmp_path / S.FILE_NAME
    S.save(_settings(tmp_path, 'cbbe'), path)
    assert S.female_body(S.load(path), 'falloutnv') == 'cbbe'
    assert S.female_body(S.load(path), 'fallout3') == 'vanilla'
    with pytest.raises(ValueError):
        S.female_body(_settings(tmp_path, 'other'), 'falloutnv')


def test_body_files_are_the_mods_for_women_only(tmp_path):
    """The reference stands for the body and the mod's own hands and skin for theirs; men and clothes stay vanilla;
    only a mod's body joins the cache key, and changing it changes the key."""
    skin = 'textures\\actors\\character\\basehumanfemale\\femalebody_d.dds'
    reference = _put(tmp_path, P.REFERENCE, MOVED)
    hands, drawn = _put(tmp_path, FO4_HANDS['female'], b'hands'), _put(tmp_path, skin, b'dds')
    files = P.BodyFiles(reference)
    assert [files.own(p) for p in (FO4_BODIES['female'], FO4_HANDS['female'], skin)] == [reference, hands, drawn]
    assert files.own(FO4_BODIES['male']) is None and files.own('textures\\clothes\\a_d.dds') is None
    before = files.stamp('female')
    assert len(before) == 2 and files.stamp('male') == () and P.BodyFiles().stamp('female') == ()
    reference.write_bytes(NEAR)
    assert files.stamp('female') != before


def test_the_patch_draws_only_shipped_womens_looks(tmp_path, monkeypatch):
    """A race's men's textures are not read, and one whose women's texture the mod does not ship is left alone."""
    def race(form: str, folder: str) -> dict:
        """A RACE whose body textures lie in `folder` for both sexes."""
        return {'FormID': form, **{f'{sex}Part[0].Texture': ['', f'characters\\{folder}{sex}\\upperbody.dds']
                                   for sex in ('Male', 'Female')}}
    monkeypatch.setattr(T, 'export_records', lambda *_: (race('0000000A', 'raider'), race('0000000B', 'other')))
    monkeypatch.setattr(T, 'fallout4_esm', lambda: b'')
    monkeypatch.setattr(T, 'bodies', lambda *_: {})
    monkeypatch.setattr(T, 'RaceSkins', lambda _builder, _export, races, _bodies: races)
    looks = T.womens_looks(tmp_path, None, {'fnv\\skin\\characters\\raiderfemale\\upperbody_d.dds'}, tmp_path)
    assert {(form, kind) for form, kind, _ in looks} == {(0xA, kind) for kind in KINDS}
    assert not any(key.startswith('MalePart') for key in looks[0][2][0])


def test_the_patch_finds_each_built_mods_export_masters_first(tmp_path, monkeypatch):
    """Only mods with an archive and a build stamp naming an export count, so not the LOD mod; a DLC comes after the
    game it stands on."""
    _put(tmp_path / 'F3NV - LOD', 'F3NV - LOD - Main.ba2', b'')
    _put(tmp_path / 'F3NV - LOD', 'F3NV_Build.mohidden/F3NV - LOD.esp.build.json', b'{"status": "finished"}')
    for name, export in (('F3NV - A DLC', 'dlc'), ('F3NV - Game', 'game'), ('F3NV - Unbuilt', '')):
        folder = tmp_path / name
        _put(folder, f'{name} - Main.ba2', b'')
        if export:
            _put(folder, 'F3NV_Build.mohidden/x.build.json', json.dumps({'argv': ['--export', export]}).encode())
    monkeypatch.setattr(T, 'export_masters', lambda export: ('game',) if export == 'dlc' else ())
    assert [e for _, e in T.built_mods(tmp_path)] == [Path('game'), Path('dlc')]
