"""Story cases on the hidden Fallout 4 test instance: scripted runs that check lines and stages.

    python -m tools.live.fo4_story_cases tests/story/fo4_creation.f4test tests/story/fo3_opening
        [--set SEX=male] [--from CASE] [--to CASE] [--checkpoints] [--keep | --keep-on-fail] [--repeat N]
        [--speed X] [--minutes M] [--slot N]

A case file holds cases in order; each passing case can be checkpointed
(a sandbox save), and `--from` starts from the save before that case:

    case cg02_intercom
    until 1200 GetStage FNV_CG02 >= 35     # poll a console query until it holds
    alone 30 GetStageDone FNV_CG04 141 == 1   # ... leaving any talk that opens meanwhile
    hear Dad 00031D43                      # the trace logs Dad beginning that source INFO
    heard Dad 00031D43                     # ... and ending it, its result script run
    expect GetStage FNV_CG02 < 40          # one console query, now
    unless GetStageDone FNV_CG02 40 == 1 | run setstage FNV_CG02 40    # a step only when it doesn't hold
    run player.moveto 00012345             # one console line
    answer ${SEX=male:Boy,female:Girl}     # press that button on the next message box
    close LooksMenu                        # hide that menu once it opens
    call LooksMenu 1                       # run that menu's code function 1 (ChangeSex), as its button does
    press 1 W                              # hold a key in the game window (seconds, default a tap)
    walk {Fallout3.esm:02EA54}             # face that source ref and walk to it ([seconds] ref [radius])
    activate {Fallout3.esm:047803}         # the player activates that source ref
    look {FalloutNV.esm:104C0F}            # turn the player toward it: FO4 lists a talk's choices only then
    turn {FalloutNV.esm:104C6D} player     # turn the first ref toward the second, or the player
    talk 60 {Fallout3.esm:0309A8}          # ... again until its dialogue menu opens (a name after it: E only there)
    choose 60 Yes, ma'am.                  # pick the listed line holding those words
    bye                                    # leave the talk (Tab) until the dialogue menu closes
    ready 120                              # in a cell, nothing loading
    wait 5                                 # real seconds
    tags                                   # a game menu, worded for every game (case_menus)
    end

`hear [seconds] <speaker> <INFO>` reads the trace's `line` entries (speaker
name, source INFO FormID). `${NAME}` takes `--set NAME=value`. `{Plugin.esm:id}`
in any step is that source record's FormID in the running game (fo4_story_moves).

See: docs/fork/fo4_story_tests.md#cases
"""
import argparse
import collections
import dataclasses
import math
import operator
import re
import sys
import time
from pathlib import Path

from tools.live import case_menus, fo4_checkpoints, fo4_evidence
from tools.live import fo4_story_lists as lists
from tools.live import fo4_story_talk as talk
from tools.live import fo4_sweep_steps as sweep
from tools.live import fo4_test_instance as T
from tools.live import game_input, hidden_launch
from tools.live.fo4_story_moves import CaseFailed, Refs, activate, aim, hold, shoot, swing, turn, walk
from tools.live.game_bridge import Bridge, BridgeError

OPS = {'<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge,
       '==': operator.eq, '!=': operator.ne}
#: Seconds a `hear` waits when the case names none.
HEAR_SECONDS = 300
#: The console's reply to a command it ignores while the player is in no cell; seconds `run` retries it.
IGNORED, RUN_SECONDS = 'please start the game or go into a cell first', 30
#: The console commands that move the player elsewhere at once.
JUMPS = ('player.moveto', 'coc', 'cow', 'coe')
#: How `tdetect` and `tgm` name the state they left ('AI Detection is  Off', 'God Mode enabled.').
TOGGLES = {'tdetect': 'AI Detection is', 'tgm': 'God Mode'}
#: How often switch() sends its toggle.
TOGGLE_TRIES = 5
#: Seconds `shot <name> loading` waits for the loading screen, then for its picture to fade in.
LOADING_SECONDS, FADE_IN_SECONDS = 30, 1
#: Seconds a message box has to close after each key `answer` presses.
PRESS_SECONDS = 3
#: The keys `answer` accepts a box with, in turn: Fallout 4's Accept is Enter and E.
ACCEPT_KEYS = (('Enter', hidden_launch.SCAN_ENTER), ('E', hidden_launch.SCANCODES['e']))
#: A quest a step names (`GetStage FNV_CG01 >= 80`), for the failure snapshot.
QUEST = re.compile(r'GetStage(?:Done)?\s+(\w+)', re.IGNORECASE)
#: Lines of the trace a failure snapshot repeats.
SNAPSHOT_LINES = 12
#: Steps that run another step, which fills in its own source records: a record missing fails only that step.
WRAPPERS = ('unless', 'check', 'unmet')
#: What a failure's text ends with when the game stood at the main menu.
AT_MENU = ' [at the main menu]'
#: A one-button message box a step does not wait for is accepted after this many seconds.
BOX_SECONDS = 10
#: ... and during a `choose` or `walk`, whose own steps never wait for a box.
STEP_BOX_SECONDS = 1
#: The most an `until` waits past its seconds for time message boxes were up.
BOX_GRACE = 60
#: Seconds `steer` gives a talk it opens again.
STEER_TALK_SECONDS = 30
#: What the results say of a case no game ran.
NOT_RUN = 'not run: '
#: Failures in a row that end a `--keep-going` run: of one kind, or of cases that each go on from the one before.
STOP_AFTER = 3
#: `${NAME}`, or `${NAME=a:x,b:y}` choosing x or y by NAME's value.
FILL = re.compile(r'\$\{(\w+)(?:=([^}]*))?\}')
#: Where a line's comment starts; `#205` in a check's note is an issue's number.
COMMENT = re.compile(r'#(?!\d)')

#: `TES4TRACE|time|line|[script < (ref)>] 'Name'|INFO|Begin|...` -> name, INFO, phase (an FNV Goodbye ends `end goodbye`).
LINE = re.compile(r"TES4TRACE\|[^|]*\|line\|[^|]*'([^'|]*)'\|([0-9A-Fa-f]{8})\|(Begin|End|end goodbye)")
#: ... a line's Begin -> the speaker's ref, which `talking` counts.
BEGUN = re.compile(r"TES4TRACE\|[^|]*\|line\|\[[^|]*\(([0-9A-F]{8})\)>\][^|]*\|[0-9A-F]{8}\|Begin\b", re.I)
#: `TES4TRACE|time|Hit|[script < (ref)>] 'Name'|[attacker (ref)>]...`, a traced OnHit -> the ref hit, its attacker.
HIT = re.compile(r"TES4TRACE\|[^|]*\|hit\|\[[^|]*\(([0-9A-F]{8})\)>\][^|]*(?:\|\[[^|]*\(([0-9A-F]{8})\)>\])?", re.I)
#: `TES4TRACE|time|Anim|[script < (ref)>] 'Name'|weaponFire`, a traced shot -> the ref firing.
FIRE = re.compile(r"TES4TRACE\|[^|]*\|anim\|\[[^|]*\(([0-9A-F]{8})\)>\][^|]*\|weaponFire\b", re.I)
#: The player's FormID, which `gunfire` takes as `player`.
PLAYER = '00000014'
#: Seconds between `talking`'s rounds of IsTalking asks over its actors.
TALK_POLL = 0.25


