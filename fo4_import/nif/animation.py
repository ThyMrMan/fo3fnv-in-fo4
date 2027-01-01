"""An FNV mesh's embedded animation (a door's or container's Open and Close) as Fallout 4 blocks.

FNV and Fallout 4 animate doors and containers alike: a NiControllerManager
on the root (201 of vanilla's 227 door meshes, 94 of 119 container ones)
whose NiControllerSequences drive named nodes through a
NiMultiTargetTransformController, NiTransformInterpolators and their key
data, with text keys and an object palette. The nodes a sequence names, and
those between them and the root, are kept with their own transforms (the
static conversion flattens every other); the controller blocks carry over
with strings and references renumbered (layouts in anim_blocks). Empty
controlled-block strings are -1 and a text key list's name is '', as vanilla's.
A sound's text key names our descriptor of it (key_text).
A skinned shape (a flag) keeps its bones as nodes and its skin, as a
BSSkin::Instance and BoneData (vanilla FlagWavingMinutemen01.nif).

See: docs/fork/fo4_spikes.md#spike-4-animations
"""

import struct

import numpy as np

from fo4_import.nif.blocks import DESC_SKINNED, DESC_SKINNED_COLOR, NONE, SHADER_SKINNED
from fo4_import.nif.file import NifFile, read_header
from fo4_import.nif.fnv_file import parent_map
from fo4_import.nif.mesh_light import drives_light
from fo4_import.nif.particles import HIDDEN, carried_block, drives_particles
from fo4_import.nif.shader_anim import channel, idle_blend, interpolator, key_group, shader_block, shapes_by_name, timing
from fo4_import.nif.slide_strip import restack

#: The interpolators that move a node, in both games.
MOVING = ('NiTransformInterpolator', 'NiPathInterpolator')
#: Bones a BSTriShape vertex is weighted to.
VERTEX_BONES = 4
#: How a text key playing a sound starts in both games (any case); the sound's EditorID, then a node's name follow.
SOUND = 'Sound: '
#: How the EditorID of our descriptor of an FNV sound starts (spike.sounds).
OURS = 'FNV_'


def manager_of(root):
    """The FNV root's NiControllerManager, or None."""
    controller = root.controller
    return controller if controller is not None and type(controller).__name__ == 'NiControllerManager' else None


def moves(cb) -> bool:
    """Whether an FNV controlled block moves a node (MOVING)."""
    return type(cb.interpolator).__name__ in MOVING


def animatable(manager) -> bool:
    """Whether a sequence moves a node or drives a shader, particles or a light.

    See: docs/fork/fo4_pipeline.md#effect-animation
    """
    return any(moves(cb) or channel(cb) or _carried(cb) or shows(cb)
               for seq in manager.controller_sequences for cb in seq.controlled_blocks)


def _carried(cb) -> bool:
    """Whether an FNV controlled block drives a particle or light controller."""
    return drives_particles(cb) or drives_light(cb)


def skin_bones(root) -> set:
    """Names of the bones the skinned shapes under FNV `root` are weighted to."""
    return {bone.name for g in root.tree() if getattr(g, 'skin_instance', None) is not None
            for bone in g.skin_instance.bones if bone is not None}


def kept_nodes(root, manager) -> list:
    """with_parents() of the nodes a sequence or its sounds name, or a skin's bones."""
    named = {cb.node_name for seq in manager.controller_sequences for cb in seq.controlled_blocks} | skin_bones(root)
    named |= _sound_nodes(manager)
    return with_parents(root, lambda node: node.name in named)


def _sound_nodes(manager) -> set:
    """The names of the nodes FNV `manager`'s sequences play sounds at (SOUND)."""
    keys = [key.value.split() for seq in manager.controller_sequences for key in seq.text_keys.text_keys]
    return {words[2] for words in keys if len(words) > 2 and words[0].lower() == SOUND.strip().lower().encode()}


def with_parents(root, wanted) -> list:
    """The FNV nodes under `root` for which `wanted(node)` holds, and those between each and `root`, parents first."""
    parents = parent_map(root)
    out = []
    for node in root.tree():
        if hasattr(node, 'children') and node is not root and wanted(node):
            chain, current = [], node
            while current is not None and current is not root:
                chain.append(current)
                current = parents.get(id(current))
            out += [n for n in reversed(chain) if n not in out]
    return out


