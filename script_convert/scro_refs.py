"""SCRO tables -> converter property refs, and stale-name recovery.

A TES4 script's SCRO table is the set of forms the COMPILED script binds;
the source text can spell them under names no record carries any more.
`preload_scro_refs` registers every SCRO as a typed property before a body
converts, and `resolve_scro_aliases` maps an unresolvable body name onto the
one SCRO the body never spells.

See: docs/commentary/script_convert.md#scro-table-outranks-script-text
"""

import re

from script_convert.command_rows import KNOWN_COMMANDS
from script_convert.constants import NAMED_CALL, is_player, papyrus_quoted, safe_property_name
from script_convert.cross_ref import CrossRefGraph
from script_convert.named_records import own_plugin
from script_convert.resolve_name import papyrus_type_for, record_property_type
from script_convert.target import is_fallout4

#: PlayerRef 0x14 and the player base NPC_ 0x07: both are the `player` keyword, never a bound property.
_PLAYER_FORMIDS = frozenset({'00000014', '00000007'})

_SCRO_WALK_SKIP_KEYWORDS = frozenset({
    'begin', 'end', 'if', 'elseif', 'else', 'endif', 'while', 'loop',
    'endwhile', 'return', 'set', 'to', 'short', 'long', 'float', 'ref',
    'int', 'string_var', 'array_var', 'scn', 'scriptname', 'let', 'eval',
    'foreach', 'break', 'continue',
})


#: A name the script itself declares (a local) or a block it begins: never a form.
_OWN_NAME = re.compile(r'^[ \t]*(?:short|long|float|ref|reference|int|string_var|array_var|begin)[ \t]+(\w+)',
                       re.I | re.M)

#: A name opening an expression with another name straight after it: a command and its first operand.
_COMMAND_CALL = re.compile(r'(?:^|[(=<>&|!+*/,-]|\b(?:if|elseif|to|eval)\b)[ \t]*'
                           r'(?!(?:if|elseif|set|let)\b)([A-Za-z_]\w*)(?=[ \t]+\d*[A-Za-z_])',
                           re.I | re.M)


def _scro_body_tokens(body: str) -> list:
    """Return the candidate form-reference names in a TES4 script body.

    A dotted `NDLathonREF.disable` contributes only its RECEIVER, which is the
    part that names a form.  Comments are stripped, quotes around a name are
    dropped but the name kept, numeric literals never match, and command names
    are skipped, listed ones and any name called with an operand (a command is
    not a form).  The result is a superset, which resolve_scro_aliases handles
    by construction.
    """
    lines = []
    for raw in body.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        lines.append(raw.split(';', 1)[0])
    text = re.sub(r'"([^"]*)"', r' \1 ', '\n'.join(lines))
    own = {name.lower() for pattern in (_OWN_NAME, _COMMAND_CALL) for name in pattern.findall(text)}
    out = []
    for m in re.finditer(r'\b\d*[A-Za-z_]\w*(?:\.\w+)?',
                         text):
        head = m.group(0).split('.', 1)[0]
        low = head.lower()
        if low in _SCRO_WALK_SKIP_KEYWORDS or low in KNOWN_COMMANDS or low in own:
            continue
        out.append(head)
    return out


def resolve_scro_aliases(body: str, scros: list, xref: CrossRefGraph) -> dict:
    """Map each name in `body` that resolves to NO record onto its SCRO's EditorID, or onto a look-up by name.

    The binding is a set difference: as many SCROs unspelled by the body as body names that resolve to nothing,
    paired in order when the SCROs are of one record type. As many SCROs that no export here names are records another mod adds in a master's id range,
    asked for as the script runs; some of both make nothing certain. The player is a keyword, never a SCRO.
    See: docs/commentary/script_convert.md#scro-table-outranks-script-text
    """
    if not scros:
        return {}
    tokens = _scro_body_tokens(body)
    if not tokens:
        return {}
    spelled = {t.lower() for t in tokens}

    unspelled, types, unnamed = [], set(), 0
    for fid in scros:
        if fid in _PLAYER_FORMIDS:
            continue
        edid = xref.formid_to_edid.get(fid)
        if not edid:
            unnamed += 1
        elif edid.lower() not in spelled:
            unspelled.append(edid)
            types.add(xref.record_type.get(fid, ''))
    if bool(unspelled) == bool(unnamed) or len(types) > 1:
        return {}

    unresolved = []
    for tok in dict.fromkeys(tokens):
        low = tok.lower()
        if is_player(low):
            continue
        if xref.edid_to_formid.get(low):
            continue
        unresolved.append(tok)
    if len(unresolved) != (unnamed or len(unspelled)):
        return {}
    if unnamed and not is_fallout4():
        return {}
    asked = [f'{NAMED_CALL}{papyrus_quoted(name)}, {papyrus_quoted(own_plugin(xref))})' for name in unresolved]
    return dict(zip((name.lower() for name in unresolved), asked if unnamed else unspelled))


