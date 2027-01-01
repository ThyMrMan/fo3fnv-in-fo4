"""FO4 items after the converter audit: form lists, headgear paths and swaps, worn mesh names, gun assets and keys.

See: docs/fork/fo4_tool_audit.md#fix-first
See: docs/fork/fo4_tool_audit.md#drops
See: docs/fork/fo4_tool_audit.md#meshes
"""

import collections
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.base import source_fault as SF
from fo4_import.face import bake as B
from fo4_import.nif import convert_static as C
from fo4_import.nif import file as F
from fo4_import.nif import headgear as H
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.spike import equipment as E
from fo4_import.spike import guns as G
from fo4_import.spike import items as I
from fo4_import.spike import npcs as N
from fo4_import.spike import replacements as RP
from fo4_import.spike.gun_choice import Choice
from fo4_import.spike.item_meshes import SEXES, ItemMeshes, neck_slots
from fo4_import.spike.weapon_mods import ZOOMS
from record_convert.base.plugin_reader import subrecords

MESHES = Path('export/FalloutNV.esm/meshes')
SKINNED_FEDORA = MESHES / 'armor/headgear/gambler/gambler_fedora_01.nif'
RIGID_FEDORA = MESHES / 'armor/headgear/1950stylehat/m/suithat.nif'
FNV_HEAD = MESHES / 'characters/head/headhuman.nif'


def _list_builder(**maps) -> SimpleNamespace:
    """A stub cell builder for form lists: `maps` are its made forms; FLSTs it writes kept in `written`."""
    written = []
    scripts = SimpleNamespace(messages={'MsgA': {'FormID': '00000050'}}, message=lambda edid: 0x03000050,
                              effects=SimpleNamespace(family_of={0x70: 0x0300CCCC}.get))
    return SimpleNamespace(counts=collections.Counter(), scripts=scripts, written=written, in_masters=None,
                           writer=SimpleNamespace(add_record=lambda sig, rec: written.append(rec)),
                           fnv_id=lambda f: 0x03000000 | int(f, 16), **{'globals': {}, **maps})


def _flst(fid: int, *entries: int) -> tuple:
    """An index() FLST entry listing `entries`."""
    rec = {'FormID': f'{fid:08X}', 'EditorID': f'List{fid:X}'}
    rec.update({f'LNAM[{i}]': f'{e:08X}' for i, e in enumerate(entries)})
    return 'FLST', rec


def test_a_form_list_keeps_items_and_forms_the_build_made_and_counts_the_rest():
    """An item (made now), a placed base and a creature the build made, a message, a scripted magic effect (by its
    family keyword): kept in order; an explosion the build never makes is dropped and counted by type."""
    builder = _list_builder(made={0x30: 0x0300AAAA}, creatures=SimpleNamespace(made={0x40: 0x0300BBBB}),
                            fnv_types={0x60: 'EXPL', 0x70: 'MGEF'})
    records = {0x10: ('WEAP', {'FormID': '00000010'}), 0x20: _flst(0x20, 0x10, 0x30, 0x40, 0x50, 0x60, 0x70)}
    items = I.Items(builder, records, {}, {'WEAP': lambda fid, rec: 0x03000010})
    assert items.item(0x20) == 0x03000020
    lnam = [struct.unpack('<I', b)[0] for s, b in subrecords(builder.written[0][24:]) if s == b'LNAM']
    assert lnam == [0x03000010, 0x0300AAAA, 0x0300BBBB, 0x03000050, 0x0300CCCC]
    assert builder.counts['form list entry dropped (EXPL)'] == 1 and builder.counts['FLST'] == 1


def test_a_container_without_a_model_is_made_with_vanillas_marker():
    """A mod's merchant chest with no model: a CONT on ContainerMarker.nif holding its item, not dropped.
    See: docs/fork/fo4_pipeline.md#vendors"""
    builder = _list_builder(sounds=SimpleNamespace(field=lambda rec, key: 0),
                            destruction=SimpleNamespace(of=lambda fnv: b''))
    chest = {'FormID': '00000020', 'EditorID': 'VendorChest', 'Item[0].FormID': '00000010', 'Item[0].Count': '3'}
    items = I.Items(builder, {0x10: ('WEAP', {'FormID': '00000010'}), 0x20: ('CONT', chest)}, {},
                    {'WEAP': lambda fid, rec: 0x03000010})
    assert items.item(0x20) == 0x03000020
    subs = dict(subrecords(builder.written[0][24:]))
    assert subs[b'MODL'] == b'Markers\\EditorMarkers\\ContainerMarker.nif\0'
    assert struct.unpack('<Ii', subs[b'CNTO']) == (0x03000010, 3)


