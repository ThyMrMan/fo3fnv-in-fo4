"""FNV's player health, speed and V.A.T.S. damage on Fallout 4: settings and one player ability.

- Health: FalloutNV.exe gives the player base + (Endurance + fAVDHealthEnduranceOffset) x fAVDHealthEnduranceMult
  + (level - 1) x fAVDHealthLevelMult; Fallout4.exe (0x1406c9e10) base + Endurance x fAVDHealthStartEndMult +
  (level - 1) x (Endurance x fHealthEnduranceMult + fHealthEnduranceOffset). FNV's mults go on FO4's settings
  (HEALTH_SETTINGS); the base difference (FNV's player record against FO4's player and race PRPS) and FNV's
  offset term are the ability's Health.
- Speed: the ability's SpeedMult brings Player_Default_MT's forward run to FNV's fMoveBaseSpeed x fMoveRunMult, and
  New Vegas's armor, gun and holster terms on that (derived_stats.speed_pairs).
- V.A.T.S.: the player takes FNV's fVATSPlayerDamageMult; target select keeps FO4's time.
- CARRIED: the settings both games read by the same formula take the source game's value; SOURCE_RULES and
  Breath set what the source game's formula lacks or adds.
- Barter: FO4's price factor and limits set aside for the combat rules perk's (barter.SETTINGS).
- Melee: an NPC starts an attack in any direction (START_CONE), as FNV checks no cone before a swing.
- Gunfire: NPCs fire, burst and pause by FNV's rules (npc_gunfire).
Difficulty needs nothing: FO4's five non-Survival multipliers are FNV's numbers.

See: docs/fork/fo4_combat_feel.md#built
"""

import struct

from fo4_import.base.install import plugin_walk
from fo4_import.base.support_records import pack_gmst
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.barter import SETTINGS as BARTER_SETTINGS
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.derived_stats import PLAYER, SPEED_MULT, player_speed
from fo4_import.spike.npc_gunfire import gunfire_settings, semi_auto_wait
from fo4_import.face.tint import HUMAN_RACE
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike.perks import SPELL_TEMPLATE, pack_spell
from fo4_import.spike.setting_edits import changed
from fo4_import.spike.sneak_skill import DETECTION, LIGHT_LEVEL
from fo4_import.spike.weapon_skills import av_param
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord
from record_convert.character_data_falloutnv import game_of

#: FO4 health settings -> the FNV setting giving its value (None: 0, the level term's Endurance part).
HEALTH_SETTINGS = {'fAVDHealthStartEndMult': 'fAVDHealthEnduranceMult', 'fHealthEnduranceMult': None,
                   'fHealthEnduranceOffset': 'fAVDHealthLevelMult'}
