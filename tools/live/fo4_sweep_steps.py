"""Story-case steps for the layer 1 stage sweep: Papyrus errors per window, soft checks, a load mid-run, the verdict.

    errors [seconds] [script prefix ...]   # fail on errors converted scripts raised since the last errors or load
    check <step> [| note]                  # run any step; a failure is printed and kept, the case goes on
    unmet <step> [| note]                  # check a wait on a setter the sweep cannot satisfy: kept apart, not failed
    load <sandbox save> [seconds]          # load a save mid-run, as the Load menu does
    report                                 # fail listing every check that failed since the last report, or if none ran

The error window reads the run's `Papyrus.0.log` forward from where the
case runner's trace stood, and groups each error by cause, script and
function with the preflight's play-test reader (`log_triage.classify`).
An error is charged to the first frame of its stack in a converted script,
so a native call failing inside one of ours still counts; errors whose
stack holds none of ours (vanilla and DLC scripts) are ignored, and one
whose stack is empty always counts.

See: docs/fork/fo4_test_layers_plan.md#l1
"""
import dataclasses
import functools
import re
import shlex
import time
from collections import Counter
from pathlib import Path

from tools.live import fo4_test_instance as T
from tools.live.fo4_story_moves import CaseFailed
from tools.live.fo4_story_talk import leave_level_up
from tools.live.game_bridge import BridgeError
from tools.validate.fo4_mod_audit import attached_vmad, ba2_scripts
from tools.validate.preflight.log_triage import classify, strip_stamp

#: Script name prefixes of the converted scripts: both games' generated ones, the shared helpers and the polyfill.
CONVERTED = ('FALLOUTNV_', 'FALLOUT3_', 'F3NV_', 'TES4Polyfill', 'TES4_')
#: A cause `errors` leaves out: a record filling a property its script lost, as a mod's copy of the script may.
STALE = 'stale|'
#: Shorthand `@extender` expansion in `errors`: extender, hardcore and polyfill scripts.
EXTENDER_SCRIPTS = ('F3NV_Extender', 'F3NV_Hardcore', 'TES4Polyfill')
#: Token prefix expanding to every `.pex` packed in a plugin's Main BA2 plus every script attached in its VMADs.
PLUGIN_TOKEN = '@plugin:'
#: Seconds `errors` waits by default for the log to catch up before it reads.
SETTLE_SECONDS = 1.0
#: Seconds a `load` has to finish; at the main menu New Vegas first takes 130 s to load its data.
LOAD_START_SECONDS = 300
#: Seconds before a `load` the game has not taken is queued again (a script's autosave can drop the queued load).
LOAD_REQUEUE_SECONDS = 30
#: Seconds after a load whose errors are the save's background (start-up, other quests' timers), not the case's.
LOAD_SETTLE_SECONDS = 6.0
#: What separates a `check` step from its note.
NOTE = ' | '
#: Steps whose failure, after their own full wait, breaks the talk their note names.
GATES = ('talk', 'choose', 'steer')
#: Steps of a broken talk that are skipped; `heard` still looks briefly, and `bye` always runs.
SKIPPED = ('look', 'talk', 'choose', 'steer')
#: Seconds a broken talk's `heard` looks for a wanted line already said on its own (a greeting line).
BROKEN_HEAR_SECONDS = 5
#: A stack frame: `[owner].Script.Function()` or `<unknown self>.Script.Function()`, giving the script.
FRAME = re.compile(r'(?:\]|<unknown self>)\.(\w+)\.\w+\(\)')
#: A GameMode timer's last tick after the player left its cell, harmless: the error, then its stack's two frames.
LATE_TICK = re.compile(r'error: Unable to call IsAttached - no native object bound.*\n'
                       r'stack:\n\t\[<nullptr form> .*\.Cell\.IsAttached\(\).*\n\t.*\.SafeGameModeGate\(\)', re.I)


# ---------------------------------------------------------------------------
#  The error window
# ---------------------------------------------------------------------------

def converted(script: str, prefixes: tuple) -> bool:
    """Whether `script` starts with one of `prefixes` (any case)."""
    return script.lower().startswith(tuple(p.lower() for p in prefixes))


def ours_first(lines: list, prefixes: tuple) -> list:
    """`lines` with each stack's frames reordered so its first frame in a `prefixes` script comes first."""
    out, frames = [], []
    for line in lines + ['']:
        if line.startswith('\t'):
            frames.append(line)
            continue
        found = [f for f in frames if (m := FRAME.search(f)) and converted(m.group(1), prefixes)]
        out += found[:1] + [f for f in frames if f not in found[:1]] + [line]
        frames = []
    return out[:-1]


