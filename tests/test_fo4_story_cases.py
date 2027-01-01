"""Story case files, the trace reader and the menu steps, without a game."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.live import fo4_story_cases as C
from tools.live import hidden_launch
from tools.live.game_bridge import BridgeError

CASES = """
# a comment
case one
run coc ${CELL}   # trailing comment
hear 30 Dad 1F387 | #205 Dad   # another
end
case two
expect GetStage FNV_CG00 >= 5
end
"""


def test_parse_reads_cases_steps_and_values():
    """Cases keep order; ${NAME} is filled; a comment goes, an issue number stays."""
    cases = C.parse(CASES, {'CELL': 'QASmoke'})
    assert [c.name for c in cases] == ['one', 'two']
    assert [s[1:] for s in cases[0].steps] == [('run', 'coc QASmoke'), ('hear', '30 Dad 1F387 | #205 Dad')]


def test_chosen_slices_from_and_to():
    """--from and --to pick a run of cases; an unknown name stops."""
    cases = C.parse(CASES, {'CELL': 'x'})
    assert [c.name for c in C.chosen(cases, 'two', None)] == ['two']
    with pytest.raises(SystemExit):
        C.chosen(cases, 'three', None)


def test_unless_runs_its_step_only_while_the_condition_fails(monkeypatch):
    """`unless GetStageDone ... | check talk ...` runs the check step, not after the stage is done."""
    ran, answers = [], iter([0.0, 1.0])
    monkeypatch.setattr(C, 'query', lambda bridge, text: next(answers))
    game = C.Game(None, None, None, SimpleNamespace(fill=lambda text: text))
    rest = 'GetStageDone FNV_Q 10 == 1 | check talk 30 00051 | FNV_Q stage 10'
    for _ in range(2):
        C.unless(game, rest, lambda g, verb, more: ran.append((verb, more)))
    assert ran == [('check', 'talk 30 00051 | FNV_Q stage 10')]


@pytest.mark.parametrize('written', [True, False])
def test_a_save_the_game_did_not_write_fails_the_case(written, monkeypatch):
    """`run save X` takes up an open box, then waits for the file; an old X left in place would be loaded next."""
    asked = []
    monkeypatch.setattr(C, 'settle', lambda game, rest: asked.append('settled'))
    saves = SimpleNamespace(write=lambda bridge, name: asked.append(name) or written)
    game = C.Game(None, None, None, SimpleNamespace(fill=lambda text: text), saves=saves)
    if written:
        C.run_step(game, 'run', 'save f3nvtest_x')
    else:
        with pytest.raises(C.CaseFailed):
            C.run_step(game, 'run', 'save f3nvtest_x')
    assert asked == ['settled', 'f3nvtest_x']


def test_a_missing_record_in_a_checked_step_fails_only_that_check(monkeypatch):
    """`unless ... | check run player.moveto {X}` with X absent from the build: the check fails, the case goes on."""
    def fill(text):
        """Fails on any source record, as a region build missing it does."""
        if '{' in text:
            raise C.CaseFailed('no form FalloutNV.esm 166134')
        return text

    state = C.sweep.Sweep(None)
    monkeypatch.setattr(C, 'query', lambda bridge, text: 0.0)
    monkeypatch.setattr(C.sweep, 'sweep_of', lambda game: state)
    game = C.Game(None, None, None, SimpleNamespace(fill=fill))
    C.run_step(game, 'unless', 'GetStageDone FNV_Q 100 == 1 | check run player.moveto {FalloutNV.esm:00166134} | note')
    assert len(state.failed) == 1


def test_a_talk_that_breaks_at_a_gate_is_cut_short_alone(monkeypatch):
    """A `choose` that fails after its wait: that talk's next choose is skipped, its heard looks 5 s, its bye runs;
    another talk's steps run in full."""
    ran, state = [], C.sweep.Sweep(None)

    def run_step(game, verb, rest):
        """Fails every choose; records the rest."""
        ran.append((verb, rest))
        if verb == 'choose':
            raise C.CaseFailed('no option')

    monkeypatch.setattr(C.sweep, 'sweep_of', lambda game: state)
    for line in ('choose 20 A | Q: talk 1 with Sunny', 'choose 20 B | Q: talk 1 with Sunny',
                 'heard 60 Sunny 0001 | Q: talk 1 with Sunny', 'bye | Q: talk 1 with Sunny',
                 'heard 60 Trudy 0002 | Q: talk 2 with Trudy'):
        C.sweep.check(None, line, run_step)
    assert ran == [('choose', '20 A'), ('heard', '5 Sunny 0001'), ('bye', ''), ('heard', '60 Trudy 0002')]