#: The player's V.A.T.S. damage setting.
VATS_DAMAGE = 'fVATSPlayerDamageMult'
#: Melee start rules FNV lacks: no cone (180 / 15, the least ATKD strike angle), no post-attack wait while pathing.
START_CONE = {'fCombatAttackStrikeAngleMult': 12.0, 'fCombatAttackAnimationDrivenDelayTime': 0.0}
#: FO4's V.A.T.S. critical meter charge, 0: criticals are FNV's roll (docs/fork/fo4_pipeline.md#crit-meter).
CRIT_CHARGE = {'fVATSCriticalChargeBase': 0.0, 'fVATSCriticalChargeMult': 0.0, 'fVATSCriticalChargeBonusMult': 0.0}
#: The five confidence tiers, FO4's table order (the fConfidence* settings both games' flee tests read).
CONFIDENCE_TIERS = ('Cowardly', 'Cautious', 'Average', 'Brave', 'Foolhardy')
#: The source's radius in which an enemy steps a fleeing actor up a tier, handed to F3NV_Combat.SetFleeRules.
FLEE_BOOST_RADIUS = 'fCombatFleeBoostConfidenceTargetRadius'
#: FO4 setting <- the source's read alike (docs/fork/fo4_combat_feel.md#carried-settings).
CARRIED = {**{name: name for name in ('iCombatDismemberPartChance', 'iMessTorsoExplodeChance',
                                       'fCombatPlayerLimbDamageMult', 'fAVDActionPointsBase', 'fAVDActionPointsMult',
                                       'iXPBumpBase', 'fJumpHeightMin', 'fAITrespassWarningTimer',
                                       'iProjectileMineShooterCanTrigger', 'iMineDisarmExperience',
                                       'iHoursToRespawnCell', 'iCalcLevelAdjustUp',
                                       'iCalcLevelAdjustDown', 'iXPRewardDiscoverMapMarker',
                                       'fAIMinGreetingDistance', 'fAIGreetingTimer', 'fLeveledActorMultEasy',
                                       'fLeveledActorMultMedium', 'fLeveledActorMultHard',
                                       'fCombatConfidenceModifierMin', 'fCombatConfidenceModifierMax',
                                       'fCombatThreatRatioUpdateTime',
                                       'fCombatSpeakHitChance', 'fCombatSpeakHitThreshold',
                                       'fCombatDialogueAttackMinElapsedTime', 'fCombatDialogueAttackMaxElapsedTime',
                                       'fCombatDetectionDialogueIdleMinElapsedTime',
                                       'fCombatDetectionDialogueIdleMaxElapsedTime',
                                       'fAISocialchanceForConversation', 'fAISocialTimerForConversationsMin',
                                       'fAISocialTimerForConversationsMax', 'fAISocialRadiusToTriggerConversation',
                                       'fAISocialRadiusToTriggerConversationInterior', 'fCommentOnPlayerActionsTimer',
                                       'fDeathForceDamageMin', 'fDeathForceDamageMax',
                                       'fDeathForceRangedDamageMin', 'fDeathForceRangedDamageMax',
                                       'fGameplayImpulseMultBiped', 'fGameplayImpulseMultProp',
                                       'fGameplayImpulseMultTrap', 'fKnockbackForceMax', 'fKnockbackDamageMult',
                                       'fKnockbackTime',
                                       'fAutoAimMaxDegrees', 'fAutoAimMaxDistance', 'fAutoAimScreenPercentage',
                                       'fCombatMusicPlayerTargetedThreatRatio', 'fCombatMusicNearCombatInnerRadius',
                                       'fCombatMusicNearCombatOuterRadius', 'fCombatMusicStopTime',
                                       'fCombatMusicGroupThreatRatioMax',
                                       *(f'fConfidence{tier}' for tier in CONFIDENCE_TIERS),
                                       *(f'fPickPocket{part}' for part in ('ActorSkillBase', 'ActorSkillMult',
                                                                           'TargetSkillBase', 'TargetSkillMult', 'AmountBase', 'AmountMult',
                                                                           'MinChance', 'MaxChance')))},
           'iTrespassWarnings': 'iGuardWarnings', 'iHoursToRespawnCellCleared': 'iHoursToRespawnCell',
           'fActorSwimBreathTime': 'fActorSwimBreathBase', 'fLeveledActorMultVeryHard': 'fLeveledActorMultBoss',
           **{f'fLockpickXPReward{tier}': f'iXPRewardPickLock{tier}' for tier in ('Easy', 'Average', 'Hard', 'VeryHard')},
           **{f'{fall}{who}': fall for fall in ('fJumpFallHeightMult', 'fJumpFallHeightExponent', 'fJumpFallHeightMin')
              for who in ('', 'NPC')}, 'fAVDCarryWeightBase': 'fAVDCarryWeightsBase',
           'fPlayerMobilityOneLegCrippledSpeedMult': 'fMoveOneCrippledLegSpeedMult',
           'fPlayerMobilityBothLegsCrippledSpeedMult': 'fMoveTwoCrippledLegsSpeedMult',
           'fMoveWeightMin': 'fMoveWeightMin', 'fMoveWeightMax': 'fMoveWeightMax', **DETECTION,
           **dict.fromkeys(('fEssentialDeathTime', 'fEssentialCompanionDeathTime'), 'fEssentialDeathTime'),
           'iAINumberDaysToStayAngryforCrime': 'iCoolDownTimerSetting'}
#: Settings of one name and value in the source's exe and FO4, carried once a plugin changes them.
SAME_IN_BOTH = {'iXPBase': 200}
#: FO4 hours <- the source's days x 24: a crime's faction enmity (docs/reference/fallout_crime_and_aggression.md#how-long).
HOURS_CARRIED = {'iCrimeEnemyCoolDownTimer': 'iCoolDownTimerSetting'}
#: FO4 setting <- 1 - the source's: a drawn weapon's weight slowdown (derived_stats.WeightSpeed, Fallout 3 only).
COMPLEMENT_CARRIED = {'fMoveWeightFactorSpeedPercentageMin': 'fMoveEncumEffect'}
#: FO4 setting <- (the source's, factor): a percent as a share; pushes in FO4's physics unit, ten of the source's.
SCALED_CARRIED = {'fXPDeathRewardHealthThreshold': ('iXPDeathRewardHealthThreshold', 0.01),
                  **{f'fDeathForce{end}': (f'fDeathForce{end}', 0.1)
                     for end in ('ForceMin', 'ForceMax', 'RangedForceMin', 'RangedForceMax')},
                  **{name: (name, factor) for name, factor in (
                      ('fGameplayImpulseScale', 0.1), ('fExplosionMaxImpulse', 0.1),
                      ('fExplosionForceMultLinear', 10.0), ('fMagicExplosionIncorporealMult', 10.0),
                      ('fMagicExplosionIncorporealTime', 10.0))}}
