"""Runs a list of story, sweep and recording jobs on the test machine, one after another, unattended.

    python -m tools.live.fo4_test_queue jobs.json [--check] [--out DIR]

Every job is checked before the machine is touched (`--check` stops there), each profile's mods are sent and it gets
a smoke run first,
and each job's logs and verdict are kept, with a summary. A `record` job plays an original game with the
recorder (source_record) and needs no profile. Exit 1 unless every job passed.

See: docs/fork/fo4_story_tests.md#queue
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from core.subprocess_flags import utf8_output
from tools.live import fo4_laptop as L
from tools.live import fo4_story_cases as C
from tools.live import source_case

REPO = L.REPO
#: A job's keys; it names exactly one of KINDS, and every kind but `record` needs a profile.
REQUIRED, OPTIONAL = {'name'}, {'profile', 'cases', 'sweep', 'record', 'set', 'args', 'minutes', 'save', 'after', 'push'}
KINDS = ('cases', 'sweep', 'record')
SWEEP_KEYS = {'game', 'export', 'plugin'}
#: A recording's keys (source_record's; `sex` fills ${SEX}, `from`/`to` span the cases); `game` is required.
RECORD_KEYS = {'game', 'menu', 'cell', 'seconds', 'until', 'repeat', 'case', 'sex', 'from', 'to', 'keep_going'}
#: Options passed to source_record as they are.
RECORD_OPTIONS = ('menu', 'cell', 'seconds', 'until', 'repeat')
#: Where a recording job's cases go, converted here (the export is here), for push to send.
SOURCE_CASES = REPO / 'temp' / 'source_cases'
PASSED, FAILED, SKIPPED = 'passed', 'failed', 'skipped'
#: Where the run's log names its evidence folder.
EVIDENCE = 'evidence: '
#: A note printed when a case loaded a save from an older build or before stamping.
STALE_SAVE = re.compile(r'note: save (\S+) was made (?:on another build|before saves were stamped)')
#: Marker printed for each failed `check` step in a run's log.
CHECK_FAILED = 'CHECK FAILED '


# ---------------------------------------------------------------------------
#  Checks before anything runs
# ---------------------------------------------------------------------------

def job_problems(job: dict, earlier: list) -> list:
    """What is wrong with `job`, given the names of the jobs before it."""
    keys, name = set(job), job.get('name', '?')
    out = ['missing %s' % k for k in sorted(REQUIRED - keys)] + ['unknown key %s' % k for k in sorted(keys - REQUIRED - OPTIONAL)]
    out += ['the name is used twice'] if name in earlier else []
    out += ['needs one of %s' % ', '.join(KINDS)] if sum(k in job for k in KINDS) != 1 else []
    out += ['needs a profile'] if 'profile' not in job and 'record' not in job else []
    out += ['%s names no earlier job: %s' % (k, job[k]) for k in ('after', 'save') if k in job and job[k] not in earlier]
    out += ['save is only for a sweep'] if 'save' in job and 'sweep' not in job else []
    out += case_problems(job) if 'cases' in job else []
    out += sweep_problems(job['sweep']) if 'sweep' in job else []
    out += record_problems(job['record']) if 'record' in job else []
    return ['%s: %s' % (name, problem) for problem in out]


def record_problems(record: dict) -> list:
    """A recording's unknown keys, and a game the test machine doesn't record."""
    out = ['unknown record key %s' % k for k in sorted(set(record) - RECORD_KEYS)]
    out += ['no case file %s' % p for p in record.get('case', []) if not (REPO / p).exists()]
    out += ['sex must be male or female'] if record.get('sex', 'male') not in ('male', 'female') else []
    return out + ([] if record.get('game') in L.RECORDED else ['record game must be one of %s' % ', '.join(L.RECORDED)])


def case_problems(job: dict) -> list:
    """What stops `job`'s case files from being read: a missing path, a value not set, no case."""
    try:
        cases = C.parse(C.case_text([REPO / path for path in job['cases']]), job.get('set', {}))
    except (SystemExit, KeyError) as err:
        return [str(err)]
    return [] if cases else ['no cases in %s' % ', '.join(job['cases'])]


