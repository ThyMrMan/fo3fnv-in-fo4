"""Layer 2 routes: how a player makes each stage setter of quest_plan.json run in the source game.

A line (an `info` setter) is reached by talking to a placed actor its GetIsID conditions allow, then picking the
prompts of the lines whose choices lead from the greeting, a top-level topic or an added topic to the line's
topic. An object script runs by its block on a placed reference whose base carries it: the player walking into a
trigger, activating it, killing it, or taking the item. quest_plan stores the route on each setter;
`fo4_stage_sweep --routes` writes it as steps.

See: docs/fork/fo4_test_layers_plan.md#l2
"""
import heapq
import math
import re
from collections import defaultdict

from tools.live.fo4_route_gates import LIMBS, SOUND
from tools.live.fo4_setter_needs import CTDA_OPS, NUMBER_SET, OPS, framed
from tools.validate.fo4_quest_readiness import RECORD_PREFIX
from tools.validate.preflight.quest_source import (CARRIED, INFO_GOODBYE, VARIABLE, coded_lines, condition_groups,
                                                   line_cell, line_needs, or_groups, required_speakers, script_bases,
                                                   script_lines, strip_comment, variable_tests)

#: DIAL flag Top-level: the topic is listed in every talk with a speaker its lines allow.
TOP_LEVEL = 0x02
#: The CTDA functions GetActorValue, GetStage and GetIsID (FO3 and FNV).
GET_ACTOR_VALUE, GET_STAGE, GET_IS_ID = 14, 58, 72
#: The topic a talk opens with: its line is said, not picked.
GREETING = 'GREETING'
#: The most lines a choice chain holds, from the first pick to the setter's line.
MAX_DEPTH = 6
#: The most picks from a line its `near` prompts reach back (Doctor Lesko's first meeting takes 7).
NEAR_DEPTH = 12
#: Placed references a route keeps (a case uses the first; the rest are for review).
SHOWN_REFS = 3
#: An object script's block (first word, lower case) -> the route step that runs it.
BLOCK_STEPS = {'ontriggerenter': 'trigger', 'ontrigger': 'trigger', 'onactivate': 'activate',
               'ondeath': 'kill', 'onadd': 'take', 'onhitwith': 'shoot'}
#: Game units per side of an exterior cell.
CELL_UNITS = 4096
#: Steps that want every carrier: a count (three geckos dead, three bottles hit) may need all.
EVERY_CARRIER = ('kill', 'shoot')
#: The block arguments that mean the player does it (none: anyone, so the player too).
PLAYER_WORDS = ('', 'player', 'playerref')
#: Steps the player fights in: its fighting controls must be on.
FIGHTING_STEPS = ('shoot',)
#: Steps by which a player runs a script that turns its controls back on.
REACHED_STEPS = ('trigger', 'activate')


def hexes(fids, limit: 'int | None' = SHOWN_REFS) -> list:
    """FormIDs as 8-digit hex, the first `limit` (None: all)."""
    return ['%08X' % fid for fid in list(fids)[:limit]]


def holds_at_start(cond: tuple) -> bool:
    """Whether decoded CTDA `cond` holds at the start (0; a limb: SOUND)."""
    limb = cond[2] == GET_ACTOR_VALUE and cond[3] in LIMBS
    start = SOUND if limb else 0
    return OPS[CTDA_OPS[min(cond[0] >> 5, 5)]](start, cond[1])


def holds(tests: list, value: float) -> bool:
    """Whether a variable at `value` meets one of variable_tests()' `tests`."""
    return any(OPS[CTDA_OPS[min(op, 5)]](value, number) for op, number in tests)


def always_set(text: str) -> dict:
    """{(quest lower, variable lower): number} result `text` sets outside any `if`."""
    frames, found = [], {}
    for code, _line, _block in coded_lines(text):
        framed(frames, code.strip())
        found |= {} if frames else {(quest.lower(), var.lower()): float(number)
                                    for quest, var, number in NUMBER_SET.findall(code.strip()) if quest}
    return found


