"""Which plugins need a build: each built plugin's record (build_inputs) checked against the code, files and its
masters' builds as they are now.

    py -3.14 -m fo4_import.pipeline.build_plan temp/profile_data/FalloutNV.esm temp/profile_data_dm/DeadMoney.esm
    py -3.14 -m fo4_import.pipeline.build_plan --run <plugins...>      # build what needs it, masters first
    py -3.14 -m fo4_import.pipeline.build_plan <plugins...> --new "<export folder or plugin>" ...    # and new mods
    py -3.14 -m fo4_import.pipeline.build_plan --verify <plugin>       # rebuild a current plugin; same bytes?

A plugin is current, needs a build (with the first changed input), or waits for a master that does. --run also
runs a plugin's faces stage when due (faces_due: never run, stale, or older than a master's) right after its build
and before the plugins reading it, plugins that don't wait for each other side by side (Round), builds none twice,
fails when a build flips a plugin already done (a hidden input), and refuses before anything runs a plugin whose last
build cannot be repeated (refusal). Each plugin is rebuilt by the module its stamp names (pipeline.run, or pipeline.overlay for an asset overlay). The
built plugins beside those named that read one as a master are planned too (with_dependents), unless --only. --new
adds mods that have only an export, each built as the app builds one first (first_build), after its masters.

See: docs/fork/fo4_plugin_layout.md#build-plan
"""

import argparse
import ast
import functools
import hashlib
import importlib.metadata
import json
import os
import shutil
import stat
import sys
from pathlib import Path

from asset_convert.sources import source_registry
from asset_convert.sources.source_registry import REGISTRY_NAME
from core import build_resources
from core.process_job import create_pool_job
from core.subprocess_flags import call_inherited, utf8_output
from fo4_import.base import caprica, papyrus, release, source
from fo4_import.base.build_files import BOOKS
from fo4_import.base.install import file_masters
from fo4_import.base.ledger import MACHINE_DIR, Ledger, ledger_path
from fo4_import.base.master_ledgers import MasterLedgers, read_numbering
from fo4_import.base.master_overrides import read_built
from fo4_import.pipeline import (build_args, creation_kit, eta, eta_inputs, master_files, mod_dirs, player_body,
                                  replay_manifest)
from fo4_import.pipeline.build_inputs import decides, inputs_path, listing, stamp
from fo4_import.pipeline.build_steps import STAMP_SUFFIX, finished_stages, stamp_flag, stamp_path
from fo4_import.pipeline.code_identity import changed, identity, rebase
from fo4_import.pipeline.code_tag import ROOT
from fo4_import.pipeline.export_record import outdated
from fo4_import.pipeline.first_build import first_builds
from fo4_import.pipeline.ran_code import ARCHIVES, MESHES, SCRIPTS
from fo4_import.pipeline.side_by_side import Job, Slots
from fo4_import.pipeline.stage_timer import clocked
from fo4_import.spike import facegen, script_facts
from record_convert.base.plugin_reader import walk

CURRENT, BUILD, AFTER = 'current', 'build', 'after'
#: plan()'s verdicts of a first build (--new): it builds, or cannot.
NEW, LEFT = 'new', 'left out'
#: run()'s own exit codes (its docstring): rebuilt plugin still BUILD, one flipped later, scratch master.
STILL_BUILD, LEAKED, SCRATCH_MASTER = 3, 4, 5
#: run()'s exit code for a plugin whose last build cannot be repeated here (unrepeatable).
UNREPEATABLE = 7
#: Folders holding scratch builds: a plugin outside them must not read a master inside them.
SCRATCH = (ROOT / 'temp',)
#: The build modules a stamp's command can name, each replayed with its own retarget (build_command).
RUN, OVERLAY = 'fo4_import.pipeline.run', 'fo4_import.pipeline.overlay'
#: The parts replay (part_replay) and its exit code for a plugin that needs a whole build after all.
REPLAY, NEEDS_BUILD = 'fo4_import.pipeline.part_replay', 6
#: The build parts a replay can run again without the records part.
REPLAYABLE = frozenset({MESHES, ARCHIVES, SCRIPTS})
#: run's and overlay's flags that take one path.
PATH_FLAGS = frozenset({'--export', '--out', '--data', '--scripts', '--mod-sources', '--replacements',
                        '--export-root'})
#: The PATH_FLAGS a build reads, which must exist for it to run again.
READ_FLAGS = PATH_FLAGS - {'--out', '--data', '--scripts'}
#: Flags that take several paths (overlay's --built and --mods, run's --plugin-dirs).
MULTI_PATH_FLAGS = frozenset({'--built', '--mods', '--plugin-dirs'})
#: Flags whose one value is text that may hold spaces (overlay's --name).
TEXT_FLAGS = frozenset({'--name'})
#: The file suffixes of a plugin.
PLUGIN_FILES = ('.esm', '.esp', '.esl')
#: What a build holds when none finished yet: a game's, one with masters and cells, one with masters and no cell.
UNKNOWN_BUILD, UNKNOWN_ADDON, UNKNOWN_BARE = 9 << 30, 5 << 30, 5 << 29
#: The most a build's workers are counted for, and what a faces stage holds when none finished yet.
WORKERS_LEAST, FACES_BYTES = 2 << 30, 3 << 30
#: Master walks (about 50 MB each) kept during a plan: more than a plugin's masters.
WALKS = 12


def record(plugin: Path) -> 'dict | None':
    """`plugin`'s inputs record; None without one, or when its stamp is not a finished build."""
    path, stamp_file = inputs_path(plugin), stamp_path(plugin)
    if not path.is_file() or not stamp_file.is_file() or not plugin.is_file() or json.loads(
            stamp_file.read_text(encoding='utf-8')).get('status') != 'finished':
        return None
    return _inputs(path, path.stat().st_mtime_ns)


@functools.lru_cache(maxsize=1)
def _inputs(path: Path, _mtime: int) -> dict:
    """The inputs record at `path` (here()), the last one read kept.
    See: docs/fork/fo4_plugin_layout.md#lean-plan
    """
    return here(json.loads(path.read_text(encoding='utf-8')))


