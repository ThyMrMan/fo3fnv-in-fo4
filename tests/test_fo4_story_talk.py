"""The story cases' `choose`: which listed prompt a case's words pick; `talk`: activating again until the menu."""
from types import SimpleNamespace

import pytest

from tools.live import fo4_story_talk as talk
from tools.live.game_bridge import BridgeError


def test_talk_activates_again_until_the_dialogue_menu_opens(monkeypatch):
    """An E with no prompt is followed by a walk nearer, one the NPC ignores (busy with a bark) by another E from
    the same spot, which opens the menu: at least PRESSES, past the step's seconds.
    See: docs/fork/fo4_test_layers_plan.md#presses
    """
    sent, states = [], iter([[], [], [], ['DialogueMenu']])

    def waited(bridge, ready, seconds):
        """The fake status wait: the next status, or a timeout when it is not the one waited for."""
        state = {'menus': next(states)}
        if not ready(state):
            raise BridgeError('timed out waiting', 'E_TIMEOUT')
        return state

    prompts = iter(['None', 'Activate', 'Activate'])
    monkeypatch.setattr(talk, 'activate', lambda bridge, ref, front, hold: sent.append(ref) or next(prompts))
    monkeypatch.setattr(talk, 'aim', lambda bridge, ref: sent.append('look ' + ref))
    monkeypatch.setattr(talk, 'wait_status', waited)
    monkeypatch.setattr(talk, 'accept_boxes', lambda bridge, front: None)
    monkeypatch.setattr(talk, 'in_dialogue', lambda bridge, ref: True)
    monkeypatch.setattr(talk, 'approach', lambda bridge, ref, near, front: sent.append('walk %s %d' % (ref, near)))
    talk.talk(SimpleNamespace(status=lambda: {'menus': []}), '0 0002BF4F0', lambda rest: (0.0, rest.split()[1]),
              lambda: None)
    assert sent == ['0002BF4F0', 'walk 0002BF4F0 64', '0002BF4F0', '0002BF4F0', 'look 0002BF4F0']


def test_a_box_that_comes_up_on_the_press_is_accepted_and_the_talk_still_awaited(monkeypatch):
    """Moira (FO3 MS08, 2026-12-12): a message box paused the game as E was pressed; her menu opens once it is
    gone, with no further E.
    See: docs/fork/fo4_test_layers_plan.md#presses
    """
    done, states = [], iter([[talk.BOX], ['DialogueMenu']])
    monkeypatch.setattr(talk, 'wait_status', lambda bridge, ready, seconds: {'menus': next(states)})
    monkeypatch.setattr(talk, 'accept_boxes', lambda bridge, front: done.append('accepted'))
    talk.await_menu(None, None)
    assert (done, list(states)) == (['accepted'], [])


def test_a_teammates_wheel_gets_its_talk_to_key(monkeypatch):
    """Follows-Chalk, hired (Honest Hearts, 2026-12-30): E opens the companion wheel; its fifth button opens the talk."""
    keys, states = [], iter([['HUDMenu', 'f3NV_CompanionWheel'], ['DialogueMenu']])
    monkeypatch.setattr(talk, 'wait_status', lambda bridge, ready, seconds: {'menus': next(states)})
    monkeypatch.setattr(talk, 'accept_boxes', lambda bridge, front: None)
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda scan, **_: keys.append(scan))
    talk.await_menu(None, lambda: None)
    assert (keys, list(states)) == ([talk.hidden_launch.SCANCODES['5']], [])


