"""What the record stages ask of every converted script: the topics it says, its properties, the quests it starts.

A build needs these of its own scripts and all of its masters'. A script's facts are kept by file stamp in one
summary per plugin, so a master's are read from it and only a script changed since is opened. The build logs a
master's folder as one question (SAID); its plan answers it again from the same summary (said_now).

See: docs/fork/fo4_build_speed.md#script-summary
"""

import collections
import functools
import hashlib
import json
import re
from pathlib import Path

from fo4_import.base.file_stamps import Stamps
from fo4_import.pipeline.build_inputs import aside, asked, leave_out
from fo4_import.pipeline.export_index import Layered
from fo4_import.spike.script import PROPERTY, STAGE, declared_properties

#: A converted Say: TES4Polyfill.SayWhenFree(speaker, Topic, target).
SAY_FREE = re.compile(r'SayWhenFree\([^,]+,\s*(\w+)\s*,')
#: A converted Say GREETING by a named reference: the reference.
SAY_GREETING = re.compile(r'SayWhenFree\((\w+),\s*greeting\s*,', re.I)
#: A converted call starting or advancing a quest, or writing its variable (TES4Add_<variable>, assignment).
STARTS = re.compile(r'\b(?:TES4Start|TES4SetStage|StartForObjective|TES4Polyfill\.SetStage)\(\s*\(?(\w+)'
                    r'|\b(\w+)\.(?:SetStage\(|Start\(|TES4Add_\w+\(|\w+\s*=(?!=))')
#: build_inputs question kind: the facts of a master's converted scripts (said_now answers it again).
SAID = 'master spoken lines in'

#: Topics said when free, who says GREETING (both lower), properties [(type, name)], names a call starts or writes.
Facts = collections.namedtuple('Facts', 'said greeters properties starts')
#: What facts() looks for, in the summary's name: a changed pattern reads every script again.
RULES = '\0'.join([*Facts._fields, *(f'{p.flags} {p.pattern}' for p in (SAY_FREE, SAY_GREETING, STARTS, PROPERTY))])


def facts(text: str) -> Facts:
    """The Facts of converted script `text`."""
    return Facts(sorted({m.group(1).lower() for m in SAY_FREE.finditer(text)}),
                 sorted({m.group(1).lower() for m in SAY_GREETING.finditer(text)}),
                 sorted(set(declared_properties(text))),
                 sorted({name for m in STARTS.finditer(text) for name in m.groups() if name}))


def script_facts(scripts_dir) -> collections.ChainMap:
    """{script name (lower): Facts} of the converted scripts in `scripts_dir`: a folder, a Layered one (its own
    scripts, then each master's, one map each) or None. The own ones are each read, as inputs of the build."""
    folders = [Path(f).joinpath(*scripts_dir.parts) for f in scripts_dir.folders] if isinstance(
        scripts_dir, Layered) else [Path(scripts_dir)] if scripts_dir else []
    maps = []
    for number, folder in enumerate(folders):
        if not folder.is_dir():
            continue
        with aside([folder] if number else []):
            maps.append(_folder_facts(folder, fresh=not number))
        if number:
            asked(SAID, str(folder), _digest(maps[-1]))
    return collections.ChainMap(*maps)


def _folder_facts(folder: Path, fresh: bool = False) -> dict:
    """{script name (lower): Facts} of `folder`, from its summary (no input of the build), which is brought up to
    date; all read anew when `fresh`."""
    name = hashlib.sha1(f'{RULES}\0{str(folder).lower()}'.encode()).hexdigest()[:12]
    stamps = Stamps(STAGE / f'facts_{name}.json')
    leave_out([stamps.memo])
    if fresh:
        stamps.kept = {}
    out = {path.stem.lower(): Facts(*stamps.value(path, _read)) for path in folder.glob('*.psc')}
    stamps.save()
    return out


def _read(path: Path) -> Facts:
    """The Facts of the script at `path`."""
    return facts(path.read_text(encoding='utf-8', errors='replace'))


def _digest(scripts: dict) -> str:
    """A SHA-1 of `scripts` ({name: Facts}), those without any fact left out."""
    return hashlib.sha1(json.dumps(sorted((n, f) for n, f in scripts.items() if any(f))).encode()).hexdigest()


@functools.cache
def said_now(folder: str) -> str:
    """The answer to SAID about `folder` now; cleared by build_plan.fresh_reads."""
    return _digest(_folder_facts(Path(folder)))
