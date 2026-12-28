"""Packages a script gives an actor (`AddScriptPackage`): which actor each call means.

The call sites are in object scripts, dialogue result scripts and quest
stages; one with no named actor means the script's owner or the line's
speaker.
"""

import re
import struct

from ..base.master_export import records_of
from ..base.text_reader import get_int, get_str, remap_formid, get_formid_index_offset


def masters_then_own(by_type: dict, master_export, sig: str):
    """Yield the masters' records of `sig`, then the plugin's own."""
    yield from (rec for _key, rec in records_of(master_export, sig))
    yield from by_type.get(sig, [])


GET_IS_ID_FUNCS = frozenset({72, 73})   # GetIsID, GetIsCreature


def _speaker_from_conditions(rec: dict) -> int:
    """The actor a dialogue INFO is restricted to, via its GetIsID condition.

    Returns 0 when the INFO is not actor-specific (a shared topic), in which
    case a bare `AddScriptPackage` has no single target to resolve.
    """
    i = 0
    while True:
        raw = rec.get(f'Condition[{i}].Raw')
        if raw is None:
            return 0
        i += 1
        if not raw:
            continue
        try:
            blob = bytes.fromhex(raw)
            if len(blob) < 20:
                continue
            func = struct.unpack('<I', blob[8:12])[0]
            param1 = struct.unpack('<I', blob[12:16])[0]
        except (ValueError, struct.error):
            continue
        if func in GET_IS_ID_FUNCS and param1:
            # A CTDA param is a RAW TES4 id; the caller remaps it like every
            # other id it produces.
            return param1


#   ref.AddScriptPackage PkgEdid   /   AddScriptPackage PkgEdid   (implicit)
# Quoted and comma forms both occur: `AddScriptPackage "Pkg"`, `ref.foo, Pkg`.
#
# The export escapes the script's newlines and tabs as the LITERAL two-character
# sequences \r \n \t (a backslash followed by the letter), so the text arrives
# as one physical line.  Both matter here:
#   * `\t` before a ref name would otherwise be captured INTO it, turning
#     `CelebroRef` into `tCelebroRef` and resolving nothing.
#   * a `;` comment runs to the next `\r\n`, not to a real newline, so comment
#     stripping has to work on the escaped form or every commented-out call is
#     read as live code.  Nehrim's StartCelleTrigZonePlayerStoryvar01SCRIPT has
#     `;\tCelebroRef.AddScriptPackage, ...` — disabled by its author, and
#     attaching it would resurrect content the mod deliberately cut.
_ADD_SCRIPT_PACKAGE_RE = re.compile(
    r'(?:([A-Za-z]\w*)\s*\.\s*)?AddScriptPackage[\s,]+"?(\w+)"?', re.I)

_SCRIPT_ESCAPES = (('\\r\\n', '\n'), ('\\n', '\n'), ('\\r', '\n'),
                   ('\\t', ' '))


def _script_lines(text: str):
    """Yield the script's LIVE source lines, comments and escapes resolved."""
    if not text:
        return
    for old, new in _SCRIPT_ESCAPES:
        text = text.replace(old, new)
    for line in text.split('\n'):
        yield line.split(';', 1)[0]


def _raw_fid(rec: dict, field: str) -> int:
    """The record's `field` FormID as a RAW int, 0 when absent or malformed."""
    try:
        return int(rec.get(field, '0') or '0', 16)
    except ValueError:
        return 0


def _script_actor_owners(recs) -> dict:
    """script fid -> [actor fid, ...] carrying it, by inverting SCRI.

    A bare `AddScriptPackage` acts on the script's OWN actor, the majority
    form.  An object script attached to several actors forces the package on
    each, which is what TES4 does.  Ids stay RAW, like every other id the
    caller's `_scan` sees.
    """
    script_actors = {}
    for sig in ('NPC_', 'CREA'):
        for rec in recs(sig):
            sfid = _raw_fid(rec, 'SCRI')
            if sfid:
                script_actors.setdefault(sfid, []).append(
                    _raw_fid(rec, 'FormID'))
    return script_actors


def _scan_scpt_packages(recs, scan) -> None:
    """Scan every SCPT's text, attributing a bare call to each owning actor."""
    script_actors = _script_actor_owners(recs)
    for rec in recs('SCPT'):
        text = get_str(rec, 'ScriptText') or get_str(rec, 'SCTX')
        if not text:
            continue
        owners = script_actors.get(_raw_fid(rec, 'FormID'), [])
        if owners:
            for owner in owners:
                scan(text, owner)
        else:
            scan(text)


