"""FO3/FNV GetWeaponAnimType reads the weapon's Fallout animation type, not Skyrim's weapon type.

See: docs/commentary/script_convert.md#fallout-weapon-anim-type
"""

from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph


def test_a_rifle_check_reads_the_fallout_type():
    """Sunny's bottles accept types 4-8; a converted rifle is a Skyrim crossbow, so Skyrim's type cannot say."""
    src = ('scn T\nbegin OnHitWith\n  if Player.GetWeaponAnimType > 3 && Player.GetWeaponAnimType < 9\n'
           '    return\n  endif\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ObjectReference', 'T')
    assert 'FormList Property TES4WeapAnimType5 Auto' in out
    assert '5 * (TES4WeapAnimType5.HasForm((Game.GetPlayer() as Actor).GetEquippedWeapon()) as Int)' in out
    assert 'GetEquippedItemType' not in out
