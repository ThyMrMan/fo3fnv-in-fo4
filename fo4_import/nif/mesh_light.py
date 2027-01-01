"""The light an FNV light record's mesh holds, as Fallout 4's.

Both engines take the first light under the mesh's light node
(scene_nodes.LIGHT_NODE; without one, under its root) as the record's and give
it the record's color, radius and fade; a mesh without one gets a light there.
The mesh's color and dimmer keys then drive that light in place of the
record's values. Vanilla's light meshes hold the same blocks
(AnimatedLightStages.nif, VaultUnderLightAnimatedFlicker.nif).

See: docs/fork/fo4_pipeline.md#mesh-lights
"""

from fo4_import.nif.blocks import NONE
from fo4_import.nif.collision import node_transform
from fo4_import.nif.fnv_file import parent_map
from fo4_import.nif.scene_nodes import LIGHT_NODE, fo4_name, owner
from fo4_import.nif.shader_anim import interpolator, timing

#: The light controllers both games share.
CONTROLLERS = ('NiLightColorController', 'NiLightDimmerController')
#: NiLightColorController's target in every source and vanilla light mesh: the diffuse color.
DIFFUSE = 0


def drives_light(cb) -> bool:
    """Whether an FNV controlled block drives a light's color or dimmer."""
    return cb.controller_type.decode('cp1252') in CONTROLLERS


def mesh_light(root):
    """The FNV point light the engine takes from mesh `root`, or None."""
    under = next((n for n in root.tree() if hasattr(n, 'children') and fo4_name(n) == LIGHT_NODE), root)
    return next((b for b in under.tree() if type(b).__name__ == 'NiPointLight'), None)


def add_light(nif, root, placed: dict, flags: int) -> dict:
    """Append FNV `root`'s mesh_light() under its nearest `placed` node ({id(FNV node): FO4 index}), with its
    controllers; {id(FNV controller): FO4 index} of those."""
    light = mesh_light(root)
    if light is None:
        return {}
    under = owner(light, parent_map(root), root, placed)
    translation, rotation, scale = node_transform(light, under)
    index, made, controller = len(nif.blocks), {}, light.controller
    block = {'name': nif.string(light.name.decode('cp1252')), 'extra': [], 'controller': NONE, 'flags': flags,
             'translation': translation, 'rotation': rotation, 'scale': scale, 'collision': NONE,
             'dimmer': light.dimmer, 'ambient': _rgb(light.ambient_color), 'diffuse': _rgb(light.diffuse_color),
             'specular': _rgb(light.specular_color),
             'attenuation': (light.constant_attenuation, light.linear_attenuation, light.quadratic_attenuation)}
    nif.blocks.append(('NiPointLight', block))
    nif.blocks[placed[id(under)]][1]['children'].append(index)
    while controller is not None:
        if type(controller).__name__ in CONTROLLERS:
            drives = interpolator(nif, controller.interpolator)
            nif.blocks.append((type(controller).__name__, {
                **timing(controller), 'next': block['controller'], 'target': index, 'interpolator': drives,
                'target_color': DIFFUSE}))
            made[id(controller)] = block['controller'] = len(nif.blocks) - 1
        controller = controller.next_controller
    return made


def _rgb(color) -> tuple:
    """A pyffi color's three channels."""
    return color.r, color.g, color.b