@pytest.mark.parametrize('speed, sent', [(1.0, []), (4.0, ['sgtm 4', 'sgtm 1'])])
def test_an_until_waits_at_the_run_speed_and_restores_it(monkeypatch, speed, sent):
    """--speed 4: sgtm 4 for the wait, sgtm 1 after, even when the wait fails; 1: no sgtm at all."""
    lines = []
    monkeypatch.setattr(C.T, 'send', lambda bridge, line: lines.append(line) or '')

    def fails(bridge, rest, each):
        """The wait times out."""
        raise C.CaseFailed('still 0')

    monkeypatch.setattr(C, 'until', fails)
    with pytest.raises(C.CaseFailed):
        C.paced_until(C.Game(None, None, None, None, speed), '60 GetStageDone FNV_Q 30 == 1')
    assert lines == sent


@pytest.mark.parametrize('up, polls', [(0, 3), (5, 8), (1000, 3 + C.BOX_GRACE)])
def test_an_until_does_not_count_the_time_a_box_was_up(monkeypatch, up, polls):
    """A 3 s wait polls 3 times, 5 more for a box up 5 s, and gives up BOX_GRACE s after its end on one never closed."""
    now, looks = [100.0], []
    monkeypatch.setattr(C.time, 'time', lambda: now[0])
    monkeypatch.setattr(C.time, 'sleep', lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(C, 'query', lambda bridge, text: 0.0)
    with pytest.raises(C.CaseFailed):
        C.until(None, '3 GetStageDone FNV_Q 20 == 1', lambda: looks.append(1) or len(looks) <= up)
    assert len(looks) == polls


@pytest.mark.parametrize('seconds, polls', [('10', 0), ('30', 29)])
def test_a_long_wait_takes_up_notice_boxes(monkeypatch, seconds, polls):
    """Over 10 s it polls each second for a box that would pause the game; else the box is the next step's."""
    now, looks = [100.0], []
    monkeypatch.setattr(C.time, 'time', lambda: now[0])
    monkeypatch.setattr(C.time, 'sleep', lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(C.Boxes, 'poll', lambda self: looks.append(1))
    C.wait(SimpleNamespace(bridge=None, front=None), seconds)
    assert (len(looks), now[0]) == (polls, 100.0 + float(seconds))


@pytest.mark.parametrize('printed, value', [('GetStage >> 30.00', 30.0), ('Lucas Simms is in combat', 1.0),
                                            ('Lucas Simms is not in combat', 0.0)])
def test_a_query_reads_a_value_or_the_combat_sentence(monkeypatch, printed, value):
    """`>> value`, or IsInCombat's sentence, as a number."""
    monkeypatch.setattr(C.T, 'send', lambda bridge, line: printed)
    assert C.query(None, 'x') == value


def test_a_query_with_neither_fails(monkeypatch):
    """Any other sentence is a case failure."""
    monkeypatch.setattr(C.T, 'send', lambda bridge, line: 'Unknown function')
    with pytest.raises(C.CaseFailed):
        C.query(None, 'x')


def test_a_query_printing_nothing_is_read_as_a_condition(monkeypatch):
    """A console line printing nothing (IsPlayerListening has no console handler) is asked of the test DLL's
    `condition`; a DLL that refuses it fails the query."""
    asked = []

    def request(cmd, text):
        """Answers `condition` once, then refuses as an older DLL does."""
        asked.append((cmd, text))
        if len(asked) > 1:
            raise BridgeError('unknown command condition', 'E_UNKNOWN')
        return {'value': 1.0}

    monkeypatch.setattr(C.T, 'send', lambda bridge, line: '')
    bridge = SimpleNamespace(request=request)
    assert C.query(bridge, 'IsPlayerListening 81') == 1.0
    assert asked == [('condition', 'IsPlayerListening 81')]
    with pytest.raises(C.CaseFailed):
        C.query(bridge, 'IsPlayerRadioOn')


def test_activate_takes_up_an_open_box_first(monkeypatch):
    """`activate` settles 0 s (a one-button box is accepted) before the E, which would otherwise answer the box."""
    done = []
    monkeypatch.setattr(C, 'settle', lambda game, rest: done.append(('settle', rest)))
    monkeypatch.setattr(C, 'activate', lambda bridge, rest, front: done.append(('activate', rest)))
    game = C.Game(None, None, None, SimpleNamespace(fill=lambda text: text))
    C.run_step(game, 'activate', '0807E5D1')
    assert done == [('settle', '0'), ('activate', '0807E5D1')]


def test_condition_needs_an_operator():
    """`<query> <op> <value>` splits; a missing operator is a case failure."""
    text, compare, value = C.condition('GetStage FNV_CG02 >= 35')
    assert text == 'GetStage FNV_CG02' and compare(35, value) and not compare(34, value)
    with pytest.raises(C.CaseFailed):
        C.condition('GetStage FNV_CG02')


def test_hear_matches_new_complete_trace_lines(tmp_path):
    """The trace starts at the log's end; `hear` matches speaker and INFO of whole new lines."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text("TES4TRACE|1.0|line|[S < (08E4E59E)>] 'Old'|00000001|Begin\n", encoding='utf-8')
    trace = C.Trace(log)
    with open(log, 'a', encoding='utf-8') as f:
        f.write("[t] TES4TRACE|2.0|line|[S < (08E4E59E)>] 'Dad'|0001F387|Begin|scene None\n")
        f.write("[t] TES4TRACE|2.1|line|[S < (08E4E59E)>] 'Dad'|0001F387|En")
    C.hear(trace, '1 dad 1F387')
    assert trace.heard == [('Dad', '0001F387', 'Begin')]
    with pytest.raises(C.CaseFailed):
        C.hear(trace, '0.5 Dad 00000001')


def test_the_trace_counts_new_hits_by_ref(tmp_path):
    """Only this run's whole `Hit` lines count, by the hit ref's FormID, whether or not it has an EditorID."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text("TES4TRACE|1.0|Hit|[T < (0810A208)>] 'Bottle'|[Actor <playerRef (00000014)>]|\n", encoding='utf-8')
    trace = C.Trace(log)
    with open(log, 'a', encoding='utf-8') as f:
        f.write("[t] TES4TRACE|2.0|Hit|[T < (0810A208)>] 'Bottle'|[Actor <playerRef (00000014)>]|\n")
        f.write("[t] TES4TRACE|2.1|Hit|[T <FNV_B (0810a209)>] 'Bottle'|[Actor <playerRef (00000014)>]|\n")
        f.write("[t] TES4TRACE|2.2|Hit|[T < (0810A208)>] 'Bot")
    assert (trace.hits_on('0810A208'), trace.hits_on('0810A209'), trace.hits_on('0810A207')) == (1, 1, 0)


def test_gunfire_counts_one_shooters_shots_and_its_hits_on_the_target(tmp_path, monkeypatch):
    """`gunfire` counts the shooter's traced weaponFire lines and its Hit lines on the target, in any case, and not
    another attacker's; it fails when the shooter fired none."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('', encoding='utf-8')
    trace = C.Trace(log)
    lucas, settler = "[LucasScript < (08EABCF3)>] 'Lucas'", "[SettlerScript < (08EA4F7D)>] 'Settler'"
    lines = [f'TES4TRACE|1.0|Anim|{lucas}|WeaponFire', f'TES4TRACE|1.1|anim|{lucas}|weaponFire',
             f'TES4TRACE|1.2|Anim|{settler}|WeaponFire', f'TES4TRACE|1.3|Anim|{lucas}|readyState',
             f"TES4TRACE|1.4|Hit|[Actor <playerRef (00000014)>] 'Tester'|{lucas}|[Form <Rifle (08A71DE0)>]|99/100",
             f"TES4TRACE|1.5|hit|[Actor <playerRef (00000014)>] 'Tester'|{settler}|[Form <Pistol (087B330F)>]|98/100"]

    def sleep(_seconds):
        """The fight happens while the step waits."""
        log.write_text(''.join(f'[t] {line}\n' for line in lines), encoding='utf-8')
    monkeypatch.setattr(C.time, 'sleep', sleep)
    C.gunfire(trace, '20 08eabcf3 player')
    assert trace.gunfire('08EABCF3', '00000014') == (2, 1) and trace.hits_on('00000014') == 2
    with pytest.raises(C.CaseFailed):
        C.gunfire(trace, '1 08EABCF3 player')


def test_hear_takes_a_speaker_name_of_several_words(tmp_path):
    """`hear Doc Mitchell <INFO>` waits the default time for that whole name."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('', encoding='utf-8')
    trace = C.Trace(log)
    with open(log, 'a', encoding='utf-8') as f:
        f.write("[t] TES4TRACE|2.0|line|[S < (0A104C0F)>] 'Doc Mitchell'|001074A2|Begin\n")
    C.hear(trace, 'Doc Mitchell 1074A2')
    assert trace.cursor == 1


def test_hear_takes_any_of_several_lines(tmp_path):
    """`hear Sunny Smiles 15D97E,15F8B6`: either line will do."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('', encoding='utf-8')
    trace = C.Trace(log)
    with open(log, 'a', encoding='utf-8') as f:
        f.write("[t] TES4TRACE|2.0|line|[S < (0A104E85)>] 'Sunny Smiles'|0015F8B6|Begin\n")
    C.hear(trace, '1 Sunny Smiles 15D97E,15F8B6')
    assert trace.cursor == 1


def test_heard_waits_for_the_line_to_end(tmp_path):
    """`heard` matches the line's end after its begin, an FNV Goodbye's `end goodbye` included."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('', encoding='utf-8')
    trace = C.Trace(log)
    with open(log, 'a', encoding='utf-8') as f:
        f.write("[t] TES4TRACE|2.0|line|[S < (0A104C0F)>] 'Doc Mitchell'|001074A2|Begin|scene None\n")
    C.hear(trace, 'Doc Mitchell 1074A2')
    with pytest.raises(C.CaseFailed):
        C.hear(trace, '0.5 Doc Mitchell 1074A2', 'End')
    with open(log, 'a', encoding='utf-8') as f:
        f.write("[t] TES4TRACE|9.0|line|[S < (0A104C0F)>] 'Doc Mitchell'|001074A2|end goodbye|scene None\n")
    C.hear(trace, '1 Doc Mitchell 1074A2', 'End')
    assert trace.heard[-1] == ('Doc Mitchell', '001074A2', 'End')


class Box:
    """A bridge showing a box of `buttons` that closes on key `closes_on` (a scancode)."""

    def __init__(self, closes_on: int, buttons: tuple = ('OK', 'CANCEL')):
        """The box is up until `closes_on` is pressed."""
        self.closes_on, self.pressed, self.buttons = closes_on, [], list(buttons)

    def request(self, cmd: str, text: str = '') -> dict:
        """`button`: the box's state, or E_NOMENU once its key was pressed."""
        if self.closes_on in self.pressed:
            raise BridgeError('E_NOMENU no message box open', 'E_NOMENU')
        if text:
            return {'buttons': self.buttons, 'selected': 0, 'wanted': 0}
        raise BridgeError('E_NOBUTTON no button  in ' + json.dumps(self.buttons, separators=(',', ':'),
                                                                  ensure_ascii=False), 'E_NOBUTTON')


@pytest.mark.parametrize('key', ['enter', 'e'])
def test_answer_presses_enter_then_e_until_the_box_closes(monkeypatch, key):
    """Enter first; E (Fallout 4's other Accept key) when the box is still up; the game in front before each."""
    scan = hidden_launch.SCANCODES[key]
    box, fronts = Box(scan), []
    monkeypatch.setattr(C, 'PRESS_SECONDS', 0.3)
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, **_: box.pressed.append(scan))
    C.answer(box, 'OK', lambda: fronts.append(1))
    assert box.pressed[-1] == scan and len(fronts) == len(box.pressed)


def test_a_lost_key_on_a_box_with_non_ascii_buttons_is_pressed_again(monkeypatch):
    """CG03's G.O.A.T. question 8 ("resident�s"): a box still up after Enter is seen as up, so E follows."""
    scan = hidden_launch.SCANCODES['e']
    box = Box(scan, ('Trade the comic book.', 'Sneak into the resident�s quarters.'))
    monkeypatch.setattr(C, 'PRESS_SECONDS', 0.3)
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, **_: box.pressed.append(scan))
    C.answer(box, 'Trade the comic book.', lambda: None)
    assert box.pressed == [hidden_launch.SCAN_ENTER, scan]