def test_a_caravan_card_is_a_misc_with_fnvs_name_value_and_keyword(monkeypatch):
    """A Caravan card (CCRD) is a MISC: FNV's name, model and value, its card keyword; a form that is no item
    type is counted by its type.
    See: docs/fork/fo4_casino_plan.md#items-built"""
    card = SimpleNamespace(form_id=0x70, body=b''.join(
        struct.pack('<4sH', tag, len(data)) + data for tag, data in (
            (b'EDID', b'CardClubs2b\0'), (b'OBND', struct.pack('<6h', -1, -2, 0, 1, 2, 0)),
            (b'FULL', b'2 of Clubs\0'), (b'MODL', b'Caravan\\Card.nif\0'), (b'DATA', struct.pack('<I', 2)))))
    monkeypatch.setattr(I, 'source_walk', lambda *sigs: [(card, ())])
    builder = _list_builder(mesh=lambda path: (path, (-1, -2, 0, 1, 2, 0)), fnv_types={0x71: 'CSNO'},
                            type_keywords=SimpleNamespace(keyword=lambda edid: 0x0300C000 if edid == 'F3NV_CaravanCard'
                                                          else 0))
    items = I.Items(builder, {0x70: ('CCRD', {'FormID': '00000070', 'EditorID': 'CardClubs2b',
                                              'Signature': 'CCRD'})}, {})
    assert items.item(0x70) == 0x03000070 and items.item(0x71) is None
    subs = dict(subrecords(builder.written[0][24:]))
    assert subs[b'FULL'] == b'2 of Clubs\0' and struct.unpack('<If', subs[b'DATA']) == (2, 0.0)
    assert subs[b'KWDA'] == struct.pack('<I', 0x0300C000)
    assert builder.counts['item skipped (not an item: CSNO)'] == 1


def test_cards_whose_script_names_each_other_are_all_filled():
    """Dead Money's five Sierra Madre cards, one script naming all five (the Dead Man's Hand challenge).
    See: docs/fork/fo4_pipeline.md#item-own-script"""
    builder, seen = _list_builder(mesh=lambda model: (model, None)), []
    items = I.Items(builder, {f: ('CCRD', {'FormID': f'{f:08X}', 'EditorID': f'Card{f:X}', 'Signature': 'CCRD'})
                              for f in (0x70, 0x71)}, {})
    subs = {b'FULL': b'Ace\0', b'OBND': bytes(12), b'SCRI': struct.pack('<I', 0x90)}
    items.casino = {0x70: subs, 0x71: subs}
    builder.type_keywords = SimpleNamespace(keyword=lambda name: 0x0300C000)
    builder.scripts = SimpleNamespace(vmad=lambda fid: seen.append([items.item(f) for f in (0x70, 0x71)]) or b'')
    assert items.item(0x70) == 0x03000070
    assert seen == [[0x03000070, 0x03000071]] * 2


def test_a_leveled_list_past_255_entries_lists_equal_parts():
    """FNV's 270-card list: two parts of 135 cards each, the list naming both (FO4's entry count is a byte).
    See: docs/fork/fo4_casino_plan.md#items-built"""
    builder = _list_builder()
    builder.writer.derive_formid = lambda site, key: 0x0300F000 + int(key.split()[1])
    listed = {'FormID': '00000020', 'EditorID': 'RandomCaravanBaseCards'}
    listed.update({k: v for i in range(270) for k, v in ((f'Entry[{i}].Level', '1'), (f'Entry[{i}].Count', '1'),
                                                         (f'Entry[{i}].FormID', f'{0x100 + i:08X}'))})
    records = {0x20: ('LVLI', listed), **{0x100 + i: ('MISC', {'FormID': f'{0x100 + i:08X}'}) for i in range(270)}}
    items = I.Items(builder, records, {}, {'MISC': lambda fid, rec: 0x03000000 | fid})
    assert items.item(0x20) == 0x03000020
    counts = [sum(1 for tag, _ in subrecords(rec[24:]) if tag == b'LVLO') for rec in builder.written]
    assert counts == [135, 135, 2]


def _leveled(fid: int, flags: int, chance_none: int, *entries: tuple) -> tuple:
    """An index() LVLI entry of `entries` [(FormID, count)]."""
    rec = {'FormID': f'{fid:08X}', 'EditorID': f'List{fid:X}', 'LVLF.Flags': str(flags),
           'LVLD.ChanceNone': str(chance_none)}
    for i, (form, count) in enumerate(entries):
        rec.update({f'Entry[{i}].Level': '1', f'Entry[{i}].FormID': f'{form:08X}', f'Entry[{i}].Count': str(count)})
    return 'LVLI', rec


def test_a_use_all_list_gives_its_entries_and_a_random_or_chancy_list_itself(monkeypatch):
    """FO3's security list (Use All: a nested Use All list of armor and baton, a helmet): its entries, counts
    multiplied, an entry's own condition else the list entry's; a random list or one with chance none is itself.
    See: docs/fork/fo4_pipeline.md#outfit-slots"""
    monkeypatch.setattr(I, 'condition_of', lambda fnv, i: 0.6 if (fnv, i) == (0x21, 0) else None)
    records = {0x10: ('ARMO', {}), 0x11: ('WEAP', {}), 0x12: ('ARMO', {}),
               0x20: _leveled(0x20, I.USE_ALL, 0, (0x21, 1), (0x12, 1)),
               0x21: _leveled(0x21, I.USE_ALL, 0, (0x10, 1), (0x11, 2)),
               0x22: _leveled(0x22, 0, 0, (0x10, 1), (0x11, 1)), 0x23: _leveled(0x23, I.USE_ALL, 25, (0x10, 1))}
    items = I.Items(_list_builder(), records, {})
    assert items.given(0x20, 2, 0.3) == [(0x10, 2, 0.6), (0x11, 4, 0.3), (0x12, 2, 0.3)]
    assert items.given(0x22, 1, None) == [(0x22, 1, None)] and items.given(0x23, 1, None) == [(0x23, 1, None)]
    assert not items.wearable(0x21) and all(items.wearable(f) for f in (0x10, 0x12))


