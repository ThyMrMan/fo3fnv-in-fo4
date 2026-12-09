"""FO3/FNV's kill XP, level cap and level-up timing on Fallout 4 (spike.leveling, combat_feel's XP settings).

See: docs/reference/fallout_leveling.md#what-we-convert
"""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fo4_import.spike import combat_feel as F
from fo4_import.spike import leveling as L
from fo4_import.spike.perks import effect_blocks
from tes5_import.base.tes5_reader import subrecords

#: FalloutNV.esm's kill settings (its GMSTs; the NPC rewards are FalloutNV.exe's defaults, which no plugin sets).
FNV = {**{f'iXPLevelKillNPC{t}': v for t, v in zip(L.TIERS, (0, 1, 7, 10, 13))},
       **{f'iXPRewardKillNPC{t}': v for t, v in zip(L.TIERS, (0, 10, 20, 30, 50))},
       **{f'iXPLevelKillCreature{t}': v for t, v in zip(L.TIERS, (1, 3, 6, 9, 12))},
       **{f'iXPRewardKillOpponent{t}': v for t, v in zip(L.TIERS, (1, 5, 10, 25, 50))}}
CAP, NPC = 0x01000ABC, 0x00013794


def _leveling(plugin: str = 'FalloutNV.esm') -> L.Leveling:
    """A Leveling over a stand-in builder whose cap global is CAP."""
    ids = iter((0x01000ABB, CAP, 0x01000ABD, 0x01000ABE))
    builder = SimpleNamespace(new_id=lambda owner, key: next(ids), keywords={'ActorTypeNPC': NPC},
                              export_dir=Path('export') / plugin, counts=Counter())
    return L.Leveling(builder, FNV)


def _reward(tiers: list, person: int, level: int) -> float:
    """The reward of the one tier `level` falls in."""
    found = [r for p, above, top, r in tiers if p == person and (above is None or level > above)
             and (top is None or level <= top)]
    assert len(found) == 1
    return found[0]


def test_kill_xp_is_the_tier_of_the_victims_level():
    """FindPairValue's first tier the level does not pass: a level-8 person 30, level 20 50; a level-1 bloatfly 1,
    a level-4 creature 10, level 12 50, level 30 the last tier's 50."""
    tiers = L.kill_tiers(FNV)
    assert _reward(tiers, 1, 1) == 10 and _reward(tiers, 1, 8) == 30 and _reward(tiers, 1, 20) == 50
    assert _reward(tiers, 0, 1) == 1 and _reward(tiers, 0, 4) == 10 and _reward(tiers, 0, 12) == 50
    assert _reward(tiers, 0, 30) == 50


def test_a_tier_no_level_reaches_is_left_out():
    """A level setting not above an earlier one's never matches."""
    flat = {**FNV, 'iXPLevelKillCreatureEasy': 1}
    assert len([t for t in L.kill_tiers(flat) if t[0] == 0]) == 4


def test_the_perk_entries_set_kill_xp_and_zero_xp_from_the_cap():
    """Ten Mod Kill Experience entries on the victim's tab (ActorTypeNPC and GetLevel), then Mod Exp Set Value 0 at
    GetLevel >= the cap global, last by priority."""
    blocks = effect_blocks(list(subrecords(_leveling().effects(6))))
    kills, (cap,) = blocks[:-1], blocks[-1:]
    assert len(kills) == 10
    assert all(data[:3] == bytes([L.KILL_XP, 1, L.KILL_TABS]) and list(tabs) == [L.VICTIM_TAB] for data, tabs, _ in kills)
    data, tabs, params = cap
    assert data[:3] == bytes([L.MOD_EXP, 1, L.EXP_TABS])
    op, value, func = struct.unpack_from('<B3xfH', tabs[0], 6)
    assert op == L.AT_LEAST | 0x04 and struct.pack('<f', value) == struct.pack('<I', CAP)
    assert dict(params)[b'EPFD'] == struct.pack('<f', 0.0) and dict(params)[b'EPFB'] == struct.pack('<H', 16)


def test_new_vegas_raises_the_cap_per_story_dlc_and_fallout3_by_its_global():
    """FNV: 5 for each of its four story DLCs installed; FO3 none (Broken Steel overrides the constant global)."""
    forms, values = _leveling().properties()
    assert forms == {'MaxCharacterLevel': 0x01000ABB, 'LevelCap': CAP}
    assert values['CapRaise'] == ('int', 5) and len(values['CapRaisePlugins'][1]) == 4
    assert _leveling('Fallout3.esm').properties()[1] == {'CapRaisePlugins': ('strings', []), 'CapRaise': ('int', 0)}


def test_xp_settings_drop_the_intelligence_bonus_and_carry_the_kill_share():
    """No XP per Intelligence; a 40 % kill share is 0.40 of Health."""
    out = F.fo4_settings({'iXPDeathRewardHealthThreshold': 40.0})
    assert out['fXPModMult'] == 0.0 and out['fXPDeathRewardHealthThreshold'] == 0.4
