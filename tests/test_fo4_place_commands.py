"""Commands Fallout 4 kept for its console: the converted calls, what a build writes for them, F3NV.dll's part.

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
RECORDS = (('00000001', 'FortZone', 'ECZN'), ('00000002', 'PlayerHouse', 'CELL'), ('00000003', 'LoveTheme', 'IMGS'),
           ('00000004', 'NamedCell', 'MESG'), ('00000005', 'StealthBoy', 'ALCH'), ('00000006', 'KnifePoison', 'ENCH'),
           ('00000007', 'RadScorpionPoison', 'SPEL'), ('00000008', 'GarageDoorREF', 'REFR'),
           ('00000009', 'BearTrapREF', 'REFR'))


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


def test_a_cell_takes_a_messages_title(converted):
    """The player's homes are renamed as they are bought."""
    text = converted('SetCellFullName PlayerHouse  NamedCell')
    assert 'TES4Polyfill.SetCellName(PlayerHouse, NamedCell)' in text
    assert re.search(r'^Cell Property PlayerHouse Auto', text, re.M)
    assert re.search(r'^Message Property NamedCell Auto', text, re.M)


@pytest.mark.parametrize(('item', 'kind', 'call'), [
    ('StealthBoy', 'Potion', 'TES4Polyfill.DispelItem(Game.GetPlayer(), StealthBoy)'),
    ('RadScorpionPoison', 'Spell', 'Game.GetPlayer().DispelSpell(RadScorpionPoison)')])
def test_a_chem_is_dispelled_too(converted, item, kind, call):
    """A spell by Papyrus's own native, a chem by F3NV.dll's."""
    text = converted(f'Player.Dispel {item}')
    assert call in text and re.search(rf'^{kind} Property {item} Auto', text, re.M)


@pytest.mark.parametrize(('line', 'call'), [
    ('BearTrapREF.Reset3DState', 'F3NV_Extender.Reset3DState(BearTrapREF)'),
    ('GarageDoorREF.SetMinimalUse 0', 'F3NV_Extender.SetMinimalUse(GarageDoorREF, false)'),
    ('SetLastExtDoorActivated GarageDoorREF', 'TES4Polyfill.SetLastExteriorDoor(GarageDoorREF)')])
def test_a_references_commands(converted, line, call):
    """A trap's reset, a door paths avoid, the player's place on the map."""
    text = converted(line)
    assert call in text and 'MoveTo' not in text
    assert re.search(r'^ObjectReference Property (BearTrap|GarageDoor)REF Auto', text, re.M)


def test_an_enchantments_dispel_stays_a_note(converted):
    """A build writes one enchantment per weapon, not the source's."""
    text = converted('Player.Dispel KnifePoison')
    assert 'names an enchantment' in text and 'Property KnifePoison' not in text


@pytest.mark.parametrize(('line', 'want'), [('ShowSleepWaitMenu 1', 'true'), ('ShowSleepWaitMenu 1 1', 'true'),
                                            ('ShowSleepWaitMenu 0', 'false')])
def test_the_sleep_menu_opens_without_a_bed(converted, line, want):
    """Its first number is sleep or wait."""
    assert f'TES4Polyfill.ShowSleepWaitMenu({want})' in converted(line)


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
    assert 'MarkChanged(zone, CHANGE_ZONE_FLAGS)' in places and 'MarkChanged(cell, CHANGE_CELL_NAME)' in places
