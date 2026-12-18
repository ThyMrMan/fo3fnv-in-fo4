#!/usr/bin/env python3
"""Antigravity lifecycle hook adapter for the repo code-rules and doc-links gates.

Reuses `.claude/hooks/doc_rules_gate.py` and `tools/validate/safe_run.py` while
speaking Antigravity's camelCase protojson stdout contract (`PreToolUse`,
`PostToolUse`, `Stop`).  See: docs/reference/script_convert_architecture.md#what-the-gate-must-see
"""

import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.claude', 'hooks'))

import doc_rules_gate as claude_gate
from tools.validate import doc_links as DL
from tools.validate import safe_run as SR

#: File-editing tool names across Antigravity CLI and IDE surfaces.
EDIT_TOOLS = frozenset({
    'edit_file', 'write_file', 'write_to_file',
    'replace_file_content', 'multi_replace_file_content',
})

#: Shell-execution tool names whose writes are hashed before and after running.
SHELL_TOOLS = frozenset({'run_command'})

#: Temp directory for per-command snapshots and per-conversation turn records.
STATE_DIR = os.path.join(tempfile.gettempdir(), 'agy_doc_rules_gate')

#: Root markdown files checked alongside `docs/` by `tools.validate.doc_links`.
EXTRA_DOCS = frozenset(
    os.path.realpath(os.path.join(ROOT, name)) for name in DL.EXTRA_SOURCES)

#: `Stop` termination reasons eligible to block on unfinished paired edits.
NORMAL_STOP = frozenset({'', 'NO_TOOL_CALL'})

#: Characters stripped when turning a conversation or tool-call ID into a filename.
SAFE_ID = re.compile(r'[^A-Za-z0-9._-]+')


def _safe_name(raw) -> str:
    """Sanitize an ID string for use as a temp filename stem."""
    return SAFE_ID.sub('_', str(raw or 'default'))[:80] or 'default'


def _tool_info(payload: dict) -> tuple:
    """Return `(tool_name, args_dict, call_id)` from a tool hook payload."""
    call = payload.get('toolCall') or {}
    return call.get('name') or '', call.get('args') or {}, call.get('id') or ''


def _target_path(args: dict) -> str:
    """Return the target file path from an Antigravity edit/write args dict."""
    return args.get('Path') or args.get('TargetFile') or args.get('file_path') or ''


def _touched_docs(tool: str, args: dict) -> bool:
    """True when `tool` wrote a `.md` inside `docs/` or `doc_links.EXTRA_SOURCES`."""
    if tool not in EDIT_TOOLS:
        return False
    path = _target_path(args)
    if not path or not path.lower().endswith('.md'):
        return False
    real = os.path.realpath(path)
    return claude_gate.DOCS in real or real in EXTRA_DOCS


def _apply_edit_file(args: dict, text: str):
    """Apply `edit_file` (`Target`/`Replacement` or `Edits`) to `text`, or None."""
    edits = args.get('Edits')
    pairs = edits if edits is not None else [args]
    if not pairs:
        return None
    for one in pairs:
        target = one.get('Target') or ''
        if not target or target not in text:
            return None
    for one in pairs:
        text = text.replace(one.get('Target') or '', one.get('Replacement') or '')
    return text


def _apply_replace(tool: str, args: dict, text: str):
    """Apply IDE `replace_file_content` / `multi_replace_file_content`, or None."""
    chunks = (args.get('ReplacementChunks') if tool == 'multi_replace_file_content'
              else [args])
    if not chunks:
        return None
    for one in chunks:
        target = one.get('TargetContent') or ''
        if not target or target not in text:
            return None
        count = -1 if one.get('AllowMultiple') else 1
        text = text.replace(target, one.get('ReplacementContent') or '', count)
    return text


def _pending_text(tool: str, args: dict) -> tuple:
    """Return `(path, post_edit_text)` for a judged `.py` write, or `(None, None)`."""
    path = _target_path(args)
    if not claude_gate.judged(path, must_exist=False):
        return None, None
    if tool == 'write_file':
        content = args.get('Content') or ''
        if not args.get('Append'):
            return path, content
        existing = _read_text(path)
        return path, (existing or '') + content
    if tool == 'write_to_file':
        return path, args.get('CodeContent') or ''
    text = _read_text(path)
    if text is None:
        return None, None
    got = (_apply_edit_file(args, text) if tool == 'edit_file'
           else _apply_replace(tool, args, text))
    return (path, got) if got is not None else (None, None)


def _read_text(path: str):
    """Read UTF-8 text from `path`, returning None when it cannot be opened."""
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return None


def _snapshot_path(call_id: str) -> str:
    """Temp JSON path holding pre-command `.py` hashes for `call_id`."""
    return os.path.join(STATE_DIR, 'snap_' + _safe_name(call_id) + '.json')


def _turn_file(payload: dict) -> str:
    """Temp JSON path holding paths and doc flags touched in this conversation."""
    conv = payload.get('conversationId') or 'default'
    return os.path.join(STATE_DIR, 'turn_' + _safe_name(conv) + '.json')


