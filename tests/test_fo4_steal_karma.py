"""FO3/FNV steal karma on Fallout 4: taking an owned item costs karma from its owner, not from FO4's theft stat.

See: docs/fork/fo4_pipeline.md#steal-karma
"""

import re
from pathlib import Path

from fo4_import.spike.standings import PLAYER_SCRIPT, SCRIPT

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / 'script_convert' / 'static_scripts' / 'fallout4'
RULES, PLAYER, THEFT = ((FOLDER / f'{name}.psc').read_text() for name in (SCRIPT, PLAYER_SCRIPT, 'F3NV_Theft'))
PICKUP = (ROOT / 'tes_runtime' / 'fo4_condition' / 'pickup.cpp').read_text()


def _body(text: str, name: str) -> str:
    """Function `name`'s body in Papyrus source `text`."""
    return re.search(rf'^\w*\s*Function {name}\(.*?^EndFunction', text, re.M | re.S)[0]


def _signature(text: str, name: str) -> list:
    """The parameter types of function `name` in `text`."""
    params = re.search(rf'^\w*\s*Function {name}\(([^)]*)\)', text, re.M)[1]
    return [p.split()[0] for p in params.split(',') if p.strip()]


def test_the_alias_hands_over_every_item_and_the_container_menu():
    """Each item reaches NoteItem with its base, count and source; the container menu reaches MenuChanged."""
    assert 'NoteItem(akBaseItem, aiItemCount, akSourceContainer)' in PLAYER
    assert _signature(RULES, 'NoteItem') == ['Form', 'Int', 'ObjectReference']
    assert 'RegisterForMenuOpenCloseEvent("ContainerMenu")' in PLAYER and 'DialogueMenu' not in PLAYER
    assert 'MenuChanged(False)' in PLAYER and _signature(RULES, 'MenuChanged') == ['Bool']


def test_a_world_items_owner_comes_from_the_plugin_and_the_stat_is_gone():
    """A world item's owner is F3NV.dll's pickup note; Items Stolen is unused."""
    body = _body(RULES, 'NoteItem')
    assert 'owner = F3NV_Theft.PickedUpOwner(base)' in body and 'owner = OwnerOf(source)' in body
    assert body.count('ModKarma(KarmaTheft)') == 1 and 'QueryStat' not in RULES


def test_the_native_the_script_calls_is_the_one_the_plugin_registers():
    """F3NV_Theft.PickedUpOwner is declared native and pickup.cpp registers it."""
    assert re.search(r'^ScriptName F3NV_Theft Native', THEFT, re.M)
    assert 'Form Function PickedUpOwner(Form akBase) Global Native' in THEFT
    assert 'THEFT_SCRIPT = "F3NV_Theft"' in PICKUP and '("PickedUpOwner", THEFT_SCRIPT' in PICKUP


def test_the_players_own_and_evil_owners_cost_nothing():
    """Theft: not the player's, nor a faction of the player's, nor evil."""
    body = _body(RULES, 'Theft')
    assert 'owner == player.GetActorBase()' in body and 'player.IsInFaction(side)' in body
    assert all(f'{name}.HasForm(owner)' in body for name in ('EvilFactions', 'EvilActors', 'VeryEvilActors'))


def test_people_purchases_and_a_second_take_from_one_container_are_not_charged():
    """No owner, from an actor, while bartering, a worthless container item, or the container already charged this
    visit: no charge."""
    body = _body(RULES, 'NoteItem')
    for guard in ('!owner', 'source as Actor', 'UI.IsMenuOpen("BarterMenu")', 'source == robbed',
                  'base.GetGoldValue() * count <= 0'):
        assert guard in body, guard
    assert 'robbed = None' in _body(RULES, 'MenuChanged')
