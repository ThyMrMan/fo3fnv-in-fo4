"""Caprica, an open-source Papyrus compiler, ahead of Fallout 4's own: the scripts it compiles skip the slow one.

Caprica (external/caprica, MIT) compiles FO4 Papyrus in seconds where FO4's
PapyrusCompiler takes about 0.25 s a script. Three differences shape its use:

- Its parser rejects a few header constructs FO4's compiler accepts, so it
  reads a patched copy of the header folders (`safe_headers`, PATCHES). A
  script that needs what a patch changed fails in Caprica and falls back.
- It stops at the first script that fails (serial; its parallel mode
  crashes there) and has no switch to go on. `compile_files` deals the
  scripts into folders run at once, drops each failing script and runs its
  folder again; a script of another folder that stops a run leaves the
  shared copy of the scripts' own folder, and a crash halves the folder. A
  script whose every message is a known source error (`source_error`)
  keeps those as its errors; any other failure (a timeout, a header or
  construct Caprica cannot read) is left to FO4's compiler.
- After an `&&` or `||` it can hand one temp to two live values, so an
  instruction reads the same temp twice (`If a && b` then `If Foo() == 1`
  compares True with True). Each run dumps its assembly; a script showing
  that (`aliased`) loses its .pex and is left to FO4's compiler.

See: docs/fork/fo4_pipeline.md#caprica
"""

import contextlib
import functools
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.build_resources import pool_workers
from core.subprocess_flags import POPEN_FLAGS
from fo4_import.base.file_stamps import Stamps
from fo4_import.base.papyrus import FLAGS_FILE, FO4_HEADERS
from asset_convert import paths as data_paths

CAPRICA = Path(__file__).resolve().parents[2] / 'external' / 'caprica' / 'Caprica.exe'
FLAGS = FO4_HEADERS / 'Base' / FLAGS_FILE
#: Where the patched header copies live, one folder per source folder and content.
HEADER_CACHE = data_paths.FO4_CACHE / 'caprica_headers'
#: The header folders FO4's compiler imports that Caprica reads patched.
HEADER_FOLDERS = (FO4_HEADERS / 'F4SE', FO4_HEADERS / 'Base')
#: (pattern, replacement) of what Caprica's parser rejects in the headers (the module docs' link lists each).
PATCHES = ((re.compile(r'\A\s+'), ''), (re.compile(r'(?m)^(\s*string\s+)parent(\s*)$'), r'\1parentNode\2'),
           (re.compile(r'\bVar (\w+) = None\b', re.I), r'Var \1'))
#: One Caprica error line: the script, its source line, the message.
ERROR = re.compile(r'^([^\\/\s]+)\.psc \((\d+), [\d:]+\): (?:Fatal )?Error: (.+)$', re.M)
#: Caprica messages that are FO4's compiler's errors too and stay in Caprica's words (FO4's has several per kind).
SAME_ERRORS = re.compile(r"Unresolved identifier '\w+'!|No implicit conversion from '[^']+' to '[^']+' exists!"
                         r"|You cannot assign to the const property '\w+'\."
                         r"|The <, <=, >, >=, -, \*, /, and % operators are only valid on integers and floats!")
#: Caprica messages with one FO4 compiler wording: a call to no function, a cast between unrelated types.
NO_FUNCTION, BAD_CAST = (re.compile(r"Unresolved function name '(\w+)'!"),
                         re.compile(r"Cannot convert from '([^']+)' to '([^']+)'!"))
#: Caprica's message for an event the parent scripts do not have, and the event a source line declares.
NEW_EVENT, EVENT_NAME = 'Non-native scripts cannot define new events.', re.compile(r'^\s*Event\s+(\w+)', re.I)
#: Seconds one Caprica run may take: a bound, not an estimate (the whole corpus compiles in about a minute).
TIMEOUT = 1800
#: Threads making a folder's links (_linked).
LINKERS = 8
#: Caprica assembly opcodes whose result is not their first operand: {opcode: index of the result}; None for none.
RESULT_AT = {'CALLMETHOD': 2, 'CALLSTATIC': 2, 'CALLPARENT': 1, 'PROPGET': 2, 'ARRAYFINDELEMENT': 1,
             'ARRAYRFINDELEMENT': 1, 'JUMP': None, 'JUMPT': None, 'JUMPF': None, 'RETURN': None, 'PROPSET': None,
             'ARRAYSETELEMENT': None}