def moved(path: str, old: str) -> str:
    """`path` in app folder `old` as the same path in this one; others as they are."""
    inside = os.path.normcase(path).startswith(os.path.normcase(old) + os.sep)
    return str(ROOT) + path[len(old):] if inside else path


def made_in(rec: dict) -> 'str | None':
    """Inputs record `rec`'s app folder: its root, else its fo4_import's folder."""
    tail = os.sep + 'fo4_import'
    return rec.get('root') or next((d[:-len(tail)] for d in rec['dirs'] if d.endswith(tail)), None)


def here(rec: dict) -> dict:
    """Inputs record `rec` with its paths in the app folder that made it (made_in) moved into this one.
    See: docs/fork/fo4_plugin_layout.md#moved-app-folder
    """
    old = made_in(rec)
    if not old or os.path.normcase(old) == os.path.normcase(str(ROOT)):
        return rec
    keyed = {k: {moved(p, old): v for p, v in rec.get(k, {}).items()} for k in ('files', 'dirs', 'programs', 'natives')}
    return {**rec, **keyed, 'root': str(ROOT), 'argv': [moved(a, old) for a in rec['argv']]}


def same_file(path: str, kept: list) -> bool:
    """Whether file `path` still matches its kept [size, mtime_ns, SHA-1 or None]: the same size, and the same
    mtime or (hashed only then) the same bytes."""
    now = file_stat(path)
    if now is None or now.st_size != kept[0] or not stat.S_ISREG(now.st_mode):
        return False
    return now.st_mtime_ns == kept[1] or (kept[2] is not None and (stamp(Path(path)) or [None] * 3)[2] == kept[2])


@functools.cache
def file_stat(path: str) -> 'os.stat_result | None':
    """os.stat of `path` (None when absent), taken once per plan() (which clears it)."""
    try:
        return os.stat(path)
    except OSError:
        return None


def _no_input(path: str) -> bool:
    """Whether a listed file decides nothing: source registry, ledger copy.
    See: docs/fork/fo4_pipeline.md#machine-ledger-shared
    """
    return Path(path).name == REGISTRY_NAME or os.path.dirname(path) == os.path.normcase(MACHINE_DIR)


def _files(rec: dict) -> 'str | None':
    """The first input file, folder, program or native extension no longer as the build saw it; one _no_input names
    and a program that decides nothing (older records list it) never are.
    See: docs/fork/fo4_mod_builds.md#mo2-answers
    """
    for path, kept in rec['files'].items():
        if not _no_input(path) and not same_file(path, kept):
            return f'file {path}'
    for path, kept in rec['dirs'].items():
        if listing(Path(path)) != kept:
            return f'folder {path}'
    for path, kept in {**{p: s for p, s in rec['programs'].items() if decides(p)}, **rec.get('natives', {})}.items():
        found = path if Path(path).is_absolute() else shutil.which(path)
        if kept is None or found is None or not same_file(found, kept):
            return f'program {path}'
    return None


def _asked(rec: dict) -> 'str | None':
    """The first question the build asked about its mods (build_inputs.asked) that now has another answer."""
    for kind, arg, answer in rec.get('asked', []):
        asks = {mod_dirs.FOUND: mod_dirs.ask, player_body.ASKED: player_body.ask, source.ASKED: source.ask,
                script_facts.SAID: script_facts.said_now}
        if (asks[kind](arg) if kind in asks else creation_kit.ask(kind, arg)) != answer:
            return f'{kind} {arg}'.rstrip()
    return None


def _environment(rec: dict) -> 'str | None':
    """The Python or third-party package that changed since the build, if one."""
    env = rec['environment']
    if env['python'] != sys.version:
        return 'Python'
    for dist, version in env['packages'].items():
        try:
            if importlib.metadata.version(dist) != version:
                return f'package {dist}'
        except importlib.metadata.PackageNotFoundError:
            return f'package {dist}'
    return None


@functools.lru_cache(maxsize=WALKS)
def built_walk(path: str, masters: tuple, sigs: frozenset) -> dict:
    """{FormID: (signature, body SHA-1 for `sigs`)} of `path` read for `masters`, one object per signature.
    See: docs/fork/fo4_plugin_layout.md#plan-memos
    """
    bare = functools.cache(lambda sig: (sig.decode('latin-1'), None))
    return {rec.form_id: (bare(rec.sig)[0], hashlib.sha1(rec.body).hexdigest()) if rec.sig in sigs else bare(rec.sig)
            for rec, _ in walk(read_built(path, list(masters)), bodies=sigs)}


def _records(paths: list, wanted: dict, masters: list) -> dict:
    """{FormID: [signature, SHA-1 of the body]} of `wanted` ({FormID: signature}) in plugins `paths`, the last
    one holding each, numbered as a build mastering `masters` reads them (as master_overrides.master_records)."""
    out, sigs = {}, _sigs(wanted)
    for path in paths:
        found = built_walk(str(path), tuple(masters), sigs)
        out.update({fid: list(found[fid]) for fid, sig in wanted.items() if found.get(fid, ('',))[0] == sig})
    return out


def _sigs(wanted: dict) -> frozenset:
    """The signatures (bytes) of `wanted` ({FormID: signature})."""
    return frozenset(s.encode('latin-1') for s in wanted.values())


@functools.lru_cache(maxsize=1)
def held(paths: tuple, masters: tuple, sigs: frozenset) -> frozenset:
    """Every FormID in plugins `paths` read for `masters` (built_walk)."""
    return frozenset(fid for path in paths for fid in built_walk(path, masters, sigs))


@functools.cache
def read_ledger(path: str) -> Ledger:
    """The ledger at `path`, read once per plan()."""
    return Ledger(Path(path))


def _ledgers(log: dict, held: frozenset) -> 'str | None':
    """The first master ledger lookup that now answers differently."""
    ledgers = {int(k.split(':')[1]): read_ledger(v[0]) for k, v in log['paths'].items() if k.startswith('ledger:')}
    asks = MasterLedgers(ledgers, *read_numbering(log.get('numbering', {})), held)
    for site, key, answer in log['ledgers']:
        if asks.find(site, ast.literal_eval(key)) != answer:
            return f'master ledger {site} {key}'
    return None


