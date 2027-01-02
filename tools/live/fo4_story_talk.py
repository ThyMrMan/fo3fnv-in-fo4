"""The story cases' dialogue steps: `choose` picks a line in our dialogue menu (Cleanroom UI's DialogueMenu movie) by
its prompt's words, through the list's own pick, as a click does; `steer` picks on until a wanted line is picked.

See: docs/fork/fo4_story_tests.md#cases
"""

import html
import itertools
import re
import time

from tools.live import hidden_launch
from tools.live.fo4_story_moves import ACTIVATE, CaseFailed, activate, aim, approach
from tools.live.fo4_test_instance import send, wait_status
from tools.live.game_bridge import Bridge, BridgeError

#: The menu's list box (in its Question holder) and its rows (crui ScrollList: count, top; fields named 0, 1...).
LIST = 'FadeHolder_mc.Question.0'
ROWS = LIST + '.0'
#: The layer the menu draws a row in, by its same name, when its skill check fails (tinted apart from the list).
FAILED_ROWS = 'FadeHolder_mc.Negative.0'
#: The rows the list shows at once (DialogueMenu.ROWS), each picked by its number key from the top shown.
ROW_KEYS = 5
#: Bridge errors while the menu is closed, loading, or not yet built its list: choose keeps waiting.
NOT_YET = ('E_NOMENU', 'E_LOADING', 'E_NOPATH')
#: Seconds `talk` waits for the dialogue menu before activating the NPC again.
TALK_RETRY = 6
#: E presses `talk` gives an NPC at least, however long aiming and walking took.
PRESSES = 3
#: Units from an NPC `talk` steps to after someone standing in the way answered E.
TALK_NEAR = 64
#: Seconds Tab gets to leave a talk the wrong speaker opened, and the hidden menu to close after.
LEAVE_SECONDS = 20
#: Rows a talk the wrong speaker opened gets answered with when Tab can't leave it (its choices offer no [Leave]).
ANSWERS = 3
#: The menu of a message box, which pauses the game (and a talk under it) until it is accepted.
BOX = 'MessageBoxMenu'
#: New Vegas's companion wheel, which a teammate opens in place of a talk, and the key of its Talk To button.
WHEEL, WHEEL_TALK = 'f3nv_companionwheel', '5'
#: Our level-up menu, which opens on a level gained once no conversation is open, and holds the player still.
LEVEL_UP = 'CRUI_LevelUp'
#: Seconds the level-up menu gets before each Back: one just opened ignores it.
LEVEL_UP_WAIT = 2
#: Half-second checks that the NPC `talk` activated is the one talking before taking it as someone else.
SPEAKER_CHECKS = 4
#: Seconds `choose` waits for its row press to hide the list before pressing again.
PRESS_WAIT = 3
#: Rounds of Enter and E `talk` presses on an open message box before it fails.
BOX_TRIES = 3
#: Seconds `choose` holds its countdown while the menu lists nothing (the Think Tank talks 150 s before a choice).
EMPTY_WAIT = 240
#: A `choose` alternative: nothing to pick is fine (another way of the talk already ended at an earlier pick).
NOTHING = '-'
#: What parts `steer`'s wanted prompts from the guides leading to them.
GUIDES = ' >> '
#: Times `steer` opens the talk again after it ended before a wanted prompt was picked.
TALK_AGAIN = 2
#: A row (plain) that leads back from a sub-list to the speaker's main one, and one that asks something.
BACK, ASKS = re.compile(r'something else|other questions'), re.compile(r'\?$|\bquestions\b|^tell me')
#: Picks a `steer` has made when it stops asking on by itself, and times it takes the same way back.
ASKED_MOST, BACK_MOST = 12, 3
#: Seconds without a dialogue menu before `steer` takes the talk as over (one line's menu closes as the next opens).
ENDED_SECONDS = 3
#: Menus an E that missed the speaker (a container in reach) or a trade option opens, which hold the talk up.
STRAY = ('ContainerMenu',)
#: What keeps a speaker from answering at all, and the console query telling it.
ABSENT = (('dead', 'GetDead'), ('disabled', 'GetDisabled'))
#: Console sentences of queries printing no `>> value` (IsInCombat, IsSneaking, GetPCEnemyofFaction...).
SENTENCES = ((' is not in combat', 0.0), (' is in combat', 1.0),
             ('is not sneaking', 0.0), ('is sneaking', 1.0),
             (' is NOT bleeding out', 0.0), (' is bleeding out', 1.0),
             (' is not in dialogue state', 0.0), (' is in dialogue state', 1.0),
             ('PC is not an enemy of this faction', 0.0), ('PC Is an Enemy of the faction', 1.0))
