"""The story cases' dialogue step: `choose` picks a line in our dialogue menu (Cleanroom UI's DialogueMenu movie) by
its prompt's words, through the list's own pick, as a click does.

See: docs/fork/fo4_story_tests.md#cases
"""

import html
import re
import time

from tools.live import hidden_launch
from tools.live.fo4_story_moves import CaseFailed, activate, aim, approach
from tools.live.fo4_test_instance import send, wait_status
from tools.live.game_bridge import Bridge, BridgeError

#: The menu's list box (in its Question holder) and its rows (crui ScrollList: count, top; fields named 0, 1...).
LIST = 'FadeHolder_mc.Question.0'
ROWS = LIST + '.0'
#: The rows the list shows at once (DialogueMenu.ROWS), each picked by its number key from the top shown.
ROW_KEYS = 5
#: Bridge errors while the menu is closed, loading, or not yet built its list: choose keeps waiting.
NOT_YET = ('E_NOMENU', 'E_LOADING', 'E_NOPATH')
#: Seconds `talk` waits for the dialogue menu before activating the NPC again.
TALK_RETRY = 6
#: Units from an NPC `talk` steps to after someone standing in the way answered E.
TALK_NEAR = 64
#: Seconds Tab gets to leave a talk the wrong speaker opened, and the hidden menu to close after.
LEAVE_SECONDS = 20
#: Half-second checks that the NPC `talk` activated is the one talking before taking it as someone else.
SPEAKER_CHECKS = 4
#: Seconds `choose` waits for its row press to hide the list before pressing again.
PRESS_WAIT = 3
#: Rounds of Enter and E `talk` presses on an open message box before it fails.
BOX_TRIES = 3
#: Seconds `choose` holds its countdown while the menu lists nothing (the NPC still speaking its greeting).
EMPTY_WAIT = 60
#: A `choose` alternative: nothing to pick is fine (another way of the talk already ended at an earlier pick).
NOTHING = '-'
#: Console sentences of queries printing no `>> value` (IsInCombat, IsInDialogueWithPlayer, GetPCEnemyofFaction).
SENTENCES = ((' is not in combat', 0.0), (' is in combat', 1.0),
             (' is not in dialogue state', 0.0), (' is in dialogue state', 1.0),
             ('PC is not an enemy of this faction', 0.0), ('PC Is an Enemy of the faction', 1.0))


def console_value(said: str):
    """A console answer's number after `>>`, or its sentence's (SENTENCES); None."""
    if '>>' in said:
        return float(said.rsplit('>>', 1)[1].split()[0])
    return next((value for words, value in SENTENCES if words in said), None)


def spaced(text: str) -> str:
    """`text` decoded, lower case, single spaces."""
    return ' '.join(html.unescape(text).lower().split())


def plain(text: str) -> str:
    """`text` spaced, a [tag] before words dropped."""
    return spaced(re.sub(r'^\[[^\]]*\]\s*(?=\S)', '', text))


def holds(text: str, wanted: str) -> bool:
    """Whether prompt `text` holds plain `wanted`, with or without its [tag]."""
    return wanted in plain(text) or wanted in spaced(text)


def read(bridge: Bridge, path: str):
    """The dialogue menu movie's value at `path`."""
    return bridge.request('invoke', text='DialogueMenu ' + path).get('result')


def options(bridge: Bridge) -> list:
    """The rows the dialogue menu's list shows now, as drawn ([] while it is hidden)."""
    if not read(bridge, LIST + '.visible'):
        return []
    shown = int(read(bridge, ROWS + '.count')) - int(read(bridge, ROWS + '.top'))
    return [str(read(bridge, '%s.%d.text' % (ROWS, i))) for i in range(min(shown, ROW_KEYS))]


def row_of(listed: list, words: str) -> int:
    """The shown row whose prompt holds `words` (compared plain), or row N for `#N`; with `A || B`, the first
    alternative that is listed; -1 when none."""
    if re.fullmatch(r'#\d+', words.strip()):
        row = int(words.strip()[1:]) - 1
        return row if row < len(listed) else -1
    for wanted in map(plain, words.split(' || ')):
        row = next((i for i, text in enumerate(listed) if holds(text, wanted)), -1) if wanted != NOTHING else -1
        if row >= 0:
            return row
    return -1