# ---------------------------------------------------------------------------
#  Case files
# ---------------------------------------------------------------------------

@dataclasses.dataclass
class Case:
    """One case: its name and its (line number, verb, rest) steps."""

    name: str
    steps: list


def case_text(paths: list) -> str:
    """Each case file, or each folder's `*.f4test` by name, in turn, joined."""
    files = []
    for path in paths:
        found = [path] if path.is_file() else sorted(path.glob('*.f4test'))
        if not found:
            raise SystemExit('no case files in %s' % path)
        files += found
    return '\n'.join(f.read_text(encoding='utf-8') for f in files)


def fill(match: re.Match, values: dict) -> str:
    """`${NAME}` -> NAME's value; `${NAME=a:x,b:y}` -> the text listed for that value."""
    name, choices = match.groups()
    if name not in values:
        raise SystemExit('the cases need --set %s=...' % name)
    return dict(pair.split(':', 1) for pair in choices.split(','))[values[name]] if choices else values[name]


def parse(text: str, values: dict) -> list:
    """The cases in case-file `text`, `${...}` filled from `values`."""
    cases, current = [], None
    for number, raw in enumerate(text.splitlines(), 1):
        line = FILL.sub(lambda m: fill(m, values), COMMENT.split(raw, maxsplit=1)[0]).strip()
        if not line:
            continue
        verb, _, rest = line.partition(' ')
        if verb == 'case':
            current = Case(rest.strip(), [])
            cases.append(current)
        elif verb == 'end':
            current = None
        elif current is None:
            raise SystemExit('line %d: %r outside a case' % (number, line))
        else:
            current.steps.append((number, verb, rest.strip()))
    return cases


def chosen(cases: list, first: str, last: str) -> list:
    """`cases` from `first` (else the start) through `last` (else the end)."""
    names = [c.name for c in cases]
    for name in (first, last):
        if name and name not in names:
            raise SystemExit('no case %r' % name)
    start = names.index(first) if first else 0
    stop = names.index(last) + 1 if last else len(cases)
    return cases[start:stop]


# ---------------------------------------------------------------------------
#  The trace
# ---------------------------------------------------------------------------

class Trace:
    """The sandbox's Papyrus log, read forward from where the run began."""

    def __init__(self, path: Path):
        """Starts at the log's current end, so only this run's lines count."""
        self.path = path
        self.offset = path.stat().st_size if path.is_file() else 0
        self.heard = []
        self.cursor = 0
        self.hits, self.hits_by, self.fires = collections.Counter(), collections.Counter(), collections.Counter()
        self.begun = collections.Counter()

    def lines_begun(self, ref: str) -> int:
        """Traced lines `ref` (FormID hex) began so far."""
        self.read()
        return self.begun[ref.upper()]

    def hits_on(self, ref: str) -> int:
        """Traced hits on `ref` (FormID hex) so far."""
        self.read()
        return self.hits[ref.upper()]

    def gunfire(self, shooter: str, target: str) -> tuple:
        """(traced shots by `shooter`, its traced hits on `target`) so far."""
        self.read()
        return self.fires[shooter.upper()], self.hits_by[target.upper(), shooter.upper()]

    def read(self) -> list:
        """The (name, INFO, phase) line entries written since the last read, also kept in `heard`; `hits` counts
        the traced hits by ref, `hits_by` by (ref, attacker), `fires` the traced shots by ref, `begun` lines by
        speaker ref."""
        if not self.path.is_file():
            return []
        if self.path.stat().st_size < self.offset:
            self.offset = 0
        with open(self.path, 'rb') as f:
            f.seek(self.offset)
            chunk = f.read()
        complete = chunk.rfind(b'\n') + 1
        self.offset += complete
        text = chunk[:complete].decode('utf-8', 'replace')
        found_hits = [(ref.upper(), by.upper()) for ref, by in HIT.findall(text)]
        self.hits.update(ref for ref, _ in found_hits)
        self.hits_by.update(found_hits)
        self.fires.update(ref.upper() for ref in FIRE.findall(text))
        self.begun.update(ref.upper() for ref in BEGUN.findall(text))
        found = [(name, info, 'Begin' if phase == 'Begin' else 'End') for name, info, phase in LINE.findall(text)]
        self.heard += found
        return found


# ---------------------------------------------------------------------------
#  Steps
# ---------------------------------------------------------------------------

def query(bridge: Bridge, text: str) -> float:
    """The number a console query printed (talk.console_value); when none (silent or text-only such as
    GetUnconscious), the test DLL's `condition` value; fails on neither.
    See: docs/fork/fo4_story_tests.md#cases
    """
    output = T.send(bridge, text)
    meaning = talk.console_value(output)
    if meaning is None and bridge is not None:
        try:
            return float(bridge.request('condition', text=text)['value'])
        except BridgeError as err:
            shown = '%r' % output.strip() if output.strip() else 'nothing'
            raise CaseFailed('%r printed %s, and as a condition: %s' % (text, shown, err)) from err
    if meaning is None:
        raise CaseFailed('%r printed no value: %r' % (text, output.strip()))
    return meaning


def condition(rest: str) -> tuple:
    """(console query, compare, value) of `<query...> <op> <value>`."""
    words = rest.split()
    if len(words) < 3 or words[-2] not in OPS:
        raise CaseFailed('expected "<query> <op> <value>", got %r' % rest)
    return ' '.join(words[:-2]), OPS[words[-2]], float(words[-1])


def until(bridge: Bridge, rest: str, each=None) -> None:
    """Polls `<seconds> <query> <op> <value>` once a second until it holds, calling `each` (when given) first; time
    it says a message box was up, which pauses the game, is not counted (at most BOX_GRACE s).
    See: docs/fork/fo4_story_tests.md#boxes
    """
    seconds, _, rest = rest.partition(' ')
    text, compare, value = condition(rest)
    deadline, last = time.time() + float(seconds), None
    latest = deadline + BOX_GRACE
    while time.time() < deadline:
        began, boxed = time.time(), each and each()
        try:
            last = query(bridge, text)
        except CaseFailed as err:
            last = str(err)
        if isinstance(last, float) and compare(last, value):
            return
        time.sleep(1)
        if boxed:
            deadline = min(deadline + time.time() - began, latest)
    raise CaseFailed('%s still %s after %s s' % (text, last, seconds))


def expect(bridge: Bridge, rest: str) -> None:
    """Checks `<query> <op> <value>` once."""
    text, compare, value = condition(rest)
    got = query(bridge, text)
    if not compare(got, value):
        raise CaseFailed('%s is %s' % (text, got))


