"""FNV's player health, speed and V.A.T.S. damage on Fallout 4 (spike.combat_feel)."""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import import crit_meter
from fo4_import.base.writer import pack_fo4_record
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import combat_feel as F
from fo4_import.spike.combat_perk import vats_rules
from fo4_import.spike.combat_styles import fnv_settings
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

FNV = {'fAVDHealthEnduranceMult': 20.0, 'fAVDHealthLevelMult': 5.0, 'fAVDHealthEnduranceOffset': 0.0,
       'fVATSPlayerDamageMult': 0.75, 'fMoveBaseSpeed': 77.0, 'fMoveRunMult': 4.0}


def test_fnvs_health_mults_and_vats_damage_become_fo4_settings():
    """Endurance x 20, level x 5; FNV's V.A.T.S. damage taken, FO4's target-select time, no critical meter charge."""
    assert F.fo4_settings(FNV) == {'fAVDHealthStartEndMult': 20.0, 'fHealthEnduranceMult': 0.0,
                                   'fHealthEnduranceOffset': 5.0,
                                   'fVATSPlayerDamageMult': 0.75, 'fVATSCriticalChargeBase': 0.0,
                                   'fVATSCriticalChargeMult': 0.0, 'fVATSCriticalChargeBonusMult': 0.0,
                                   **F.START_CONE, **F.BARTER_SETTINGS, **F.SOURCE_RULES,
                                   **F.gunfire_settings(FNV)}
    assert 'fVATSTimeMultTargetSelect' not in F.fo4_settings(FNV)


def test_a_fighter_speaks_as_far_as_the_voice_carries():
    """The source games test no distance (#509)."""
    out = F.fo4_settings(FNV)
    assert out['fCombatDialogueAttackDistanceMult'] == out['fCombatDialogueHitDistanceMult'] == 1.0


def test_settings_read_alike_carry_the_source_games_values():
    """FO3's AP mult 2, gore as ints (the explode chance left to each body part), carry and trespass warnings on FO4's
    names, falls for the player and NPCs.
    See: docs/fork/fo4_own_rig.md#gore
    """
    fo3 = {'fAVDActionPointsMult': 2.0, 'iCombatExplodePartChance': 75.0, 'iCombatDismemberPartChance': 50.0,
           'fAVDCarryWeightsBase': 150.0,
           'fJumpFallHeightExponent': 1.65, 'iGuardWarnings': 2.0, 'fAITrespassWarningTimer': 10.0}
    out = F.fo4_settings(fo3)
    assert out['iTrespassWarnings'] == 2 and out['fAITrespassWarningTimer'] == 10.0
    assert out['fAVDActionPointsMult'] == 2.0 and out['iCombatDismemberPartChance'] == 50
    assert isinstance(out['iCombatDismemberPartChance'], int) and out['fAVDCarryWeightBase'] == 150.0
    assert out['fJumpFallHeightExponent'] == out['fJumpFallHeightExponentNPC'] == 1.65
    assert 'iXPBumpBase' not in out and 'iCombatExplodePartChance' not in out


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
                             'fPickPocketTargetSkillMult': -0.6, 'iXPRewardPickLockEasy': 30.0, 'iXPRewardPickLockVeryHard': 60.0})
    assert plugin['fPickPocketMaxChance'] == 85.0 and plugin['fPickPocketActorSkillBase'] == 40.0
    assert plugin['fLockpickXPRewardEasy'] == 30.0 and plugin['fLockpickXPRewardVeryHard'] == 60.0
    assert plugin['fPickPocketTargetSkillMult'] == -0.6 and 'fLeveledLockMult' not in out


def test_detection_runs_on_the_source_games_interval_range_and_movement_terms():
    """FalloutNV.exe's 0.3 s pass on FO4's min and max; the master's range 2500 (x 2 outdoors), unseen sound
    x 0.1, running x 1.5 and light movement terms 0.01 / 0.2.
    See: docs/reference/fallout_detection.md#ours
    """
    out = F.fo4_settings({**fnv_settings(Path('missing_export')), 'fSneakMaxDistance': 2500.0,
                          'fSneakSoundLosMult': 0.1, 'fSneakRunningMult': 1.5})
    assert out['fDetectionUpdateTimeMin'] == out['fDetectionUpdateTimeMax'] == 0.3
    assert (out['fSneakMaxDistance'], out['fSneakExteriorDistanceMult']) == (2500.0, 2.0)
    assert (out['fSneakSoundLosMult'], out['fSneakRunningMult']) == (0.1, 1.5)
    assert (out['fSneakLightMoveMult'], out['fSneakLightRunMult']) == (0.01, 0.2)