def test_an_npc_wears_the_armor_of_a_use_all_list_and_carries_the_rest(monkeypatch):
    """Officer Mack's inventory, one Use All list of armor and a baton: the armor is his outfit, the baton carried.
    See: docs/fork/fo4_pipeline.md#outfit-slots"""
    for module in (I, N):
        monkeypatch.setattr(module, 'condition_of', lambda fnv, i: None)
    taken = {}
    monkeypatch.setattr(N, 'with_inventory', lambda outfit, carried, keep=False: taken.update(o=outfit, c=carried))
    records = {0x10: ('ARMO', {'FormID': '00000010', 'BMDT.BipedFlags': '4'}), 0x11: ('WEAP', {'FormID': '00000011'}),
               0x21: _leveled(0x21, I.USE_ALL, 0, (0x10, 1), (0x11, 1))}
    builder = _list_builder(equipment=SimpleNamespace(fnv={}))
    made = {sig: (lambda fid, rec: 0x03000000 | fid) for sig in ('ARMO', 'WEAP')}
    builder.items = I.Items(builder, records, {}, made)
    npcs = N.Npcs.__new__(N.Npcs)
    npcs.builder, npcs._outfit = builder, lambda fnv, worn: worn
    npcs.source = lambda fnv, flag: {'FormID': '00000001', 'ItemCount': '1', 'Item[0].FormID': '00000021',
                                     'Item[0].Count': '1'}
    npcs._inventory(1)
    assert taken == {'o': [0x03000010], 'c': [(0x03000011, 1, None)]}


def test_a_leveled_list_empty_in_its_source_is_made_empty_and_one_whose_every_entry_drops_is_not():
    """NVDLC03SinkModList, which a script fills; a list that picks one keeps an empty list among its picks.
    See: docs/fork/fo4_pipeline.md#empty-lists"""
    builder = _list_builder()
    records = {0x10: ('WEAP', {'FormID': '00000010'}), 0x20: _leveled(0x20, I.USE_ALL, 0),
               0x21: _leveled(0x21, 0, 0, (0x99, 1)), 0x22: _leveled(0x22, 0, 0, (0x10, 1), (0x20, 1))}
    items = I.Items(builder, records, {}, {'WEAP': lambda fid, rec: 0x03000000 | fid})
    assert items.item(0x20) == 0x03000020 and items.item(0x21) is None and items.item(0x22) == 0x03000022
    counts = [sum(1 for tag, _ in subrecords(rec[24:]) if tag == b'LVLO') for rec in builder.written]
    assert counts == [0, 2] and b'LLCT' not in dict(subrecords(builder.written[0][24:]))


def test_a_form_list_whose_every_entry_drops_is_not_made_but_an_authored_empty_one_is():
    """Every entry unbuilt: no record, None (a property naming it stays unfilled), counted; FNV's empty list
    (scripts fill it) is written empty."""
    builder = _list_builder(fnv_types={0x60: 'CREA'})
    items = I.Items(builder, {0x20: _flst(0x20, 0x60), 0x21: _flst(0x21)}, {})
    assert items.item(0x20) is None and not builder.written
    assert builder.counts['form list not made (no entry converts)'] == 1
    assert builder.counts['form list entry dropped (CREA)'] == 1
    assert items.item(0x21) == 0x03000021 and len(builder.written) == 1


def test_an_item_type_list_holds_the_forms_made_for_its_types_items_and_only_named_lists_are_written():
    """RemoveAllTypedItems' weapon list: the weapons made and a shared stand-in, not one never made nor armor; a
    list no script names is not written.
    See: docs/fork/script_markers.md#removealltypeditems"""
    builder = _list_builder()
    builder.writer.derive_formid = lambda site, key: hash((site, key)) & 0xFFFFFF
    records = {0x10: ('WEAP', {'FormID': '00000010'}), 0x11: ('WEAP', {'FormID': '00000011'}),
               0x12: ('WEAP', {'FormID': '00000012'}), 0x13: ('ARMO', {'FormID': '00000013'})}
    items = I.Items(builder, records, {0x12: 0x0001F669}, {'WEAP': lambda fid, rec: 0x03000000 | fid,
                                                            'ARMO': lambda fid, rec: 0x03000000 | fid})
    items.item(0x10), items.item(0x13)
    fid = items.type_list('TES4ItemType40')
    assert items.type_list('TES4WeapAnimType1') is None
    items.write_type_lists()
    lnam = [struct.unpack('<I', b)[0] for s, b in subrecords(builder.written[-1][24:]) if s == b'LNAM']
    assert struct.unpack('<I', builder.written[-1][12:16])[0] == fid
    assert lnam == [0x0001F669, 0x03000010] and builder.counts['item type lists'] == 1


@pytest.mark.skipif(not SKINNED_FEDORA.exists(), reason='needs the FalloutNV.esm export')
def test_skinned_fnv_headgear_moves_into_the_frame_rigid_headgear_is_drawn_in():
    """The gambler fedora (skinned to Bip01 Head) lands where the rigid suit hat sits on FNV's head mesh; a
    rigid hat has no frame."""
    frame = H.head_frame(SKINNED_FEDORA, FNV_HEAD)
    assert np.allclose(frame[:3, :3], np.eye(3), atol=0.01)
    assert np.allclose(frame[3, :3], (0.0, -0.24, -112.85), atol=0.05)
    assert H.head_frame(RIGID_FEDORA, FNV_HEAD) is None


