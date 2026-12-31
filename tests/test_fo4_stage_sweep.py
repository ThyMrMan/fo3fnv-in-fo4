"""The layer 1 stage sweep without a game: the quest plan, the generated cases, and the sweep's steps."""
import struct
from types import SimpleNamespace

import pytest

from tools.live import fo4_quest_plan as P
from tools.live import fo4_stage_sweep as W
from tools.live import fo4_story_cases as C
from tools.live import fo4_sweep_steps as S
from tools.live.game_bridge import BridgeError
from tools.validate.preflight.quest_source import SourceGame

QUESTS = """---RECORD_BEGIN---
Signature=QUST
FormID=00001000
EditorID=MQ01
SCRI=00002000
DATA.Flags=1
StageCount=3
Stage[0].Index=10
Stage[0].LogCount=1
Stage[0].Log[0].ResultScript=SetStage MQ01 20 ; StopQuest MQ01
Stage[1].Index=20
Stage[1].LogCount=0
Stage[2].Index=30
Stage[2].LogCount=1
Stage[2].Log[0].Flags=1
Stage[2].Log[0].ResultScript=CompleteQuest MQ02\\r\\nTrudyRef.Enable ; the saloon\\r\\nStopQuest MQ01
---RECORD_END---

---RECORD_BEGIN---
Signature=QUST
FormID=00001001
EditorID=MQ02
StageCount=1
Stage[0].Index=5
Stage[0].LogCount=0
---RECORD_END---
"""

SCRIPTS = """---RECORD_BEGIN---
Signature=SCPT
FormID=00002000
EditorID=MQ01Script
SCTX=ScriptName MQ01Script\\r\\nfloat timer\\r\\nBegin GameMode\\r\\n\\tset timer to timer + GetSecondsPassed\\r\\n\\tif timer > 5\\r\\n\\t\\tSetStage MQ01 30\\r\\n\\tendif\\r\\nEnd
---RECORD_END---
"""


def subrecord(tag: bytes, data: bytes) -> bytes:
    """One subrecord: tag, u16 size, data."""
    return tag + struct.pack('<H', len(data)) + data


def plugin_bytes(quests: dict) -> bytes:
    """A Fallout 4 plugin holding a QUST group: {EditorID: [stages]}."""
    body = b''
    for fid, (edid, stages) in enumerate(quests.items(), 0x01000800):
        subs = subrecord(b'EDID', edid.encode() + b'\0') + b''.join(
            subrecord(b'INDX', struct.pack('<HBB', s, 0, 0)) for s in stages)
        body += struct.pack('<4s4IHH', b'QUST', len(subs), 0, fid, 0, 131, 0) + subs
    header = struct.pack('<4s4IHH', b'TES4', 0, 0, 0, 0, 131, 0)
    return header + struct.pack('<4sI4sI8x', b'GRUP', 24 + len(body), b'QUST', 0) + body


@pytest.fixture
def plan(tmp_path):
    """The plan of a two-quest export against a build holding MQ01's stages 10 and 20 only."""
    export = tmp_path / 'Game.esm'
    export.mkdir()
    (export / 'QUST.txt').write_text(QUESTS, encoding='utf-8')
    (export / 'SCPT.txt').write_text(SCRIPTS, encoding='utf-8')
    plugin = tmp_path / 'Game.esm.built'
    plugin.write_bytes(plugin_bytes({'FNV_MQ01': [10, 20]}))
    return P.build_plan(export, P.built_stages(plugin))


def test_the_source_knows_who_enables_a_disabled_ref(tmp_path):
    """MQ01 stage 30 enables TrudyRef (Initially Disabled): that stage's site is her enabler."""
    (tmp_path / 'QUST.txt').write_text(QUESTS, encoding='utf-8')
    (tmp_path / 'ACHR.txt').write_text('---RECORD_BEGIN---\nSignature=ACHR\nFormID=00104C6D\nEditorID=TrudyRef\n'
                                       'RecordFlags=3072\nNAME=00104C6C\n---RECORD_END---\n', encoding='utf-8')
    source = SourceGame(str(tmp_path))
    assert source.disabled == {0x104C6D}
    assert [(s.kind, s.owner) for s in source.enablers({0x104C6D})] == [('stage', 'MQ01|30')]