def test_a_box_with_the_same_button_after_it_is_another_box(monkeypatch):
    """The preorder packs' boxes queue up, each with OK: the second's text shows that the first closed."""
    texts, pressed = ['Tribal Pack', 'Classic Pack'], []
    box = SimpleNamespace(request=lambda cmd, text='': {'body': texts[len(pressed)], 'buttons': ['OK'], 'selected': 0, 'wanted': 0})
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, **_: pressed.append(scan))
    C.answer(box, 'OK', lambda: None)
    assert pressed == [hidden_launch.SCAN_ENTER]


def test_answer_fails_when_no_accept_key_closes_the_box(monkeypatch):
    """A box that takes neither key fails the step, naming both."""
    box = Box(0)
    monkeypatch.setattr(C, 'PRESS_SECONDS', 0.3)
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, **_: box.pressed.append(scan))
    with pytest.raises(C.CaseFailed, match='Enter, E'):
        C.answer(box, 'OK', lambda: None)


def test_a_busy_menu_is_retried(monkeypatch):
    """E_BUSY (LooksMenu's Done while a face loads) waits like a menu not yet open."""
    answers = [BridgeError('E_BUSY busy', 'E_BUSY'), {'confirm': True}]

    class Busy:
        """Busy once, then confirms."""

        def request(self, cmd, text=''):
            """The next answer, raised when an error."""
            got = answers.pop(0)
            if isinstance(got, BridgeError):
                raise got
            return got

    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    assert C.on_menu(Busy(), 'close', '5 LooksMenu') == {'confirm': True}