def sweep_problems(sweep: dict) -> list:
    """What stops a sweep from being planned: a wrong key, a missing export folder or built plugin."""
    out = ['sweep needs game, export and plugin, not %s' % sorted(sweep)] if set(sweep) != SWEEP_KEYS else []
    if not out and not (REPO / sweep['export'] / sweep['game']).is_dir():
        out.append('no export %s' % (REPO / sweep['export'] / sweep['game']))
    if not out and not (REPO / sweep['plugin']).is_file():
        out.append('no plugin %s' % sweep['plugin'])
    return out


def problems(jobs: list) -> list:
    """Everything wrong with `jobs`, in order."""
    out = [] if jobs else ['the file lists no jobs']
    for i, job in enumerate(jobs):
        out += job_problems(job, [j.get('name') for j in jobs[:i]])
    return out


# ---------------------------------------------------------------------------
#  One job
# ---------------------------------------------------------------------------

def call(folder: Path, log: str, module: str, *args) -> int:
    """Runs this checkout's `module` into `folder`/`log`.log; its exit code."""
    folder.mkdir(parents=True, exist_ok=True)
    print(time.strftime('%H:%M:%S'), folder.name, log, flush=True)
    with open(folder / (log + '.log'), 'wb') as out:
        return subprocess.call([sys.executable, '-u', '-m', 'tools.live.' + module, *map(str, args)], cwd=REPO,
                               stdout=out, stderr=subprocess.STDOUT)


def sweep_cases(job: dict, folder: Path, save: str) -> str:
    """Plans and writes the job's sweep; its case folder, relative to the checkout, '' when there is none to run."""
    sweep = job['sweep']
    out = REPO / 'temp' / 'stage_sweep' / sweep['game']
    plan = out / 'quest_plan.json'
    if call(folder, 'plan', 'fo4_quest_plan', '--game', sweep['game'], '--export', REPO / sweep['export'],
            '--plugin', REPO / sweep['plugin'], '--out', plan):
        return ''
    return '' if call(folder, 'cases', 'fo4_stage_sweep', plan, *(['--save', save] if save else [])) else (
        out.relative_to(REPO).as_posix())


def run_diagnostics(folder: Path, log: str, kept: dict) -> dict:
    """Per-run `crashes`, `hangs`, `failed_checks` and `stale_saves` from `folder`'s evidence and log."""
    evidence = folder / 'logs' / 'evidence'
    crashes = sorted(p.name for p in evidence.glob('game_*/crash-*.log')) if evidence.is_dir() else []
    hangs = sorted(p.parent.name for p in evidence.glob('game_*/hang.txt')) if evidence.is_dir() else []
    stale = sorted(set(STALE_SAVE.findall(log)))
    checks = kept.get('checks')
    failed_checks = (checks['failed'] if isinstance(checks, dict) and 'failed' in checks
                     else sum(1 for row in log.splitlines() if CHECK_FAILED in row))
    out = {}
    if failed_checks:
        out['failed_checks'] = failed_checks
    if crashes:
        out['crashes'] = crashes
    if hangs:
        out['hangs'] = hangs
    if stale:
        out['stale_saves'] = stale
    return out


