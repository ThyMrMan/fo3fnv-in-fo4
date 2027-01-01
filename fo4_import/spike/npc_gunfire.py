"""FNV's NPC gunfire on Fallout 4: when an NPC fires, how long its bursts and pauses last, how wide its shots go.

FalloutNV.exe fires whenever the gun can, an automatic in bursts of fAutomaticWeaponBurstFireTime with pauses of
fAutomaticWeaponBurstCooldownTime. Fallout4.exe rolls a fire chance and sizes waits, bursts and cooldowns by the
style's Offensive, recoil, distance and crippled arms: gunfire_settings and semi_auto_wait put FNV's there.
FNV's NPC cone is Min Spread + S x fNPCMaxGunWobbleAngle, FO4's the aim model's plus a style offset (set to 0):
NpcSway scales it instead.

See: docs/reference/fallout_ranged_combat.md#ours
"""

import math
import struct

from asset_convert.havok.gun_vocabulary_falloutnv import FNV_AUTOMATIC
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.gun_choice import GUN_TYPES
from fo4_import.spike.gun_spread import WOBBLE
from fo4_import.spike.type_tests import anim_keyword
from fo4_import.spike.weapon_skills import (EQUAL, MULTIPLY, SPREAD, SPREAD_TABS, WEAPON_TAB, float_param, not_fixed,
                                                not_player)
from record_convert.base.plugin_reader import first_sub

#: FNV settings: an automatic's burst and pause (FalloutNV.exe 0x9d0a30), an NPC's wobble at S = 1 (0x523150).
BURST, PAUSE, NPC_WOBBLE = 'fAutomaticWeaponBurstFireTime', 'fAutomaticWeaponBurstCooldownTime', 'fNPCMaxGunWobbleAngle'
_GUN = 'fCombatRangedGun'
#: FO4's semi-automatic wait, rand(0, rand(0, lerp(Max, Min, Offensive))) (Fallout4.exe 0x14101d810).
SEMI_WAIT = (f'{_GUN}FireWaitTimeMin', f'{_GUN}FireWaitTimeMax')
#: FNV WEAP DNAM: Flags1 (u8) and Semi-Automatic Fire Delay Min, Max (floats; xEdit's wbDefinitionsFNV).
FLAGS1, SEMI_DELAY = 12, 128
#: FO4 settings at 1: the fire chance per pass, lerp(Min, Max, Offensive) (Fallout4.exe 0x14101d7e0).
ALWAYS = (f'{_GUN}AttackChanceMin', f'{_GUN}AttackChanceMax')
#: FO4 burst length by recoil (0x14101dc90) and cooldown by recoil (0x14101e160): FNV's burst and pause.
BURST_TIMES = tuple(f'{_GUN}BurstFireTime{x}' for x in ('Min', 'Mid', 'Max', 'Continuous'))
PAUSE_TIMES = tuple(f'{_GUN}CooldownRecoilTime{x}' for x in ('Min', 'Mid', 'Max'))
_CRIPPLED = tuple(f'Crippled{n}{x}' for n in ('Single', 'Multiple') for x in ('Min', 'Max'))
#: FO4 terms FNV lacks, at 0: Offensive's, recoil's, limbs' and speed's waits and spreads; the cone's style offset.
ZEROED = (*SEMI_WAIT, *(f'{_GUN}FireWait{t}' for t in ('RecoilTimeMin', 'RecoilTimeMax',
                                           'MovementSpeedMultMin', 'MovementSpeedMultMax')),
          *(f'{_GUN}FireWait{c[:-3]}Time{c[-3:]}' for c in _CRIPPLED),
          f'{_GUN}BurstFireTimeVarianceMult', f'{_GUN}BurstFireTimeDistanceMult',
          *(f'{_GUN}BurstFire{c[:-3]}Mult{c[-3:]}' for c in _CRIPPLED),
          f'{_GUN}CooldownTimeMin', f'{_GUN}CooldownTimeMax', f'{_GUN}CooldownTimeVarianceMult',
          *(f'{_GUN}Cooldown{c[:-3]}Time{c[-3:]}' for c in _CRIPPLED),
          f'{_GUN}CooldownMovementSpeedMultMin', f'{_GUN}CooldownMovementSpeedMultMax',
          *(f'fAimModelAIAccuracyCone{e}ExtentOffset{x}' for e in ('Min', 'Max') for x in ('Min', 'Max')))


def semi_auto_wait(weapons) -> dict:
    """FireWaitTime Min and Max at the x whose rand(0, rand(0, x)), mean x / 4, is the mean of FNV's NPC delay
    rand(Semi-Automatic Fire Delay Min, Max) over the semi-automatic guns in `weapons` ((record, _) pairs); {}
    without one.
    See: docs/reference/fallout_ranged_combat.md#ours
    """
    delays = []
    for rec, _ in weapons:
        dnam = first_sub(rec.body, b'DNAM') or b''
        if (len(dnam) >= SEMI_DELAY + 8 and struct.unpack_from('<I', dnam)[0] in GUN_TYPES
                and not dnam[FLAGS1] & FNV_AUTOMATIC):
            delays.append(sum(struct.unpack_from('<2f', dnam, SEMI_DELAY)) / 2.0)
    return dict.fromkeys(SEMI_WAIT, 4.0 * sum(delays) / len(delays)) if delays else {}


def gunfire_settings(fnv: dict) -> dict:
    """{FO4 GMST EditorID: value} giving NPC gunfire the source's pace (FNV's `fnv` settings, fnv_settings).
    See: docs/reference/fallout_ranged_combat.md#ours
    """
    return {**dict.fromkeys(ZEROED, 0.0), **dict.fromkeys(ALWAYS, 1.0),
            **dict.fromkeys(BURST_TIMES, float(fnv.get(BURST, 1.0))),
            **dict.fromkeys(PAUSE_TIMES, float(fnv.get(PAUSE, 1.0)))}


class NpcSway:
    """The combat rules perk's cone entries for anyone but the player, per gun animation type without a fixed cone:
    fNPCMaxGunWobbleAngle over the player's sway (gun_spread: R = sqrt(3) x WOBBLE x S at Min Spread 0).
    See: docs/reference/fallout_ranged_combat.md#ours
    """

    def __init__(self, builder, settings: dict):
        """FNV's `settings` (fnv_settings)."""
        self.builder, self.wobble = builder, float(settings.get(NPC_WOBBLE, 0.0))

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: Mod Cone-of-fire Mult x the ratio, by animation type; none without a wobble."""
        if not self.wobble:
            return []
        keyword, has = self.builder.type_keywords.keyword, C.FO4.index('HasKeyword')
        return [(bytes([SPREAD, MULTIPLY, SPREAD_TABS]),
                 {0: not_player(), WEAPON_TAB: R.pack_ctda(EQUAL, 1.0, has, keyword(anim_keyword(anim)))
                  + not_fixed(self.builder)}, float_param(self.wobble / (math.sqrt(3.0) * sway)))
                for anim, sway in sorted(WOBBLE.items())]
