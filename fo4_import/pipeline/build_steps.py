"""The steps around a build: converting the FNV scripts it reads, the stamp beside the plugin saying what the
build holds and whether it finished, and its Fixture Lights plugin made again.

See: docs/fork/fo4_pipeline.md#build-stamp
"""

import glob
import itertools
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from core.build_resources import profile_cores
from core.subprocess_flags import POPEN_FLAGS, call_inherited
from core.worker_budget import WORKERS_ENV_VAR
from fo4_import.base.build_files import moved_in
from fo4_import.pipeline.build_inputs import leave_out
from script_convert.ownership import OWNED_SUFFIX
from fo4_import.base.release import current as current_release

ROOT = Path(__file__).resolve().parents[2]
#: The stamp's file name ending, after the plugin's name.
STAMP_SUFFIX = '.build.json'
#: The build history's file name ending: one line per finished build (tools.validate.fo4_runs).
HISTORY_SUFFIX = '.builds.jsonl'
#: The stamp fields a history line keeps.
HISTORY_KEYS = ('started', 'ended', 'release', 'commit', 'changed files', 'command')
#: The field of a stamp whose run did not finish (or timed nothing) keeping the last finished run's stages.
LAST_STAGES = 'last stages'
#: The Fixture Lights plugin's file name for a built plugin of stem {}.
LIGHTS_PLUGIN = '{} - Fixture Lights.esl'


def convert_scripts(export_dir: Path, scripts_dir: Path) -> None:
    """Convert the export's scripts into `scripts_dir` (script_convert.pipeline): every build, as the compile
    after it recompiles only scripts whose text changed. Its workers are the resource profile's unless
    TESCONV_WORKERS says otherwise. Other plugins' script lists beside it stay out of the build's record.
    See: docs/fork/fo4_plugin_layout.md#owned-lists
    """
    started = time.time()
    leave_out([scripts_dir.parent, *scripts_dir.parent.glob(f'*{OWNED_SUFFIX}')])
    cmd = [sys.executable, '-m', 'script_convert.pipeline', str(export_dir), '-o', str(scripts_dir),
           '--target', 'fallout4']
    env = {**os.environ, WORKERS_ENV_VAR: os.environ.get(WORKERS_ENV_VAR) or str(profile_cores())}
    done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env, **POPEN_FLAGS)
    if done.returncode:
        print(done.stdout[-4000:] + done.stderr[-4000:])
        raise SystemExit(f'script conversion failed ({done.returncode}): {" ".join(cmd)}')
    print(f'scripts converted in {time.time() - started:.1f}s')


def stamp_path(plugin: Path) -> Path:
    """`plugin`'s stamp, in the build records beside it (build_files)."""
    return moved_in(plugin.with_name(plugin.name + STAMP_SUFFIX))


def stamp_flag(plugin: Path, flag: str) -> list:
    """The values after `flag` in the argv `plugin`'s build stamp records, up to the next flag; [] without one."""
    try:
        argv = json.loads(stamp_path(plugin).read_text(encoding='utf-8')).get('argv') or []
    except (OSError, ValueError):
        return []
    rest = argv[argv.index(flag) + 1:] if flag in argv else []
    return list(itertools.takewhile(lambda word: not word.startswith('--'), rest))


def finished_stages(stamp: Path) -> dict:
    """{stage: its seconds and peaks} of the last finished run that `stamp`, a build's or a faces stage's, records;
    {} when it records none."""
    try:
        kept = json.loads(stamp.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return (kept.get('stages') if kept.get('status') == 'finished' else None) or kept.get(LAST_STAGES) or {}


def last_stages(stamp: Path) -> dict:
    """{LAST_STAGES: finished_stages}, for the stamp replacing `stamp`; {} if none."""
    stages = finished_stages(stamp)
    return {LAST_STAGES: stages} if stages else {}


def master_scripts_dir(scripts_dir: Path, master: Path) -> Path:
    """The converted scripts of built master plugin `master`: the --scripts its build stamp records, else the folder
    beside `scripts_dir` named for it. The stamp stays out of the build's record.
    See: docs/fork/fo4_plugin_layout.md#master-scripts
    """
    master = Path(master)
    leave_out([stamp_path(master)])
    recorded = stamp_flag(master, '--scripts')
    return Path(recorded[0]) if recorded else Path(scripts_dir).parent / master.name


def _git(*args: str) -> str:
    """A git command's output in the repo, or '' when git fails."""
    try:
        done = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, **POPEN_FLAGS)
    except OSError:
        return ''
    return done.stdout if done.returncode == 0 else ''


def source_state() -> dict:
    """The release, the commit and the files differing from it."""
    changed = [line[3:] for line in _git('status', '--porcelain', '--untracked-files=no').splitlines() if line]
    return {'release': current_release(),'commit': _git('rev-parse', 'HEAD').strip(),
            'changed files': sorted(changed)}


def write_stamp(plugin: Path, status: str, started: float, extra: dict) -> None:
    """The stamp: `status` (running, finished, failed), when the build started and ended, and `extra`; a finished
    build also adds a line (HISTORY_KEYS) to the build history beside it, any other keeps the last_stages.
    See: docs/fork/fo4_condition.md#run-archive
    """
    body = {'status': status, 'started': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(started)),
            'ended': None if status == 'running' else time.strftime('%Y-%m-%d %H:%M:%S'), **extra}
    path = stamp_path(plugin)
    if status != 'finished':
        body.update(last_stages(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body, indent=1) + '\n', encoding='utf-8')
    if status == 'finished':
        line = {key: body[key] for key in HISTORY_KEYS if key in body}
        with path.with_name(Path(plugin).name + HISTORY_SUFFIX).open('a', encoding='utf-8') as history:
            history.write(json.dumps(line) + '\n')


def remake_lights(mods: Path, plugin: Path) -> None:
    """Make built `plugin`'s Fixture Lights plugin again in each mod of folder `mods` that has one, from the export
    its stamp names. One that fails is printed, never raised: the build is finished.
    See: docs/fork/fo4_look.md#fixture-lights-again
    """
    for old in sorted(mods.glob(f'*/{glob.escape(LIGHTS_PLUGIN.format(plugin.stem))}')):
        print(f'making {old.name} again from this build', flush=True)
        argv = ['--export', *stamp_flag(plugin, '--export'), '--plugin', str(plugin), '--out', str(old.parent)]
        if call_inherited([sys.executable, '-m', 'fo4_import.fixture_lights', *argv], cwd=ROOT):
            print(f'{old.name}: NOT made again, the lines above say why; it still holds the cells of an earlier build '
                  f'of {plugin.name}', flush=True)