def test_the_source_counts_the_quest_markers_on_a_reference(tmp_path):
    """Each objective's target counts once for the reference it names."""
    (tmp_path / 'QUST.txt').write_text(
        '---RECORD_BEGIN---\nSignature=QUST\nFormID=00000090\nEditorID=Q\nObjectiveCount=2\nObjective[0].Index=10\n'
        'Objective[0].TargetCount=2\nObjective[0].Target[0].FormID=001264C5\nObjective[0].Target[0].Flags=0\n'
        'Objective[0].Target[1].FormID=0014B0EA\nObjective[1].Index=20\nObjective[1].TargetCount=1\n'
        'Objective[1].Target[0].FormID=001264C5\n---RECORD_END---\n', encoding='utf-8')
    assert SourceGame(str(tmp_path)).marked == {0x1264C5: 2, 0x14B0EA: 1}


def test_a_plan_of_some_quests_holds_those_as_the_whole_plan_does(plan, tmp_path):
    """`only` leaves the others out and changes nothing else."""
    built = P.built_stages(tmp_path / 'Game.esm.built')
    assert P.build_plan(tmp_path / 'Game.esm', built, ['mq02'])['quests'] == plan['quests'][1:]


def test_the_plan_names_each_stage_setter_and_what_was_built(plan):
    """Stages come in order with their setters (another stage's result script, the quest script's timer); the
    built quest, its stages and the missing quest are marked."""
    mq01, mq02 = plan['quests']
    assert (mq01['fo4'], mq01['built'], mq01['start_enabled'], mq02['built']) == ('FNV_MQ01', True, True, False)
    stages = {s['stage']: s for s in mq01['stages']}
    assert list(stages) == [10, 20, 30] and [s['built'] for s in stages.values()] == [True, True, False]
    assert stages[20]['setters'][0] | {'line': ''} == {'kind': 'stage', 'quest': 'MQ01', 'stage': 10, 'line': '',
                                                     'live': True}
    timer = stages[30]['setters'][0]
    assert (timer['kind'], timer['script'], timer['block'], timer['quest']) == ('timer', 'MQ01Script', 'GameMode',
                                                                               'MQ01')
    assert stages[30]['reached'] and not stages[20]['reached']
    assert [s['ends'] for s in stages.values()] == ['', '', 'complete']
    assert [s['stops'] for s in stages.values()] == [False, False, True]
    assert [(s['kind'], s['stage']) for s in mq02['completes']] == [('stage', 30)] and not mq01['completes']


def test_a_quest_case_waits_for_stages_that_follow_on_their_own(plan):
    """A stage an earlier stage's result script sets is waited for before it is set; every check is soft."""
    quest = plan['quests'][0]
    text = '\n'.join(W.case_lines(quest, quest['stages'][:2], 'f3nvtest_start'))
    steps = [s[1:] for s in C.parse(text, {})[0].steps]
    assert steps[:2] == [('load', 'f3nvtest_start'), ('run', 'startquest FNV_MQ01')]
    assert ('check', "alone 10 GetStageDone FNV_MQ01 20 == 1 | FNV_MQ01 stage 20: not set by MQ01 stage 10's "
                     'result script') in steps
    assert ('unless', 'GetStageDone FNV_MQ01 20 == 1 | run setstage FNV_MQ01 20') in steps
    assert [v for v, _ in steps].count('run') == 2 and {v for v, _ in steps} == {'load', 'run', 'check', 'unless'}


