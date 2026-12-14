"""The karma and infamy amounts the standings quest is built with (fo4_import/spike/karma_amounts.py)."""
from fo4_import.spike.karma_amounts import amount_table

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