def staggers(bridge: Bridge, rest: str) -> None:
    """`<ref|player> [<op> <value>]`: the test DLL's staggers on the actor since the last ask, counted afresh;
    with a comparison, fails when it does not hold or the actor's graph raised no event meanwhile (unwatched).
    See: docs/fork/fo4_story_tests.md#cases
    """
    ref, *compared = rest.split()
    if compared and (len(compared) != 2 or compared[0] not in OPS):
        raise CaseFailed('expected "<ref> [<op> <value>]", got %r' % rest)
    try:
        seen = bridge.request('staggers', text='' if ref.lower() == 'player' else ref)
    except BridgeError as err:
        raise CaseFailed(str(err)) from err
    print('    staggers %s -> %s' % (ref, seen), flush=True)
    if compared and not seen['events']:
        raise CaseFailed('%s raised no graph event since the last ask: no stagger could be seen' % ref)
    if compared and not OPS[compared[0]](seen['staggers'], float(compared[1])):
        raise CaseFailed('%s staggered %d times' % (ref, seen['staggers']))


def trespass(bridge: Bridge, rest: str) -> None:
    """`trespass [<label>]`: prints the test DLL's trespass line for the player's cell (its IsTrespassing bit, Fallout
    4's rule called and re-read, each input); checks nothing, fails only when the DLL cannot answer.
    See: docs/fork/fo4_story_tests.md#trespass
    """
    try:
        line = bridge.request('trespass')['line']
    except BridgeError as err:
        raise CaseFailed(str(err)) from err
    print('    %s%s' % ('%s: ' % rest if rest else '', line), flush=True)


def replies(bridge: Bridge, rest: str) -> None:
    """`<seconds> <pattern> <console line>`: sends the line each second until its reply holds the pattern (a regular
    expression with no space in it, any case); fails with the last reply. For replies that carry no `>>` number.
    See: docs/fork/fo4_story_tests.md#replies
    """
    seconds, pattern, line = rest.split(None, 2)
    deadline, reply = time.time() + float(seconds), ''
    while time.time() < deadline:
        reply = T.send(bridge, line) or reply
        found = re.search(pattern, reply, re.IGNORECASE)
        if found:
            print('    %s -> %s' % (line, ' '.join(found.group().split())), flush=True)
            return
        time.sleep(1)
    raise CaseFailed('no reply to %s held %s in %s s; the last: %r' % (line, pattern, seconds, reply))


def gunfire(trace: Trace, rest: str) -> None:
    """`<seconds> <shooter> <target|player>`: waits that long, then prints the shooter's traced shots and its traced
    hits on the target, per second and per shot; fails when it fired none (nothing was measured).
    See: docs/reference/fallout_ranged_combat.md#measured
    """
    seconds, shooter, target = rest.split()
    target = PLAYER if target.lower() == 'player' else target
    before = trace.gunfire(shooter, target)
    time.sleep(float(seconds))
    shots, hits = (now - then for now, then in zip(trace.gunfire(shooter, target), before))
    print('    gunfire %s -> %s: %d shots (%.2f/s), %d hits (%.2f a shot)'
          % (shooter, target, shots, shots / float(seconds), hits, hits / shots if shots else 0.0), flush=True)
    if not shots:
        raise CaseFailed('%s fired no traced shot in %s s' % (shooter, seconds))


def speaking(bridge: Bridge, ref: str) -> 'bool | None':
    """Whether actor `ref` is talking now (the IsTalking condition); None when the game gives no answer."""
    try:
        return query(bridge, '%s.IsTalking' % ref) > 0
    except CaseFailed:
        return None


def talking(bridge: Bridge, rest: str, trace: 'Trace | None' = None) -> None:
    """`<seconds> <ref>... [<op> <lines a minute>]`: asks each actor's IsTalking every TALK_POLL s for that long, a
    rise counting as a line begun, and counts the trace's line Begins of each (`trace`); an actor's lines are the
    larger count. Prints both counts and the lines a minute of them all, which a comparison then checks. Fails when
    no actor answered. Two lines with no gap between polls count once.
    See: docs/fork/fo4_story_tests.md#talking
    """
    words = rest.split()
    compared = words[-2:] if len(words) > 3 and words[-2] in OPS else []
    seconds, refs = float(words[0]), words[1:len(words) - len(compared)]
    rises, was, answered = dict.fromkeys(refs, 0), dict.fromkeys(refs, False), set()
    traced = {ref: trace.lines_begun(ref) if trace else 0 for ref in refs}
    deadline = time.time() + seconds
    while time.time() < deadline:
        for ref in refs:
            now = speaking(bridge, ref)
            answered |= {ref} if now is not None else set()
            rises[ref] += bool(now) and not was[ref]
            was[ref] = bool(now)
        time.sleep(TALK_POLL)
    traced = {ref: (trace.lines_begun(ref) if trace else 0) - traced[ref] for ref in refs}
    lines = {ref: max(rises[ref], traced[ref]) for ref in refs}
    rate = sum(lines.values()) * 60.0 / seconds
    print('    talking %g s: IsTalking rises %s, traced Begins %s; %.2f lines a minute'
          % (seconds, rises, traced, rate), flush=True)
    if not answered:
        raise CaseFailed('no actor of %s answered IsTalking' % ' '.join(refs))
    if compared and not OPS[compared[0]](rate, float(compared[1])):
        raise CaseFailed('%.2f lines a minute, not %s %s' % (rate, *compared))


def box(bridge: Bridge, rest: str) -> None:
    """`[seconds] <words>`: waits for a message box whose text holds the words (compared plain), leaving it open."""
    seconds, words = timed(rest)
    deadline, seen = time.time() + seconds, None
    while time.time() < deadline:
        seen = (fo4_evidence.message_box(bridge) or {}).get('body') or seen
        if seen and talk.plain(words) in talk.plain(seen):
            return
        time.sleep(0.5)
    raise CaseFailed('no message box held %r in %g s; the last said %r' % (words, seconds, seen))


def unless(game, rest: str, step) -> None:
    """`<query> <op> <value> | <step>`: runs the case step (`run <console line>`, `check talk ...`) with `step`
    (run_step) only when the condition does not hold now (a query the game can't answer doesn't)."""
    held, _, line = (part.strip() for part in rest.partition(' | '))
    try:
        text, compare, value = condition(game.refs.fill(held))
        holds = compare(query(game.bridge, text), value)
    except CaseFailed as err:
        print('    not known to hold: %s' % err, flush=True)
        holds = False
    if not holds:
        verb, _, more = line.partition(' ')
        step(game, verb, more)


