"""Which FO3/FNV animations one script plays and another asks about, so both use the shared record (F3NV_State).

A script that only asks about its own animations keeps the record in its own
variables (anim_playing_falloutnv). A key is what a play or an IsAnimPlaying is
aimed at: the script the reference runs (`script:<EditorID>`, so a script's own
bare read and another script's named play meet) or the reference (`ref:<FormID>`).
See: docs/fork/fo4_plan_closing_drift.md#g16
"""

import functools
import re

from fo4_import.base.imposters import imposters
from fo4_import.base.install import use_source
from fo4_import.pipeline.export_index import export_records, plugin_sources

#: This worker's shared keys, scripts (EditorIDs, lower) touching one, whether any asks of idles, region imposters.
SHARED = {'keys': frozenset(), 'scripts': frozenset(), 'idles': False, 'imposters': frozenset()}
_COMMENT = re.compile(r';[^\n]*')
_USE = re.compile(r'(?:\b(\w+)\s*\.\s*)?\b(playgroup|isanimplaying)\b', re.I)
_ASKS_IDLE = re.compile(r'\bgetanimaction\s*[=!]=\s*13\b', re.I)
_SET = re.compile(r'\bset\s+(\w+)\s+to\s+(\w+)[ \t]*(?=\r?\n|$)', re.I)
_READ = 'isanimplaying'
_SELF = frozenset({'', 'self', 'this', 'getself'})


# ---------------------------------------------------------------------------
# What a reference name is
# ---------------------------------------------------------------------------

@functools.cache
def placements(export_dir: str) -> tuple:
    """({base FormID: its placed references}, {placed reference: its linked reference}) of the export's REFRs."""
    placed, linked = {}, {}
    for rec in export_records(export_dir, 'REFR'):
        placed.setdefault(rec.get('NAME', ''), []).append(rec['FormID'])
        if rec.get('XLKR.LinkedRef'):
            linked[rec['FormID']] = rec['XLKR.LinkedRef']
    return placed, linked


def linked_refs(xref, script_edid: str) -> list:
    """The references linked (XLKR) from each placed reference of the records script `script_edid` sits on."""
    export_dir = getattr(xref, 'export_dir', '') if xref else ''
    fid = script_fid(xref, script_edid) if export_dir else ''
    if not fid:
        return []
    placed, linked = placements(str(export_dir))
    refs = [r for owner in xref.attached_records(fid) for r in placed.get(owner, [owner])]
    return [linked[r] for r in refs if r in linked]


def script_fid(xref, script_edid: str) -> str:
    """The FormID of script `script_edid`; '' when unknown."""
    return next((f for f, e in xref.script_formid_to_edid.items() if e.lower() == script_edid.lower()), '')


def _ref_key(xref, fid: str) -> str:
    """The key of reference (or base) `fid`: the script it runs, else itself."""
    script = xref.record_scri.get(fid) or xref.record_scri.get(xref.record_base.get(fid, ''), '')
    edid = xref.script_formid_to_edid.get(script, '')
    return f'script:{edid.lower()}' if edid else f'ref:{fid}'


def keys_of(xref, edid: str, name: str, held: dict) -> frozenset:
    """The keys `name` ('' Self) has in script `edid`, whose variables hold `held` {variable lower: names}."""
    low = name.lower()
    if low in _SELF:
        return frozenset({f'script:{edid.lower()}'}) if edid else frozenset()
    if low in held:
        return frozenset().union(*(keys_of(xref, edid, value, {}) for value in held[low]))
    if low == 'getlinkedref':
        return frozenset(_ref_key(xref, fid) for fid in linked_refs(xref, edid))
    fid = xref.edid_to_formid.get(low, '')
    return frozenset({_ref_key(xref, fid)}) if fid else frozenset()


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------

def _held(text: str) -> dict:
    """{variable lower: the names `set <variable> to <name>` gives it}."""
    out = {}
    for var, value in _SET.findall(text):
        out.setdefault(var.lower(), []).append(value)
    return out


def _script_texts(by_type: dict):
    """(SCPT EditorID, '', text) or ('', a fragment's own mark, text) of every script in `by_type`."""
    for sig in ('SCPT', 'INFO', 'QUST', 'PACK', 'TERM'):
        for rec in by_type.get(sig, ()):
            for key, value in rec.items():
                if key != 'SCTX' and not key.endswith(('Script', 'ScriptEnd')):
                    continue
                text = _COMMENT.sub('', str(value).replace('\\r\\n', '\n').replace('\\t', '\t'))
                if sig == 'SCPT':
                    yield rec.get('EditorID', ''), '', text
                else:
                    yield '', f'{rec.get("FormID")}.{key}', text


def _touched(by_type: dict, xref) -> dict:
    """{script or fragment mark: ({keys it plays}, {keys it reads})}."""
    out = {}
    for edid, mark, text in _script_texts(by_type):
        uses = _USE.findall(text)
        held = _held(text) if uses else {}
        for ref, command in uses:
            pair = out.setdefault(edid.lower() or mark, (set(), set()))
            pair[command.lower() == _READ].update(keys_of(xref, edid, ref, held))
    return out


def find_shared(by_type: dict, xref) -> dict:
    """SHARED: the keys one script plays and another reads, then all a script touching one touches, so each
    script keeps one kind of record; and whether a script tests GetAnimAction for ANIM_ACTION_FORCE_SCRIPT_ANIM."""
    touched = _touched(by_type, xref)
    players, readers = {}, {}
    for script, pair in touched.items():
        for where, keys in zip((players, readers), pair):
            for key in keys:
                where.setdefault(key, set()).add(script)
    keys = {k for k, who in readers.items() if any(p != r for p in players.get(k, ()) for r in who)}
    scripts = set()
    while new := {s for s, (plays, reads) in touched.items() if keys & (plays | reads)} - scripts:
        scripts |= new
        for script in new:
            keys |= touched[script][0] | touched[script][1]
    return {'keys': frozenset(keys), 'scripts': frozenset(scripts),
            'idles': any(_ASKS_IDLE.search(text) for _, _, text in _script_texts(by_type))}


def shared(ctx, ref: str) -> bool:
    """Whether `ref`'s ('' Self) animations use the shared record here."""
    edid = (ctx.sc.edid or '').lower()
    return edid in SHARED['scripts'] or is_imposter(ctx, ref) or bool(ctx.xref) and not SHARED['keys'].isdisjoint(
        keys_of(ctx.xref, edid, ref or '', {}))


# ---------------------------------------------------------------------------
# Region imposters
# ---------------------------------------------------------------------------

def imposter_ids(export_dir: str) -> frozenset:
    """The region imposters' FormIDs, as in the export, its masters' too."""
    sources = plugin_sources(export_dir)
    use_source(sources[0][0], sources[1:])
    return frozenset(f'{ref:08X}' for ref in imposters())


def is_imposter(ctx, ref: str) -> bool:
    """Whether `ref` names a region imposter.
    See: docs/fork/fo4_pipeline.md#imposter-plays
    """
    return bool(ref and ctx.xref) and ctx.xref.edid_to_formid.get(ref.lower(), '').upper() in SHARED['imposters']
