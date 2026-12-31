"""An FNV creature's clips as named controller sequences of a converted body part.

A talking machine's look is a set of activators with no behaviour graph, so
its clips play as vanilla activators' do (emergencylightanim01.nif changes
its lights by four named sequences): one NiControllerManager on the root, a
NiControllerSequence per clip, its node tracks on the part's own nodes and
its shader tracks on its shapes. The resting clip is the sequence `Idle`:
the engine starts it when the 3D loads and no script stops it. Its tracks
have the lowest priority, so any other clip plays over it and, once over,
gives way to it. A rigid part keeps the skeleton's chain down to its `Prn`
bone as nodes (hang), so it follows every bone above it; a skinned part
keeps its bones (convert's `every_bone`).

See: docs/fork/fo4_creature_audit.md#talking-machine-clips
"""

from pathlib import Path
from typing import NamedTuple

import numpy as np

from fo4_import.havok.human_clip import loop_section
from fo4_import.havok.kf_cache import decoded
from fo4_import.nif import fnv_file
from fo4_import.nif.animation import add_nodes, moves, transform_interpolator, with_parents
from fo4_import.nif.blocks import NONE
from fo4_import.nif.convert_static import BSX_ANIMATED, NODE_FLAGS, NifFormat, texel_peaks
from fo4_import.nif.shader_anim import (GLOW_SUFFIX, LINEAR, channel, emit_multi, shader_block, shapes_by_name,
                                        unlit_emissive)

#: The sequence the engine starts by itself, and a track's priority in it and in every other one.
IDLE, RESTING, PLAYED = 'Idle', 0, 1
#: Vanilla's NiTimeController flags of a manager and of what its sequences drive.
MANAGER, DRIVEN = 0x4C, 0x6C
#: NiTimeController start and stop of a manager (FLT_MAX, -FLT_MAX: unset), as vanilla's.
UNSET_SPAN = (3.4028234663852886e38, -3.4028234663852886e38)
#: NiControllerSequence cycle types: repeat, play once and hold the end.
LOOP, CLAMP = 0, 2
#: The interpolator of a node track FNV compressed into a B-spline, and a node track's controller type.
SPLINE, MOVES_NODE = 'NiBSplineCompTransformInterpolator', 'NiTransformController'


# ---------------------------------------------------------------------------
#  Reading
# ---------------------------------------------------------------------------

class Clip(NamedTuple):
    """An FNV clip to write as a sequence: its name there, FNV's sequence, (start, stop) seconds, cycle type, text keys
    [(time, text)], and its decoded clip when a track is a B-spline."""
    name: str
    sequence: object
    span: tuple
    cycle: int
    keys: list
    sampled: object = None


def read_clip(name: str, kf: Path) -> Clip:
    """FNV clip `kf` as sequence `name`."""
    seq = next(r for r in fnv_file.read(kf).roots if isinstance(r, NifFormat.NiControllerSequence))
    keys = [(float(k.time), k.value.decode('cp1252')) for k in seq.text_keys.text_keys] if seq.text_keys else []
    sampled = decoded(str(kf))[0] if any(type(cb.interpolator).__name__ == SPLINE for cb in seq.controlled_blocks) else None
    return Clip(name, seq, (float(seq.start_time), float(seq.stop_time)), int(seq.cycle_type), keys, sampled)


def repeating(clip: Clip, name: str) -> Clip:
    """`clip` as sequence `name` repeating its loop_section()."""
    return clip._replace(name=name, span=loop_section(clip.keys, clip.span[1]), cycle=LOOP)


def channels_of(clips: list) -> frozenset:
    """{(shape name, CHANNELS entry)} the shader tracks of `clips` drive."""
    return frozenset((cb.node_name.decode('cp1252'), channel(cb)) for clip in clips
                     for cb in clip.sequence.controlled_blocks if channel(cb))


# ---------------------------------------------------------------------------
#  Writing
# ---------------------------------------------------------------------------

