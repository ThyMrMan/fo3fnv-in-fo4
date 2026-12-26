"""The story cases' item list steps, through the test DLL's `invoke`. `price`: the value a barter or container
menu's item card shows for a listed item, after selecting its row as the player's cursor does. `offer`: the player
drops, stores or sells a listed item by the call the menu's own button makes.

See: docs/fork/fo4_story_tests.md#cases
"""

from tools.live import fo4_story_talk as talk
from tools.live.game_bridge import Bridge

#: Bridge errors while the menu is closed, loading, or not yet built its lists: `price` keeps waiting.
NOT_YET = ('E_NOMENU', 'E_LOADING', 'E_NOPATH')
#: The item card's value line in ContainerMenu's and BarterMenu's ItemCardInfoList (Fallout4 - Interface.ba2).
VALUE = '$val'
#: Menu -> its list of the player's items, and the calls that give one of row `{row}` away as its own button does.
GIVE = ('BGSCodeObj.transferItem {row} 1 0',)
OFFERS = {'PipboyMenu': ('CurrentPage.List_mc', ('CurrentPage.List_mc.selectedIndex={row}',
                                                 'CurrentPage.ProcessUserEvent XButton 0')),
          'ContainerMenu': ('PlayerInventory_mc.PlayerList_mc', GIVE),
          'BarterMenu': ('PlayerInventory_mc.PlayerList_mc', GIVE)}


def read(bridge: Bridge, menu: str, path: str):
    """Menu `menu`'s movie value at `path`; `path=value` sets it first."""
    return bridge.request('invoke', text='%s %s' % (menu, path)).get('result')


def names(bridge: Bridge, menu: str, rows: str) -> list:
    """The item names list `rows` (ContainerList_mc...) holds, in order."""
    entries = read(bridge, menu, rows + '.entryList') or []
    return [str(entry.get('text', '')) if isinstance(entry, dict) else '' for entry in entries]


def row_of(listed: list, words: str) -> int:
    """The first row of `listed` whose name holds `words`, else -1."""
    return next((i for i, name in enumerate(listed) if talk.holds(name, talk.plain(words))), -1)


def offer(bridge: Bridge, menu: str, words: str) -> tuple:
    """The player gives away one of the first item holding `words` in the open `menu`: (whether it was listed, the
    names listed). The game may still refuse it.
    See: docs/fork/fo4_story_tests.md#offer
    """
    rows, calls = OFFERS[menu]
    listed = names(bridge, menu, rows)
    row = row_of(listed, words)
    for call in calls if row >= 0 else ():
        read(bridge, menu, call.format(row=row))
    return row >= 0, listed


def shown_value(bridge: Bridge, menu: str, rows: str, words: str) -> tuple:
    """(the `$val` the item card shows for the first row of list `rows` whose name holds `words`, the names listed);
    the value is None while no row holds them. The row is selected first, so the card is that row's.
    See: docs/fork/fo4_story_tests.md#cases
    """
    listed = names(bridge, menu, rows)
    row = row_of(listed, words)
    if row < 0:
        return None, listed
    read(bridge, menu, '%s.selectedIndex=%d' % (rows, row))
    lines = read(bridge, menu, rows + '.selectedEntry.ItemCardInfoList') or []
    found = [line.get('value') for line in lines if isinstance(line, dict) and line.get('text') == VALUE]
    return (float(found[0]) if found else None), listed