@pytest.mark.skipif(not FNV_HEAD.exists(), reason='needs the FalloutNV.esm export')
def test_a_hat_hung_from_the_head_bone_lands_upright_on_the_head():
    """The bone's X is up and its Y forward."""
    at = np.array([10.0, 3.0, 0.0]) @ (frame := H.bone_frame(FNV_HEAD))[:3, :3] + frame[3, :3]
    assert np.allclose(at, (0.0, 3.0, 10.0), atol=0.6)


def test_only_an_unflagged_hat_without_face_shapes_hangs_from_the_bone(tmp_path):
    """One flagged Head, or with an .egm beside it, stays in the head's frame."""
    (tmp_path / 'meshes').mkdir()
    (tmp_path / 'meshes' / 'fits.egm').write_bytes(b'')
    meshes = ItemMeshes(tmp_path, hung=frozenset({'cap.nif', 'fits.nif'}))
    assert [meshes._hangs(m) for m in ('Cap.NIF', 'Fits.nif', 'flagged.nif')] == [True, False, False]


def test_the_head_flag_is_read_per_sex():
    """A man's model without MODD is unfitted; the woman's with MOSD's Head bit is not."""
    body = b''.join(struct.pack('<4sH', sig, len(data)) + data for sig, data in
                    ((b'MODL', b'A\\Cap.nif\0'), (b'MOD3', b'B.nif\0'), (b'MOSD', b'\1')))
    assert E.unfitted(SimpleNamespace(body=body)) == {'a\\cap.nif'}


def hat_quad(z: float) -> bytes:
    """A converted-static-like NIF: one lit two-triangle shape facing +Y at y 9, from height `z`."""
    nif = F.NifFile(strings=['Root'])
    pos = np.array([(-1, 9, z), (1, 9, z), (1, 9, z + 2), (-1, 9, z + 2)], float)
    tris = np.array([(0, 1, 2), (0, 2, 3)])
    verts = C.vertices(pos, np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float), np.tile((0.0, 1.0, 0.0), (4, 1)),
                       None, tris)
    nif.blocks = [('NiNode', {'name': 0, 'extra': [], 'controller': -1, 'flags': 14, 'translation': (0.0,) * 3,
                              'rotation': C.IDENTITY, 'scale': 1.0, 'collision': -1, 'children': [1]}),
                  ('BSTriShape', {'name': nif.string('Hat:0'), 'extra': [], 'controller': -1, 'flags': 14,
                                  'translation': (0.0,) * 3, 'rotation': C.IDENTITY, 'scale': 1.0, 'collision': -1,
                                  'bound': (0.0, 9.0, z + 1, 1.5), 'skin': -1, 'shader': 2, 'alpha_property': -1,
                                  'vertex_desc': C.DESC_PLAIN, 'vertices': verts,
                                  'triangles': [tuple(t) for t in tris.tolist()]}),
                  ('BSLightingShaderProperty', C.lighting_shader(nif, 'materials\\fnv\\hat.bgsm', 3, 0)),
                  ('BSShaderTextureSet', {'textures': [''] * C.TEXTURE_SLOTS})]
    return F.write(nif)


def _worn_positions(raw: bytes) -> np.ndarray:
    """The worn shape's vertex positions in a headgear.worn() NIF."""
    back = F.read(raw)
    return B.positions(next(b for k, b in back.blocks if k == 'BSSubIndexTriShape'))


def head_rig(rotation: tuple = C.IDENTITY) -> dict:
    """The mesh, bones and weights of a HeadFit whose skin is one triangle wholly on HEAD."""
    points, tris = np.array([(-1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)]), np.array([(0, 1, 2)])
    mesh = (points, tris, B.surface(points, tris))
    node = {'flags': 0xE, 'translation': (0.0, -0.88, 120.84), 'rotation': rotation, 'scale': 1.0}
    bones = {name: (node, np.array(rotation, float).reshape(3, 3).T, np.zeros(3))
             for name in ('HEAD', 'Head_skin', 'Neck', 'Neck_skin')}
    return {'fo4_mesh': mesh, 'fnv_mesh': mesh, 'bones': bones, 'rows': np.tile((1.0, 0.0, 0.0, 0.0), (3, 1))}


def test_worn_headgear_in_its_skeletons_space_matches_the_same_mesh_in_the_heads_frame():
    """A frame lowering the mesh by 100 gives what the mesh already 100 lower gives."""
    fit = H.HeadFit(1.0, np.eye(3), np.zeros(3), C.IDENTITY, np.zeros((8, 3)), np.zeros((8, 3)),
                    np.zeros((1, 3)), np.zeros((1, 3)), **head_rig())
    frame = np.eye(4)
    frame[3, 2] = -100.0
    moved = _worn_positions(H.worn(hat_quad(100.0), fit, (47,), frame))
    assert np.allclose(moved, _worn_positions(H.worn(hat_quad(0.0), fit, (47,))), atol=1e-2)