def test_a_stage_that_stops_its_quest_sends_the_next_back_to_the_start_save():
    """An alternative ending after one whose script stops the quest starts from the start save again with the
    stages before it that don't stop the quest set again (Three Dog's dish deal needs MQ01 at 150), and the
    stopped run's other stages no longer count as done; without a save nothing reloads.
    See: docs/fork/fo4_test_layers_plan.md#stopped-quest-catch-up
    """
    quest = {'fo4': 'FNV_MS03', 'source': 'MS03', 'start_enabled': False, 'started': True, 'stages': []}
    stages = [{'stage': s, 'setters': [], 'stops': s == 210} for s in (100, 210, 215)]
    before = {('ms03', 5)}
    steps = [s[1:] for s in C.parse('\n'.join(W.case_lines(quest, stages, 'start', before=before)), {})[0].steps]
    loads = [i for i, step in enumerate(steps) if step == ('load', 'start')]
    assert len(loads) == 2 and loads[1] > steps.index(('run', 'setstage FNV_MS03 210'))
    again = steps[loads[1] + 1:]
    assert again[0] == ('run', 'startquest FNV_MS03') and again.index(('run', 'setstage FNV_MS03 100')) < again.index(
        ('run', 'setstage FNV_MS03 215'))
    assert ('ms03', 5) not in before and ('ms03', 100) in before
    assert ('load', 'start') not in [s[1:] for s in C.parse('\n'.join(W.case_lines(quest, stages, '')), {})[0].steps]


def test_a_route_case_keeps_the_player_alive_after_each_load():
    """A route case's every load is followed by SURVIVE and SETTLE (a stopped quest's reload too); a layer 1
    case's is not."""
    quest = {'fo4': 'FNV_MS03', 'source': 'MS03', 'start_enabled': False, 'started': False, 'stages': []}
    stages = [{'stage': s, 'setters': [], 'stops': s == 210} for s in (100, 210, 215)]
    routed = W.case_lines(quest, stages, 'start', game='Fallout3.esm')
    after = [routed[i + 1:i + 3] for i, line in enumerate(routed) if line == 'load start']
    assert after == [[W.SURVIVE, W.SETTLE]] * 2
    assert not {W.SURVIVE, W.SETTLE} & set(W.case_lines(quest, stages, 'start'))


def test_survive_adds_a_health_modifier_once_per_save():
    """SURVIVE is a modav (a level-up resets base Health, not a modifier), skipped while the player has it already."""
    held, _, step = W.SURVIVE.partition(' | ')
    query, compare, value = C.condition(held[len('unless '):])
    assert query == 'player.GetAV Health' and compare(100000.0, value) and not compare(230.0, value)
    assert step == 'run player.modav health 100000'


def test_the_sweep_writes_built_quests_and_the_report_last(plan, tmp_path):
    """Unbuilt quests and stages are left out; the report case sorts after every quest's file."""
    out = tmp_path / 'sweep'
    out.mkdir()
    (out / 'q_Stale.f4test').write_text('case stale\nend\n', encoding='utf-8')
    assert W.write_sweep(plan, out, '', [], True) == (1, 2, 1, {})
    assert sorted(p.name for p in out.glob('*.f4test')) == ['q_MQ01.f4test', 'zz_report.f4test']
    names = [c.name for c in C.parse(C.case_text([out]), {})]
    assert names == ['MQ01', 'zz_report']


LOG = """[11/17/2026 - 10:00:00PM] error: Cannot call SetValue() on a None object, aborting function call
stack:
\t[FNV_VCG01 (0100104C)].FALLOUTNV_QF_VCG01.Fragment_Stage_0010_Item_00() - "FALLOUTNV_QF_VCG01.psc" Line 12
[11/17/2026 - 10:00:01PM] error: Actor value not found
stack:
\t[None].Actor.GetValue() - "<native>" Line ?
\t[FNV_VCG01 (0100104C)].FALLOUTNV_QF_VCG01.Fragment_Stage_0020_Item_00() - "FALLOUTNV_QF_VCG01.psc" Line 3
[11/17/2026 - 10:00:02PM] error: Cannot call Enable() on a None object, aborting function call
stack:
\t[Quest (00012345)].DefaultQuestScript.OnInit() - "DefaultQuestScript.psc" Line 9
"""