def add_nodes(nif: NifFile, kept: list, root, flags: int) -> dict:
    """FO4 NiNodes for `kept` (parents first), each under its parent's; {id(FNV node): FO4 index}, root 0.
    A rotation is written in the file's order (pyffi's matrix transposed)."""
    index, parents = {id(root): 0}, parent_map(root)
    for node in kept:
        index[id(node)] = len(nif.blocks)
        nif.blocks.append(('NiNode', {
            'name': nif.string(node.name.decode('cp1252')), 'extra': [], 'controller': NONE, 'flags': flags,
            'translation': (node.translation.x, node.translation.y, node.translation.z),
            'rotation': tuple(v for column in zip(*node.rotation.as_list()) for v in column), 'scale': node.scale,
            'collision': NONE, 'children': []}))
        nif.blocks[index[id(parents[id(node)])]][1]['children'].append(index[id(node)])
    return index


def controllers(nif: NifFile, root, manager, nodes: dict, carried: dict, peaks: dict = None) -> int:
    """Append FNV `manager`'s blocks (sequences, interpolators, data, text keys, palette) for the kept `nodes`
    and the particle and light controllers `carried` ({id(FNV): FO4}), unlit shapes' texel `peaks` (texel_peaks)
    scaling their emittance, film strips restacked (slide_strip); the FO4 manager's index, set as the root's
    controller."""
    base = len(nif.blocks)
    multi = multi_target(manager)
    at = {'manager': base, 'multi': base + 1, 'shapes': shapes_by_name(nif), 'made': {}, 'animated': {},
          'carried': carried, 'peaks': peaks or {}, 'nodes': nodes, 'vis': {}}
    nif.blocks += [('NiControllerManager', {}), ('NiMultiTargetTransformController', {})]
    seq_index = [_sequence(nif, seq, at, root) for seq in manager.controller_sequences]
    palette = len(nif.blocks)
    nif.blocks.append(('NiDefaultAVObjectPalette', {
        'scene': 0, 'objects': [(o.name.decode('cp1252'), nodes.get(id(o.av_object), NONE))
                                for o in manager.object_palette.objs if id(o.av_object) in nodes]
        + sorted(at['animated'].items())}))
    nif.blocks[at['manager']] = ('NiControllerManager', {
        **timing(manager), 'next': at['multi'], 'target': 0, 'cumulative': int(manager.cumulative),
        'sequences': seq_index, 'palette': palette})
    nif.blocks[at['multi']] = ('NiMultiTargetTransformController', {
        **(timing(multi) if multi else timing(manager)), 'next': NONE, 'target': 0,
        'targets': [nodes[id(t)] for t in (multi.extra_targets if multi else []) if id(t) in nodes]})
    nif.blocks[0][1]['controller'] = at['manager']
    restack(nif, at['manager'])
    return at['manager']


def multi_target(manager):
    """The NiMultiTargetTransformController in the FNV manager's controller chain, or None."""
    controller = manager.next_controller
    while controller is not None and type(controller).__name__ != 'NiMultiTargetTransformController':
        controller = controller.next_controller
    return controller


def _string(nif: NifFile, value: bytes) -> int:
    """The string index of an FNV string field (-1 for empty)."""
    return nif.string(value.decode('cp1252')) if value else NONE


def key_text(value: bytes) -> bytes:
    """FNV text key `value`, a sound's (SOUND) naming our descriptor of it.
    See: docs/fork/fo4_pipeline.md#mesh-sounds
    """
    head, name = value[:len(SOUND)], value[len(SOUND):]
    return (SOUND + OURS).encode() + name if head.lower() == SOUND.lower().encode() else value


def sounds_played(data: bytes) -> tuple:
    """The EditorIDs of the FNV sounds the text keys of written NIF `data` play (key_text)."""
    start = SOUND + OURS
    if start.encode() not in data:
        return ()
    named = [text[len(start):].split() for text in read_header(data)[0].strings if text.startswith(start)]
    return tuple(words[0] for words in named if words)