def test_a_row_whose_skill_check_fails_is_read_from_its_own_layer(monkeypatch):
    """Cass's three failed checks (VCassCompanion, 2026-12-30): the menu draws them apart, and the whole list read as
    empty.
    See: docs/fork/fo4_story_tests.md#failed-check-rows
    """
    shown = {talk.LIST + '.visible': True, talk.ROWS + '.count': 2, talk.ROWS + '.top': 0,
             talk.FAILED_ROWS + '.0.text': '[SPEECH 32/50]  ANY BETTER...', talk.ROWS + '.1.text': 'NEVER MIND.',
             talk.ROWS + '.1.name': '1'}

    def read(bridge, path):
        """The movie's value, or the bridge's answer for a row that is not in that layer."""
        if path not in shown:
            raise BridgeError('DialogueMenu has no object 0', 'E_NOPATH')
        return shown[path]

    monkeypatch.setattr(talk, 'read', read)
    assert talk.options(None) == ['[SPEECH 32/50]  ANY BETTER...', 'NEVER MIND.']
    shown[talk.ROWS + '.0.name'] = '1'
    assert talk.options(None) == ['[SPEECH 32/50]  ANY BETTER...', 'NEVER MIND.']
    shown.pop(talk.FAILED_ROWS + '.0.text')
    with pytest.raises(BridgeError):
        talk.options(None)


@pytest.mark.parametrize('now, sent', [('08A0C0A4', ['stopscene 08A0C0A4']), ('08B7F55A', []), ('', [])])
def test_only_a_scene_that_held_the_player_before_the_e_is_stopped(monkeypatch, now, sent):
    """Vulpes's talk, cut off as the NCR run left the Tops (2026-12-30), kept 27 later talks from opening.
    See: docs/fork/fo4_story_tests.md#cut-off-talk
    """
    said = []
    monkeypatch.setattr(talk, 'send', lambda bridge, text: said.append(text))
    talk.stop_hung(SimpleNamespace(status=lambda: {'scene': now}), '08A0C0A4')
    assert said == sent


@pytest.mark.parametrize('menus, theirs, left', [(['DialogueMenu'], False, ['left']), (['DialogueMenu'], True, []),
                                                 (['HUDMenu'], False, [])])
def test_an_open_talk_is_left_before_a_jump_to_someone_else(monkeypatch, menus, theirs, left):
    """A jump out of an open talk leaves its scene waiting for good; the target's own talk stays."""
    done = []
    monkeypatch.setattr(talk, 'in_dialogue', lambda bridge, ref: theirs)
    monkeypatch.setattr(talk, 'leave_other', lambda bridge, front: done.append('left'))
    talk.leave_first(SimpleNamespace(status=lambda: {'menus': menus}), '08DC7FD8', None)
    assert done == left


def test_a_container_an_earlier_e_opened_is_closed_before_the_next(monkeypatch):
    """Sentinel Lyons' talk (FO3 MQ09, 2026-12-09): a missed E opened a ContainerMenu and every later E went into it.
    See: docs/fork/fo4_story_tests.md#greeted-while-aiming
    """
    sent = []
    bridge = SimpleNamespace(status=lambda: {'menus': ['HUDMenu', 'ContainerMenu']},
                             request=lambda cmd, text: sent.append((cmd, text)))
    talk.close_stray(bridge)
    assert sent == [('close', 'ContainerMenu')]


def test_bye_closes_a_trade_window_over_the_talk(monkeypatch):
    """Follows-Chalk's "Let's trade equipment." opened one: the talk under it never ended (Honest Hearts MS03).
    See: docs/fork/fo4_story_tests.md#trade-in-talk
    """
    menus = ['DialogueMenu', 'ContainerMenu']
    bridge = SimpleNamespace(status=lambda: {'menus': list(menus)}, request=lambda cmd, text: menus.remove(text))
    monkeypatch.setattr(talk.time, 'sleep', lambda s: None)
    monkeypatch.setattr(talk, 'listing', lambda b: 'ContainerMenu' not in menus)
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda *a, **k: menus.remove('DialogueMenu'))
    talk.bye(bridge, '6', lambda: None)
    assert menus == []