def test_worn_headgear_gets_a_file_per_slots_apart_from_its_static(tmp_path):
    """One FNV mesh in slots 46 and 30+46, male and female: three worn files, each made once; the static's
    file (also its world model) is never written over."""
    made = []
    (tmp_path / 'Meshes' / 'fnv').mkdir(parents=True)
    eq = E.Equipment.__new__(E.Equipment)
    eq.weapon_mods = SimpleNamespace(wire=lambda fnv, subs: subs)
    eq.condition = SimpleNamespace(wire_armor=lambda fnv, fid, subs, fields: subs)
    eq.builder, eq.worn_paths = SimpleNamespace(data_dir=tmp_path), {}
    eq.meshes = SimpleNamespace(worn_head=lambda model, sex, slots: made.append(slots) or repr(slots).encode())
    eq.statics = {'hat.nif': ('fnv\\red_beret.nif', b'static')}
    paths = [eq._worn('hat.nif', sex, slots) for sex, slots in
             (('male', (46,)), ('male', (30, 46)), ('female', (46,)), ('male', (46,)))]
    assert paths == ['fnv\\red_beret_worn_46.nif', 'fnv\\red_beret_worn_30_46.nif',
                     'fnv\\red_beret_worn_46_female.nif', 'fnv\\red_beret_worn_46.nif']
    assert made == [(46,), (30, 46), (46,)] and not (tmp_path / 'Meshes' / 'fnv' / 'red_beret.nif').exists()


def test_headgear_puts_fnvs_worn_alternate_textures_on_its_addon():
    """The male model's swap goes after MOD2 (MO2S), none for a female model without alternates; the child addon
    shows the male model fitted to a child, in that swap, for both sexes."""
    eq = E.Equipment.__new__(E.Equipment)
    eq.weapon_mods = SimpleNamespace(wire=lambda fnv, subs: subs)
    eq.condition = SimpleNamespace(wire_armor=lambda fnv, fid, subs, fields: subs)
    taken = []
    eq.builder = SimpleNamespace(counts=collections.Counter())
    eq.meshes = SimpleNamespace(headgear=lambda rec: ((30, 46), False, dict.fromkeys(E.SEXES, 'hat.nif')))
    eq._worn = lambda model, sex, slots: f'{model}_{sex}'
    eq._worn_swaps = lambda fnv, rec, models: [0x0300AAAA, None]
    eq._addon = lambda fnv, rec, template, bod2, models, swaps, child=False: taken.append((models, swaps)) or 7 + child
    eq._world = lambda fnv, rec, addon: {b'MODL': struct.pack('<I', addon)}
    out = eq._headgear(1, {'BMDT.BipedFlags': '1024', 'Male.BipedModel.MODL': 'hat.nif'},
                       {b'MODL': struct.pack('<I', 9)})
    assert taken == [({b'MOD2': 'hat.nif_male', b'MOD3': 'hat.nif_female'}, {b'MO2S': 0x0300AAAA}),
                     (dict.fromkeys((b'MOD2', b'MOD3'), 'hat.nif_child'), dict.fromkeys((b'MO2S', b'MO3S'), 0x0300AAAA))]
    assert out[b'BOD2'] == E._bod2((30, 46)) and out[b'MODL'] == struct.pack('<I', 7) and out[E.CHILD_ADDON] == 8


@pytest.mark.parametrize('made', [('', None), ('fnv\\hat_ground.nif', (-1, -1, 0, 1, 1, 2))])
def test_an_armor_fnv_gives_no_world_model_lies_on_the_ground_as_its_worn_mesh(made, tmp_path):
    """MOD2 is a ground model from the worn mesh, the template's data gone; one that does not convert keeps the
    template's MOD2, data and swap, counted.
    See: docs/fork/fo4_replacements.md#ground-models
    """
    template = [(b'EDID', b'ClothesMobsterhat\0'), (b'MOD2', b'Clothes\\Hat.nif\0'), (b'MO2T', b'data'),
                (b'MO2S', struct.pack('<I', 5)), (b'MOD4', b'Clothes\\HatF.nif\0'), (b'BOD2', bytes(4)),
                (b'INDX', bytes(2)), (b'MODL', struct.pack('<I', 0x216376)), (b'DATA', bytes(12)), (b'FNAM', bytes(8))]
    written = []
    eq = E.Equipment.__new__(E.Equipment)
    eq.weapon_mods = SimpleNamespace(wire=lambda fnv, subs: subs)
    eq.condition = SimpleNamespace(wire_armor=lambda fnv, fid, subs, fields: subs)
    eq.weight_speed = SimpleNamespace(on=False)
    eq.builder = SimpleNamespace(counts=collections.Counter(), writer=SimpleNamespace(
        derive_formid=lambda site, key: 0x0300F00D, add_record=lambda sig, rec: written.append(rec)),
        type_keywords=SimpleNamespace(slots=lambda flags: []), ground_mesh=lambda model: made, data_dir=tmp_path)
    write_new(tmp_path / 'Meshes' / 'fnv' / 'hat_ground.nif', b'')
    eq._swap = lambda *a: None
    eq.fnv, eq.strings, eq.vanilla = {1: {'value': 5, 'weight': 1.0, 'dt': 2.0}}, {}, {'ClothesMobsterhat': template}
    eq.enchantments, eq.ahead = {}, {'ARMO'}
    eq.table = {'HatX': RP.Replacement(RP.BASE, 'ClothesMobsterhat', 'fnv')}
    eq._headgear = lambda fnv, rec, tpl: {b'BOD2': b'\1\0\0\0', **E.Equipment._world(eq, fnv, rec, 0x0300ABCD)}
    eq.armo(1, {'EditorID': 'HatX', 'Male.BipedModel.MODL': 'hat.nif'})
    subs = dict(subrecords(written[0][24:]))
    kept = (b'Clothes\\Hat.nif\0', b'data', struct.pack('<I', 5))
    assert tuple(subs.get(t) for t in (b'MOD2', b'MO2T', b'MO2S')) == (
        kept if not made[0] else (b'fnv\\hat_ground.nif\0', None, None))
    assert subs[b'MODL'] == struct.pack('<I', 0x0300ABCD) and b'MOD4' not in subs
    assert eq.builder.counts["ARMO on the template's world model (FNV has none)"] == (not made[0])


