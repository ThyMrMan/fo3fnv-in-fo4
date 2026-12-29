"""The karma and infamy amounts the standings quest is built with (fo4_import/spike/karma_amounts.py), and how its
script finds the factions a crime is against."""
import re
from pathlib import Path

from fo4_import.spike.karma_amounts import amount_table

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'script_convert' / 'static_scripts' / 'fallout4'
PLUGIN = ROOT / 'fo4_runtime' / 'fo4_condition'
SETTINGS = {'fKarmaModKillingEvilActor': 100.0, 'fKarmaModKillingVeryEvilActor': 2.0,
            'fKarmaModMurderingGoodNPC': -50.0, 'fKarmaModMurderingVeryGoodNPC': -100.0,
            'fKarmaModStealing': -5.0, 'fReputationMajorCrimeNeg': 30.0, 'fReputationMinorCrimeNeg': 2.0}


def test_new_vegas_scores_a_kill_only_when_a_crime_faction_claims_it():
    """Claimed kills score by alignment, unclaimed ones nothing; only a neutral victim is a murder."""
    nv = amount_table(SETTINGS, 'falloutnv')
    assert nv['KillKarmaClaimed'] == [0.0, 100.0, 2.0, -50.0, -100.0] and nv['KillMurders'] == [1, 0, 0, 0, 0]
    assert nv['KillKarmaUnclaimed'] == [0.0] * 5
    assert (nv['InfamyMajor'], nv['InfamyMinor'], nv['KarmaTheft'], nv['KarmaMin']) == (30.0, 2.0, -5.0, 0.0)


def test_fallout_3_scores_a_very_evil_kill_claimed_or_not():
    """A very evil victim scores either way; a good one is a murder."""
    fo3 = amount_table(SETTINGS, 'fallout3')
    assert fo3['KillKarmaClaimed'][2] == fo3['KillKarmaUnclaimed'][2] == 100.0
    assert fo3['KillMurders'] == [1, 0, 0, 1, 1]


def test_a_victims_crime_factions_are_asked_at_once():
    """Only CrimeSides walks CrimeFactions for the factions an actor is in, and only without the plugin's native."""
    rules = (SCRIPTS / 'F3NV_FalloutStandings.psc').read_text(encoding='utf-8')
    bodies = dict(re.findall(r'^(?:[\w\[\]]+ )?Function (\w+)\(.*?\n(.*?)^EndFunction', rules, re.M | re.S))
    assert [name for name, body in bodies.items() if 'IsInFaction(' in body and 'CrimeFactions' in body] == [
        'CountFor', 'CrimeSides']
    sides = bodies['CrimeSides']
    assert sides.index('F3NV_Factions.Among(someone, CrimeFactions)') < sides.index('CrimeFactions.GetSize()')
    assert all('CrimeSides(victim)' in bodies[name] for name in ('KillKarma', 'NameFactions', 'CountCrime', 'AddInfamy'))


def test_a_faction_without_its_counts_yet_is_not_asked_about():
    """Refresh walks only factions whose two counts a starting game has added."""
    rules = (SCRIPTS / 'F3NV_FalloutStandings.psc').read_text(encoding='utf-8')
    refresh = rules.split('Function Refresh()')[1].split('EndFunction')[0]
    assert 'Math.Min(MajorCounts.GetSize(), MinorCounts.GetSize())' in refresh and 'CrimeFactions.GetSize()' not in refresh


def test_the_plugin_registers_the_faction_native_from_the_version_the_script_asks_for():
    """factions.cpp is built and registers Among, which F3NV_Factions declares; the plugin's version is the guard's."""
    native, plugin = (PLUGIN / 'factions.cpp').read_text(), (PLUGIN / 'plugin.cpp').read_text()
    assert ' factions.cpp ' in (PLUGIN / 'build.bat').read_text() and 'RegisterFactions(vm);' in plugin
    assert '"Among", FACTIONS_SCRIPT' in native and 'FACTIONS_SCRIPT = "F3NV_Factions"' in native
    assert 'Form[] Function Among(' in (SCRIPTS / 'F3NV_Factions.psc').read_text()
    rules = (SCRIPTS / 'F3NV_FalloutStandings.psc').read_text(encoding='utf-8')
    wanted = int(re.search(r'>= (\d+)\s+Return F3NV_Factions', rules)[1])
    assert wanted <= int(re.search(r'kVersion,\s+(\d+),', plugin)[1])
