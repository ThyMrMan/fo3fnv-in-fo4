"""The `SetTalkingActivatorActor` calls in FO3/FNV scripts: which actor speaks through which activator.

See: docs/commentary/record_convert_dialogue.md#fallout-talking-activators
"""

import re

from ..base.text_reader import get_str, info_result_script

#: `[ref.]SetTalkingActivatorActor [actor]` on one TES4 script line.
_CALL = re.compile(r'^[ \t]*(?:(\w+)[ \t]*\.[ \t]*)?settalkingactivatoractor\b[ \t]*(\w*)', re.I | re.M)


def _bodies(by_type: dict):
    """(SCPT record or None, script text) for every script, INFO result and quest stage result."""
    for rec in by_type.get('SCPT', []):
        yield rec, get_str(rec, 'SCTX') or ''
    for rec in by_type.get('INFO', []):
        yield None, info_result_script(rec)
    for rec in by_type.get('QUST', []):
        yield from ((None, v) for k, v in rec.items() if 'ResultScript' in k and isinstance(v, str))


def _code(text: str) -> str:
    """A script text with real newlines and no `;` comments."""
    lines = text.replace('\\r\\n', '\n').replace('\\n', '\n').split('\n')
    return '\n'.join(line.split(';', 1)[0] for line in lines)


def scan_pairs(by_type: dict) -> set:
    """{(TACT EditorID lower, actor base source FormID hex)} named by each call site.

    The talker is the call's reference, or for a bare call every TACT the script is attached to.
    """
    tacts = {get_str(r, 'EditorID').lower(): r for r in by_type.get('TACT', []) if get_str(r, 'EditorID')}
    placed = {get_str(r, 'EditorID').lower(): r for s in ('REFR', 'ACHR', 'ACRE')
              for r in by_type.get(s, []) if get_str(r, 'EditorID')}
    base_edid = {r.get('FormID', '').upper(): e for e, r in tacts.items()}
    pairs = set()
    for script, text in _bodies(by_type):
        for talker, actor in _CALL.findall(_code(text)):
            actor_ref = placed.get(actor.lower())
            if actor_ref is None:
                continue
            if talker:
                ref = placed.get(talker.lower())
                names = [base_edid.get((ref or {}).get('NAME', '').upper())]
            else:
                names = [e for e, r in tacts.items() if script and r.get('SCRI') == script.get('FormID')]
            pairs |= {(n, actor_ref['NAME'].upper()) for n in names if n}
    return pairs