def test_a_failure_snapshot_asks_each_quest_the_case_names(monkeypatch, capsys, tmp_path):
    """The snapshot prints the status, `sqs` and `sqo` once per quest the steps name, and the last lines heard."""
    asked = []

    class Game:
        """A bridge answering status and every console line."""

        def status(self):
            """The menus open."""
            return {'menus': ['HUDMenu']}

    monkeypatch.setattr(C.T, 'send', lambda bridge, line: asked.append(line) or 'out')
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('', encoding='utf-8')
    trace = C.Trace(log)
    trace.heard = [('Doc Mitchell', '001074A2', 'Begin')]
    case = C.parse('case v\nuntil 10 GetStage FNV_VCG01 >= 60\nexpect GetStageDone FNV_VCG01 60 == 1\nend\n', {})[0]
    C.snapshot(C.Game(Game(), trace, None, None), case)
    assert asked == ['sqs FNV_VCG01', 'sqo FNV_VCG01']
    printed = capsys.readouterr().out
    assert "{'menus': ['HUDMenu']}" in printed and 'Doc Mitchell 001074A2 Begin' in printed


@pytest.mark.parametrize('keep_going, ran', [(False, ['a']), (True, ['a', 'b', 'c'])])
def test_keep_going_relaunches_after_a_failure_and_carries_the_sweep(monkeypatch, keep_going, ran):
    """A failing case ends the run, or with keep_going relaunches the game for the rest, passing on the sweep state."""
    carried = []

    def run_game(run, cases, load, state):
        """Fails the first game's first case; passes every case of a later game."""
        carried.append(state)
        return ([(cases[0].name, 'broke')], 'sweep') if len(carried) == 1 else ([(c.name, '') for c in cases], state)

    monkeypatch.setattr(C, 'run_game', run_game)
    monkeypatch.setattr(C.T, 'stop', lambda inst: None)
    monkeypatch.setattr(C.T, 'launch', lambda inst: None)
    run = C.Run(None, None, None, 'save', keep_going=keep_going)
    results = C.run_all(run, [C.Case(name, []) for name in 'abc'])
    assert [name for name, _ in results] == ran
    assert carried == [None, 'sweep'][:len(carried)]


