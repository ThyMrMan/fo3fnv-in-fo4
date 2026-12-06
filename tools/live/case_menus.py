"""Story-case steps for the game's own menus, in one wording for every game: `newgame`, `movie`, `name`,
`appearance`, `special`, `tags`, `traits`. Each game's runner turns one into its own steps, so one case file
drives both Fallout 4 and the original game.

    newgame                    # start a new game (Fallout 4: the creation case already did)
    movie                      # skip the movie that plays (New Vegas: it plays out)
    name Courier               # the name box (Fallout 4 names on the SPECIAL card)
    appearance                 # the race and face menu, as it opens (Fallout 4: the creation case did it)
    special Strength 5 Courier # raise one SPECIAL stat N times on the card, then Done
    tags                       # the tag menu, keeping the skills the game suggested
    traits                     # the trait menu, with no trait
    traits only ttw            # a menu only that game opens (ttw, falloutnv, fallout3, fallout4); none elsewhere
    terminal 3 Open Overseer's Tunnel   # the open terminal's entry: its row from 0 (Fallout 4), its text
    logoff                     # leave the terminal

See: docs/fork/fo4_story_tests.md#menu-verbs
"""
import re

#: A menu step's `only <game>`: the step runs in that game alone.
ONLY = re.compile(r'^only (\w+)\s*')
#: The menu verbs.
VERBS = ('newgame', 'movie', 'name', 'appearance', 'special', 'tags', 'traits', 'terminal', 'logoff')
#: New Vegas's terminal menu (ComputersMenu) and an entry's click (`@`: the entry's own tile, then its prompt).
NV_TERMINAL, NV_ENTRY = 1057, '@> '
#: Seconds a terminal's header takes to type out before its entries take input.
TERMINAL_WAIT = 5
#: The SPECIAL stats in the card's order.
STATS = ('strength', 'perception', 'endurance', 'charisma', 'intelligence', 'agility', 'luck')
#: The recorded games with New Vegas's menus: New Vegas and Tale of Two Wastelands, which runs on its engine.
NV_MENUS = ('falloutnv', 'ttw')
#: New Vegas menu IDs: the name box, the race menu, the Vit-o-matic, the tag and trait menus.
NV_NAME, NV_RACE, NV_SPECIAL, NV_TAGS, NV_TRAITS = 1051, 1036, 1074, 1048, 1084
#: The Vit-o-matic's buttons, clicked by ID: raise the chosen stat, and Done; Fallout 3's SPECIAL book has the same.
NV_RAISE, NV_DONE = '#2', '#4'
#: Tale of Two Wastelands' SPECIAL step: Fallout 3's "You're SPECIAL" book (SPECIALBookMenu) in place of the Vit-o-matic.
TTW_SPECIAL = 1060
#: The book opens on its cover: its next-page button turns to the first stat, Strength.
TTW_TURN = '#0'
#: Seconds the race menu's NEXT pages take to draw, and how many pages lead to DONE.
NV_PAGE_WAIT, NV_PAGES = 2, 3
#: Seconds the New Vegas new game may take, through the intro, to the first cell.
NV_NEW_GAME = 200
#: New Vegas's message box menu ID.
NV_MESSAGE = 1001
#: The race menu's DONE asks sRSMConfirmDone ("Are you sure you want this to be your character?"): this button.
NV_SURE = 'Yes'
#: Tale of Two Wastelands' start box button (TTWStartMessage) for Fallout 3's start, in Vault 101.
TTW_START = 'Start in Capital Wasteland (Recommended)'
#: TTW's CG00 stage 0 plays Fallout 3's intro film before it sets stage 5; Escape skips it, tapped only before 5.
TTW_FILM_SKIP = 'GetStage {Fallout3.esm:01F388} >= 5 | run TapKey 1'
#: Seconds between the taps that skip TTW's intro film, and how many.
TTW_FILM_WAIT, TTW_FILM_TAPS = 3, 2


def _special_args(rest: str) -> tuple:
    """`<Stat> <times> <Name>` as (the stat's index from 0, times, name)."""
    stat, times, name = (rest.split() + ['', '0', ''])[:3]
    if stat.lower() not in STATS:
        raise SystemExit('special: no SPECIAL stat %r' % stat)
    return STATS.index(stat.lower()), int(times), name


def _crui_close(menu_name: str) -> list:
    """Fallout 4: our level-up menu kept as it opened (X), for the tag and trait pages."""
    return [('menu', '60 %s' % menu_name), ('wait', '2'),
            ('invoke', '%s ProcessUserEvent XButton 0' % menu_name), ('closed', '30 %s' % menu_name)]


def _fo4_special(rest: str) -> list:
    """Fallout 4's SPECIAL card: the stat's row (the name is row 0), its right arrow, the name, Done."""
    index, times, name = _special_args(rest)
    return ([('menu', '30 SPECIALMenu'), ('invoke', 'SPECIALMenu List_mc.selectedIndex=%d' % (index + 1))]
            + [('invoke', 'SPECIALMenu IncrementPoints()')] * times
            + [('invoke', 'SPECIALMenu BGSCodeObj.startEditText()'),
               ('invoke', 'SPECIALMenu onVirtualKeyboardResult %s 1' % name),
               ('invoke', 'SPECIALMenu BGSCodeObj.endEditText %s' % name),
               ('close', '30 SPECIALMenu'), ('closed', '30 SPECIALMenu')])