def _masters(log: dict, plugin: Path, scripts: bool = True) -> 'str | None':
    """The first master question that now has another answer (build_inputs.MasterLog), master FormIDs read in
    the numbering of `plugin`'s own masters; the master scripts compiled against only with `scripts`."""
    plugins = log['paths'].get('plugin', [])
    for path, masters in log['headers'].items():
        if not Path(path).is_file() or file_masters(Path(path)) != masters:
            return f'master header {path}'
    own = file_masters(plugin) if plugins else []
    wanted = {int(fid, 16): sig for fid, (sig, _) in log['records'].items()}
    asked = plugins and (log['held'] or log['ledgers'])
    found = held(tuple(map(str, plugins)), tuple(own), _sigs(wanted)) if asked else frozenset()
    moved = next((fid for fid, answer in log['held'].items() if (int(fid, 16) in found) != answer), None)
    if moved:
        return f'master holds {moved}'
    now = _records(plugins, wanted, own) if wanted else {}
    moved = next((fid for fid, kept in log['records'].items() if now.get(int(fid, 16), [kept[0], None]) != kept), None)
    if moved:
        index = int(moved, 16) >> 24
        master = own[index] if index < len(own) else 'a master'
        return f'master record {moved}: {master} changed its {log["records"][moved][0]}, which this overrides or read'
    return _ledgers(log, found) or _staged(log) or master_files.moved(log) or (_scripts(log) if scripts else None)


def _staged(log: dict) -> 'str | None':
    """The first texture whose masters' packed signatures differ now."""
    manifests = [json.loads(Path(p).read_text(encoding='utf-8')) if Path(p).is_file() else {}
                 for p in log['paths'].get('manifest', [])]
    for key, kept in log['staged'].items():
        if [(m.get(key) or [None] * 3)[2] for m in manifests] != kept:
            return f'master texture {key}'
    return None


def _scripts(log: dict) -> 'str | None':
    """The first master script compiled against that changed."""
    for path, digest in log['scripts'].items():
        now = Path(path)
        if not now.is_file() or hashlib.sha1(now.read_bytes()).hexdigest() != digest:
            return f'master script {path}'
    return None


def check(plugin: Path) -> tuple:
    """verdict() of `plugin` with the disk read afresh, nothing of it kept (fresh_reads)."""
    fresh_reads()
    try:
        return verdict(plugin)
    finally:
        fresh_reads()


def fresh_reads() -> None:
    """Forget what was read so far (each file is read once until the next call): before a plan, to see the disk as it
    is, and after it, since the planner waits beside the builds it starts.
    See: docs/fork/fo4_plugin_layout.md#plan-memos
    See: docs/fork/fo4_plugin_layout.md#lean-plan
    """
    for memo in (file_stat, built_walk, held, read_ledger, script_facts.said_now, _inputs):
        memo.cache_clear()
    master_files.forget()