def verdict(folder: Path, code: int) -> dict:
    """The job's `status`, `passed`, `failed` and `not_run` case names, checkpoints and diagnostics, from the results
    its run wrote: those of the evidence folder the run's own log names, so an older run's are never read as this
    one's."""
    log = (folder / 'run.log').read_text(encoding='utf-8', errors='replace') if (folder / 'run.log').is_file() else ''
    named = [line[len(EVIDENCE):].strip() for line in log.splitlines() if line.startswith(EVIDENCE)]
    path = folder / 'logs' / 'evidence' / 'results.json'
    kept = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    if not named or kept.get('run') != named[-1].replace('\\', '/').rsplit('/', 1)[-1]:
        return {'status': FAILED, 'why': 'the run left no results (exit %d)' % code, 'saved': []}
    cases = kept['cases']
    not_run = [c['case'] for c in cases if c['failure'].startswith(C.NOT_RUN)]
    failed = [c['case'] for c in cases if c['failure'] and c['case'] not in not_run]
    diag = run_diagnostics(folder, log, kept)
    good = not code and cases and not failed and not not_run and not diag.get('failed_checks')
    return {'status': PASSED if good else FAILED, 'passed': len(cases) - len(failed) - len(not_run), 'failed': failed,
            'not_run': len(not_run), 'saved': kept['saved'], 'exit': code, **diag}


def record_job(cfg: dict, job: dict, folder: Path) -> dict:
    """Sends the checkout, records the job's original game (its cases from `from` through `to`, on past a failed one
    with `keep_going`) and fetches the timeline; passed when the recorder ran (and its `until` matched)."""
    record = job['record']
    options = [word for k in RECORD_OPTIONS if k in record for word in ('--' + k, record[k])]
    options += ['--keep-going'] * bool(record.get('keep_going'))
    if 'case' in record:
        values = {'SEX': record.get('sex', 'male')}
        steps = source_case.write([REPO / p for p in record['case']], record['game'], values,
                                  SOURCE_CASES / ('%s.srcase' % job['name']), first=record.get('from', ''),
                                  last=record.get('to', ''))
        options += ['--case', steps.relative_to(REPO).as_posix(), '--set', 'SEX=%s' % values['SEX']]
    L.push_checkout(cfg)
    code = call(folder, 'run', 'fo4_laptop', 'record', '--game', record['game'], '--', *options)
    call(folder, 'fetch', 'fo4_laptop', 'fetch', '--kind', 'record', '--out', folder / 'logs')
    timeline = folder / 'logs' / L.RECORD_DIR.name / ('%s_timeline.log' % record['game'])
    lines = len(timeline.read_text(encoding='utf-8', errors='replace').splitlines()) if timeline.is_file() else 0
    return {'status': FAILED if code else PASSED, 'why': '%d timeline lines (exit %d)' % (lines, code), 'saved': []}


def run_job(cfg: dict, job: dict, folder: Path, save: str) -> dict:
    """Sends the checkout (and the mods with `push`), runs `job` on the test machine and fetches its logs; its
    verdict()."""
    if 'record' in job:
        return record_job(cfg, job, folder)
    cases = [sweep_cases(job, folder, save)] if 'sweep' in job else job['cases']
    if not all(cases):
        return {'status': FAILED, 'why': 'no case to run (plan.log, cases.log)', 'saved': []}
    profile = {**cfg, 'profile': job['profile']}
    L.push(profile) if job.get('push') else L.push_checkout(profile)
    args = [*(['--keep-going'] if 'sweep' in job else []), *job.get('args', [])]
    args += [word for k, v in job.get('set', {}).items() for word in ('--set', '%s=%s' % (k, v))]
    args += ['--minutes', job['minutes']] if 'minutes' in job else []
    code = call(folder, 'run', 'fo4_laptop', 'run', '--profile', job['profile'], *cases, *args)
    call(folder, 'fetch', 'fo4_laptop', 'fetch', '--kind', 'fo4', '--out', folder / 'logs')
    return verdict(folder, code)


# ---------------------------------------------------------------------------
#  The queue
# ---------------------------------------------------------------------------

def loaded_saves(job: dict) -> set:
    """The saves `job`'s cases load (`load <save>` steps)."""
    cases = C.parse(C.case_text([REPO / path for path in job['cases']]), job.get('set', {})) if 'cases' in job else []
    return {rest.split()[0] for case in cases for _, verb, rest in case.steps if verb == 'load' and rest}


