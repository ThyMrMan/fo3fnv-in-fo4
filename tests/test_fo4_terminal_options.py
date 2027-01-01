"""A terminal's options convert against the build's full condition forms, so one made early waits for them.

See: docs/fork/fo4_pipeline.md#terminal-conditions
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import conditions as C
from fo4_import.spike import terminals as T
from fo4_import.spike.terminals import Terminals
from record_convert.base.plugin_reader import subrecords

QUEST, KEYCARD, OBJECTIVE_GLOBAL = 0x15ECC9, 0x1645E3, 0x0100A001


def _raw(func: str, p1: int, p2: int, value: float, run_on: int = 0, ref: int = 0) -> str:
    """FNV condition `func p1 p2 == value` as the export's hex."""
    return struct.pack('<B3xfIIIII', 0, value, C.FNV.index(func), p1, p2, run_on, ref).hex()


def _terminals(gate_forms) -> tuple:
    """(Terminals over an array terminal and its sub-menu, records written as (type, record), counts)."""
    terminal = {'FormID': '00000001', 'EditorID': 'Array', 'ItemCount': '3', 'Item[0].Text': 'Check',
                'Item[0].Condition[0].Raw': _raw('GetObjectiveCompleted', QUEST, 75, 0.0),
                'Item[1].Text': 'Password', 'Item[1].SubMenu': '00000002',
                'Item[1].Condition[0].Raw': _raw('GetItemCount', KEYCARD, 0, 1.0, 2, C.PLAYER_REF),
                'Item[2].Text': 'Lost', 'Item[2].Condition[0].Raw': _raw('GetItemCount', 0x999999, 0, 1.0, 2, C.PLAYER_REF)}
    written, counts = [], Counter()
    terms = Terminals.__new__(Terminals)
    terms.records = {1: terminal, 2: {'FormID': '00000002', 'EditorID': 'Sub'}}
    terms.notes, terms.made, terms.looks, terms.held, terms.template = {}, {}, {}, [], {}
    terms.builder = SimpleNamespace(
        counts=counts, fnv_id=lambda fnv: 0x01000000 | fnv,
        writer=SimpleNamespace(add_record=lambda sig, rec: written.append((sig, rec))),
        scripts=SimpleNamespace(gate_forms=gate_forms, entries=lambda scpt: [], dir=None))
    return terms, written, counts


def _forms() -> tuple:
    """(form map, script variables) knowing the objective's mirror and the keycard."""
    return {(QUEST, 75, 'Done'): OBJECTIVE_GLOBAL, KEYCARD: 0x01000000 | KEYCARD, C.PLAYER_REF: C.PLAYER_REF}, {}


def test_a_terminal_made_before_the_forms_are_known_is_written_once_they_are():
    """Its id is given at once; its objective and item options come out then, the item's sub-menu with them."""
    terms, written, counts = _terminals(None)
    assert terms.term(1) == 0x01000001 and terms.term(1) == 0x01000001 and not written
    terms.builder.scripts.gate_forms = _forms()
    terms.write_held()
    records = {struct.unpack_from('<I', rec, 12)[0]: subrecords(rec[24:]) for _, rec in written}
    assert set(records) == {0x01000001, 0x01000002} and counts['TERM'] == 2 and not terms.held
    subs = records[0x01000001]
    assert [struct.unpack('<H', data)[0] for tag, data in subs if tag == b'ITID'] == [1, 2]
    tests = [struct.unpack_from('<H2xI', data, 8) for tag, data in subs if tag == b'CTDA']
    assert tests == [(C.FO4.index('GetGlobalValue'), OBJECTIVE_GLOBAL), (C.FO4.index('GetItemCount'), 0x01000000 | KEYCARD)]


def test_an_option_shows_its_notes_text_or_picture(monkeypatch):
    """A picture is copied and named in VNAM; a voice note shows nothing, as in FNV."""
    terms, written, counts = _terminals(_forms())
    terms.builder.export_dir, terms.builder.data_dir, copied = 'export', 'data', []
    monkeypatch.setattr(T, 'copy_texture', lambda export, data, source: copied.append((export, data, source)))
    terms.notes = {0x10: {'DATA.Type': '1', 'TNAM.Text': 'Log'}, 0x12: {'DATA.Type': '3'},
                   0x11: {'DATA.Type': '2', 'XNAM': 'Interface\\Notes\\Before.dds'}}
    terms.records[1] = {'FormID': '00000001', 'EditorID': 'Lab', 'ItemCount': '3', 'Item[0].Note': '00000010',
                        'Item[1].Note': '00000011', 'Item[2].Note': '00000012'}
    terms.term(1)
    subs = subrecords(written[0][1][24:])
    assert [data[0] for tag, data in subs if tag == b'ANAM'] == [8, 16, 8]
    assert [(tag, data) for tag, data in subs if tag in (b'UNAM', b'VNAM')] == [
        (b'UNAM', b'Log\0'), (b'VNAM', b'fnv\\interface\\notes\\before.dds\0')]
    assert copied == [('export', 'data', 'textures\\interface\\notes\\before.dds')]
    assert counts['terminal note shown left out (no text or picture)'] == 1


def test_a_lost_option_is_counted_under_the_test_that_stops_it():
    """With the forms known, the terminal is written at once."""
    terms, written, counts = _terminals(_forms())
    terms.term(1)
    assert len(written) == 2 and counts['terminal item left out: GetItemCount (Array)'] == 1