#: What GetDetected prints: its answer (Fallout4.exe 0x59ba80) is yes when the sight or the sound value is above 0.
DETECTED = re.compile(r'>> visual (-?\d+) sound (-?\d+)')
#: The number a query prints right after `>>`.
NUMBER = re.compile(r'>>\s*(-?\d+(?:\.\d+)?)')
#: The number a query prints as `<words> Value <number>` instead (IsTrespassing: 'Is Trespassing Value 1.00').
NAMED_VALUE = re.compile(r'\bValue\s+(-?\d+(?:\.\d+)?)\s*$', re.MULTILINE | re.IGNORECASE)


def console_value(said: str):
    """A console answer's number (the last NUMBER, else NAMED_VALUE), GetDetected's 0 or 1 (DETECTED), or its
    sentence's (SENTENCES); None."""
    seen, numbers = DETECTED.search(said), NUMBER.findall(said) or NAMED_VALUE.findall(said)
    if seen:
        return float(max(map(int, seen.groups())) > 0)
    if numbers:
        return float(numbers[-1])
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
    return [row_text(bridge, i) for i in range(min(shown, ROW_KEYS))]


def row_text(bridge: Bridge, row: int) -> str:
    """Shown `row`'s text, from the list or, for one whose skill check fails, from FAILED_ROWS: the bridge answers a
    name the list lacks with the field at that index, so the field's own name decides.
    See: docs/fork/fo4_story_tests.md#failed-check-rows
    """
    try:
        listed = str(read(bridge, '%s.%d.name' % (ROWS, row))) == str(row)
    except BridgeError as err:
        if err.code != 'E_NOPATH':
            raise
        listed = False
    return str(read(bridge, '%s.%d.text' % (ROWS if listed else FAILED_ROWS, row)))


def matching(listed: list, wanted: str) -> int:
    """The row that is plain `wanted`, else the first holding it; -1 for none."""
    return next((i for same in (lambda t: wanted in (plain(t), spaced(t)), lambda t: holds(t, wanted))
                 for i, text in enumerate(listed) if same(text)), -1)


def row_of(listed: list, words: str) -> int:
    """The shown row whose prompt holds `words` (compared plain), or row N for `#N`; with `A || B`, the first
    alternative that is listed; -1 when none."""
    if re.fullmatch(r'#\d+', words.strip()):
        row = int(words.strip()[1:]) - 1
        return row if row < len(listed) else -1
    for wanted in map(plain, words.split(' || ')):
        row = matching(listed, wanted) if wanted != NOTHING else -1
        if row >= 0:
            return row
    return -1


def leave_level_up(bridge: Bridge) -> None:
    """Leaves our level-up menu when it is up (Back every LEVEL_UP_WAIT seconds: its points kept for later), as a
    player does before talking on; fails when it stays open LEAVE_SECONDS. Does nothing while the game loads.
    See: docs/fork/fo4_story_tests.md#level-up-in-route
    """
    deadline = time.time() + LEAVE_SECONDS
    try:
        while LEVEL_UP in bridge.status()['menus']:
            if time.time() > deadline:
                raise CaseFailed('the level-up menu stayed open')
            print('    leaving the level-up menu', flush=True)
            time.sleep(LEVEL_UP_WAIT)
            bridge.request('invoke', text='%s ProcessUserEvent Cancel 0' % LEVEL_UP)
            time.sleep(0.5)
    except BridgeError as err:
        if err.code not in ('E_NOMENU', 'E_LOADING'):
            raise


def accept_boxes(bridge: Bridge, front) -> None:
    """Leaves our level-up menu (leave_level_up), then accepts any open message box (a notice, such as a reputation
    change) with Enter, then E, as a player does before talking on; fails when neither closes it."""
    leave_level_up(bridge)
    for scan in (hidden_launch.SCAN_ENTER, hidden_launch.SCANCODES['e']) * BOX_TRIES:
        if BOX not in bridge.status()['menus']:
            return
        front()
        hidden_launch.tap_key(scan, tick=getattr(bridge, 'status', None))
        time.sleep(1)
    if BOX in bridge.status()['menus']:
        raise CaseFailed('a message box stayed open')


def wait_closed(bridge: Bridge, front, seconds: float) -> None:
    """Waits up to `seconds` for no dialogue menu to be open, accepting a message box up over a talk (accept_boxes)
    as a player does: the box pauses the game, and the talk under it never ends.
    See: docs/fork/fo4_story_tests.md#box-in-talk
    """
    deadline = time.time() + seconds
    while 'DialogueMenu' in wait_status(bridge, lambda s: 'DialogueMenu' not in s['menus'] or BOX in s['menus'],
                                        max(0.0, deadline - time.time()))['menus']:
        accept_boxes(bridge, front)