def test_one_round_makes_checkpoints_at_the_asked_speed_and_deadline(monkeypatch):
    """--checkpoints, --speed and --minutes reach the run's fields: a fresh run is not strayed."""
    made = []
    monkeypatch.setattr(C, 'run_all', lambda run, picked: made.append(run) or [])
    monkeypatch.setattr(C.T, 'stop', lambda inst: None)
    monkeypatch.setattr(C.T, 'launch', lambda inst: None)
    monkeypatch.setattr(C.fo4_checkpoints, 'Saves', lambda inst: None)
    monkeypatch.setattr(C.fo4_evidence, 'Evidence', lambda inst: SimpleNamespace(results=lambda *a: None))
    args = C.parse_args(['x.f4test', '--checkpoints', '--speed', '2', '--minutes', '10'])
    C.one_round(args, None, [], '', {'SEX': 'male'})
    run = made[0]
    assert (run.checkpoints, run.speed, run.strayed) == ({'SEX': 'male'}, 2.0, False)
    assert time.time() < run.deadline < time.time() + 601


def test_a_relaunch_resumes_from_the_last_passing_cases_checkpoint(monkeypatch):
    """A passes, B fails: C runs in a new game from A's checkpoint, not at the main menu."""
    loads = []

    def run_game(run, cases, load, state):
        """Passes A (its checkpoint made) and fails B in the first game; passes the rest."""
        loads.append(load)
        run.saved += ['f3nvtest_a_male'] if len(loads) == 1 else []
        return ([('a', ''), ('b', 'broke')], None) if len(loads) == 1 else ([(c.name, '') for c in cases], None)

    monkeypatch.setattr(C, 'run_game', run_game)
    monkeypatch.setattr(C.T, 'stop', lambda inst: None)
    monkeypatch.setattr(C.T, 'launch', lambda inst: None)
    run = C.Run(None, None, None, 'start', {'SEX': 'male'}, True)
    C.run_all(run, [C.Case(name, []) for name in 'abc'])
    assert loads == ['start', 'f3nvtest_a_male']


