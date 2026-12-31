"""Write the layer 1 stage sweep from quest_plan.json: one story case file per quest, and a last case that reports.

    py -3.14 -m tools.live.fo4_stage_sweep temp/stage_sweep/FalloutNV.esm/quest_plan.json [--save NAME]
        [--quest EDID ...] [--all-stages] [--routes] [--chain] [--opening LINE ...] [--out DIR]

Each case loads sandbox save NAME, starts the quest when the source starts it
(Start Game Enabled or a StartQuest), then for each stage the build holds and
the source reaches (every stage with --all-stages), in order: waits for it
when an earlier stage's result script or the quest's timer sets it, sets it,
checks GetStageDone, and checks the Papyrus errors converted scripts raised
meanwhile. Every check is soft (`check`), so a broken quest stops nothing;
`zz_report.f4test`, last by name, fails the run listing every failed check.

See: docs/fork/fo4_test_layers_plan.md#l1
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from tools.live import fo4_route_steps as route_steps
from tools.live.fo4_need_states import FULL_HEALTH
from tools.live.fo4_route_gates import kept

#: Seconds a stage set from the console has to report done.
STAGE_SECONDS = 10
#: Seconds an earlier stage's result script has to set a stage.
AUTO_SECONDS = 10
#: Seconds a quest script's timer has to set a stage, at least.
TIMER_SECONDS = 30
#: Seconds a timer wait gives past the timer's authored length (its poll's interval, the stage before's own wait).
TIMER_MARGIN = 10
#: Seconds a started quest has to report running.
START_SECONDS = 10
#: A route run's player after each load: Health no fight ends, a modifier a level-up keeps, added once per save.
SURVIVE = 'unless player.GetAV Health >= %d | run player.modav health %d' % (FULL_HEALTH // 2, FULL_HEALTH)
#: A route run's wait after each load for the DLC notices its quest timers raise (Point Lookout's comes ~35 s in).
SETTLE = 'settle 60'
#: Setters a stage's comment names before the rest are left out.
SHOWN = 3
#: One quest's case file, by its source EditorID; the report's, which sorts after every quest's.
CASE_FILE, REPORT_FILE = 'q_%s.f4test', 'zz_report.f4test'
REPORT_CASE = ('# The stage sweep\'s verdict: fails listing every check that failed in the cases before it.\n'
               'case zz_report\nreport\nend\n')


# ---------------------------------------------------------------------------
#  One quest
# ---------------------------------------------------------------------------

def how(setter: dict) -> str:
    """A source setter in a few words, for a stage's comment."""
    if setter['kind'] == 'stage':
        return '%s stage %d' % (setter['quest'], setter['stage'])
    if setter['kind'] == 'info':
        return 'line %s (%s; %s)' % (setter['info'], setter.get('topic') or '?',
                                     ', '.join(setter.get('speakers') or ['anyone']))
    if setter['kind'] == 'package':
        return 'package %s %s' % (setter['package'], setter['section'])
    return '%s %s %s' % (setter['kind'], setter['script'], setter['block'])


def needed(setters: list) -> list:
    """The first setter's needs when every one of `setters` has some; else []."""
    return setters[0]['needs'] if all(s.get('needs') for s in setters) else []


def automatic(quest: dict, entry: dict, before: set) -> tuple:
    """(seconds, setter, needs) when stage `entry` follows on its own: the result script of an earlier swept stage
    of the quest (`before`: (quest lower, stage)) or the quest's timer sets it; else (0, '', []). A timer is given
    its longest authored length and TIMER_MARGIN, at least TIMER_SECONDS; `needs` is needed()."""
    own = quest['source'].lower()
    live = [s for s in entry['setters'] if s['live'] and s.get('quest', '').lower() == own]
    by_stage = [s for s in live if s['kind'] == 'stage' and (own, s['stage']) in before]
    if by_stage:
        return (AUTO_SECONDS, "%s stage %d's result script" % (by_stage[0]['quest'], by_stage[0]['stage']),
                needed(by_stage))
    timers = [s for s in live if s['kind'] == 'timer']
    if timers:
        seconds = max(TIMER_SECONDS, max(s.get('seconds', 0) for s in timers) + TIMER_MARGIN)
        return round(seconds), "%s's %s timer" % (timers[0]['script'], timers[0]['block']), needed(timers)
    return 0, '', []


