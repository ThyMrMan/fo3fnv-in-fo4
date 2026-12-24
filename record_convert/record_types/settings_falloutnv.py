"""FO3/FNV game settings as the game sees them: the exe's defaults, then the masters' GMSTs, then this plugin's.

The defaults are each exe's own table (fo3fnv_export/<game>_engine_settings.json,
read out of Fallout3.exe and FalloutNV.exe); a plugin's GMST overrides one, as
in game. Fallout3.esm sets `fAVDNPCHealthLevelMult` to 5 over the exe's 20.

See: docs/commentary/record_convert_falloutnv_actors.md#game-settings
"""


#: Setting name -> value for this run's FO3/FNV source; empty for any other.
_SETTINGS: dict = {}


def setting(name: str) -> float:
    """One loaded setting's value; KeyError for a name the game does not have."""
    return _SETTINGS[name]