def game_with_log(tmp_path):
    """A game whose trace stands at the end of an empty log; the log path."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('', encoding='utf-8')
    return SimpleNamespace(trace=C.Trace(log), bridge=None), log


def test_logged_finds_a_printed_line(tmp_path):
    """The text is searched whatever its case; a line that is not there fails the step."""
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('[12/29/2026 - 10:00:00AM] F3NVProbe 571 half of 5 = 2.50 want 2.50\n', encoding='utf-8')
    game = SimpleNamespace(trace=SimpleNamespace(path=log))
    S.logged(game, '1 F3NVProbe 571 Half of 5 = 2.50')
    with pytest.raises(S.CaseFailed):
        S.logged(game, '0 F3NVProbe 571 half of 5 = 2.5 ')


def test_errors_charge_our_frames_and_ignore_vanilla(tmp_path, monkeypatch):
    """Errors in a converted script, or in a native one of ours called, fail the step grouped by cause and
    function; a vanilla script's error and the lines before the window are not counted."""
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    game, log = game_with_log(tmp_path)
    with open(log, 'a', encoding='utf-8') as f:
        f.write(LOG)
    with pytest.raises(C.CaseFailed) as failed:
        S.errors(game, '')
    assert '2 Papyrus error(s)' in str(failed.value)
    assert 'FALLOUTNV_QF_VCG01.Fragment_Stage_0020_Item_00' in str(failed.value)
    assert 'DefaultQuestScript' not in str(failed.value)
    S.errors(game, '0')


def test_an_error_with_an_empty_stack_always_counts(tmp_path, monkeypatch):
    """A call the game refused before it ran names no script, so a check of any scripts fails on it."""
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    game, log = game_with_log(tmp_path)
    refused = '[12/30/2026 - 09:00:00AM] error: Type mismatch for argument 1.\nstack:\n\t<empty stack>\n'
    log.write_text(refused * 3, encoding='utf-8')
    with pytest.raises(C.CaseFailed, match=r'3x runtime\|Type mismatch for argument #\.\|no script'):
        S.errors(game, '0 FALLOUTNV_SomeScript')
    S.errors(game, '0')


def test_a_property_a_mods_script_no_longer_has_is_no_error(tmp_path, monkeypatch):
    """Goodies' copy of a New Vegas quest script lacks a property the game's record still fills."""
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    game, log = game_with_log(tmp_path)
    line = ('[12/28/2026 - 02:22:36PM] warning: Property GameDaysPassed on script FALLOUTNV_VMQ03aTimerSCRIPT attached '
            'to FNV_VMQ03aTimer (081446AF) cannot be initialized because %s\n')
    log.write_text(line % 'the script no longer contains that property', encoding='utf-8')
    S.errors(game, '0')
    log.write_text(log.read_text(encoding='utf-8') * 2, encoding='utf-8')
    assert [key.split('|')[0] for key in S.sweep_of(game).errors.causes(S.CONVERTED)] == ['stale']


def test_check_keeps_a_failure_and_report_lists_it(tmp_path, monkeypatch):
    """A failed check is kept and the case goes on; `report` fails naming its note, step and why."""
    game, _log = game_with_log(tmp_path)

    def step(_game, verb, rest):
        """Fails `until`, passes anything else."""
        if verb == 'until':
            raise C.CaseFailed('GetStageDone FNV_MQ01 20 still 0.0 after 10 s')

    S.check(game, 'until 10 GetStageDone FNV_MQ01 20 == 1 | FNV_MQ01 stage 20', step)
    S.check(game, 'errors | FNV_MQ01 stage 20', step)
    with pytest.raises(C.CaseFailed, match=r'1 of 2 checks failed:\n.*FNV_MQ01 stage 20: `until 10 GetStageDone'):
        S.report(game)


class Loader:
    """A bridge that loads a save of the same cell: no loading menu, only the load count rising after a busy poll."""

    def __init__(self):
        """Not loading yet, no load done."""
        self.states, self.loads = [], 0

    def request(self, cmd, text=''):
        """`load`: starts the load."""
        self.states = [BridgeError('loading', 'E_LOADING'), {'menus': [], 'cell': 'Old', 'loads': 0}]
        self.loads = 1
        return {'queued': text}

    def status(self):
        """Each queued state in turn, then the same cell with the load count."""
        state = self.states.pop(0) if self.states else {'menus': [], 'cell': 'Old', 'loads': self.loads}
        if isinstance(state, BridgeError):
            raise state
        return state


