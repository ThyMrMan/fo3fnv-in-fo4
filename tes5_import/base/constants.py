"""FormIDs of the globals every game's engine owns."""

# ---------------------------------------------------------------------------
# Lookup tables
# ---------------------------------------------------------------------------


#: Re-exported from `equivalents` so race lookups keep one import site.

# Engine-owned globals, keyed by lowercase EditorID.  Skyrim ships these at the
# SAME FormIDs Oblivion uses (GameYear 0x35 ... TimeScale 0x3A — verified
# against both GLOB dumps), and convert_GLOB deliberately does NOT re-emit them,
# so there is no record of our own for a VMAD property to bind to.  Like Player
# (0x14) they must therefore stay UNSHIFTED: running them through the
# load-order remap produced e.g. `1A000038`, a form that does not exist, and
# the property silently bound to None.  `GameHour.GetValue()` then returned 0.0
# forever — which sits inside every `GameHour <= 0.02` hour-boundary window, so
# Nehrim's chapel bell re-fired on a permanent loop.  Confirmed in
# Papyrus.0.log:
#   "Property Gamehour ... cannot be bound because <nullptr form> (1A000038)
#    is not the right type", then "Cannot call GetValue() on a None object".
ENGINE_GLOBAL_FORMIDS = {
    'gameyear':       0x35,
    'gamemonth':      0x36,
    'gameday':        0x37,
    'gamehour':       0x38,
    'gamedayspassed': 0x39,
    'timescale':      0x3A,
}

