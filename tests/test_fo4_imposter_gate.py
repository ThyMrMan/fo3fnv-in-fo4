"""FNV's region imposter glow cards shown only from inside a region whose imposter list names them.

See: docs/fork/fo4_look.md#route-horizon
"""
import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import imposter_gate as G
from fo4_import.spike import placement as PL
from fo4_import.spike import records as R
from record_convert.base.plugin_reader import subrecords

#: Two FNV regions and their watch globals; three glow cards (FNV FormIDs) and their FO4 copies.
CLOSE, MINI, CLOSE_GLOBAL, MINI_GLOBAL = 0x16ACA4, 0x172D32, 0x0A000101, 0x0A000102
CARDS = {0x1711BB: 0x0A0011BB, 0x1711BC: 0x0A0011BC, 0x1730BD: 0x0A0030BD}
#: The global of the cards' enable parent.
PARENT_GLOBAL = 0x0A000103


def ctdas(data: bytes) -> list:
    """[(type flags, value, global)] of packed GetGlobalValue CTDAs."""
    return [struct.unpack_from('<B3xfH2xI', data, at + 6)[:2] + struct.unpack_from('<I', data, at + 18)
            for at in range(0, len(data), 38)]


def test_a_group_shows_while_one_region_holds_the_player_and_hides_while_none_does():
    """Show: an OR of the globals at 1; hide: each global at 0."""
    assert ctdas(G.shown_while([CLOSE_GLOBAL, MINI_GLOBAL], True)) == [(G.OR_NEXT, 1.0, CLOSE_GLOBAL),
                                                                        (0, 1.0, MINI_GLOBAL)]
    assert ctdas(G.shown_while([CLOSE_GLOBAL, MINI_GLOBAL], False)) == [(0, 0.0, CLOSE_GLOBAL), (0, 0.0, MINI_GLOBAL)]


def gate_builder(ref_ids: dict) -> tuple:
    """(builder with a gate's needs, its records, its effects [(EditorID, cast)], its spells [(EditorID, pairs)])."""
    records, effects, spells = [], [], []
    return SimpleNamespace(
        counts=Counter(), ref_ids=ref_ids, scripts=SimpleNamespace(used=[], effects=SimpleNamespace(
            vmad_effect=lambda edid, vmad, delivery, cast: effects.append((edid, cast)) or len(effects),
            ability=lambda edid, pairs: spells.append((edid, pairs)) or 0x0A000200 + len(spells))),
        region_watch=SimpleNamespace(global_of={CLOSE: CLOSE_GLOBAL, MINI: MINI_GLOBAL}.get, asked=(asked := []),
                                     enabled_global=lambda *args: asked.append(args) or PARENT_GLOBAL),
        writer=SimpleNamespace(derive_formid=lambda site, key: 0x0A000300,
                               add_record=lambda sig, rec: records.append(rec))), records, effects, spells


def on_parent(pairs: bytes) -> list:
    """The values an ability tests its parent's global for; no CTDA names a ref."""
    found = [struct.unpack('<B3xfH2xIIIIi', data) for tag, data in subrecords(pairs) if tag == b'CTDA']
    assert found and all((c[2], c[5], c[6]) == (G.GLOBAL_VALUE, R.RUN_SUBJECT, 0) for c in found)
    return [c[1] for c in found if c[3] == PARENT_GLOBAL]


def test_a_card_with_an_enable_parent_follows_it_through_its_groups_conditions(monkeypatch):
    """A card and its opposite (the Lucky 38 before and after its power) make two groups on one region: one shows
    while the parent's global is 1 and hides at 0, the other the reverse; the global starts as the parent does."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0x13743F, int(fnv == 0x174250)))
    monkeypatch.setattr(G, 'disabled_at_start', lambda fnv: fnv in (0x13743F, 0x16ADE8))
    builder, _, effects, spells = gate_builder({'0013743F': 0x0A00743F})
    gate = G.ImposterGate(builder)
    gate.regions = {0x16ADE8: frozenset({CLOSE}), 0x174250: frozenset({CLOSE})}
    for fnv in gate.regions:
        gate.add(fnv, 0x0A000000 | fnv & 0xFFFF)
    gate.write()
    assert [edid for edid, _ in spells] == ['FNV_ImposterGate_16ACA4_13743F_0', 'FNV_ImposterGate_16ACA4_13743F_1']
    assert [on_parent(pairs) for _, pairs in spells] == [[1.0, 0.0], [0.0, 1.0]]
    assert set(builder.region_watch.asked) == {(0x13743F, 0x0A00743F, False)}
    assert [e.rsplit('_', 1)[1] for e, _ in effects] == ['Show', 'Hide', 'Day', 'Off'] * 2


def test_a_card_whose_parent_is_not_built_keeps_its_starting_state(monkeypatch):
    """The one its parent starts off is never shown; its opposite shows with no condition on a parent."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0x13743F, int(fnv == 0x174250)))
    monkeypatch.setattr(G, 'disabled_at_start', lambda fnv: fnv == 0x16ADE8)
    builder, _, _, spells = gate_builder({})
    gate = G.ImposterGate(builder)
    gate.regions = {0x16ADE8: frozenset({CLOSE}), 0x174250: frozenset({CLOSE})}
    for fnv in gate.regions:
        gate.add(fnv, fnv)
    gate.write()
    assert [(edid, on_parent(pairs)) for edid, pairs in spells] == [('FNV_ImposterGate_16ACA4_13743F_1', [])]


def test_cards_listed_by_the_same_regions_share_one_ability_the_player_alias_gives(monkeypatch):
    """Two cards of StripImposterClose and one of both regions: two abilities of a show, a hide and a day
    effect each, given by one start-game quest's player alias."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0, 0))
    builder, records, effects, _ = gate_builder({})
    gate = G.ImposterGate(builder)
    gate.regions = {0x1711BB: frozenset({CLOSE}), 0x1711BC: frozenset({CLOSE}), 0x1730BD: frozenset({CLOSE, MINI})}
    for fnv, fid in CARDS.items():
        gate.add(fnv, fid)
    gate.write()
    assert [e for e, _ in effects] == [f'FNV_ImposterGate_{key}_{name}' for key in ('16ACA4', '16ACA4_172D32')
                                       for name in ('Show', 'Hide', 'Day')]
    assert {cast for _, cast in effects} == {G.CONSTANT} and builder.scripts.used == [G.SCRIPT]
    alias = [struct.unpack('<I', data)[0] for tag, data in subrecords(records[0][24:]) if tag == b'ALSP']
    assert alias == [0x0A000201, 0x0A000202]


def test_a_gated_card_is_written_without_its_enable_parent(monkeypatch):
    """placement() keeps XESP, or drops it with parent=False: FO4 ignores Enable on an enable child."""
    monkeypatch.setattr(PL, 'fields', lambda: {0x16ADE8: [(b'XESP', struct.pack('<II', 0x13743F, 0))]})
    ids = {'0013743F': 0x0A00743F}
    assert dict(subrecords(PL.placement(0x16ADE8, ids))) == {b'XESP': struct.pack('<II', 0x0A00743F, 0)}
    assert PL.placement(0x16ADE8, ids, parent=False) == b''


def test_alias_spells_sit_before_the_alias_end():
    """ALSP follows the forced reference and precedes ALED (xEdit's FO4 alias order)."""
    tags = [tag for tag, _ in subrecords(R.pack_qust(0x0A000001, 'Q', '', 0, [], 'Player', 0x14, spells=(5,))[24:])]
    assert tags.index(b'ALFR') < tags.index(b'ALSP') < tags.index(b'ALED')
