"""FNV nodes Fallout 4's engine reads (nif.scene_nodes): billboards, blast radius and beam ends.

See: docs/fork/fo4_pipeline.md#projectile-looks
"""

import os
from pathlib import Path

import pytest

from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.nif import convert_static as C
from fo4_import.nif import file as F
from fo4_import.nif.scene_nodes import BEAM_END, BILLBOARD, BLAST_RADIUS, beam_ends, fo4_name, placed_nodes
from fo4_import.nif.outfit import fnv_nif

EXPORT = Path(os.environ.get('F3NV_EXPORT') or Path(__file__).resolve().parents[1] / 'export') / 'FalloutNV.esm'
NEEDS_EXPORT = pytest.mark.skipif(not EXPORT.exists(), reason='no FNV export')


def _node(kind: str, name: str, *children):
    """An FNV node of type `kind` with `children`."""
    node = getattr(C.NifFormat, kind)()
    node.name = name.encode()
    node.num_children = len(children)
    node.children.update_size()
    for i, child in enumerate(children):
        node.children[i] = child
    return node


def _scene() -> tuple:
    """(root, NifFile holding only its root node): a billboard holding a beam end, and a blast radius node."""
    board = _node('NiBillboardNode', 'Glow', _node('NiNode', 'BeamEnd01'))
    board.billboard_mode = 1
    nif = F.NifFile()
    nif.blocks.append(('NiNode', {'name': nif.string('root'), 'children': []}))
    return _node('NiNode', 'root', board, _node('NiNode', BLAST_RADIUS), _node('NiNode', 'BeamEndA')), nif


def test_engine_nodes_are_kept_and_a_beam_end_is_renamed():
    """The billboard keeps its type and mode, the beam end under it FO4's name; another name is flattened."""
    root, nif = _scene()
    placed_nodes(nif, root, {id(root): 0}, 0xE, True)
    found = {nif.strings[b['name']]: (k, b.get('mode'), [nif.strings[nif.blocks[c][1]['name']] for c in b['children']])
             for k, b in nif.blocks[1:]}
    assert found == {'Glow': (BILLBOARD, 1, [BEAM_END]), BEAM_END: ('NiNode', None, []),
                     BLAST_RADIUS: ('NiNode', None, [])}
    assert beam_ends(root) and fo4_name(root.children[2]) == 'BeamEndA'


def test_a_held_mesh_keeps_no_billboard():
    """A weapon, creature or worn mesh flattens its billboards as before."""
    root, nif = _scene()
    placed_nodes(nif, root, {id(root): 0}, 0xE, False)
    assert BILLBOARD not in [k for k, _ in nif.blocks]


@NEEDS_EXPORT
def test_fnvs_laser_and_tesla_beams_end_in_fo4s_node():
    """Both stretch from a billboard to a BeamEnd at 2048; the green laser names no end."""
    for name in ('projectiles/testlaserbeamsteady.nif', 'dlc03/projectiles/dlc03teslamainbeam.nif'):
        nif = F.read(F.write(C.convert(str(EXPORT / 'meshes' / name), str(EXPORT)).nif))
        ends = [b for k, b in nif.blocks if k == 'NiNode' and nif.strings[b['name']] == BEAM_END]
        assert [round(b['translation'][1]) for b in ends] == [2048] and BILLBOARD in [k for k, _ in nif.blocks]
    assert not beam_ends(fnv_nif(EXPORT / 'meshes/effects/nv/weaponeffects/lasergreenprojectile.nif'))


@NEEDS_EXPORT
def test_the_frag_blast_keeps_its_radius_node_and_sphere_emitters():
    """ExplosionGrenadeFrag keeps what the engine scales, plays and emits."""
    nif = F.read(F.write(C.convert(str(EXPORT / 'meshes/effects/explosiongrenadefrag.nif'), str(EXPORT)).nif))
    assert BLAST_RADIUS in [nif.strings[b['name']] for k, b in nif.blocks if k == 'NiNode']
    assert 'NiPSysSphereEmitter' in [k for k, _ in nif.blocks] and 'SpecialIdle_AreaEffect' in nif.strings


@pytest.mark.skipif(not FALLOUT4_DIR.exists(), reason='needs Fallout 4')
def test_vanillas_billboards_round_trip():
    """Vanilla's red laser beam: read and written byte for byte."""
    raw = Archives(FALLOUT4_DIR / 'Data', 'Fallout4 - Meshes.ba2').read('meshes\\effects\\laserbeamfocusred01.nif')
    nif = F.read(raw)
    assert [b['mode'] for k, b in nif.blocks if k == BILLBOARD] and F.write(nif) == raw
