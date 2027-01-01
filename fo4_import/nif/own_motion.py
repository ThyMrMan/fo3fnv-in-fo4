"""The nodes of an FNV mesh that move by a controller of their own, as Fallout 4's.

With no controller manager driving it, a NiTransformController or
NiVisController on a node runs by itself: a ventilator's blades, a lake fish,
the burst of a bullet's hit. Fallout 4 runs the same blocks (97 vanilla
meshes loop a node with FNV's flags), so they carry over with their keys.
One that plays once without the engine starting it is the modeling tool's
leftover; it is left out.

See: docs/fork/fo4_pipeline.md#own-motion
"""

from fo4_import.nif.animation import MOVING, skin_bones, transform_interpolator
from fo4_import.nif.particles import systems, wanted_nodes
from fo4_import.nif.shader_anim import MANAGED, interpolator, timing
from pyffi.formats.nif import NifFormat

#: The node controllers both games run, and the interpolators carried.
CONTROLLERS = {'NiTransformController': MOVING, 'NiVisController': ('NiBoolInterpolator',)}
#: NiTimeController flags: the engine starts it as an effect appears; its cycle, and the one that plays once; it runs.
AT_START, CYCLE, ONCE, ACTIVE = 0x1, 0x6, 0x4, 0x8
#: BSXFlags' animated bit: FNV runs no controller of a mesh without it.
ANIMATED = 0x1
#: What FNV meshes draw under a node.
DRAWN = ('NiTriShape', 'NiTriStrips', 'BSSegmentedTriShape', 'NiParticleSystem', 'BSValueNode', 'NiPointLight')


def movers(root) -> list:
    """[(node, controller)] of the nodes under FNV `root` that move by their own controllers and hold something
    drawn, emit particles or are a skin's bones."""
    if not animated(root):
        return []
    found = [(node, controller) for node in root.tree() if node is not root and hasattr(node, 'children')
             for controller in _chain(node) if _changes(controller.interpolator)]
    emitters, bones = (wanted_nodes(root, systems(root)), skin_bones(root)) if found else (set(), set())
    return [(node, controller) for node, controller in found if id(node) in emitters or node.name in bones
            or any(type(b).__name__ in DRAWN for b in node.tree())]


def animated(root) -> bool:
    """Whether FNV runs the unmanaged controllers of the mesh under `root`."""
    return any(int(e.integer_data) & ANIMATED for e in root.get_extra_datas() if isinstance(e, NifFormat.BSXFlags))


def runs_alone(controller) -> bool:
    """Whether FNV `controller`, which no manager drives, starts or repeats."""
    flags = controller.flags
    return not flags & MANAGED and bool(flags & AT_START or flags & ACTIVE and flags & CYCLE != ONCE)


def _chain(node) -> list:
    """FNV `node`'s controllers that run by themselves in both games."""
    out, controller = [], node.controller
    while controller is not None:
        interp = getattr(controller, 'interpolator', None)
        if runs_alone(controller) and type(interp).__name__ in CONTROLLERS.get(type(controller).__name__, ()):
            out.append(controller)
        controller = controller.next_controller
    return out


def _changes(interp) -> bool:
    """Whether any track of FNV interpolator `interp` holds two different values."""
    if isinstance(interp, NifFormat.NiPathInterpolator):
        return bool(interp.pos_data and interp.float_data and len({k.value for k in interp.float_data.data.keys}) > 1)
    data = interp.data
    if data is None or isinstance(data, NifFormat.NiBoolData):
        return data is not None and len({k.value for k in data.data.keys}) > 1
    tracks = [{(k.value.x, k.value.y, k.value.z) for k in data.translations.keys}, {k.value for k in data.scales.keys},
              {(k.value.w, k.value.x, k.value.y, k.value.z) for k in data.quaternion_keys}]
    return any(len(track) > 1 for track in [*tracks, *({k.value for k in g.keys} for g in data.xyz_rotations)])


def run(nif, found: list, placed: dict) -> int:
    """Append the controllers of movers() `found` to their nodes ({id(FNV node): FO4 index} `placed`; one not there
    is left out), FNV's flags, timing and keys kept; how many."""
    found = [(placed[id(node)], controller) for node, controller in found if id(node) in placed]
    for at, controller in found:
        kind = type(controller).__name__
        make = transform_interpolator if kind == 'NiTransformController' else interpolator
        keys = make(nif, controller.interpolator)
        nif.blocks.append((kind, {**timing(controller), 'next': nif.blocks[at][1]['controller'], 'target': at,
                                  'interpolator': keys}))
        nif.blocks[at][1]['controller'] = len(nif.blocks) - 1
    return len(found)
