"""FO3/FNV water colors and fog in a Fallout 4 water type's DNAM (spike/water_look.py)."""
import struct

import pytest

from fo4_import.spike import water_look as WL

COLORS = (bytes([52, 75, 66, 0]), bytes([22, 41, 34, 0]), bytes([21, 32, 23, 0]))


def source(near: float, far: float, amount: float = 1.0, edge: float = 0.0, under: tuple = (-2500.0, 5500.0)) -> bytes:
    """FNV visual data of COLORS (shallow, deep, reflection) and this fog."""
    out = bytearray(196)
    struct.pack_into('<2f', out, 32, near, far)
    out[40:52] = b''.join(COLORS)
    struct.pack_into('<2f', out, 128, edge, amount)
    struct.pack_into('<2f', out, 144, *under)
    return bytes(out)


def opacity(fields: tuple, path: float) -> float:
    """FO4's shader: how opaque the water is after `path` units of it."""
    depth, _, _, at_surface, deep, clear, end = fields
    left = min(max((max(1 - path / depth, 0.0) - end) / (clear - end), 0.0), 1.0)
    return at_surface + (deep - at_surface) * (1 - left * left * (3 - 2 * left)) ** 0.33


def test_own_colors_and_fog_replace_the_templates_and_the_rest_stays():
    """Shallow, deep, reflection, underwater color and fog are the source's, silt 0; every other byte vanilla's."""
    vanilla = bytes([7]) * 201
    out = WL.with_own_look(vanilla, source(-80.0, 850.0, 0.75, 0.011))
    assert (out[4:8], out[8:12], out[0x60:0x64], out[0x24:0x28]) == (*COLORS, COLORS[0])
    assert struct.unpack_from('<3f', out, 0x28) == (1.0, -2500.0, 5500.0)
    assert struct.unpack_from('<f', out, 0xBC) == (0.0,)
    assert out[0x34:0x60] == vanilla[0x34:0x60] and out[0x64:0xBC] == vanilla[0x64:0xBC] and out[0xC0:] == vanilla[0xC0:]


def test_an_older_vanilla_water_without_silt_keeps_its_length():
    """PurifiedWater's DNAM ends before the silt fields."""
    assert len(WL.with_own_look(bytes(188), source(0.0, 100.0))) == 188


@pytest.mark.parametrize('near, far, amount, edge', [
    (-80.0, 850.0, 0.75, 0.0), (0.0, 94.0, 1.0, 0.0), (7.0, 58.0, 0.72, 0.0), (100.0, 1000.0, 1.0, 0.0),
    (-700.0, 36.0, 0.1, 0.0)])
def test_the_water_is_as_opaque_as_the_source_made_it(near, far, amount, edge):
    """Within 0.18 of the source's straight fog at every length, and its amount in the end."""
    fields = WL.fog_fields(WL.Fog(near, far, amount, edge))
    for step in range(25):
        path = far * step / 20
        authored = amount * min(max((path - near) / (far - near), 0.0), 1.0)
        assert opacity(fields, path) == pytest.approx(authored, abs=0.18)
    assert opacity(fields, 10 * far) == pytest.approx(amount)


@pytest.mark.parametrize('near, far', [(1000.0, 1000.0), (0.0, 0.0), (-1000.0, -1000.0), (0.0, 1.0), (500.0, 20.0)])
def test_degenerate_fog_still_gives_ranges_the_shader_can_divide_by(near, far):
    """Each shallow range stays above its deep one, depths and shares within vanilla's."""
    depth, color_shallow, color_deep, at_surface, deep, clear, end = WL.fog_fields(WL.Fog(near, far, 2.0, 0.0))
    assert depth >= WL.MIN_DEPTH and 0.0 <= at_surface <= deep == 1.0
    assert 0.0 <= color_deep < color_shallow <= 1.0 and 0.0 <= end < clear <= 1.0


def test_underwater_fog_always_ends_past_its_start():
    """A far at or before the near moves past it."""
    out = WL.with_own_look(bytes(201), source(0.0, 100.0, under=(1000.0, 1000.0)))
    assert struct.unpack_from('<2f', out, 0x2C) == (1000.0, 1001.0)