def test_an_armor_no_fnv_mesh_path_takes_is_counted_by_why():
    """No worn model, headgear off the head, a rigid upper body, other slots (a hat with a glove)."""
    assert E._on_template({'BMDT.BipedFlags': '1538'}) == 'no FNV worn model'
    worn = {'Male.BipedModel.MODL': 'x.nif'}
    assert E._on_template({**worn, 'BMDT.BipedFlags': '1538'}) == 'headgear not on the head'
    assert E._on_template({**worn, 'BMDT.BipedFlags': '4'}) == 'rigid upper body'
    assert E._on_template({**worn, 'BMDT.BipedFlags': str(0x410)}) == 'other slots'


@pytest.mark.parametrize('own', ['Male', 'Female'])
def test_a_sex_without_a_worn_model_wears_the_others(own, tmp_path, monkeypatch):
    """A piece with one sex's model is headgear or an outfit on both, whichever sex it is.
    See: docs/fork/fo4_replacements.md#one-sex-armor
    """
    meshes, both = ItemMeshes(tmp_path), dict.fromkeys(SEXES, 'x.nif')
    monkeypatch.setattr(meshes, 'on_head', lambda model, sex: (True, None))
    monkeypatch.setattr(meshes, 'rigid', lambda model: False)
    monkeypatch.setattr(meshes, '_above_hair', lambda slots, models: False)
    piece = {f'{own}.BipedModel.MODL': 'x.nif'}
    assert meshes.headgear({**piece, 'BMDT.BipedFlags': '1538'}) == ((30, 46), False, both)
    assert meshes.outfit({**piece, 'BMDT.BipedFlags': '4'}) == (None, both)
    assert E._on_template({**piece, 'BMDT.BipedFlags': '4'}) == 'rigid upper body'
    assert meshes.outfit({'BMDT.BipedFlags': '4'}) is None


@pytest.mark.parametrize('own, sig', [('male', b'MODS'), ('female', b'MO3S')])
def test_a_borrowed_model_brings_its_alternate_textures(own, sig, tmp_path, monkeypatch):
    """Both sexes and the ground model of a piece with one sex's model take that sex's swap, one record written.
    See: docs/fork/fo4_replacements.md#one-sex-armor
    """
    written, model = [], tmp_path / 'x.nif'
    write_new(model, b'nif')
    monkeypatch.setattr(E, 'files_of', lambda path, root, pose, animated, look: SimpleNamespace(nif=look))
    monkeypatch.setattr(E, 'cached', lambda site, code, key, make: {0: f'materials\\{key[0]}.bgsm'})
    monkeypatch.setattr(E, 'stage_files', lambda *a: None)
    eq = E.Equipment.__new__(E.Equipment)
    eq.swaps, eq.fnv = set(), {1: {'alternates': {sig: [(0, 'outcast')]}}}
    eq.meshes, eq._static = SimpleNamespace(path=lambda m: model), lambda m: (m, b'static')
    eq.builder = SimpleNamespace(
        export_dir=tmp_path, data_dir=tmp_path, counts=collections.Counter(), ground_mesh=lambda m: ('g.nif', None),
        writer=SimpleNamespace(derive_formid=lambda site, key: {'00000001 ' + sig.decode(): 0x0300F00D}[key],
                               add_record=lambda *a: written.append(a)))
    write_new(tmp_path / 'Meshes' / 'g.nif', b'ground')
    rec = {'EditorID': 'Helm', f'{own.title()}.BipedModel.MODL': 'x.nif'}
    assert eq._worn_swaps(1, rec, dict.fromkeys(SEXES, 'x.nif')) == [0x0300F00D] * 2
    assert eq._world_model(1, rec)[b'MO2S'] == struct.pack('<I', 0x0300F00D) and len(written) == 1
    both = {f'{sex.title()}.BipedModel.MODL': 'x.nif' for sex in SEXES}
    assert eq._worn_swaps(1, both, dict.fromkeys(SEXES, 'x.nif')) == [
        0x0300F00D if sex == own else None for sex in SEXES]


def test_a_full_helmet_hides_the_face_and_a_slave_collar_goes_on_the_body():
    """FNV's Head is FO4's 30, 31, 32; headgear over the neck takes both slots, on the body.
    See: docs/fork/fo4_replacements.md#full-helmets
    """
    assert H.slots(0x4E03) == (30, 31, 32, 46, 47, 48, 49) and H.slots(0x1) == (30, 31, 32)
    assert H.slots(0x5000) == (48, 49, 59) and H.slots(0x100) is None and H.slots(0x410) is None
    assert neck_slots(0x8200) == (46, 50) and neck_slots(0x600) is None and neck_slots(0x1000) is None