#: FO4's least dose let through <- the source's percent cap on resistance.
PERCENT_LEFT = {'fRadsMinDamageReduction': 'fPlayerMaxResistance',
                'fPoisonMinDamageReduction': 'fPlayerMaxResistance'}
#: FO4's rad resistance curve ((factor x dose + base) / (armor factor x resist + armor base)) ^ exp, (100 - resist) / 100.
RAD_PERCENT = {'fRadsDamageFactor': 0.0, 'fRadsDamageBase': 100.0, 'fRadsArmorFactor': -1.0, 'fRadsArmorBase': 100.0,
               'fRadsArmorDmgReductionExp': -1.0, 'fRadsMaxDamageReduction': 1.0}
#: FO4's poison resistance curve (0x6cb2e0), same formula as RAD_PERCENT -> (100 - resist) / 100.
POISON_PERCENT = {'fPoisonDamageFactor': 0.0, 'fPoisonDamageBase': 100.0, 'fPoisonArmorFactor': -1.0,
                  'fPoisonArmorBase': 100.0, 'fPoisonArmorDmgReductionExp': -1.0, 'fPoisonMaxDamageReduction': 1.0}
#: The depth / height at which the source's exes count an actor as in water, where its rads start (Fallout4.esm 0.4).
WATER_DEPTH = {'fFeetUnderwaterThreshold': 0.01}
#: FO4's share of a voice's reach (3,000 units) a combat line is said within; the source games test no distance.
LINE_REACH = {f'fCombatDialogue{kind}DistanceMult': 1.0 for kind in ('Attack', 'PowerAttack', 'Hit', 'Bleedout', 'Taunt')}
#: FO4's divisor of a killed body's speed, base + mult x the body's Mass; the source games have none.
NO_MASS = {'fDeathForceMassBase': 1.0, 'fDeathForceMassMult': 0.0}
#: How much of a shot's impulse clears an object from an NPC's line: FO4's 0.75 x 5 x 10 = ours x 15 x 0.5.
SHOT_ASIDE = {'fProjectileLOSForceMult': 5.0}
#: FO4 terms the source games lack: pickpocket weight, combat AP regen cut, XP per INT, melee x STR (derived_stats).
SOURCE_RULES = {'fPickPocketWeightMult': 0.0, 'fCombatActionPointsRegenRateMult': 1.0, 'fXPModMult': 0.0,
                'fAVDMeleeDamageMult': 0.0, **NO_MASS, **SHOT_ASIDE, **LINE_REACH, **WATER_DEPTH, **RAD_PERCENT,
                **POISON_PERCENT, **LIGHT_LEVEL}
#: FO4 entry point Mod Breath Timer, Add Actor Value Mult, the owner's tab (no vanilla perk uses it).
BREATH_TIMER, ADD_AV, BREATH_TABS = 0, 5, 1
#: FO4 actor value Health; the least gap the ability carries.
HEALTH, LEAST = 0x2D4, 0.01
#: derive_formid sites (key: the setting's EditorID; the ability's EditorID).
SITES = {'GMST': 'FNV combat setting', 'SPEL': 'FNV player rules'}
ABILITY = 'FNV_PlayerRules'
#: The player's base attack speed ability: FO4 reads WeaponSpeedMult as the whole multiplier (fo4_perks.md#attack-speed).
SPEED_ABILITY, SPEED_AV = 'FNV_AttackSpeed', 'WeaponSpeedMult'
#: The ability ending the player's limb mending over time, on Survival's HC_ReduceLimbConditionHealRateMultEffect.
LIMB_ABILITY, LIMB_EFFECT = 'FNV_LimbsStay', 0x845
#: Fallout4.esm sneaking MOVTs scaled to fMoveSneakMult x their standing MOVT (first 8 SPED floats: 4 dirs x walk/run).
SNEAK_MOVTS = (('NPC_Sneaking', 'Player_Default_MT'), ('PowerArmor_Sneaking', 'PowerArmor_NPC_Default_MT'))
SNEAK_SETTING, SPED_SPEEDS = 'fMoveSneakMult', 8