def hang(nif, skeleton, prn: str) -> None:
    """Put converted part `nif`'s top-level blocks (built unposed, in `prn`'s space) under copies of FNV
    `skeleton`'s nodes from its root down to bone `prn`, each with its own transform."""
    chain = with_parents(skeleton, lambda node: node.name.decode('cp1252') == prn)
    if not chain:
        return
    top = nif.blocks[0][1]
    held, top['children'] = top['children'], []
    nodes = add_nodes(nif, chain, skeleton, NODE_FLAGS)
    nif.blocks[nodes[id(chain[-1])]][1]['children'] += held


def play(nif, fnv_root, clips: list, texture_root, heard) -> tuple:
    """Give converted part `nif` (of FNV `fnv_root`, textures under `texture_root`) a controller manager with a
    sequence for each of `clips` that drives something in it, IDLE under the others; their names, () when none does.
    `heard(text)` gives the names of the sounds a text key plays."""
    base = len(nif.blocks)
    nodes = {nif.strings[b['name']]: i for i, (kind, b) in enumerate(nif.blocks) if kind == 'NiNode' and i}
    at = {'manager': base, 'multi': base + 1, 'nodes': nodes, 'shapes': shapes_by_name(nif), 'made': {}, 'bound': {},
          'peaks': texel_peaks(fnv_root, texture_root), 'lit': _multipliers(fnv_root), 'heard': heard}
    nif.blocks += [('NiControllerManager', {}), ('NiMultiTargetTransformController', {})]
    made = [(clip.name, index) for clip in clips if (index := _sequence(nif, clip, at))]
    if not made:
        del nif.blocks[base:]
        return ()
    unset = {'frequency': 1.0, 'phase': 0.0, 'start': UNSET_SPAN[0], 'stop': UNSET_SPAN[1], 'target': 0}
    nif.blocks[at['manager']] = ('NiControllerManager', {
        **unset, 'flags': MANAGER, 'next': at['multi'], 'cumulative': 0, 'sequences': [index for _, index in made],
        'palette': len(nif.blocks)})
    nif.blocks[at['multi']] = ('NiMultiTargetTransformController', {
        **unset, 'flags': DRIVEN, 'next': NONE, 'targets': [i for i in nodes.values() if i in at['bound'].values()]})
    nif.blocks.append(('NiDefaultAVObjectPalette', {'scene': 0, 'objects': sorted(at['bound'].items())}))
    nif.blocks[0][1]['controller'] = at['manager']
    _flag_animated(nif)
    return tuple(name for name, _ in made)


def _multipliers(fnv_root) -> dict:
    """{shape name: its FNV emittance multiplier (emit_multi)} under `fnv_root`."""
    return {g.name.decode('cp1252'): emit_multi(next((p for p in g.get_properties()
                                                      if isinstance(p, NifFormat.NiMaterialProperty)), None))
            for g in fnv_root.tree() if isinstance(g, NifFormat.NiTriBasedGeom)}


def _sequence(nif, clip: Clip, at: dict) -> int:
    """Append `clip`'s sequence with its interpolators, data and text keys; its index, 0 (nothing appended) when it
    drives nothing in the part."""
    index, priority = len(nif.blocks), RESTING if clip.name == IDLE else PLAYED
    nif.blocks.append(('NiControllerSequence', {}))
    tracks = [_node_track(nif, cb, clip, at) if _moves_node(cb) else _shader_track(nif, cb, clip, at)
              for cb in clip.sequence.controlled_blocks if _moves_node(cb) or channel(cb)]
    tracks = [{**track, 'priority': priority} for track in tracks if track]
    if not tracks:
        del nif.blocks[index:]
        return 0
    start, stop = clip.span
    sounds = [(t, f'Sound: {name}') for t, text in clip.keys if start <= t < stop for name in at['heard'](text)]
    nif.blocks.append(('NiTextKeyExtraData', {'name': nif.empty_string(), 'keys': [
        (t, nif.string(text)) for t, text in [(start, 'start'), *sounds, (stop, 'end')]]}))
    nif.blocks[index] = ('NiControllerSequence', {
        'name': nif.string(clip.name), 'grow_by': 1, 'blocks': tracks, 'weight': 1.0, 'text_keys': len(nif.blocks) - 1,
        'cycle': clip.cycle, 'frequency': float(clip.sequence.frequency), 'start': start, 'stop': stop,
        'manager': at['manager'], 'accum_root': nif.blocks[0][1]['name'], 'notes': []})
    return index


