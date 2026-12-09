"""FNV's player health, speed and V.A.T.S. damage on Fallout 4 (spike.combat_feel)."""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fo4_import import crit_meter
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import combat_feel as F
from fo4_import.spike.combat_styles import fnv_settings

FNV = {'fAVDHealthEnduranceMult': 20.0, 'fAVDHealthLevelMult': 5.0, 'fAVDHealthEnduranceOffset': 0.0,
       'fVATSPlayerDamageMult': 0.75, 'fMoveBaseSpeed': 77.0, 'fMoveRunMult': 4.0}


def test_fnvs_health_mults_and_vats_damage_become_fo4_settings():
    """Endurance x 20, level x 5; FNV's V.A.T.S. damage taken, FO4's target-select time, no critical meter charge."""
    assert F.fo4_settings(FNV) == {'fAVDHealthStartEndMult': 20.0, 'fHealthEnduranceMult': 0.0,
                                   'fHealthEnduranceOffset': 5.0,
                                   'fVATSPlayerDamageMult': 0.75, 'fVATSCriticalChargeBase': 0.0,
                                   'fVATSCriticalChargeMult': 0.0, 'fVATSCriticalChargeBonusMult': 0.0,
                                   **F.START_CONE, **F.BARTER_SETTINGS, **F.SOURCE_RULES}
    assert 'fVATSTimeMultTargetSelect' not in F.fo4_settings(FNV)


def test_settings_read_alike_carry_the_source_games_values():
    """FO3's AP mult 2, gore as ints, carry and trespass warnings on FO4's names, falls for the player and NPCs."""
    fo3 = {'fAVDActionPointsMult': 2.0, 'iCombatExplodePartChance': 75.0, 'fAVDCarryWeightsBase': 150.0,
           'fJumpFallHeightExponent': 1.65, 'iGuardWarnings': 2.0, 'fAITrespassWarningTimer': 10.0}
    out = F.fo4_settings(fo3)
    assert out['iTrespassWarnings'] == 2 and out['fAITrespassWarningTimer'] == 10.0
    assert out['fAVDActionPointsMult'] == 2.0 and out['iCombatExplodePartChance'] == 75
    assert isinstance(out['iCombatExplodePartChance'], int) and out['fAVDCarryWeightBase'] == 150.0
    assert out['fJumpFallHeightExponent'] == out['fJumpFallHeightExponentNPC'] == 1.65
    assert 'iXPBumpBase' not in out


def test_respawn_jitter_discovery_breath_pickpocket_and_lock_xp_carry_the_source_games_values():
    """FalloutNV.exe's 72 h for both respawn timers, the +-1 level cycle, discovery 10 XP, breath base 10, the
    source plugin's pickpocket terms and lock XP 30-60 on FO4's four tiers; no weight term, no combat AP regen cut.
    See: docs/fork/fo4_combat_feel.md#carried-settings
    """
    out = F.fo4_settings(fnv_settings(Path('missing_export')))
    assert out['iHoursToRespawnCell'] == out['iHoursToRespawnCellCleared'] == 72
    assert out['iCalcLevelAdjustUp'] == out['iCalcLevelAdjustDown'] == 1 and out['iXPRewardDiscoverMapMarker'] == 10
    assert out['fActorSwimBreathTime'] == 10.0 and out['fPickPocketMinChance'] == 5.0
    assert out['fPickPocketWeightMult'] == 0.0 and out['fCombatActionPointsRegenRateMult'] == 1.0
    assert out['fAIMinGreetingDistance'] == 150.0 and out['fAIGreetingTimer'] == 20.0
    plugin = F.fo4_settings({'fPickPocketMaxChance': 85.0, 'fPickPocketActorSkillBase': 40.0,
                             'iXPRewardPickLockEasy': 30.0, 'iXPRewardPickLockVeryHard': 60.0})
    assert plugin['fPickPocketMaxChance'] == 85.0 and plugin['fPickPocketActorSkillBase'] == 40.0
    assert plugin['fLockpickXPRewardEasy'] == 30.0 and plugin['fLockpickXPRewardVeryHard'] == 60.0
    assert 'fPickPocketActorSkillMult' not in out and 'fLeveledLockMult' not in out