def _write_json(path: str, data: dict) -> None:
    """Write `data` as JSON to `path`, creating `STATE_DIR` if absent."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(data, fh)


def _read_json(path: str):
    """Load JSON from `path`, returning None if absent or malformed."""
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _save_turn(payload: dict, paths: list, docs: bool) -> None:
    """Merge newly touched `.py` paths and `docs` flag into the turn record."""
    record = _turn_file(payload)
    state = _read_json(record) or {'paths': [], 'docs': False}
    merged = sorted(set(state.get('paths') or []) | {os.path.realpath(p) for p in paths})
    _write_json(record, {'paths': merged, 'docs': bool(state.get('docs') or docs)})


def _gate_paths(paths: list, defer: bool) -> str:
    """Gate every path in `paths` and return combined failure text, or `''`."""
    chunks = []
    for path in paths:
        code, report = claude_gate.gate(path, defer=defer)
        if code:
            chunks.append(report or ('  code-rules gate failed on %s (exit %s)\n' % (path, code)))
    return '\n'.join(chunks)


def _save_shell_snapshot(call_id: str) -> None:
    """Hash first-party `.py` files before `run_command` executes."""
    if not call_id:
        return
    digests = {str(p): h for p, h in SR.digests().items()}
    _write_json(_snapshot_path(call_id), digests)


def _check_shell_writes(payload: dict, call_id: str) -> dict:
    """Diff first-party `.py` hashes after `run_command` and gate any writes."""
    if not call_id:
        return {}
    snap = _snapshot_path(call_id)
    before = _read_json(snap)
    try:
        os.remove(snap)
    except OSError:
        pass
    if before is None:
        return {}
    changed = sorted(
        str(p) for p, h in SR.digests().items() if before.get(str(p)) != h)
    if not changed:
        return {}
    _save_turn(payload, changed, False)
    report = _gate_paths(changed, defer=False)
    if not report:
        return {}
    return {'overwriteResult': report + (
        '\nA shell command left code-rules violations in lines it changed. '
        'Fix them before continuing.')}


def handle_pre(payload: dict) -> dict:
    """Gate predicted `.py` edits before writing, or snapshot before shell calls."""
    tool, args, call_id = _tool_info(payload)
    if tool in SHELL_TOOLS:
        _save_shell_snapshot(call_id)
        return {}
    if tool not in EDIT_TOOLS:
        return {}
    path, text = _pending_text(tool, args)
    if not path:
        return {}
    code, report = claude_gate.gate_pending(path, text)
    if not code:
        return {}
    msg = report or ('  the code-rules gate failed with no report (exit %s)\n' % code)
    return {
        'decision': 'deny',
        'reason': msg + (
            '\nTHIS EDIT WAS NOT APPLIED. Revise it to clear the violations '
            'above -- they are on the lines this edit touches -- then retry.'),
    }


def handle_post(payload: dict) -> dict:
    """Record written `.py` files, check doc links, and gate shell writes."""
    tool, args, call_id = _tool_info(payload)
    if tool in SHELL_TOOLS:
        return _check_shell_writes(payload, call_id)
    if tool not in EDIT_TOOLS:
        return {}
    path = _target_path(args)
    py_paths = [path] if claude_gate.judged(path) else []
    docs_hit = _touched_docs(tool, args)
    if py_paths or docs_hit:
        _save_turn(payload, py_paths, docs_hit)
    reports = _post_reports(py_paths, docs_hit)
    return {'overwriteResult': '\n'.join(reports)} if reports else {}


def _post_reports(py_paths: list, docs_hit: bool) -> list:
    """Collect post-edit doc-link and code-rules failure messages."""
    reports = []
    if docs_hit and os.path.isfile(claude_gate.LINKS):
        code, report = claude_gate.gate_docs()
        if code:
            reports.append((report or 'doc_links failed\n') + (
                '\nA broken link or an unindexed doc loses the knowledge '
                'it points at. Fix it now.'))
    if py_paths:
        py_report = _gate_paths(py_paths, defer=True)
        if py_report:
            reports.append(py_report + (
                '\nThese violations are in lines your edit changed. '
                'Fix them now.'))
    return reports


def handle_stop(payload: dict) -> dict:
    """Block normal turn completion if paired `.py` rules or doc links fail."""
    if (payload.get('terminationReason') or '') not in NORMAL_STOP:
        return {}
    record = _turn_file(payload)
    state = _read_json(record)
    if not state:
        return {}
    reports = _stop_reports(state)
    if reports:
        return {'decision': 'continue', 'reason': '\n'.join(reports)}
    try:
        os.remove(record)
    except OSError:
        pass
    return {}


def _stop_reports(state: dict) -> list:
    """Collect full-rule `.py` and doc-link failure messages for turn end."""
    reports = []
    live = sorted({p for p in (state.get('paths') or []) if claude_gate.judged(p)})
    if live:
        py_report = _gate_paths(live, defer=False)
        if py_report:
            reports.append(py_report + (
                '\nThe turn cannot end with an unused import, an undefined '
                'name, a dead citation, or an unfixed rule violation in lines '
                'you changed. Finish the pair or fix it now.'))
    if state.get('docs') and os.path.isfile(claude_gate.LINKS):
        code, doc_report = claude_gate.gate_docs()
        if code:
            reports.append((doc_report or 'doc_links failed\n') + (
                '\nThe turn cannot end with a broken doc link or unindexed doc.'))
    return reports


def dispatch(payload: dict) -> dict:
    """Route a decoded Antigravity hook payload to its event handler."""
    if not os.path.isfile(claude_gate.GATE):
        return {}
    event = payload.get('hookEventName')
    if event == 'PreToolUse':
        return handle_pre(payload)
    if event == 'PostToolUse':
        return handle_post(payload)
    if event == 'Stop':
        return handle_stop(payload)
    return {}


def main() -> int:
    """Read hook JSON on stdin, emit protojson result on stdout, exit 0."""
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.stdout.write('{}\n')
        return 0
    result = dispatch(payload)
    sys.stdout.write(json.dumps(result) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