def test_in_dialogue_reads_the_consoles_text_answer(monkeypatch):
    """FO4's console answers IsInDialogueWithPlayer in words, not `>> 1`."""
    said = iter(['Actor  is in dialogue state with player.', 'Actor  is not in dialogue state with player.'])
    monkeypatch.setattr(talk, 'send', lambda bridge, text: next(said))
    assert talk.in_dialogue(None, '082BF4F0') and not talk.in_dialogue(None, '0870292D')


def test_someone_in_the_way_who_answers_is_left_and_the_player_steps_nearer(monkeypatch):
    """E opens the Overseer's talk (he stands between the player and Mrs. Palmer): the player leaves it, walks
    within TALK_NEAR of her, and presses E again, which opens hers."""
    sent, speakers, first = [], iter([False] * talk.SPEAKER_CHECKS + [True]), iter([[]])
    monkeypatch.setattr(talk, 'activate', lambda bridge, ref, front, hold: sent.append(ref) or 'Activate')
    monkeypatch.setattr(talk, 'aim', lambda bridge, ref: sent.append('look ' + ref))
    monkeypatch.setattr(talk, 'wait_status', lambda bridge, ready, seconds: {'menus': next(first, ['DialogueMenu'])})
    monkeypatch.setattr(talk, 'accept_boxes', lambda bridge, front: None)
    monkeypatch.setattr(talk, 'in_dialogue', lambda bridge, ref: next(speakers))
    monkeypatch.setattr(talk, 'bye', lambda bridge, rest, front: sent.append('bye'))
    monkeypatch.setattr(talk, 'approach', lambda bridge, ref, near, front: sent.append('walk %s %d' % (ref, near)))
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    talk.talk(SimpleNamespace(status=lambda: {'menus': []}), '60 082BF4F0', lambda rest: (60.0, rest.split()[1]),
              lambda: None)
    assert sent == ['082BF4F0', 'bye', 'walk 082BF4F0 64', '082BF4F0', 'look 082BF4F0']


def test_a_wrong_speakers_talk_tab_cannot_leave_is_hidden(monkeypatch):
    """Paul Hannon answers E in Mrs. Palmer's place and Tab leaves his talk open: the menu is hidden through the
    bridge, then the player walks nearer her."""
    sent = []

    def bye(bridge, rest, front):
        """Tab, for the seconds asked, never closing the menu."""
        sent.append('bye %s' % rest)
        raise talk.CaseFailed('the dialogue menu stayed open')

    monkeypatch.setattr(talk, 'in_dialogue', lambda bridge, ref: False)
    monkeypatch.setattr(talk, 'bye', bye)
    monkeypatch.setattr(talk, 'options', lambda bridge: [])
    monkeypatch.setattr(talk, 'wait_status', lambda bridge, ready, seconds: sent.append('closed'))
    monkeypatch.setattr(talk, 'approach', lambda bridge, ref, near, front: sent.append('walk %s' % ref))
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    bridge = SimpleNamespace(request=lambda cmd, text: sent.append('%s %s' % (cmd, text)))
    assert not talk.answered(bridge, '082BF4F0', lambda: None)
    assert sent == ['bye %d' % talk.LEAVE_SECONDS, 'close DialogueMenu', 'closed', 'walk 082BF4F0']


def test_a_wrong_speakers_choices_tab_cannot_leave_are_answered(monkeypatch):
    """George Neusbaum's force greet (FO3 MQ04, 2026-12-09) opens in Betty's place with three choices and no
    [Leave]: Tab leaves nothing, so its last row is picked ("Who is Betty?", a Goodbye) and the talk ends; a talk
    still open after the bridge hid it fails the step instead of the case.
    See: docs/fork/fo4_story_tests.md#force-greet-elsewhere
    """
    rows, picked, byes = ['Where am I?', 'And you are...?', 'Who is Betty?'], [], iter([False, True])

    def bye(bridge, rest, front):
        """Tab, closing the menu only after a row was picked."""
        if not next(byes):
            raise talk.CaseFailed('the dialogue menu stayed open')

    monkeypatch.setattr(talk, 'bye', bye)
    monkeypatch.setattr(talk, 'options', lambda bridge: rows)
    monkeypatch.setattr(talk, 'pick', lambda bridge, row, listed: picked.append(listed[row]))
    talk.leave_other(None, lambda: None)
    assert picked == ['Who is Betty?']

    def stays(bridge, ready, seconds):
        """A hidden menu its scene opens again."""
        raise BridgeError('timed out waiting', 'E_TIMEOUT')

    monkeypatch.setattr(talk, 'bye', lambda bridge, rest, front: (_ for _ in ()).throw(talk.CaseFailed('open')))
    monkeypatch.setattr(talk, 'wait_status', stays)
    with pytest.raises(talk.CaseFailed):
        talk.leave_other(SimpleNamespace(request=lambda cmd, text: None), lambda: None)
    assert len(picked) == 1 + talk.ANSWERS


