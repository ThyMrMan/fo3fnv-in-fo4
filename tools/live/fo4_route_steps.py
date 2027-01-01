"""Layer 2 route steps: each stage's setter run as a player runs it, from the routes in quest_plan.json.

A stage waits alone for an earlier stage of the run, its timer, or a line the run already played; else it tries
the lines its live setters offer as one conversation per speaker (`talk`: moveto, look, talk, steer to the
lines' prompts, hear any of the lines, bye; a speaker who starts disabled is enabled first by a line that
enables them), then each object script's block (`trigger`: walk in; `activate`; `kill`: every carrier;
`take`: the player gets the item), then the quest's own script or an actor's package (waited for). A stage with
none is a `gap`, set with setstage as in layer 1. Every step is a soft check skipped once the stage is done
(`unless`); a setstage keeps the case going only when no route set it (a finished quest is not restarted).

See: docs/fork/fo4_test_layers_plan.md#l2
"""
import math
import re
from itertools import zip_longest

from tools.live.fo4_need_states import enter_steps, leave_steps
from tools.live.fo4_route_gates import ARRIVE_SECONDS, MIRROR, healed, kill_steps, set_up, set_variable, source_ref
from tools.validate.fo4_quest_readiness import RECORD_PREFIX
from tools.validate.preflight.quest_source import VARIABLE

#: Seconds `talk` waits for the dialogue menu, `steer` for each prompt, `heard` for the line to end.
TALK_SECONDS, CHOOSE_SECONDS, HEAR_SECONDS = 30, 20, 60
#: The most prompts a `steer` step names besides the wanted ones, the nearest first.
GUIDES = 250
#: Seconds a route's own effect has to set the stage; a waited setter's (a package walks somewhere first).
DONE_SECONDS, WAIT_SECONDS = 10, 60
#: Seconds before `ready` after a `coc`/`cow` (the loading menu is not up at once); seconds `ready` waits for it.
SETTLE_SECONDS, LOAD_SECONDS = 2, 120
#: Units from the first target a `shoot` route walks to before it fires.
SHOOT_RANGE = 600
#: Routes a block tries in turn before its fallback.
TRIES = 3
#: Setter kinds a stage waits for: their own code runs once the stages before them are done.
WAITED = ('timer', 'quest script', 'package')
#: The entry kind in a chain's `before` of a quest it plays later: (LATER, quest lower).
LATER = 'later'
#: A route's comment line, naming its kind (counted for the sweep's coverage).
ROUTE = re.compile(r'^# (?:stage \d+|start|complete) route (\w+)')
#: A needed objective's state -> the word in its mirror global's EditorID (record_convert objectives_falloutnv).
OBJECTIVE_MIRRORS = {'completed': 'Done', 'displayed': 'Shown'}


def usable(setter: dict, kind: str) -> bool:
    """Whether a live setter of `kind` has what its route needs (a speaker and a chain; a step and a reference)."""
    route = setter.get('route') or {}
    if kind == 'info':
        return bool(route.get('refs')) and route.get('prompts') is not None
    return bool(route.get('step')) and bool(route.get('bases' if route.get('step') == 'take' else 'refs'))


def action(setter: dict):
    """(route kind, setter) a player runs `setter` by, or None: a line's talk, else the first usable site saying it
    (`said_by`); an object script's step."""
    route = setter.get('route') or {}
    if setter['kind'] == 'info':
        if usable(setter, 'info'):
            return 'talk', setter
        return next(iter(actions([s for s in route.get('said_by', ()) if s['live']])), None)
    return (route['step'], setter) if setter['kind'] == 'object script' and usable(setter, 'object script') else None


def actions(live: list) -> list:
    """[action()] of the lines (disabled speakers last, then those with more forced() needs; the ones that `attacks`
    the player only when no other is usable), then object scripts.
    See: docs/fork/fo4_test_layers_plan.md#playable-first
    See: docs/fork/fo4_test_layers_plan.md#peaceful-first
    """
    lines = sorted((s for s in live if s['kind'] == 'info'),
                   key=lambda s: (bool(s['route'].get('disabled')), forced(s)))
    talks = [s for s in lines if action(s)]
    talks = [s for s in talks if not s.get('attacks')] or talks
    return [found for found in map(action, talks + [s for s in live if s['kind'] == 'object script']) if found]