def stage_steps(quest: dict, entry: dict, before: set) -> list:
    """The case lines for one stage: a comment naming its setters, the wait when it follows on its own (`unmet`, not
    `check`, when its setter needs what the sweep cannot give), the setstage (skipped when the wait saw the stage
    set, as a second run would meet a stopped quest) and its checks.
    See: docs/fork/fo4_test_layers_plan.md#setter-needs
    """
    fo4, stage = quest['fo4'], entry['stage']
    note, done = '%s stage %d' % (fo4, stage), 'GetStageDone %s %d == 1' % (fo4, stage)
    setters = '; '.join(how(s) for s in entry['setters'][:SHOWN]) or 'no setter in the source'
    more = ' and %d more' % (len(entry['setters']) - SHOWN) if len(entry['setters']) > SHOWN else ''
    lines = ['# stage %d, set by %s%s' % (stage, setters, more)]
    seconds, by, needs = automatic(quest, entry, before)
    setstage = 'run setstage %s %d' % (fo4, stage)
    if seconds:
        why = ', needing %s' % ' and '.join(needs) if needs else ''
        lines.append('%s alone %d %s | %s: not set by %s%s' % ('unmet' if needs else 'check', seconds, done, note,
                                                               by, why))
        setstage = 'unless %s | %s' % (done, setstage)
    return lines + [setstage,
                    'check until %d GetStageDone %s %d == 1 | %s' % (STAGE_SECONDS, fo4, stage, note),
                    'check errors | %s' % note]


def starts(quest: dict) -> bool:
    """Whether the source starts the quest: Start Game Enabled, or a StartQuest."""
    return quest['start_enabled'] or quest['started']


def swept(quest: dict, all_stages: bool, story: bool = False) -> list:
    """Stages to set: built, reached (or `all_stages`); with `story`, not failing."""
    return [s for s in quest['stages'] if s['built'] is not False and (all_stages or s['reached'])
            and not (story and s.get('ends') == 'fail')]


def start_steps(quest: dict) -> list:
    """Layer 1's quest start: startquest, then the checks."""
    fo4 = quest['fo4']
    return ['run startquest %s' % fo4,
            'check until %d GetQuestRunning %s == 1 | %s did not start: a required alias left empty?'
            % (START_SECONDS, fo4, fo4),
            'check errors | %s start' % fo4]


def fresh_start(quest: dict, save: str, opening: tuple, game: str, before: set) -> list:
    """Load `save` (when given), keep a route run's player alive (SURVIVE), let the load's notice boxes pass (SETTLE)
    and take the `opening` lines, then start the quest if the source does.
    See: docs/fork/fo4_test_layers_plan.md#stopped-quest-fragments
    See: docs/fork/fo4_test_layers_plan.md#story-progress
    """
    lines = ['load %s' % save, *[SURVIVE, SETTLE] * bool(game), *opening] if save else []
    if starts(quest):
        lines += route_steps.start_lines(game, quest, before) if game else start_steps(quest)
    return lines


def catch_up(quest: dict, earlier: list, before: set) -> list:
    """After the start save is loaded again: starts the quest, then sets each of `earlier`'s stages that doesn't stop
    it, so the next stage meets the quest where the run left it, and adds them to `before`'s done stages.
    See: docs/fork/fo4_test_layers_plan.md#stopped-quest-catch-up
    """
    kept = [entry['stage'] for entry in earlier if not entry.get('stops')]
    before |= {(quest['source'].lower(), stage) for stage in kept}
    if not kept:
        return []
    return ['unless GetQuestRunning %s == 1 | run startquest %s' % (quest['fo4'], quest['fo4']),
            *('run setstage %s %d' % (quest['fo4'], stage) for stage in kept),
            'check errors | %s stages set again' % quest['fo4']]


