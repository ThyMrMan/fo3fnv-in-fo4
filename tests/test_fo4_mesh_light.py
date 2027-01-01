"""The light a light record's mesh holds (nif.mesh_light): its place, its blocks and the keys that drive it.

See: docs/fork/fo4_pipeline.md#mesh-lights
"""

import os
from pathlib import Path

import pytest

from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.nif import blocks as K
from fo4_import.nif import convert_static as C
from fo4_import.nif import file as F
from fo4_import.nif.mesh_light import add_light, mesh_light
from fo4_import.nif.scene_nodes import LIGHT_NODE, placed_nodes

EXPORT = Path(os.environ.get('F3NV_EXPORT') or Path(__file__).resolve().parents[1] / 'export') / 'FalloutNV.esm'
NEEDS_EXPORT = pytest.mark.skipif(not EXPORT.exists(), reason='no FNV export')
#: The blocks a light mesh has and no other does.
LIGHT_BLOCKS = ('NiPointLight', 'NiLightColorController', 'NiLightDimmerController', 'NiLightRadiusController')


def _node(name: str, height: float, *children):
    """An FNV NiNode `height` up, holding `children`."""
    node = C.NifFormat.NiNode()
    node.name, node.translation.z, node.scale = name.encode(), height, 1.0
    node.rotation.set_identity()
    node.num_children = len(children)
    node.children.update_size()
    for i, child in enumerate(children):
        node.children[i] = child
    return node


def _light(name: str, height: float):
    """An FNV point light `height` up, its dimmer on a controller that runs by itself."""
    light = C.NifFormat.NiPointLight()
    light.name, light.translation.z, light.scale, light.dimmer = name.encode(), height, 1.0, 0.75
    light.rotation.set_identity()
    light.controller = C.NifFormat.NiLightDimmerController()
    light.controller.flags, light.controller.stop_time = 0x48, 2.0
    light.controller.interpolator = C.NifFormat.NiFloatInterpolator()
    light.controller.interpolator.float_value = 0.5
    return light


def _written(root) -> tuple:
    """(NifFile read back, {id(FNV controller): block}) of FNV `root`'s nodes and light."""
    nif = F.NifFile()
    nif.blocks.append(('NiNode', {
        'name': nif.string('root'), 'extra': [], 'controller': -1, 'flags': 14, 'translation': (0.0, 0.0, 0.0),
        'rotation': (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0), 'scale': 1.0, 'collision': -1, 'children': []}))
    made = add_light(nif, root, placed_nodes(nif, root, {id(root): 0}, 14, True), 14)
    return F.read(F.write(nif)), made


def test_the_light_sits_under_its_node_as_fallout_4_names_it():
    """FNV's AttachLight becomes P-AttachLight, and the light under a flattened node keeps its place in it."""
    light = _light('object0', 2.0)
    nif, made = _written(_node('root', 0.0, _light('other', 1.0), _node('AttachLight', 100.0, _node('Omni01', 5.0, light))))
    spot = next(b for _, b in nif.blocks if b.get('name', -1) >= 0 and nif.strings[b['name']] == LIGHT_NODE)
    assert spot['translation'][2] == 100.0 and len(spot['children']) == 1
    kind, block = nif.blocks[spot['children'][0]]
    assert (kind, nif.strings[block['name']], block['translation'][2], block['dimmer']) == (
        'NiPointLight', 'object0', 7.0, 0.75)
    assert made == {id(light.controller): block['controller']}


def test_a_lights_own_controller_runs_by_itself():
    """A controller no manager drives keeps its flags, its span and its interpolator."""
    nif, _ = _written(_node('root', 0.0, _light('object0', 2.0)))
    light = next(i for i, (k, _) in enumerate(nif.blocks) if k == 'NiPointLight')
    kind, drive = nif.blocks[nif.blocks[light][1]['controller']]
    assert (kind, drive['flags'], drive['stop'], drive['target']) == ('NiLightDimmerController', 0x48, 2.0, light)
    assert nif.blocks[drive['interpolator']][1]['value'] == 0.5


def test_a_node_without_a_light_leaves_the_engine_to_make_one():
    """A light elsewhere in the mesh is not the record's: both engines look under the node alone."""
    root = _node('root', 0.0, _light('other', 1.0), _node('AttachLight', 100.0))
    nif, made = _written(root)
    assert mesh_light(root) is None and made == {} and 'NiPointLight' not in [k for k, _ in nif.blocks]
    assert LIGHT_NODE in nif.strings


@NEEDS_EXPORT
def test_a_klaxons_sequences_drive_its_light():
    """Each of the klaxon's three sequences keys the color of the light under its node, found in the palette."""
    mesh = EXPORT / 'meshes/dungeons/vault/roomu/klaxonglow.nif'
    if not mesh.exists():
        pytest.skip('the export has no meshes')
    nif = F.read(F.write(C.convert(str(mesh), str(EXPORT)).nif))
    light = next(i for i, (k, _) in enumerate(nif.blocks) if k == 'NiPointLight')
    drive = nif.blocks[light][1]['controller']
    assert nif.blocks[drive][1]['target'] == light and nif.blocks[drive][0] == 'NiLightColorController'
    sequences = [b for k, b in nif.blocks if k == 'NiControllerSequence']
    tracks = [[c for c in s['blocks'] if c['controller'] == drive] for s in sequences]
    assert [nif.strings[s['name']] for s in sequences] == ['Forward', 'Left', 'Backward'] and all(map(len, tracks))
    assert {(nif.strings[c['node']], nif.strings[c['controller_type']], nif.strings[c['controller_id']])
            for t in tracks for c in t} == {('object0', 'NiLightColorController', 'Diffuse')}
    assert ('object0', light) in next(b for k, b in nif.blocks if k == 'NiDefaultAVObjectPalette')['objects']


@pytest.mark.skipif(not (FALLOUT4_DIR / 'Data').exists(), reason='needs Fallout 4')
def test_vanillas_light_blocks_round_trip():
    """Vanilla's staged light: each light block is read to its exact length and packed back the same."""
    data = Archives(FALLOUT4_DIR / 'Data', 'Fallout4 - Meshes.ba2').read(
        'meshes\\effects\\workingexamples\\animatedlightstages.nif')
    _, entries, pos = F.read_header(data)
    seen = set()
    for kind, size in entries:
        raw, pos = data[pos:pos + size], pos + size
        if kind in LIGHT_BLOCKS:
            r = K.Reader(raw)
            assert F.BLOCKS[kind][1](F.BLOCKS[kind][0](r)) == raw and r.pos == len(raw), kind
            seen.add(kind)
    assert seen == set(LIGHT_BLOCKS)