#: A compiler temp in Caprica assembly.
TEMP = re.compile(r'::temp\d+')
#: One Caprica's memory (it reads every import file: 270-313 MB with 31,961).
CAPRICA_BYTES = 512 << 20


def available() -> bool:
    """Whether the bundled Caprica is there."""
    return CAPRICA.is_file()


def _patched(text: str) -> str:
    """A header source with PATCHES applied."""
    for pattern, replacement in PATCHES:
        text = pattern.sub(replacement, text)
    return text


@functools.cache
def build_tag() -> str:
    """SHA-1 of the bundled Caprica.exe, '' when it is missing.
    See: docs/fork/fo4_pipeline.md#caprica-ours
    """
    return hashlib.sha1(CAPRICA.read_bytes()).hexdigest() if CAPRICA.is_file() else ''


def _names(folder: Path) -> dict:
    """{lower-case path relative to `folder`: path} of its .psc files."""
    return {str(p.relative_to(folder)).lower(): p for p in folder.rglob('*.psc')}


def safe_headers(folder: Path, shadowed: frozenset = frozenset()) -> Path:
    """A copy of header folder `folder` with PATCHES applied and without the `shadowed` files (lower-case relative
    paths), made once per content (HEADER_CACHE; each file's hash kept by stamp, file_stamps); older copies of it
    are deleted.
    See: docs/fork/fo4_pipeline.md#caprica-import-order
    """
    files = [p for p in sorted(folder.rglob('*.psc')) if str(p.relative_to(folder)).lower() not in shadowed]
    stamps = Stamps(HEADER_CACHE / f'stamps_{folder.name}.json')
    digest = hashlib.sha1(repr(PATCHES).encode())
    for path in files:
        digest.update(str(path.relative_to(folder)).lower().encode() + b'\0'
                      + stamps.value(path, lambda p: hashlib.sha1(p.read_bytes()).hexdigest()).encode())
    stamps.save()
    copy = HEADER_CACHE / f'{folder.name}_{digest.hexdigest()[:12]}'
    if not (copy / '.done').is_file():
        for old in HEADER_CACHE.glob(f'{folder.name}_*'):
            shutil.rmtree(old, ignore_errors=True)
        for path in files:
            target = copy / path.relative_to(folder)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(_patched(path.read_text(encoding='utf-8', errors='surrogateescape')),
                              encoding='utf-8', errors='surrogateescape', newline='')
        copy.mkdir(parents=True, exist_ok=True)
        (copy / '.done').write_text('', encoding='utf-8')
    return copy


def caprica_imports(imports: str) -> str:
    """Import list `imports`, each HEADER_FOLDERS entry as its safe_headers without the scripts an earlier one has
    (FO4's compiler takes the first; Caprica's choice between two copies is not the list order).
    See: docs/fork/fo4_pipeline.md#caprica-import-order
    """
    known = {str(f.resolve()).lower(): f for f in HEADER_FOLDERS}
    out, seen = [], frozenset()
    for entry in filter(None, imports.split(';')):
        folder = known.get(str(Path(entry).resolve()).lower())
        out.append(str(safe_headers(folder, seen)) if folder else entry)
        seen |= _names(folder).keys() if folder else frozenset()
    return ';'.join(out)


def _run(folder: Path, out_dir: Path, imports: str) -> tuple:
    """One Caprica run over `folder` into `out_dir`, serial (its parallel mode crashes on a failing script):
    (exit code, output), (None, '') when it ran past TIMEOUT."""
    cmd = [str(CAPRICA), '-g', 'fallout4', '-q', '--ignorecwd', '--dump-asm', '-f', str(FLAGS), '-o', str(out_dir),
           '-i', imports, str(folder)]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, cwd=str(out_dir), timeout=TIMEOUT, **POPEN_FLAGS)
    except subprocess.TimeoutExpired:
        return None, ''
    return done.returncode, done.stdout + done.stderr