def blocked(job: dict, done: dict, smoked: dict) -> str:
    """Why `job` is skipped ('' when it runs): its profile's smoke failed, or the job it waits on failed and saved
    nothing, or not every save `job` loads, which would then be an older run's.
    See: docs/fork/fo4_story_tests.md#after-needs-its-saves
    """
    if not smoked.get(job.get('profile'), True):
        return "the profile's smoke run failed"
    before = done.get(job.get('after'), {'status': PASSED, 'saved': []})
    missing = sorted(loaded_saves(job) - set(before['saved'])) if before['status'] != PASSED else []
    if before['status'] != PASSED and (missing or not before['saved']):
        return '%s %s%s' % (job['after'], before['status'], ' without %s' % ', '.join(missing) if missing else '')
    if 'save' in job and not done[job['save']]['saved']:
        return '%s made no checkpoint' % job['save']
    return ''


def line(name: str, result: dict) -> str:
    """One job's summary line."""
    why = result.get('why') or '%d passed, %d failed, %d not run' % (result['passed'], len(result['failed']), result['not_run'])
    extras = []
    if result.get('failed_checks'):
        extras.append('%d check(s) failed' % result['failed_checks'])
    if result.get('crashes'):
        extras.append('%d crash(es)' % len(result['crashes']))
    if result.get('hangs'):
        extras.append('%d hang(s)' % len(result['hangs']))
    if result.get('stale_saves'):
        extras.append('%d stale save(s)' % len(result['stale_saves']))
    tail = (' (%s)' % ', '.join(result['failed'][:5]) if result.get('failed') else '') + (
        ' [%s]' % ', '.join(extras) if extras else '')
    return '%-8s %s: %s%s' % (result['status'], name, why, tail)


def run_queue(cfg: dict, jobs: list, out: Path) -> dict:
    """Runs `jobs` in order, the profile's mods sent and a smoke run before each profile's first; {job: result},
    written to summary.json as each ends."""
    done, smoked = {}, {}
    for job in jobs:
        profile = job.get('profile')
        if profile and profile not in smoked:
            L.push({**cfg, 'profile': profile})
            smoke_dir = out / 'smoke' / profile.replace(' ', '_')
            smoked[profile] = not call(smoke_dir, 'smoke', 'fo4_laptop', 'smoke', '--profile', profile)
            if not smoked[profile]:
                call(smoke_dir, 'fetch', 'fo4_laptop', 'fetch', '--kind', 'smoke', '--out', smoke_dir / 'logs')
        why = blocked(job, done, smoked)
        save = done[job['save']]['saved'][-1] if 'save' in job and not why else ''
        done[job['name']] = ({'status': SKIPPED, 'why': why, 'saved': []} if why
                             else run_job(cfg, job, out / job['name'], save))
        print(line(job['name'], done[job['name']]), flush=True)
        (out / 'summary.json').write_text(json.dumps(done, indent=1), encoding='utf-8')
    return done


def main(argv=None) -> int:
    """Checks the jobs, then runs them unless --check; 0 when every job passed (or checked clean)."""
    utf8_output()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('jobs', type=Path)
    ap.add_argument('--check', action='store_true', help='only check the jobs')
    ap.add_argument('--out', type=Path, default=REPO / 'temp' / 'test_queue' / time.strftime('%Y-%m-%d_%H%M%S'))
    args = ap.parse_args(argv)
    jobs = json.loads(args.jobs.read_text(encoding='utf-8'))['jobs']
    found = problems(jobs)
    if found or args.check:
        print('\n'.join(found) or '%d job(s) checked' % len(jobs))
        return 1 if found else 0
    args.out.mkdir(parents=True, exist_ok=True)
    done = run_queue(L.load_config(), jobs, args.out)
    print('summary: %s' % (args.out / 'summary.json'))
    return 0 if all(r['status'] == PASSED for r in done.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
