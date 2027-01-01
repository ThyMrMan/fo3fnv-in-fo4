"""New Vegas's reload, draw and holster speeds as Fallout 4 actor values.

FalloutNV.exe plays every actor's reload (0x8c17c0) and its draw and holster
(0x8c1940) at 1 + (Agility - fAgilityReloadBase) x fAgilityReloadModifier,
times its perks of entry 37 (Rapid Reload) or 38 (Quick Draw). Fallout 4 plays
a reload at 1 + ReloadSpeedMult and has nothing for the other two, which
F3NV.dll plays at 1 + EquipSpeedMult, the helper plugin's. Both values only
add, so a perk's share grows with Agility too. Fallout 3 has no such rule.

See: docs/fork/fo4_combat_feel.md#agility-speeds
"""

from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from script_convert.constants import FALLOUT4_ACTOR_VALUE_IDS

#: FNV entry points of the two speeds.
RELOAD_SPEED, EQUIP_SPEED = 37, 38
#: The actor value of each: Fallout4.exe's own ReloadSpeedMult (a FormID) and the helper plugin's.
SPEED_VALUES = {RELOAD_SPEED: 0x2D3, EQUIP_SPEED: 'EquipSpeedMult'}
#: Fallout 4's Agility.
AGILITY = FALLOUT4_ACTOR_VALUE_IDS['Agility']
#: The range of a S.P.E.C.I.A.L. value, and CTDA greater-or-equal.
SPECIAL_RANGE, AT_LEAST = (1, 10), 0x60


def agility_speed(settings: dict, game: str) -> tuple:
    """(The speed at Agility 1, what each point above adds); (1, 0) for no rule."""
    step = settings.get('fAgilityReloadModifier', 0.0) if game == 'falloutnv' else 0.0
    return 1.0 + (SPECIAL_RANGE[0] - settings.get('fAgilityReloadBase', 0.0)) * step, step


def special_pairs(effect: int, special: int, first: float, step: float, tests: bytes = b'') -> bytes:
    """Pairs of constant `effect`, each under `tests`, adding `first` and `step` for each point of actor value
    `special` above 1."""
    low, high = SPECIAL_RANGE
    get, out = C.FO4.index('GetValue'), effect_pair(effect, first, 0, 0) + tests if first else b''
    return out + b''.join(effect_pair(effect, step, 0, 0) + tests + R.pack_ctda(AT_LEAST, float(n), get, special)
                          for n in range(low + 1, high + 1) if step)


def agility_pairs(perks, agility: tuple) -> bytes:
    """What `agility` (agility_speed) adds to both speeds' actor values, as pairs; none without its rule."""
    first, step = agility
    if not step:
        return b''
    effects = [perks.raise_of(value) for value in SPEED_VALUES.values()]
    return b''.join(special_pairs(effect, AGILITY, first - 1.0, step) for effect in effects if effect)