def _guns(tmp_path) -> 'G.Guns':
    """A Guns over stubs: its data folder under `tmp_path`, every OMOD key and record noted."""
    keys, written = [], []
    guns = G.Guns.__new__(G.Guns)
    guns.builder = SimpleNamespace(export_dir=tmp_path / 'export', data_dir=tmp_path / 'data',
                                   counts=collections.Counter(), keys=keys, written=written,
                                   writer=SimpleNamespace(add_record=lambda sig, rec: written.append(rec),
                                                          derive_formid=lambda site, key: keys.append(key) or 0x0300C0DE))
    guns.strings, guns.converted, guns.turns, guns.guesses, guns.taken = {}, {}, {}, {}, {}
    return guns


def test_choosing_a_gun_writes_none_of_its_fnv_assets_and_building_on_it_does(tmp_path, monkeypatch):
    """choose() reads the conversion only; templates() writes the mesh with its materials, then the gun."""
    guns, written = _guns(tmp_path), []
    monkeypatch.setattr(G, 'files_of', lambda path, root, pose, animated: SimpleNamespace(nif=b'static'))
    monkeypatch.setattr(G, 'gun', SimpleNamespace(in_hand=lambda static, path, rec: static, fnv_nodes=lambda path: {},
                                                  kept_layout=lambda static, nodes: {},
                                                  built=lambda static, nodes, receiver: (np.eye(4), b'gun')))
    monkeypatch.setattr(G, 'write_assets', lambda root, model, data, animated: written.append(model) or (
        'fnv\\weapons\\pistol.nif', None))
    choice = Choice('10mm', (0x10,), 0x10, 'r.nif', {})
    guns.choices = SimpleNamespace(choose=lambda rec, layout, only=None: choice, weapons={'10mm': (1, [])})
    chosen = guns.choose({'Model.MODL': 'Weapons\\Pistol.NIF'})
    assert (chosen[2][0], chosen[2][2]) == ('Weapons\\Pistol.NIF', b'static') and not written and not (tmp_path / 'data').exists()
    (tmp_path / 'data' / 'Meshes' / 'fnv' / 'weapons').mkdir(parents=True)
    guns._read, guns._lift = lambda model: b'receiver', lambda layout, ch: 0.0
    guns._clips = lambda fnv, rec, template, path, receiver, static, guessed=None: None
    guns._part = lambda fnv, rec, fid, placed, props=(): placed[0] and 0x0300C0DE
    guns.fnv_scope = lambda rec, combo: (None, (), None)
    obts = struct.pack('<I', 1) + bytes(10) + b'\1' + b'\0' + bytes(2) + struct.pack('<I', 0x10) + bytes(3)
    guns.templates(0x1234, {'EditorID': 'WeapX'}, choice, [(b'FULL', b'Default\0'), (b'OBTS', obts)], chosen[2], False)
    assert written == ['Weapons\\Pistol.NIF']
    assert (tmp_path / 'data' / 'Meshes' / 'fnv' / 'weapons' / 'pistol_weapx_gun.nif').read_bytes() == b'gun'


def test_guns_sharing_an_fnv_mesh_each_write_their_own_built_mesh():
    """FO3's BB guns share one FNV mesh on three receivers: three files."""
    edids = ('CG02WeapBBGun', 'WeapBBGun', 'WeapUniqueBlackBartsBBGun')
    paths = [G.gun_mesh('fnv\\weapons\\2handrifle\\bbgun01.nif', edid) for edid in edids]
    assert paths[0] == 'fnv\\weapons\\2handrifle\\bbgun01_cg02weapbbgun_gun.nif' and len(set(paths)) == 3


def _guessing_guns(tmp_path, monkeypatch, calls: collections.Counter) -> 'G.Guns':
    """A _guns whose conversion (a source fault for a path with 'bad'), choice, build and clip key count in
    `calls`; the pool makes nothing."""
    def convert(path, root, pose, animated):
        """A conversion counted in `calls`; a SourceFault for a 'bad' path."""
        calls['convert'] += 1
        if 'bad' in str(path):
            raise SF.SourceFault(path, 'broken')
        return SimpleNamespace(nif=b'static')
    guns = _guns(tmp_path)
    monkeypatch.setattr(G, 'files_of', convert)
    monkeypatch.setattr(G, 'warm', lambda jobs, meshes: calls.update(jobs=len(jobs)) or 0)
    monkeypatch.setattr(G, 'gun', SimpleNamespace(
        in_hand=lambda static, path, rec: static, fnv_nodes=lambda path: {},
        kept_layout=lambda static, nodes: {}, receiver_bones=lambda receiver: {},
        built=lambda static, nodes, receiver: calls.update(['built']) or (np.eye(4), b'gun'),
        kept_pieces=lambda nif: ()))
    choice = Choice('10mm', (0x10,), 0x10, 'r.nif', {})
    guns.choices = SimpleNamespace(choose=lambda rec, layout, only=None: calls.update(['chosen']) or choice,
                                   weapons={'10mm': (1, [])}, clip_keywords=lambda subs, combo: ((), ()))
    guns.clips = SimpleNamespace(key=lambda *args: calls.update(['key']) or ('key',), export_meshes=None)
    guns._read, guns.warmed = lambda model: b'receiver', False
    return guns