def forced(setter: dict) -> int:
    """How many of a line's needs only the console sets (no usable site, or a kill)."""
    firsts = [first_action(need['by']) for need in (setter.get('route') or {}).get('needs', ())]
    return sum(not first or first[0] == 'kill' for first in firsts)


def waits(setter: dict) -> bool:
    """Whether its own code (WAITED) or another actor (`actor`) runs it."""
    return setter['kind'] in WAITED or bool((setter.get('route') or {}).get('actor'))


def candidates(quest: dict, setters: list, before: set) -> list:
    """[(route kind, setter)] to try in turn, at most TRIES: one waited setter when an earlier stage of the run,
    the quest's timer or a line already played sets it; else actions(), then one waited quest script or package.
    `before` holds the run's done stages, (quest lower, stage), and ('info', FormID) of the lines it played."""
    own = quest['source'].lower()
    live = [s for s in setters if s['live']]
    for setter in live:
        if (setter['kind'] == 'stage' and (setter['quest'].lower(), setter['stage']) in before
                or setter['kind'] == 'info' and ('info', setter['info']) in before
                or setter['kind'] == 'timer' and setter.get('quest', '').lower() == own):
            return [('wait', setter)]
    waited = [s for s in live if waits(s)]
    return first_ways(agreeing(actions(live)) + [('wait', s) for s in waited[:1]])


def first_ways(tries: list) -> list:
    """`tries` up to TRIES different ways to set the stage: a speaker's answers to one choice (FNV says one of them
    at random) are one."""
    ways, kept = set(), []
    for kind, setter in tries:
        route = setter.get('route') or {}
        ways.add(repr([route.get(part) for part in ('refs', 'prompts', 'needs')] if kind == 'talk' else id(setter)))
        if len(ways) > TRIES:
            break
        kept.append((kind, setter))
    return kept


def agreeing(tries: list) -> list:
    """`tries` without a talk that needs a variable below what an earlier try's gates set it to (both can't hold), or
    whose gates want one no earlier talk does: set for it, the variable may close the others' way.
    See: docs/fork/fo4_test_layers_plan.md#one-setup
    """
    kept, least, talks = [], {}, False
    for kind, setter in tries:
        needs = [need['need'].split() for need in (setter.get('route') or {}).get('needs', ())] if kind == 'talk' else []
        if any(words[0] == VARIABLE and float(words[3]) < least.get((words[1], words[2]), -math.inf) for words in needs):
            continue
        wants = {(gate['quest'], gate['name']): gate['least'] for gate in setter.get('gates', ())
                 if gate['test'] == 'variable'}
        if kind == 'talk' and talks and wants.keys() - least.keys():
            continue
        kept.append((kind, setter))
        least.update(wants)
        talks |= kind == 'talk'
    return kept


def join(groups: dict, setter: dict, needs: str = '', skip: str = '') -> None:
    """Adds line `setter` to its speaker's conversation in `groups` (by first ref): its prompts, its line, the cell
    it wants the talk in (the first line's with one), its speaker's `goto`. `needs` is a console condition to wait
    for before that talk (the speaker enabled); `skip`, one that makes the talk pointless (an enabler's, once its
    speaker is enabled), dropped when a line without one joins."""
    route = setter['route']
    talk = groups.setdefault(route['refs'][0], {'ref': route['refs'][0], 'name': route.get('name', ''), 'cell': '',
                                                'near': [], 'intros': [], 'greeted': False, 'infos': [], 'needs': needs,
                                                'skip': skip, 'enable': [], 'goto': route.get('goto')})
    talk['skip'], talk['cell'] = talk['skip'] and skip, talk['cell'] or route.get('cell', '')
    talk['near'] = [a + b for a, b in zip_longest(talk['near'], route.get('near', ()), fillvalue=[])]
    talk['intros'] += route.get('intros', ())
    talk['greeted'] |= not route['prompts']
    talk['infos'] += [setter['info']] * (setter['info'] not in talk['infos'])


def first_action(setters: list):
    """The first (route kind, setter) of the live usable `setters`, or None."""
    return next(iter(actions([s for s in setters if s['live']])), None)


