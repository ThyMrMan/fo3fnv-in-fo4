"""Outfits that cover more than the body: their FO4 slots, their own hands, and see-through lit surfaces.

See: docs/fork/fo4_replacements.md#whole-person
"""

import struct
from types import SimpleNamespace

import pytest

from fo4_import.nif import convert_static as C
from fo4_import.nif import headgear as H
from fo4_import.nif import outfit
from fo4_import.spike import equipment as E

#: BOD2 of vanilla clothes: the body and what hangs on it.
CLOTHES = E._bod2((33, 36, 37, 38, 39, 40))


@pytest.mark.parametrize('flags, slots', [
    (0x4, ()), (0x1C, ()), (0x84, ()), (0x6, (30,)), (0x7, (30, 31, 32)), (0x1F, (30, 31, 32, 34, 35)),
    (0x4E04, (30, 46, 47, 48, 49)), (0xFFFF, (30, 31, 32, 34, 35, 46, 47, 48, 49))])
def test_an_outfit_covers_the_head_slots_fnv_gives_it_and_hands_only_with_the_head(flags, slots):
    """Plain, gloved and backpack outfits add nothing."""
    assert H.outfit_slots(flags) == slots


def _outfit(flags: int, foley: int = 0, hands: tuple = (), head: tuple = (), taken_bits: int = 0) -> tuple:
    """(armor subrecords, the addon's BOD2, own_hands asked of the mesh) of an outfit of FNV `flags` whose addon of
    movement sounds is `foley` and whose pieces hide `hands`, cover `head` and take the biped bits `taken_bits`."""
    eq, taken = E.Equipment.__new__(E.Equipment), {}
    eq.meshes = SimpleNamespace(outfit=lambda rec: (None, dict.fromkeys(E.SEXES, 'suit.nif')),
                                for_child=lambda rec: False)
    eq.foley = SimpleNamespace(addon=lambda fnv: foley)
    eq.pieces = SimpleNamespace(addons=lambda fnv: [8], hidden_hands=lambda fnv: hands, head_slots=lambda fnv: head,
                                taken=lambda fnv: taken_bits)
    eq._body_worn = lambda model, sex, own: taken.update(own=own) or ('third.nif', 'first.nif')
    eq._worn_swaps = lambda fnv, rec, models: [None, None]
    eq.addons = {9: [(b'BOD2', CLOTHES)]}
    eq._addon = lambda fnv, rec, template, bod2, models, swaps: taken.update(bod2=bod2) or 7
    eq._world = lambda fnv, rec, addon: {b'MODL': struct.pack('<I', addon)}
    out = eq._outfit(1, {'BMDT.BipedFlags': str(flags)}, {b'MODL': struct.pack('<I', 9), b'BOD2': E._bod2((33,))})
    return out, taken['bod2'], taken['own']


def test_a_whole_persons_armor_and_addon_both_cover_the_head_and_hands():
    """The armor's BOD2 decides what it takes off, the addon's what it hides."""
    more = (30, 31, 32, 34, 35)
    out, addon, own = _outfit(0x1F)
    assert out[b'BOD2'] == E._bod2((33, *more)) and own
    assert addon == E._with_slots(CLOTHES, more)


def test_a_plain_outfit_keeps_the_templates_slots():
    """No BOD2 of its own: the armor copy keeps the template's bytes."""
    out, addon, own = _outfit(0x4)
    assert b'BOD2' not in out and addon == CLOTHES and not own


def test_an_outfit_heard_moving_leaves_a_slot_to_its_sounds():
    """The armor still covers it, so nothing else is worn there."""
    out, addon, _ = _outfit(0x4, foley=5)
    assert out[E.FOLEY_ADDON] == 5 and b'BOD2' not in out
    assert addon == E._bod2((33, 37, 38, 39, 40))


def test_an_outfit_leaves_its_pieces_their_slots():
    """The armor covers hands and head; its addon keeps what no piece takes."""
    out, addon, own = _outfit(0x4, hands=(34, 35), head=(30,), taken_bits=1 << 4 | 1 << 9)
    assert out[b'BOD2'] == E._bod2((30, 33, 34, 35)) and out[E.PART_ADDONS] == [8] and not own
    assert addon == E._bod2((33, 35, 36, 37, 38, 40))


def test_only_an_outfit_with_its_own_hands_has_another_cache_key(tmp_path):
    """The key of every other outfit stays what earlier builds kept."""
    path = tmp_path / 'a.nif'
    path.write_bytes(b'fnv')
    plain = outfit.worn_key(b'static', path, 'male', False, ())
    assert plain == (b'static', b'fnv', 'male', False, ())
    assert outfit.worn_key(b'static', path, 'male', False, (), True) != plain


def test_a_lit_multiply_blends_by_alpha_and_other_blends_stay():
    """Its test bits and threshold are kept."""
    made = C._seen_through(SimpleNamespace(flags=0x1043, threshold=20))
    assert (made.flags, made.threshold) == (0x10ED, 20)
    plain = SimpleNamespace(flags=0x100D, threshold=0)
    assert C._seen_through(plain) is plain and C._seen_through(None) is None