def test_load_waits_for_the_load_and_starts_the_window_after_it(tmp_path, monkeypatch):
    """`load` waits for the load count to rise before `ready`, and errors before it are not charged afterwards."""
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    monkeypatch.setattr(S, 'LOAD_SETTLE_SECONDS', 0)
    game, log = game_with_log(tmp_path)
    game.bridge = Loader()
    seen = []
    with open(log, 'a', encoding='utf-8') as f:
        f.write(LOG)
    S.load(game, 'f3nvtest_start', lambda bridge, rest: seen.append(bridge.status()))
    assert seen == [{'menus': [], 'cell': 'Old', 'loads': 1}]
    S.errors(game, '0')


def test_load_leaves_the_level_up_menu_the_save_opens(tmp_path, monkeypatch):
    """The menu a save with points to spend opens after its load pauses the game: `load` leaves it, with Back.
    See: docs/fork/fo4_story_tests.md#level-up-pause
    """
    monkeypatch.setattr(S, 'LOAD_SETTLE_SECONDS', 0.2)
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    game, _ = game_with_log(tmp_path)
    game.bridge = Loader()
    menus, asked = [['CRUI_LevelUp']], []
    game.bridge.status = lambda: {'menus': menus[0], 'cell': 'New', 'loads': 1}
    game.bridge.request = lambda cmd, text='': (asked.append((cmd, text)), menus.__setitem__(0, []))
    monkeypatch.setattr(S, 'queue_load', lambda bridge, save: None)
    S.load(game, 'f3nvtest_start', lambda bridge, rest: None)
    assert asked == [('invoke', 'CRUI_LevelUp ProcessUserEvent Cancel 0')]


def test_errors_the_save_raises_on_its_own_after_a_load_are_background(tmp_path, monkeypatch):
    """A cause seen in the settle after `load` (another quest's timer) is left out of later windows; a new one is not."""
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    monkeypatch.setattr(S, 'LOAD_SETTLE_SECONDS', 0)
    game, log = game_with_log(tmp_path)
    game.bridge = Loader()
    with open(log, 'a', encoding='utf-8') as f:
        f.write(LOG)
    S.load(game, 'f3nvtest_start', lambda bridge, rest: None)
    with open(log, 'a', encoding='utf-8') as f:
        f.write(LOG)
    S.errors(game, '0')
    with open(log, 'a', encoding='utf-8') as f:
        f.write(LOG.replace('Fragment_Stage_0020_Item_00', 'Fragment_Stage_0030_Item_00'))
    with pytest.raises(C.CaseFailed, match='Fragment_Stage_0030_Item_00'):
        S.errors(game, '0')


class Dropper(Loader):
    """A bridge whose game drops the first queued load, as a script's autosave did."""

    def __init__(self):
        """No load asked for yet."""
        super().__init__()
        self.asked = 0

    def request(self, cmd, text=''):
        """`load`: dropped the first time, taken after."""
        self.asked += 1
        return super().request(cmd, text) if self.asked > 1 else {'queued': text}


def test_load_queues_again_when_the_game_drops_it(monkeypatch):
    """A load the game has not taken after LOAD_REQUEUE_SECONDS is queued again."""
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    monkeypatch.setattr(S, 'LOAD_REQUEUE_SECONDS', 0.05)
    bridge = Dropper()
    S.queue_load(bridge, 'f3nvtest_start')
    assert bridge.asked == 2


def test_a_timer_lasts_its_longest_authored_run():
    """A countdown lasts the largest number set to it, its own or another script's `set quest.var`; a count up
    the number it is compared with."""
    down = ('set timer to timer - GetSecondsPassed\\r\\nset timer to 2\\r\\nset other to 99\\r\\nif timer <= 0\\r\\n'
            'SetStage MQ01 30\\r\\nendif')
    lengths = P.timer_lengths(SimpleNamespace(texts=['set MQ01.timer to 15 ; guard yells', 'set MQ02.timer to 50']))
    assert P.timer_seconds('MQ01', down, lengths, 'SetStage MQ01 30') == 15
    up = 'set t to t + GetSecondsPassed\\r\\nif t >= 60\\r\\nSetStage MQ01 30\\r\\nendif'
    assert P.timer_seconds('MQ01', up, {}, 'SetStage MQ01 30') == 60
    assert P.timer_seconds('MQ01', 'set t to 4\\r\\nSetStage MQ01 30', {}, 'SetStage MQ01 30') == 0