def people(tries: list) -> tuple:
    """({refs `tries` kill, by their route or a body count's gate}, {refs they, and what they need, talk to or use})."""
    both = route_steps.needed(tries) + tries
    killed = {ref for kind, setter in both if kind == 'kill' for ref in (setter.get('route') or {}).get('refs', [])}
    killed |= {ref for gate in route_steps.tried_gates(both) for ref in gate.get('kill', ())}
    return killed, route_steps.talked_to(both)


def barred(quest: dict, entry: dict, before: set, killed: dict) -> set:
    """The stages already set (`before`) that route-run stage `entry` excludes: those its first route's gates leave
    out (fo4_route_gates.kept), and those whose own route killed (`killed`, {ref: stages}) someone it talks to or uses.
    See: docs/fork/fo4_test_layers_plan.md#fresh-save
    """
    own = quest['source'].lower()
    tries = route_steps.candidates(quest, entry['setters'], before)
    done = {stage for name, stage in before if name == own}
    gates = [gate for kind, setter in tries[:1] if kind != 'wait' for gate in setter.get('gates', ())]
    return done - kept(gates, own, done) | done & {s for ref in people(tries)[1] for s in killed.get(ref, ())}


def again(quest: dict, stages: list, index: int, before: set, killed: dict) -> tuple:
    """(why stage `index` of `stages` must start from the save again, the earlier stages to set after it); ('', [])
    when it need not: the stage before stopped the quest, or it excludes one already set (barred())."""
    earlier, entry = stages[:index], stages[index]
    if not index:
        return '', []
    out = barred(quest, entry, before, killed) if killed is not None else set()
    if not (out or stages[index - 1].get('stops')):
        return '', []
    full = before | {(quest['source'].lower(), e['stage']) for e in earlier}
    never = barred(quest, entry, full, killed) if killed is not None else set()
    why = 'the stage before stopped the quest' if not out else 'stage %d excludes %s' % (
        entry['stage'], ', '.join(map(str, sorted(out))))
    return why, [e for e in earlier if e['stage'] not in never]


def case_lines(quest: dict, stages: list, save: str, game: str = '', before: 'set | None' = None,
               opening: tuple = ()) -> list:
    """One quest's case: load `save` (when given), take the `opening` lines, start the quest if the source does,
    then each of `stages`, from `save` again where it must (again()); with `game` (the source plugin) each by its
    layer 2 route (fo4_route_steps), else by setstage. `before`, the run's done stages and played lines, is shared
    by a chain's cases, and a chained route case ends by completing the quest the way the source does."""
    lines = ['# %s (source %s): %d stages' % (quest['fo4'], quest['source'], len(stages)), 'case %s' % quest['source']]
    chained, before = before is not None, set() if before is None else before
    lines += fresh_start(quest, save, opening, game, before)
    killed = {}
    for index, entry in enumerate(stages):
        why, earlier = again(quest, stages, index, before, killed if game else None) if save else ('', [])
        if why:
            before -= {done for done in before if done[0] == quest['source'].lower() or done[0] == 'info'}
            lines += ['# %s: from the start save again' % why, *fresh_start(quest, save, opening, game, before)]
            lines += catch_up(quest, earlier, before)
        for ref in people(route_steps.candidates(quest, entry['setters'], before))[0] if game else ():
            killed.setdefault(ref, set()).add(entry['stage'])
        lines += route_steps.stage_lines(game, quest, entry, before) if game else stage_steps(quest, entry, before)
        before.add((quest['source'].lower(), entry['stage']))
    if chained and game and quest.get('completes'):
        lines += route_steps.complete_lines(game, quest, before)
    return lines + ['end']


# ---------------------------------------------------------------------------
#  The sweep
# ---------------------------------------------------------------------------

def chosen_quests(plan: dict, wanted: list, chain: bool) -> list:
    """The plan's quests named in `wanted` (lower EditorIDs; every quest when empty), in its order for a chain."""
    if not chain:
        return [q for q in plan['quests'] if not wanted or q['source'].lower() in wanted]
    by_name = {q['source'].lower(): q for q in plan['quests']}
    return [by_name[name] for name in wanted if name in by_name]


