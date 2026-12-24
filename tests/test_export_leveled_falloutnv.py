"""FO3/FNV leveled-spawn fields export: a list's global chance none, a placed actor's zone and level modifier.

See: docs/reference/fallout_leveled_lists.md#ours
"""

import struct

from fo3fnv_export.plugin_reader import Record, Subrecord
from fo3fnv_export.record_types.falloutnv import export_deltas


def _lines(sig: str, subs: list) -> dict:
    """export_deltas of a `sig` record holding `subs` [(tag, bytes)], as {key: value}."""
    rec = Record(sig, 0, 0, 0x1234, [Subrecord(tag, data) for tag, data in subs])
    return dict(line.split('=', 1) for line in export_deltas(rec))


def test_leveled_lists_export_their_global():
    """LVLG on LVLI, LVLN and LVLC comes out as LVLG.Global; none without one."""
    for sig in ('LVLI', 'LVLN', 'LVLC'):
        assert _lines(sig, [('LVLG', struct.pack('<I', 0x000A1B2C))])['LVLG.Global'] == '000A1B2C'
    assert 'LVLG.Global' not in _lines('LVLI', [])


def test_placed_actors_export_zone_and_level_modifier():
    """XEZN and XLCM on ACHR, ACRE and REFR come out under their keys."""
    subs = [('XEZN', struct.pack('<I', 0x0001F00D)), ('XLCM', struct.pack('<i', 3))]
    for sig in ('ACHR', 'ACRE', 'REFR'):
        got = _lines(sig, subs)
        assert (got['XEZN.EncounterZone'], got['XLCM.LevelModifier']) == ('0001F00D', '3')
    assert 'XLCM.LevelModifier' not in _lines('ACHR', [])


def test_worldspaces_export_their_zone():
    """A WRLD's XEZN comes out as XEZN.EncounterZone."""
    assert _lines('WRLD', [('XEZN', struct.pack('<I', 0x42))])['XEZN.EncounterZone'] == '00000042'
