"""Tests for Antigravity's `.agents/hooks.json` and `agy_rules_gate.py` adapter."""

import json
import subprocess
import sys
from pathlib import Path

from tools.validate import doc_links as DL

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / '.agents'
HOOK_JSON = AGENTS / 'hooks.json'
HOOK_PY = AGENTS / 'hooks' / 'agy_rules_gate.py'


def _run_hook(payload: dict) -> dict:
    """Invoke `agy_rules_gate.py` from `.agents/` as Antigravity does."""
    got = subprocess.run(
        [sys.executable, 'hooks/agy_rules_gate.py'],
        cwd=AGENTS, input=json.dumps(payload),
        capture_output=True, text=True, encoding='utf-8', timeout=60,
    )
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_hooks_json_schema_and_script_path():
    """`.agents/hooks.json` declares valid PreToolUse, PostToolUse, and Stop hooks."""
    data = json.loads(HOOK_JSON.read_text(encoding='utf-8'))
    gate = data['doc-rules-gate']
    for event in ('PreToolUse', 'PostToolUse'):
        groups = gate[event]
        assert isinstance(groups, list) and groups
        assert 'edit_file' in groups[0]['matcher']
        assert 'run_command' in groups[0]['matcher']
        assert groups[0]['hooks'][0]['command'] == 'python hooks/agy_rules_gate.py'
    assert isinstance(gate['Stop'], list) and gate['Stop']
    assert 'command' in gate['Stop'][0]
    assert HOOK_PY.is_file()


def test_gemini_md_is_in_doc_links_sources():
    """`doc_links.sources()` checks `GEMINI.md` alongside `CLAUDE.md`."""
    assert (ROOT / 'GEMINI.md') in DL.sources()


def test_pre_tool_use_denies_dirty_write_and_allows_clean():
    """`PreToolUse` emits `decision: deny` on a rule-breaking `.py` write."""
    probe = ROOT / 'tools' / 'validate' / '_agy_hook_probe.py'
    dirty = '"""M."""\n\n\ndef f() -> int:\n    """D."""\n    x = 1  # stray\n    return x\n'
    clean = '"""M."""\n\n\ndef f() -> int:\n    """D."""\n    return 1\n'
    res_dirty = _run_hook({
        'hookEventName': 'PreToolUse',
        'conversationId': 'test-pre-dirty',
        'toolCall': {
            'id': 'c1',
            'name': 'write_file',
            'args': {'Path': str(probe), 'Content': dirty, 'Overwrite': True},
        },
    })
    assert res_dirty.get('decision') == 'deny'
    assert 'inline-comments' in res_dirty.get('reason', '')
    res_clean = _run_hook({
        'hookEventName': 'PreToolUse',
        'conversationId': 'test-pre-clean',
        'toolCall': {
            'id': 'c2',
            'name': 'write_file',
            'args': {'Path': str(probe), 'Content': clean, 'Overwrite': True},
        },
    })
    assert res_clean == {}


def test_pre_edit_file_and_stop_block_open_paired_import():
    """Unused import passes `PreToolUse` (`--defer-paired`) but blocks `Stop`."""
    probe = ROOT / 'tools' / 'validate' / '_agy_stop_probe.py'
    conv = 'test-stop-paired'
    initial = '"""M."""\n\n\ndef f() -> int:\n    """D."""\n    return 1\n'
    with_unused = '"""M."""\n\nimport math\n\n\ndef f() -> int:\n    """D."""\n    return 1\n'
    try:
        probe.write_text(initial, encoding='utf-8', newline='')
        pre = _run_hook({
            'hookEventName': 'PreToolUse',
            'conversationId': conv,
            'toolCall': {
                'id': 'c3',
                'name': 'edit_file',
                'args': {
                    'Path': str(probe),
                    'Target': '"""M."""\n\n\ndef f',
                    'Replacement': '"""M."""\n\nimport math\n\n\ndef f',
                },
            },
        })
        assert pre == {}
        probe.write_text(with_unused, encoding='utf-8', newline='')
        post = _run_hook({
            'hookEventName': 'PostToolUse',
            'conversationId': conv,
            'toolCall': {
                'id': 'c3',
                'name': 'edit_file',
                'args': {'Path': str(probe)},
            },
        })
        assert post == {}
        canceled = _run_hook({
            'hookEventName': 'Stop',
            'conversationId': conv,
            'terminationReason': 'USER_CANCELED',
        })
        assert canceled == {}
        stop = _run_hook({
            'hookEventName': 'Stop',
            'conversationId': conv,
            'terminationReason': 'NO_TOOL_CALL',
        })
        assert stop.get('decision') == 'continue'
        assert 'F401' in stop.get('reason', '') or 'unused' in stop.get('reason', '').lower()
        probe.write_text(initial, encoding='utf-8', newline='')
        stop_ok = _run_hook({
            'hookEventName': 'Stop',
            'conversationId': conv,
            'terminationReason': 'NO_TOOL_CALL',
        })
        assert stop_ok == {}
    finally:
        probe.unlink(missing_ok=True)


def test_run_command_pre_and_post_catches_shell_py_write():
    """Shell snapshot in `PreToolUse` + diff in `PostToolUse` gates written `.py`."""
    probe = ROOT / 'tools' / 'validate' / '_agy_shell_probe.py'
    conv = 'test-shell-write'
    try:
        pre = _run_hook({
            'hookEventName': 'PreToolUse',
            'conversationId': conv,
            'toolCall': {
                'id': 'shell-1',
                'name': 'run_command',
                'args': {'CommandLine': 'echo hi'},
            },
        })
        assert pre == {}
        probe.write_text(
            '"""M."""\n\n\ndef f() -> int:\n    """D."""\n    x = 1  # bad\n    return x\n',
            encoding='utf-8', newline='',
        )
        post = _run_hook({
            'hookEventName': 'PostToolUse',
            'conversationId': conv,
            'toolCall': {
                'id': 'shell-1',
                'name': 'run_command',
                'args': {'CommandLine': 'echo hi'},
            },
        })
        assert 'inline-comments' in post.get('overwriteResult', '')
        probe.unlink()
        assert _run_hook({
            'hookEventName': 'Stop',
            'conversationId': conv,
            'terminationReason': 'NO_TOOL_CALL',
        }) == {}
    finally:
        probe.unlink(missing_ok=True)