def test_level_modifier_mults_carry_the_source_tiers():
    """FO3/FNV's Easy, Medium, Hard and Boss go on FO4's Easy, Medium, Hard and Very Hard (XLCM 0-3).
    See: docs/reference/fallout_leveled_lists.md#level-modifier
    """
    out = F.fo4_settings({f'fLeveledActorMult{tier}': value for tier, value in
                          (('Easy', 0.5), ('Medium', 0.75), ('Hard', 1.25), ('Boss', 2.0))})
    assert [out[f'fLeveledActorMult{tier}'] for tier in ('Easy', 'Medium', 'Hard', 'VeryHard')] == [0.5, 0.75, 1.25, 2.0]


def test_flee_thresholds_modifier_range_and_threat_update_carry_the_source_plugins_values():
    """FalloutNV.esm's and Fallout3.esm's Cautious 0.375, Average 0.1875, Brave 0.0375, modifier -0.25..1.0 and 7.5 s
    threat update over the exe's; Cowardly 1000 and Foolhardy 0 from the exe.
    See: docs/fork/fo4_combat_feel.md#flee-rule
    """
    plugin = {'fConfidenceCautious': 0.375, 'fConfidenceAverage': 0.1875, 'fConfidenceBrave': 0.0375,
              'fCombatConfidenceModifierMin': -0.25, 'fCombatConfidenceModifierMax': 1.0,
              'fCombatThreatRatioUpdateTime': 7.5}
    out = F.fo4_settings({**fnv_settings(Path('missing_export')), **plugin})
    assert {name: out[name] for name in plugin} == plugin
    assert out['fConfidenceCowardly'] == 1000.0 and out['fConfidenceFoolhardy'] == 0.0


def test_the_flee_rule_hands_the_boost_radius_to_the_new_game_script():
    """F3NV_NewGame's FleeBoostRadius: the exe's 512, or the plugin's own value."""
    assert F.flee_rules(fnv_settings(Path('missing_export'))) == {'FleeBoostRadius': ('float', 512.0)}
    assert F.flee_rules({F.FLEE_BOOST_RADIUS: 300.0}) == {'FleeBoostRadius': ('float', 300.0)}


def test_breath_adds_endurance_times_the_source_mult_on_mod_breath_timer():
    """Mod Breath Timer (0), Add Actor Value Mult, Endurance x 0.5; nothing without a mult."""
    data, tabs, params = F.Breath({'fActorSwimBreathMult': 0.5}, 1).entries()[0]
    assert data == bytes([0, 5, 1]) and tabs == {}
    assert struct.unpack('<If', params[1][1]) == (actor_value_form('Endurance', 1), 0.5)
    assert F.Breath({}, 1).entries() == []


def test_the_crit_meter_movie_and_its_hud_list_are_installed(tmp_path, monkeypatch):
    """crit_meter.install writes the movie and Cleanroom UI's list loading it into HUDMenu.
    See: docs/fork/fo4_pipeline.md#crit-meter
    """
    monkeypatch.setattr(crit_meter.mxmlc, 'install', lambda data, movie, *rest: Path(data) / movie)
    assert crit_meter.install(tmp_path) == 2
    text = (tmp_path / crit_meter.LIST).read_text(encoding='utf-8')
    assert '[HUDMenu]' in text and f'sMovie={crit_meter.MOVIE}' in text


def test_the_ability_closes_the_base_health_and_run_speed_gaps():
    """FNV base 100 against FO4's 80 is +20 Health; run 308 against 372.98 is SpeedMult -17.4."""
    rules = F.PlayerRules.__new__(F.PlayerRules)
    rules.fnv, rules.fnv_base, rules.fo4_base, rules.fo4_run = FNV, 100.0, 80.0, 372.98
    values = rules.values()
    assert values[F.HEALTH] == 20.0 and round(values[F.SPEED_MULT], 1) == -17.4


def test_prps_reads_one_actor_value():
    """The float paired with the actor value; 0 when absent."""
    subs = {b'PRPS': struct.pack('<IfIf', 0x2D4, 40.0, 0x2DA, 100.0)}
    assert F.prps_value(subs, 0x2D4) == 40.0 and F.prps_value(subs, 0x2C2) == 0.0 and F.prps_value({}, 1) == 0.0


def test_the_ability_is_left_out_when_nothing_changes():
    """No gap and no effect: no spell."""
    rules = F.PlayerRules.__new__(F.PlayerRules)
    rules.builder = SimpleNamespace(perks=SimpleNamespace(constants={}), counts=Counter())
    rules.values = lambda: {F.HEALTH: 0.0}
    assert rules.write() is None