def _only(game: str, rest: str) -> tuple:
    """(whether the step runs in `game`, `rest` without its `only <game>`)."""
    found = ONLY.match(rest)
    return (not found or found.group(1) == game), rest[found.end():] if found else rest


def _fo4_terminal(rest: str) -> list:
    """Fallout 4's terminal: after its header, S down to the entry's row, then E."""
    row = int(rest.split()[0])
    return ([('menu', '60 TerminalMenu'), ('wait', str(TERMINAL_WAIT))] + [('press', 's'), ('wait', '1')] * row
            + [('press', 'e')])


def fallout4(verb: str, rest: str) -> list:
    """Menu step `verb` as Fallout 4 story-case steps [(verb, rest)]."""
    runs, rest = _only('fallout4', rest)
    if not runs:
        return []
    steps = {'newgame': lambda: [], 'name': lambda: [], 'appearance': lambda: [],
             'movie': lambda: [('menu', '60 PlayBinkMenu'), ('wait', '2'), ('press', 'T'), ('wait', '1'),
                               ('press', 'T')],
             'special': lambda: _fo4_special(rest),
             'tags': lambda: _crui_close('CRUI_LevelUp'), 'traits': lambda: _crui_close('CRUI_LevelUp'),
             'terminal': lambda: _fo4_terminal(rest),
             'logoff': lambda: [('close', 'TerminalMenu'), ('closed', '30 TerminalMenu')]}
    return steps[verb]()


def _nv_menu(menu_id: int, wait: int, clicks: list) -> list:
    """New Vegas: menu `menu_id` opens, each click (text or `#id`) a second apart, it closes."""
    steps = [('menu', '60 %d' % menu_id), ('wait', str(wait))]
    for click in clicks:
        steps += [('click', '10 %d %s' % (menu_id, click)), ('wait', '1')]
    return steps[:-1] + [('closed', '30 %d' % menu_id)]


def _nv_special(rest: str, menu_id: int) -> list:
    """The SPECIAL menu `menu_id`: raise its first stat (Strength) N times, then Done; others it cannot choose.
    The book turns from its cover to Strength first.
    """
    index, times, _name = _special_args(rest)
    if index:
        return [('skip', 'special %s (the SPECIAL menu raises only its first stat here)' % rest)]
    cover = [TTW_TURN] if menu_id == TTW_SPECIAL else []
    return _nv_menu(menu_id, 3, cover + [NV_RAISE] * times + [NV_DONE])


def _nv_appearance() -> list:
    """The race menu's pages, NEXT each in turn after it draws, then DONE and Yes to its confirm box."""
    pages = []
    for _ in range(NV_PAGES):
        pages += [('click', '10 %d NEXT' % NV_RACE), ('wait', str(NV_PAGE_WAIT))]
    return [('menu', '60 %d' % NV_RACE), ('wait', str(NV_PAGE_WAIT))] + pages + [
        ('click', '10 %d DONE' % NV_RACE), ('click', '30 %d %s' % (NV_MESSAGE, NV_SURE)),
        ('closed', '30 %d' % NV_RACE)]


def falloutnv(verb: str, rest: str, special: int = NV_SPECIAL) -> list:
    """Menu step `verb` as New Vegas case-driver steps [(verb, rest)]; the name box takes its own name."""
    steps = {'newgame': lambda: [('newgame', str(NV_NEW_GAME))], 'movie': lambda: [],
             'name': lambda: [('dismiss', '60 %d' % NV_NAME)], 'appearance': _nv_appearance,
             'special': lambda: _nv_special(rest, special),
             'tags': lambda: _nv_menu(NV_TAGS, 3, ['DONE']), 'traits': lambda: _nv_menu(NV_TRAITS, 3, ['DONE']),
             'terminal': lambda: [('menu', '60 %d' % NV_TERMINAL), ('wait', str(TERMINAL_WAIT)),
                                  ('click', '10 %d %s%s' % (NV_TERMINAL, NV_ENTRY, rest.split(' ', 1)[1]))],
             'logoff': lambda: [('logoff', '30')]}
    return steps[verb]()


def _ttw_start() -> list:
    """TTW's start box: Capital Wasteland, then Escape through its intro film.
    See: docs/fork/fo4_source_recording_plan.md#ttw-setup
    """
    skip = [('wait', str(TTW_FILM_WAIT)), ('unless', TTW_FILM_SKIP)] * TTW_FILM_TAPS
    return [('click', '60 %d %s' % (NV_MESSAGE, TTW_START)), ('closed', '30 %d' % NV_MESSAGE)] + skip


def source(game: str, verb: str, rest: str) -> list:
    """Menu step `verb` as `game`'s steps; TTW's new game picks its start."""
    runs, rest = _only(game, rest)
    if not runs:
        return []
    if game == 'ttw':
        return falloutnv(verb, rest, TTW_SPECIAL) + (_ttw_start() if verb == 'newgame' else [])
    if game in NV_MENUS:
        return falloutnv(verb, rest)
    return [('skip', '%s %s (no %s menus yet)' % (verb, rest, game))]