def test_a_box_over_an_open_talk_is_accepted_while_waiting_for_it_to_end(monkeypatch):
    """Broken Steel's start notice (FO3 story, 2026-12-09) came up over Confessor Cromwell's talk and paused it for
    ten minutes: the next talk's wait accepts it, and the paused talk then ends.
    See: docs/fork/fo4_story_tests.md#box-in-talk
    """
    states = iter([['DialogueMenu'], []])
    state = [['DialogueMenu', 'MessageBoxMenu']]
    accepted = []

    def accept(bridge, front):
        """The box taken up: the talk under it goes on."""
        accepted.append(True)
        state[0] = next(states)

    def waited(bridge, ready, seconds):
        """The next status that holds."""
        while not ready({'menus': state[0]}):
            state[0] = next(states)
        return {'menus': state[0]}

    monkeypatch.setattr(talk, 'accept_boxes', accept)
    monkeypatch.setattr(talk, 'wait_status', waited)
    talk.wait_closed(None, lambda: None, 30)
    assert accepted == [True] and state[0] == []


def test_a_dialogue_the_speaker_opened_is_the_talk(monkeypatch):
    """Sunny's own greeting (after the third bottle) is open with her: talk takes it, activating nothing, and the
    player looks at her."""
    sent = []
    monkeypatch.setattr(talk, 'activate', lambda bridge, ref: sent.append(ref))
    monkeypatch.setattr(talk, 'aim', lambda bridge, ref: sent.append('look ' + ref))
    monkeypatch.setattr(talk, 'send', lambda bridge, text: 'IsInDialogueWithPlayer >> 1.00')
    talk.talk(SimpleNamespace(status=lambda: {'menus': ['DialogueMenu']}), '30 08AF2320',
              lambda rest: (30.0, rest.split()[1]), lambda: None)
    assert sent == ['look 08AF2320']


def test_an_open_notice_box_is_accepted_before_talking(monkeypatch):
    """A reputation notice left open (VMS16 stage 100) takes Enter, as a player accepts it."""
    states, keys = iter([['MessageBoxMenu'], ['MessageBoxMenu'], []]), []
    bridge = SimpleNamespace(status=lambda: {'menus': next(states)})
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda scan, **_: keys.append(scan))
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    talk.accept_boxes(bridge, lambda: None)
    assert keys == [talk.hidden_launch.SCAN_ENTER]


class Menu:
    """Our dialogue menu's list as `read` sees it: scrolled to `top`, hidden once a pick is taken."""

    def __init__(self, refusals: int, top: int = 0):
        """A shown list that refuses the first `refusals` picks."""
        self.refusals, self.top, self.picked, self.shown = refusals, top, [], True

    def read(self, bridge, path: str):
        """The movie's value at `path`; `.pick N` picks item N."""
        if '.pick ' in path:
            self.picked.append(int(path.rsplit(' ', 1)[1]))
            self.shown = len(self.picked) <= self.refusals
            return None
        return self.top if path.endswith('.top') else self.shown


