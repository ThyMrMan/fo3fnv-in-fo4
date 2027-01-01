"""A base no cell places but another record names is made (CellBuilder.named_base): lights, glow colors, objects.

See: docs/fork/fo4_pipeline.md#named-bases
"""
import collections
import struct
from types import SimpleNamespace

from fo4_import.spike import cell, emittance


def _builder(monkeypatch) -> cell.CellBuilder:
    """A CellBuilder of an export whose one light, 0x71, no reference places."""
    monkeypatch.setattr(cell, 'base_index', lambda export_dir: {0x71: ('LIGH', {'EditorID': 'Explosion768'})})
    builder = object.__new__(cell.CellBuilder)
    builder.export_dir, builder.bases, builder.made = 'x', {}, {}
    builder.counts = collections.Counter()
    builder.base = lambda fid: 0x1000 | fid if fid in builder.bases else None
    return builder


def test_an_unplaced_base_is_made_when_a_record_names_it(monkeypatch):
    """The light joins the build's bases; 0 and a region are no base."""
    builder = _builder(monkeypatch)
    assert builder.base(0x71) is None
    assert (builder.named_base(0x71), builder.named_base(0), builder.named_base(0x99)) == (0x1071, None, None)


def test_a_references_glow_color_comes_from_a_light_no_cell_places(monkeypatch):
    """XEMI names the light's FO4 record, a region its own; one naming neither has none."""
    made = emittance.Emittance(_builder(monkeypatch), 'x')
    made.region = lambda fnv: 0x2000 if fnv == 0x99 else None
    for named, want in (('00000071', 0x1071), ('00000099', 0x2000), ('00000098', None)):
        out = made.xemi({'XEMI.Emittance': named})
        assert out == (b'' if want is None else b'XEMI' + struct.pack('<HI', 4, want))
    assert made.xemi({}) == b'' and isinstance(made.builder, cell.CellBuilder)


def test_a_used_base_list_keeps_only_what_references_place(monkeypatch):
    """placed_bases() of the index."""
    monkeypatch.setattr(cell, 'base_index', lambda export_dir: {1: ('STAT', {}), 2: ('LIGH', {})})
    assert cell.placed_bases(SimpleNamespace(), {2, 3}) == {2: ('LIGH', {})}