def need_done(need: str) -> str:
    """Console condition that `need` holds, by the mirror global the line's own condition reads: an objective's
    (`completed VCG02 10`: TES4ObjDone_VCG02_10 == 1) or a quest variable's (`variable Q v 1`: TES4QVar_Q_v == 1)."""
    words = need.split()
    if words[0] == VARIABLE:
        return 'GetGlobalValue TES4QVar_%s_%s == %s' % tuple(words[1:])
    return 'GetGlobalValue TES4Obj%s_%s_%s == 1' % (OBJECTIVE_MIRRORS[words[0]], words[1], words[2])


def moved_on(need: dict, before: frozenset) -> bool:
    """Whether a stage of `before` moved `need`'s variable on (`moved`)."""
    return any(tuple(stage) in before for stage in need.get('moved', ()))


def needed(tries: list, guards: 'dict | None' = None, guard: str = '', before: frozenset = frozenset()) -> list:
    """[(route kind, setter)] to run before a block's routes, each once, its own needs before it: per need of a
    talk's way (`needs`: an objective or quest variable) and per step's disabled reference (`enabled_by`), the
    first usable live site, for a talk's need none that kills, and none when it is moved_on(). `guards` gets, by id of each site run for a need
    (and what it needs), need_done().
    See: docs/fork/fo4_test_layers_plan.md#kill-near
    """
    found, guards = [], {} if guards is None else guards
    for kind, setter in tries:
        route = setter.get('route') or {}
        groups = ([(need['by'], need_done(need['need'])) for need in route.get('needs', ())
                   if not moved_on(need, before)] if kind == 'talk' else [(route.get('enabled_by', []), guard)])
        for first, skip in ((first_action(group), skip) for group, skip in groups):
            if first and not (kind == 'talk' and first[0] == 'kill'):
                guards.update({id(first[1]): skip} if skip else {})
                found += [item for item in needed([first], guards, skip, before) + [first] if item not in found]
    return found


def conversations(game: str, tries: list, guards: 'dict | None' = None) -> list:
    """One conversation per speaker for a block's talk routes, in order: a Say Once greeting a first talk used up
    would not offer its choices to a second. A line whose speakers all start disabled is preceded by the first
    usable live line enabling them (`enabled_by`), joined to that line's speaker's talk. A line in `guards` (by id,
    needed()) is skipped once its need holds."""
    groups, guards = {}, guards or {}
    for kind, setter in tries:
        if kind != 'talk':
            continue
        route, needs = setter['route'], ''
        enabler = next((s for k, s in actions([e for e in route.get('enabled_by', ()) if e['live']])
                        if k == 'talk'), None)
        if route.get('disabled') and enabler:
            needs = '%s.GetDisabled == 0' % source_ref(game, route['refs'][0])
            join(groups, enabler, skip=needs)
        join(groups, setter, needs, guards.get(id(setter), ''))
        if route.get('disabled') and not enabler:
            groups[route['refs'][0]]['enable'] = enabling(game, route)
    return list(groups.values())


def enabling(game: str, route: dict) -> list:
    """The steps turning on a speaker no line enables: the first stage the story does it by (its setstage), then,
    still off (a script or a timer does it), the console's enable on what keeps it off (`enable`); each skipped
    once the speaker is on.
    See: docs/fork/fo4_test_layers_plan.md#speakers-off
    """
    stage = next((s for s in route.get('enabled_by', ()) if s['live'] and s['kind'] == 'stage'), None)
    on = 'unless %s.GetDisabled == 0 | ' % source_ref(game, route['refs'][0])
    return ([on + 'check run setstage %s%s %d' % (RECORD_PREFIX, stage['quest'], stage['stage']),
             on + 'check wait %d' % SETTLE_SECONDS] if stage else []) + [
                 on + 'check run %s.enable' % source_ref(game, route['enable'])]


def steering(ref: str, talk: dict) -> list:
    """The `steer` step of `talk`: its wanted prompts (and `-`, nothing to pick, when a greeting may say a line),
    then `>>` and the GUIDES nearest prompts leading to them, last the replies to the speaker's greetings unless
    nothing need be picked; [] when its lines need no pick.
    See: docs/fork/fo4_test_layers_plan.md#steer
    """
    if not talk['near']:
        return []
    goals = list(dict.fromkeys(talk['near'][0] + ['-'] * talk['greeted']))
    levels = [*talk['near'][1:], [] if talk['greeted'] else talk['intros']]
    guides = [p for p in dict.fromkeys(p for level in levels for p in level) if p not in goals][:GUIDES]
    return ['steer %d %s %s' % (CHOOSE_SECONDS, ref, ' >> '.join(' || '.join(p) for p in (goals, guides) if p))]