def test_choose_picks_through_the_list_and_again_only_when_refused(monkeypatch):
    """No key press: the list's own pick of the item (its top plus the row); a refused pick leaves the list up and
    is tried again, a taken one hides it and ends the step."""
    menu, keys = Menu(refusals=1, top=3), []
    monkeypatch.setattr(talk, 'read', menu.read)
    monkeypatch.setattr(talk, 'options', lambda bridge: ['Hello.', "Yes, ma'am."])
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda scan, **_: keys.append(scan))
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    talk.choose(None, "60 Yes, ma'am.", lambda rest: (60.0, rest.split(' ', 1)[1]))
    assert menu.picked == [4, 4] and keys == []


def test_choose_passes_on_nothing_to_pick_when_a_way_already_ended(monkeypatch):
    """`A || -` with the list hidden after the last pick: no press, no failure; `-` never matches a prompt."""
    keys = []
    monkeypatch.setattr(talk, 'options', lambda bridge: [])
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda scan, **_: keys.append(scan))
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    clock = iter(range(1000))
    monkeypatch.setattr(talk.time, 'time', lambda: next(clock) * 0.5)
    talk.choose(None, '20 Okay. || -', lambda rest: (20.0, rest.split(' ', 1)[1]))
    assert keys == [] and talk.row_of(['Well - maybe.'], '-') == -1


@pytest.mark.parametrize('empty_for, picked, words', [(150, True, 'Yes.'), (300, False, 'Yes.'),
                                                      (25, True, 'Yes. || -')])
def test_choose_counts_from_when_the_menu_lists(monkeypatch, empty_for, picked, words):
    """A menu empty for 150 s (Old World Blues' Think Tank) still gets its 20 s once it lists; one empty past
    EMPTY_WAIT fails. A `-` alternative waits as long: Three Dog's answer ran 20 s before "Rivet City? Where's that?" listed (FO3
    MQ02, 2026-12-09), and the step had already given up.
    """
    clock = [0.0]
    menu = Menu(refusals=0, top=0)
    monkeypatch.setattr(talk, 'read', menu.read)
    monkeypatch.setattr(talk, 'options', lambda bridge: ['Yes.'] if clock[0] >= empty_for else [])
    monkeypatch.setattr(talk.time, 'time', lambda: clock[0])
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    if picked:
        talk.choose(None, '20 ' + words, lambda rest: (20.0, rest.split(' ', 1)[1]))
        assert menu.picked == [0]
    else:
        with pytest.raises(talk.CaseFailed):
            talk.choose(None, '20 ' + words, lambda rest: (20.0, rest.split(' ', 1)[1]))


class Talks:
    """A fake dialogue menu: `lists` by prompt picked ('' first), each pick's rows; a list of None ends the talk."""

    def __init__(self, monkeypatch, lists: dict):
        """Patches the talk's reads, picks and clock."""
        self.lists, self.now, self.clock, self.picked, self.again = lists, '', 0.0, [], []
        monkeypatch.setattr(talk, 'rows_now', lambda bridge: (lists[self.now] or [], lists[self.now] is not None))
        monkeypatch.setattr(talk, 'read', lambda bridge, path: 0)
        monkeypatch.setattr(talk, 'pick', self.pick)
        monkeypatch.setattr(talk, 'close_stray', lambda bridge: None)
        monkeypatch.setattr(talk.time, 'time', lambda: self.clock)
        monkeypatch.setattr(talk.time, 'sleep', self.sleep)

    def sleep(self, seconds: float) -> None:
        """Time passes."""
        self.clock += seconds

    def pick(self, bridge, row: int, rows: list) -> bool:
        """The row taken: its list comes next."""
        self.now = rows[row]
        self.picked.append(rows[row])
        return True

    def reopen(self, ref: str) -> None:
        """The talk opened again."""
        self.again.append(ref)
        self.now = 'again'

    def steer(self, rest: str) -> None:
        """One steer step."""
        talk.steer(None, rest, lambda text: (20.0, text.split(' ', 1)[1]), lambda: None, self.reopen)


