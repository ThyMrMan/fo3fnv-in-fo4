"""FNV's player health, speed and V.A.T.S. damage on Fallout 4 (spike.combat_feel)."""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fo4_import import crit_meter
from fo4_import.spike import combat_feel as F

FNV = {'fAVDHealthEnduranceMult': 20.0, 'fAVDHealthLevelMult': 5.0, 'fAVDHealthEnduranceOffset': 0.0,
       'fVATSPlayerDamageMult': 0.75, 'fMoveBaseSpeed': 77.0, 'fMoveRunMult': 4.0}


def test_fnvs_health_mults_and_vats_damage_become_fo4_settings():
    """Endurance x 20, level x 5; V.A.T.S. slowed, FNV's damage taken, no critical meter charge."""
    assert F.fo4_settings(FNV) == {'fAVDHealthStartEndMult': 20.0, 'fHealthEnduranceMult': 0.0,
                                   'fHealthEnduranceOffset': 5.0, 'fVATSTimeMultTargetSelect': F.VATS_SLOW,
                                   'fVATSPlayerDamageMult': 0.75, 'fVATSCriticalChargeBase': 0.0,
                                   'fVATSCriticalChargeMult': 0.0, 'fVATSCriticalChargeBonusMult': 0.0,
                                   **F.START_CONE}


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
