"""The FNV nodes a flattened mesh still keeps because Fallout 4's engine reads the node itself.

Range nodes (a damage stage, blast or debris node) and billboards keep their
type; an explosion's BlastRadiusNode (the engine scales the model by the
blast's radius over its distance), a beam's end node (it stretches the beam
to the hit over its Y) and a light's place are plain nodes it finds by name.

See: docs/fork/fo4_pipeline.md#damage-stages
See: docs/fork/fo4_pipeline.md#projectile-looks
See: docs/fork/fo4_pipeline.md#mesh-lights
"""

import re

from fo4_import.nif.collision import node_transform
from fo4_import.nif.file import NifFile
from fo4_import.nif.fnv_file import parent_map

#: Range nodes FNV and FO4 share: a damage stage (children shown at its stages), a blast node, a debris node.
RANGE_NODES = ('BSDamageStage', 'BSBlastNode', 'BSDebrisNode')
#: Flags of 226 of vanilla's 243 range nodes (Coupe01_Postwar's): hidden until the engine shows its stage.
RANGE_FLAGS = 0x2000000F
#: A node turned to the camera: the same block and modes in both games (216 vanilla FO4 meshes).
BILLBOARD = 'NiBillboardNode'
#: The nodes Fallout4.exe looks up by name: an explosion's radius, a beam's end, a light's place.
BLAST_RADIUS, BEAM_END, LIGHT_NODE = 'BlastRadiusNode', 'BeamEnd', 'P-AttachLight'
#: FNV's name of the light's place.
FNV_LIGHT_NODE = 'AttachLight'
#: FNV's beam end names (DLC03 numbers its own: BeamEnd01).
BEAM_ENDS = re.compile(BEAM_END + r'\d*\Z')


def owner(geom, parents: dict, root, nodes: dict):
    """The nearest of `geom`'s ancestors (`parents`: parent_map) among the kept `nodes` ({id(FNV node): index},
    the root included)."""
    current = parents.get(id(geom), root)
    while id(current) not in nodes:
        current = parents.get(id(current), root)
    return current


def fo4_name(node) -> str:
    """FNV `node`'s name in FO4: a beam end's BEAM_END, a light's place LIGHT_NODE."""
    name = node.name.decode('cp1252')
    return BEAM_END if BEAM_ENDS.match(name) else LIGHT_NODE if name == FNV_LIGHT_NODE else name


def placed_nodes(nif: NifFile, root, nodes: dict, flags: int, billboards: bool) -> dict:
    """`nodes` ({id(FNV node): FO4 index}) and FNV `root`'s engine nodes (module notes; billboards when
    `billboards`): a kept one made its type in place, another added under its nearest kept ancestor in that
    one's space, with `flags` or a range node's. What sits under one then goes under it."""
    placed, parents = dict(nodes), parent_map(root)
    for node in root.tree():
        kind = type(node).__name__
        named = hasattr(node, 'children') and fo4_name(node) in (BLAST_RADIUS, BEAM_END, LIGHT_NODE)
        if node is root or not (kind in RANGE_NODES or named or kind == BILLBOARD and billboards):
            continue
        if id(node) not in placed:
            placed[id(node)] = _add(nif, node, owner(node, parents, root, placed), placed, flags)
        block = nif.blocks[placed[id(node)]][1]
        block['name'] = nif.string(fo4_name(node))
        if kind in RANGE_NODES:
            block['flags'] = RANGE_FLAGS
            low, rest = int(node.unknown_byte_1), int(node.unknown_short_2)
            block['range'] = (low, rest & 0xFF, rest >> 8)
        elif kind == BILLBOARD:
            block['mode'] = int(node.billboard_mode)
        nif.blocks[placed[id(node)]] = (kind if kind in (*RANGE_NODES, BILLBOARD) else 'NiNode', block)
    return placed


def _add(nif: NifFile, node, parent, placed: dict, flags: int) -> int:
    """Append FNV `node` as a NiNode under `placed` FNV `parent`, in that one's space; its index."""
    translation, rotation, scale = node_transform(node, parent)
    nif.blocks.append(('NiNode', {
        'name': nif.string(fo4_name(node)), 'extra': [], 'controller': -1, 'flags': flags, 'collision': -1,
        'translation': translation, 'rotation': rotation, 'scale': scale, 'children': []}))
    nif.blocks[placed[id(parent)]][1]['children'].append(len(nif.blocks) - 1)
    return len(nif.blocks) - 1


def beam_ends(root) -> bool:
    """Whether FNV mesh `root` names a beam's end."""
    return any(hasattr(n, 'children') and n is not root and fo4_name(n) == BEAM_END for n in root.tree())
