"""FNV's NPC gunfire on Fallout 4 (spike.npc_gunfire): fire chance, bursts, pauses and the NPC cone."""

import math
import struct
from types import SimpleNamespace

from fo4_import.spike import npc_gunfire as G
from fo4_import.spike.gun_spread import WOBBLE
from fo4_import.spike.type_tests import anim_keyword
from fo4_import.spike.weapon_skills import MULTIPLY, SPREAD, SPREAD_TABS, WEAPON_TAB, not_player


def test_npcs_always_fire_and_burst_and_pause_for_fnvs_times():
    """Fire chance 1 at any Offensive; every burst FNV's 1.5 s, every cooldown its 0.5 s; no FO4-only terms."""
    out = G.gunfire_settings({G.BURST: 1.5, G.PAUSE: 0.5})
    assert out['fCombatRangedGunAttackChanceMin'] == out['fCombatRangedGunAttackChanceMax'] == 1.0
    assert {out[n] for n in G.BURST_TIMES} == {1.5} and {out[n] for n in G.PAUSE_TIMES} == {0.5}
    assert {out[n] for n in G.ZEROED} == {0.0} and len(G.ZEROED) == 29
    assert 'fCombatRangedGunFireWaitCrippledMultipleTimeMax' in G.ZEROED
    assert 'fCombatRangedGunBurstFireCrippledSingleMultMin' in G.ZEROED
    assert 'fAimModelAIAccuracyConeMaxExtentOffsetMin' in G.ZEROED
    assert G.gunfire_settings({})[G.BURST_TIMES[0]] == 1.0


def _gun(anim: int, flags1: int, delays: tuple) -> tuple:
    """A (record, stack) pair of an FNV WEAP with a 136-byte DNAM."""
    dnam = bytearray(136)
    struct.pack_into('<I', dnam, 0, anim)
    dnam[G.FLAGS1] = flags1
    struct.pack_into('<2f', dnam, G.SEMI_DELAY, *delays)
    return SimpleNamespace(body=b'DNAM' + struct.pack('<H', len(dnam)) + bytes(dnam)), ()


def test_the_semi_automatic_wait_has_the_mean_of_fnvs_npc_delays():
    """Semi-automatic guns' mean delay (0.15 and 0.3) x 4; automatic guns and melee weapons left out."""
    out = G.semi_auto_wait([_gun(3, 0, (0.0, 0.3)), _gun(5, 0, (0.1, 0.5)), _gun(6, 0x2, (2.0, 4.0)),
                            _gun(1, 0, (5.0, 5.0))])
    assert set(out) == set(G.SEMI_WAIT) and all(math.isclose(v, 4 * 0.225, rel_tol=1e-6) for v in out.values())
    assert G.semi_auto_wait([_gun(6, 0x2, (2.0, 4.0))]) == {}


def test_an_npcs_cone_is_fnvs_wobble_over_the_players_sway_by_animation_type():
    """One non-player entry per gun animation type, scaling the cone by 15 / (sqrt 3 x its wobble); none at 0."""
    builder = SimpleNamespace(type_keywords=SimpleNamespace(keyword=lambda edid: 0x0B000000 + len(edid)))
    entries = G.NpcSway(builder, {G.NPC_WOBBLE: 15.0}).entries()
    assert len(entries) == len(WOBBLE)
    (data, tabs, params), (anim, sway) = entries[0], sorted(WOBBLE.items())[0]
    assert data == bytes([SPREAD, MULTIPLY, SPREAD_TABS]) and tabs[0] == not_player()
    assert struct.pack('<I', 0x0B000000 + len(anim_keyword(anim))) in tabs[WEAPON_TAB]
    assert math.isclose(struct.unpack('<f', params[1][1])[0], 15.0 / (math.sqrt(3.0) * sway), rel_tol=1e-6)
    assert G.NpcSway(builder, {}).entries() == []