class ErrorWindow:
    """The Papyrus log, read forward from `offset`: each look sees only what was written since the last."""

    def __init__(self, path: Path, offset: int):
        """Starts at byte `offset` of log `path`."""
        self.path, self.offset = Path(path), offset

    def lines(self) -> list:
        """The whole lines written since the last look, their timestamps stripped; a shorter log starts over."""
        if not self.path.is_file():
            return []
        if self.path.stat().st_size < self.offset:
            self.offset = 0
        with open(self.path, 'rb') as f:
            f.seek(self.offset)
            chunk = f.read()
        complete = chunk.rfind(b'\n') + 1
        self.offset += complete
        return [strip_stamp(line) for line in chunk[:complete].decode('utf-8', 'replace').splitlines()]

    def causes(self, prefixes: tuple) -> Counter:
        """{cause: count} of the errors `prefixes` scripts raised since the last look, and of those that name no
        script (an empty stack), LATE_TICKs left out.
        See: docs/fork/fo4_test_layers_plan.md#late-ticks
        """
        lines = LATE_TICK.sub('', '\n'.join(self.lines())).split('\n')
        return Counter(key for key, script, _detail in classify(ours_first(lines, prefixes))
                       if not script or converted(script, prefixes))


@dataclasses.dataclass
class Sweep:
    """One run's sweep state: its error window, the causes the last load's save raised on its own (background), the
    checks run and those that failed (note, step, why)."""

    errors: ErrorWindow
    failed: list = dataclasses.field(default_factory=list)
    #: `unmet` steps that did not hold (note, step, why): waits on a need the sweep never meets, reported apart.
    unmet: list = dataclasses.field(default_factory=list)
    checked: int = 0
    #: Cumulative counts across the whole run, kept after `report` resets per-window counts.
    total_checked: int = 0
    total_failed: int = 0
    total_unmet: int = 0
    background: frozenset = frozenset()
    #: Notes whose talk broke at a gate step (GATES): the rest of that talk is cut short.
    broken: set = dataclasses.field(default_factory=set)


def resume(state: Sweep, trace) -> Sweep:
    """`state` in a relaunched game: failed checks kept, a fresh error window."""
    state.errors = ErrorWindow(trace.path, trace.offset)
    return state


def sweep_of(game) -> Sweep:
    """The run's sweep state, kept on `game`; its window starts where the trace stands."""
    if getattr(game, 'sweep', None) is None:
        game.sweep = Sweep(ErrorWindow(game.trace.path, game.trace.offset))
    return game.sweep


# ---------------------------------------------------------------------------
#  Steps
# ---------------------------------------------------------------------------

@functools.cache
def plugin_scripts(data: Path, plugin_name: str) -> tuple:
    """Sorted script names belonging to `plugin_name` in `data`: its Main BA2 `.pex` stems plus VMAD script names."""
    plugin = Path(data) / plugin_name
    scripts = set(ba2_scripts(Path(data), plugin.stem))
    if plugin.is_file():
        scripts |= {script.lower() for _sig, _edid, script, _objs, _vals in attached_vmad(plugin)}
    return tuple(sorted(scripts))


def expand_prefixes(game, words: list) -> tuple:
    """Expand `@plugin:<Plugin.esp>` and `@extender` tokens in `errors` words into Papyrus script prefixes."""
    if not words:
        return CONVERTED
    out = []
    data = getattr(getattr(game, 'refs', None), 'data', None)
    for word in words:
        if word.lower() == '@extender':
            out.extend(EXTENDER_SCRIPTS)
        elif word.lower().startswith(PLUGIN_TOKEN):
            name = word[len(PLUGIN_TOKEN):].strip()
            if not data:
                raise CaseFailed(f'cannot resolve {word}: game has no Data folder')
            names = plugin_scripts(Path(data), name)
            if not names:
                raise CaseFailed(f'no scripts found for {name} in {data}')
            out.extend(names)
        else:
            out.append(word)
    return tuple(out)


def errors(game, rest: str) -> None:
    """Fails listing, by cause, the errors converted scripts raised since the last `errors` or `load`, read after
    `[seconds]` (default SETTLE_SECONDS); further words are script prefixes (`@plugin:<Mod.esp>`, `@extender`, or
    prefix names) replacing CONVERTED. STALE causes are no errors."""
    words = shlex.split(rest)
    settle = float(words.pop(0)) if words and words[0].replace('.', '', 1).isdigit() else SETTLE_SECONDS
    prefixes = expand_prefixes(game, words)
    time.sleep(settle)
    state = sweep_of(game)
    found = {key: n for key, n in state.errors.causes(prefixes).items()
             if key not in state.background and not key.startswith(STALE)}
    if found:
        raise CaseFailed('%d Papyrus error(s): %s' % (sum(found.values()),
                                                     '; '.join('%dx %s' % (n, key) for key, n in found.items())))


def logged(game, rest: str) -> None:
    """Waits `[seconds]` (default 5) for a line of this game's Papyrus log that holds the text after them, whatever
    its case: Papyrus keeps one spelling of a text for all its uses.
    See: docs/fork/fo4_story_tests.md#logged
    """
    seconds, _, text = rest.partition(' ')
    if not seconds.replace('.', '', 1).isdigit():
        seconds, text = '5', rest
    deadline, path = time.time() + float(seconds), Path(game.trace.path)
    while text.lower() not in (path.read_text('utf-8', 'replace').lower() if path.is_file() else ''):
        if time.time() > deadline:
            raise CaseFailed('the script log has no line with: %s' % text)
        time.sleep(0.5)


