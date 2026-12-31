"""SetCellImageSpace and SetZoneRespawns: the converted calls, the imagespaces a build writes for them, F3NV.dll's part.

See: docs/fork/fo4_pipeline.md#place-commands
"""

import re
from pathlib import Path

import pytest

from fo4_import.spike import imagespace as IM
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'fo4_runtime/fo4_condition'

#: (FormID, EditorID, signature) for the fixture's records.
RECORDS = (('00000001', 'FortZone', 'ECZN'), ('00000002', 'PlayerHouse', 'CELL'), ('00000003', 'LoveTheme', 'IMGS'))


@pytest.fixture
def converted(monkeypatch):
    """The converted text of a quest script with one GameMode line."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'Fallout3.esm')
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig

    def convert(line: str) -> str:
        """`line` in a GameMode block, converted."""
        return ScriptConverter(xref).convert_standalone('T', f'scn T\nbegin GameMode\n{line}\nend\n', 'Quest', 'T')
    return convert


@pytest.mark.parametrize('line', ['SetCellImageSpace PlayerHouse LoveTheme', 'SetCellImageSpace PlayerHouse, LoveTheme'])
def test_an_image_space_goes_by_name(converted, line):
    """Papyrus has no type for one, so no property is declared."""
    text = converted(line)
    assert 'TES4Polyfill.SetCellImageSpace(PlayerHouse, "LoveTheme")' in text
    assert re.search(r'^Cell Property PlayerHouse Auto', text, re.M) and 'Property LoveTheme' not in text


@pytest.mark.parametrize(('value', 'want'), [('0', 'false'), ('1', 'true')])
def test_a_zone_keeps_what_was_cleared(converted, value, want):
    """0 is the engine's Never Resets."""
    text = converted(f'SetZoneRespawns FortZone {value}')
    assert f'TES4Polyfill.SetZoneRespawns(FortZone, {want})' in text
    assert re.search(r'^EncounterZone Property FortZone Auto', text, re.M)


def test_a_build_writes_the_image_spaces_scripts_name(monkeypatch):
    """By name whatever the case; one no script names is left to the cells."""
    texts = ['if x\r\n  SetCellImageSpace House lovetheme\r\nendif', 'setcellimagespace House, Urban01 ; day', 'Vault']
    records = [{'FormID': fid, 'EditorID': name} for fid, name in (('0A', 'LoveTheme'), ('0B', 'Urban01'), ('0C', 'Vault'))]
    monkeypatch.setattr(IM, 'script_texts', lambda folder: texts)
    monkeypatch.setattr(IM, 'export_records', lambda folder, sig: records)
    assert IM.scripted('export') == ['0A', '0B']


def test_the_dll_keeps_the_image_spaces_in_the_save():
    """Fallout 4 saves a zone's flag, but no cell's image space."""
    text = (RUNTIME / 'auxvar.cpp').read_text(encoding='utf-8')
    assert 'RevertImageSpaces();' in text and 'SaveImageSpaces(ser, CHUNK_SPACES, SERIAL_VERSION);' in text
    assert re.search(r'type == CHUNK_SPACES\)\s+LoadImageSpaces\(ser, length\);', text)
    places = (RUNTIME / 'places.cpp').read_text(encoding='utf-8')
    assert '[ADD_CHANGE_SLOT](zone, CHANGE_ZONE_FLAGS)' in places