def fo4_settings(fnv: dict) -> dict:
    """{FO4 GMST EditorID: value} carrying FNV's `fnv` settings (fnv_settings)."""
    out = {fo4: float(fnv.get(name, 0.0)) if name else 0.0 for fo4, name in HEALTH_SETTINGS.items()}
    carried = {fo4: int(fnv[name]) if fo4[0] == 'i' else float(fnv[name]) for fo4, name in CARRIED.items() if name in fnv}
    carried.update({name: int(fnv[name]) for name, value in SAME_IN_BOTH.items() if fnv.get(name, value) != value})
    carried.update({fo4: float(fnv[name]) * factor for fo4, (name, factor) in SCALED_CARRIED.items() if name in fnv})
    carried.update({fo4: 1.0 - float(fnv[name]) for fo4, name in COMPLEMENT_CARRIED.items() if name in fnv})
    carried.update({fo4: 1.0 - float(fnv[name]) / 100.0 for fo4, name in PERCENT_LEFT.items() if name in fnv})
    carried.update({fo4: int(fnv[name]) * 24 for fo4, name in HOURS_CARRIED.items() if name in fnv})
    return {**out, VATS_DAMAGE: float(fnv.get(VATS_DAMAGE, 0.1)), **CRIT_CHARGE, **START_CONE,
            **BARTER_SETTINGS, **SOURCE_RULES, **gunfire_settings(fnv), **carried}


def flee_rules(settings: dict) -> dict:
    """{property: (kind, value)} for F3NV_Combat.SetFleeRules: the boost radius.
    See: docs/fork/fo4_combat_feel.md#flee-rule
    """
    return {'FleeBoostRadius': ('float', float(settings.get(FLEE_BOOST_RADIUS, 0.0)))}


