"""Where a converted mesh's nodes put its shapes, and the box around them (OBND)."""

import numpy as np

#: OBND's range: six signed 16-bit coordinates.
OBND_RANGE = (-32768, 32767)


def _matrix(block: dict) -> np.ndarray:
    """A node's or shape's local transform as a 4x4 matrix (rotation rows, then translation and scale)."""
    out = np.eye(4)
    out[:3, :3] = np.array(block['rotation']).reshape(3, 3) * block['scale']
    out[:3, 3] = block['translation']
    return out


def placements(nif) -> dict:
    """{block index: 4x4 transform into the root's space} of every node and shape under the root, without the
    packed ones (bytes, as a worn body's skinned shapes are)."""
    out, todo = {0: _matrix(nif.blocks[0][1])}, [0]
    while todo:
        parent = todo.pop()
        for child in nif.blocks[parent][1].get('children', []):
            if child >= 0 and child not in out and isinstance(nif.blocks[child][1], dict):
                out[child] = out[parent] @ _matrix(nif.blocks[child][1])
                todo.append(child)
    return out


def placed_points(block: dict, placement: np.ndarray) -> np.ndarray:
    """Shape `block`'s vertices moved by 4x4 `placement` (placements)."""
    return np.array([v['position'] for v in block['vertices']], dtype=float) @ placement[:3, :3].T + placement[:3, 3]


def mesh_bounds(nif) -> 'tuple | None':
    """OBND: the integer box around every shape where its nodes put it, held in OBND_RANGE; None for no shape."""
    points = [placed_points(nif.blocks[i][1], at) for i, at in placements(nif).items()
              if nif.blocks[i][0] == 'BSTriShape' and nif.blocks[i][1]['vertices']]
    if not points:
        return None
    pts = np.concatenate(points)
    lo, hi = np.floor(pts.min(axis=0)), np.ceil(pts.max(axis=0))
    return tuple(int(v) for v in np.clip(np.concatenate([lo, hi]), *OBND_RANGE))