def check(game, rest: str, run_step, unmet: bool = False) -> None:
    """Runs step `<verb> <rest> [| note]` with `run_step`; a failure is printed and kept for `report` (apart, with
    `unmet`), not raised. Once a gate step (GATES) of a note failed, that note's SKIPPED steps are skipped and its
    `heard` looks only BROKEN_HEAR_SECONDS.
    See: docs/fork/fo4_test_layers_plan.md#fail-fast
    """
    step, _, note = (part.strip() for part in rest.partition(NOTE))
    verb, _, inner = step.partition(' ')
    state = sweep_of(game)
    broken = bool(note) and note in state.broken
    if broken and verb in SKIPPED:
        print('    skipped (the talk broke): %s' % step, flush=True)
        return
    if broken and verb == 'heard':
        inner = re.sub(r'^\d+(\.\d+)?\s', '', inner.strip())
        inner = '%d %s' % (BROKEN_HEAR_SECONDS, inner)
    state.checked += 1
    state.total_checked += 1
    try:
        run_step(game, verb, inner.strip())
    except CaseFailed as err:
        (state.unmet if unmet else state.failed).append((note, step, str(err)))
        if unmet:
            state.total_unmet += 1
        else:
            state.total_failed += 1
        state.broken |= {note} if note and verb in GATES else set()
        print('    %s %s: %s' % ('UNMET' if unmet else 'CHECK FAILED', note or step, err), flush=True)


def load(game, rest: str, ready) -> None:
    """Loads sandbox save `<save> [seconds]` mid-run as the Load menu does, waits until the save has loaded (the
    test DLL's `loads` count rises: a load in the same cell can show no loading menu between polls) and play
    resumes (`ready`, up to seconds), then keeps the causes of LOAD_SETTLE_SECONDS more as the background, which
    `errors` leaves out, and starts the error window afresh. Our level-up menu, which a save with points to spend
    opens by then, is left: it pauses the game.
    See: docs/fork/fo4_test_layers_plan.md#s3
    """
    save, _, seconds = rest.partition(' ')
    if getattr(game, 'saves', None):
        game.saves.check(save)
    try:
        queue_load(game.bridge, save)
        ready(game.bridge, seconds.strip())
    except BridgeError as err:
        raise CaseFailed('load %s: %s' % (save, err)) from err
    end = time.time() + LOAD_SETTLE_SECONDS
    while time.time() < end:
        leave_level_up(game.bridge)
        time.sleep(1)
    state = sweep_of(game)
    state.background = frozenset(state.errors.causes(CONVERTED))


def queue_load(bridge, save: str) -> None:
    """Queues `save` until the test DLL's `loads` count rises, again every LOAD_REQUEUE_SECONDS the game has not
    taken it, for up to LOAD_START_SECONDS; raises BridgeError E_TIMEOUT after that.
    See: docs/fork/fo4_test_layers_plan.md#s3
    """
    before = bridge.status().get('loads', 0)
    deadline = time.time() + LOAD_START_SECONDS
    while True:
        print('    load -> %s' % bridge.request('load', text=save), flush=True)
        wait = min(LOAD_REQUEUE_SECONDS, max(deadline - time.time(), 0))
        try:
            T.wait_status(bridge, lambda s: s.get('loads', 0) > before, wait)
            return
        except BridgeError as err:
            if err.code != 'E_TIMEOUT' or time.time() >= deadline:
                raise


def summary(state: 'Sweep | None') -> 'dict | None':
    """Cumulative check counts for `results.json`, or None when no checks ran."""
    if not state or not state.total_checked:
        return None
    return {'checked': state.total_checked, 'failed': state.total_failed, 'unmet': state.total_unmet}


def flush_report(state: 'Sweep | None') -> str:
    """Flushes any checks still unreported at run end; failure text when any failed, else ''."""
    if not state or not (state.failed or state.unmet):
        return ''
    failed, unmet, checked = state.failed, state.unmet, state.checked
    state.failed, state.unmet, state.checked = [], [], 0
    if unmet:
        print('    %d waits unmet, each on a need the sweep never meets:\n%s' % (len(unmet), '\n'.join(
            '      %s: `%s`: %s' % entry for entry in unmet)), flush=True)
    if not failed:
        return ''
    return '%d of %d checks failed:\n%s' % (len(failed), checked, '\n'.join(
        '      %s: `%s`: %s' % entry for entry in failed))


def report(game) -> None:
    """Lists the `unmet` waits that did not hold, then fails listing every `check` that failed since the last report
    (note, step, why), or when none ran at all; the next report starts over."""
    state = sweep_of(game)
    checked = state.checked
    failure = flush_report(state)
    state.checked = 0
    if failure:
        raise CaseFailed(failure)
    if not checked:
        raise CaseFailed('no check ran before this report, so nothing was tested')
    print('    all %d checks passed' % checked, flush=True)
