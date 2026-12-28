"""Decal texture sets (fo4_import.spike.decals), placed or named by an impact (spike.impacts)."""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fo4_import.spike import decals as D
from fo4_import.spike.cell import CellBuilder
from fo4_import.spike.impacts import NO_DECAL, Impacts
from record_convert.base.plugin_reader import subrecords

#: BloodSpoutRedData's DATA and DODT (FalloutNV.esm IPCT 0002ED48), which name texture set 000312FD.
SPOUT_DATA = '00008040000000000000A0420000C8410200000000000000'
SPOUT_DODT = '00008C420000B44200008041000080420000C041000096430000803F04020000AA000400'


def test_a_decal_texture_in_no_archive_is_left_out_and_counted(tmp_path, monkeypatch):
    """TX00 found in the export is staged and kept; TX01 in no layer (Old World Blues' energy cell decal names a
    path no archive ships) is left out, counted, and the build goes on."""
    (tmp_path / 'textures' / 'a').mkdir(parents=True)
    (tmp_path / 'textures' / 'a' / 'here.dds').write_bytes(b'x')
    monkeypatch.setattr(D, 'export_file', lambda export_dir, rel: Path(export_dir) / rel)
    staged, written = [], []
    monkeypatch.setattr(D, 'copy_texture', lambda export_dir, data_dir, source: staged.append(source))
    decals = D.Decals.__new__(D.Decals)
    decals.dodt, decals.builder = {}, SimpleNamespace(
        export_dir=tmp_path, data_dir=None, counts=Counter(),
        writer=SimpleNamespace(add_record=lambda sig, rec: written.append(rec)))
    decals.record(0x04000800, {'FormID': '01000800', 'EditorID': 'Cell', 'TX00': 'a\\here.dds', 'TX01': 'a\\gone.dds'})
    tags = [tag for tag, _ in subrecords(written[0][24:])]
    assert staged == ['textures\\a\\here.dds'] and b'TX00' in tags and b'TX01' not in tags
    assert decals.builder.counts['decal textures in no archive (left out)'] == 1


def _impacts(texture_sets: dict) -> tuple:
    """(Impacts over `texture_sets` {FNV FormID: TXST record}, the (FormID, type) unplaced_base was asked for)."""
    asked = []
    impacts = Impacts.__new__(Impacts)
    impacts.records = {'IPCT': {}, 'IPDS': {}, 'TXST': texture_sets}
    impacts.builder = SimpleNamespace(unplaced_base=lambda fid, sig, rec: asked.append((fid, sig)) or 0x0312FD,
                                      sounds=SimpleNamespace(descriptor=lambda fnv: 0))
    return impacts, asked


def test_an_impact_keeps_its_decal_texture_set_though_no_reference_places_it():
    """FNV's blood spouts name DecalBloodSplatter01, which no cell places: the impact still writes its decal data
    and texture set, with No Decal Data clear (#164: a null texture set crashed the hit's blood decal)."""
    impacts, asked = _impacts({0x312FD: {'FormID': '000312FD', 'EditorID': 'DecalBloodSplatter01'}})
    subs = dict(subrecords(impacts._impact({'DATA': SPOUT_DATA, 'DODT': SPOUT_DODT, 'DNAM': '000312FD'})))
    assert asked == [(0x312FD, 'TXST')]
    assert struct.unpack('<I', subs[b'DNAM'])[0] == 0x312FD and b'DODT' in subs
    assert subs[b'DATA'][20] & NO_DECAL == 0


def test_an_impact_whose_decal_is_no_texture_set_has_no_decal_data():
    """A DNAM naming no texture set in the export leaves the impact No Decal Data, without DODT or DNAM."""
    impacts, asked = _impacts({})
    subs = dict(subrecords(impacts._impact({'DATA': SPOUT_DATA, 'DODT': SPOUT_DODT, 'DNAM': '000312FD'})))
    assert not asked and b'DNAM' not in subs and b'DODT' not in subs
    assert subs[b'DATA'][20] & NO_DECAL


def test_an_unplaced_base_joins_the_bases_and_is_made_once():
    """unplaced_base() adds a base no reference places to `bases` and makes it through its type's converter, once;
    a base already in `bases` keeps its record."""
    builder = CellBuilder.__new__(CellBuilder)
    made = []
    builder.bases, builder.made, builder.fnv_id = {0x907: ('TXST', {'EditorID': 'placed'})}, {}, lambda fid: fid
    builder.in_masters = None
    builder.decal = lambda fid, sig, rec: made.append(rec['EditorID']) or fid + 0x100
    assert builder.unplaced_base(0x905, 'TXST', {'EditorID': 'spout'}) == 0xA05
    assert builder.unplaced_base(0x905, 'TXST', {'EditorID': 'spout'}) == 0xA05
    assert builder.unplaced_base(0x907, 'TXST', {'EditorID': 'other'}) == 0xA07
    assert made == ['spout', 'placed'] and builder.bases[0x905] == ('TXST', {'EditorID': 'spout'})
