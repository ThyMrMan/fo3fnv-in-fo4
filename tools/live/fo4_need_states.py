"""The state of the player a quest script holds one of its variables at a number by, and the steps that put them in it.

MS03's script moves MS03a2 from 1 to 2 once the player has 200 rads and back below 150: a test that only sets the
variable sees it undone. held_state() reads that from the script; quest_plan stores it on a talk's need (`held`).

See: docs/fork/fo4_test_layers_plan.md#held-states
"""
from tools.live.fo4_setter_needs import NUMBER_SET, OPS, TEST, framed, split_top, unwrap
from tools.validate.preflight.quest_source import coded_lines

#: What a held state may be, and how far from a script's own number the test keeps the player.
RADS, HEALTH = 'rads', 'health'
MARGIN = {RADS: 25, HEALTH: 0.1}
#: The script words reading each state off the player: (function lower, argument lower).
READS = {('getav', 'radiationrads'): RADS, ('getactorvalue', 'radiationrads'): RADS, ('gethealthpercentage', ''): HEALTH}
#: The Health a route run's player has over its own (fo4_stage_sweep.SURVIVE).
FULL_HEALTH = 100000


# ---------------------------------------------------------------------------
#  Reading
# ---------------------------------------------------------------------------

def settings(text: str) -> list:
    """[(variable lower, number, [its tests, TEST groups])] of each line of script `text` setting one of its own
    variables to a number: the tests ANDed around it (an OR's are left out)."""
    frames, found = [], []
    for code, _line, _block in coded_lines(text):
        framed(frames, code.strip())
        parts = [unwrap(part) for frame in frames for part in split_top(unwrap(frame), '&&')]
        tests = [m.groups() for m in (TEST.match(part) for part in parts if '||' not in part) if m]
        found += [(var.lower(), float(number), tests) for quest, var, number in NUMBER_SET.findall(code.strip())
                  if not quest]
    return found


def player_tests(tests: list) -> list:
    """[(state, op, number)] of the `tests` that read a state off the player (READS)."""
    return [(READS[name.lower(), words.strip().lower()], op, float(number)) for owner, name, words, op, number in tests
            if (owner or '').lower() == 'player' and op and (name.lower(), words.strip().lower()) in READS]


def own_value(tests: list, variable: str) -> 'float | None':
    """The number `tests` want the script's own `variable` (lower) at, None for none."""
    return next((float(number) for owner, name, words, op, number in tests
                 if not owner and name.lower() == variable and not words.strip() and op == '=='), None)


def held_state(text: str, variable: str, value: float) -> dict:
    """How quest script `text` holds `variable` at `value`: the player's `state`, the number `at` which it neither
    misses nor leaves `value`, and the lower value the script moves it up `from`; {} when the script doesn't."""
    variable, enter, start, leave = variable.lower(), [], 0.0, []
    for name, number, tests in settings(text):
        reads, before = player_tests(tests), own_value(tests, variable)
        if name != variable or not reads or before is None:
            continue
        if number == value and before < value and not enter:
            enter, start = reads, before
        elif before == value:
            leave.append(reads)
    for state, _op, number in enter[:1]:
        for at in (number + MARGIN[state], number - MARGIN[state], number):
            met = [all(OPS[op](at, n) for s, op, n in reads if s == state) for reads in (enter, *leave)]
            if met[0] and not any(met[1:]):
                return {'state': state, 'at': round(at, 3), 'from': start}
    return {}


# ---------------------------------------------------------------------------
#  Writing
# ---------------------------------------------------------------------------

def enter_steps(held: dict) -> list:
    """The console steps putting the player in `held`'s state."""
    if held['state'] == RADS:
        return ['run player.setav rads %g' % held['at']]
    return ['run player.restoreav health %d' % FULL_HEALTH,
            'run player.damageav health %d' % round(FULL_HEALTH * (1 - held['at']))]


def leave_steps(held: dict) -> list:
    """The console steps undoing enter_steps()."""
    return ['run player.setav rads 0' if held['state'] == RADS else 'run player.restoreav health %d' % FULL_HEALTH]
