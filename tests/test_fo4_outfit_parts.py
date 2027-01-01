"""The pieces an outfit's list names: which hands they stand in for, the slots they take and what is left out."""
import collections
import struct
from types import SimpleNamespace

import pytest

from fo4_import.base.source_fault import SourceFault
from fo4_import.spike import outfit_parts as O
from record_convert.base.plugin_reader import subrecords

LEFT, RIGHT, PACK, DECAL = 0x8, 0x10, 0x80, 0x20000


def _part(fnv: int, flags: int, male: str = '', female: str = '') -> O.Part:
    """A piece with its models."""
    named = {name: model for name, model in zip(O.MODELS.values(), (male, female)) if model}
    return O.Part(fnv, flags, {'EditorID': f'Part{fnv}', **named})


class _Files:
    """ItemMeshes whose "files" hold their own name."""

    def path(self, model: str):
        """The file of `model`; none for one named missing."""
        if model == 'missing':
            raise SourceFault(model, "not there")
        return SimpleNamespace(read_bytes=model.encode, model=model)


@pytest.fixture
def pieces(monkeypatch):
    """pieces(armors): (their OutfitParts, [(part, its models, whole)] written); a model is what hand_piece() says."""
    def make(armors: dict) -> tuple:
        """OutfitParts of `armors` {FormID: [Part]}."""
        written = []
        monkeypatch.setattr(O, 'listed_parts', lambda: armors)
        monkeypatch.setattr(O, 'cached', lambda site, module, key, build: build())
        monkeypatch.setattr(O, 'hand_piece', lambda path: path.model.split()[0])
        return O.OutfitParts(collections.Counter(), _Files(),
                             lambda part, *more: written.append((part.fnv, *more)) or 0x900 + part.fnv), written
    return make


def test_a_pair_of_whole_gloves_stands_in_for_both_hands(pieces):
    """They take the hands' own slots, and the outfit covers both."""
    made, written = pieces({1: [_part(1, LEFT, 'whole l'), _part(2, RIGHT, 'whole r'), _part(3, PACK, 'pack')]})
    assert made.hidden_hands(1) == (34, 35) and made.addons(1) == [0x901, 0x902, 0x903]
    assert [whole for _, _, whole in written] == [True, True, False]
    assert made.taken(1) == 1 << 4 | 1 << 5 | 1 << 9
    assert made.jobs(1)[0] == (O.OUTFIT, 'whole l', 'male', True) and made.jobs(1)[-1][3] is False


@pytest.mark.parametrize('hands', [('fingerless l', 'fingerless r'), ('whole l', 'fingerless r'), ('whole l', None)])
def test_hands_still_seen_stay_under_the_gloves(pieces, hands):
    """A fingerless glove, or a whole one alone: FO4's two hands can't be hidden apart."""
    parts = [_part(n, flag, model) for n, (flag, model) in enumerate(zip((LEFT, RIGHT), hands), 1) if model]
    made, written = pieces({1: parts})
    assert made.hidden_hands(1) == () and len(made.addons(1)) == len(parts)
    assert not any(whole for _, _, whole in written)
    assert made.taken(1) == (1 << 7 | 1 << 8 if hands[1] else 1 << 7)


def test_a_bare_hand_is_no_piece(pieces):
    """FO4 draws it: nothing for a bare pair, one sex of a glove bare on the other, and that one isn't whole."""
    made, written = pieces({1: [_part(1, LEFT, 'bare l', 'bare fl'), _part(2, RIGHT, 'bare r')],
                            2: [_part(3, LEFT, 'whole l', 'bare fl'), _part(4, RIGHT, 'whole r')]})
    assert made.addons(1) == [] and made.hidden_hands(1) == made.hidden_hands(2) == ()
    assert made.addons(2) == [0x903, 0x904] and written[0] == (3, {'male': 'whole l'}, False)


def test_hands_cut_off_draw_nothing(pieces):
    """Both hands with no male model are covered; one alone changes nothing."""
    made, written = pieces({1: [_part(1, LEFT), _part(2, RIGHT, '', 'whole f')], 2: [_part(2, RIGHT, '', 'whole f')]})
    assert made.hidden_hands(1) == (34, 35) and made.hidden_hands(2) == ()
    assert made.addons(1) == made.addons(2) == [] and not written and made.taken(1) == 0


def test_a_shared_piece_is_written_once_and_a_missing_file_leaves_it_out(pieces):
    """Two armors on one backpack; a decal whose file isn't there."""
    made, written = pieces({1: [_part(1, PACK, 'pack')], 2: [_part(1, PACK, 'pack'), _part(2, LEFT, 'missing')]})
    assert made.addons(1) == [0x901] and made.addons(2) == [0x901] and len(written) == 1


def test_a_helmet_takes_the_head_slots(pieces):
    """It covers what headgear of its flags does, and is no job of the body's."""
    made, _ = pieces({1: [_part(1, 1, 'helmet'), _part(2, DECAL, 'decal')]})
    assert made.head_slots(1) == O.headgear.slots(1) and {job[1] for job in made.jobs(1)} == {"decal"}


def test_the_addon_is_worn_by_people_and_children():
    """Its slots, races and models."""
    subs = subrecords(b''.join(tag + struct.pack('<H', len(body)) + body for tag, body in O.addon_subs(
        _part(1, LEFT, 'whole l'), {b'MOD2': b'a\0', b'MOD4': b'b\0'}, True)))
    assert dict(subs)[b'BOD2'] == struct.pack('<I', 1 << 4) and [tag for tag, _ in subs[4:6]] == [b'MOD2', b'MOD4']
    assert {struct.unpack('<I', body)[0] for tag, body in subs if tag in (b'RNAM', b'MODL')} == set(O.RACES)