def prps_value(subs: dict, av: int) -> float:
    """Actor value `av` in a record's PRPS (FormID, float pairs); 0 without one."""
    raw = subs.get(b'PRPS', b'')
    pairs = struct.iter_unpack('<If', raw[:len(raw) // 8 * 8])
    return next((value for form, value in pairs if form == av), 0.0)


def fo4_setting(fo4: bytes, edid: str) -> float:
    """Fallout4.esm's float game setting `edid` (its GMST's DATA); KeyError when the esm has none."""
    for rec, _ in walk(fo4, b'GMST'):
        subs = dict(subrecords(rec.body))
        if subs.get(b'EDID', b'').rstrip(b'\0').decode() == edid:
            return struct.unpack_from('<f', subs[b'DATA'])[0]
    raise KeyError(edid)


def write_settings(builder, fnv: dict) -> None:
    """Write fo4_settings, semi_auto_wait, and sneaking MOVT overrides on Fallout4.esm's FormIDs; those a mod's own
    settings change are its edits (setting_edits)."""
    edits = changed(builder, lambda settings: {**fo4_settings(settings), SNEAK_SETTING: settings.get(SNEAK_SETTING)})
    wanted = {**fo4_settings(fnv), **semi_auto_wait(plugin_walk(None, b'WEAP'))}
    found = {}
    for rec, _ in walk(builder.fo4, b'GMST'):
        edid = dict(subrecords(rec.body)).get(b'EDID', b'').rstrip(b'\0').decode()
        if edid in wanted:
            found[edid] = rec.form_id
    for edid, value in wanted.items():
        fid = found.get(edid) or builder.writer.derive_formid(SITES['GMST'], edid)
        builder.writer.add_record('GMST', pack_gmst(fid, edid, value))
        builder.held.update({fid} if edid in edits else ())
        builder.counts['GMST (combat feel)'] += 1
    made = write_sneak_movts(builder, fnv)
    builder.held.update(made if SNEAK_SETTING in edits else ())


def write_sneak_movts(builder, fnv: dict) -> list:
    """Override Fallout4.esm's sneaking MOVTs to fMoveSneakMult x their standing MOVTs' walk and run speeds; their
    FormIDs."""
    mult, made = float(fnv.get(SNEAK_SETTING, 0.0) or 0.0), []
    if mult <= 0.0:
        return made
    need = {ed for pair in SNEAK_MOVTS for ed in pair}
    found = {}
    for rec, _ in walk(builder.fo4, b'MOVT'):
        edid = dict(subrecords(rec.body)).get(b'EDID', b'').rstrip(b'\0').decode()
        if edid in need:
            found[edid] = rec
    for sneak_ed, stand_ed in SNEAK_MOVTS:
        if sneak_ed not in found or stand_ed not in found:
            continue
        stand_sped = dict(subrecords(found[stand_ed].body)).get(b'SPED', b'')
        if len(stand_sped) < 4 * SPED_SPEEDS:
            continue
        scaled = struct.pack(f'<{SPED_SPEEDS}f', *(v * mult for v in struct.unpack_from(f'<{SPED_SPEEDS}f', stand_sped)))
        subs = b''.join(pack_subrecord(t.decode('latin1'), scaled + d[4 * SPED_SPEEDS:] if t == b'SPED' else d)
                        for t, d in subrecords(found[sneak_ed].body))
        builder.writer.add_record('MOVT', pack_fo4_record('MOVT', found[sneak_ed].form_id, 0, subs))
        builder.counts['MOVT (sneak speed)'] += 1
        made.append(found[sneak_ed].form_id)
    return made


def player_abilities(builder) -> dict:
    """{F3NV_NewGame property: FormID} of two abilities written here: AttackSpeed, the WeaponSpeedMult 1 the perks'
    attack speed adds to, and LimbsStay, which keeps a crippled limb crippled.
    See: docs/reference/fallout_injury.md#limbs-stay
    """
    out, template = {}, builder.perks.vanilla[SPELL_TEMPLATE][1]
    for prop, edid, effect, magnitude in (('AttackSpeed', SPEED_ABILITY, builder.perks.raising(SPEED_AV), 1.0),
                                          ('LimbsStay', LIMB_ABILITY, LIMB_EFFECT, 100.0)):
        out[prop] = builder.writer.derive_formid(SITES['SPEL'], edid)
        builder.writer.add_record('SPEL', pack_spell(out[prop], edid, '', template, effect_pair(effect, magnitude, 0, 0)))
    return out


class Breath:
    """The combat rules perk's Mod Breath Timer entry: FO4's breath (fActorSwimBreathTime, carried from the
    source's base) plus Endurance x the source's fActorSwimBreathMult, as FO3/FNV time it.
    See: docs/fork/fo4_combat_feel.md#breath
    """

    def __init__(self, settings: dict, helper_index: int):
        """The source's `settings` (fnv_settings); FO4's Endurance."""
        self.mult, self.endurance = settings.get('fActorSwimBreathMult', 0.0), actor_value_form('Endurance', helper_index)

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: + Endurance x the mult; none without a mult."""
        if not self.mult or self.endurance is None:
            return []
        return [(bytes([BREATH_TIMER, ADD_AV, BREATH_TABS]), {}, av_param(self.endurance, self.mult))]


class PlayerRules:
    """The player's ability: FNV's base health and speed against FO4's."""

    def __init__(self, builder, export_dir, fnv: dict):
        """Read FNV's player record, Fallout4.esm's player and race, and the player's speed (player_speed)."""
        self.builder, self.fnv, self.game = builder, fnv, game_of(str(export_dir))
        player = next(r for r in export_records(export_dir, 'NPC_') if int(r['FormID'], 16) == PLAYER)
        self.fnv_base = float(player.get('DATA.BaseHealth', 0) or 0)
        self.fo4_base, self.speed = 0.0, player_speed(builder.fo4, fnv)
        for rec, _ in walk(builder.fo4, b'NPC_', b'RACE'):
            if rec.form_id in (PLAYER, HUMAN_RACE):
                self.fo4_base += prps_value(dict(subrecords(rec.body)), HEALTH)

    def values(self) -> dict:
        """{FO4 actor value: magnitude}: Health the base gap, SpeedMult the run's."""
        health = self.fnv_base + self.fnv.get('fAVDHealthEnduranceOffset', 0.0) * self.fnv.get(
            'fAVDHealthEnduranceMult', 0.0) - self.fo4_base
        return {HEALTH: health, SPEED_MULT: self.speed - 100.0}

    def health(self) -> float:
        """The Health the ability adds: values()'s, 0 when write leaves it out.
        See: docs/fork/fo4_combat_feel.md#set-health
        """
        health = self.values()[HEALTH]
        return health if self.builder.perks.vanilla_raise(HEALTH) and abs(health) >= LEAST else 0.0

    def write(self) -> 'int | None':
        """Write the ability on Fallout4.esm's constant effects; its FormID, None with nothing to change."""
        pairs, values = b'', self.values()
        for av, magnitude in values.items():
            effect = self.builder.perks.vanilla_raise(av)
            if not effect or abs(magnitude) < LEAST:
                self.builder.counts[f'player rule left out ({av:X})'] += not effect
                continue
            pairs += effect_pair(effect, magnitude, 0, 0)
        if not pairs:
            return None
        fid = self.builder.writer.derive_formid(SITES['SPEL'], ABILITY)
        template = self.builder.perks.vanilla[SPELL_TEMPLATE][1]
        self.builder.writer.add_record('SPEL', pack_spell(fid, ABILITY, '', template, pairs))
        self.builder.counts['SPEL (player rules)'] += 1
        return fid