def test_a_guessed_gun_is_chosen_and_built_once_and_its_fault_counted_by_the_real_pass(tmp_path, monkeypatch):
    """choose() and templates() take warm_clips' guess of a gun (no second conversion, choice, build or key); a
    mesh's source fault the guess met is counted by choose() alone, once."""
    calls, taken = collections.Counter(), []
    monkeypatch.setattr(SF, 'FAULTS', {})
    guns = _guessing_guns(tmp_path, monkeypatch, calls)
    good, bad = {'FormID': '1', 'EditorID': 'WeapA', 'Model.MODL': 'pistol.nif'}, {'FormID': '2', 'Model.MODL': 'bad.nif'}
    guns.predicted = lambda: [(1, good, None, ()), (2, bad, None, ())]
    guns.warm_clips()
    assert calls == {'convert': 2, 'chosen': 1, 'built': 1, 'key': 1, 'jobs': 1} and not SF.FAULTS
    chosen = guns.choose(good)
    assert guns.choose(bad) is None and calls['convert'] == 2 and calls['chosen'] == 1
    assert len(SF.FAULTS) == 1 and guns.builder.counts['guns not on their FNV mesh (a source fault)'] == 1
    (tmp_path / 'data' / 'Meshes' / 'fnv').mkdir(parents=True)
    monkeypatch.setattr(G, 'write_assets', lambda root, model, data, animated: ('fnv\\pistol.nif', None))
    guns._clips = lambda fnv, rec, template, path, receiver, mesh, guessed=None: taken.append(guessed)
    guns._lift, guns.fnv_scope = lambda layout, ch: 0.0, lambda rec, combo: (None, (), None)
    guns._part = lambda fnv, rec, fid, placed, props=(): 0x0300C0DE
    obts = struct.pack('<I', 1) + bytes(10) + b'\1' + b'\0' + bytes(2) + struct.pack('<I', 0x10) + bytes(3)
    guns.templates(1, good, chosen[0], [(b'FULL', b'Default\0'), (b'OBTS', obts)], chosen[2], False)
    assert calls['built'] == 1 and calls['key'] == 1 and taken[0][1] == ('key',)


def test_a_gun_part_copy_is_keyed_on_the_fnv_gun_and_its_attach_point(tmp_path):
    """Not on the vanilla part chosen there, so choosing another moves no FormID."""
    guns = _guns(tmp_path)
    guns.mods = {0x10: [(b'EDID', b'mod_Receiver\0'), (b'MODL', b'r.nif\0'), (b'DATA', bytes(24))]}
    guns.choices = SimpleNamespace(model=lambda fid: 'r.nif', attach=lambda fid: 0x99, names={0x99: 'ap_gun_receiver'})
    assert guns._part(0x1234, {'EditorID': 'WeapX'}, 0x10, ('fnv\\x_gun.nif', 0.0, False)) == 0x0300C0DE
    assert guns.builder.keys == ['00001234 ap_gun_receiver'] and guns.builder.counts['OMOD'] == 1


def test_a_built_in_scope_takes_fnvs_zoom_and_the_lift_its_camera_offset(tmp_path):
    """A scoped FNV gun's scope part gets the props of FNV's own sight FOV and the lift subtracts that zoom's camera
    z; an unscoped gun gets none and the lift falls back to the template's zoom data."""
    guns = _guns(tmp_path)
    guns.zooms = {name: (i, mult, 3.0 * i) for i, (name, mult) in enumerate(
        zip(ZOOMS, (2.0, 4.0, 6.0, 10.0)), start=1)}
    guns.builder.keywords, guns.builder.fo4 = {'HasScope': 7, 'dn_HasScope': 8}, b''
    guns.choices = SimpleNamespace(magnified_scope=lambda combo: 0x55)
    scoped = {'DNAM.Flags1': '68', 'DNAM.Flags2': '8', 'DNAM.SightFOV': '35.0'}
    scope, props, camera_z = guns.fnv_scope(scoped, (0x55,))
    assert scope == 0x55 and camera_z == 3.0 and len(props) == 5
    assert guns.clip_lift(10.0, [], (), camera_z) == 7.0
    assert guns.fnv_scope(dict(scoped, **{'DNAM.Flags2': '8200'}), (0x55,)) == (None, (), None)
    assert guns.clip_lift(10.0, []) == 10.0


def test_a_copy_keeps_only_its_default_mod_combination(tmp_path):
    """default_only cuts a template's object template (OBTE ... STOP) to its default combination; a record with
    no combination gets None."""
    guns = _guns(tmp_path)
    default, loot = bytearray(20), bytearray(20)
    default[G.OBTS_DEFAULT] = 1
    template = [(b'EDID', b'x\0'), (b'OBTE', struct.pack('<I', 2)), (b'OBTF', b''), (b'FULL', b'Default\0'),
                (b'OBTS', bytes(default)), (b'OBTF', b''), (b'FULL', b'Standard Epic\0'), (b'OBTS', bytes(loot)),
                (b'STOP', b'')]
    block = guns.default_only(template)
    assert block == [(b'OBTE', struct.pack('<I', 1)), (b'OBTF', b''), (b'FULL', b'Default\0'),
                     (b'OBTS', bytes(default)), (b'STOP', b'')]
    assert guns.default_only([(b'EDID', b'x\0')]) is None