def built_release(plugin: Path) -> str:
    """The release that last built `plugin` (its build stamp's): release.DEV for a checkout's build that recorded
    only its commit, '' when neither is recorded."""
    try:
        kept = json.loads(stamp_path(plugin).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ''
    return kept.get('release') or (release.DEV if kept.get('commit') else '')


def verdict(plugin: Path) -> tuple:
    """(CURRENT or BUILD, the first changed input or '') of built `plugin`, its masters taken as they are now. The
    record alone decides: never the release or date it was built by.
    See: docs/fork/fo4_plugin_layout.md#one-truth
    """
    rec = record(plugin)
    if rec is None:
        return BUILD, 'no finished build with an inputs record'
    key = changed(rec['code'])
    if key:
        parts = stale_parts(rec)
        return BUILD, f'code {key} (parts: {", ".join(sorted(parts)) if parts else "unknown"})'
    reason = _environment(rec) or _files(rec) or _asked(rec) or _masters(rec['masters'], plugin)
    return (BUILD, reason) if reason else (CURRENT, '')


def stale_parts(rec: dict) -> 'frozenset | None':
    """The build parts every changed code key of inputs record `rec` ran in; None when one ran in none (a record
    from before parts were kept).
    See: docs/fork/fo4_plugin_layout.md#build-parts
    """
    parts = {part: set(keys) for part, keys in rec.get('code_parts', {}).items()}
    found = [{p for p, ran in parts.items() if key in ran} for key, value in rec['code'].items()
             if value is None or identity(key) != value]
    return None if not found or not all(found) else frozenset().union(*found)


def masters_of(plugin: Path) -> list:
    """The built master plugins `plugin`'s last build read (none without a record)."""
    return list(_masters_read(plugin) or ())


def _masters_read(plugin: Path) -> 'tuple | None':
    """masters_of(); None without a record."""
    files = inputs_path(plugin), stamp_path(plugin)
    return _masters_kept(plugin, *(f.stat().st_mtime_ns for f in files)) if all(f.is_file() for f in files) else None


@functools.lru_cache(maxsize=256)
def _masters_kept(plugin: Path, _mtime: int, _stamped: int) -> 'tuple | None':
    """_masters_read(), its record read once per file mtimes."""
    rec = record(plugin)
    return None if rec is None else tuple(map(Path, rec['masters']['paths'].get('plugin', [])))


def reads(plugin: Path, plugins: list, new: dict) -> list:
    """The masters of `plugin` its next build reads: its first build's (`new`, {plugin: FirstBuild}), else its last
    one's (masters_of), or without a record those of `plugins` its header names."""
    if plugin in new:
        return list(new[plugin].masters)
    if _masters_read(plugin) is not None or not plugin.is_file() or not plugin.stat().st_size:
        return masters_of(plugin)
    names = {m.lower() for m in file_masters(plugin)}
    return [p for p in map(Path, plugins) if p.name.lower() in names]


def ordered(plugins: list, new: dict) -> list:
    """`plugins` with every one after the masters among them it reads (reads)."""
    left, out = [Path(p) for p in plugins], []
    while left:
        names = {p.resolve() for p in left}
        ready = [p for p in left if not names & {m.resolve() for m in reads(p, plugins, new)}] or left[:1]
        out += ready
        left = [p for p in left if p not in ready]
    return out


def plan(plugins: list, new: 'dict | None' = None) -> list:
    """[(plugin, verdict, reason)] for `plugins`, masters first; a plugin whose master needs a build waits (AFTER); one
    of `new` ({plugin: FirstBuild}) is NEW, or LEFT when it cannot be built. Code is read as it is now on disk, each
    call afresh.
    See: docs/fork/fo4_plugin_layout.md#build-plan
    """
    rebase()
    fresh_reads()
    out, building, left, new = [], set(), set(), new or {}
    try:
        for plugin in ordered(plugins, new):
            masters = reads(plugin, plugins, new)
            waiting = [m for m in masters if m.resolve() in building]
            if plugin in new:
                found = _first(plugin, new[plugin].problem, waiting, [m for m in masters if m.resolve() in left])
            else:
                found = (AFTER, f'{waiting[0].name} builds first; then checked again, its overrides of it included'
                         ) if waiting else verdict(plugin)
            if found[0] != CURRENT:
                (left if found[0] == LEFT else building).add(plugin.resolve())
            out.append((plugin, *found))
    finally:
        fresh_reads()
    return out


def _first(plugin: Path, problem: str, waiting: list, left: list) -> tuple:
    """plan()'s (verdict, reason) of first build `plugin`: its `problem`, its masters `left` out, or those `waiting`."""
    if problem or left:
        return LEFT, problem or f'its master {left[0].name} is left out'
    after = f', after {", ".join(m.name for m in waiting)}' if waiting else ''
    return NEW, f'first build, into {plugin.parent.name}{after}'


def lines(rows: list) -> list:
    """plan()'s `rows` as printed."""
    return [f'{plugin.name}: {found}{f" ({reason})" if reason else ""}' for plugin, found, reason in rows]


def old_exports(plugins: list, new: dict, root: 'str | None' = None) -> list:
    """A line for each of `plugins` whose export (that of its first build in `new`, else its last build's, in export
    folder `root` when given) was made from something changed since.
    See: docs/reference/pipeline.md#export-record
    """
    out = []
    for plugin in plugins:
        folder = str(new[plugin].export) if plugin in new else next(iter(stamp_flag(plugin, '--export')), '')
        why = outdated(ROOT / (in_root(root, folder) if root else folder)) if folder else ''
        if why:
            out.append(f'{plugin.name}: its export is out of date ({why} changed since); export it before its next build')
    return out


def unbuilt(plugin: Path) -> bool:
    """Whether path `plugin` has neither a file nor a build stamp.
    See: docs/fork/fo4_plugin_layout.md#wrong-path
    """
    return not plugin.is_file() and not (plugin.parent / BOOKS / (plugin.name + STAMP_SUFFIX)).is_file()


def _exists(path: str) -> bool:
    """Whether `path` (relative to the repo, or absolute) names a file or folder."""
    return (Path(path) if Path(path).is_absolute() else ROOT / path).exists()


def _longest(words: list, i: int, stop: int) -> int:
    """End of the longest words[i:end<=stop] naming a path, else i + 1."""
    return next((e for e in range(stop, i, -1) if _exists(' '.join(words[i:e]))), i + 1)


def stamp_argv(command: str) -> list:
    """The arguments of a stamp's space-joined `command`, values that held spaces rejoined: a PATH_FLAGS value is
    the longest run of words before the next flag naming an existing path (else one word), a MULTI_PATH_FLAGS
    value that again until the next flag, a TEXT_FLAGS value every word up to it.
    See: docs/fork/fo4_plugin_layout.md#replay
    """
    words, out, i = command.split()[1:], [], 0
    while i < len(words):
        flag = words[i]
        out.append(flag)
        i += 1
        stop = next((j for j in range(i, len(words)) if words[j].startswith('--')), len(words))
        if flag in TEXT_FLAGS and i < stop:
            out.append(' '.join(words[i:stop]))
            i = stop
        elif flag in PATH_FLAGS and i < len(words):
            end = _longest(words, i, stop)
            out.append(' '.join(words[i:end]))
            i = end
        elif flag in MULTI_PATH_FLAGS:
            out += _paths(words[i:stop])
            i = stop
    return out


def stamp_options(plugin: Path) -> dict:
    """{flag: [values]} of the command `plugin`'s build stamp records (stamp_argv); {} without a stamp."""
    path = stamp_path(plugin)
    out, flag = {}, None
    command = json.loads(path.read_text(encoding='utf-8')).get('command', '') if path.is_file() else ''
    for word in stamp_argv(command):
        if word.startswith('--'):
            flag = word
            out.setdefault(flag, [])
        elif flag:
            out[flag].append(word)
    return out


def _paths(words: list) -> list:
    """`words` split into the longest runs naming existing paths (_longest)."""
    out, i = [], 0
    while i < len(words):
        end = _longest(words, i, len(words))
        out.append(' '.join(words[i:end]))
        i = end
    return out


def retarget(argv: list, plugin: Path, dirs: list) -> list:
    """`argv` building `plugin` in its own folder: --out `plugin`, --data its folder, --plugin-dirs `dirs` (a
    command recorded for a scratch build would otherwise write the scratch copy again, against scratch masters)."""
    rest, i = [], 0
    while i < len(argv):
        word = argv[i]
        i += 1
        if word in ('--out', '--data'):
            i += 1
        elif word == '--plugin-dirs':
            while i < len(argv) and not argv[i].startswith('--'):
                i += 1
        else:
            rest.append(word)
    return ['--out', str(plugin), '--data', str(plugin.parent), *(['--plugin-dirs', *map(str, dirs)] if dirs else []),
            *rest]


def retarget_overlay(argv: list, plugin: Path, masters: list) -> list:
    """Overlay `argv` writing `plugin` in its own folder (--out, --name its stem) over built `masters` (--built;
    the recorded ones kept when `masters` is empty)."""
    rest, i = [], 0
    while i < len(argv):
        word = argv[i]
        i += 1
        if word in ('--out', '--name'):
            i += 1
        elif word == '--built' and masters:
            while i < len(argv) and not argv[i].startswith('--'):
                i += 1
        else:
            rest.append(word)
    return ['--out', str(plugin.parent), '--name', plugin.stem, *(['--built', *map(str, masters)] if masters else []),
            *rest]


def header_masters(plugin: Path, dirs: list) -> list:
    """`plugin`'s masters, each in the first of `dirs`; [] if any is missing."""
    found = [next((Path(d) / name for d in dirs if (Path(d) / name).is_file()), None) for name in file_masters(plugin)]
    return found if found and None not in found else []


def build_module(plugin: Path) -> str:
    """The module that built `plugin`: its stamp command's first word, else RUN."""
    kept = json.loads(stamp_path(plugin).read_text(encoding='utf-8')) if stamp_path(plugin).is_file() else {}
    return (kept.get('command') or RUN).split()[0]


def folders_read(plugin: Path, masters: list, dirs: list) -> list:
    """The folders of `masters` none of `dirs` holds; no gone or scratch master.
    See: docs/fork/fo4_plugin_layout.md#plan-dependents
    """
    real = [m for m in map(Path, masters) if m.is_file() and (_scratch(plugin) or not _scratch(m))]
    return list(dict.fromkeys(m.parent for m in real if not any((Path(d) / m.name).is_file() for d in dirs)))


def build_argv(plugin: Path, dirs: list) -> list:
    """`plugin`'s last build arguments (its inputs record, else its stamp), retargeted to its own folder and to the
    masters in `dirs`, then in folders_read, as its build module (build_module) takes them.
    See: docs/fork/fo4_plugin_layout.md#replay
    """
    path, read = inputs_path(plugin), []
    if path.is_file():
        kept = _inputs(path, path.stat().st_mtime_ns)
        argv, read = kept['argv'], kept['masters']['paths'].get('plugin', [])
    else:
        kept = json.loads(stamp_path(plugin).read_text(encoding='utf-8'))
        argv = kept.get('argv') or stamp_argv(kept['command'])
    if build_module(plugin) == OVERLAY:
        return retarget_overlay(argv, plugin, header_masters(plugin, dirs))
    return retarget(argv, plugin, [*dirs, *folders_read(plugin, read, dirs)])


def in_root(root: Path, value: str) -> str:
    """Recorded folder `value` in `root`: root/<its name>, else the registry's record folder of that name."""
    name = Path(value).name
    plain = Path(root) / name
    if plain.is_dir() or not source_registry.get(root, name):
        return str(plain)
    return str(source_registry.record_dir(root, name))


def rooted(argv: list, roots: dict) -> list:
    """`argv` with the value of each flag in `roots` ({flag: folder}) moved into that folder (in_root).
    See: docs/fork/fo4_gui.md#rebuild-folders
    """
    out = list(argv)
    for i, word in enumerate(argv[:-1]):
        if roots.get(word):
            out[i + 1] = in_root(roots[word], argv[i + 1])
    return out


def master_dirs(plugin: Path, plugins: list) -> list:
    """The folders of the `plugins` that `plugin`'s header names as masters."""
    names = {m.lower() for m in file_masters(plugin)}
    return sorted({Path(p).parent for p in plugins if Path(p).name.lower() in names})


def replay_parts(plugin: Path) -> 'frozenset | None':
    """The parts to replay of `plugin` (built by pipeline.run) when its only changes are code that ran in
    REPLAYABLE parts alone and the master scripts it compiled against (the scripts part); the meshes and scripts
    parts only with a replay manifest holding them. None when it needs a whole build or nothing.
    See: docs/fork/fo4_plugin_layout.md#build-parts
    See: docs/fork/fo4_plugin_layout.md#scripts-replay
    """
    rec = record(plugin)
    if rec is None or build_module(plugin) != RUN:
        return None
    parts = stale_parts(rec) if changed(rec['code']) else frozenset()
    if parts is None or not parts <= REPLAYABLE:
        return None
    if _environment(rec) or _files(rec) or _asked(rec) or _masters(rec['masters'], plugin, scripts=False):
        return None
    parts |= {SCRIPTS} if _scripts(rec['masters']) else set()
    manifest = replay_manifest.read(plugin) if parts & {MESHES, SCRIPTS} else {}
    if not parts or manifest is None or (SCRIPTS in parts and not manifest.get('scripts')):
        return None
    return frozenset(parts)


def rebuild_commands(plugin: Path, dirs: list = (), roots: dict = None) -> list:
    """The commands building `plugin` again in its own folder: the module that built it, masters from `dirs`, its
    folders moved into `roots` (rooted); before it, when only some parts changed (replay_parts) and `roots` moved
    nothing, the replay of those, which says NEEDS_BUILD when the whole build must run after all."""
    recorded = build_argv(plugin, dirs)
    argv = rooted(recorded, roots or {})
    whole = [sys.executable, '-m', build_module(plugin), *argv]
    if argv == recorded and replay_parts(plugin):
        return [[sys.executable, '-m', REPLAY, str(plugin)], whole]
    return [whole]


def _scratch(path: Path) -> bool:
    """Whether `path` lies in a SCRATCH folder."""
    path = Path(path).resolve()
    return any(path.is_relative_to(root.resolve()) for root in SCRATCH)


def scratch_masters(plugins: list) -> list:
    """'<plugin>: master <path>' for each of `plugins` outside SCRATCH whose last build read a master inside it, or
    whose next build would (master_dirs over `plugins`).
    See: docs/fork/fo4_plugin_layout.md#plan-guards
    """
    out = []
    for plugin in map(Path, plugins):
        if _scratch(plugin):
            continue
        names = {m.lower() for m in file_masters(plugin)} if plugin.is_file() else set()
        nxt = [Path(p) for p in plugins if Path(p).name.lower() in names]
        out += [f'{plugin.name}: master {m}' for m in dict.fromkeys([*masters_of(plugin), *nxt]) if _scratch(m)]
    return out


def dependents(plugin: Path, plugins: list) -> set:
    """`plugin` and every one of `plugins` reading it as a master, directly or through another (resolved paths)."""
    out, grew = {Path(plugin).resolve()}, True
    reads = {Path(p).resolve(): {m.resolve() for m in masters_of(Path(p))} for p in plugins}
    while grew:
        more = {p for p, masters in reads.items() if p not in out and masters & out}
        out |= more
        grew = bool(more)
    return out


def beside(plugins: list) -> list:
    """The built plugins (with a record) in the folders beside each of `plugins`' folders, theirs included."""
    parents = {Path(p).parent.parent for p in plugins}
    folders = sorted({d for parent in parents if parent.is_dir() for d in parent.iterdir() if d.is_dir()})
    return [p for d in folders for p in sorted(d.iterdir()) if p.suffix.lower() in PLUGIN_FILES
            and record(p) is not None]


def with_dependents(plugins: list) -> list:
    """`plugins`, then every built plugin beside them (beside) that reads one as a master, directly or through
    another; an asset overlay with a replacer folder gone (packs_gone) is left out, saying so.
    See: docs/fork/fo4_plugin_layout.md#plan-dependents
    """
    given = [Path(p) for p in plugins]
    found = {p.resolve(): p for p in [*beside(given), *given]}
    deps = set().union(*(dependents(p, list(found.values())) for p in given))
    others = [p for key, p in found.items() if key in deps - {g.resolve() for g in given}]
    gone = {p: packs_gone(p) for p in others}
    for plugin, folders in gone.items():
        if folders:
            print(f'{plugin.name}: left as it is, its texture pack {folders[0]} is gone', flush=True)
    return [*given, *(p for p in others if not gone[p])]


def packs_gone(plugin: Path) -> list:
    """The replacer folders of asset overlay `plugin` that are gone."""
    kept = stamp_flag(plugin, '--mods') if build_module(plugin) == OVERLAY else []
    return [folder for folder in kept if not Path(folder).is_dir()]


def faces_due(plugin: Path, plugins: list, roots: dict = None) -> 'tuple | None':
    """(why, the faces stage's arguments, its folder) when `plugin`'s faces must run: stale (facegen.faces_stale),
    run before a master's among `plugins` (only its overrides step: it takes their patched faces), or never run
    on a built plugin with fitted NPCs (arguments from its build stamp's export); None otherwise. The export is
    moved into `roots` (rooted).
    See: docs/fork/fo4_facegen_plan.md#addon-faces
    """
    kept = facegen.faces_stamp(plugin)
    if kept is None:
        export = stamp_options(plugin).get('--export')
        if not export or facegen.base_build(plugin) is None or not facegen.fitted(plugin):
            return None
        argv = rooted(['--export', export[0], '--data', str(plugin.parent), plugin.name], roots or {})
        return 'its faces never ran', argv, ROOT
    names = {m.lower() for m in file_masters(plugin)}
    later = [m.name for m in map(Path, plugins) if m.name.lower() in names
             and ((facegen.faces_stamp(m) or {}).get('ended') or '') > (kept.get('ended') or '')]
    old = kept.get('cwd') or str(ROOT)
    argv = rooted(in_folder([moved(a, old) for a in kept['argv']], plugin), roots or {})
    stale = facegen.faces_stale(plugin)
    if stale or not later:
        return (stale, argv, ROOT) if stale else None
    return f'its master {later[0]}\'s faces ran after its own', [facegen.OVERRIDES_ONLY, *argv], ROOT


def in_folder(argv: list, plugin: Path) -> list:
    """Faces stage arguments `argv` with `--data` set to `plugin`'s own folder."""
    if '--data' not in argv:
        return ['--data', str(plugin.parent), *argv]
    at = argv.index('--data') + 1
    return argv[:at] + [str(plugin.parent)] + argv[at + 1:]


def unrepeatable(plugin: Path, roots: dict = None) -> str:
    """Why `plugin`'s last build cannot be run again here, its folders in `roots` (rooted): built by another module,
    no recorded command, an option today's build does not take, or a folder or file it names gone; '' when it can.
    See: docs/fork/fo4_plugin_layout.md#one-truth
    """
    if not inputs_path(plugin).is_file() and not stamp_path(plugin).is_file():
        return 'nothing records how it was built'
    if build_module(plugin) not in (RUN, OVERLAY):
        return f'it was built by {build_module(plugin)}, which build_plan cannot replay'
    argv = rooted(build_argv(plugin, []), roots or {})
    refused = build_args.refused(argv) if build_module(plugin) == RUN else ''
    gone = [f'{flag} {value}' for flag, value in zip(argv, argv[1:]) if flag in READ_FLAGS and not _exists(value)]
    return refused or (f'its {gone[0]} is gone' if gone else '')


def refusal(plugins: list, roots: dict = None) -> 'tuple | None':
    """(exit code, why) when run() must not start on `plugins`: a master from a scratch copy (SCRATCH_MASTER), or
    one whose last build cannot be repeated (UNREPEATABLE); None when it may."""
    scratch = scratch_masters(plugins)
    if scratch:
        return SCRATCH_MASTER, ('masters from scratch copies under temp/ (build those plugins against the real '
                                'masters):\n  ' + '\n  '.join(scratch))
    stuck = [f'{Path(p).name}: {why}' for p in plugins if (why := unrepeatable(Path(p), roots))]
    if stuck:
        return UNREPEATABLE, 'convert in full (the Build stage), its last build cannot be repeated:\n  ' \
            + '\n  '.join(stuck)
    return None


def run(plugins: list, roots: dict = None, side: int = 0, new: 'dict | None' = None) -> int:
    """Bring every plugin of `plugins` up to date once, from the folders in `roots` (rooted), up to `side` side by
    side (0: as many as the machine holds), those of `new` by their first build: Round. The first failure's exit code,
    refusal()'s before anything runs, STILL_BUILD when one still needs a build after its own, LEAKED when a later build
    made one need it again, else 0.
    See: docs/fork/fo4_plugin_layout.md#plan-guards
    """
    new = new or {}
    refused = refusal([p for p in plugins if p not in new], roots)
    if refused:
        print(refused[1], flush=True)
        return refused[0]
    work = Round(plugins, roots, Slots(side), new)
    code, built = work.run(), work.built
    if code:
        return code
    if not built:
        print('nothing to rebuild: every plugin is up to date', flush=True)
        return 0
    flipped = [f'{p.name} ({why})' for p, verdict, why in plan(plugins) if verdict == BUILD]
    if flipped:
        print(f'needs a build again after this run built {", ".join(built)}: {"; ".join(flipped)}. A later build, or '
              'an edit made meanwhile, changed what it reads; nothing was built twice', flush=True)
        return LEAKED
    print('every plugin is up to date now', flush=True)
    return 0


def most_held(stages: dict) -> int:
    """The most bytes one of `stages` held, its workers up to WORKERS_LEAST."""
    held = max((s.get('peak_main_gb', 0) + min(s.get('peak_workers_gb', 0), WORKERS_LEAST / build_resources.GB)
                for s in stages.values()), default=0)
    return int(held * build_resources.GB)


def cost(plugin: Path) -> tuple:
    """(seconds, most_held) of `plugin`'s last finished build, else first_cost of the export its stamp names."""
    stages = finished_stages(stamp_path(plugin))
    held = most_held(stages)
    if held:
        return sum(s.get('seconds', 0) for s in stages.values()), held
    return first_cost(Path(next(iter(stamp_flag(plugin, '--export')), '')))


def first_cost(export: Path) -> tuple:
    """(seconds, bytes) the first whole build of the plugin exported in `export` should take: the time estimate, and
    the UNKNOWN_ figure of its kind; (0, UNKNOWN_BUILD) without that export.
    See: docs/fork/fo4_build_resources.md#first-build-memory
    """
    if not (export / '_HEADER.txt').is_file():
        return 0, UNKNOWN_BUILD
    model = eta.load()
    seconds = sum(eta.predict(model, eta.target_features(export, model)[0], True).values())
    if not eta_inputs.has_masters(export):
        return seconds, UNKNOWN_BUILD
    return seconds, UNKNOWN_ADDON if (export / 'CELL.txt').is_file() else UNKNOWN_BARE


class Round:
    """`plugins` brought up to date, those that don't wait for each other side by side in `slots`. A plugin is
    judged once every master of it among them is done, its faces included; one that fails stops only the plugins
    reading it. Of those ready, the one with the most work behind it starts first.
    See: docs/fork/fo4_plugin_layout.md#side-by-side
    """

    def __init__(self, plugins: list, roots: 'dict | None', slots: Slots, new: dict):
        """Everything still to judge; `new`: {plugin: its FirstBuild}, one with a problem failed from the start."""
        self.plugins, self.roots, self.slots, self.new = plugins, roots, slots, new
        self.todo = ordered(plugins, new)
        #: {plugin: those before it in the order it reads}, {plugin: cost()}, {plugin: seconds of it and all behind it}.
        self.masters, self.costs, self.behind = {}, {p: self.cost(p) for p in self.todo}, {}
        for i, plugin in enumerate(self.todo):
            read = {m.resolve() for m in reads(plugin, plugins, new)}
            self.masters[plugin] = {p for p in self.todo[:i] if p.resolve() in read}
        for plugin in reversed(self.todo):
            readers = [self.behind[p] for p in self.behind if plugin in self.masters[p]]
            self.behind[plugin] = self.costs[plugin][0] + max(readers, default=0)
        #: Jobs waiting for a place; the plugins up to date; {plugin failed, or reading one that did: exit code}.
        self.waiting, self.done = [], set()
        self.failed = {p: UNREPEATABLE for p in self.todo if p in new and new[p].problem}
        self.todo = [p for p in self.todo if p not in self.failed]
        #: The names of the plugins built, in the order they finished.
        self.built = []

    def cost(self, plugin: Path) -> tuple:
        """(seconds, bytes) `plugin`'s build should take."""
        return first_cost(self.new[plugin].export) if plugin in self.new else cost(plugin)

    def run(self) -> int:
        """Until nothing is left to start or wait for; the first failure's exit code, else 0."""
        for plugin in self.failed:
            print(f'{plugin.name}: left out, {self.new[plugin].problem}', flush=True)
        try:
            while self.todo or self.waiting or self.slots.running:
                self.step()
        finally:
            self.slots.close()
        return next(iter(self.failed.values()), 0)

    def step(self) -> None:
        """Start the first waiting job that fits, else judge the next plugin whose masters are done, else wait for a
        running job to end."""
        self.waiting.sort(key=lambda job: -self.behind[job.plugin])
        job = next((j for j in self.waiting if self.slots.fits(j.need)), None)
        if job is not None:
            self.start(job)
            return
        self.leave_out()
        ready = [p for p in self.todo if self.masters[p] <= self.done]
        if ready:
            self.judge(max(ready, key=self.behind.get))
        elif self.slots.running:
            self.ended(*self.slots.finished())

    def start(self, job: Job) -> None:
        """Give waiting `job` its place."""
        self.waiting.remove(job)
        print(f'== {job.what} {job.plugin.name}: {" ".join(job.commands[0][1:3])}', flush=True)
        if self.slots.count > 1 and job.what == 'building':
            shared_headers()
        self.slots.start(job)

    def leave_out(self) -> None:
        """Take every plugin reading a failed one off the list, saying so."""
        for plugin in list(self.todo):
            failed = [m for m in self.failed if m in self.masters[plugin]]
            if failed:
                self.todo.remove(plugin)
                self.failed[plugin] = self.failed[failed[0]]
                print(f'{plugin.name}: left as it is, its master {failed[0].name} was not brought up to date', flush=True)

    def judge(self, plugin: Path) -> None:
        """Queue `plugin`'s build when it needs one, else its faces."""
        self.todo.remove(plugin)
        rebase()
        (verdict, reason), took = clocked(check, plugin)
        print(f'plan: {plugin.name} {verdict} ({took:.1f}s)', flush=True)
        if verdict != BUILD:
            self.faces(plugin)
            return
        first = self.new.get(plugin)
        print(f'{plugin.name}: {f"first build, into {plugin.parent}" if first else reason}', flush=True)
        commands = [list(first.command)] if first else rebuild_commands(plugin, master_dirs(plugin, self.plugins),
                                                                        self.roots)
        self.waiting.append(Job(plugin, 'building', commands, ROOT, self.costs[plugin][1], NEEDS_BUILD))

    def faces(self, plugin: Path) -> None:
        """Queue built `plugin`'s faces stage when due (faces_due), else it is done.
        See: docs/fork/fo4_facegen_plan.md#faces-stamp
        """
        due = faces_due(plugin, self.plugins, self.roots)
        if due is None:
            self.done.add(plugin)
            return
        reason, argv, cwd = due
        print(f'faces of {plugin.name}: {reason}', flush=True)
        self.waiting.append(Job(plugin, 'faces of', [[sys.executable, '-m', 'fo4_import.spike.facegen', *argv]], cwd,
                                most_held(finished_stages(facegen.faces_path(plugin))) or FACES_BYTES))

    def ended(self, job: Job, code: int, took: float) -> None:
        """Take in `job`'s end: its plugin's faces after a build, the plugin done after its faces, or failed."""
        plugin = job.plugin
        print(f'{plugin.name}: {job.what.split()[0]} process {took:.0f}s, start to exit', flush=True)
        if code:
            print(f'{plugin.name}: {job.what.split()[0]} failed (exit code {code}); its lines above say why', flush=True)
            self.failed[plugin] = code
        elif job.what != 'building':
            self.done.add(plugin)
        else:
            self.built.append(plugin.name)
            rebase()
            verdict, reason = check(plugin)
            if verdict == BUILD:
                print(f'{plugin.name} still needs a build after building it ({reason}); stopped', flush=True)
                self.failed[plugin] = STILL_BUILD
            else:
                self.faces(plugin)


@functools.cache
def shared_headers() -> None:
    """Make the script headers builds share, before two would at once."""
    if caprica.available() and papyrus.unpack_headers():
        caprica.caprica_imports(papyrus.header_dirs())


def verify(plugin: Path) -> int:
    """Rebuild current `plugin` and compare its bytes and ledger with the build it replaces; 0 when the same."""
    verdict, reason = check(plugin)
    if verdict != CURRENT:
        print(f'{plugin.name} is not current ({reason}); nothing to verify')
        return 1
    ledger = ledger_path(plugin)
    before = (plugin.read_bytes(), ledger.read_bytes() if ledger.is_file() else b'')
    code = NEEDS_BUILD
    for argv in rebuild_commands(plugin):
        code = call_inherited(argv, cwd=ROOT) if code == NEEDS_BUILD else code
    after = (plugin.read_bytes(), ledger.read_bytes() if ledger.is_file() else b'')
    same = code == 0 and before == after
    print(f'{plugin.name}: {"same bytes" if same else "DIFFERENT: the record missed an input"}')
    return 0 if same else 2


def with_new(plugins: list, found: dict, only: bool) -> tuple:
    """(the plugins to plan, {plugin: FirstBuild}) for built `plugins` and the mods `found` (first_builds): the mods'
    built masters are planned with them; a mod with a finished build is planned as any built plugin.
    See: docs/fork/fo4_plugin_layout.md#new-mods
    """
    new = {plugin: first for plugin, first in found.items() if first}
    masters = [m for first in new.values() for m in first.masters if m not in found and m.is_file()]
    given = list({p.resolve(): p for p in (*plugins, *masters, *found)}.values())
    return (given if only else with_dependents(given)), new


def parser() -> argparse.ArgumentParser:
    """The command line's parser."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('plugins', nargs='*', type=Path, help='Built plugins (each beside its stamp and inputs record)')
    ap.add_argument('--new', nargs='+', default=[], metavar='MOD', help='Mods with an export and no build yet, each by '
                    'its folder in the export folder, its plugin, or that folder\'s path: built as the app builds one '
                    'first, after its masters, which are planned too')
    ap.add_argument('--run', action='store_true', help='Build every plugin that needs it, masters first')
    ap.add_argument('--verify', action='store_true', help='Rebuild the (current) plugin and compare its bytes')
    ap.add_argument('--export-root', help='--run: read each export from this folder, not the recorded one')
    ap.add_argument('--scripts-root', help='--run: convert each plugin\'s scripts into this folder')
    ap.add_argument('--only', action='store_true', help='Plan these plugins alone, not the built ones beside them '
                    'that read them as masters')
    ap.add_argument('--side-by-side', type=int, default=0, metavar='N', help='--run: at most N plugins at once (1: one '
                    'after the other; default: as many as the cores and memory hold)')
    ap.add_argument('--resources', choices=sorted(build_resources.PROFILES), help='--run: the profile the round as a '
                    'whole keeps to (default: TESCONV_RESOURCES, else balanced)')
    return ap


def main():
    """Print the plan, or build what needs it (--run), or verify a current plugin (--verify)."""
    utf8_output()
    ap = parser()
    args = ap.parse_args()
    if not args.plugins and (args.verify or not args.new):
        ap.error('name a built plugin' + ('' if args.verify else ', or a mod with --new'))
    wrong = [str(plugin) for plugin in args.plugins if unbuilt(plugin)]
    if wrong:
        ap.error(f'no built plugin at {", ".join(wrong)}')
    if args.resources:
        os.environ[build_resources.ENV_VAR] = args.resources
    if args.verify:
        sys.exit(verify(args.plugins[0]))
    roots = {'--export': args.export_root, '--scripts': args.scripts_root}
    try:
        found = first_builds(args.new, args.plugins, roots) if args.new else {}
    except ValueError as unknown:
        ap.error(str(unknown))
    plugins, new = with_new(args.plugins, found, args.only)
    if args.run:
        print(''.join(f'{line}\n' for line in old_exports(plugins, new, args.export_root)), end='', flush=True)
        create_pool_job()
        sys.exit(run(plugins, roots, args.side_by_side, new))
    print('\n'.join([*lines(plan(plugins, new)), *old_exports(plugins, new, args.export_root)]))


if __name__ == '__main__':
    main()
