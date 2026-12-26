"""The `price` step: the item card's value for a named row of a barter menu list."""

import pytest

from tools.live import fo4_story_cases as C
from tools.live.game_bridge import BridgeError

ROWS = 'ContainerList_mc'


class Barter:
    """A BarterMenu movie: its vendor list's entries, each with its item card lines; the selected row."""

    def __init__(self, entries: list, closed_for: int = 0):
        """`entries`: (name, card lines); E_NOMENU `closed_for` times first."""
        self.entries, self.closed_for, self.selected, self.sent = entries, closed_for, -1, []

    def request(self, cmd: str, text: str = '') -> dict:
        """`invoke BarterMenu <path>`: entryList, selectedIndex=N, selectedEntry.ItemCardInfoList."""
        assert cmd == 'invoke' and text.startswith('BarterMenu ')
        self.sent.append(text)
        if self.closed_for:
            self.closed_for -= 1
            raise BridgeError('E_NOMENU BarterMenu is not open', 'E_NOMENU')
        path = text.split(' ', 1)[1]
        if path == ROWS + '.entryList':
            return {'result': [{'text': name, 'count': 1} for name, _ in self.entries]}
        if path.startswith(ROWS + '.selectedIndex='):
            self.selected = int(path.rsplit('=', 1)[1])
            return {'result': self.selected}
        assert path == ROWS + '.selectedEntry.ItemCardInfoList'
        return {'result': self.entries[self.selected][1]}


CARD = [{'text': '$wt', 'value': 1}, {'text': '$val', 'value': 146}]


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """No real waits."""
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)


def test_price_selects_the_named_row_and_reads_its_cards_value():
    """The named row is selected before its card is read; the value compares."""
    menu = Barter([('Stimpak', [{'text': '$val', 'value': 75}]), ('Stealth Boy', CARD)], closed_for=2)
    C.price(menu, '20 BarterMenu ContainerList_mc Stealth Boy == 146')
    assert menu.selected == 1 and 'BarterMenu ContainerList_mc.selectedIndex=1' in menu.sent


def test_price_fails_naming_what_the_card_shows():
    """A different value fails with the value shown."""
    with pytest.raises(C.CaseFailed, match='shows 146'):
        C.price(Barter([('Stealth Boy', CARD)]), '5 BarterMenu ContainerList_mc Stealth Boy == 119')


def test_price_fails_naming_the_rows_when_none_holds_the_words(monkeypatch):
    """No row holding the words, until the seconds run out: the listed names are given."""
    clock = iter(range(100))
    monkeypatch.setattr(C.time, 'time', lambda: next(clock))
    with pytest.raises(C.CaseFailed, match='Stimpak'):
        C.price(Barter([('Stimpak', CARD)]), '3 BarterMenu ContainerList_mc Stealth Boy == 146')


class Inventory:
    """Any menu listing the player's `items`; keeps the calls it gets. Its open tab's filter is 1, 2, 4..."""

    def __init__(self, items: list, flag: int = 1):
        """`items`: their names, in order, each flagged `flag`."""
        self.items, self.calls, self.flag, self.filter = items, [], flag, 1

    def request(self, cmd: str, text: str = '') -> dict:
        """The list for `.entryList`; anything else is a call."""
        assert cmd == 'invoke'
        if text.endswith('.entryList'):
            return {'result': [{'text': name, 'filterFlag': self.flag} for name in self.items]}
        if text.endswith('.itemFilter'):
            return {'result': self.filter}
        self.filter = 1 << int(text.split()[-1]) if 'TryToSetTab' in text else self.filter
        self.calls.append(text)
        return {'result': None}


@pytest.mark.parametrize('menu, calls', [
    ('PipboyMenu', ['CurrentPage.List_mc.selectedIndex=1', 'CurrentPage.ProcessUserEvent XButton 0']),
    ('ContainerMenu', ['BGSCodeObj.transferItem 1 1 0']), ('BarterMenu', ['BGSCodeObj.transferItem 1 1 0'])])
def test_offer_gives_away_the_named_row_as_the_menus_button_does(menu, calls):
    """The Pip-Boy: the row selected, then its page drops; the others: one call."""
    bridge = Inventory(['Stealth Boy', 'Sonic Emitter'])
    C.offer(bridge, menu + ' Sonic Emitter')
    assert bridge.calls == ['%s %s' % (menu, call) for call in calls]


def test_offer_turns_the_pip_boy_to_the_items_tab_first():
    """The open tab does not show the item: the tabs are tried until one does, then the row is selected."""
    bridge = Inventory(['Stealth Boy'], flag=4)
    C.offer(bridge, 'PipboyMenu Stealth Boy')
    assert bridge.calls == ['PipboyMenu ' + call for call in (
        'TryToSetTab 0', 'TryToSetTab 1', 'TryToSetTab 2', 'CurrentPage.List_mc.selectedIndex=0',
        'CurrentPage.ProcessUserEvent XButton 0')]


def test_offer_only_says_an_item_is_not_listed(monkeypatch, capsys):
    """The counts after it decide, so an unlisted item is no failure."""
    clock = iter(range(100))
    monkeypatch.setattr(C.time, 'time', lambda: next(clock))
    bridge = Inventory(['Stealth Boy'])
    C.offer(bridge, '3 BarterMenu Sonic Emitter')
    assert not bridge.calls and 'not listed' in capsys.readouterr().out


def test_offer_fails_when_the_menu_never_opens(monkeypatch):
    """No list within the seconds: nothing was tried."""
    clock = iter(range(100))
    monkeypatch.setattr(C.time, 'time', lambda: next(clock))
    with pytest.raises(C.CaseFailed, match='never showed'):
        C.offer(Barter([], closed_for=50), '3 BarterMenu Sonic Emitter')
