"""EditorIDs of the records that hold a TES4 actor's Confidence and flee margin.

See: docs/commentary/record_convert_actors.md#flee-margin
"""


#: The hidden faction whose rank is the actor's authored TES4 Confidence.
FACTION_EDID = 'TES4ConfidenceFaction'

#: The hidden faction whose rank is the actor's flee margin.
MARGIN_FACTION_EDID = 'TES4FleeMarginFaction'

#: The Constant global holding Q, the margin at which fleeing stops.
SCALE_EDID = 'TES4FleeHealthScale'

#: The constant ability whose effects fire once the owner's health is low enough.
FLEE_SPELL_EDID = 'TES4ConfidenceFlee'