def conversation_steps(game: str, talk: dict) -> list:
    """One talk: load the speaker's cell when it needs it (`goto`), turn the speaker on (enabling), wait for what it
    needs, moveto (in its `cell`, when one: go there, bring the speaker), wait, look, talk, look, `steer` to a prompt
    that says one of its lines (steering), hear any of them, bye; each step but the bye behind `unless <skip> | check`
    when it has one.
    See: docs/fork/fo4_test_layers_plan.md#talk-cell
    See: docs/fork/fo4_story_tests.md#bye-always
    """
    ref, cell = source_ref(game, talk['ref']), talk.get('cell')
    heard = ['heard %d %s %s' % (HEAR_SECONDS, talk['name'], ','.join(talk['infos']))] if talk['name'] else []
    meet = goto_steps({'cell': cell}) + ['run %s.moveto player' % ref] if cell else ['run player.moveto %s' % ref]
    steps = (goto_steps(talk.get('goto')) + talk['enable']
             + ['until %d %s' % (WAIT_SECONDS, talk['needs'])] * bool(talk['needs'])
             + meet + ['wait %d' % ARRIVE_SECONDS, 'look %s' % ref,
                ('talk %d %s %s' % (TALK_SECONDS, ref, talk['name'])).strip(), 'look %s' % ref]
             + steering(ref, talk) + heard)
    return ['unless %s | %s' % (talk['skip'], soft(step)) if talk['skip'] else step for step in steps] + ['bye']


def soft(step: str) -> str:
    """`step` as a soft check; one with a condition or a note of its own already is."""
    return step if step.startswith(('unless ', 'unmet ')) else 'check ' + step


def goto_steps(goto: dict) -> list:
    """The steps taking the player to a route's `goto` cell (interior by EditorID, else world and grid), then
    waiting for it to load; [] for none."""
    if not goto:
        return []
    command = 'coc %s' % goto['cell'] if 'cell' in goto else 'cow %s %d %d' % (goto['world'], goto['x'], goto['y'])
    return ['run %s' % command, 'wait %d' % SETTLE_SECONDS, 'ready %d' % LOAD_SECONDS]


def route_steps(game: str, kind: str, setter: dict) -> list:
    """The steps (without `check`) a player takes for route `kind` of `setter`, its `goto` cell first."""
    route = setter.get('route') or {}
    if kind == 'talk':
        return [step for talk in conversations(game, [(kind, setter)]) for step in conversation_steps(game, talk)]
    return goto_steps(route.get('goto')) + object_steps(game, kind, route)


def object_steps(game: str, kind: str, route: dict) -> list:
    """The steps of an object script's route `kind` once its references are loaded."""
    ref = source_ref(game, route['refs'][0]) if route.get('refs') else ''
    if kind == 'trigger':
        return ['run player.moveto %s' % ref, 'walk 30 %s' % ref]
    if kind == 'activate':
        return ['run player.moveto %s' % ref, 'wait %d' % ARRIVE_SECONDS, 'look %s' % ref,
                ('activate %s %s' % (ref, route.get('name', ''))).strip()]
    if kind == 'kill':
        return kill_steps(game, route['refs'])
    if kind == 'shoot':
        return ['walk 30 %s %d' % (ref, SHOOT_RANGE)] + ['shoot 1 %s' % source_ref(game, fid) for fid in route['refs']]
    if kind == 'take':
        return ['run player.additem %s 1' % source_ref(game, route['bases'][0])]
    return []


def fights(node) -> list:
    """Every `controls` route under `node` (plan quests, their setters' routes and what those need)."""
    if isinstance(node, list):
        return [found for item in node for found in fights(item)]
    if not isinstance(node, dict):
        return []
    own = [node['controls']] if 'controls' in node else []
    return own + [found for value in node.values() for found in fights(value)]


def opening_lines(game: str, quests: list) -> list:
    """The lines a run takes right after loading its save: each script turning the player's fighting on that a
    `shoot` route of `quests` needs (`controls`), run once by its route, as the story runs it before them.
    See: docs/fork/fo4_test_layers_plan.md#fighting-controls
    """
    scripts = {}
    for route in fights(quests):
        scripts.setdefault(route['script'], route)
    return [line for script, route in scripts.items()
            for line in ['# controls: %s %s' % (script, route['block'])]
            + ['check %s | controls: %s' % (step, script)
               for step in goto_steps(route.get('goto')) + object_steps(game, route['step'], route)]]


