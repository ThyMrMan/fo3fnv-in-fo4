"""The FO4 nodes made for a mesh's kept FNV nodes.

See: docs/fork/fo4_build_speed.md#kept-nodes
"""

from types import SimpleNamespace

from fo4_import.nif.animation import add_nodes
from fo4_import.nif.file import NifFile


class _Node(SimpleNamespace):
    """A stand-in FNV node counting the walks of the tree under it."""

    def tree(self):
        """This node, then all under it, depth first."""
        self.walks = getattr(self, 'walks', 0) + 1
        out, waiting = [], [self]
        while waiting:
            node = waiting.pop()
            out.append(node)
            waiting += reversed(node.children)
        return iter(out)


def _node(name: str, *children) -> _Node:
    """A node named `name` over `children`."""
    turn = SimpleNamespace(as_list=lambda: [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    return _Node(name=name.encode(), children=list(children), scale=1.0, rotation=turn,
                 translation=SimpleNamespace(x=1.0, y=2.0, z=3.0))


def test_each_kept_node_hangs_under_its_parent_and_the_tree_is_walked_once():
    """Walking it again for every node took minutes on Point Lookout's 1,279-node mansion windows."""
    leaf, side = _node('leaf'), _node('side')
    arm = _node('arm', leaf)
    root = _node('root', arm, side)
    nif = NifFile()
    nif.blocks.append(('NiNode', {'children': []}))
    index = add_nodes(nif, [arm, leaf, side], root, 14)
    assert index == {id(root): 0, id(arm): 1, id(leaf): 2, id(side): 3}
    assert [block['children'] for _, block in nif.blocks] == [[1, 3], [2], [], []]
    assert root.walks == 1