def hear(trace: Trace, rest: str, when: str = 'Begin', boxes=lambda: False) -> None:
    """Waits for `[seconds] <speaker name> <INFO>[,<INFO>...]` (any of them) to reach `when` (Begin or End) in the
    trace after the last line heard; a line's End is after its result script ran. Each check calls `boxes`."""
    seconds, text = timed(rest)
    speaker, _, info = text.rpartition(' ')
    speaker, infos = speaker.lower(), {i.upper().zfill(8) for i in info.split(',')}
    deadline = time.time() + seconds
    while time.time() < deadline:
        boxes()
        trace.read()
        for k in range(trace.cursor, len(trace.heard)):
            name, line, phase = trace.heard[k]
            if name.lower() == speaker and line.upper() in infos and phase == when:
                trace.cursor = k + 1
                return
        time.sleep(0.5)
    seen = ['%s %s %s' % entry for entry in trace.heard[-8:]]
    raise CaseFailed('%s never reached %s of %s in %g s; last lines: %s' % (speaker, when, info, seconds, seen))


def timed(rest: str) -> tuple:
    """(seconds, text) of `[seconds] <text>`, seconds HEAR_SECONDS when not given."""
    first, _, text = rest.partition(' ')
    return (float(first), text) if text and first.replace('.', '', 1).isdigit() else (HEAR_SECONDS, rest)


def menu(game, rest: str, is_open: bool = True) -> None:
    """Waits `[seconds] <menu>` for that menu to be open (`is_open`) or closed, through status alone (no console
    line), accepting boxes nobody waits for (Boxes)."""
    seconds, name = timed(rest)
    boxes = Boxes(game.bridge, game.front, name)

    def there(state: dict) -> bool:
        """Whether the menu is as awaited in `state`."""
        boxes.look(state)
        return (name in state['menus']) == is_open

    try:
        T.wait_status(game.bridge, there, seconds)
    except BridgeError as err:
        raise CaseFailed(str(err)) from err


class Boxes:
    """Message boxes that open during a wait: one with a single button, up for BOX_SECONDS, is named and accepted.
    One with a choice stays: the case has to answer it. See: docs/fork/fo4_story_tests.md#boxes"""

    MENU = 'MessageBoxMenu'

    def __init__(self, bridge: Bridge, front, awaited: str = '', after: float = BOX_SECONDS):
        """Boxes of menu `awaited` are the step's; others are taken `after` s."""
        self.bridge, self.front, self.awaited, self.since = bridge, front, awaited.lower(), 0.0
        self.after = after

    def look(self, state: dict) -> None:
        """Takes the box up in `state`, when it is this class's to take."""
        if self.awaited == self.MENU.lower() or self.MENU not in state['menus']:
            self.since = 0.0
            return
        self.since = self.since or time.time()
        if time.time() - self.since < self.after:
            return
        self.since = time.time()
        box = fo4_evidence.message_box(self.bridge) or {}
        if len(box.get('buttons', ())) == 1 and 'body' in box:
            print('    unexpected box accepted: %s' % box['body'], flush=True)
            answer(self.bridge, '5 %s' % box['buttons'][0], self.front)

    def poll(self) -> bool:
        """look() at the status now; whether a message box is up (False while the game loads)."""
        try:
            state = self.bridge.status()
        except BridgeError as err:
            if err.code != 'E_LOADING':
                raise
            return False
        self.look(state)
        return self.MENU in state['menus']


def on_menu(bridge: Bridge, cmd: str, rest: str) -> dict:
    """Runs bridge `cmd` on `[seconds] <text>` once its menu is open and not busy, waiting up to seconds (default
    HEAR_SECONDS)."""
    seconds, text = timed(rest)
    deadline = time.time() + seconds
    while True:
        try:
            result = bridge.request(cmd, text=text)
            print('    %s %s -> %s' % (cmd, text, result), flush=True)
            return result
        except BridgeError as err:
            if err.code not in ('E_NOMENU', 'E_LOADING', 'E_BUSY') or time.time() > deadline:
                raise CaseFailed(str(err)) from err
        time.sleep(0.5)


def price(bridge: Bridge, rest: str) -> None:
    """`[seconds] <menu> <list> <item words> <op> <value>`: the value the menu's item card shows for the first item
    of that list holding the words (lists.shown_value), checked once it is listed, within seconds.
    See: docs/fork/fo4_story_tests.md#cases
    """
    seconds, text = timed(rest)
    held, compare, value = condition(text)
    menu_name, rows, words = held.split(' ', 2)
    deadline, got, listed = time.time() + seconds, None, []
    while got is None and time.time() <= deadline:
        try:
            got, listed = lists.shown_value(bridge, menu_name, rows, words)
        except BridgeError as err:
            if err.code not in lists.NOT_YET:
                raise CaseFailed(str(err)) from err
        if got is None:
            time.sleep(0.5)
    if got is None:
        raise CaseFailed('no value shown for "%s" in %s %s: %s' % (words, menu_name, rows, listed))
    print('    %s %s "%s" shows %g' % (menu_name, rows, words, got), flush=True)
    if not compare(got, value):
        raise CaseFailed('%s shows %g for "%s"' % (menu_name, got, words))


def offer(bridge: Bridge, rest: str) -> None:
    """`[seconds] <menu> <item words>`: the player drops, stores or sells one of that item from the open menu
    (lists.offer). An item not listed within seconds is only said: the counts after it decide.
    See: docs/fork/fo4_story_tests.md#offer
    """
    seconds, text = timed(rest)
    menu_name, _, words = text.partition(' ')
    if menu_name not in lists.OFFERS or not words:
        raise CaseFailed('offer wants `[seconds] <%s> <item words>`, got %r' % ('|'.join(lists.OFFERS), rest))
    deadline, given, listed = time.time() + seconds, False, None
    while not given and time.time() <= deadline:
        try:
            given, listed = lists.offer(bridge, menu_name, words)
        except BridgeError as err:
            if err.code not in lists.NOT_YET:
                raise CaseFailed(str(err)) from err
        if not given:
            time.sleep(0.5)
    if listed is None:
        raise CaseFailed('%s never showed its items' % menu_name)
    print('    %s: "%s" %s' % (menu_name, words, 'given away' if given else 'not listed'), flush=True)


def answer(bridge: Bridge, rest: str, front) -> None:
    """Selects button `[seconds] <label>` on the next message box and accepts it as a player does: Enter, then E
    (Fallout 4's other Accept key) if the box is still up. The game is brought to the front first (`front`).
    Holds when the box is gone or another one is up.
    """
    shown = on_menu(bridge, 'button', rest)
    if shown['selected'] != shown['wanted']:
        raise CaseFailed('the box selected %s, not %s' % (shown['selected'], shown['wanted']))
    for name, scan in ACCEPT_KEYS:
        front()
        hidden_launch.tap_key(scan, tick=getattr(bridge, 'status', None))
        if box_gone(bridge, timed(rest)[1], shown):
            print('    the box took %s' % name, flush=True)
            return
    raise CaseFailed('the box %s took none of %s' % (shown['buttons'], ', '.join(n for n, _ in ACCEPT_KEYS)))


def box_gone(bridge: Bridge, label: str, shown: dict) -> bool:
    """Whether the message box `shown`, its button `label` selected, closes within PRESS_SECONDS, also when a box
    with another text or other buttons follows at once; a box still up keeps `label` selected."""
    deadline = time.time() + PRESS_SECONDS
    while time.time() < deadline:
        try:
            if bridge.request('button', text=label).get('body') != shown.get('body'):
                return True
        except BridgeError as err:
            if err.code in ('E_NOMENU', 'E_NOBUTTON'):
                return True
        time.sleep(0.25)
    return False


