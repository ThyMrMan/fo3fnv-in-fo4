"""The bones of a skeleton.nif: names, parents and local transforms, parents before children.

Transforms are `(t)(q)(s)` local to the parent, quaternions in Havok's x, y, z,
w order (a NIF matrix is row-vector). The root bone's parent is -1.
"""

import math
from dataclasses import dataclass

from asset_convert.nif.pyffi_monkey_patch import apply_patches
apply_patches()
from pyffi.formats.nif import NifFormat

#: Root node name the engine binds the behavior graph through; a rig that keeps its authored root never binds.
ROOT_BONE_NAME = 'NPC Root [Root]'

#: Authored rig root spelling -> ROOT_BONE_NAME. See: docs/commentary/asset_convert_creature.md#root-bone-rename
BONE_RENAMES = {'Bip01': ROOT_BONE_NAME, 'Bip02': ROOT_BONE_NAME,
                'Root Bone': ROOT_BONE_NAME}

#: Equip nodes, source spelling -> the name our creature rigs give them. See: docs/commentary/asset_convert_creature.md
ATTACH_RENAMES = {
    'Weapon': 'WEAPON',
    'Torch': 'SHIELD',
    'Quiver': 'QUIVER',
    'Shield': 'SHIELD',
}
BONE_RENAMES.update(ATTACH_RENAMES)


@dataclass
class Bone:
    name: str
    parent: int
    translation: tuple
    quat_xyzw: tuple
    scale: float


def mat33_to_quat_xyzw(m) -> tuple:
    """PyFFI Matrix33 (row-vector convention) → unit quaternion (x,y,z,w).

    Shepperd's method on the row-convention matrix directly yields the
    rotation NIF applies to row vectors; validated below by reconstructing
    the matrix (see nif_local_transforms round-trip in tests).
    """
    m00, m01, m02 = m.m_11, m.m_12, m.m_13
    m10, m11, m12 = m.m_21, m.m_22, m.m_23
    m20, m21, m22 = m.m_31, m.m_32, m.m_33
    trace = m00 + m11 + m22
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        w = 0.25 * s
        x = (m12 - m21) / s
        y = (m20 - m02) / s
        z = (m01 - m10) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        w = (m12 - m21) / s
        x = 0.25 * s
        y = (m10 + m01) / s
        z = (m20 + m02) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        w = (m20 - m02) / s
        x = (m10 + m01) / s
        y = 0.25 * s
        z = (m21 + m12) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        w = (m01 - m10) / s
        x = (m20 + m02) / s
        y = (m21 + m12) / s
        z = 0.25 * s
    n = math.sqrt(w * w + x * x + y * y + z * z)
    return (x / n, y / n, z / n, w / n)


def _node_name(node) -> str:
    return bytes(node.name).decode('latin-1').rstrip('\x00')


def find_skeleton_root(nif_data):
    """The rig root bone: the file root when it is one itself, else the first
    NiNode child of the file root that has NiNode children — 'Bip01' on every
    Oblivion creature skeleton (Scene Root itself is the file node, not a bone).

    Morrowind authors some rigs with no scene node, so the file root IS the
    bone.
    See: docs/commentary/fo3fnv_export_morrowind.md#rig-root-is-the-file-root
    """
    for root in nif_data.roots:
        if not isinstance(root, NifFormat.NiNode):
            continue
        if _node_name(root) in BONE_RENAMES:
            return root
        candidates = [c for c in root.children
                      if isinstance(c, NifFormat.NiNode)]
        for c in candidates:
            if any(isinstance(gc, NifFormat.NiNode) for gc in c.children):
                return c
        if candidates:
            return candidates[0]
    raise ValueError('no NiNode bone root found')


def collect_bones(root_node) -> list:
    """DFS the NiNode tree into a parent-before-child Bone list."""
    bones = []

    def visit(node, parent_idx):
        idx = len(bones)
        raw = _node_name(node)
        bones.append(Bone(
            name=BONE_RENAMES.get(raw, raw),
            parent=parent_idx,
            translation=(float(node.translation.x), float(node.translation.y),
                         float(node.translation.z)),
            quat_xyzw=mat33_to_quat_xyzw(node.rotation),
            scale=float(node.scale),
        ))
        for child in node.children:
            if isinstance(child, NifFormat.NiNode):
                visit(child, idx)

    visit(root_node, -1)
    return bones


def load_skeleton_bones(skeleton_nif_path: str) -> list:
    data = NifFormat.Data()
    with open(skeleton_nif_path, 'rb') as f:
        data.read(f)
    return collect_bones(find_skeleton_root(data))
