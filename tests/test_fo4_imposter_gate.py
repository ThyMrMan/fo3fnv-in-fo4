"""FNV's region imposter glow cards shown only from inside a region whose imposter list names them.

See: docs/fork/fo4_look.md#route-horizon
"""
import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fo4_import.base.vmad import object_scripts, quest_fragments
from fo4_import.spike import imposter_gate as G
from fo4_import.spike import placement as PL
from fo4_import.spike import records as R
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: Two FNV regions and their watch globals; three glow cards (FNV FormIDs) and their FO4 copies.
CLOSE, MINI, CLOSE_GLOBAL, MINI_GLOBAL = 0x16ACA4, 0x172D32, 0x0A000101, 0x0A000102
CARDS = {0x1711BB: 0x0A0011BB, 0x1711BC: 0x0A0011BC, 0x1730BD: 0x0A0030BD}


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
    """(builder with a gate's needs, its records, its effects [(EditorID, cast, VMAD)], its spells [(EditorID,
    pairs)])."""
    records, effects, spells = [], [], []
    return SimpleNamespace(
        counts=Counter(), export_dir=Path('FalloutNV.esm'), ref_ids=ref_ids, held=set(), in_masters=None, built=[],
        masters=[], ids=SimpleNamespace(held=lambda fnv: 0x01000000 | fnv), scripts=SimpleNamespace(used=[], effects=SimpleNamespace(
            vmad_effect=lambda edid, vmad, delivery, cast: effects.append((edid, cast, vmad)) or len(effects),
            ability=lambda edid, pairs: spells.append((edid, pairs)) or 0x0A000200 + len(spells))),
        region_watch=SimpleNamespace(global_of={CLOSE: CLOSE_GLOBAL, MINI: MINI_GLOBAL}.get),
        writer=SimpleNamespace(own_index=0x0A, own_formid=lambda site, key: {'quest': 0x0A000300, 'catch up': 0x0A000301}[key],
                               add_record=lambda sig, rec: records.append(rec))), records, effects, spells


def lists(monkeypatch, regions: dict, hourly: 'frozenset | None' = None, before: 'dict | None' = None) -> None:
    """List `regions`, the `hourly` ones (None: all) lit at night; masters: `before`."""
    monkeypatch.setattr(G, 'imposters', lambda skip=0: (before or {}) if skip else regions)
    monkeypatch.setattr(G, 'glow_cards', lambda _dir: frozenset(regions) if hourly is None else hourly)


def only_on_globals(pairs: bytes) -> bool:
    """Whether every CTDA of an ability's `pairs` tests a global, none a reference."""
    found = [struct.unpack('<B3xfH2xIIIIi', data) for tag, data in subrecords(pairs) if tag == b'CTDA']
    return bool(found) and {(c[2], c[5], c[6]) for c in found} == {(G.GLOBAL_VALUE, R.RUN_SUBJECT, 0)}


def gate_vmad(card: int, show: bool, objects: dict, **more) -> bytes:
    """The VMAD of a gate effect on the one card `card`."""
    return object_scripts([(G.SCRIPT, objects, {'Cards': ('objects', [card]), 'Show': ('bool', show), **more})])