def press(bridge: Bridge, rest: str, front) -> None:
    """Holds key `[seconds] <name>` (hidden_launch.SCANCODES) in the game window, brought to the front first
    (`front`); a frame-synced tap when no seconds. `wheel_up` and `wheel_down` turn the mouse wheel a notch."""
    *held, name = rest.split()
    if name.lower() in game_input.WHEEL_NOTCHES:
        front()
        game_input.turn_wheel(name.lower())
        return
    scan = hidden_launch.SCANCODES.get(name.lower())
    if scan is None:
        raise CaseFailed('no key %r; known: %s' % (name, ', '.join(hidden_launch.SCANCODES)))
    front()
    if held:
        hidden_launch.tap_key(scan, float(held[0]))
    else:
        hidden_launch.tap_key(scan, tick=getattr(bridge, 'status', None))


def run(bridge: Bridge, rest: str) -> None:
    """Sends console command `rest` and prints its reply, sending it again each second for up to RUN_SECONDS while
    the console ignores it (`IGNORED`: the player between cells, as a stage moves them).
    See: docs/fork/fo4_test_layers_plan.md#unmet-waits
    """
    end = time.time() + RUN_SECONDS
    reply = T.send(bridge, rest)
    while IGNORED in reply and time.time() < end:
        time.sleep(1)
        reply = T.send(bridge, rest)
    print('    %s -> %r' % (rest, reply.strip()), flush=True)


def console(game, rest: str) -> None:
    """The run step: a save waits out an open message box, which blocks it, and has to reach the disk, or the next
    load reads an older one; a jump (JUMPS) first leaves an open talk; else run().
    See: docs/fork/fo4_story_tests.md#checkpoints
    """
    verb, _, name = rest.partition(' ')
    if verb.lower() in JUMPS:
        talk.leave_first(game.bridge, name.split(' ')[0], game.front)
    if verb.lower() != 'save' or not game.saves:
        return run(game.bridge, rest)
    settle(game, '0')
    if not game.saves.write(game.bridge, name.strip()):
        raise CaseFailed('the game did not write save %s' % name.strip())


def switch(bridge: Bridge, toggle: str, wanted: str) -> None:
    """Sends console toggle `toggle` (TOGGLES) until its reply names the `wanted` state; it gives none while a load
    holds the main thread."""
    for _ in range(TOGGLE_TRIES):
        reply = T.send(bridge, toggle).strip()
        print('    %s -> %r' % (toggle, reply), flush=True)
        if TOGGLES[toggle] in reply and reply.lower().rstrip('.').split()[-1] == wanted:
            return
        time.sleep(1)
    raise CaseFailed('%s did not leave it %s: %s' % (toggle, wanted, reply or 'no reply'))


def toggles_back(game, case: 'Case') -> None:
    """AI detection on and god mode off again after a `case` that set them, passed or failed: both outlive a load. A
    game that no longer answers is left, as its relaunch starts that way.
    See: docs/fork/fo4_story_tests.md#detection
    """
    used = {(verb, rest if verb == 'run' else '') for _, verb, rest in case.steps}
    for step, toggle, wanted in ((('detection', ''), 'tdetect', 'on'), (('run', 'tgm'), 'tgm', 'disabled')):
        if step in used:
            try:
                switch(game.bridge, toggle, wanted)
            except (CaseFailed, BridgeError) as err:
                print('    not restored: %s' % err, flush=True)


def ready(bridge: Bridge, rest: str) -> None:
    """Waits up to `[seconds]` (180) for a loaded cell with no loading menu."""
    started = time.monotonic()
    T.wait_status(bridge, lambda s: s['cell'] and 'LoadingMenu' not in s['menus'], float(rest or 180))
    print('    ready after %.1f s' % (time.monotonic() - started), flush=True)


@dataclasses.dataclass
class Game:
    """The running game a case drives: its bridge, the trace, a call bringing it to the front, source records."""

    bridge: Bridge
    trace: Trace
    front: object
    refs: Refs
    #: The global time multiplier (`sgtm`) an `until` waits at; 1 leaves the game's own.
    speed: float = 1.0
    #: The sandbox saves (fo4_checkpoints.Saves); None checks no save before loading it.
    saves: object = None
    #: The ref the last `look` turned to, until a `closed` step: `choose` keeps facing it (pick_facing).
    facing: str = ''
    #: {ref: the name its prompt shows} of the speakers `talk` was given with one, for a talk opened again.
    names: dict = dataclasses.field(default_factory=dict)
    #: Saves the game window under a name (fo4_evidence.Evidence.picture); None keeps no picture.
    picture: object = None
    #: The keys and mouse buttons a `down` step holds; run_case lets go of what is left.
    held: set = dataclasses.field(default_factory=set)


def look_at(game: Game, rest: str) -> None:
    """`look <ref>`: the player turns to the ref, the talk's speaker."""
    game.facing = rest.split()[0]
    aim(game.bridge, game.facing)


def facing(game: Game):
    """What `choose` and `steer` do between looks at the list: take up boxes and turn back to `game.facing` every
    PRESS_WAIT seconds, as Fallout 4 lists a talk's choices only while the player faces the speaker, who may still
    be moving when `look` ran.
    See: docs/fork/fo4_pipeline.md#psych-test-no-choices
    """
    boxes, last = Boxes(game.bridge, game.front, after=STEP_BOX_SECONDS), [time.time()]

    def each():
        """A box taken up; the speaker faced again when due."""
        boxes.poll()
        if game.facing and time.time() - last[0] >= talk.PRESS_WAIT:
            aim(game.bridge, game.facing)
            last[0] = time.time()

    return each


def pick_facing(game: Game, rest: str) -> None:
    """`choose`, between its looks facing()."""
    talk.choose(game.bridge, rest, timed, facing(game))


def talk_to(game: Game, rest: str) -> None:
    """`talk`, its speaker's name kept for steer_facing()."""
    ref, _, name = timed(rest)[1].partition(' ')
    game.names[ref] = name
    talk.talk(game.bridge, rest, timed, game.front)


def steer_facing(game: Game, rest: str) -> None:
    """`steer`, between its looks facing(), opening an ended talk with `talk`."""
    talk.steer(game.bridge, rest, timed, facing(game), lambda ref: talk_to(
        game, ('%d %s %s' % (STEER_TALK_SECONDS, ref, game.names.get(ref, ''))).strip()))


def closed(game: Game, rest: str) -> None:
    """`closed <menu>`: waits for it to close; the speaker is let go."""
    menu(game, rest, False)
    game.facing = ''