def accept_boxes(bridge: Bridge, front) -> None:
    """Accepts any open message box (a notice, such as a reputation change) with Enter, then E, as a player does
    before talking on; fails when neither closes it."""
    for scan in (hidden_launch.SCAN_ENTER, hidden_launch.SCANCODES['e']) * BOX_TRIES:
        if 'MessageBoxMenu' not in bridge.status()['menus']:
            return
        front()
        hidden_launch.tap_key(scan)
        time.sleep(1)
    if 'MessageBoxMenu' in bridge.status()['menus']:
        raise CaseFailed('a message box stayed open')


def in_dialogue(bridge: Bridge, ref: str) -> bool:
    """Whether `ref` is in dialogue with the player now."""
    return console_value(send(bridge, '%s.IsInDialogueWithPlayer' % ref)) == 1


def talk(bridge: Bridge, rest: str, timed, front) -> None:
    """`[seconds] <ref>`: a dialogue the ref opened itself (a force greet) is the talk; else once no dialogue menu
    is open, the player activates the ref until the dialogue menu opens, again every TALK_RETRY seconds (an NPC
    still busy with a bark); a message box meanwhile is accepted first (accept_boxes). The player looks at the
    ref (aim) before each E and once the talk is open: FO4 lists choices only while facing the speaker.
    See: docs/fork/fo4_test_layers_plan.md#objective-fallback
    See: docs/fork/fo4_pipeline.md#psych-test-no-choices
    """
    seconds, target = timed(rest)
    deadline = time.time() + seconds
    if 'DialogueMenu' in bridge.status()['menus'] and in_dialogue(bridge, target):
        aim(bridge, target)
        return
    try:
        wait_status(bridge, lambda s: 'DialogueMenu' not in s['menus'], seconds)
    except BridgeError as err:
        raise CaseFailed('another conversation stayed open: %s' % err) from err
    while True:
        accept_boxes(bridge, front)
        activate(bridge, target, front)
        try:
            wait_status(bridge, lambda s: 'DialogueMenu' in s['menus'], min(TALK_RETRY, deadline - time.time()))
        except BridgeError as err:
            if err.code != 'E_TIMEOUT' or time.time() >= deadline:
                raise CaseFailed('no dialogue menu from %s: %s%s' % (target, err, fighting(bridge, target))) from err
            step_nearer(bridge, target, front)
            continue
        if answered(bridge, target, front):
            aim(bridge, target)
            return
        if time.time() >= deadline:
            raise CaseFailed('E kept opening a talk with someone other than %s' % target)


def fighting(bridge: Bridge, target: str) -> str:
    """`; in combat: <who>`: the target or player in combat; '' when neither is.
    See: docs/fork/fo4_test_layers_plan.md#world-events
    """
    busy = [who for who in (target, 'player') if console_value(send(bridge, '%s.IsInCombat' % who)) == 1]
    return '; in combat: %s' % ', '.join(busy) if busy else ''


def step_nearer(bridge: Bridge, target: str, front) -> None:
    """The player walks toward `target`, within TALK_NEAR if the way allows."""
    approach(bridge, target, TALK_NEAR, front)


def answered(bridge: Bridge, target: str, front) -> bool:
    """Whether the talk that opened is `target`'s; when someone standing in the way answered instead, the player
    leaves that talk (bye) and steps within TALK_NEAR of the target."""
    for _ in range(SPEAKER_CHECKS):
        if in_dialogue(bridge, target):
            return True
        time.sleep(0.5)
    print('    someone else answered E: stepping nearer %s' % target, flush=True)
    leave_other(bridge, front)
    step_nearer(bridge, target, front)
    return False


