"""A bare read (`GetTalkedToPC` with no reference) converts to the command's Fallout 4 row on Self.

See: docs/commentary/script_convert.md#bare-self-reads
"""

import pytest

from script_convert.command_rows import COMMAND_ROWS
from script_convert.command_rows_fallout4 import FALLOUT4_ROWS
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.resolve_name import BARE_INERT
from script_convert.target import FALLOUT4, TARGET_ENV


@pytest.mark.parametrize('read, want', [
    ('GetIsAlerted == 1', 'If (Self.IsAlerted())'),
    ('GetTalkedToPC == 0', '!(Self.GetValue(TES4AV_TalkedToPC) != 0.0)'),
    ('GetCurrentAIProcedure == 8', 'TES4Polyfill.AIProcedure(Self) == 8'),
    ('MenuMode == 0', 'TES4Polyfill.MenuMode(0) == 0'),
    ('GetArmorRating > 5', 'Self.GetValue(TES4AV_DamageThreshold) > 5')])
def test_a_bare_read_asks_the_scripts_own_reference(monkeypatch, read, want):
    """The guard reads Self through the row, not the constant 0."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    src = f'scn T\nshort x\nbegin OnLoad\n  if ({read})\n    set x to 2\n  endif\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Actor', 'T')
    assert want in out, out


def test_no_inert_name_has_a_fallout_4_row():
    """The inert list would hide the row."""
    assert not [name for name in BARE_INERT if COMMAND_ROWS.get(name) in FALLOUT4_ROWS]