def test_a_case_passing_after_a_failure_makes_no_checkpoint(monkeypatch):
    """A passes (saved), B fails, C passes: C's save would lack B's effects, so only A's is made."""
    written = []

    class Saves:
        """Records each checkpoint written."""

        def write(self, bridge, name):
            """Writes `name`; True."""
            written.append(name)
            return True

    monkeypatch.setattr(C, 'run_case', lambda game, case: 'broke' if case.name == 'b' else '')
    monkeypatch.setattr(C, 'snapshot', lambda game, case: None)
    monkeypatch.setattr(C, 'at_menu', lambda game: False)
    evidence = type('Evidence', (), {'failure': lambda self, *a: None})()
    run, game, results = C.Run(None, Saves(), evidence, 'start', {'SEX': 'male'}, True), C.Game(None, None, None, None), []
    for name in 'abc':
        C.play(run, game, C.Case(name, []), results)
    assert written == ['f3nvtest_a_male'] and [f for _, f in results] == ['', 'broke', '']


class Toggle:
    """A console whose `tdetect` flips detection, on at first, and `tgm` god mode, off at first, as the game's do."""

    def __init__(self, replies: int = 99):
        """Answers `replies` times, then as a dead game."""
        self.on, self.god, self.left = True, False, replies

    def console(self, text):
        """Flips the named state and names it."""
        if not self.left:
            raise BridgeError('E_GONE', 'no game')
        self.left -= 1
        if text == 'tgm':
            self.god = not self.god
            return 'God Mode %s.\n' % ('enabled' if self.god else 'disabled')
        assert text == 'tdetect'
        self.on = not self.on
        return 'AI Detection is  %s\n' % ('On' if self.on else 'Off')


@pytest.mark.parametrize('failure', ['', 'broke'])
def test_detection_is_on_again_after_a_case_that_turned_it_off(monkeypatch, failure):
    """Passed or failed: the toggle outlives a load, so a case leaving it off blinds the actors of the next."""
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    monkeypatch.setattr(C, 'snapshot', lambda game, case: None)
    monkeypatch.setattr(C, 'at_menu', lambda game: False)
    bridge = Toggle()

    def run_case(game, case):
        """Runs the case's detection step, then ends as `failure`."""
        C.run_step(game, *case.steps[0][1:])
        assert not bridge.on
        return failure

    monkeypatch.setattr(C, 'run_case', run_case)
    evidence = SimpleNamespace(failure=lambda *a: None)
    game = C.Game(bridge, None, None, SimpleNamespace(fill=lambda text: text))
    C.play(C.Run(None, None, evidence, '', None, True), game, C.Case('a', [(1, 'detection', 'off')]), [])
    assert bridge.on


def test_detection_already_as_wanted_is_left_so(monkeypatch):
    """`detection on` while on: the first toggle turns it off, the second back on; a dead game is no new failure."""
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    bridge = Toggle()
    C.switch(bridge, 'tdetect', 'on')
    assert bridge.on
    C.toggles_back(SimpleNamespace(bridge=Toggle(0)), C.Case('a', [(1, 'detection', 'off')]))


@pytest.mark.parametrize('sent', [1, 2])
def test_god_mode_is_off_after_a_case_that_toggled_it(monkeypatch, sent):
    """Whether the case left it on or turned it off itself; a case that never used it sends nothing."""
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    bridge, steps = Toggle(), [(1, 'run', 'tgm')] * sent
    for _, _, line in steps:
        bridge.console(line)
    C.toggles_back(SimpleNamespace(bridge=bridge), C.Case('a', steps))
    assert not bridge.god and bridge.on
    C.toggles_back(SimpleNamespace(bridge=Toggle(0)), C.Case('a', [(1, 'run', 'tmm 1')]))


def test_no_case_sends_the_bare_toggle():
    """A case's own `run tdetect` is not turned back; `detection off` is."""
    story = Path(__file__).parent / 'story'
    assert not [p.name for p in story.rglob('*.f4test') if 'run tdetect' in p.read_text(encoding='utf-8')]


class Staggers:
    """The test DLL's `staggers` answer for any actor, and the texts it was asked."""

    def __init__(self, staggers: int, events: int):
        """Answers `staggers` and `events` counts."""
        self.asked, self.answer = [], {'staggers': staggers, 'events': events, 'staggered': False}

    def request(self, cmd, text=''):
        """Records `text`; the answer."""
        self.asked.append((cmd, text))
        return self.answer


