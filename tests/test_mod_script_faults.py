"""Script lines of Fallout 3 mods that each broke a whole script (#487)."""

import pytest

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.scro_refs import named_ids
from script_convert.target import TARGET_ENV
from script_convert.terminal_fragments import terminal_fragments_psc

RECORDS = (('00000014', 'PlayerREF', 'ACHR'), ('0000000F', 'Caps001', 'MISC'), ('06000EA7', 'RangerCap', 'ARMO'),
           ('00001000', 'LucyWest', 'NPC_'), ('00001001', 'LucyHouse', 'CELL'), ('00001002', '00DeadNote', 'NOTE'))


@pytest.fixture
def xref(monkeypatch):
    """A graph of RECORDS, converting for Fallout 4."""
    monkeypatch.setenv(TARGET_ENV, 'fallout4')
    graph = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        graph.formid_to_edid[fid], graph.edid_to_formid[edid.lower()], graph.record_type[fid] = edid, fid, sig
    return graph


def test_a_raw_formid_becomes_the_listed_form(xref):
    """Whatever plugin index it was typed with, and as short as `f`."""
    body = 'X.additem 01000ea7 1 ; cap\r\nX.equipitem 01000ea7\r\nplayer.additem f 75'
    assert named_ids(body, ['06000EA7', '0000000F'], xref) == (
        'X.additem RangerCap 1 ; cap\r\nX.equipitem RangerCap\r\nplayer.additem Caps001 75')


def test_dialogue_without_a_reference_list_names_the_games_own_forms(xref):
    """Another plugin's index is not certain there."""
    assert named_ids('player.additem f 75\nX.additem 01000ea7 1', [], xref) == (
        'player.additem Caps001 75\nX.additem 01000ea7 1')


def test_a_killer_test_goes_into_a_number_as_one(xref):
    """`set x to (IsKiller Player)` into a short."""
    conv = ScriptConverter(xref)
    out = conv.convert_standalone('S', 'scn S\nshort byPlayer\nbegin GameMode\nset byPlayer to (IsKiller Player)\nend',
                                  'Actor', 'S')
    line = next(row.strip() for row in out.splitlines() if row.strip().startswith('byPlayer ='))
    assert 'GetKiller() ==' in line and line.endswith(') as Int')


def test_numbers_and_own_variables_stay(xref):
    """A count of 15 is no FormID, nor is a variable called f."""
    body = 'short f\nset f to 15\nplayer.additem Caps001 15\nplayer.additem f 1'
    assert named_ids(body, ['0000000F'], xref) == body


def test_a_cell_owner_used_as_an_actor_gives_its_base(xref):
    """Its property is an Actor by then; the native takes the base record."""
    conv = ScriptConverter(xref)
    conv.sc.property_refs['LucyWest'] = 'Actor'
    out = '\n'.join(conv.convert_fragment('SetCellOwnership LucyHouse LucyWest', 'Quest'))
    assert 'LucyHouse.SetActorOwner(LucyWest.GetActorBase())' in out


def test_a_note_named_with_a_digit_first_is_given_by_its_property(xref):
    """No Papyrus name starts with a digit."""
    term = {'FormID': '00002000', 'ItemCount': '1', 'Item[0].Flags': '1', 'Item[0].Note': '00001002'}
    out = terminal_fragments_psc(term, xref)
    assert 'AddItem(d00DeadNote, 1)' in out


def converted(xref, body: str, extends: str, name: str = 'S') -> str:
    """The Papyrus of a script `body`."""
    return ScriptConverter(xref).convert_standalone(name, f'scn {name}\n{body}', extends, name)


def test_a_reference_asked_an_actors_question_is_cast_when_it_is_filled(xref):
    """GetTalkedToPC is an actor's command on Fallout 4 only (#491)."""
    out = converted(xref, 'ref who\nbegin GameMode\nset who to GetLinkedRef\nif who.GetTalkedToPC\nset who to 0\n'
                          'endif\nend', 'Actor')
    assert 'Actor Property who' in out and 'who = GetLinkedRef() as Actor' in out


def test_a_decimal_game_setting_goes_into_a_whole_number(xref):
    """By the setting's first letter: a whole number needs no cast."""
    out = converted(xref, 'short a\nbegin GameMode\nset a to GetGameSetting fRatio\nset a to GetGameSetting iCount\nend',
                    'Quest')
    assert 'a = Game.GetGameSettingFloat("fRatio") as Int' in out
    assert 'a = Game.GetGameSettingInt("iCount")\n' in out


def test_an_effects_bare_commands_act_on_its_target(xref):
    """An effect is not an actor and holds nothing."""
    out = converted(xref, 'begin ScriptEffectStart\nif GetUnconscious == 0\nDrop Caps001 1\nendif\nend',
                    'ActiveMagicEffect')
    assert 'akTarget.IsUnconscious()' in out and 'akTarget.DropObject(Caps001, 1)' in out


def test_an_inventory_is_read_by_index(xref):
    """FOSE's GetNumItems and GetInventoryObject; the item is a base form."""
    out = converted(xref, 'ref item\nshort n\nbegin GameMode\nset n to PlayerREF.GetNumItems\n'
                          'set item to PlayerREF.GetInventoryObject n\nend', 'Quest')
    assert 'n = Game.GetPlayer().GetInventoryItems().Length' in out and 'Form Property item' in out
    assert 'item = Game.GetPlayer().GetInventoryItems()[n]' in out
