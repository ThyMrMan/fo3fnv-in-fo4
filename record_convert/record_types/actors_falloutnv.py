"""FO3/FNV combat data and health: the AIDT tiers, the aggro radius, and an NPC's health at a level.

See: docs/commentary/record_convert_falloutnv_actors.md
"""

from ..base.text_reader import get_int
from .settings_falloutnv import setting


#: Highest legal TES5 tier: wbAggressionEnum is 0-3, wbConfidenceEnum 0-4, wbAssistanceEnum 0-2.
_MAX_AGGRESSION, _MAX_CONFIDENCE, _MAX_ASSISTANCE = 3, 4, 2


def aidt_tiers(rec: dict) -> tuple:
    """FO3/FNV (Aggression, Confidence) as TES5 tiers, clamped to their enums.

    See: docs/commentary/record_convert_falloutnv_actors.md#aggression-is-already-a-tier
    """
    return (min(get_int(rec, 'AIDT.Aggression'), _MAX_AGGRESSION),
            min(get_int(rec, 'AIDT.Confidence'), _MAX_CONFIDENCE))


def assistance(rec: dict) -> int:
    """FO3/FNV Assistance (helps nobody, allies, friends and allies), the TES5 enum.

    See: docs/commentary/record_convert_falloutnv_actors.md#assistance
    """
    return max(0, min(get_int(rec, 'AIDT.Assistance'), _MAX_ASSISTANCE))


def aggro_radius(rec: dict, get=setting) -> tuple:
    """(Aggro Radius Behavior, (Warn, Warn/Attack, Attack)) for the AIDT: counted warnings out to the radius, attack
    inside radius × fGuardPackageAttackRadiusMult; Warn equals Attack so no warning lands in the Warn sphere, which
    never counts. `get` reads a setting.

    See: docs/commentary/record_convert_falloutnv_actors.md#aggro-radius
    """
    if not get_int(rec, 'AIDT.AggroRadiusBehavior'):
        return 0, (0, 0, 0)
    radius = max(get_int(rec, 'AIDT.AggroRadius'), 0)
    attack = round(radius * get('fGuardPackageAttackRadiusMult'))
    return 1, (attack, radius, attack)


#: ACBS PC Level Mult: Level is then a multiplier of the player's.
_PC_LEVEL_MULT = 0x80


def npc_health(rec: dict, get=setting) -> int:
    """A FO3/FNV NPC's hit points as FalloutNV.exe computes them, 0 for Base Health 0; `get` reads a setting.

    See: docs/commentary/record_convert_falloutnv_actors.md#npc-health
    """
    base = get_int(rec, 'DATA.BaseHealth', 50)
    level = 1 if get_int(rec, 'ACBS.Flags') & _PC_LEVEL_MULT else get_int(rec, 'ACBS.Level', 1)
    endurance = get_int(rec, 'DATA.Endurance') + get('fAVDNPCHealthEnduranceOffset')
    return max(0, int(base + endurance * get('fAVDNPCHealthEnduranceMult')
                      + max(level - 1, 0) * get('fAVDNPCHealthLevelMult'))) if base else 0