def heading(head: str, tries: list) -> list:
    """The block's comments: `head route <kind>` for the first candidate (counted), `head else <kind>` after."""
    return ['# %s %s %s: %s %s' % (head, 'else' if number else 'route', kind, setter['kind'],
                                   setter.get('info') or setter.get('script') or setter.get('package')
                                   or setter.get('quest', ''))
            for number, (kind, setter) in enumerate(tries)]


def talk_needs(tries: list) -> list:
    """The needs of a block's talks, each once: a variable two lines want at different values, as the first wants it."""
    found = {}
    for need in (need for kind, setter in tries if kind == 'talk' for need in (setter.get('route') or {}).get('needs', ())):
        found.setdefault(' '.join(need['need'].split()[:3]), need)
    return list(found.values())


def held_up(need: dict) -> list:
    """The steps bringing a variable its script moves up by the player's state (`held`) to where the script moves
    it from; [] for another need."""
    if 'held' not in need:
        return []
    quest, name = need['need'].split()[1:3]
    start = '%g' % need['held']['from']
    return ['unless GetGlobalValue %s >= %s | check run %s' % (MIRROR % (quest, name), start, line)
            for line in set_variable(quest, name, start)]


def expected(need: dict, before: frozenset) -> bool:
    """Whether the run did, or waits for, what sets `need`: the state its script reads, a site it played or one that
    runs by itself; not when it is moved_on() (this stage is the other way that one was done), nor when no site is
    one the test can play.
    See: docs/fork/fo4_test_layers_plan.md#unplayed-needs
    """
    if moved_on(need, before):
        return False
    first = first_action(need['by'])
    return 'held' in need or bool(first and first[0] != 'kill') or any(s['live'] and waits(s) for s in need['by'])


def need_steps(tries: list, before: frozenset = frozenset()) -> list:
    """Per need of a block's talks: check its mirror global (need_done()) holds (only noted as unmet when nothing is
    expected() to set it), else set it from the console (an objective's own too), so the talk is still tested.
    See: docs/fork/fo4_test_layers_plan.md#objective-fallback
    """
    steps = []
    for need in talk_needs(tries):
        how, quest, index = need['need'].split()[:3]
        done = need_done(need['need'])
        mirror, value = done.split()[1::2]
        lines = (set_variable(quest, index, value) if how == VARIABLE else
                 ['setobjective%s %s%s %s 1' % (how, RECORD_PREFIX, quest, index), 'set %s to %s' % (mirror, value)])
        steps += held_up(need) + ['until %d %s' % (DONE_SECONDS, done) if expected(need, before) else 'unmet expect ' + done]
        steps += ['unless %s | check run %s' % (done, line) for line in lines]
    return steps


def talked_to(tries: list) -> set:
    """The references `tries` talk to or use: each such route's first."""
    return {route['refs'][0] for kind, setter in tries for route in [setter.get('route') or {}]
            if kind in ('talk', 'activate') and route.get('refs')}


def tried_gates(tries: list) -> list:
    """The gates of `tries`; a body count's `kill` is left out when a try talks to or uses one it would kill.
    See: docs/fork/fo4_test_layers_plan.md#body-counts
    """
    alive = talked_to(tries)
    return [{key: value for key, value in gate.items() if key != 'kill' or not alive & set(value)}
            for _kind, setter in tries for gate in setter.get('gates', ())]


def opening(game: str, tries: list, own: str, stage: float, before: frozenset) -> list:
    """set_up() for the gates of `tries`, but for the quests a chain plays later."""
    later = frozenset(name for kind, name in before if kind == LATER)
    return set_up(game, tried_gates(tries), own, stage, later)


def waiting_cell(tries: list) -> list:
    """The steps into the first cell a waited setter wants the player in."""
    cells = [gate for kind, setter in tries if kind == 'wait' for gate in setter.get('gates', ())
             if gate['test'] == 'cell'][:1]
    return [step for gate in cells for step in goto_steps({'cell': RECORD_PREFIX + gate['cell']})]


