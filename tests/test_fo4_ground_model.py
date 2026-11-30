"""A ground model made from an FNV armor's worn mesh (nif.ground_model).

See: docs/fork/fo4_replacements.md#ground-models
"""

import os
from pathlib import Path

import pytest

from fo4_import.nif import convert_static as C
from fo4_import.nif import file as F
from fo4_import.nif import ground_model as G
from fo4_import.nif import hknp_write
from fo4_import.nif.elric import without_shapes
from tests.test_fo4_items_audit import hat_quad

EXPORT = Path(os.environ.get('F3NV_EXPORT') or Path(__file__).resolve().parents[1] / 'export') / 'FalloutNV.esm'


def test_a_shape_taken_off_takes_its_own_blocks():
    """The shape's shader and textures go with it, the rest renumbered."""
    nif = F.read(hat_quad(0.0))
    names = frozenset(nif.strings[b['name']] for k, b in nif.blocks if k == 'BSTriShape')
    without_shapes(nif, frozenset())
    before = len(nif.blocks)
    without_shapes(nif, names)
    assert before > 1 and [k for k, _ in nif.blocks] == ['NiNode'] and F.read(F.write(nif))


@pytest.mark.skipif(not EXPORT.exists(), reason='no FNV export')
def test_boones_shirt_stands_on_the_origin_without_skin_or_caps():
    """Boone's outfit: arms and caps left out, centred, standing on z 0, in a convex body FO4 physics takes."""
    path = EXPORT / 'meshes' / 'armor' / 'boone' / 'boone01.nif'
    names = G.not_worn(path)
    assert {'Arms:0', 'MeatCapBody:0'} <= names
    static = F.write(C.convert(str(path), str(EXPORT), None, False).nif)
    made, box = G.ground(static, names, G.body_template(EXPORT / 'meshes' / G.BODY_TEMPLATE))
    nif = F.read(made)
    assert box[2] == 0 and abs(box[0] + box[3]) <= 1 and [k for k, _ in nif.blocks].count('BSTriShape') == 2
    assert hknp_write.finish(nif) is not None
