"""The player's Health base on Fallout 4, where the player rules ability adds the source game's base Health gap.

The ability (fo4_import combat_feel.PlayerRules) gives the player FNV's or FO3's base Health over Fallout 4's as a
modifier, which a base write or read does not see. A source script's base write on the player takes the gap off
(`Player.SetAV Health 1` leaves 1, not 21) and a base read adds it, through the global the import fills with the
ability's Health. ForceAV is a base write on Fallout 4 too (SetValue). Other actors, and the current value and Mod,
are unchanged.

See: docs/fork/fo4_combat_feel.md#set-health
"""

from script_convert.target import av_call

#: The global holding the player rules ability's Health, which the import writes and fills.
HEALTH_GAP = 'TES4PlayerHealthGap'
#: The natives writing the base value on Fallout 4 (both SetValue), and the one reading it (GetBaseAV, GetPermAV).
BASE_WRITES, BASE_READ = ('SetActorValue', 'ForceActorValue'), 'GetBaseActorValue'


def player_health(ctx, native: str, av: str, value: tuple) -> 'str | None':
    """The player's base Health call `native` (with `value`) net of the ability's gap; None for another native."""
    writes = native in BASE_WRITES
    if not (writes and value or native == BASE_READ):
        return None
    gap = f'{HEALTH_GAP}.GetValue()'
    ctx.sc.property_refs[HEALTH_GAP] = 'GlobalVariable'
    expr, props = av_call(native, av, (f'({value[0]}) - {gap}',) if writes else ())
    ctx.sc.property_refs.update(props)
    call = f'Game.GetPlayer().{expr}'
    return call if writes else f'({call} + {gap})'