def test_light_hides_the_player_as_in_the_source_game():
    """Light x 1.4 in and out of doors with no offset, its level at most 100 (an integer setting) and an interior's
    ambient light not taken off; FO4's base values stay.
    See: docs/reference/fallout_detection.md#light
    """
    out = F.fo4_settings({**fnv_settings(Path('missing_export')), 'fSneakLightMult': 1.4})
    assert (out['fSneakLightMult'], out['fSneakLightExteriorMult'], out['fDetectionSneakLightMod']) == (1.4, 1.4, 0.0)
    assert (out['iLightLevelMax'], out['iLightLevelInteriorMod']) == (100, 0) and isinstance(out['iLightLevelMax'], int)
    assert 'fSneakVisualBaseValue' not in out


def test_crippled_legs_and_fo3s_weight_slowdown_carry_the_exes_values():
    """Both games: one leg 0.85, both 0.75 on FO4's player settings. Fallout3.exe's weight span 0-150 and drawn
    effect 0.4 on FO4's weapon weight rule (minimum 0.6); New Vegas has no weight rule.
    See: docs/reference/fallout_player_stats.md#speed-ours
    """
    fnv = F.fo4_settings(fnv_settings(Path('missing_export')))
    assert fnv['fPlayerMobilityOneLegCrippledSpeedMult'] == 0.85
    assert fnv['fPlayerMobilityBothLegsCrippledSpeedMult'] == 0.75
    assert 'fMoveWeightMax' not in fnv and 'fMoveWeightFactorSpeedPercentageMin' not in fnv
    fo3 = F.fo4_settings({'fMoveWeightMin': 0.0, 'fMoveWeightMax': 150.0, 'fMoveEncumEffect': 0.4})
    assert (fo3['fMoveWeightMin'], fo3['fMoveWeightMax']) == (0.0, 150.0)
    assert round(fo3['fMoveWeightFactorSpeedPercentageMin'], 6) == 0.6


def test_a_crime_lasts_the_source_games_three_days():
    """The exes' iCoolDownTimerSetting 3: FO4's crime records stay 3 days and its faction enmity 72 hours.
    See: docs/reference/fallout_crime_and_aggression.md#how-long
    """
    for game in (fnv_settings(Path('missing_export')), {'iCoolDownTimerSetting': 3.0}):
        out = F.fo4_settings(game)
        assert (out['iAINumberDaysToStayAngryforCrime'], out['iCrimeEnemyCoolDownTimer']) == (3, 72)
        assert isinstance(out['iCrimeEnemyCoolDownTimer'], int)


def test_an_essential_actor_stays_down_the_source_games_time_in_and_out_of_a_fight():
    """FalloutNV.exe's 10 s on both of FO4's down timers.
    See: docs/reference/fallout_injury.md#essential-ours
    """
    out = F.fo4_settings(fnv_settings(Path('missing_export')))
    assert out['fEssentialDeathTime'] == out['fEssentialCompanionDeathTime'] == 10.0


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


def test_the_vats_rule_hands_the_source_cap_and_cloak_mult_to_the_new_game_script():
    """F3NV_NewGame's V.A.T.S. properties: the exe's 95 % as 0.95, × 0.5 for a cloak, Invisibility, the helper value.
    See: docs/reference/fallout_vats.md#vats-ours
    """
    forms, values = vats_rules(fnv_settings(Path('missing_export')), 1)
    assert values == {'VatsMaxChance': ('float', 0.95), 'VatsStealthMult': ('float', 0.5)}
    assert forms == {'Invisibility': 0x2F3, 'VatsSeesCloaked': actor_value_form('VatsSeesCloaked', 1)}


def test_poison_resistance_curve_matches_the_source_percentage_and_cap():
    """The seven fPoison* settings turn FO4's curve (0x6cb2e0) into (100 - resist) / 100, floored at fPlayerMaxResistance."""
    out = F.fo4_settings(fnv_settings(Path('missing_export')))
    assert {name: out[name] for name in F.POISON_PERCENT} == F.POISON_PERCENT
    assert round(out['fPoisonMinDamageReduction'], 6) == 0.15
    assert round(F.fo4_settings({'fPlayerMaxResistance': 70.0})['fPoisonMinDamageReduction'], 6) == 0.3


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
    rules.fnv, rules.fnv_base, rules.fo4_base, rules.speed = FNV, 100.0, 80.0, 100.0 * 308.0 / 372.98
    values = rules.values()
    assert values[F.HEALTH] == 20.0 and round(values[F.SPEED_MULT], 1) == -17.4