#: A raw FormID as a command's operand; one of digits only has six or more and starts with 0.
_RAW_ID = re.compile(r'(?<=[A-Za-z][ \t])(?:0\d{5,7}|(?=\d*[A-Fa-f])[0-9A-Fa-f]{1,8})(?=[ \t]*(?:$|[;\r\n\d]))', re.M)


def named_ids(body: str, scros: list, xref: CrossRefGraph) -> str:
    """`body` with each raw FormID operand changed to its form's EditorID: the one of `scros` with that object id,
    else the first master's (dialogue has no `scros`).
    See: docs/commentary/script_convert.md#raw-formids-in-scripts
    """
    held = {fid[2:].upper(): xref.formid_to_edid[fid] for fid in scros if fid in xref.formid_to_edid}
    taken = {name.lower() for name in _OWN_NAME.findall(body)}

    def named(match) -> str:
        """The EditorID, or the text as it was."""
        raw = match.group(0)
        if raw.lower() in taken or raw.lower() in xref.edid_to_formid:
            return raw
        fid = raw.upper().zfill(8)
        return held.get(fid[2:]) or (xref.formid_to_edid.get(fid, raw) if fid.startswith('00') else raw)
    return _RAW_ID.sub(named, body)


def scro_text(body: str, scros: list, xref: CrossRefGraph) -> str:
    """named_ids, then parted_text."""
    return parted_text(named_ids(body, scros, xref), scros, xref)


def parted_text(body: str, scros: list, xref: CrossRefGraph) -> str:
    """`body` with a quest name two quests share changed to the newer's own, when `scros` holds only the newer.
    See: docs/commentary/script_convert.md#shared-quest-names
    """
    for fid in (f for f in scros if f in xref.parted):
        name = xref.parted[fid]
        shared = name.rsplit('_', 1)[0]
        if xref.edid_to_formid.get(shared.lower()) not in scros:
            body = re.sub(rf'\b{re.escape(shared)}\b', name, body, flags=re.I)
    return body


def scro_list(rec: dict, prefix: str = '') -> list:
    """Return a record's SCRO FormIDs in table order (optionally a stage log's)."""
    out = []
    i = 0
    while True:
        fid = rec.get(f'{prefix}SCRO[{i}]')
        if fid is None:
            break
        out.append(fid)
        i += 1
    return out


def preload_scro_refs(conv, rec: dict, xref: CrossRefGraph) -> None:
    """Pre-populate converter property_refs from SCRO entries in a record."""
    for fid in scro_list(rec):
        add_scro_ref(conv, fid, xref)


def preload_stage_scro_refs(conv, rec: dict, xref: CrossRefGraph,
                            stage_arr_idx: int, log_arr_idx: int) -> None:
    """Pre-populate converter property_refs from per-stage/log SCRO entries."""
    for fid in scro_list(rec, f'Stage[{stage_arr_idx}].Log[{log_arr_idx}].'):
        add_scro_ref(conv, fid, xref)


def add_scro_ref(conv, fid: str, xref: CrossRefGraph) -> None:
    """Add a single SCRO FormID as a property ref on the converter.

    A QUST stays the generic `Quest` (the body promotes it on dot access);
    other records take their attached script's type when it binds.  A property already
    typed more specifically than `Quest`, or typed `ActorBase`, is kept.
    See: docs/commentary/script_convert.md#property-type-merge
    """
    if fid in _PLAYER_FORMIDS:
        return
    edid = xref.formid_to_edid.get(fid)
    if not edid:
        return
    rtype = xref.record_type.get(fid, '')
    ptype = papyrus_type_for(xref, fid, rtype) if rtype == 'QUST' else record_property_type(conv, fid, edid)
    key = safe_property_name(edid)
    cur = conv.sc.property_refs.get(key, '')
    if cur == 'ActorBase' or (cur and cur != 'Quest' and ptype == 'Quest'):
        return
    conv.sc.property_refs[key] = ptype