def aliased(asm: str) -> bool:
    """Whether Caprica assembly `asm` has an instruction reading one temp in two source operands: two live
    values given the same temp, so one overwrote the other.
    See: docs/fork/fo4_pipeline.md#caprica-temp-alias
    """
    for line in asm.splitlines():
        words = line.split(';', 1)[0].split()
        if not words or words[0].startswith('.') or words[0].endswith(':'):
            continue
        operands = words[1:]
        result = RESULT_AT.get(words[0].upper(), 0)
        temps = [w for i, w in enumerate(operands) if i != result and TEMP.fullmatch(w)]
        if len(temps) != len(set(temps)):
            return True
    return False


def _drop_aliased(names: set, out_dir: Path) -> set:
    """Those of `names` whose assembly in `out_dir` is aliased, their .pex deleted; every name's assembly deleted."""
    bad = set()
    for name in names:
        asm = out_dir / f'{name}.pas'
        if asm.is_file() and aliased(asm.read_text(encoding='utf-8', errors='replace')):
            (out_dir / f'{name}.pex').unlink(missing_ok=True)
            bad.add(name)
        asm.unlink(missing_ok=True)
    return bad


def source_error(message: str, line: str) -> 'str | None':
    """Caprica error `message` (at source text `line`) as the script's own error, in FO4's compiler's words
    where it has one wording for it; None when the message is not known to be an error of the source.
    See: docs/fork/fo4_pipeline.md#caprica-errors
    """
    call, cast = NO_FUNCTION.fullmatch(message), BAD_CAST.fullmatch(message)
    if call:
        return f'{call[1]} is not a function or does not exist'
    if cast:
        return f'cannot cast a {cast[1].lower()} to a {cast[2].lower()}, types are incompatible'
    event = EVENT_NAME.match(line) if message == NEW_EVENT else None
    if event:
        return f'new event {event[1].lower()} cannot be defined because the script is not flagged as native'
    return message if SAME_ERRORS.fullmatch(message) else None


def _errors(output: str, folder: Path) -> dict:
    """{lower-case script of `folder`: its source_error messages, None for each that is not one} in a run's output."""
    found = {}
    for name, line, message in ERROR.findall(output):
        path = folder / f'{name}.psc'
        if path.is_file():
            lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
            error = source_error(message.strip(), lines[int(line) - 1] if int(line) <= len(lines) else '')
            if error not in found.setdefault(name.lower(), []):
                found[name.lower()].append(error)
    return found


def _link(path: Path, target: Path) -> None:
    """Hard link `target` to `path`; a copy where the drive has none."""
    try:
        os.link(path, target)
    except OSError:
        shutil.copy2(path, target)


def _linked(folder: Path, copy: Path, paths: list) -> Path:
    """New folder `copy` holding links to `folder`'s scripts `paths`."""
    targets = [copy / path.relative_to(folder) for path in paths]
    for parent in {copy, *(target.parent for target in targets)}:
        parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=LINKERS) as pool:
        list(pool.map(_link, paths, targets))
    return copy


def one_copy(folders: list, root: Path, reached: 'set | None' = None) -> list:
    """Import `folders` with one copy of each script, the first folder's, as Caprica may take any: a folder losing
    scripts is replaced by links in `root` to the others, the first one always (`root`/own, _unshare changes it).
    With `reached` (lower-case script names) only those scripts stay.
    See: docs/fork/fo4_pipeline.md#caprica-import-order
    See: docs/fork/fo4_pipeline.md#caprica-reached
    """
    seen, out = set(), []
    for n, folder in enumerate(map(Path, folders)):
        names = _names(folder)
        kept = [p for name, p in names.items() if name not in seen and (reached is None or p.stem.lower() in reached)]
        if kept or not names or not n:
            whole = n and len(kept) == len(names)
            out.append(str(folder if whole else _linked(folder, root / (f'import{n}' if n else 'own'), kept)))
        seen |= names.keys()
    return out