def test_the_players_limbs_get_survivals_no_mending_effect():
    """FNV_LimbsStay is HC_ReduceLimbConditionHealRateMultEffect at 100, no conditions; FNV_AttackSpeed is 1.
    See: docs/reference/fallout_injury.md#limbs-stay
    """
    made = []
    builder = SimpleNamespace(perks=SimpleNamespace(raising=lambda name: 0x1234, vanilla={F.SPELL_TEMPLATE: (1, {b'ETYP': bytes(4), b'SPIT': bytes(36)})}),
                              writer=SimpleNamespace(derive_formid=lambda site, key: {F.SPEED_ABILITY: 1, F.LIMB_ABILITY: 2}[key],
                                                     add_record=lambda sig, rec: made.append(list(subrecords(rec[24:])))))
    assert F.player_abilities(builder) == {'AttackSpeed': 1, 'LimbsStay': 2}
    effects = [[data for tag, data in subs if tag in (b'EFID', b'EFIT', b'CTDA')] for subs in made]
    assert effects == [[struct.pack('<I', form), struct.pack('<fII', size, 0, 0)] for form, size in ((0x1234, 1.0), (0x845, 100.0))]


def test_prps_reads_one_actor_value():
    """The float paired with the actor value; 0 when absent."""
    subs = {b'PRPS': struct.pack('<IfIf', 0x2D4, 40.0, 0x2DA, 100.0)}
    assert F.prps_value(subs, 0x2D4) == 40.0 and F.prps_value(subs, 0x2C2) == 0.0 and F.prps_value({}, 1) == 0.0


def test_the_ability_is_left_out_when_nothing_changes():
    """No gap and no effect: no spell."""
    rules = F.PlayerRules.__new__(F.PlayerRules)
    rules.builder = SimpleNamespace(perks=SimpleNamespace(vanilla_raise=lambda av: None), counts=Counter())
    rules.values = lambda: {F.HEALTH: 0.0}
    assert rules.write() is None


def test_the_health_gap_is_what_the_ability_carries():
    """health(): the Health gap when an effect carries it, else 0 (no effect, or under the least gap).
    See: docs/fork/fo4_combat_feel.md#set-health
    """
    rules = F.PlayerRules.__new__(F.PlayerRules)
    for effect, gap, want in ((0x1234, 20.0, 20.0), (None, 20.0, 0.0), (0x1234, 0.001, 0.0)):
        rules.builder = SimpleNamespace(perks=SimpleNamespace(vanilla_raise=lambda av, e=effect: e))
        rules.values = lambda g=gap: {F.HEALTH: g}
        assert rules.health() == want



def test_the_source_games_gap_between_attack_barks_is_carried():
    """FO3's and FNV's 5-30 s wait replaces Fallout4.esm's 5-5; the attack chance no engine reads stays out.
    See: docs/fork/fo4_combat_feel.md#attack-barks
    """
    gap = {'fCombatDialogueAttackMinElapsedTime': 5.0, 'fCombatDialogueAttackMaxElapsedTime': 30.0}
    out = F.fo4_settings({**gap, 'fCombatSpeakAttackChance': 0.01})
    assert {name: out[name] for name in gap} == gap
    assert 'fCombatSpeakAttackChance' not in out


def test_the_source_games_gap_between_a_searching_enemys_lines_is_carried():
    """FO3's and FNV's 5-15 s replaces Fallout4.esm's 10-25 s.
    See: docs/fork/fo4_combat_feel.md#search-barks
    """
    gap = {'fCombatDetectionDialogueIdleMinElapsedTime': 5.0, 'fCombatDetectionDialogueIdleMaxElapsedTime': 15.0}
    out = F.fo4_settings(gap)
    assert {name: out[name] for name in gap} == gap


def test_a_killed_body_flies_at_the_source_games_speed():
    """FO3's 20-60 (melee) and its exe's 20-40 (shots), in units of 1/7, are 2-6 and 2-4 in FO4's 1/70, undivided by
    the body's Mass.
    See: docs/reference/fallout_hit_reactions.md#kill-push
    """
    out = F.fo4_settings({**fnv_settings(Path('missing_export')), 'fDeathForceForceMin': 20.0, 'fDeathForceForceMax': 60.0})
    assert [out[f'fDeathForce{end}'] for end in ('ForceMin', 'ForceMax', 'RangedForceMin', 'RangedForceMax')] == [
        pytest.approx(speed) for speed in (2.0, 6.0, 2.0, 4.0)]
    assert (out['fDeathForceRangedDamageMin'], out['fDeathForceRangedDamageMax']) == (0.1, 10.0)
    assert (out['fDeathForceMassBase'], out['fDeathForceMassMult']) == (1.0, 0.0)


