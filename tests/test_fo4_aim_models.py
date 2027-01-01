"""FNV's accuracy as an aim model copy (spike.aim_models, spike.gun_spread) and its scope sway (havok.gun_layers)."""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.clip_retarget import quat_wxyz_to_mat
from fo4_import.havok import gun_layers as L
from fo4_import.nif.shader_anim import hermite
from fo4_import.spike.creature_gear import CreatureGear
from fo4_import.spike import aim_models as A
from fo4_import.spike import equipment as EQ
from fo4_import.spike import guns
from fo4_import.spike.gun_spread import GunSpread, aimed_sum, gun_spread


def _dnam() -> bytes:
    """A vanilla-like AMDL DNAM."""
    dnam = bytearray(64)
    struct.pack_into('<ffff', dnam, 0, 3.5, 7.0, 0.7, 60.0)
    struct.pack_into('<f', dnam, A.CONE_SNEAK, 0.8)
    struct.pack_into('<f', dnam, 24, 125.0)
    struct.pack_into('<f', dnam, A.CONE_IRON, 0.4)
    return bytes(dnam)


def test_a_rifles_cone_is_twice_fnvs_spread_and_sway_per_stance():
    """Min Spread 0.5 on a rifle: 4.7 degrees still, 7.7 running, x0.69 crouched, x0.39 aimed; recoil kept."""
    out = A.fnv_cone(_dnam(), GunSpread(0.5, 4.4, False, False))
    low, high, bloom, decrease = struct.unpack_from('<ffff', out, 0)
    assert (round(low, 1), round(high, 1), bloom, decrease) == (4.7, 7.7, 0.0, 60.0)
    assert round(struct.unpack_from('<f', out, A.CONE_SNEAK)[0], 2) == 0.69
    assert round(struct.unpack_from('<f', out, A.CONE_IRON)[0], 2) == 0.39
    assert struct.unpack_from('<f', out, 24)[0] == 125.0


def test_a_dlc_gun_gets_the_cone_of_its_own_spread():
    """Gun 0x123 of a DLC copies the aim model; the same number in its master, unread here, keeps the stand-in."""
    aims, made = A.AimModels.__new__(A.AimModels), []
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x0B000000 | key & 0xFFF, add_record=lambda *r: made.append(r))
    aims.builder, aims.made = SimpleNamespace(writer=writer, counts={"AMDL (FNV cone)": 0}), {}
    aims.vanilla, aims.spreads = {0x99: [(b"DNAM", _dnam())]}, {0x01000123: GunSpread(0.5, 4.4, False, False)}
    assert aims.of(0x01000123, "DLCGun", 0x99) == 0x0B000123 and len(made) == 1
    assert aims.of(0x123, "MasterGun", 0x99) == 0x99


def test_a_shotguns_cone_is_twice_min_spread_whatever_the_stance():
    """Several projectiles: min and max alike, sneak and sights mults 1; a scoped gun aims at Min Spread alone."""
    assert GunSpread(2.0, 4.4, True, False).cone() == (4.0, 4.0, 1.0, 1.0)
    low, _, _, sights = GunSpread(0.5, 4.4, False, True).cone()
    assert low * sights == pytest.approx(1.0)
    plain = GunSpread(0.5, 4.4, False, False)
    assert plain.cone()[3] * (1 + plain.scope_cut()) == pytest.approx(sights)
    assert GunSpread(0.0, 4.4, False, True).cone()[3] == 0.0 and GunSpread(0.0, 0.0, True, False).cone()[2] == 1.0


def test_a_gun_is_read_from_its_dnam():
    """Animation type, Min Spread, projectiles, and a scope not from a mod."""
    dnam = bytearray(64)
    struct.pack_into('<I', dnam, 0, 5)
    struct.pack_into('<f', dnam, 16, 1.5)
    dnam[12], dnam[42] = 0x4, 1
    assert gun_spread(bytes(dnam)) == GunSpread(1.5, 4.40, False, True)
    struct.pack_into('<I', dnam, 56, 0x2000)
    dnam[42] = 8
    assert gun_spread(bytes(dnam)) == GunSpread(1.5, 4.40, True, False) and gun_spread(b'') is None
    assert (aimed_sum(True, False, 1.0), aimed_sum(False, False, 1.0)) == (0.1, 0.01)


