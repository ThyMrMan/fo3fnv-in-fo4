"""A master's weapon used as its build made it, and what its own files or records make a plugin make again."""

import collections
import struct
from types import SimpleNamespace

import pytest

from fo4_import.havok.melee_clips import SPEC_1HM, spec_files
from fo4_import.spike import equipment as E
from fo4_import.spike import master_bases as B
from fo4_import.spike import master_weapons as W
from fo4_import.spike import melee_anims as A
from fo4_import.spike import sounds as S

GUN, SHOT, SOUND, FID = 0x4334, 0x4301, 0x4400, 0x02ABCDEF
CLIP = 'meshes/characters/_1stperson/1hpreloada.kf'


@pytest.fixture
def mod(tmp_path, monkeypatch):
    """A mod's export folder over its game's, which holds pistol.nif naming pistol.dds; returns (the mod's folder, a
    function writing a file of it)."""
    here, game = tmp_path / 'mod', tmp_path / 'game'

    def write(rel: str, raw: bytes = b'', folder=here) -> None:
        """Write file `rel` of `folder`."""
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(raw)

    write('meshes/pistol.nif', b'\x00textures\\guns\\pistol.dds\x00', game)
    here.mkdir()
    monkeypatch.setattr(B, 'asset_dirs', lambda export_dir: (here,))
    monkeypatch.setattr(B, 'export_file', lambda folder, *parts: next(
        (p for p in (d.joinpath(*parts) for d in (here, game)) if p.is_file()), here.joinpath(*parts)))
    monkeypatch.setattr(B, 'overlays', lambda: ())
    monkeypatch.setattr(W, 'asset_root', lambda *parts: game / 'meshes')
    for cached in (B.brings, B.textures):
        cached.cache_clear()
    return here, write


def _pistol() -> dict:
    """The export record of a one-handed pistol firing SHOT and heard as SOUND."""
    return {'FormID': f'{GUN:08X}', 'EditorID': 'Pistol', 'Signature': 'WEAP', 'Model.MODL': 'pistol.nif',
            'DNAM.FalloutAnimType': '3', 'DNAM.ReloadAnim': '0', 'DNAM.Projectile': f'{SHOT:08X}',
            'SNAM': f'{SOUND:08X}'}


def _taken(here, monkeypatch, ids: tuple = (), fid: 'int | None' = FID) -> bool:
    """Whether a build of `here` holding records `ids` uses its masters' pistol, their record `fid`."""
    monkeypatch.setattr(W, 'of_type', lambda built, sig, masters: {FID: (0, b'EDID\x02\0A\0')})
    writer = SimpleNamespace(from_master=lambda site, fnv: fid, holds=SimpleNamespace(ids=frozenset(ids)))
    found = W.MasterWeapons(SimpleNamespace(writer=writer, export_dir=here, built=['game'], masters=[]), 'site', {})
    subs = found.subs(GUN, _pistol())
    assert subs in (None, [(b'EDID', b'A\0')])
    return subs is not None


def test_a_masters_weapon_is_taken_unless_the_plugin_holds_what_it_names(mod, monkeypatch):
    """Its own record, its projectile or its sound held makes it again."""
    assert _taken(mod[0], monkeypatch) and _taken(mod[0], monkeypatch, (0x4335,))
    assert not any(_taken(mod[0], monkeypatch, (held,)) for held in (GUN, SHOT, SOUND))
    assert not _taken(mod[0], monkeypatch, fid=None)


@pytest.mark.parametrize('rel, taken', [
    ('meshes/pistol.nif', False), ('textures/guns/pistol.dds', False), (CLIP, False),
    ('meshes/characters/_male/skeleton.nif', False), ('textures/guns/rifle.dds', True),
    ('meshes/characters/_male/2hraim.kf', True)])
def test_a_file_the_plugin_brings_makes_the_weapon_again(mod, monkeypatch, rel, taken):
    """Its mesh, texture, clip or skeleton; not a file of another weapon."""
    here, write = mod
    write(rel)
    assert _taken(here, monkeypatch) is taken


def _dnam(kind: int, ammo: int) -> bytes:
    """A FO4 WEAP DNAM of animation type `kind` loading `ammo`."""
    out = bytearray(132)
    out[E.DNAM_ANIM] = kind
    struct.pack_into('<I', out, E.DNAM_AMMO, ammo)
    return bytes(out)