def write_sweep(plan: dict, out: Path, save: str, wanted: list, all_stages: bool, routes: bool = False,
                chain: bool = False, opening: tuple = ()) -> tuple:
    """Writes one case file per quest worth sweeping, and the report case (when any), into `out`, replacing the case files an
    earlier run wrote there; (quests, stages, stages waited for, {route kind: blocks} with `routes`). `wanted`
    (lower EditorIDs) narrows the quests; `opening` lines follow every load. A `chain` runs them in `wanted`'s order in
    one game: numbered files, only the first loads `save`, one shared done set, no stage that fails its quest."""
    out.mkdir(parents=True, exist_ok=True)
    for old in [*out.glob(CASE_FILE % '*'), out / REPORT_FILE]:
        old.unlink(missing_ok=True)
    quests = stages = waits = 0
    kinds, before, game = Counter(), set(), plan['game'] if routes else ''
    picked = chosen_quests(plan, wanted, chain)
    before |= {(route_steps.LATER, quest['source'].lower()) for quest in picked}
    for quest in picked:
        before.discard((route_steps.LATER, quest['source'].lower()))
        chosen = swept(quest, all_stages, chain)
        if quest['built'] is False or not (chosen or starts(quest)):
            continue
        controls = route_steps.opening_lines(game, picked if chain else [quest]) if game else []
        lines = case_lines(quest, chosen, '' if chain and quests else save, game, before if chain else None,
                           (*opening, *controls))
        name = '%02d_%s' % (quests + 1, quest['source']) if chain else quest['source']
        (out / (CASE_FILE % name)).write_text('\n'.join(lines) + '\n', encoding='utf-8')
        quests, stages = quests + 1, stages + len(chosen)
        waits += sum(': not set by ' in line for line in lines)
        kinds.update(m.group(1) for m in map(route_steps.ROUTE.match, lines) if m)
    if quests:
        (out / REPORT_FILE).write_text(REPORT_CASE, encoding='utf-8')
    return quests, stages, waits, dict(kinds)


def parse_args(argv=None):
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('plan', type=Path, help='a quest_plan.json (tools.live.fo4_quest_plan)')
    ap.add_argument('--save', default='', help='the sandbox save each case loads first (a start save)')
    ap.add_argument('--quest', nargs='*', default=[], help='only these source EditorIDs')
    ap.add_argument('--all-stages', action='store_true', help='also the stages the source never reaches')
    ap.add_argument('--routes', action='store_true', help='layer 2: each stage by its route, not setstage')
    ap.add_argument('--chain', action='store_true',
                    help='story order: the --quest quests in that order in one game, without stages that fail one')
    ap.add_argument('--opening', nargs='*', default=[], metavar='LINE',
                    help='case lines after every load of the save, such as "run stopquest FNV_VCG04"')
    ap.add_argument('--out', type=Path, help='default: the plan\'s folder')
    return ap.parse_args(argv)


def main(argv=None) -> int:
    """Writes the sweep's case files and prints their counts; 1 when the plan has no quest to sweep, else 0."""
    args = parse_args(argv)
    if args.chain and not args.quest:
        raise SystemExit('--chain needs the quests in story order: --quest A B ...')
    plan = json.loads(args.plan.read_text(encoding='utf-8'))
    if not args.save:
        print('no --save: the quests run one after another in one game, each on the state the last one left')
    out = args.out or args.plan.parent
    quests, stages, waits, kinds = write_sweep(plan, out, args.save, [q.lower() for q in args.quest],
                                               args.all_stages, args.routes, args.chain, tuple(args.opening))
    print('%s: %d quest cases, %d stages (%d waited for first) -> %s' % (plan['game'], quests, stages, waits, out))
    if kinds:
        print('routes: %s' % ', '.join('%s %d' % kv for kv in sorted(kinds.items(), key=lambda kv: -kv[1])))
    return 0 if quests else 1


if __name__ == '__main__':
    sys.exit(main())