def test_a_copied_part_loses_its_cone_stability_and_falloff_properties():
    """Min cone, iron-sights mult, stability and out-of-range mult properties go; the rest stay, the count fixed.
    See: docs/fork/fo4_pipeline.md#no-falloff
    """
    prop = struct.Struct('<B3xB3xH2xIIf')
    data = struct.pack('<II', 0, 5) + bytes(8) + prop.pack(1, 1, 33, 0, 0, -0.25) + prop.pack(
        1, 1, 47, 0, 0, -0.4) + prop.pack(1, 1, 66, 0, 0, -0.2) + prop.pack(1, 1, 6, 0, 0, -0.5) + prop.pack(
        1, 2, 72, 0, 0, 1.0)
    out = guns.without_override(data, guns.DROPPED_PROPERTIES)
    assert out == struct.pack('<II', 0, 1) + bytes(8) + prop.pack(1, 2, 72, 0, 0, 1.0)


def test_a_gun_copy_loses_no_damage_out_of_range():
    """A gun copy's DNAM out-of-range mult is 1.0 whatever its template's, a creature gun's too.
    See: docs/fork/fo4_pipeline.md#no-falloff
    """
    equip = EQ.Equipment.__new__(EQ.Equipment)
    equip.gear = CreatureGear(None)
    equip.creature_guns, equip.fnv, equip.weapon_ammo = {}, {0x10: {}}, {}
    dnam = bytearray(80)
    struct.pack_into('<f', dnam, EQ.DNAM_OUT_OF_RANGE, 0.1)
    struct.pack_into('<I', dnam, EQ.DNAM_FLAGS, EQ.FO4_NOT_PLAYABLE)
    equip._gun(0x10, {}, {}, dnam)
    assert struct.unpack_from('<f', dnam, EQ.DNAM_OUT_OF_RANGE)[0] == 1.0 and 0x10 in equip.creature_guns


def test_hermite_passes_through_its_keys_and_holds_outside():
    """Segment-scaled tangents: a straight line stays one; one key holds."""
    key = lambda t, v, d: SimpleNamespace(time=t, value=v, forward=d, backward=d)
    line = [key(0.0, 0.0, 1.0), key(2.0, 1.0, 1.0)]
    assert hermite(line, np.array([-1.0, 0.5, 1.0, 2.0, 3.0])).tolist() == pytest.approx([0, 0.25, 0.5, 1, 1])
    assert hermite(line[:1], np.array([1.0])).tolist() == [0.0]


def test_the_sway_turns_com_and_camera_alike_in_the_world(monkeypatch):
    """Each bone's delta, in its own frame, is the same world pitch and yaw; every other bone is still."""
    com, camera = np.eye(4), np.eye(4)
    com[:3, :3] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    camera[:3, :3] = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]
    names = ['Root', 'COM', 'Camera']
    dst = SimpleNamespace(names=names, index={n: i for i, n in enumerate(names)}, world=[np.eye(4), com, camera])
    monkeypatch.setattr(L, 'scope_wobble', lambda raw: (np.array([0.0, 5.0]), np.array([0.0, 0.1]), np.array([0.0, 0.05])))
    tracks = {t.bone: t for t in L.sway_clip(b'', dst).tracks}
    turned = [rest[:3, :3].T @ quat_wxyz_to_mat(tracks[b].rotations[1]) @ rest[:3, :3]
              for b, rest in (('COM', com), ('Camera', camera))]
    assert np.allclose(turned[0], turned[1]) and tracks['Root'].rotations.tolist() == [[1, 0, 0, 0]] * 2
    aim = np.array([0.0, 1.0, 0.0]) @ turned[0]
    assert aim[2] == pytest.approx(np.sin(0.1)) and abs(aim[0]) == pytest.approx(np.sin(0.05) * np.cos(0.1))