def paced_until(game: Game, rest: str) -> None:
    """`until`, at the run's game speed while it waits and 1 after: the game's own work (packages, timers,
    fights) runs faster, while talks and picks stay at 1, where a 4x dialogue menu drops number keys.
    See: docs/fork/fo4_test_layers_plan.md#s7
    """
    boxes = Boxes(game.bridge, game.front)
    if game.speed == 1:
        return until(game.bridge, rest, boxes.poll)
    T.send(game.bridge, 'sgtm %g' % game.speed)
    try:
        return until(game.bridge, rest, boxes.poll)
    finally:
        T.send(game.bridge, 'sgtm 1')


def settle(game: Game, rest: str) -> None:
    """`settle <seconds>`: lets the world's notice boxes come and go that long, taking each up (Boxes) and leaving our
    level-up menu, then waits out one still open (at most BOX_SECONDS more): the DLC notices a load starts would
    cover the next talk. Each `activate` settles 0 s first: an E under a box answers the box, not the object.
    See: docs/fork/fo4_test_layers_plan.md#world-events
    """
    boxes, end = Boxes(game.bridge, game.front, after=STEP_BOX_SECONDS), time.time() + float(rest)
    while time.time() < end + BOX_SECONDS and (boxes.poll() or time.time() < end):
        talk.leave_level_up(game.bridge)
        time.sleep(1)


def wait(game: Game, rest: str) -> None:
    """`wait <seconds>`: lets the game run that long. A notice box pauses it, so a wait over BOX_SECONDS takes each up
    (Boxes); a shorter one leaves a box to the next step.
    See: docs/fork/fo4_story_tests.md#level-up-pause
    """
    boxes, end = Boxes(game.bridge, game.front, after=STEP_BOX_SECONDS), time.time() + float(rest)
    while float(rest) > BOX_SECONDS and time.time() < end - 1:
        boxes.poll()
        time.sleep(1)
    time.sleep(max(0.0, end - time.time()))


def alone(game: Game, rest: str) -> None:
    """`until`, leaving each talk that opens meanwhile (a force greet), at most one Tab every PRESS_WAIT seconds:
    an open talk holds every quest script's poll as a menu held GameMode.
    See: docs/fork/fo4_test_layers_plan.md#unmet-waits
    """
    last = [0.0]

    def leave():
        """One Tab in an open talk, unless the last was under PRESS_WAIT seconds ago."""
        if time.time() - last[0] >= talk.PRESS_WAIT and talk.leave(game.bridge, game.front):
            last[0] = time.time()

    until(game.bridge, rest, leave)


def shot(game: Game, rest: str) -> None:
    """`shot <name> [loading]`: the game window (`loading`: once a loading screen is up) as `<name>.png` in the run's
    evidence, judged by eye: it checks nothing.
    See: docs/fork/fo4_story_tests.md#cases
    """
    name, _, when = rest.partition(' ')
    if not re.fullmatch(r'\w+', name) or when not in ('', 'loading'):
        raise CaseFailed('a picture needs a name of letters, digits and _, got %r' % rest)
    if when:
        T.wait_status(game.bridge, lambda state: 'LoadingMenu' in state['menus'], LOADING_SECONDS)
        time.sleep(FADE_IN_SECONDS)
    if game.picture:
        game.picture(name)


def fps_record(bridge: Bridge, rest: str) -> dict:
    """`fps <label> <seconds> [pan]`: records per-frame Present timings for `<seconds>`, optionally stepping N/E/S/W."""
    parts = rest.split()
    if len(parts) not in (2, 3) or not re.fullmatch(r'\w+', parts[0]) or (len(parts) == 3 and parts[2] != 'pan'):
        raise CaseFailed('fps wants `<label> <seconds> [pan]`, got %r' % rest)
    label, seconds, pan = parts[0], float(parts[1]), len(parts) == 3
    if seconds <= 0:
        raise CaseFailed('fps seconds must be positive, got %r' % rest)
    started = bridge.request('fps', text='start ' + label)
    if not started.get('hooked', True):
        raise CaseFailed('F3NVTest Present hook is not active (no frames can be recorded)')
    if pan:
        for yaw in (0, 90, 180, 270):
            T.send(bridge, 'player.setangle z %d' % yaw)
            time.sleep(seconds / 4.0)
    else:
        time.sleep(seconds)
    stats = bridge.request('fps', text='stop')
    frames = int(stats.get('frames', 0))
    if frames <= 0:
        raise CaseFailed('fps %s recorded 0 frames' % label)
    print('    fps %s: avg %.1f | 1%% low %.1f | med %.1f ms | p99 %.1f ms | >33ms %d | >50ms %d | >100ms %d (N=%d)'
          ' | work %.1f ms | card %.1f ms | vram %d of %d MB | ram %d MB' % (
              label, stats.get('avg_fps', 0.0), stats.get('low_1pct_fps', 0.0), stats.get('median_ms', 0.0),
              stats.get('p99_ms', 0.0), int(stats.get('over_33ms', 0)), int(stats.get('over_50ms', 0)),
              int(stats.get('over_100ms', 0)), frames, stats.get('work_avg_ms', 0.0), stats.get('gpu_avg_ms', 0.0),
              int(stats.get('vram_mb', 0)), int(stats.get('vram_budget_mb', 0)), int(stats.get('ram_mb', 0))), flush=True)
    return stats


def run_step(game: Game, verb: str, rest: str) -> None:
    """Runs one step, its source records (`{Plugin.esm:id}`) filled in; raises CaseFailed when it does not hold."""
    if verb in case_menus.VERBS:
        for inner_verb, inner_rest in case_menus.fallout4(verb, rest):
            run_step(game, inner_verb, inner_rest)
        return
    bridge, front = game.bridge, game.front
    rest = rest if verb in WRAPPERS else game.refs.fill(rest)
    step_boxes = Boxes(bridge, front, after=STEP_BOX_SECONDS)
    steps = {'run': lambda: console(game, rest), 'detection': lambda: switch(bridge, 'tdetect', rest),
             'wait': lambda: wait(game, rest), 'settle': lambda: settle(game, rest),
             'until': lambda: paced_until(game, rest), 'alone': lambda: alone(game, rest),
             'expect': lambda: expect(bridge, rest), 'staggers': lambda: staggers(bridge, rest),
             'trespass': lambda: trespass(bridge, rest), 'replies': lambda: replies(bridge, rest),
             'gunfire': lambda: gunfire(game.trace, rest), 'talking': lambda: talking(bridge, rest, game.trace),
             'box': lambda: box(bridge, rest),
             'unless': lambda: unless(game, rest, run_step),
             'hear': lambda: hear(game.trace, rest, 'Begin', Boxes(bridge, front).poll),
             'heard': lambda: hear(game.trace, rest, 'End', Boxes(bridge, front).poll),
             'ready': lambda: ready(bridge, rest),
             'answer': lambda: answer(bridge, rest, front), 'close': lambda: on_menu(bridge, 'close', rest),
             'call': lambda: on_menu(bridge, 'call', rest), 'invoke': lambda: on_menu(bridge, 'invoke', rest),
             'price': lambda: price(bridge, rest), 'offer': lambda: offer(bridge, rest),
             'menu': lambda: menu(game, rest), 'closed': lambda: closed(game, rest),
             'choose': lambda: pick_facing(game, rest), 'steer': lambda: steer_facing(game, rest),
             'talk': lambda: talk_to(game, rest),
             'bye': lambda: talk.bye(bridge, rest, front),
             'press': lambda: press(bridge, rest, front), 'shot': lambda: shot(game, rest),
             'down': lambda: hold(front, rest, True, game.held), 'up': lambda: hold(front, rest, False, game.held),
             'fps': lambda: fps_record(bridge, rest),
             'activate': lambda: settle(game, '0') or activate(bridge, rest, front),
             'look': lambda: look_at(game, rest),
             'turn': lambda: turn(bridge, rest),
             'walk': lambda: walk(bridge, rest, front, step_boxes.poll),
             'shoot': lambda: shoot(bridge, rest, front, game.trace.hits_on, step_boxes.poll),
             'swing': lambda: swing(bridge, rest, front, game.trace.hits_on, step_boxes.poll),
             'errors': lambda: sweep.errors(game, rest), 'logged': lambda: sweep.logged(game, rest), 'check': lambda: sweep.check(game, rest, run_step),
             'unmet': lambda: sweep.check(game, rest, run_step, True),
             'load': lambda: sweep.load(game, rest, ready), 'report': lambda: sweep.report(game)}
    if verb not in steps:
        raise CaseFailed('unknown step %r' % verb)
    steps[verb]()


