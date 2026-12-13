"""An FO3/FNV add-on's startup scripts wait on Fallout 4 until the base game's opening is over.

See: docs/fork/fo4_pipeline.md#opening-hold
"""
import re

from script_convert import trace_points as _trace
from script_convert.context_setup import chain_records, load_records
from script_convert.cross_ref import export_dirs_with_masters
from script_convert.target import is_fallout4

#: The quests of the base games' openings: a script naming one takes part in the opening and is not held.
OPENING_QUESTS = frozenset({'vcg00', 'vcg01', 'vcg02', 'cg00', 'cg01', 'cg02', 'cg03', 'cg04'})
#: QUST DATA flag Start Game Enabled.
START_GAME = 0x01
#: A script's comments, and its words.
_COMMENT, _WORD = re.compile(r';.*'), re.compile(r'\w+')


# ---------------------------------------------------------------------------
#  Which scripts
# ---------------------------------------------------------------------------

def held_scripts(export_dir: str, by_type: dict) -> frozenset:
    """EditorIDs (lower) of `by_type`'s scripts that run from the start of the game on a quest the base game does not
    have; none for the base game or another target. A master's counts where its script's FormID is in the base's range,
    the same in every plugin (a preorder pack's, overridden by a later mod).
    """
    dirs = export_dirs_with_masters(export_dir) if is_fallout4() else []
    if len(dirs) < 2:
        return frozenset()
    base = {rec['FormID'].upper() for rec in load_records(dirs[0], ('QUST',))['QUST']}
    own = {id(rec) for rec in by_type['QUST']}
    started = {rec['SCRI'].upper() for rec in chain_records(export_dir, by_type, ('QUST',))['QUST']
               if rec.get('SCRI') and int(rec.get('DATA.Flags') or 0) & START_GAME and rec['FormID'].upper() not in base
               and (id(rec) in own or rec['SCRI'].startswith('00'))}
    return frozenset(rec['EditorID'].lower() for rec in by_type['SCPT']
                     if rec.get('EditorID') and rec['FormID'].upper() in started and not _in_opening(rec.get('SCTX', '')))


def _in_opening(source: str) -> bool:
    """Whether exported script text names one of OPENING_QUESTS in its code."""
    code = '\n'.join(_COMMENT.sub('', line) for line in source.replace('\\t', ' ').split('\\r\\n'))
    return any(word.lower() in OPENING_QUESTS for word in _WORD.findall(code))


# ---------------------------------------------------------------------------
#  Their passes
# ---------------------------------------------------------------------------

def lines(conv, extends: str) -> list:
    """A held script's pass only re-arms while the opening runs."""
    held = extends == 'Quest' and conv.xref and conv.sc.edid.lower() in conv.xref.opening_held
    return hold(conv, extends, 'TES4Polyfill.OpeningHeld()', 'opening') if held else []


def hold(conv, extends: str, test: str, why: str, bodies: tuple = ()) -> list:
    """While `test` holds, a pass runs only `bodies` and re-arms ("held: `why`")."""
    arm = [f'    {line.strip()}' for line in conv.sc.poll_return_prefix.splitlines() if line.strip()]
    return [f'  If {test}', *bodies, *_trace.pass_line(extends, f'held: {why}', '    '), *arm, '    Return', '  EndIf']