def in_dialogue(bridge: Bridge, ref: str) -> bool:
    """Whether `ref` is in dialogue with the player now."""
    return console_value(send(bridge, '%s.IsInDialogueWithPlayer' % ref)) == 1


def talk(bridge: Bridge, rest: str, timed, front) -> None:
    """`[seconds] <ref> [name]`: a dialogue the ref opened itself (a force greet) is the talk; else once no dialogue
    menu is open, the player activates the ref (its prompt holding `name`) until the menu opens (await_menu), for the
    seconds and at least PRESSES times, stepping nearer after no prompt, and looks at the ref once it is open.
    See: docs/fork/fo4_test_layers_plan.md#presses
    See: docs/fork/fo4_pipeline.md#psych-test-no-choices
    """
    seconds, named = timed(rest)
    target, deadline = named.split()[0], time.time() + seconds
    if 'DialogueMenu' in bridge.status()['menus'] and in_dialogue(bridge, target):
        aim(bridge, target)
        return
    try:
        wait_closed(bridge, front, seconds)
    except BridgeError as err:
        raise CaseFailed('another conversation stayed open: %s' % err) from err
    before = bridge.status().get('scene')
    for press in itertools.count(1):
        accept_boxes(bridge, front)
        close_stray(bridge)
        seen = activate(bridge, named, front, lambda: 'DialogueMenu' in bridge.status()['menus'])
        try:
            await_menu(bridge, front)
        except BridgeError as err:
            if err.code != 'E_TIMEOUT' or press >= PRESSES and time.time() >= deadline:
                raise CaseFailed('no dialogue menu from %s: %s%s' % (target, err, state(bridge, target))) from err
            stop_hung(bridge, before)
            if not seen.startswith(ACTIVATE):
                step_nearer(bridge, target, front)
            continue
        if answered(bridge, target, front):
            aim(bridge, target)
            return
        if time.time() >= deadline:
            raise CaseFailed('E kept opening a talk with someone other than %s' % target)


def await_menu(bridge: Bridge, front) -> None:
    """Waits TALK_RETRY seconds for the dialogue menu after an E. When a message box comes up instead it is accepted,
    and a teammate's companion wheel gets its Talk To key; then the wait starts over.
    See: docs/fork/fo4_test_layers_plan.md#presses
    """
    menus = wait_status(bridge, lambda s: 'DialogueMenu' in s['menus'] or BOX in s['menus'] or wheel_up(s['menus']),
                        TALK_RETRY)['menus']
    if 'DialogueMenu' in menus:
        return
    if wheel_up(menus):
        front()
        hidden_launch.tap_key(hidden_launch.SCANCODES[WHEEL_TALK], tick=getattr(bridge, 'status', None))
    accept_boxes(bridge, front)
    wait_status(bridge, lambda s: 'DialogueMenu' in s['menus'], TALK_RETRY)


def wheel_up(menus: list) -> bool:
    """Whether the companion wheel is open, in whatever case the game names it."""
    return WHEEL in map(str.lower, menus)


def close_stray(bridge: Bridge) -> None:
    """Closes each STRAY menu open (an earlier E's, a companion's trade window), so the talk goes on.
    See: docs/fork/fo4_story_tests.md#greeted-while-aiming
    See: docs/fork/fo4_story_tests.md#trade-in-talk
    """
    for menu in STRAY:
        if menu in bridge.status()['menus']:
            print('    closing %s' % menu, flush=True)
            bridge.request('close', text=menu)


def state(bridge: Bridge, target: str) -> str:
    """Why no talk opened, as far as the console tells: `; dead`, `; disabled`, `; in combat: <who>`; else ''.
    See: docs/fork/fo4_test_layers_plan.md#world-events
    """
    gone = ''.join('; ' + word for word, query in ABSENT if console_value(send(bridge, '%s.%s' % (target, query))) == 1)
    busy = [who for who in (target, 'player') if console_value(send(bridge, '%s.IsInCombat' % who)) == 1]
    return gone + ('; in combat: %s' % ', '.join(busy) if busy else '')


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


