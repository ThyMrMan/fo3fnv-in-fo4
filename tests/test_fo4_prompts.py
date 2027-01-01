"""New Vegas's activation prompts on Fallout 4's records (spike.prompts)."""
import collections
from types import SimpleNamespace

import pytest

from fo4_import.spike import prompts as P
from fo4_import.spike import records as R
from record_convert.base.plugin_reader import subrecords

DOOR, LEVER, TROOPER = 0xD001, 0xAC71, 0x122B
OTHER = {'FormID': '00000001', 'NAME': '0000D001'}


def _ref(number: int, base: int) -> dict:
    """An exported reference."""
    return {'FormID': f'{number:08X}', 'NAME': f'{base:08X}'}


@pytest.fixture
def maker(monkeypatch):
    """(Prompts, {FormID: record written}) over three prompted references."""
    texts = {2: (DOOR, 'Enter Cave'), 3: (DOOR, 'Enter Cave'), 4: (LEVER, 'Pull Lever'), 5: (TROOPER, "Diagnose")}
    monkeypatch.setattr(P, 'prompts', lambda: texts)
    monkeypatch.setattr(P, 'base_prompts', lambda: {LEVER: 'Pull Lever'})
    P._by_base.cache_clear()
    wrote = {}
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x1000000 + len(wrote) + 0x900,
                             add_record=lambda sig, record: wrote.update({len(wrote): (sig, record)}))
    yield P.Prompts(SimpleNamespace(writer=writer, counts=collections.Counter())), wrote
    P._by_base.cache_clear()


def test_a_prompted_door_is_placed_on_one_copy_of_its_base(maker):
    """Both prompted references share the copy; another keeps the base; the copy differs in name and texts alone."""
    made, wrote = maker
    door = R.pack_door(0x800, 'FNV_Cave', 'Entrance', 'cave.nif', (0,) * 6, 2, b'\x06\x00\x02\x00\x00\x00')
    made.add(DOOR, 'DOOR', 0x800, door)
    first = made.base_of(_ref(2, DOOR), 0x800)
    assert first != 0x800 and made.base_of(_ref(3, DOOR), 0x800) == first and len(wrote) == 1
    assert made.base_of(OTHER, 0x800) == 0x800
    sig, record = wrote[0]
    was, now = list(subrecords(door[24:])), list(subrecords(record[24:]))
    assert sig == 'DOOR' and now[1:-2] == was[1:] and now[-2:] == [(b'ONAM', b'Enter Cave\0'), (b'CNAM', b'Enter Cave\0')]
    assert now[0] == (b'EDID', f'FNV_CavePrompt{first & 0xFFFFFF:06X}\0'.encode())


def test_an_activator_whose_reference_says_the_same_is_not_copied(maker):
    """The lever's own prompt is its reference's; a static with a prompted reference is never noted."""
    made, wrote = maker
    made.add(LEVER, 'ACTI', 0x801, b'')
    made.add(DOOR, 'STAT', 0x802, b'')
    assert made.base_of(_ref(4, LEVER), 0x801) == 0x801 and made.base_of(_ref(2, DOOR), 0x802) == 0x802 and not wrote


def test_an_activators_text_stands_before_its_flags():
    """ATTX replaced, before FNAM, as vanilla lays it out."""
    record = R.pack_acti(0x801, 'FNV_Lever', 'Lever', 'l.nif', (0,) * 6, b'', 'Use')
    tags = [t for t, _ in subrecords(P.prompted('ACTI', record, 0x900, 'Pull')[24:])]
    subs = dict(subrecords(P.prompted('ACTI', record, 0x900, 'Pull')[24:]))
    assert subs[b'ATTX'] == b'Pull\0' and tags.count(b'ATTX') == 1 and tags[-2:] == [b'ATTX', b'FNAM']


def test_a_person_takes_its_references_prompt(maker):
    """ATTX last; no edit for one whose references have none."""
    edit = P.actor_prompt(TROOPER)
    assert list(subrecords(edit(R.pack_u32('QNAM', 1))))[-1] == (b'ATTX', b'Diagnose\0')
    assert P.actor_prompt(0x999) is None