# ---------------------------------------------------------------------------
#  Runs
# ---------------------------------------------------------------------------

def run_case(game: Game, case: Case) -> str:
    """'' when every step of `case` holds, else the failing step and why (a game that stopped answering too)."""
    try:
        for number, verb, rest in case.steps:
            try:
                run_step(game, verb, rest)
            except (CaseFailed, BridgeError) as err:
                return 'line %d `%s %s`: %s' % (number, verb, rest, err)
            print('    . %s %s' % (verb, rest), flush=True)
        return ''
    finally:
        for name in list(game.held):
            hold(game.front, name, False, game.held)


def start(run: 'Run', bridge: Bridge, load: str) -> None:
    """Waits for the main menu, then loads sandbox save `load` when given: queued as the Load menu does (the
    console's `load` hung the game).
    See: docs/fork/fo4_test_layers_plan.md#s3
    """
    T.wait_status(bridge, T.at_main_menu, 240)
    T.focus(run.inst)
    if not load:
        return
    run.saves.check(load)
    print('    load -> %s' % bridge.request('load', text=load), flush=True)
    ready(bridge, '')


def snapshot(game: Game, case: Case) -> None:
    """Prints the game's state where `case` failed: the bridge status, each quest its steps name (stages and
    objectives, `sqs` and `sqo`), and the last lines the trace heard.
    See: docs/fork/fo4_test_layers_plan.md#s4
    """
    print('    snapshot:', flush=True)
    quests = dict.fromkeys(q for _, _, rest in case.steps for q in QUEST.findall(rest))
    try:
        print('      status %s' % game.bridge.status())
        for quest in quests:
            for line in ('sqs %s' % quest, 'sqo %s' % quest):
                print('      %s ->\n        %s' % (line, T.send(game.bridge, line).strip().replace('\n', '\n        ')))
    except BridgeError as err:
        print('      the game did not answer: %s' % err)
    for name, info, phase in game.trace.heard[-SNAPSHOT_LINES:]:
        print('      line %s %s %s' % (name, info, phase))


def checkpoint(case: str, values: dict) -> str:
    """The save a passing case leaves: its name and the run's --set values."""
    return '_'.join(['f3nvtest', case, *(values[k] for k in sorted(values))])


def start_save(cases: list, first: str, values: dict) -> str:
    """The checkpoint a run from case `first` loads: the one before it, or none."""
    names = [c.name for c in cases]
    return checkpoint(names[names.index(first) - 1], values) if first and names.index(first) else ''


@dataclasses.dataclass
class Run:
    """One run's settings, its saves and evidence, and the checkpoints it has made."""

    inst: T.Instance
    saves: object
    evidence: object
    #: The sandbox save the first game starts from, '' for none.
    load: str = ''
    #: The --set values each passing case's checkpoint is named by; None makes none.
    checkpoints: 'dict | None' = None
    keep_going: bool = False
    speed: float = 1.0
    #: When (time.time()) no further case starts.
    deadline: float = math.inf
    saved: list = dataclasses.field(default_factory=list)
    #: A case has failed: the rest go on from an older save that lacks its effects, so they make no checkpoints.
    strayed: bool = False
    #: Carried sweep state across relaunches, so `one_round` can flush unreported `check` failures.
    sweep: object = None

    @property
    def resume(self) -> str:
        """The save a game starts from now: the last checkpoint, else the start save."""
        return self.saved[-1] if self.saved else self.load


def stands_alone(case: Case) -> bool:
    """Whether `case` loads its own save, goes to a cell first, or only reports."""
    _, verb, rest = case.steps[0] if case.steps else (0, 'report', '')
    return verb in ('load', 'report') or (verb == 'run' and rest.lower().startswith('coc '))


def kind(failure: str) -> str:
    """What like failures share: the main menu, else their text, numbers masked."""
    if failure.endswith(AT_MENU):
        return AT_MENU
    return re.sub(r'\b[0-9A-Fa-f]*[0-9][0-9A-Fa-f.]*\b', '#', failure)


def stop_reason(run: Run, results: list, cases: list) -> str:
    """Why the rest of `cases` is not worth a relaunch after `results`, '' when it is: the time is up, or the last
    STOP_AFTER failed alike or each depended on the one before.
    See: docs/fork/fo4_story_tests.md#relaunch
    """
    if time.time() > run.deadline:
        return 'the run is out of time'
    last = [(cases[i], results[i][1]) for i in range(len(results))][-STOP_AFTER:]
    if len(last) < STOP_AFTER or not all(failure for _case, failure in last):
        return ''
    if len({kind(failure) for _case, failure in last}) == 1:
        return 'the last %d cases failed alike' % STOP_AFTER
    if not any(stands_alone(case) for case, _failure in last):
        return 'the last %d cases failed and each goes on from the one before' % STOP_AFTER
    return ''


def run_all(run: Run, cases: list) -> list:
    """Runs `cases`; a failure ends the run, or with `keep_going` relaunches the game for the rest from run.resume,
    keeping the sweep's failed checks. A case with no save to start from that cannot stand alone is not run, nor
    is the rest once stop_reason() gives one; [(case, failure or '')].
    See: docs/fork/fo4_story_tests.md#relaunch
    """
    results, carried = [], None
    while True:
        done, carried = run_game(run, cases[len(results):], run.resume, carried)
        run.sweep = carried
        results += done
        if not run.keep_going:
            return results
        why = stop_reason(run, results, cases)
        while len(results) < len(cases) and (why or not (run.resume or stands_alone(cases[len(results)]))):
            results.append((cases[len(results)].name, NOT_RUN + (why or 'no save to start it from')))
        if len(results) >= len(cases):
            return results
        print('    relaunching the game for the %d case(s) left' % (len(cases) - len(results)), flush=True)
        T.stop(run.inst)
        T.launch(run.inst)