def block_steps(game: str, tries: list, own: str = '', stage: float = math.inf,
                before: frozenset = frozenset()) -> list:
    """[(step, part)] of a block's routes: opening(), what its talks need (needed(); a line in a talk of its own,
    before) and the fallbacks for their needs (need_steps), its candidates' talks (one conversation per speaker; part
    `talk N with <name>`, so a talk that breaks is cut short alone), leaving any held state, their other routes (part
    `the route`), then the cell a waited setter wants the player in."""
    guards = {}
    first = needed(tries, guards, before=before)
    early = conversations(game, [p for p in first if p[0] == 'talk'], guards)
    talks = list(enumerate(early + conversations(game, tries), 1))
    held = [need['held'] for need in talk_needs(tries) if 'held' in need]
    steps = [(step, 'the route') for step in opening(game, first + tries, own, stage, before)
             + [step for state in held for step in enter_steps(state)]]
    steps += [('unless %s | check %s' % (guards[id(setter)], step) if id(setter) in guards else step, 'the route')
              for kind, setter in first if kind != 'talk' for step in route_steps(game, kind, setter)]
    said = [[(step, 'talk %d with %s' % (number, talk['name'] or talk['ref']))
             for step in conversation_steps(game, talk)] for number, talk in talks]
    steps += [step for group in said[:len(early)] for step in group]
    steps += [(step, 'the route') for step in need_steps(tries, before)]
    steps += [step for group in said[len(early):] for step in group]
    steps += [(step, 'the route') for state in held for step in leave_steps(state)]
    steps += [(step, 'the route') for step in dict.fromkeys(healed(tried_gates(first + tries)))]
    return steps + [(step, 'the route') for kind, setter in tries if kind != 'talk'
                    for step in route_steps(game, kind, setter)] + [(step, 'the route') for step in waiting_cell(tries)]


def block(game: str, quest: dict, head: str, setters: list, before: set, done: tuple) -> list:
    """The lines of one route block: its routes (block_steps), then the wait for `done`'s condition, each a soft
    check skipped once it holds; then the command that sets it when no route did, the check that it holds, and
    the Papyrus errors meanwhile. A talk's `bye` is never skipped: its line may set the stage and leave it open.
    `done`: (condition, command, note, the stage it is for).
    See: docs/fork/fo4_story_tests.md#bye-always
    """
    condition, fallback, note, stage = done
    tries = candidates(quest, setters, before)
    seconds = WAIT_SECONDS if any(waits(setter) for _, setter in tries) else DONE_SECONDS
    steps = block_steps(game, tries, quest['source'], stage, frozenset(before)) + [('until %d %s' % (seconds, condition), 'the route')] * bool(tries)
    lines = heading(head, tries) or ['# %s route gap: no route' % head]
    skip = 'unless %s | ' % condition
    lines += ['%s%s | %s: %s' % ('' if step == 'bye' else skip, soft(step), note, part) for step, part in steps]
    if tries and tries[0][0] == 'talk':
        before.add(('info', tries[0][1]['info']))
    return lines + ['unless %s | run %s' % (condition, fallback),
                    'check until %d %s | %s' % (DONE_SECONDS, condition, note), 'check errors | %s' % note]


def stage_lines(game: str, quest: dict, entry: dict, before: set) -> list:
    """One stage's route block; its stage joins `before`'s done stages after."""
    fo4, stage = quest['fo4'], entry['stage']
    done = ('GetStageDone %s %d == 1' % (fo4, stage), 'setstage %s %d' % (fo4, stage), '%s stage %d' % (fo4, stage),
            stage)
    return block(game, quest, 'stage %d' % stage, entry['setters'], before, done)


def complete_lines(game: str, quest: dict, before: set) -> list:
    """The completion route block, by the source's CompleteQuest sites."""
    fo4 = quest['fo4']
    done = ('GetQuestCompleted %s == 1' % fo4, 'completequest %s' % fo4, '%s complete' % fo4, math.inf)
    return block(game, quest, 'complete', quest['completes'], before, done)


def start_lines(game: str, quest: dict, before: set) -> list:
    """The quest start's route block, by the setters the source starts it with."""
    fo4 = quest['fo4']
    done = ('GetQuestRunning %s == 1' % fo4, 'startquest %s' % fo4, '%s start' % fo4, 0)
    return block(game, quest, 'start', quest['starts'], before, done)