def gap(here: tuple, there: tuple) -> float:
    """Level distance of two `places` in one world or interior cell; else inf."""
    if not here or not there or here[0] != there[0] or not here[0] and here[1] != there[1]:
        return math.inf
    return math.hypot(here[2] - there[2], here[3] - there[3])


class Routes:
    """The routes of one source game, over its dialogue model (`SourceGame`) and its scripted bases."""

    def __init__(self, source, export_dir):
        """Index which lines offer each topic (a choice, or an added topic), which line each follows up, and which bases
        run each script, once.
        See: docs/fork/fo4_test_layers_plan.md#added-topics
        """
        self.source, self.offered, self.followed = source, defaultdict(list), defaultdict(list)
        self.lines_of, self.found, self.ends, self.replies = defaultdict(list), {}, {}, {}
        for info in source.infos.values():
            self.lines_of[info.dial].append(info)
            for topic in dict.fromkeys((*info.choices, *info.adds)):
                self.offered[topic].append(info)
            for line in info.follow_ups:
                self.followed[line].append(info)
        self.bases = script_bases(str(export_dir))
        words = {w.lower() for text in source.texts for line in script_lines(text)
                 for w in re.findall(r'\w+', strip_comment(line))}
        self.named = {ref for name, ref in source.ref_ids.items() if name in words}

    def says(self, info, speakers: set) -> bool:
        """Whether one of `speakers` (any when empty) may say `info`."""
        allowed = required_speakers(info.conditions)
        return allowed is None or not speakers or bool(speakers & set(allowed))

    def way(self, info, speakers: set):
        """(prompts, what its lines need set first (needs_of), its lines): the shortest picks from a talk's start to `info`
        ([] for a greeting line), of those the ones needing least (cost()), along choices of lines `speakers` may say
        (a greeting is said, never picked) and from a follow-up line to the line it follows; one whose lines clash()
        only when no other does; None when MAX_DEPTH lines don't reach it.
        See: docs/fork/fo4_test_layers_plan.md#fewest-needs
        """
        queue, seen, order = [(0, 0, 0, 0, [info])], set(), 0
        while queue:
            _clash, turn, _cost, _order, path = heapq.heappop(queue)
            if path[0].fid in seen:
                continue
            seen.add(path[0].fid)
            greeting = self.greets(path[0])
            way = [self.shown(i, speakers) for i in (path[1:] if greeting else path)]
            flags = self.source.dials.get(path[0].dial, ('', 0, 0))[2]
            if (greeting or flags & TOP_LEVEL or path[0].dial in self.source.external_topics) and all(way):
                return way, self.needs_of(path), path
            picked = len(path) < MAX_DEPTH and not greeting
            steps = [[p] + path for p in self.offered.get(path[0].dial, ())] if picked else []
            steps += [[p] + path[1:] for p in self.followed.get(path[0].fid, ())]
            for step in steps:
                if step[0].fid not in seen and self.says(step[0], speakers):
                    order += 1
                    heapq.heappush(queue, (self.clash(step), turn + 1, self.cost(step), order, step))
        return None

    def clash(self, path: list) -> int:
        """How many quests the lone GetStage tests of `path`'s lines want at stages no one stage meets, and how many
        of its lines want a quest variable at another number than the lines before leave it (tested()).
        See: docs/fork/fo4_test_layers_plan.md#fresh-save
        """
        tests = defaultdict(list)
        for info in path:
            for ctype, value, func, quest, *_rest in (g[0] for g in or_groups(info.conditions) if len(g) == 1):
                if func == GET_STAGE and quest in self.source.quest_fids:
                    tests[quest].append((OPS[CTDA_OPS[min(ctype >> 5, 5)]], value))
        apart = sum(not any(all(op(stage, value) for op, value in wants)
                            for stage in (0, *self.source.stages.get(self.source.quest_fids[quest].lower(), ())))
                    for quest, wants in tests.items() if len(wants) > 1)
        return apart + self.tested(path)[1]

    def tested(self, path: list) -> tuple:
        """What `path`'s lines test, in turn, each result set on the way (always_set()): ({(quest lower, variable
        lower): the number the first line wanting one wants it at, before any line sets it}, how many tests want a
        variable at another number than the lines before leave it, {the tests neither that nor the start
        (holds_at_start()) meets, GetIsID aside}).
        See: docs/fork/fo4_test_layers_plan.md#set-on-the-way
        """
        wanted, now, clashing, left = {}, {}, 0, {}
        for info in path:
            for group in condition_groups(info):
                key, tests = variable_tests(group, self.source.quest_fids, self.source.variables)
                if key in now:
                    clashing += not holds(tests, now[key])
                    continue
                if key and all(op == 0 for op, _value in tests):
                    wanted[key] = now[key] = tests[0][1]
                    continue
                if not any(cond[2] == GET_IS_ID or holds_at_start(cond) for cond, _raw in group):
                    left[tuple(group)] = (key, tests)
            now |= always_set(info.result)
        return wanted, clashing, {group for group, (key, tests) in left.items()
                                  if key not in wanted or not holds(tests, wanted[key])}

    def needs_of(self, path: list) -> list:
        """What `path`'s lines need set first (line_needs), each once (tested())."""
        first = self.tested(path)[0]
        found = (n for i in path for n in line_needs(i, self.source.quest_fids, self.source.variables))
        return list(dict.fromkeys(n for n in found if n[0] != VARIABLE or first.get(n[1:3]) == n[3]))

    def cost(self, path: list) -> tuple:
        """(how many quest variables a test must force for `path`, off the 0 they start at; how much else it asks for:
        its other needs_of() and the tests left (tested())).
        See: docs/fork/fo4_test_layers_plan.md#fewest-needs
        """
        needs = self.needs_of(path)
        forced = sum(n[0] == VARIABLE and n[3] != 0 for n in needs)
        return forced, sum(n[0] != VARIABLE for n in needs) + len(self.tested(path)[2])

    def greets(self, info) -> bool:
        """Whether `info` is a greeting."""
        return self.source.dials.get(info.dial, ('',))[0].upper() == GREETING

    def enders(self, speakers: set) -> list:
        """The lines only `speakers` say after which the topic list shows: no choices, follow-ups or Goodbye."""
        if tuple(speakers) not in self.ends:
            self.ends[tuple(speakers)] = [
                i for i in self.source.infos.values() if not (i.choices or i.follow_ups or i.flags & INFO_GOODBYE)
                and speakers & set(required_speakers(i.conditions) or ())]
        return self.ends[tuple(speakers)]

    def intros(self, speakers: set) -> list:
        """The prompts that answer a greeting only `speakers` say, and what those lead on to, the first picks first
        but a Goodbye (it ends the talk) last; worked out once.
        See: docs/fork/fo4_test_layers_plan.md#greeting-replies
        """
        if tuple(speakers) in self.replies:
            return self.replies[tuple(speakers)]
        lines = [i for i in self.source.infos.values()
                 if i.choices and self.greets(i) and speakers & set(required_speakers(i.conditions) or ())]
        answers, topics = [], set()
        for line in lines:
            fresh = [t for t in line.choices if t not in topics]
            topics |= set(fresh)
            said = [i for t in fresh for i in self.lines_of[t] if self.says(i, speakers)]
            answers += said
            lines += [i for i in said if i.choices]
        answers.sort(key=lambda i: bool(i.flags & INFO_GOODBYE))
        self.replies[tuple(speakers)] = list(dict.fromkeys(text for text in map(self.prompt, answers) if text))
        return self.replies[tuple(speakers)]

    def near(self, info, speakers: set) -> list:
        """[[prompts]] by picks left to `info`: the prompts that say it (or a line it follows), then those whose
        line offers one of these (a top-level topic: any of enders()), up to NEAR_DEPTH deep; each prompt once.
        See: docs/fork/fo4_test_layers_plan.md#steer
        """
        found, taken, lines, seen = [], set(), [info], {info.fid}
        while lines and len(found) < NEAR_DEPTH:
            for line in lines:
                said_on = [p for p in self.followed.get(line.fid, ()) if p.fid not in seen and self.says(p, speakers)]
                seen |= {p.fid for p in said_on}
                lines += said_on
            picked = [line for line in lines if not self.greets(line)]
            own = [p for line in picked for p in (self.prompt(line), *self.shown(line, speakers).split(' || ')) if p]
            found.append([p for p in dict.fromkeys(own) if p not in taken])
            taken |= set(own)
            topics = dict.fromkeys(line.dial for line in picked)
            back = [p for topic in topics for p in self.offered.get(topic, ()) if self.says(p, speakers)]
            top = any(self.source.dials.get(t, ('', 0, 0))[2] & TOP_LEVEL for t in topics)
            lines = list({p.fid: p for p in back + self.enders(speakers) * top if p.fid not in seen}.values())
            seen |= {p.fid for p in lines}
        return [level for level in found if level]

    def prompt(self, info) -> str:
        """What a player picks to hear `info`: its own prompt, else its topic's name ('' for none, or for the
        editor's placeholder, the topic's EditorID, which no player picks).
        See: docs/fork/fo4_test_layers_plan.md#placeholder-topics
        """
        name = self.source.topic_names.get(info.dial, '')
        placeholder = name == self.source.dials.get(info.dial, ('',))[0]
        return self.source.prompts.get(info.fid) or ('' if placeholder else name)

    def shown(self, info, speakers: set) -> str:
        """`info`'s prompt, then its topic's other `speakers` lines' (`A || B`).
        See: docs/fork/fo4_test_layers_plan.md#shown-prompts
        """
        lines = [info] + [i for i in self.lines_of[info.dial] if i is not info and self.says(i, speakers)]
        return ' || '.join(dict.fromkeys(text for text in map(self.prompt, lines) if text))

    def line(self, owner: str) -> dict:
        """line_route(owner), worked out once; a copy, which the plan fills in."""
        if owner not in self.found:
            self.found[owner] = self.line_route(owner)
        return dict(self.found[owner])

    def script(self, script: str, block: str) -> dict:
        """script_route(script, block), worked out once; a copy, which the plan fills in."""
        if (script, block) not in self.found:
            self.found[script, block] = self.script_route(script, block)
        return dict(self.found[script, block])

    def line_route(self, owner: str) -> dict:
        """The route to line `owner` (hex): the placed speakers, whether all start disabled (the first one's switch,
        itself or an enable parent, in `enable`), the speaker's display name, the prompts to pick (None when no
        chain reaches its topic), that way's needs (`needs`), lines (`path`) and cell (`cell`, cell(); else the
        `goto` of its first speaker), the prompts by how near they bring a talk to it (`near`) and the replies to its
        greetings (`intros`); {} for an unknown line."""
        info = self.source.infos.get(int(owner, 16))
        if info is None:
            return {}
        bases = required_speakers(info.conditions) or []
        prompts, needs, path = self.way(info, set(bases)) or (None, [], [])
        refs = self.speakers(bases)
        first = [b for b in bases if self.source.placed.get(b)][:1]
        names = [name for name in map(self.source.display_names.get, first or bases) if name]
        off, cell = [self.source.switch(r) for r in refs], self.cell(path)
        goto = self.goto(refs[0]) if refs and not cell else {}
        return {'refs': hexes(refs), 'disabled': bool(refs) and all(off), 'name': names[0] if names else '',
                'prompts': prompts, 'needs': needs, 'path': hexes([i.fid for i in path], None),
                'near': [] if prompts is None else self.near(info, set(bases)), 'intros': self.intros(set(bases))} | (
                    {'enable': hexes(off[:1])[0]} if refs and all(off) else {}) | (
                        {'cell': cell} if cell else {}) | ({'goto': goto} if goto else {})

    def speakers(self, bases: list) -> list:
        """The placed references of `bases` a talk goes to: those quest markers point at, most marked first, else all.
        See: docs/fork/fo4_test_layers_plan.md#marked-speakers
        """
        refs = [r for b in bases for r in self.source.placed.get(b, ())]
        marked = self.source.marked
        return sorted((r for r in refs if marked[r]), key=lambda r: -marked[r]) or refs

    def cell(self, path: list) -> str:
        """FO4 EditorID of the first cell `path`'s lines want (line_cell), else ''.
        See: docs/fork/fo4_test_layers_plan.md#talk-cell
        """
        cells = (self.source.space_ids.get(line_cell(i)) for i in path)
        return next((RECORD_PREFIX + edid for edid in cells if edid), '')

    def script_route(self, script: str, block: str) -> dict:
        """The route of object script `script`'s `block`: its step (None when a player can't run that block; the
        `actor` it names when another runs it), the placed references whose base runs it, those a script names
        first (all to kill or shoot), those bases (to take: what can be carried, placed first) and the first
        reference's `name`; for a step, the `goto` before it, the reference to `enable` first (or its enable
        parent) and, for a fight, the `controls` route turning it on.
        See: docs/fork/fo4_test_layers_plan.md#named-refs
        """
        word, _, rest = block.strip().partition(' ')
        player = rest.strip().lower() in PLAYER_WORDS
        step = BLOCK_STEPS.get(word.lower()) if player else None
        facts = self.bases.get(self.source.script_fids.get(script.lower()), {})
        bases = list(facts)
        if step == 'take':
            bases = sorted((b for b in facts if facts[b][0] in CARRIED), key=lambda b: not self.source.placed.get(b))
        placed = [(r, b) for b in bases for r in self.source.placed.get(b, ())]
        placed.sort(key=lambda pair: pair[0] not in self.named)
        refs = [r for r, _base in placed]
        route = {'step': step, 'refs': hexes(refs, None if step in EVERY_CARRIER else SHOWN_REFS),
                 'bases': hexes(bases), 'name': self.prompt_name(*facts[placed[0][1]]) if placed else ''}
        route |= {'actor': rest.strip()} if word.lower() in BLOCK_STEPS and not player else {}
        if step and refs:
            off = self.source.switch(refs[0])
            goto, controls = self.goto(refs[0]), self.fighting(refs[0]) if step in FIGHTING_STEPS else {}
            route |= ({'goto': goto} if goto else {}) | ({'enable': hexes([off])[0]} if off else {})
            route |= {'controls': controls} if controls else {}
        return route

    @staticmethod
    def prompt_name(kind: str, name: str) -> str:
        """A `kind` record's prompt; '' for a door, which shows where it leads."""
        return '' if kind == 'DOOR' else name

    def fighting(self, ref: int) -> dict:
        """The route, with its `script` and `block`, of the script nearest placed `ref` (same world or cell) that
        turns the player's fighting back on (EnablePlayerControls) in a block a player walks into or activates;
        {} for none. FNV keeps fighting off until the player leaves Doc's house through such a trigger.
        See: docs/fork/fo4_test_layers_plan.md#fighting-controls
        """
        here, found = self.source.places.get(ref), []
        for site in self.source.fighting_sites:
            if site.kind == 'script' and BLOCK_STEPS.get(site.part.split(' ')[0].lower()) in REACHED_STEPS:
                route = self.script(site.owner, site.part) | {'script': site.owner, 'block': site.part}
                far = gap(here, self.source.places.get(int(route['refs'][0], 16))) if route['refs'] else math.inf
                found += [(far, route)] if route['step'] and far < math.inf else []
        return min(found, key=lambda pair: pair[0], default=(0, {}))[1]

    def goto(self, ref: int) -> dict:
        """Where the player goes before a step on placed `ref` that is not persistent (the game finds it only
        in a loaded cell): its interior cell (`cell`), else its world and grid cell; {} for a persistent ref.
        See: docs/fork/fo4_test_layers_plan.md#l2-built
        """
        world, cell, x, y, persistent = self.source.places.get(ref, (0, 0, 0.0, 0.0, True))
        if persistent:
            return {}
        if world:
            return {'world': RECORD_PREFIX + self.source.space_ids.get(world, ''), 'x': math.floor(x / CELL_UNITS),
                    'y': math.floor(y / CELL_UNITS)}
        return {'cell': RECORD_PREFIX + self.source.space_ids.get(cell, '')}
