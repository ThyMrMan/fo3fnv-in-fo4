"""What FNV's and FO3's engines score the player's kills and crimes with: the alignment names, and the karma and
infamy amounts from the game's settings.

See: docs/reference/fallout_crime_and_aggression.md
"""

#: Each alignment list's property and the character data's name for it, in the order first shipped.
ALIGNMENT_LISTS = (('VeryEvilActors', 'very_evil'), ('EvilActors', 'evil'),
                   ('GoodActors', 'good'), ('VeryGoodActors', 'very_good'))

#: A kill-karma entry meaning the creature or person murder setting.
MURDER = 'murder'

#: Kill karma by alignment (neutral, evil, very evil, good, very good): claimed by a crime faction, then not.
KILL_KARMA = {'falloutnv': ((MURDER, 'fKarmaModKillingEvilActor', 'fKarmaModKillingVeryEvilActor',
                             'fKarmaModMurderingGoodNPC', 'fKarmaModMurderingVeryGoodNPC'),
                            (None, None, None, None, None)),
              'fallout3': ((MURDER, None, 'fKarmaModKillingEvilActor', MURDER, MURDER),
                           (None, None, 'fKarmaModKillingEvilActor', None, None))}

#: Each other karma or infamy property and its setting.
AMOUNTS = (('KarmaMurderNPC', 'fKarmaModMurderingNonEvilNPC'),
           ('KarmaMurderCreature', 'fKarmaModMurderingNonEvilCreature'),
           ('KarmaTheft', 'fKarmaModStealing'),
           ('KarmaMin', 'fAlignMinKarma'), ('KarmaMax', 'fAlignMaxKarma'),
           ('InfamyMajor', 'fReputationMajorCrimeNeg'), ('InfamyMinor', 'fReputationMinorCrimeNeg'))


def amount_table(settings: dict, game: str) -> dict:
    """Each amount, 0 where the game has no setting, and the kill karma by alignment."""
    out = {prop: float(settings.get(name, 0.0)) for prop, name in AMOUNTS}
    claimed, unclaimed = KILL_KARMA[game]
    out['KillMurders'] = [int(name == MURDER) for name in claimed]
    out['KillKarmaClaimed'] = [float(settings.get(name, 0.0)) if name else 0.0 for name in claimed]
    out['KillKarmaUnclaimed'] = [float(settings.get(name, 0.0)) if name else 0.0 for name in unclaimed]
    return out