def _sequence(nif: NifFile, seq, at: dict, root) -> int:
    """Append FNV sequence `seq` with its interpolators, data and text keys; its index."""
    index = len(nif.blocks)
    nif.blocks.append(('NiControllerSequence', {}))
    blocks = []
    for cb in seq.controlled_blocks:
        if shows(cb):
            block = _visibility(nif, cb, at)
            blocks += [block] if block else []
            continue
        if _carried(cb):
            block = carried_block(nif, cb, at['carried'])
            if block:
                at['animated'][cb.node_name.decode('cp1252')] = nif.blocks[block['controller']][1]['target']
                blocks.append(block)
            continue
        if channel(cb):
            when = timing(cb.controller) if cb.controller is not None else timing(seq.manager)
            block = shader_block(nif, cb, when, at, cb.priority)
            if block:
                name, shape = block.pop('shape')
                at['animated'][name] = shape
                blocks.append(block)
            continue
        if cb.interpolator is not None and not moves(cb):
            continue
        blocks.append({'interpolator': transform_interpolator(nif, cb.interpolator), 'controller': at['multi'],
                       'priority': cb.priority, 'node': _string(nif, cb.node_name),
                       'property': _string(nif, cb.property_type), 'controller_type': _string(nif, cb.controller_type),
                       'controller_id': _string(nif, cb.variable_1),
                       'interpolator_id': _string(nif, cb.variable_2)})
    keys = len(nif.blocks)
    nif.blocks.append(('NiTextKeyExtraData', {'name': nif.empty_string(), 'keys': [
        (k.time, _string(nif, key_text(k.value))) for k in seq.text_keys.text_keys]}))
    nif.blocks[index] = ('NiControllerSequence', {
        'name': _string(nif, seq.name), 'grow_by': seq.unknown_int_1, 'blocks': blocks, 'weight': seq.weight,
        'text_keys': keys, 'cycle': seq.cycle_type, 'frequency': seq.frequency, 'start': seq.start_time,
        'stop': seq.stop_time, 'manager': at['manager'],
        'accum_root': _string(nif, seq.target_name or root.name), 'notes': []})
    return index


def shows(cb) -> bool:
    """Whether an FNV controlled block drives a node's visibility (NiVisController)."""
    return cb.controller_type == b'NiVisController'


def _visibility(nif: NifFile, cb, at: dict) -> 'dict | None':
    """The FO4 controlled block of FNV visibility track `cb`, bound to its node's NiVisController (made once, idle
    until a sequence plays, as vanilla's); the node starts as the track's first key shows it. None when the node
    is not kept.
    See: docs/fork/fo4_pipeline.md#visibility-tracks
    """
    target = cb.controller.target if cb.controller is not None else None
    node = at['nodes'].get(id(target)) if target is not None else None
    if node is None:
        return None
    if id(cb.controller) not in at['vis']:
        blend = idle_blend(nif, 'Bool')
        at['vis'][id(cb.controller)] = len(nif.blocks)
        fields = nif.blocks[node][1]
        nif.blocks.append(('NiVisController', {**timing(cb.controller), 'next': fields['controller'], 'target': node,
                                               'interpolator': blend}))
        fields['controller'] = at['vis'][id(cb.controller)]
        fields['flags'] |= 0 if _shown_at_start(cb.interpolator) else HIDDEN
    return {'interpolator': interpolator(nif, cb.interpolator), 'controller': at['vis'][id(cb.controller)],
            'priority': cb.priority, 'node': _string(nif, cb.node_name), 'property': _string(nif, cb.property_type),
            'controller_type': _string(nif, cb.controller_type), 'controller_id': _string(nif, cb.variable_1),
            'interpolator_id': _string(nif, cb.variable_2)}


def _shown_at_start(interp) -> bool:
    """Whether a bool track shows its node at its first key (unset 2 shows)."""
    keys = interp.data.data.keys if interp is not None and interp.data else []
    return bool(keys[0].value) if keys else interp is None or interp.bool_value != 0


def transform_interpolator(nif: NifFile, interp) -> int:
    """Append an FNV MOVING interpolator and its data; its index (-1 for none)."""
    if interp is None:
        return NONE
    index = len(nif.blocks)
    if type(interp).__name__ == 'NiPathInterpolator':
        nif.blocks += _path(interp, index)
        return index
    nif.blocks.append(('NiTransformInterpolator', {
        'translation': (interp.translation.x, interp.translation.y, interp.translation.z),
        'rotation': (interp.rotation.w, interp.rotation.x, interp.rotation.y, interp.rotation.z), 'scale': interp.scale,
        'data': index + 1 if interp.data is not None else NONE}))
    if interp.data is not None:
        nif.blocks.append(('NiTransformData', _data(interp.data)))
    return index