def test_staggers_arms_the_count_then_compares_it():
    """`staggers player` asks for the player (no FormID) and checks nothing; `staggers <ref> == 0` holds at 0."""
    bridge = Staggers(0, 12)
    C.staggers(bridge, 'player')
    C.staggers(bridge, '0B000002 == 0')
    assert bridge.asked == [('staggers', ''), ('staggers', '0B000002')]


def test_staggers_fails_on_a_stagger_or_an_unwatched_actor():
    """A stagger counted fails `== 0`; so does an actor whose graph raised no event, which proves nothing."""
    with pytest.raises(C.CaseFailed, match='staggered 2 times'):
        C.staggers(Staggers(2, 30), 'player == 0')
    with pytest.raises(C.CaseFailed, match='no graph event'):
        C.staggers(Staggers(0, 0), 'player == 0')


class Trespass:
    """The test DLL's `trespass` answer, or its error, and the commands it was asked."""

    def __init__(self, error: 'BridgeError | None' = None):
        """Answers one line, or raises `error`."""
        self.asked, self.error = [], error

    def request(self, cmd, **args):
        """Records `cmd`; the answer, or the error."""
        self.asked.append((cmd, args))
        if self.error:
            raise self.error
        return {'line': 'trespass cell=00003A33 cached=0 rule=0 mine=0 fired=faction_friend', 'cached': False}


def test_trespass_prints_the_line_with_its_label(capsys):
    """`trespass visit 2` asks with no arguments and prints the label and the DLL's line; it checks nothing."""
    bridge = Trespass()
    C.trespass(bridge, 'visit 2')
    assert bridge.asked == [('trespass', {})]
    assert 'visit 2: trespass cell=00003A33' in capsys.readouterr().out


def test_trespass_fails_when_the_dll_cannot_answer():
    """No parent cell (E_NOCELL) or an older DLL (E_UNKNOWN) fails the step."""
    with pytest.raises(C.CaseFailed, match='no parent cell'):
        C.trespass(Trespass(BridgeError('the player has no parent cell', 'E_NOCELL')), '')


def test_replies_waits_for_the_pattern(monkeypatch):
    """`replies` asks again until the reply holds the pattern, and fails with the last reply."""
    answers = ['::flickering_var = -1', '::flickering_var = 1']
    monkeypatch.setattr(C.T, 'send', lambda bridge, line: answers.pop(0) if len(answers) > 1 else answers[0])
    monkeypatch.setattr(C.time, 'sleep', lambda seconds: None)
    C.replies(None, r'5 flickering\w*[^\w-]+1\b 0300CD38.sv')
    assert answers == ['::flickering_var = 1']
    with pytest.raises(C.CaseFailed, match='the last: .*flickering_var = 1'):
        C.replies(None, r'0.05 flickering\w*[^\w-]+(-1|0)\b 0300CD38.sv')


def test_unless_runs_its_step_when_its_query_cannot_be_answered():
    """`unless player.GetItemCount {X} >= 1 | check run player.additem ...` with X absent: the case goes on."""
    def fill(text):
        """The build lacks the record."""
        raise C.CaseFailed('no form')

    ran = []
    C.unless(C.Game(None, None, None, SimpleNamespace(fill=fill)), 'player.GetItemCount {X} >= 1 | check run y',
             lambda g, verb, more: ran.append((verb, more)))
    assert ran == [('check', 'run y')]


class Clock:
    """A clock that moves only when a step sleeps."""

    def __init__(self):
        """Starts at 0."""
        self.now = 0.0

    def time(self):
        """The time now."""
        return self.now

    def sleep(self, seconds):
        """Moves the clock on by `seconds`."""
        self.now += seconds


def test_talking_counts_each_rise_of_istalking_as_a_line(monkeypatch):
    """Two rises of A's IsTalking in 1.25 s are 96 lines a minute; B never answers and counts none."""
    clock, said = Clock(), {'A': iter([0, 1, 1, 0, 1]), 'B': iter([])}

    def query(bridge, text):
        """A's IsTalking in turn; B prints no value."""
        ref = text.split('.')[0]
        try:
            return float(next(said[ref]))
        except StopIteration:
            raise C.CaseFailed('printed no value') from None
    monkeypatch.setattr(C, 'query', query)
    monkeypatch.setattr(C.time, 'time', clock.time)
    monkeypatch.setattr(C.time, 'sleep', clock.sleep)
    C.talking(None, '1.25 A B <= 100')
    said['A'] = iter([1, 1, 1, 1, 1])
    with pytest.raises(C.CaseFailed, match='48.00 lines a minute'):
        C.talking(None, '1.25 A B <= 47')