def test_steer_walks_an_unexpected_greeting_to_the_wanted_prompt(monkeypatch):
    """Faydra (The Pitt): her first greeting doesn't offer "I want to fight", but a listed reply leads to it. The
    nearest listed guide is picked, each once, though its list comes back."""
    talks = Talks(monkeypatch, {'': ['WHAT GOES ON?', 'WHERE DO I SIGN UP?'],
                                'WHERE DO I SIGN UP?': ['WHAT GOES ON?', 'WHERE DO I SIGN UP?'],
                                'WHAT GOES ON?': ['I WANT TO FIGHT.']})
    talks.steer('20 0A1 I want to fight. >> Where do I sign up? || What goes on?')
    assert talks.picked == ['WHERE DO I SIGN UP?', 'WHAT GOES ON?', 'I WANT TO FIGHT.'] and not talks.again


def test_steer_picks_a_used_guide_that_is_the_only_row(monkeypatch):
    """Moira takes each finished chapter in turn, "I'm taking a break" the only answer to each.
    See: docs/fork/fo4_test_layers_plan.md#lone-row
    """
    talks = Talks(monkeypatch, {'': ['ONE DONE.'], 'ONE DONE.': ['A BREAK.'], 'A BREAK.': ['TWO DONE.', 'BYE.']})
    talks.lists['TWO DONE.'] = ['A BREAK.']
    pick = talks.pick
    talk.pick = lambda bridge, row, rows: (rows == ['A BREAK.'] and 'TWO DONE.' in talks.picked and talks.lists.update(
        {'A BREAK.': ['THREE DONE.']}), pick(bridge, row, rows))[1]
    talks.steer('20 0A1 Three done. >> One done. || Two done. || A break.')
    assert talks.picked == ['ONE DONE.', 'A BREAK.', 'TWO DONE.', 'A BREAK.', 'THREE DONE.'] and not talks.again


def test_steer_talks_again_after_a_goodbye_greeting(monkeypatch):
    """Gustavo only says "Welcome to Tenpenny Tower!": the next talk lists it."""
    talks = Talks(monkeypatch, {'': None, 'again': ['I CAN HELP.']})
    talks.steer('20 0A1 I can help.')
    assert (talks.again, talks.picked) == (['0A1'], ['I CAN HELP.'])


def test_steer_picks_a_guide_again_in_the_next_talk(monkeypatch):
    """Desmond: a notice box ended the talk right after the right pick; opened again, that guide is still there, tried
    after the others."""
    talks = Talks(monkeypatch, {'': ['THE TRIBALS?', 'YOUR STORY?'], 'THE TRIBALS?': None,
                                'again': ['THE TRIBALS?', 'YOUR STORY?'], 'YOUR STORY?': ['THE TRIBALS?']})
    talks.lists['again'] = ['THE TRIBALS?', 'YOUR STORY?']
    reopen = talks.reopen
    talks.reopen = lambda ref: (talks.lists.update({'THE TRIBALS?': ['NO WAY.']}), reopen(ref))
    talks.steer('20 0A1 No way. >> The Tribals? || Your story?')
    assert talks.picked == ['THE TRIBALS?', 'YOUR STORY?', 'THE TRIBALS?', 'NO WAY.']


def test_steer_asks_on_when_no_guide_is_listed(monkeypatch):
    """Colonel Moore's sub-list leads back with "something else"; Mortimer's work question is asked though no guide
    names it. Each question once; statements never; a step that also accepts `-` asks nothing."""
    main = ['ANY WORK?', "LET'S TALK ABOUT YOU.", 'DIE.', '[LEAVE]']
    lists = {'': ['THE NCR?', "LET'S TALK ABOUT SOMETHING ELSE."], "LET'S TALK ABOUT SOMETHING ELSE.": main,
             'ANY WORK?': ['I WILL DO IT.']}
    talks = Talks(monkeypatch, dict(lists))
    talks.steer('20 0A1 I will do it. >> Nothing listed.')
    assert talks.picked == ["LET'S TALK ABOUT SOMETHING ELSE.", 'ANY WORK?', 'I WILL DO IT.']
    talks = Talks(monkeypatch, lists | {'ANY WORK?': main})
    with pytest.raises(talk.CaseFailed):
        talks.steer('20 0A1 I will do it.')
    assert talks.picked == ["LET'S TALK ABOUT SOMETHING ELSE.", 'ANY WORK?']
    talks = Talks(monkeypatch, dict(lists))
    talks.steer('20 0A1 I will do it. || -')
    assert not talks.picked


