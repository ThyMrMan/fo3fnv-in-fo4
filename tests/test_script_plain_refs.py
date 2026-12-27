"""Links to placed references declared by a plain type, so a mod may give the object another script (plain_refs).

See: docs/commentary/script_convert.md#plain-reference-types
"""

from types import SimpleNamespace

import pytest

from script_convert.cross_ref import CrossRefGraph
from script_convert.plain_refs import plain_refs
from script_convert.resolve_name import record_property_type

CHEST, GUEST, QUEST = 'FALLOUTNV_ChestSCRIPT', 'FALLOUTNV_GuestSCRIPT', 'FALLOUTNV_MainQuestSCRIPT'


@pytest.fixture(autouse=True)
def fallout_new_vegas(monkeypatch):
    """Fallout 4 output with New Vegas's script prefix."""
    monkeypatch.setattr('script_convert.plain_refs.is_fallout4', lambda: True)
    monkeypatch.setattr('script_convert.plain_refs.script_prefix', lambda: 'FALLOUTNV_')


def _graph() -> CrossRefGraph:
    """A container, a guest, a guest base placed once and a quest."""
    graph = CrossRefGraph()
    for fid, name, kind in (('00000001', 'ChestREF', 'REFR'), ('00000002', 'GuestREF', 'ACHR'),
                            ('00000003', 'GuestBase', 'NPC_'), ('00000004', 'MainQuest', 'QUST')):
        graph.edid_to_formid[name.lower()], graph.record_type[fid] = fid, kind
    return graph


def _declared(name: str, kind: str, body: str) -> str:
    """The type `name`, declared `kind`, ends up with in a script of `body`."""
    text = f'ScriptName FALLOUTNV_X extends Quest\n{kind} Property {name} Auto Const\n\n{body}\n'
    out = plain_refs(text, _graph())
    assert out.split('\n', 2)[2] == text.split('\n', 2)[2]
    return out.split('\n')[1].split()[0]


@pytest.mark.parametrize('name, kind, body, want', [
    ('ChestREF', CHEST, 'Other.MoveTo(ChestREF)', 'ObjectReference'),
    ('ChestREF', CHEST, 'ChestREF.Disable()', 'ObjectReference'),
    ('GuestREF', GUEST, '((GuestREF as ObjectReference) as Actor).EvaluatePackage()', 'Actor'),
    ('GuestBase', GUEST, 'GuestBase.IsDead()', 'Actor'),
    ('ChestREF', CHEST, ';NE: ChestREF.State is not declared', 'ObjectReference'),
    ('ChestREF', CHEST, 'If chestref.State == 1', CHEST),
    ('ChestREF', CHEST, 'ChestREF.TES4Call(None)', CHEST),
    ('ChestREF', CHEST, 'ChestREF.OnActivate(Player)', CHEST),
    ('MainQuest', QUEST, 'MainQuest.Start()', QUEST),
    ('Unknown', CHEST, 'Unknown.Disable()', CHEST),
    ('ChestREF', 'ObjectReference', 'ChestREF.Disable()', 'ObjectReference')])
def test_a_link_keeps_its_scripts_type_only_where_the_script_is_used(name, kind, body, want):
    """The script type stays for its variables, events and functions only."""
    assert _declared(name, kind, body) == want


def test_nothing_changes_outside_fallout_4(monkeypatch):
    """The Skyrim target keeps every type."""
    monkeypatch.setattr('script_convert.plain_refs.is_fallout4', lambda: False)
    text = f'{CHEST} Property ChestREF Auto Const\n'
    assert plain_refs(text, _graph()) == text


@pytest.mark.parametrize('name, placed, want', [('GuestBase', 0, 'ActorBase'), ('GuestBase', 1, 'Actor'),
                                                ('GuestBase', 2, 'ActorBase'), ('Player', 0, 'Actor'),
                                                ('GuestREF', 0, 'Actor')])
def test_a_person_named_by_base_is_a_base_unless_one_is_placed(monkeypatch, name, placed, want):
    """The build fills a base placed once with its placed person, any other with the base; the player stays an Actor.
    See: docs/commentary/script_convert.md#unplaced-people
    """
    monkeypatch.setattr('script_convert.resolve_name.is_fallout4', lambda: True)
    graph = _graph()
    graph.edid_to_formid['player'], graph.record_type['00000007'] = '00000007', 'NPC_'
    graph.record_base.update({f'0000010{n}': '00000003' for n in range(placed)})
    conv = SimpleNamespace(xref=graph, sc=SimpleNamespace(base_operands=set()))
    assert record_property_type(conv, graph.edid_to_formid[name.lower()], name) == want
