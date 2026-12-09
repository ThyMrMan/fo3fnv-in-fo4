"""The story cases' `price` step: the value a barter or container menu's item card shows for a listed item, read
through the test DLL's `invoke` after selecting the item's row, as the player's cursor does.

See: docs/fork/fo4_story_tests.md#cases
"""

from tools.live import fo4_story_talk as talk
from tools.live.game_bridge import Bridge

#: Bridge errors while the menu is closed, loading, or not yet built its lists: `price` keeps waiting.
NOT_YET = ('E_NOMENU', 'E_LOADING', 'E_NOPATH')
#: The item card's value line in ContainerMenu's and BarterMenu's ItemCardInfoList (Fallout4 - Interface.ba2).
VALUE = '$val'


def read(bridge: Bridge, menu: str, path: str):
    """Menu `menu`'s movie value at `path`; `path=value` sets it first."""
    return bridge.request('invoke', text='%s %s' % (menu, path)).get('result')


def names(bridge: Bridge, menu: str, rows: str) -> list:
    """The item names list `rows` (ContainerList_mc...) holds, in order."""
    entries = read(bridge, menu, rows + '.entryList') or []
    return [str(entry.get('text', '')) if isinstance(entry, dict) else '' for entry in entries]


def shown_value(bridge: Bridge, menu: str, rows: str, words: str) -> tuple:
    """(the `$val` the item card shows for the first row of list `rows` whose name holds `words`, the names listed);
    the value is None while no row holds them. The row is selected first, so the card is that row's.
    See: docs/fork/fo4_story_tests.md#cases
    """
    listed = names(bridge, menu, rows)
    row = next((i for i, name in enumerate(listed) if talk.holds(name, talk.plain(words))), -1)
    if row < 0:
        return None, listed
    read(bridge, menu, '%s.selectedIndex=%d' % (rows, row))
    lines = read(bridge, menu, rows + '.selectedEntry.ItemCardInfoList') or []
    found = [line.get('value') for line in lines if isinstance(line, dict) and line.get('text') == VALUE]
    return (float(found[0]) if found else None), listed