def _moves_node(cb) -> bool:
    """Whether FNV controlled block `cb` moves a node, by keys or a B-spline."""
    return moves(cb) or type(cb.interpolator).__name__ == SPLINE


def _node_track(nif, cb, clip: Clip, at: dict) -> 'dict | None':
    """The controlled block of node track `cb`, its interpolator appended; None for a node the part lacks."""
    name = cb.node_name.decode('cp1252')
    track = None if moves(cb) else next((t for t in clip.sampled.tracks if t.bone == name), None)
    if name not in at['nodes'] or not (moves(cb) or track):
        return None
    at['bound'][name] = at['nodes'][name]
    interp = _sampled(nif, cb.interpolator, track, clip) if track else transform_interpolator(nif, cb.interpolator)
    return {'interpolator': interp, 'controller': at['multi'], 'node': nif.string(name), 'property': NONE,
            'controller_type': nif.string(MOVES_NODE), 'controller_id': NONE, 'interpolator_id': NONE}


def _keyed(values, times: list) -> list:
    """Linear keys of a channel's samples `values`, one for a constant."""
    if values is None:
        return []
    count = len(times) if np.ptp(values, axis=0).any() else 1
    return [(t, *map(float, np.atleast_1d(v))) for t, v in zip(times[:count], values)]


def _sampled(nif, interp, track, clip: Clip) -> int:
    """Append the B-spline transform `interp` as plain linear keys, its decoded samples (`track` of `clip`); its
    index."""
    times = [float(clip.sequence.start_time) + float(t) for t in clip.sampled.times]
    turned, moved, scaled = (_keyed(values, times) for values in (track.rotations, track.translations, track.scales))
    index = len(nif.blocks)
    nif.blocks.append(('NiTransformInterpolator', {
        'translation': tuple(getattr(interp.translation, c) for c in 'xyz'),
        'rotation': tuple(getattr(interp.rotation, c) for c in 'wxyz'), 'scale': interp.scale, 'data': index + 1}))
    nif.blocks.append(('NiTransformData', {
        'rotation_count': len(turned), 'rotation_kind': LINEAR if turned else 0, 'rotations': turned, 'xyz': [],
        'translations': {'kind': LINEAR if moved else 0, 'keys': moved},
        'scales': {'kind': LINEAR if scaled else 0, 'keys': scaled}}))
    return index


def _shader_track(nif, cb, clip: Clip, at: dict) -> 'dict | None':
    """The controlled block of shader track `cb` (shader_block), an unlit shape's emissive colour as FNV shows it
    (unlit_emissive); None for a shape or channel the part lacks."""
    when = {'flags': DRIVEN, 'frequency': 1.0, 'phase': 0.0, 'start': clip.span[0], 'stop': clip.span[1]}
    block = shader_block(nif, cb, when, at, RESTING)
    if block is None:
        return None
    name, shape = block.pop('shape')
    at['bound'][name] = shape
    unlit = nif.strings[block['property']] == 'BSEffectShaderProperty' and not name.endswith(GLOW_SUFFIX)
    if unlit and cb.controller_type == b'NiMaterialColorController':
        unlit_emissive(nif, block['interpolator'], at['lit'].get(name, 1.0))
    return block


def _flag_animated(nif) -> None:
    """Set BSX_ANIMATED on `nif`'s BSXFlags, adding one to the root when it has none."""
    root = nif.blocks[0][1]
    bsx = next((i for i in root['extra'] if nif.blocks[i][0] == 'BSXFlags'), None)
    if bsx is None:
        nif.blocks.append(('BSXFlags', {'name': nif.string('BSX'), 'value': 0}))
        bsx = len(nif.blocks) - 1
        root['extra'].append(bsx)
    nif.blocks[bsx][1]['value'] |= BSX_ANIMATED
