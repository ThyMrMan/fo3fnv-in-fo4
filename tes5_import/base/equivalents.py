"""Oblivion records that the engines name by FormID: the races, and the items every game has."""


# ---------------------------------------------------------------------------
# TES4 race FormID → EditorID mapping (from Oblivion.esm RACE export)
# ---------------------------------------------------------------------------

TES4_RACE_FID_TO_EDID = {
    0x00000907: 'Imperial',
    0x000191C1: 'DarkElf',
    0x000191C0: 'Orc',
    0x00019204: 'HighElf',
    0x000224FC: 'Breton',
    0x000224FD: 'Nord',
    0x000223C7: 'Khajiit',
    0x000223C8: 'WoodElf',
    0x00023FE9: 'Argonian',
    0x00000D43: 'Redguard',
    0x00038010: 'Dremora',
    0x0005308E: 'Sheogorath',
    0x0001208F: 'GoldenSaint',
    0x0001208E: 'DarkSeducer',
    0x00000019: 'Imperial',    # VampireRace → Imperial
}


# ---------------------------------------------------------------------------
# Engine-hardcoded ITEM substitutions: raw TES4 FormID -> Skyrim.esm FormID.
TES4_ITEM_FORMID_TO_SKYRIM = {
    0x0000000F: 0x0000000F,  # Gold001 → Skyrim.esm Gold001 (currency)
    0x0000000A: 0x0000000A,  # Lockpick/BobbyPin → Skyrim.esm Lockpick (LKPK)
    0x0000000B: 0x0003A070,  # DASkeletonKey → Skyrim.esm TG08SkeletonKey (SKLK)
}