def test_talking_counts_traced_line_begins_its_polls_miss(monkeypatch, tmp_path):
    """A line that begins and ends between two IsTalking asks still counts from the trace; an actor's lines are the
    larger of its two counts, so a line both see counts once."""
    log, clock = tmp_path / 'Papyrus.0.log', Clock()
    log.write_text('', encoding='utf-8')
    trace = C.Trace(log)
    said = iter([0, 1, 0, 0, 0])

    def sleep(seconds):
        """Moves the clock on; the game traces two lines of 087ABB09 and one of another actor meanwhile."""
        clock.sleep(seconds)
        if clock.now == 0.25:
            with open(log, 'a', encoding='utf-8') as f:
                for ref, info in (('087ABB09', '00012345'), ('087ABB09', '00012346'), ('08454AFE', '00012347')):
                    f.write("TES4TRACE|1.0|line|[S < (%s)>] 'Gob'|%s|Begin|scene None\n" % (ref, info))
    monkeypatch.setattr(C, 'query', lambda bridge, text: float(next(said, 0)))
    monkeypatch.setattr(C.time, 'time', clock.time)
    monkeypatch.setattr(C.time, 'sleep', sleep)
    with pytest.raises(C.CaseFailed, match='96.00 lines a minute'):
        C.talking(None, '1.25 087ABB09 <= 95', trace)


def test_talking_fails_when_no_actor_answers(monkeypatch):
    """Nothing measured is a failure, not zero lines."""
    clock = Clock()
    monkeypatch.setattr(C, 'query', lambda bridge, text: (_ for _ in ()).throw(C.CaseFailed('no value')))
    monkeypatch.setattr(C.time, 'time', clock.time)
    monkeypatch.setattr(C.time, 'sleep', clock.sleep)
    with pytest.raises(C.CaseFailed, match='answered IsTalking'):
        C.talking(None, '1 A')


def test_box_waits_for_a_message_box_holding_the_words(monkeypatch):
    """`box` passes once a box's text holds the words, in any case and spacing; else it fails with the last text."""
    clock, shown = Clock(), iter([None, {'body': 'You currently have: Paint Gun: 1,  Toy Car: 2'}])
    monkeypatch.setattr(C.fo4_evidence, 'message_box', lambda bridge: next(shown, None))
    monkeypatch.setattr(C.time, 'time', clock.time)
    monkeypatch.setattr(C.time, 'sleep', clock.sleep)
    C.box(None, '5 paint gun: 1, toy car: 2')
    with pytest.raises(C.CaseFailed, match='no message box held'):
        C.box(None, '2 Surgical Tubing: 3')


def test_press_turns_the_wheel(monkeypatch):
    """`press wheel_down` sends one wheel notch, no key."""
    sent, fronts = [], []
    monkeypatch.setattr(C.game_input, 'send_event', lambda *event: sent.append(event))
    C.press(None, 'wheel_down', lambda: fronts.append(1))
    assert sent == [(0x0800, -120)] and fronts == [1]


def test_tap_key_syncs_with_rendered_frames_and_releases_on_error(monkeypatch):
    """A frame-synced tap holds across two ticks on fast frames, one tick on slow frames (under FO4's grab hold),
    and releases key-up even if a tick raises."""
    events, now = [], [0.0]
    u32 = SimpleNamespace(keybd_event=lambda vk, scan, flags, extra: events.append(('up' if flags & 2 else 'down', scan)))
    monkeypatch.setattr(hidden_launch, '_U32', u32)
    monkeypatch.setattr(hidden_launch.time, 'monotonic', lambda: now[0])

    def run(step: float) -> list:
        """Runs one synced tap whose frame ticks advance the clock by `step` s."""
        events.clear()
        hidden_launch.tap_key(0x12, tick=lambda: events.append('tick') or now.__setitem__(0, now[0] + step))
        return list(events)

    assert run(0.05) == ['tick', ('down', 0x12), 'tick', 'tick', ('up', 0x12)]
    assert run(0.20) == ['tick', ('down', 0x12), 'tick', ('up', 0x12)]
    events.clear()
    calls = iter([None, RuntimeError('hung')])

    def boom():
        """Succeeds on the sync tick, then fails while held."""
        if next(calls) is not None:
            raise RuntimeError('hung')

    with pytest.raises(RuntimeError, match='hung'):
        hidden_launch.tap_key(0x12, tick=boom)
    assert events == [('down', 0x12), ('up', 0x12)]