def _unshare(output: str, shared: Path, dropped: set) -> bool:
    """Rename to .gone each script of `shared` a run's `output` names an error in (another folder's run may have
    done it); whether one not in `dropped` went, added to it.
    See: docs/fork/fo4_pipeline.md#caprica-other-folder"""
    new = {name for name, _, _ in ERROR.findall(output)} - dropped
    for name in new:
        with contextlib.suppress(OSError):
            (shared / f'{name}.psc').replace(shared / f'{name}.gone')
    gone = {name for name in new if (shared / f'{name}.gone').is_file()}
    dropped |= gone
    return bool(gone)


def _split(folder: Path) -> Path:
    """A new sibling of `folder` that the second half of its scripts (by name) moved into."""
    paths = sorted(folder.glob('*.psc'))
    half = Path(tempfile.mkdtemp(prefix=f'{folder.name}_', dir=folder.parent))
    for path in paths[len(paths) // 2:]:
        path.replace(half / path.name)
    return half


def _drain(folder: Path, out_dir: Path, imports: str, shared: Path) -> tuple:
    """Run Caprica over `folder` until it is empty: each run's compiled scripts and the one it stopped at leave
    it. (names compiled, {script: [its errors]} for those whose every message is a source_error, runs made).
    A run stopped in a script of `shared` drops it there (_unshare) and runs again; a crash with no error line
    halves the folder (_split); any other run naming neither ends it. A failed run's .pex are deleted.
    See: docs/fork/fo4_pipeline.md#caprica-other-folder"""
    written, errors, runs, dropped = set(), {}, 0, set()
    while any(folder.glob('*.psc')):
        (code, output), runs = _run(folder, out_dir, imports), runs + 1
        names = {p.stem.lower() for p in folder.glob('*.psc')}
        bad = _drop_aliased(names, out_dir)
        made = {n for n in names if (out_dir / f'{n}.pex').is_file()}
        found = _errors(output, folder)
        if not found and made | bad != names and not _unshare(output, shared, dropped):
            for name in made if code != 0 else ():
                (out_dir / f'{name}.pex').unlink()
            if code in (0, None) or ERROR.search(output) or len(names) < 2:
                written |= made if code == 0 else set()
                break
            half = _split(folder)
            more = _drain(half, out_dir, f'{half};{imports.partition(";")[2]}', shared)
            written, runs = written | more[0], runs + more[2]
            errors.update(more[1])
            continue
        written |= made
        errors.update({name: messages for name, messages in found.items() if None not in messages})
        for name in made | bad | set(found):
            (folder / f'{name}.psc').unlink(missing_ok=True)
    return written, errors, runs


def compile_files(files: list, out_dir: Path, imports: str, workers: int = 1, reached: 'set | None' = None) -> tuple:
    """Compile `files` (.psc paths) into `out_dir` with Caprica against import list `imports` (the scripts' own
    folder first): (lower-case names compiled, {name: [errors]} of those failing on their own source, runs made).
    Up to `workers` folders of them, as memory allows, are drained at once (_drain); a script in neither is left to
    FO4's compiler. With `reached`, only the scripts it names are imported; failures compile again with all.
    See: docs/fork/fo4_pipeline.md#caprica-errors
    See: docs/fork/fo4_pipeline.md#caprica-reached
    """
    root = out_dir / '_caprica'
    shutil.rmtree(root, ignore_errors=True)
    folders = [root / str(n) for n in range(pool_workers(CAPRICA_BYTES, len(files), workers))]
    for folder in folders:
        folder.mkdir(parents=True)
    for i, path in enumerate(files):
        shutil.copy2(path, folders[i % len(folders)] / path.name)
    given = one_copy(caprica_imports(imports).split(';'), root, reached)
    with ThreadPoolExecutor(max_workers=len(folders)) as pool:
        results = list(pool.map(lambda f: _drain(f, out_dir, ';'.join([str(f), *given]), Path(given[0])), folders))
    shutil.rmtree(root, ignore_errors=True)
    done, runs = set().union(*(r[0] for r in results)), sum(r[2] for r in results)
    left = [f for f in files if f.stem.lower() not in done] if reached is not None else []
    if left:
        more, errors, again = compile_files(left, out_dir, imports, workers)
        return done | more, errors, runs + again
    return done, {name: messages for r in results for name, messages in r[1].items()}, runs