def test_bullets_explosions_and_hits_push_as_hard_as_the_source_games_do():
    """In game units a second: a bullet's impulse is a speed of 7 units there and 70 here, an explosion's is divided by
    that unit first; a hit's push and the trap factor carry as they are.
    See: docs/reference/fallout_hit_reactions.md#push-units
    """
    def speeds(settings: dict, unit: int) -> tuple:
        """A bullet's and an explosion's push at force 20 and 100."""
        blast = min(settings['fGameplayImpulseScale'] * 100, settings['fExplosionMaxImpulse']) / unit
        return settings['fGameplayImpulseScale'] * 20 * unit, blast * settings['fExplosionForceMultLinear'] * unit
    source = fnv_settings(Path('missing_export'))
    out = F.fo4_settings(source)
    assert speeds(out, 70) == pytest.approx(speeds(source, 7)) == (21000.0, 8000.0)
    assert 'fExplosionForceMultAngular' not in out and out['fProjectileLOSForceMult'] == 5.0
    push = ('fKnockbackForceMax', 'fKnockbackDamageMult', 'fKnockbackTime', 'fGameplayImpulseMultTrap')
    assert [out[name] for name in push] == [512.0, 10.0, 1.0, pytest.approx(0.15)]


def test_chatter_hit_barks_death_force_auto_aim_and_music_carry_live_settings():
    """The 20 live settings for hit barks, social chatter, death force damage, auto-aim and combat music carry the
    source game's values; dead and incompatible settings stay out."""
    source = {'fCombatSpeakHitChance': 0.01, 'fCombatSpeakHitThreshold': 0.01,
              'fAISocialchanceForConversation': 25.0, 'fAISocialTimerForConversationsMin': 30.0,
              'fAISocialTimerForConversationsMax': 60.0, 'fAISocialRadiusToTriggerConversation': 2000.0,
              'fAISocialRadiusToTriggerConversationInterior': 1000.0, 'fCommentOnPlayerActionsTimer': 60.0,
              'fDeathForceDamageMin': 0.1, 'fDeathForceDamageMax': 40.0, 'fGameplayImpulseMultBiped': 0.04,
              'fGameplayImpulseMultProp': 0.1,
              'fAutoAimMaxDegrees': 3.0, 'fAutoAimMaxDistance': 1800.0, 'fAutoAimScreenPercentage': 10.0,
              'fCombatMusicPlayerTargetedThreatRatio': 100.0, 'fCombatMusicNearCombatInnerRadius': 500.0,
              'fCombatMusicNearCombatOuterRadius': 2000.0, 'fCombatMusicStopTime': 3.0,
              'fCombatMusicGroupThreatRatioMax': 4.0, 'fJumpFallVelocityMin': 2785.0,
              'fAVDUnarmedDamageMult': 0.05, 'fAISocialchanceForConversationInterior': 25.0}
    out = F.fo4_settings(source)
    for key, val in source.items():
        if key in ('fJumpFallVelocityMin', 'fAVDUnarmedDamageMult', 'fAISocialchanceForConversationInterior'):
            assert key not in out
        else:
            assert out[key] == val


def test_write_sneak_movts_scales_sneaking_speed_from_standing_movt():
    """write_sneak_movts scales NPC_Sneaking and PowerArmor_Sneaking first 8 SPED floats by fMoveSneakMult."""
    def movt(fid: int, edid: str, speeds: tuple) -> bytes:
        body = pack_subrecord('EDID', edid.encode() + b'\0') + pack_subrecord('SPED', struct.pack('<11f', *speeds))
        return pack_fo4_record('MOVT', fid, 0, body)
    recs = (movt(0x10, 'Player_Default_MT', (100.0,) * 8 + (1.0, 2.0, 3.0))
            + movt(0x11, 'NPC_Sneaking', (80.0,) * 8 + (4.0, 5.0, 6.0)))
    fo4 = pack_fo4_record('TES4', 0, 0, b'') + b'GRUP' + struct.pack('<I4sIII', 24 + len(recs), b'MOVT', 0, 0, 0) + recs
    written = []
    builder = SimpleNamespace(fo4=fo4, counts=Counter(),
                              writer=SimpleNamespace(add_record=lambda sig, rec: written.append((sig, rec))))
    F.write_sneak_movts(builder, {'fMoveSneakMult': 0.57})
    assert len(written) == 1 and written[0][0] == 'MOVT'
    sped = struct.unpack('<11f', dict(subrecords(written[0][1][24:]))[b'SPED'])
    assert all(abs(v - 57.0) < 1e-4 for v in sped[:8]) and sped[8:] == (4.0, 5.0, 6.0)