def test_a_setter_is_timed_by_the_timer_its_conditions_name():
    """MS10's stage 150 waits on BirchDoneTimer (3 s), not the script's 600 s BlasphemyTimer."""
    text = ('set BlasphemyTimer to 600\\r\\nif BlasphemyTimer > 0\\r\\nset BlasphemyTimer to BlasphemyTimer - '
            'GetSecondsPassed\\r\\nendif\\r\\nif ( BirchDoneTimer > 0 )\\r\\nset BirchDoneTimer to ( BirchDoneTimer'
            ' - GetSecondsPassed )\\r\\nelseif ( BirchDoneTimer <= 0 )\\r\\nSetStage MS10 150\\r\\nendif')
    lengths = {('ms10', 'birchdonetimer'): 3.0}
    assert P.timer_seconds('MS10', text, lengths, 'SetStage MS10 150') == 3
    assert P.timer_seconds('MS10', text + '\\r\\nif InFlames\\r\\nSetStage MS10 100\\r\\nendif', lengths,
                           'SetStage MS10 100') == 0


def test_a_timer_wait_gives_the_timer_its_authored_length(plan):
    """MQ01Script counts to 5: the wait is the floor, TIMER_SECONDS; a 60 s failsafe gets 60 and the margin."""
    quest = plan['quests'][0]
    entry = next(s for s in quest['stages'] if s['stage'] == 30)
    assert entry['setters'][0]['seconds'] == 5
    assert W.automatic(quest, entry, set())[0] == W.TIMER_SECONDS
    entry['setters'][0]['seconds'] = 60
    assert W.automatic(quest, entry, set())[0] == 60 + W.TIMER_MARGIN


def test_a_wait_on_a_need_the_sweep_cannot_meet_is_unmet(plan):
    """A timer setter with needs is waited for as `unmet`, naming them; without needs it stays a `check`."""
    quest = plan['quests'][0]
    entry = next(s for s in quest['stages'] if s['stage'] == 30)
    assert W.stage_steps(quest, entry, set())[1].startswith('check alone')
    entry['setters'][0]['needs'] = ['Player.GetInCell SomeCell']
    assert W.stage_steps(quest, entry, set())[1].startswith('unmet alone')
    assert W.stage_steps(quest, entry, set())[1].endswith('needing Player.GetInCell SomeCell')


class Talker:
    """A bridge whose dialogue menu stays open until Tab is pressed, and whose stage is done once it closes."""

    def __init__(self):
        """A talk open."""
        self.menus = ['DialogueMenu']

    def status(self):
        """The open menus."""
        return {'menus': list(self.menus), 'cell': 'Vault'}


def test_alone_leaves_a_talk_that_holds_the_wait(monkeypatch):
    """A force greet's talk holds the quest's poll; `alone` leaves it with Tab and the stage then comes."""
    bridge = Talker()
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    monkeypatch.setattr(C.talk, 'options', lambda b: ['[Leave]'])
    monkeypatch.setattr(C.talk.hidden_launch, 'tap_key', lambda scan, **_: bridge.menus.clear())
    monkeypatch.setattr(C, 'query', lambda b, text: 0.0 if b.menus else 1.0)
    C.alone(C.Game(bridge, None, lambda: None, None), '5 GetStageDone FNV_CG04 141 == 1')
    assert bridge.menus == []