def stop_hung(bridge: Bridge, scene: str) -> None:
    """Stops `scene`, which held the player before an E that opened nothing, when it still does: a talk cut off by a
    jump waits for its answer for good, and no other opens until it ends.
    See: docs/fork/fo4_story_tests.md#cut-off-talk
    """
    if scene and bridge.status().get('scene') == scene:
        print('    HUNG TALK: stopping scene %s, which still holds the player' % scene, flush=True)
        send(bridge, 'stopscene %s' % scene)


def leave_first(bridge: Bridge, target: str, front) -> None:
    """Leaves an open talk (leave_other) before the player jumps to `target`, unless it is the target's own.
    See: docs/fork/fo4_story_tests.md#cut-off-talk
    """
    if 'DialogueMenu' in bridge.status()['menus'] and not in_dialogue(bridge, target):
        print('    leaving the open talk before the jump', flush=True)
        leave_other(bridge, front)


def leave_other(bridge: Bridge, front) -> None:
    """Leaves a talk the wrong speaker opened: Tab for LEAVE_SECONDS (their line may still play); choices Tab can't
    leave (a force greet's, no [Leave]) are answered with the last row, where [Leave] sits when offered, as a player
    must, up to ANSWERS times; then the menu hidden through the bridge (D78). A talk still open fails the step.
    See: docs/fork/fo4_story_tests.md#force-greet-elsewhere
    """
    for answers in range(ANSWERS + 1):
        try:
            return bye(bridge, str(LEAVE_SECONDS), front)
        except CaseFailed:
            rows = [] if answers == ANSWERS else shown_rows(bridge)
            if not rows:
                break
            print('    Tab left it open: answering it', flush=True)
            pick(bridge, len(rows) - 1, rows)
    print('    Tab left it open: hiding the dialogue menu', flush=True)
    bridge.request('close', text='DialogueMenu')
    try:
        wait_status(bridge, lambda s: 'DialogueMenu' not in s['menus'], LEAVE_SECONDS)
    except BridgeError as err:
        raise CaseFailed('a talk someone else opened stayed open: %s' % err) from err


def choose(bridge: Bridge, rest: str, timed, boxes=lambda: None) -> None:
    """`[seconds] <words>`: waits for a listed prompt holding the words, scrolling a longer list down a row at a time
    as the Down key does, then picks it (pick); fails naming what was listed, unless NOTHING is an alternative.
    The seconds count from when the open menu lists something (at most EMPTY_WAIT more), NOTHING or not: a talk
    listing nothing has its NPC's answer still playing. Each check first calls `boxes`.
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
        if not (listed or closed) and time.time() < start + EMPTY_WAIT:
            deadline = time.time() + seconds
        if row >= 0 and pick(bridge, row, listed):
            return
        time.sleep(0.5)
    if empty_ok:
        print('    nothing picked: another way already ended', flush=True)
        return
    raise CaseFailed('no option "%s" in %s' % (words, listed))


def every_row(bridge: Bridge) -> list:
    """All the rows the dialogue menu lists, a longer list paged through by moving its selection ([] while hidden)."""
    rows = options(bridge)
    count = int(read(bridge, ROWS + '.count')) if rows else 0
    if count <= ROW_KEYS:
        return rows
    rows = []
    for last in [0, *range(ROW_KEYS - 1, count - 1, ROW_KEYS), count - 1]:
        read(bridge, '%s.move %d' % (ROWS, last - int(read(bridge, ROWS + '.selected'))))
        rows = rows[:int(read(bridge, ROWS + '.top'))] + options(bridge)
    return rows


def ask_on(listed: list, asked: list) -> tuple:
    """(row, words) a player without a guide would pick: the way back to the main list, else a question not in
    `asked` (the plain rows picked so far); (-1, '') for none, or after ASKED_MOST picks.
    See: docs/fork/fo4_test_layers_plan.md#asks-on
    """
    texts = list(map(plain, listed)) if len(asked) < ASKED_MOST else []
    back = [i for i, text in enumerate(texts) if BACK.search(text) and asked.count(text) < BACK_MOST]
    new = [i for i, text in enumerate(texts) if ASKS.search(text) and text not in asked]
    return next(((i, texts[i]) for i in back + new), (-1, ''))


def next_pick(listed: list, goals: list, guides: list, asked: list) -> tuple:
    """(row, words) of the first listed of `goals`, then `guides`, else ask_on's."""
    return next(((row, words) for words in goals + guides
                 for row in [matching(listed, plain(words))] if row >= 0), None) or ask_on(listed, asked)


def steer_parts(text: str) -> tuple:
    """(ref, [wanted prompts], [guides]) of a `steer` step without its seconds."""
    target, _, text = text.partition(' ')
    goals, guides = ([p for p in part.split(' || ') if p] for part in (text + GUIDES).split(GUIDES)[:2])
    return target, goals, guides


