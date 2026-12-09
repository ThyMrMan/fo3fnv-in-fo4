"""The story cases' `choose`: which listed prompt a case's words pick; `talk`: activating again until the menu."""
from types import SimpleNamespace

import pytest

from tools.live import fo4_story_talk as talk
from tools.live.game_bridge import BridgeError


def test_talk_activates_again_until_the_dialogue_menu_opens(monkeypatch):
    """No menu open first; a first activation the NPC ignores (busy with a bark) is followed by another, which opens
    the menu."""
    sent, states = [], iter([[], [], ['DialogueMenu']])

    def waited(bridge, ready, seconds):
        """The fake status wait: the next status, or a timeout when it is not the one waited for."""
        state = {'menus': next(states)}
        if not ready(state):
            raise BridgeError('timed out waiting', 'E_TIMEOUT')
        return state

    monkeypatch.setattr(talk, 'activate', lambda bridge, ref, front: sent.append(ref))
    monkeypatch.setattr(talk, 'aim', lambda bridge, ref: sent.append('look ' + ref))
    monkeypatch.setattr(talk, 'wait_status', waited)
    monkeypatch.setattr(talk, 'accept_boxes', lambda bridge, front: None)
    monkeypatch.setattr(talk, 'in_dialogue', lambda bridge, ref: True)
    monkeypatch.setattr(talk, 'approach', lambda bridge, ref, near, front: sent.append('walk %s %d' % (ref, near)))
    talk.talk(SimpleNamespace(status=lambda: {'menus': []}), '60 0002BF4F0', lambda rest: (60.0, rest.split()[1]),
              lambda: None)
    assert sent == ['0002BF4F0', 'walk 0002BF4F0 64', '0002BF4F0', 'look 0002BF4F0']


def test_in_dialogue_reads_the_consoles_text_answer(monkeypatch):
    """FO4's console answers IsInDialogueWithPlayer in words, not `>> 1`."""
    said = iter(['Actor  is in dialogue state with player.', 'Actor  is not in dialogue state with player.'])
    monkeypatch.setattr(talk, 'send', lambda bridge, text: next(said))
    assert talk.in_dialogue(None, '082BF4F0') and not talk.in_dialogue(None, '0870292D')


def test_someone_in_the_way_who_answers_is_left_and_the_player_steps_nearer(monkeypatch):
    """E opens the Overseer's talk (he stands between the player and Mrs. Palmer): the player leaves it, walks
    within TALK_NEAR of her, and presses E again, which opens hers."""
    sent, speakers = [], iter([False] * talk.SPEAKER_CHECKS + [True])
    monkeypatch.setattr(talk, 'activate', lambda bridge, ref, front: sent.append(ref))
    monkeypatch.setattr(talk, 'aim', lambda bridge, ref: sent.append('look ' + ref))
    monkeypatch.setattr(talk, 'wait_status', lambda bridge, ready, seconds: None)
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
    monkeypatch.setattr(talk, 'wait_status', lambda bridge, ready, seconds: sent.append('closed'))
    monkeypatch.setattr(talk, 'approach', lambda bridge, ref, near, front: sent.append('walk %s' % ref))
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    bridge = SimpleNamespace(request=lambda cmd, text: sent.append('%s %s' % (cmd, text)))
    assert not talk.answered(bridge, '082BF4F0', lambda: None)
    assert sent == ['bye %d' % talk.LEAVE_SECONDS, 'close DialogueMenu', 'closed', 'walk 082BF4F0']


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
    states, keys = iter([['MessageBoxMenu'], []]), []
    bridge = SimpleNamespace(status=lambda: {'menus': next(states)})
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', keys.append)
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
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', keys.append)
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    talk.choose(None, "60 Yes, ma'am.", lambda rest: (60.0, rest.split(' ', 1)[1]))
    assert menu.picked == [4, 4] and keys == []


def test_choose_passes_on_nothing_to_pick_when_a_way_already_ended(monkeypatch):
    """`A || -` with the list hidden after the last pick: no press, no failure; `-` never matches a prompt."""
    keys = []
    monkeypatch.setattr(talk, 'options', lambda bridge: [])
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', keys.append)
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: None)
    clock = iter(range(1000))
    monkeypatch.setattr(talk.time, 'time', lambda: next(clock) * 0.5)
    talk.choose(None, '20 Okay. || -', lambda rest: (20.0, rest.split(' ', 1)[1]))
    assert keys == [] and talk.row_of(['Well - maybe.'], '-') == -1


@pytest.mark.parametrize('empty_for, picked', [(25, True), (90, False)])
def test_choose_counts_from_when_the_menu_lists(monkeypatch, empty_for, picked):
    """A menu empty for 25 s (a long greeting) still gets its 20 s once it lists; one empty past EMPTY_WAIT fails."""
    clock = [0.0]
    menu = Menu(refusals=0, top=0)
    monkeypatch.setattr(talk, 'read', menu.read)
    monkeypatch.setattr(talk, 'options', lambda bridge: ['Yes.'] if clock[0] >= empty_for else [])
    monkeypatch.setattr(talk.time, 'time', lambda: clock[0])
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    if picked:
        talk.choose(None, '20 Yes.', lambda rest: (20.0, rest.split(' ', 1)[1]))
        assert menu.picked == [0]
    else:
        with pytest.raises(talk.CaseFailed):
            talk.choose(None, '20 Yes.', lambda rest: (20.0, rest.split(' ', 1)[1]))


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
    monkeypatch.setattr(talk.hidden_launch, 'tap_key', lambda scan: None)
    monkeypatch.setattr(talk.time, 'time', lambda: clock[0])
    monkeypatch.setattr(talk.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    if left:
        talk.bye(bridge, '', lambda: None)
    else:
        with pytest.raises(talk.CaseFailed):
            talk.bye(bridge, '', lambda: None)
        assert clock[0] < talk.EMPTY_WAIT + 2 * talk.TALK_RETRY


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
                                         ('GetActorValue Health >> 520.00', 520.0), ('nothing here', None)])
def test_console_value_reads_numbers_and_sentences(said, value):
    """A number after >>, or a known sentence (GetPCEnemyofFaction's); else None."""
    assert talk.console_value(said) == value