def test_steer_stops_asking_on(monkeypatch):
    """One way back is taken BACK_MOST times; asking stops at ASKED_MOST."""
    assert talk.ask_on(['SOMETHING ELSE.'], ['something else.'] * talk.BACK_MOST) == (-1, '')
    assert talk.ask_on(['WHY?'], ['a', 'b']) == (0, 'why?')
    assert talk.ask_on(['WHY?'], ['a'] * talk.ASKED_MOST) == (-1, '')


def test_steer_gives_up_naming_the_last_list(monkeypatch):
    """Nothing near the wanted prompt listed: fails with the rows; a talk that keeps ending, after TALK_AGAIN more;
    with `-` wanted too, an ended talk is fine."""
    with pytest.raises(talk.CaseFailed, match='no option "Yes." in .*NO PARTS'):
        Talks(monkeypatch, {'': ['NO PARTS.']}).steer('20 0A1 Yes. >> Maybe.')
    ended = Talks(monkeypatch, {'': None, 'again': None})
    with pytest.raises(talk.CaseFailed):
        ended.steer('20 0A1 Yes.')
    assert len(ended.again) == talk.TALK_AGAIN
    Talks(monkeypatch, {'': None}).steer('20 0A1 Yes. || -')


def test_every_row_pages_through_a_long_list(monkeypatch):
    """Twelve rows, five shown: all twelve, in order."""
    box = {'at': 0, 'top': 0}

    def read(bridge, path):
        """The list's numbers and rows; `.move N` moves the selection, the window as far as it must."""
        key, _, number = path.rpartition(' ')
        if key.endswith('.move'):
            box['at'] = (box['at'] + int(number)) % 12
            box['top'] = min(box['top'], box['at']) if box['at'] < box['top'] + 5 else box['at'] - 4
            return None
        known = {'.0.visible': True, '.count': 12, '.top': box['top'], '.selected': box['at']}
        return next((v for end, v in known.items() if path.endswith(end)),
                    'row %d' % (box['top'] + int(path.split('.')[-2] if path.endswith('.text') else 0)))

    monkeypatch.setattr(talk, 'read', read)
    assert talk.every_row(None) == ['row %d' % i for i in range(12)]


@pytest.mark.parametrize('closes_at, left', [(12.0, True), (1000.0, False)])
def test_bye_counts_from_when_the_menu_lists(monkeypatch, closes_at, left):
    """Butch's lost challenge (2026-12-09): his answer plays 5 s with nothing listed, the list shows for 2 s, then a
    talk opened right after lists nothing until 12 s; the default 6 s count from the list, so bye passes. A menu
    that never closes still fails, once EMPTY_WAIT has run out.
    See: docs/fork/fo4_story_tests.md#bye-waits
    """
    clock = [0.0]
    bridge = SimpleNamespace(status=lambda: {'menus': ['DialogueMenu'] if clock[0] < closes_at else []})
    monkeypatch.setattr(talk, 'options', lambda bridge: ['[Leave]'] if 5 <= clock[0] < 7 else [])
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda scan, **_: None)
    monkeypatch.setattr(talk.time, 'time', lambda: clock[0])
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    if left:
        talk.bye(bridge, '', lambda: None)
    else:
        with pytest.raises(talk.CaseFailed):
            talk.bye(bridge, '', lambda: None)
        assert clock[0] < talk.EMPTY_WAIT + 2 * talk.TALK_RETRY


