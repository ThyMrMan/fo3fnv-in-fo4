"""The nodes of an FNV mesh that move by their own controllers (nif.own_motion) and where their shapes then lie.

See: docs/fork/fo4_pipeline.md#own-motion
"""

import os
from pathlib import Path

import pytest

from fo4_import.nif import convert_static as C
from fo4_import.nif import file as F
from fo4_import.nif.own_motion import movers, run
from fo4_import.nif.placement import mesh_bounds

EXPORT = Path(os.environ.get('F3NV_EXPORT') or Path(__file__).resolve().parents[1] / 'export') / 'FalloutNV.esm'
NEEDS_EXPORT = pytest.mark.skipif(not EXPORT.exists(), reason='no FNV export')
#: FNV controller flags: loops; plays once; plays once from the moment an effect appears; run by a manager.
LOOPS, ONCE, AT_START, MANAGED = 72, 76, 69, 108


def _holding(node, *children):
    """FNV `node` with `children`."""
    node.num_children = len(children)
    node.children.update_size()
    for i, child in enumerate(children):
        node.children[i] = child
    return node


def _turning(flags: int, angles=(0.0, 3.0), shape: bool = True):
    """An FNV node a controller of its own turns through `angles`, holding a shape or nothing."""
    node = _holding(C.NifFormat.NiNode(), *([C.NifFormat.NiTriShape()] if shape else []))
    node.name = b'Blades'
    node.controller = C.NifFormat.NiTransformController()
    node.controller.flags, node.controller.stop_time = flags, 2.0
    interp = node.controller.interpolator = C.NifFormat.NiTransformInterpolator()
    data = interp.data = C.NifFormat.NiTransformData()
    data.num_rotation_keys, data.rotation_type = 1, 4
    data.xyz_rotations.update_size()
    for group in data.xyz_rotations:
        group.num_keys, group.interpolation = len(angles), 1
        group.keys.update_size()
        for key, time, angle in zip(group.keys, (0.0, 2.0), angles):
            key.time, key.value = time, angle
    return node


def _swimming():
    """An FNV node that follows a path for 30 seconds and starts over, holding a shape."""
    node = _turning(LOOPS)
    interp = node.controller.interpolator = C.NifFormat.NiPathInterpolator()
    interp.unknown_short, interp.pos_data, interp.float_data = 16, C.NifFormat.NiPosData(), C.NifFormat.NiFloatData()
    for group in (interp.pos_data.data, interp.float_data.data):
        group.num_keys, group.interpolation = 2, 1
        group.keys.update_size()
        group.keys[1].time = 30.0
    interp.pos_data.data.keys[1].value.x = 500.0
    interp.float_data.data.keys[1].value = 1.0
    return node


def _root(*children, flags: int = 1):
    """An FNV mesh root holding `children`, its BSXFlags `flags` (1: animated)."""
    root = _holding(C.NifFormat.NiNode(), *children)
    extra = C.NifFormat.BSXFlags()
    extra.name, extra.integer_data = b'BSX', flags
    root.add_extra_data(extra)
    return root


def _fo4_node(nif, name: str, children: list, height: float = 0.0) -> tuple:
    """A FO4 NiNode block `height` up."""
    return ('NiNode', {'name': nif.string(name), 'extra': [], 'controller': -1, 'flags': 14,
                       'translation': (0.0, 0.0, height), 'rotation': C.IDENTITY, 'scale': 1.0, 'collision': -1,
                       'children': children})


@pytest.mark.parametrize('node', [_turning(LOOPS), _turning(AT_START), _swimming()])
def test_a_loop_an_effects_start_and_a_path_move(node):
    """Both engines run these by themselves."""
    assert [found for found, _ in movers(_root(node))] == [node]


@pytest.mark.parametrize('node', [
    _turning(ONCE), _turning(MANAGED), _turning(LOOPS, (1.0, 1.0)), _turning(LOOPS, shape=False)])
def test_a_leftover_and_a_still_node_stay(node):
    """So do a sequence's node and one with nothing drawn under it."""
    assert movers(_root(node)) == []


def test_a_mesh_without_the_animated_bit_stands_still():
    """FNV runs no controller of it."""
    assert movers(_root(_turning(LOOPS), flags=2)) == []


def test_the_controllers_keep_their_keys():
    """Flags, span and keys are FNV's, a path stays a path, and both survive writing and reading."""
    blades, fish = _turning(LOOPS), _swimming()
    nif = F.NifFile()
    nif.blocks += [_fo4_node(nif, 'root', [1, 2]), _fo4_node(nif, 'Blades', []), _fo4_node(nif, 'Fish', [])]
    assert run(nif, movers(_root(blades, fish)), {id(blades): 1, id(fish): 2}) == 2
    blocks = F.read(F.write(nif)).blocks
    turn, swim = (blocks[blocks[i][1]['controller']][1] for i in (1, 2))
    assert [(c['flags'], c['stop'], c['target']) for c in (turn, swim)] == [(LOOPS, 2.0, 1), (LOOPS, 2.0, 2)]
    keys = blocks[blocks[turn['interpolator']][1]['data']][1]
    assert keys['xyz'][2]['keys'] == [(0.0, 0.0), (2.0, 3.0)]
    kind, path = blocks[swim['interpolator']]
    assert (kind, path['flags']) == ('NiPathInterpolator', 16)
    assert blocks[path['path']][1]['keys']['keys'][1] == (30.0, 500.0, 0.0, 0.0)
    assert blocks[path['percent']][1]['keys']['keys'] == [(0.0, 0.0), (30.0, 1.0)]


def test_bounds_count_a_shape_where_its_node_puts_it():
    """A shape's vertices are in its node's space."""
    nif = F.NifFile()
    shape = {'vertices': [{'position': (0.0, 0.0, 0.0)}, {'position': (1.0, 2.0, 3.0)}], 'translation': (0.0, 0.0, 0.0),
             'rotation': C.IDENTITY, 'scale': 1.0}
    nif.blocks += [_fo4_node(nif, 'root', [1]), _fo4_node(nif, 'Blades', [2], 100.0), ('BSTriShape', shape)]
    assert mesh_bounds(nif) == (0, 0, 100, 1, 2, 103)


def test_bounds_pass_over_a_worn_shape():
    """A creature body's skinned shapes are packed bytes, without bounds."""
    nif = F.NifFile()
    nif.blocks += [_fo4_node(nif, 'root', [1]), ('BSSubIndexTriShape', b'packed')]
    assert mesh_bounds(nif) is None


@NEEDS_EXPORT
def test_a_fan_wall_turns_its_blades():
    """The blades hang under the node that turns, in a mesh marked animated."""
    nif = C.convert(str(EXPORT / 'meshes/dungeons/utility/bays/utlbaywalltallmid05.nif')).nif
    fans = [b for k, b in nif.blocks if k == 'NiTransformController']
    assert fans and all(f['flags'] == LOOPS for f in fans)
    assert any(nif.blocks[c][0] == 'BSTriShape' for c in nif.blocks[fans[0]['target']][1]['children'])
    assert next(b for k, b in nif.blocks if k == 'BSXFlags')['value'] & 1
