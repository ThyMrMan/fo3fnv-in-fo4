"""A quest's stages: the script fragments they run, and the stages an objective's target shows at.

See: docs/commentary/record_convert_quest.md#quest-conversion
"""

import struct

from script_convert.quest_fragments import log_entry_has_fragment
from ..base.conditions import CTDA_OR
from ..base.text_reader import get_int


def quest_stage_fragments(rec: dict) -> list:
    """List (stage_index, log_index) tuples that need a Papyrus fragment.

    A fragment is emitted for any stage log entry log_entry_has_fragment names (text,
    a result script or the Complete Quest flag) -- the PSC generator emits Fragment_Stage_NNNN_Item_N for each,
    and the VMAD fragment list must match exactly or the function never fires.
    """
    frags = []
    stage_count = get_int(rec, 'StageCount')
    for i in range(stage_count):
        stage_idx = get_int(rec, f'Stage[{i}].Index')
        log_count = get_int(rec, f'Stage[{i}].LogCount')
        if log_count > 0:
            frags += [(stage_idx, j) for j in range(log_count) if log_entry_has_fragment(rec, f'Stage[{i}].Log[{j}].')]
        elif log_entry_has_fragment(rec, f'Stage[{i}].'):
            frags.append((stage_idx, 0))
    return frags


""" TES4 CTDA function indices used when resolving quest-target stage gates. """
_FUNC_GET_STAGE = 58
_FUNC_GET_STAGE_DONE = 59

_CTDA_OPS = {
    0x00: lambda a, b: a == b,
    0x20: lambda a, b: a != b,
    0x40: lambda a, b: a > b,
    0x60: lambda a, b: a >= b,
    0x80: lambda a, b: a < b,
    0xA0: lambda a, b: a <= b,
}


def _stage_gate_value(raw: bytes, stage_idx: int, quest_fid: 'int | None'):
    """True/False for a GetStage/GetStageDone on this quest at `stage_idx`, else None.

    `quest_fid` None treats every GetStage as this quest's.
    """
    func, param1, param2 = (struct.unpack_from('<H', raw, 8)[0],
                            *struct.unpack_from('<II', raw, 12))
    if func not in (_FUNC_GET_STAGE, _FUNC_GET_STAGE_DONE) or (
            quest_fid is not None and param1 != quest_fid):
        return None
    op = _CTDA_OPS.get(raw[0] & 0xE0)
    if op is None:
        return True
    value = (float(stage_idx) if func == _FUNC_GET_STAGE
             else float(stage_idx >= param2))
    return bool(op(value, struct.unpack_from('<f', raw, 4)[0]))


def _or_chained(raws: list) -> list:
    """`raws` as one OR group: OR flag on every entry but the last."""
    return [(bytes([r[0] | CTDA_OR]) if k < len(raws) - 1
             else bytes([r[0] & ~CTDA_OR])) + r[1:]
            for k, r in enumerate(raws)]


def target_runtime_conditions(raw_hexes: list, stage_idx: int,
                              quest_fid: 'int | None' = None) -> 'list | None':
    """The TES4 conditions this target still needs at runtime, or None if dead here.

    The quest's own stage gates are settled against `stage_idx`: an OR group
    one of them satisfies disappears, and a group left with nothing to test
    kills the target. Every other condition survives as raw 24-byte CTDAs.

    See: docs/commentary/record_convert_quest.md#resolving-target-markers-per-stage
    """
    groups, current = [], []
    for raw_hex in raw_hexes:
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError:
            continue
        if len(raw) < 20:
            continue
        current.append((raw, _stage_gate_value(raw, stage_idx, quest_fid)))
        if not raw[0] & CTDA_OR:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    residue = []
    for group in groups:
        if any(value for _raw, value in group):
            continue
        runtime = [raw for raw, value in group if value is None]
        if not runtime:
            return None
        residue += _or_chained(runtime)
    return residue


def target_live_at_stage(raw_hexes: list, stage_idx: int) -> bool:
    """Could Oblivion have shown this target's marker at `stage_idx`?"""
    return target_runtime_conditions(raw_hexes, stage_idx) is not None
