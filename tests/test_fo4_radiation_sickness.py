"""The source's radiation sickness stages and FO4's max Health cut (spike.radiation_sickness)."""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import radiation_sickness as RS
from fo4_import.spike import records as R
from fo4_import.spike.perks import SPELL_TEMPLATE
from record_convert.base.writer import pack_subrecord

#: FalloutNV.esm's RADS stages (threshold, spell) and two of their spells.
STAGES = [(200, 0x32DEE), (400, 0x32DEF), (1000, 0x33597)]
SPELLS = ({'FormID': '00032DEE', 'EditorID': 'Radiation200', 'EffectCount': '1', 'Effect[0].EFID': 'ReduceEndurance'},
          {'FormID': '00032DEF', 'EditorID': 'Radiation400', 'EffectCount': '2', 'Effect[0].EFID': 'ReduceEndurance',
           'Effect[1].EFID': 'Unknown'})


def _sickness(monkeypatch) -> 'RS.RadiationSickness':
    """A RadiationSickness on STAGES and SPELLS whose constant effects carry 0xE00 + the effect's index, but an
    Unknown effect; records go to builder.written."""
    monkeypatch.setattr(RS, 'stages', lambda: STAGES)
    monkeypatch.setattr(RS, 'export_records', lambda folder, sig: SPELLS)
    written = []

    def constant(rec, key):
        """The effect pair FO4 would carry, or None for Unknown."""
        if rec[f'{key}.EFID'] == 'Unknown':
            return None
        own = R.pack_ctda(0, 0.0, C.FO4.index('HasPerk'), 0x11C1) if rec['EditorID'] == 'Radiation200' else b''
        return pack_subrecord('EFID', struct.pack('<I', 0xE00 + int(key[7]))), own

    perks = SimpleNamespace(constant_effect=constant, vanilla={SPELL_TEMPLATE: (1, {b'ETYP': bytes(4),
                                                                                  b'SPIT': bytes(12)})})
    builder = SimpleNamespace(counts=Counter(), export_dir='x', perks=perks, written=written,
                              writer=SimpleNamespace(derive_formid=lambda site, key: 0x0100A000,
                                                     add_record=lambda sig, rec: written.append((sig, rec))))
    return RS.RadiationSickness(builder, 1)


def _ctdas(record: bytes) -> list:
    """(operator, value, function, parameter 1) of each CTDA in `record`."""
    return [struct.unpack_from('<B3xfH2xI', record, i + 6) for i in range(len(record)) if record[i:i + 4] == b'CTDA']


def test_rads_cost_no_max_health_below_the_top_stage(monkeypatch):
    """Mod Rads for Rad Health Max (106) Set 0 while GetValue Rads < 1000 or (OR flag 1) the owner is not the player,
    so FO4's cut kills at 1000 only, and the player alone.
    See: docs/reference/fallout_chems_radiation.md#sickness-ours
    """
    (data, tabs, params), = _sickness(monkeypatch).entries()
    rads = actor_value_form('Rads', 1)
    assert data == bytes([106, 1, 1]) and struct.unpack('<f', params[1][1]) == (0.0,)
    assert _ctdas(tabs[0]) == [(0x81, 1000.0, C.FO4.index('GetValue'), rads), (0, 0.0, C.FO4.index('GetIsID'), 7)]


def test_each_stage_below_the_top_holds_its_spells_effects_to_its_range_on_the_player(monkeypatch):
    """200-400 gets Radiation200's effect, 400-1000 Radiation400's; an effect FO4 lacks is counted; the top stage
    is FO4's own death. The spell's own HasPerk test comes after the range.
    See: docs/reference/fallout_chems_radiation.md#perk-list-race
    """
    sickness = _sickness(monkeypatch)
    assert sickness.ability() == 0x0100A000
    (sig, record), = sickness.builder.written
    rads, get, is_id = actor_value_form('Rads', 1), C.FO4.index('GetValue'), C.FO4.index('GetIsID')
    assert sig == 'SPEL' and record.count(struct.pack('<I', 0xE00)) == 2
    assert _ctdas(record) == [(0x60, 200.0, get, rads), (0x80, 400.0, get, rads), (0, 1.0, is_id, 7),
                              (0, 0.0, C.FO4.index('HasPerk'), 0x11C1),
                              (0x60, 400.0, get, rads), (0x80, 1000.0, get, rads), (0, 1.0, is_id, 7)]
    assert sickness.builder.counts['radiation sickness effect left out (Unknown)'] == 1


def test_a_game_without_stages_gets_nothing(monkeypatch):
    """No RADS records: no entry, no ability."""
    sickness = _sickness(monkeypatch)
    sickness.stages = []
    assert sickness.entries() == [] and sickness.ability() is None