def _scan_info_packages(recs, scan) -> None:
    """Scan every INFO result script, attributing a bare call to the SPEAKER.

    The speaker is named by the INFO's own GetIsID/GetIsCreature condition —
    authored data, exactly how Oblivion restricts a response to one NPC.
    """
    for rec in recs('INFO'):
        text = get_str(rec, 'ResultScript')
        if not text:
            continue
        scan(text, _speaker_from_conditions(rec))


def _scan_qust_packages(recs, scan) -> None:
    """Scan every QUST stage log's result script; no implicit actor applies."""
    for rec in recs('QUST'):
        s = 0
        while f'Stage[{s}].Index' in rec:
            lc = get_int(rec, f'Stage[{s}].LogCount')
            for j in range(max(lc, 1)):
                scan(get_str(rec, f'Stage[{s}].Log[{j}].ResultScript'))
            s += 1


def script_given_names(by_type: dict) -> set:
    """Lower-case EditorIDs of the packages any script, line or quest stage of `by_type` gives an actor
    (AddScriptPackage), whether or not the actor is known."""
    names = set()

    def scan(text: str, _owner: int = 0) -> None:
        """Add the packages `text` names."""
        names.update(m.group(2).lower() for line in _script_lines(text) for m in _ADD_SCRIPT_PACKAGE_RE.finditer(line))

    for each in (_scan_scpt_packages, _scan_info_packages, _scan_qust_packages):
        each(lambda sig: by_type.get(sig, ()), scan)
    return names


def build_script_assigned_packages(by_type: dict, fid_to_edid: dict,
                                   master_export: dict = None) -> dict:
    """pack_fid -> set(actor ref_fid) for packages forced on by script.

    TES4's `AddScriptPackage` puts a package on an actor that does NOT list it
    in its AI package array — the package exists only to be forced on later.
    Skyrim has no equivalent call (`SetOverridePackage` is a Fallout 4 API and
    is absent from SkyrimSE.exe 1.6; only `EvaluatePackage` and
    `KeepOffsetFromActor` exist), so the forced package must instead be
    attached to the actor's quest alias as an ALPC.  Then the converted
    `EvaluatePackage()` can actually select it, because it is finally ON the
    stack the engine arbitrates.

    Without this the package is invisible to arbitration and silently never
    runs: 35 of Nehrim's 43 script-assigned packages and 75 of Oblivion's 97
    appear on no actor at all.  MQ00CalebroPackage04 is the visible case —
    Nehrim's Celebro stops following the player because the package that should
    take over was never anywhere the engine could find it.

    Both call forms are recovered.  `ref.AddScriptPackage Pkg` names the actor
    explicitly; a bare `AddScriptPackage Pkg` targets the script's own owner,
    which for an INFO result script is the SPEAKER — resolved by the caller
    via `speaker_refs`, since only the dialogue converter knows who that is.
    """
    # `fid_to_edid` is keyed on RAW export FormIDs, but every id this plan
    # produces has to be in the same space as `get_formid()` — which applies
    # the load-order index offset — or PackagePlan's base_to_ref/alias lookups
    # miss and the ALPC is never written.
    edid_to_fid = {v.lower(): k for k, v in fid_to_edid.items() if v}
    offset = get_formid_index_offset()
    out = {}

    def _scan(text: str, implicit_ref: int = 0):
        if not text or 'addscriptpackage' not in text.lower():
            return
        for line in _script_lines(text):
            for m in _ADD_SCRIPT_PACKAGE_RE.finditer(line):
                pfid = edid_to_fid.get(m.group(2).lower())
                if not pfid:
                    continue
                ref = (edid_to_fid.get(m.group(1).lower()) if m.group(1)
                       else implicit_ref)
                if ref:
                    out.setdefault(remap_formid(pfid, offset), set()).add(
                        remap_formid(ref, offset))

    def _recs(sig):
        """The masters' records of `sig`, then the plugin's own."""
        return masters_then_own(by_type, master_export, sig)

    _scan_scpt_packages(_recs, _scan)
    _scan_info_packages(_recs, _scan)
    _scan_qust_packages(_recs, _scan)
    return out