def _equipment(kind: int, log: list) -> E.Equipment:
    """An Equipment whose masters made every weapon, of animation type `kind`; what it asks for is put in `log`."""
    eq = E.Equipment.__new__(E.Equipment)
    fnam = bytearray(E.FNAM_OVERRIDE + 4)
    struct.pack_into('<I', fnam, E.FNAM_OVERRIDE, 0x02000777)
    made = [(b'DNAM', _dnam(kind, 0x02000555)), (b'FNAM', bytes(fnam))]
    eq.masters, eq.vanilla = SimpleNamespace(subs=lambda fnv, rec: made), {}
    eq.builder = SimpleNamespace(
        writer=SimpleNamespace(derive_formid=lambda site, key: FID),
        projectiles=SimpleNamespace(of=lambda *shot: log.append(('shot', *shot))),
        items=SimpleNamespace(item=lambda fnv: log.append(('item', fnv))))
    eq.routes = SimpleNamespace(gear=lambda rec: False, entry=lambda rec: None, note=lambda *row: log.append(row[1]))
    eq.gear, eq.fnv = SimpleNamespace(made={}), {GUN: {'ammo': 0x4241}}
    eq.weapon_mods = SimpleNamespace(guns={GUN: SimpleNamespace(slots=((0, 0x9999, 1, 1.0),))})
    eq.ammo_mods = SimpleNamespace(wire=lambda fnv, subs: log.append(('rounds', fnv)) or subs)
    eq.condition = SimpleNamespace(wire=lambda fnv, fid, subs: log.append(('wear', fid)) or subs)
    eq.fired, eq.weapon_ammo, eq.theirs, eq.by_anim = {}, {}, {}, {3: set()}
    return eq


def test_a_taken_gun_leaves_what_later_records_need(monkeypatch):
    """Its ammo, projectile and loose mods made, its rows noted; it is made in full once, when placed."""
    log = []
    eq = _equipment(E.ANIM_GUN, log)
    assert eq.weap(GUN, _pistol()) == FID and eq.by_anim == {3: {FID}}
    assert log == [('shot', SHOT, False, 0), ('item', 0x4241), ('item', 0x9999), E.MASTER_ROUTE, ('rounds', GUN),
                   ('wear', FID)]
    assert eq.weapon_ammo == {GUN: 0x02000555} and eq.fired == {FID: 0x02000777}
    made, eq.guns = [], SimpleNamespace(turn=lambda fnv: 'turned')
    monkeypatch.setattr(eq, '_weapon', lambda fnv, rec: made.append(fnv))
    assert [eq.turn(GUN), eq.turn(GUN)] == ['turned', 'turned'] and made == [GUN]


def test_a_taken_grenade_is_what_its_projectile_comes_from():
    """A thrown weapon's projectile names it, and it loads nothing."""
    log = []
    eq = _equipment(E.ANIM_THROWN[0], log)
    assert eq.weap(GUN, _pistol()) == FID and log[0] == ('shot', SHOT, True, FID) and not eq.weapon_ammo


@pytest.mark.parametrize('built, own, clips, entries', [
    (['game'], False, 0, False), (['game'], True, 1, False), ([], False, 1, True)])
def test_a_masters_melee_class_keeps_its_clips_and_entries(monkeypatch, built, own, clips, entries):
    """Its clips are made again only for a plugin with one of its own; the entries are the build that made the class's."""
    asked, added = [], []
    monkeypatch.setattr(A, 'brings_any', lambda export_dir, files: asked.append(files) or own)
    monkeypatch.setattr(A, 'walk', lambda *args: [(SimpleNamespace(form_id=0x23465, body=b'TNAM\x04\0\x06\0\0\0'), None)])
    writer = SimpleNamespace(own_index=3, derive_formid=lambda site, key: 0x02000900,
                             add_record=lambda sig, raw: None)
    builder = SimpleNamespace(writer=writer, fo4=b'', keywords={SPEC_1HM.vanilla: 0x23465}, built=built,
                              export_dir='mod', counts=collections.Counter())
    anims = A.MeleeAnims(builder, None)
    anims._clips = SimpleNamespace(add=lambda *spec: added.append(spec) or {})
    assert anims._own(SPEC_1HM) == anims._own(SPEC_1HM) == 0x02000900
    assert len(added) == clips and bool(anims.replaced) is entries and asked == [spec_files(SPEC_1HM)] * len(built)
    assert 'characters\\_male\\1hmaim.kf' in spec_files(SPEC_1HM)


def test_a_sound_file_the_plugin_replaces_is_converted_though_nothing_asks(tmp_path, monkeypatch):
    """By file, by another extension and by folder; not one its masters never made, nor a voice."""
    for rel in ('fx/wpn/pistol/fire.ogg', 'fx/amb/wind/a.wav', 'fx/unmade.wav', 'voice/mod.esm/line.ogg'):
        (tmp_path / 'sound' / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / 'sound' / rel).touch()
    monkeypatch.setattr(S, 'asset_dirs', lambda export_dir: (tmp_path,))
    names = ('fx\\WPN\\pistol\\fire.wav', 'fx\\amb\\wind', 'fx\\unmade.wav', 'fx\\other.wav', 'voice\\mod.esm\\line.ogg')
    sounds, made = S.Sounds.__new__(S.Sounds), []
    sounds.export_dir, sounds.records = tmp_path, {n: {'FNAM.Filename': name} for n, name in enumerate(names)}
    sounds.builder = SimpleNamespace(writer=SimpleNamespace(
        from_master=lambda site, key: None if int(key, 16) == 2 else 0x02000001))
    monkeypatch.setattr(sounds, 'descriptor', made.append)
    sounds.make_replaced()
    assert made == [0, 1]
