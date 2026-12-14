"""FO3/FNV game settings: the exe's defaults, overridden by the plugin's GMSTs, read by NPC health."""

from record_convert.record_types.actors_falloutnv import npc_health


def test_npc_health_matches_the_exe():
    """Officer Kendall (Base Health 10, Endurance 6, level 2) has 40; a PC Level Mult NPC counts level 1; Base
    Health 0 (FO3's corpses) is 0 health."""
    get = {'fAVDNPCHealthEnduranceOffset': -1.0, 'fAVDNPCHealthEnduranceMult': 5.0,
           'fAVDNPCHealthLevelMult': 5.0}.__getitem__
    kendall = {'DATA.BaseHealth': '10', 'DATA.Endurance': '6', 'ACBS.Level': '2', 'ACBS.Flags': '16'}
    assert npc_health(kendall, get) == 40
    assert npc_health({**kendall, 'ACBS.Flags': '128'}, get) == 35
    assert npc_health({**kendall, 'DATA.BaseHealth': '0'}, get) == 0