def test_tab_only_while_the_talk_lists(monkeypatch):
    """Amata's present scene (2026-12-09) lists nothing for 27 s and every Tab opened or shut the Pip-Boy: a talk
    listing nothing gets no Tab, one listing its choices gets one; both count as open.
    See: docs/fork/fo4_story_tests.md#tab-pipboy
    """
    keys, listed = [], iter([[], ['[Leave]']])
    bridge = SimpleNamespace(status=lambda: {'menus': ['DialogueMenu']})
    monkeypatch.setattr(talk, 'options', lambda bridge: next(listed))
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda scan, **_: keys.append(scan))
    assert talk.leave(bridge, lambda: None) and keys == []
    assert talk.leave(bridge, lambda: None) and keys == [talk.hidden_launch.SCANCODES['tab']]


def test_words_match_a_prompt_plainly():
    """Case, spacing, entities and a skill tag don't stop a match."""
    listed = ['[Speech 25] Sure, Butch. &lt;Spit on the sweetroll and give it to him.&gt;', 'Yes,  MA\'AM.']
    assert talk.row_of(listed, "yes, ma'am.") == 1
    assert talk.row_of(listed, 'sure, butch. <spit on the sweetroll') == 0


def test_a_row_number_picks_that_row_once_listed():
    """`#2` is the second row, and nothing until two rows are listed."""
    assert talk.row_of(['Agree.', 'Disagree.'], '#2') == 1
    assert talk.row_of(['Agree.'], '#2') == -1


def test_leave_alone_is_its_own_row_not_every_row():
    """`[Leave]` matches the `[LEAVE]` row, not the first; a skill tag still drops."""
    listed = ['ANYTHING I NEED TO KNOW ABOUT THE G.O.A.T.?', '[LEAVE]']
    assert talk.row_of(listed, '[Leave]') == 1
    assert talk.row_of(['[Speech 30] Trust me.'], 'Trust me.') == 0


def test_a_tag_alone_matches_the_row_it_leads():
    """`[END TUTORIAL]` finds the row that tag leads, not the one without it."""
    listed = ["SURE, I'LL COME WITH YOU.", "[END TUTORIAL] I'VE HAD ENOUGH OF GECKOS FOR ONE DAY."]
    assert talk.row_of(listed, '[END TUTORIAL]') == 1


def test_alternatives_pick_the_first_one_listed():
    """`A || B`: B's row when only B is listed; A's when both are."""
    assert talk.row_of(['Sure.', 'Enough.'], 'Gone. || Enough.') == 1
    assert talk.row_of(['Sure.', 'Enough.'], 'Sure. || Enough.') == 0


def test_no_prompt_holds_the_words():
    """Words no prompt holds give -1."""
    assert talk.row_of(['Thanks, Stanley.'], 'I really have no idea') == -1


@pytest.mark.parametrize('said, value', [('PC Is an Enemy of the faction.', 1.0),
                                         ('PC is not an enemy of this faction.', 0.0),
                                         ('GetActorValue Health >> 520.00', 520.0), ('nothing here', None),
                                         ('GetDetected >> visual 35 sound -20 and light value 50', 1.0),
                                         ('GetDetected >> visual 0 sound 12 and light value 0', 1.0),
                                         ('GetDetected >> visual 0 sound -7 and light value 90', 0.0),
                                         ('is sneaking', 1.0), ('is not sneaking', 0.0),
                                         ('Trudy is bleeding out.', 1.0),
                                         ('Trudy is NOT bleeding out.', 0.0),
                                         ('Is Trespassing Value 1.00', 1.0), ('Is Trespassing Value 0.00', 0.0),
                                         ('GetCombatTarget >> (00000014)', None)])
def test_console_value_reads_numbers_and_sentences(said, value):
    """A number after >>, GetDetected's answer, or a known sentence; else None."""
    assert talk.console_value(said) == value
