"""A screen effect's own sound: dumped by the exporter, played by the script applying the effect.

See: docs/fork/fo4_pipeline.md#imod-sounds
"""
import struct

from fo3fnv_export.plugin_reader import Record, Subrecord
from fo3fnv_export.record_types.falloutnv import FALLOUT_BASE_EXPORTERS
from script_convert import target
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from tests.test_fo4_error_checks import export_file


def _exported(subs: list) -> list:
    """The lines of an IMAD holding `subs` [(tag, bytes)]."""
    rec = Record('IMAD', 0, 0, 0x1234, [Subrecord(tag, data) for tag, data in subs])
    return FALLOUT_BASE_EXPORTERS['IMAD'](rec)


def test_the_exporter_dumps_both_sounds():
    """RDSD and RDSI by FormID; a modifier without them has only its name."""
    named = ('EDID', b'StingISFX\0')
    assert _exported([named, ('RDSD', struct.pack('<I', 0x600)), ('RDSI', struct.pack('<I', 0x601))]) == [
        'EditorID=StingISFX', 'RDSD.IntroSound=00000600', 'RDSI.OutroSound=00000601']
    assert _exported([named]) == ['EditorID=StingISFX']


def test_a_script_applying_one_plays_its_sound(monkeypatch, tmp_path):
    """Both spellings of the command; a modifier without a sound is only applied, and removing one plays nothing."""
    export_file(tmp_path, 'SCPT', [['FormID=00000800', 'EditorID=T', 'SCHR.Type=1']])
    export_file(tmp_path, 'TERM', [['FormID=00000700', 'EditorID=Terminal']])
    export_file(tmp_path, 'SOUN', [['FormID=00000600', 'EditorID=Stinger']])
    export_file(tmp_path, 'IMAD', [['FormID=00000900', 'EditorID=StingISFX', 'RDSD.IntroSound=00000600'],
                                   ['FormID=00000901', 'EditorID=QuietISFX']])
    xref = CrossRefGraph()
    xref.load_from_export(str(tmp_path), workers=1)
    monkeypatch.setenv(target.TARGET_ENV, target.FALLOUT4)
    source = ('scn T\nbegin GameMode\n  imod StingISFX\n  ApplyImageSpaceModifier stingisfx\n  imod QuietISFX\n'
              '  rimod StingISFX\nend\n')
    out = ScriptConverter(xref).convert_standalone('T', source, 'Quest', 'T')
    assert 'ImageSpaceModifier Property StingISFX Auto' in out and 'Sound Property Stinger Auto' in out
    assert (out.count('StingISFX.Apply('), out.count('Stinger.Play(Game.GetPlayer())')) == (2, 2)
    assert (out.count('QuietISFX.Apply('), out.count('StingISFX.Remove()')) == (1, 1)