def _path(interp, index: int) -> list:
    """The blocks, from `index` on, of FNV NiPathInterpolator `interp`: itself, its path, how far along it is.
    See: docs/fork/fo4_pipeline.md#paths
    """
    path, percent = interp.pos_data, interp.float_data
    return [('NiPathInterpolator', {
        'flags': interp.unknown_short, 'bank_direction': interp.unknown_int, 'bank_angle': interp.unknown_float_1,
        'smoothing': interp.unknown_float_2, 'follow_axis': interp.unknown_short_2,
        'path': index + 1, 'percent': index + 2}),
        ('NiPosData', {'keys': key_group(path.data, 3)}), ('NiFloatData', {'keys': key_group(percent.data, 1)})]


def _data(d) -> dict:
    """NiTransformData's fields from FNV's."""
    kind = d.rotation_type if d.num_rotation_keys else 0
    rotations = [(k.time, k.value.w, k.value.x, k.value.y, k.value.z) + ((k.tbc.t, k.tbc.b, k.tbc.c) if kind == 3
                                                                          else ()) for k in d.quaternion_keys]
    return {'rotation_count': d.num_rotation_keys, 'rotation_kind': kind,
            'rotations': rotations if kind != 4 else [],
            'xyz': [key_group(g, 1) for g in d.xyz_rotations] if kind == 4 else [],
            'translations': key_group(d.translations, 3), 'scales': key_group(d.scales, 1)}


def skin(nif: NifFile, shapes: list, geom, under, nodes: dict) -> None:
    """Skin converted `shapes` (of FNV skinned `geom`, positions in node `under`'s space) to the kept bone `nodes`.

    A bone's transform takes such a point to bone space: the shape's
    placement undone, then FNV's skin transform (pyffi's skinning reads it
    so). Each vertex keeps its four heaviest weights, normalized.
    """
    placed = np.array(geom.get_transform(under).as_list())
    pos = (np.array([(v.x, v.y, v.z, 1.0) for v in geom.data.vertices]) @ placed)[:, :3]
    instance = geom.skin_instance
    weights = np.zeros((len(pos), max(len(instance.bones), VERTEX_BONES)))
    for k, bone in enumerate(instance.data.bone_list):
        for vw in bone.vertex_weights:
            weights[vw.index, k] += vw.weight
    to_bone = [np.linalg.inv(placed) @ np.array(bone.get_transform().as_list()) for bone in instance.data.bone_list]
    source = {tuple(map(float, p)): i for i, p in enumerate(pos)}
    bones = [nodes[id(b)] for b in instance.bones]
    for index in shapes:
        _skin_shape(nif, index, weights, source, to_bone, bones)


def _skin_shape(nif: NifFile, index: int, weights: np.ndarray, source: dict, to_bone: list, bones: list) -> None:
    """Weight shape `index` (its vertices found in `source` by position) and append its skin blocks."""
    shape = nif.blocks[index][1]
    w = weights[[source[v['position']] for v in shape['vertices']]]
    top = np.argsort(-w, axis=1)[:, :VERTEX_BONES]
    top_w = np.take_along_axis(w, top, axis=1)
    top_w /= np.maximum(top_w.sum(axis=1, keepdims=True), 1e-9)
    for v, b, x in zip(shape['vertices'], top, top_w):
        v.update(weights=tuple(float(c) for c in x), bones=tuple(int(c) if c < len(bones) else 0 for c in b))
    points = np.array([v['position'] for v in shape['vertices']])
    data = bytearray(struct.pack('<I', len(bones)))
    for k, m in enumerate(to_bone):
        mine = points[(w[:, k] > 0)] if (w[:, k] > 0).any() else points
        mine = np.hstack([mine, np.ones((len(mine), 1))]) @ m
        center = (mine[:, :3].min(0) + mine[:, :3].max(0)) / 2
        radius = float(np.linalg.norm(mine[:, :3] - center, axis=1).max())
        data += struct.pack('<4f9f3ff', *center, radius, *m[:3, :3].T.ravel(), *m[3, :3], 1.0)
    shape['skin'] = len(nif.blocks)
    shape['vertex_desc'] = DESC_SKINNED_COLOR if 'color' in shape['vertices'][0] else DESC_SKINNED
    nif.blocks[shape['shader']][1]['flags1'] |= SHADER_SKINNED
    nif.blocks.append(('BSSkin::Instance', struct.pack(f'<iiI{len(bones)}iI', 0, shape['skin'] + 1, len(bones),
                                                       *bones, 0)))
    nif.blocks.append(('BSSkin::BoneData', bytes(data)))