def leave_other(bridge: Bridge, front) -> None:
    """Leaves a talk the wrong speaker opened: Tab for LEAVE_SECONDS (their line may still play), then the menu hidden
    through the bridge, as a talk whose scene keeps it open (D78) needs."""
    try:
        bye(bridge, str(LEAVE_SECONDS), front)
    except CaseFailed:
        print('    Tab left it open: hiding the dialogue menu', flush=True)
        bridge.request('close', text='DialogueMenu')
        wait_status(bridge, lambda s: 'DialogueMenu' not in s['menus'], LEAVE_SECONDS)


def choose(bridge: Bridge, rest: str, timed, boxes=lambda: None) -> None:
    """`[seconds] <words>`: waits for a listed prompt holding the words, scrolling a longer list down a row at a time
    as the Down key does, then picks it (pick); fails naming what was listed, unless NOTHING is an alternative.
    Without NOTHING, the seconds count from when the open menu lists something (at most EMPTY_WAIT more).
    Each check first calls `boxes` (a box taken up, the speaker faced again).
    See: docs/fork/fo4_story_tests.md#checked-steps
    """
    seconds, words = timed(rest)
    start, listed, empty_ok = time.time(), [], NOTHING in words.split(' || ')
    deadline = start + seconds
    while time.time() <= deadline:
        boxes()
        closed = False
        try:
            listed = options(bridge)
            row = row_of(listed, words)
            if row < 0 and listed and int(read(bridge, ROWS + '.count')) > ROW_KEYS:
                read(bridge, ROWS + '.move 1')
        except BridgeError as err:
            if err.code not in NOT_YET:
                raise CaseFailed(str(err)) from err
            row, closed = -1, err.code == 'E_NOMENU'
        if not (listed or closed or empty_ok) and time.time() < start + EMPTY_WAIT:
            deadline = time.time() + seconds
        if row >= 0 and pick(bridge, row, listed):
            return
        time.sleep(0.5)
    if empty_ok:
        print('    nothing picked: another way already ended', flush=True)
        return
    raise CaseFailed('no option "%s" in %s' % (words, listed))


def bye(bridge: Bridge, rest: str, front) -> None:
    """`[seconds]`: the player leaves the talk with Tab, again every PRESS_WAIT seconds, until no dialogue menu is
    open (default TALK_RETRY seconds). As `choose`'s, the seconds count from when the open menu lists something (at
    most EMPTY_WAIT more): Tab does nothing while the NPC's answer, or a line of a talk opened right after, plays.
    See: docs/fork/fo4_story_tests.md#bye-waits
    """
    seconds = float(rest) if rest.strip() else TALK_RETRY
    start = time.time()
    deadline = start + seconds
    while leave(bridge, front):
        if not listing(bridge) and time.time() < start + EMPTY_WAIT:
            deadline = time.time() + seconds
        if time.time() > deadline:
            raise CaseFailed('the dialogue menu stayed open')
        time.sleep(PRESS_WAIT)


def listing(bridge: Bridge) -> bool:
    """Whether the open dialogue menu lists options now; False while it is hidden, closed or not built yet."""
    try:
        return bool(options(bridge))
    except BridgeError as err:
        if err.code not in NOT_YET:
            raise CaseFailed(str(err)) from err
        return False


def leave(bridge: Bridge, front) -> bool:
    """Presses Tab once in an open talk, as a player leaving it; whether a dialogue menu was open."""
    if 'DialogueMenu' not in bridge.status()['menus']:
        return False
    front()
    hidden_launch.tap_key(hidden_launch.SCANCODES['tab'])
    return True


def pick(bridge: Bridge, row: int, listed: list) -> bool:
    """Picks shown `row` through the list's own pick (ScrollList.pick, as a click), no key press; True once the
    menu took it, which hides the list, else False: it refused and nothing happened, so `choose` may pick again.
    See: docs/fork/fo4_story_tests.md#checked-steps
    """
    print('    choose row %d of %s' % (row + 1, listed), flush=True)
    try:
        read(bridge, '%s.pick %d' % (ROWS, int(read(bridge, ROWS + '.top')) + row))
        if read(bridge, LIST + '.visible'):
            print('    the menu refused the pick', flush=True)
            return False
    except BridgeError as err:
        if err.code not in NOT_YET:
            raise CaseFailed(str(err)) from err
    return True