def rows_now(bridge: Bridge) -> tuple:
    """(every_row(), whether a dialogue menu is open); [] while it is hidden, closed or not built yet."""
    try:
        return every_row(bridge), True
    except BridgeError as err:
        if err.code not in NOT_YET:
            raise CaseFailed(str(err)) from err
        return [], err.code != 'E_NOMENU'


def steer(bridge: Bridge, rest: str, timed, each, again) -> None:
    """`[seconds] <ref> <wanted || ...> >> <guides || ...>`: picks a wanted prompt once one is listed, else the first
    listed guide (nearest first), each once a talk unless it is the only row, else asks on (ask_on). A talk that ends
    first is opened again (`again(ref)`, TALK_AGAIN times), the guide picked last now tried last. The seconds count,
    as `choose`'s, from each list shown. With NOTHING wanted too, an ended talk or a list offering none is fine.
    See: docs/fork/fo4_test_layers_plan.md#steer
    """
    seconds, text = timed(rest)
    target, goals, guides = steer_parts(text)
    optional, goals, every, last = NOTHING in goals, [p for p in goals if p != NOTHING], guides, ''
    start = seen = time.time()
    deadline, listed, talks, asked = start + seconds, [], TALK_AGAIN, [NOTHING] * ASKED_MOST if optional else []
    while time.time() <= deadline:
        each()
        now, (rows, is_open) = time.time(), rows_now(bridge)
        seen = now if is_open else seen
        row, words = next_pick(rows, goals, every if len(rows) == 1 else guides, asked)
        if row >= 0 and pick(bridge, row - int(read(bridge, ROWS + '.top')), rows):
            if words in goals:
                return
            guides, last = [p for p in guides if plain(p) != plain(words)], words
            asked.append(plain(rows[row]))
            start = now
        if row >= 0 or not rows and now < start + EMPTY_WAIT:
            deadline = now + seconds
        if not rows:
            close_stray(bridge)
        listed = rows or listed
        if now - seen >= ENDED_SECONDS:
            if optional or not talks:
                break
            print('    the talk ended first: talking again', flush=True)
            again(target)
            talks, start = talks - 1, time.time()
            guides = sorted(every, key=lambda p: plain(p) == plain(last))
            seen, deadline = start, start + seconds
        time.sleep(0.5)
    if optional:
        print('    nothing picked: another way already ended', flush=True)
        return
    raise CaseFailed('no option "%s" in %s' % (' || '.join(goals), listed))


def bye(bridge: Bridge, rest: str, front) -> None:
    """`[seconds]`: the player leaves the talk with Tab (leave), again every PRESS_WAIT seconds, until no dialogue
    menu is open (default TALK_RETRY seconds), first accepting a message box over it (accept_boxes). As `choose`'s,
    the seconds count from when the open menu lists something (at most EMPTY_WAIT more): Tab can't leave while the
    NPC's answer, or a talk opened right after, plays.
    See: docs/fork/fo4_story_tests.md#bye-waits
    """
    seconds = float(rest) if rest.strip() else TALK_RETRY
    start = time.time()
    deadline = start + seconds
    accept_boxes(bridge, front)
    while leave(bridge, front):
        if not listing(bridge) and time.time() < start + EMPTY_WAIT:
            deadline = time.time() + seconds
        if time.time() > deadline:
            raise CaseFailed('the dialogue menu stayed open')
        time.sleep(PRESS_WAIT)
        close_stray(bridge)
        accept_boxes(bridge, front)


def shown_rows(bridge: Bridge) -> list:
    """The rows the open dialogue menu lists now (options); [] while it is hidden, closed or not built yet."""
    try:
        return options(bridge)
    except BridgeError as err:
        if err.code not in NOT_YET:
            raise CaseFailed(str(err)) from err
        return []


def listing(bridge: Bridge) -> bool:
    """Whether the open dialogue menu lists options now (shown_rows)."""
    return bool(shown_rows(bridge))


def leave(bridge: Bridge, front) -> bool:
    """Presses Tab once in an open talk that lists its choices, as a player leaving it; whether a dialogue menu was
    open. A talk listing nothing gets no Tab: there the key opens or shuts the Pip-Boy, which pauses the game.
    See: docs/fork/fo4_story_tests.md#tab-pipboy
    """
    if 'DialogueMenu' not in bridge.status()['menus']:
        return False
    if listing(bridge):
        front()
        hidden_launch.tap_key(hidden_launch.SCANCODES['tab'], tick=getattr(bridge, 'status', None))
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
