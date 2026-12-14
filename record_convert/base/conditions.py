"""Reading a record's conditions: who may speak a line, and the OR blocks they form."""

import struct


from .constants import ENGINE_GLOBAL_FORMIDS
from .equivalents import TES4_ITEM_FORMID_TO_SKYRIM
from .conditions_falloutnv import FALLOUT_CTDA_SIZE
from .text_reader import (_ENGINE_FIXED_FORMIDS, get_formid_index_offset,
                          remap_formid)

# --- CTDA type-byte bits (identical in TES4 and TES5) --------------------------
CTDA_OR = 0x01            # OR with the next condition
CTDA_RUN_ON_TARGET = 0x02 # evaluate against target, not subject

# --- Dialogue-critical function indices (identical in both games) --------------
FUNC_GET_IS_ID = 72            # GetIsID(ref)


# ---------------------------------------------------------------------------
# Actor Value parameters
# ---------------------------------------------------------------------------
#: TES4 actor-value index -> TES5. See: docs/commentary/record_convert_conditions.md#actor-value-vs-book-skill-table


# FormIDs a CONDITION PARAMETER may keep at index 0. Both games define these
# at the same ids and the ENGINE owns the live copy, so a condition must read
# Skyrim's form rather than our converted duplicate:
#   0x07/0x14  the player base and PlayerRef
#   0x35-0x3A  GameYear, GameMonth, GameDay, GameHour, GameDaysPassed, TimeScale
# Everything else below 0x100 is a real Oblivion record and MUST remap.
_CONDITION_PASSTHROUGH_FIDS = frozenset(_ENGINE_FIXED_FORMIDS) | frozenset(
    ENGINE_GLOBAL_FORMIDS.values())


def _remap_formid(fid: int, offset: int) -> int:
    """Remap a TES4 FormID parameter to the output plugin's load order.

    The player forms and the six engine globals pass through unchanged; the
    engine-fixed items (Gold001, lockpick, skeleton key) become the Skyrim
    records get_formid substitutes for every item reference; everything else
    shifts like a record field via text_reader.remap_formid.

    See: docs/commentary/record_convert_conditions.md#engine-fixed-params
    """
    if (fid >> 24) == 0 and (fid & 0x00FFFFFF) in _CONDITION_PASSTHROUGH_FIDS:
        return fid
    if fid in TES4_ITEM_FORMID_TO_SKYRIM:
        return TES4_ITEM_FORMID_TO_SKYRIM[fid]
    return remap_formid(fid, offset)


GET_QUEST_VARIABLE = 79


# --- Builders for the Skyrim-required injected conditions ----------------------


def read_getisid_fids(rec: dict, offset: 'int | None' = None,
                      positive_only: bool = True) -> set:
    """Collect remapped NPC FormIDs from GetIsID conditions on a record.

    positive_only restricts to GetIsID(X) == 1.0 (the "is this NPC" form),
    ignoring negated/comparison forms. Only conditions run on the speaker
    count: a target's identity says nothing about who speaks.

    See: docs/commentary/record_convert_conditions.md#speaker-identity
    """
    if offset is None:
        offset = get_formid_index_offset()
    return {_remap_formid(param1, offset)
            for func, op, comp, off_subject, param1, _or in _condition_tests(rec)
            if func == FUNC_GET_IS_ID and not off_subject
            and (not positive_only or _asserts_membership(op, comp))}


def required_speaker_ids(rec: dict, on_target: bool = False) -> 'set | None':
    """Raw FormIDs the record's all-GetIsID OR chains leave able to speak (or, on_target, be spoken to); None: any."""
    chains = [{t[4] for t in clause} for clause in _or_clauses(_condition_tests(rec))
              if all(t[0] == FUNC_GET_IS_ID and bool(t[3]) == on_target and _asserts_membership(t[1], t[2])
                     for t in clause)]
    return set.intersection(*chains) if chains else None


def _off_subject(raw: bytes) -> bool:
    """Whether a source CTDA runs on anyone but the subject: TES4's target flag, or a Fallout Run On."""
    return bool(raw[0] & CTDA_RUN_ON_TARGET) or (
        len(raw) >= FALLOUT_CTDA_SIZE and struct.unpack_from('<I', raw, 20)[0] != 0)


def _condition_tests(rec: dict):
    """Yield (func_idx, operator, comp_value, off_subject, param1, or_next) per source condition."""
    i = 0
    while True:
        raw_hex = rec.get(f'Condition[{i}].Raw')
        if raw_hex is None:
            break
        i += 1
        if not raw_hex or len(raw_hex) < 24:
            continue
        try:
            raw = bytes.fromhex(raw_hex)
            yield (struct.unpack_from('<H', raw, 8)[0],   # function
                   raw[0] & 0xF0,                        # comparison operator
                   struct.unpack_from('<f', raw, 4)[0],  # compare value
                   _off_subject(raw),
                   struct.unpack_from('<I', raw, 12)[0],
                   bool(raw[0] & CTDA_OR))
        except (ValueError, struct.error):
            continue


def _asserts_membership(operator: int, comp_value: float) -> bool:
    """True if this comparison ASSERTS membership rather than denying it.

    Same rule as read_getisid_fids(positive_only=True): the "is this NPC"
    form is exactly `== 1.0`. Everything else — `== 0` / `!= 1` ("anyone
    EXCEPT this one") and the ordering comparisons — leaves the audience open
    and cannot scope a line to this plugin's actors.
    """
    return operator == 0x00 and comp_value == 1.0


def _or_clauses(tests) -> list:
    """Condition tests grouped into AND-ed clauses of OR-ed members (the OR flag is last)."""
    clauses, current = [], []
    for test in tests:
        current.append(test)
        if not test[5]:
            clauses.append(current)
            current = []
    return clauses + ([current] if current else [])