def test_a_card_with_an_enable_parent_follows_it_through_its_show_effects_script(monkeypatch):
    """A card and its opposite (the Lucky 38 before and after its power) make two groups on one region. Each Show
    effect's script names the parent and the state that shows the group; no condition names a reference."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0x13743F, int(fnv == 0x174250)))
    builder, _, effects, spells = gate_builder({'0013743F': 0x0A00743F})
    gate = G.ImposterGate(builder)
    lists(monkeypatch, {0x16ADE8: frozenset({CLOSE}), 0x174250: frozenset({CLOSE})})
    for fnv in (0x16ADE8, 0x174250):
        gate.add(fnv, 0x0A000000 | fnv & 0xFFFF)
    gate.write()
    assert [edid for edid, _ in spells] == ['FNV_ImposterGate_16ACA4_13743F_0', 'FNV_ImposterGate_16ACA4_13743F_1']
    assert all(only_on_globals(pairs) for _, pairs in spells)
    assert [e.rsplit('_', 1)[1] for e, _, _ in effects] == ['Show', 'Hide', 'Day'] * 2
    parent = {'EnableParent': 0x0A00743F}
    assert [vmad for _, _, vmad in effects] == [
        gate_vmad(0x0A00ADE8, True, parent, Opposite=('bool', False)), *[gate_vmad(0x0A00ADE8, False, {})] * 2,
        gate_vmad(0x0A004250, True, parent, Opposite=('bool', True)), *[gate_vmad(0x0A004250, False, {})] * 2]


def test_a_card_whose_parent_is_not_built_keeps_its_starting_state(monkeypatch):
    """The one its parent starts off is never shown; its opposite shows with no parent to follow."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0x13743F, int(fnv == 0x174250)))
    monkeypatch.setattr(G, 'disabled_at_start', lambda fnv: fnv == 0x16ADE8)
    builder, _, effects, spells = gate_builder({})
    gate = G.ImposterGate(builder)
    lists(monkeypatch, {0x16ADE8: frozenset({CLOSE}), 0x174250: frozenset({CLOSE})})
    for fnv in (0x16ADE8, 0x174250):
        gate.add(fnv, fnv)
    gate.write()
    assert [edid for edid, _ in spells] == ['FNV_ImposterGate_16ACA4_13743F_1']
    assert effects[0][2] == gate_vmad(0x174250, True, {})


def test_cards_listed_by_the_same_regions_share_one_ability_the_player_alias_gives(monkeypatch):
    """Two cards of StripImposterClose and one of both regions: two abilities of a show, a hide and a day
    effect each, given by one start-game quest's player alias and, to a save older than them, by a second quest."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0, 0))
    builder, records, effects, _ = gate_builder({})
    gate = G.ImposterGate(builder)
    lists(monkeypatch, {0x1711BB: frozenset({CLOSE}), 0x1711BC: frozenset({CLOSE}), 0x1730BD: frozenset({CLOSE, MINI})})
    for fnv, fid in CARDS.items():
        gate.add(fnv, fid)
    gate.write()
    assert [e for e, _, _ in effects] == [f'FNV_ImposterGate_{key}_{name}' for key in ('16ACA4', '16ACA4_172D32')
                                       for name in ('Show', 'Hide', 'Day')]
    assert {cast for _, cast, _ in effects} == {G.CONSTANT} and builder.scripts.used == [G.CATCH_UP, G.SCRIPT]
    alias = [struct.unpack('<I', data)[0] for tag, data in subrecords(records[0][24:]) if tag == b'ALSP']
    assert alias == [0x0A000201, 0x0A000202]
    assert [struct.unpack_from('<I', rec, 12)[0] for rec in records] == [0x0A000300, 0x0A000301]
    late = dict(subrecords(records[1][24:]))
    assert late[b'EDID'] == b'FNV_ImposterAbilities_FalloutNV\0' and struct.unpack_from('<H', late[b'DNAM'])[0] & 1
    assert late[b'VMAD'] == quest_fragments('', [], scripts=[(G.CATCH_UP, {}, {'Abilities': ('objects', alias)})])


def test_a_thing_not_lit_by_the_hour_shows_day_and_night_in_its_region(monkeypatch):
    """Beside a night light of the same region: its own ability, with no Day effect and no test of the hour."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0, 0))
    builder, _, effects, spells = gate_builder({})
    lists(monkeypatch, {0x1711BB: frozenset({CLOSE}), 0x13B7F1: frozenset({CLOSE})}, frozenset({0x1711BB}))
    gate = G.ImposterGate(builder)
    for fnv in (0x1711BB, 0x13B7F1):
        gate.add(fnv, fnv)
    gate.write()
    assert [e for e, _, _ in effects] == [f'FNV_ImposterGate_16ACA4_{name}' for name in ('Always_Show', 'Always_Hide',
                                                                                        'Show', 'Hide', 'Day')]
    tested = [data for tag, data in subrecords(spells[0][1]) if tag == b'CTDA']
    assert ctdas(b''.join(struct.pack('<4sH', b'CTDA', len(c)) + c for c in tested)) == [(0, 1.0, CLOSE_GLOBAL),
                                                                                         (0, 0.0, CLOSE_GLOBAL)]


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