def test_run_sends_again_a_command_the_console_ignored_between_cells(monkeypatch, capsys):
    """A setstage the console ignores while the player is between cells goes again until it takes."""
    replies = ['SetStage ignored - %s' % C.IGNORED, 'SetStage ignored - %s' % C.IGNORED, '']
    sent = []
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    monkeypatch.setattr(C.T, 'send', lambda b, text: sent.append(text) or replies.pop(0))
    C.run(None, 'setstage FNV_CG01 10')
    assert sent == ['setstage FNV_CG01 10'] * 3 and "-> ''" in capsys.readouterr().out


def test_a_late_timer_tick_is_no_error_but_any_other_lost_object_is(tmp_path, monkeypatch):
    """SafeGameModeGate's IsAttached on a cell that is gone is left out; the same error elsewhere is counted.
    See: docs/fork/fo4_test_layers_plan.md#late-ticks
    """
    monkeypatch.setattr(S.time, 'sleep', lambda s: None)
    game, log = game_with_log(tmp_path)
    lost = ('[12/13/2026 - 08:43:10AM] error: Unable to call IsAttached - no native object bound to the script object, '
            'or object is of incorrect type\nstack:\n\t[<nullptr form> (0801C644)].Cell.IsAttached() - "<native>" Line ?\n')
    gate = '\t<unknown self>.tES4Polyfill.SafeGameModeGate() - "TES4Polyfill.psc" Line 80\n'
    timer = '\t[ (08D67974)].fALLOUT3_MQ01SarahLyonsSCRIPT.OnTimer() - "FALLOUT3_MQ01SarahLyonsSCRIPT.psc" Line 46\n'
    with open(log, 'a', encoding='utf-8') as f:
        f.write(lost + gate + timer)
    S.errors(game, '0')
    with open(log, 'a', encoding='utf-8') as f:
        f.write(lost + timer)
    with pytest.raises(C.CaseFailed, match='1 Papyrus error'):
        S.errors(game, '0')


def stage_gate(op: str, value: int, wanted: int = 0) -> dict:
    """A gate on quest MS16's stage."""
    return {'test': 'stage', 'quest': 'MS16', 'op': op, 'value': float(value), 'set': wanted}


def excluding(later_route: dict, gates: list, earlier: dict) -> list:
    """The lines of a routed MS16 case of stages 90, 140 (set by `earlier`) and 160 (a line of `later_route`)."""
    quest = {'fo4': 'FNV_MS16', 'source': 'MS16', 'start_enabled': False, 'started': False, 'stages': []}
    line = {'kind': 'info', 'info': '0002E3DE', 'live': True, 'gates': gates,
            'route': {'refs': ['000282D4'], 'name': 'Amata', 'prompts': [], 'near': []} | later_route}
    stages = [{'stage': 90, 'setters': []}, {'stage': 140, 'setters': [earlier] if earlier else []},
              {'stage': 160, 'setters': [line]}]
    return W.case_lines(quest, stages, 'start', game='Fallout3.esm')


def test_a_stage_that_excludes_an_earlier_one_starts_from_the_save_again():
    """MS16 160's line wants the quest under 100: the save again, 90 set again, 140 not; a line any stage allows
    loads nothing.
    See: docs/fork/fo4_test_layers_plan.md#fresh-save
    """
    lines = excluding({}, [stage_gate('<', 100)], {})
    assert lines.count('load start') == 2 and '# stage 160 excludes 140: from the start save again' in lines
    again = lines[len(lines) - lines[::-1].index('load start'):]
    assert 'run setstage FNV_MS16 90' in again and 'run setstage FNV_MS16 140' not in again
    assert excluding({}, [stage_gate('>=', 20, 20)], {}).count('load start') == 1


def test_a_stage_talking_to_someone_an_earlier_one_killed_starts_from_the_save_again():
    """The Overseer killed for 140 is talked to for 160; another speaker needs no reload.
    See: docs/fork/fo4_test_layers_plan.md#fresh-save
    """
    kill = {'kind': 'object script', 'script': 'OverseerSCRIPT', 'block': 'OnDeath', 'live': True,
            'route': {'step': 'kill', 'refs': ['0002D4BC']}}
    assert excluding({'refs': ['0002D4BC']}, [], kill).count('load start') == 2
    assert excluding({}, [], kill).count('load start') == 1