def flush_telemetry(bridge) -> None:
    """Asks F3NVTest to flush Papyrus/VM telemetry to disk before shutdown; ignores older DLLs or errors."""
    try:
        bridge.request('telemetry')
    except BridgeError:
        return


def run_game(run: Run, cases: list, load: str, carried) -> tuple:
    """Runs `cases` in the game just launched, from save `load`, up to the first failure or the run's deadline, the
    sweep state `carried` from an earlier game going on; a game that never answers or stops answering fails its
    case. ([(case, failure or '')], the sweep state)."""
    trace = Trace(run.inst.my_games / 'Logs' / 'Script' / 'Papyrus.0.log')
    results, game = [], None
    run.evidence.started()
    try:
        with T.connect(run.inst, 240) as bridge:
            game = Game(bridge, trace, lambda: T.focus(run.inst), Refs(bridge, run.inst.data), run.speed, run.saves,
                        picture=run.evidence.picture)
            if carried:
                game.sweep = sweep.resume(carried, trace)
            start(run, bridge, load)
            trace.read()
            for case in cases:
                if time.time() > run.deadline or not play(run, game, case, results):
                    break
            flush_telemetry(bridge)
    except (BridgeError, CaseFailed) as err:
        if len(results) < len(cases):
            lost(run, game, cases[len(results)], 'the game: %s' % err, results)
    finally:
        run.evidence.ended()
    return results, getattr(game, 'sweep', None) or carried


def lost(run: Run, game, case: Case, why: str, results: list) -> None:
    """Records `case` as failed because the game did not start, load or answer."""
    results.append((case.name, why + (AT_MENU if at_menu(game) else '')))
    run.strayed = True
    print('FAIL  %s\n      %s' % results[-1], flush=True)
    run.evidence.failure(game.bridge if game else None, case.name, why)


def at_menu(game) -> bool:
    """Whether the game answers and stands at the main menu."""
    try:
        return bool(game) and 'MainMenu' in game.bridge.status()['menus']
    except BridgeError:
        return False


def play(run: Run, game: Game, case: Case, results: list) -> bool:
    """Runs `case` and records it in `results`: a pass leaves its checkpoint unless an earlier case failed
    (run.strayed), a failure its snapshot and evidence. Whether it passed.
    See: docs/fork/fo4_story_tests.md#checkpoints"""
    began = time.time()
    failure = run_case(game, case)
    failure += AT_MENU if failure and at_menu(game) else ''
    toggles_back(game, case)
    results.append((case.name, failure))
    print('%s  %s  (%.0f s)%s' % ('FAIL' if failure else 'ok  ', case.name, time.time() - began,
                                  '\n      ' + failure if failure else ''), flush=True)
    if failure:
        run.strayed = True
        snapshot(game, case)
        run.evidence.failure(game.bridge, case.name, failure)
    elif run.checkpoints is not None and not run.strayed:
        name = checkpoint(case.name, run.checkpoints)
        run.saved += [name] if run.saves.write(game.bridge, name) else []
    return not failure


def parse_args(argv=None):
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('cases', type=Path, nargs='+', help='case files, or folders of *.f4test run by name, in turn')
    ap.add_argument('--set', action='append', default=[], metavar='NAME=VALUE', help='fills ${NAME}')
    ap.add_argument('--from', dest='first', help='start at this case, from the checkpoint before it')
    ap.add_argument('--to', dest='last', help='stop after this case')
    ap.add_argument('--checkpoints', action='store_true', help='save after each passing case')
    ap.add_argument('--keep', action='store_true', help='leave the game running afterwards')
    ap.add_argument('--keep-on-fail', action='store_true', help='leave the game running when a case fails')
    ap.add_argument('--keep-going', action='store_true', help='after a failing case, relaunch and run the rest')
    ap.add_argument('--repeat', type=int, default=1, help='rounds, each in a fresh game; pass only if all pass')
    ap.add_argument('--speed', type=float, default=1.0, help='game speed (sgtm) while an `until` waits')
    ap.add_argument('--minutes', type=float, default=0, help='start no further case after this long (0: no limit)')
    ap.add_argument('--slot', type=int, default=1)
    ap.add_argument('--visible', action='store_true', help='run on the desktop, in front (a dedicated machine)')
    ap.add_argument('--size', type=T.parse_size, metavar='WxH',
                    help='window resolution, e.g. 1920x1080 (default 640x360)')
    ap.add_argument('--uncap', action='store_true', help='disable VSync (iPresentInterval=0) for FPS benchmarks')
    return ap.parse_args(argv)


def one_round(args, inst: T.Instance, picked: list, load: str, values: dict) -> bool:
    """One fresh game running `picked`, stopped afterwards unless kept, its evidence written; whether every case
    passed."""
    run = Run(inst, fo4_checkpoints.Saves(inst), fo4_evidence.Evidence(inst), load=load,
              checkpoints=values if args.checkpoints else None, keep_going=args.keep_going, speed=args.speed,
              deadline=time.time() + args.minutes * 60 if args.minutes else math.inf)
    if load:
        run.saves.check(load)
    T.stop(inst)
    T.launch(inst)
    results = []
    try:
        results = run_all(run, picked)
        unreported = sweep.flush_report(run.sweep)
        if unreported:
            results.append(('unreported_checks', unreported))
            print('FAIL  unreported_checks\n      %s' % unreported, flush=True)
    finally:
        failed = len(results) < len(picked) or any(failure for _, failure in results)
        if not (args.keep or args.keep_on_fail and failed):
            T.stop(inst)
        run.evidence.results(results, run.saved, sweep.summary(run.sweep))
    print('%d of %d case(s) passed' % (sum(not failure for _, failure in results), len(results)), flush=True)
    return not failed


def main(argv=None) -> int:
    """Runs the chosen cases --repeat times, each in a fresh game, stopping at a failing round; 0 when all pass.
    See: docs/fork/fo4_test_layers_plan.md#s5
    """
    args = parse_args(argv)
    values = dict(item.split('=', 1) for item in args.set)
    cases = parse(case_text(args.cases), values)
    if not cases:
        raise SystemExit('no cases in %s' % ', '.join(map(str, args.cases)))
    picked = chosen(cases, args.first, args.last)
    load = start_save(cases, args.first, values)
    inst = T.Instance(args.slot, visible=args.visible, size=args.size, uncap=args.uncap)
    hidden_launch.keep_awake()
    for done in range(args.repeat):
        if args.repeat > 1:
            print('round %d of %d' % (done + 1, args.repeat), flush=True)
        try:
            if not one_round(args, inst, picked, load, values):
                return 1
        except CaseFailed as err:
            raise SystemExit(str(err)) from err
    return 0


if __name__ == '__main__':
    sys.exit(main())
