"""FNV weather modifiers on the worldspace imagespace (tints averaged by alpha), FNV's cloud colours and
interior imagespaces.

See: docs/fork/fo4_look.md#weather-imagespace
"""
import struct
from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.spike import cell as CB, imagespace as IM, weather_clouds as C, weather_imagespace as W
from fo4_import.spike.imagespace import Cinematic
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

BASE = Cinematic(saturation=0.9, tint=(0.5, 0.5, 0.5), tint_amount=0.2)


#: NVDefaultExterior's own tint (orange at 0.33, its flags off).
OWN = ((0.98, 0.57, 0.0), 0.33)


def _tnam(r, g, b, a) -> bytes:
    """A modifier's tint keys: (r, g, b, a) first, then FNV's usual second key."""
    return struct.pack('<5f', 0, r, g, b, a) + struct.pack('<5f', 1, 1, 1, 1, 0)


def test_night_tint_averages_to_near_neutral():
    """FNV's night blue at 0.627 with the orange at 0.33: near-neutral."""
    graded = W.tinted(BASE, OWN, {b'TNAM': _tnam(0.216, 0.467, 0.925, 0.627)})
    assert graded.tint_amount == pytest.approx(0.627)
    assert [round(c, 2) for c in graded.tint] == [0.48, 0.50, 0.61]


def test_only_the_tint_carries():
    """A modifier's brightness is ignored; no tint keeps the own one."""
    graded = W.tinted(BASE, OWN, {bytes([0x14]) + b'IAD': struct.pack('<2f', 0, 1.3)})
    assert graded.saturation == 0.9
    assert graded.tint == pytest.approx(OWN[0]) and graded.tint_amount == pytest.approx(0.33)


def test_fo4_cloud_layers_take_fnv_layer_colours():
    """FNV's clear weather draws layer 3 (BNAM); every FO4 layer takes its colour per FO4 time (day: FNV time 1)."""
    source = {b'DNAM': b'sky\\alpha.dds\0', b'BNAM': b'sky\\NVCloudlight.dds\0', b'PNAM': bytes(range(96))}
    assert C.fnv_layers(source) == [(3, 'sky\\NVCloudlight.dds')]
    times = (0, 1, 2, 3, 0, 0, 2, 2)
    pnam = C.cloud_colours(source, 3, times)
    assert len(pnam) == C.FO4_LAYERS * len(times) * 4
    day = (3 * C.FNV_TIMES + 1) * 4
    assert pnam[4:8] == bytes(range(96))[day:day + 4] == pnam[36:40]


#: DefaultImageSpaceF4LUT's depth of field: strength 1 from 500 units, whole by 3,500.
BLUR = struct.pack('<3f2sH2f', 1.0, 500.0, 3500.0, bytes(2), 7, 0.0, 0.0)
VANILLA = (pack_subrecord('EDID', b'Base\0') + pack_subrecord('HNAM', struct.pack('<9f', 0, 0.02, 0, 0, 0, 0, 0, 0, 0.18))
           + pack_subrecord('DNAM', BLUR) + pack_subrecord('TX00', b'base.dds\0'))


def _blur(record: bytes) -> bytes:
    """The depth of field of a packed FO4 IMGS."""
    return dict(subrecords(record[24:]))[b'DNAM']


def test_only_an_interior_loses_its_depth_of_field():
    """`blur=False` puts its strength at 0 and leaves the rest."""
    assert _blur(IM.pack_imgs(1, 'Out', VANILLA, 'x.dds')) == BLUR
    assert _blur(IM.pack_imgs(1, 'In', VANILLA, 'x.dds', blur=False)) == bytes(4) + BLUR[4:]


def test_a_cell_naming_no_imagespace_takes_the_source_default(monkeypatch, tmp_path):
    """Both cells get a sharp imagespace, each written once: the named one, and DefaultImageSpaceInterior."""
    imgs = [{'FormID': fid, 'EditorID': edid, 'DNAM': bytes(152).hex()}
            for fid, edid in ((IM.DEFAULT_INTERIOR, 'DefaultImageSpaceInterior'), ('00001234', 'Vault'))]
    monkeypatch.setattr(CB, 'export_records', lambda folder, sig: imgs)
    made = {}
    builder = SimpleNamespace(fnv_id=lambda fid: int(fid, 16) | 0x2000000, imagespaces=set(), data_dir=tmp_path,
                              counts=Counter(), writer=SimpleNamespace(add_record=lambda sig, rec: made.update(
                                  {struct.unpack_from('<I', rec, 12)[0]: rec})))
    make = getattr(CB, '_imagespace')
    found = [make(builder, tmp_path, cell, VANILLA) for cell in ({}, {'XCIM.Imagespace': '00001234'}, {})]
    assert found == [0x2000160, 0x2001234, 0x2000160] and sorted(made) == [0x2000160, 0x2001234]
    assert all(_blur(rec)[:4] == bytes(4) for rec in made.values())
    assert sum(builder.counts.values()) == 2


def test_a_mod_without_masters_has_no_default_to_take(monkeypatch, tmp_path):
    """No record is made: the cell keeps FO4's own imagespace."""
    monkeypatch.setattr(CB, 'export_records', lambda folder, sig: ())
    builder = SimpleNamespace(fnv_id=lambda fid: int(fid, 16), imagespaces=set(), data_dir=tmp_path, counts=Counter())
    assert getattr(CB, '_imagespace')(builder, tmp_path, {}, VANILLA) is None and not builder.imagespaces