def master_gates(monkeypatch, builder, groups: dict) -> None:
    """Have a built master gate `groups` {name: its cards}: effect ids 0x01000801 up, each spell's 0x01000901 up."""
    names = [f'FNV_ImposterGate_{name}' for name in groups]
    ids = {edid: 0x01000901 + n for n, edid in enumerate(names)}
    ids.update({f'{edid}_{part}': 0x01000801 + 3 * n + i for n, edid in enumerate(names)
                for i, part in enumerate(('Show', 'Hide', 'Day'))})
    effect, ability = builder.scripts.effects.vmad_effect, builder.scripts.effects.ability
    builder.scripts.effects = SimpleNamespace(
        vmad_effect=lambda edid, *rest: ids.get(edid) or 0x0A000400 + effect(edid, *rest),
        ability=lambda edid, pairs: ability(edid, pairs) and ids.get(edid, 0x0A000200))
    hides = {ids[f'FNV_ImposterGate_{name}_Hide']: (0, pack_string_subrecord(
        'EDID', f'FNV_ImposterGate_{name}_HideEffect') + pack_subrecord('VMAD', object_scripts(
            [(G.SCRIPT, {}, {'Cards': ('objects', cards), 'Show': ('bool', False)})]))) for name, cards in groups.items()}
    monkeypatch.setattr(G, 'of_type', lambda built, sig, masters: hides)
    builder.in_masters = frozenset(fid for cards in groups.values() for fid in cards)


def test_a_mod_widening_a_masters_list_takes_the_card_from_the_masters_group(monkeypatch):
    """The card a mod's region lists too gets an ability of the mod's own; the master's effects are held (so the
    build keeps their overrides) with the card left, and the mod's quest gives only its own ability."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0, 0))
    builder, records, _, spells = gate_builder({})
    master_gates(monkeypatch, builder, {'16ACA4': [0x011711BB, 0x011711BC], '172D32': [0x011730BD]})
    before = {0x1711BB: frozenset({CLOSE}), 0x1711BC: frozenset({CLOSE}), 0x1730BD: frozenset({MINI}), 0x99: frozenset({MINI})}
    lists(monkeypatch, {**before, 0x1711BC: frozenset({CLOSE, MINI})}, before=before)
    written = []
    effect = builder.scripts.effects.vmad_effect
    builder.scripts.effects.vmad_effect = lambda edid, vmad, *rest: written.append((edid, vmad)) or effect(edid, vmad, *rest)
    G.ImposterGate(builder).write()
    assert [edid for edid, _ in spells] == ['FNV_ImposterGate_16ACA4', 'FNV_ImposterGate_16ACA4_172D32']
    hides = [vmad for edid, vmad in written if edid.endswith('_Hide')]
    assert hides == [gate_vmad(0x011711BB, False, {}), gate_vmad(0x011711BC, False, {})]
    assert {0x01000801, 0x01000802, 0x01000803} <= builder.held and 0x01000804 not in builder.held
    assert [data for tag, data in subrecords(records[0][24:]) if tag == b'ALSP'] == [struct.pack('<I', 0x0A000200)]


def test_a_mod_leaving_its_masters_lists_alone_writes_no_gate(monkeypatch):
    """No card of its own and no changed list: nothing is read or written."""
    builder, records, effects, spells = gate_builder({})
    listed = {0x1711BB: frozenset({CLOSE})}
    lists(monkeypatch, listed, before=listed)
    G.ImposterGate(builder).write()
    assert records == effects == spells == []


def test_a_mods_own_card_joins_its_masters_group_beside_the_masters_cards(monkeypatch):
    """The master's effects are overridden with both cards, and no quest is needed."""
    monkeypatch.setattr(G, 'enable_parent', lambda fnv: (0, 0))
    builder, records, _, spells = gate_builder({})
    master_gates(monkeypatch, builder, {'16ACA4': [0x011711BB]})
    before = {0x1711BB: frozenset({CLOSE})}
    lists(monkeypatch, {**before, 0x2000801: frozenset({CLOSE})}, before=before)
    gate = G.ImposterGate(builder)
    gate.add(0x2000801, 0x0A000801)
    gate.write()
    assert [edid for edid, _ in spells] == ['FNV_ImposterGate_16ACA4'] and records == []
    assert builder.held == {0x01000801, 0x01000802, 0x01000803}
