"""Hands a queue (fo4_test_queue) to the test machine, which works through it by itself: this PC may be off meanwhile.

    python -m tools.live.fo4_alone start jobs.json        # send what the jobs need, then start them there
    python -m tools.live.fo4_alone status                 # its log's last lines, and whether it still runs
    python -m tools.live.fo4_alone collect NAME [JOB ...]  # bring temp/test_queue/NAME back (NAME: the file's stem)
    python -m tools.live.fo4_alone end                    # stop it, and its game

While one runs, a push or another queue from this PC is refused.

See: docs/fork/fo4_story_tests.md#alone
"""
import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from core.subprocess_flags import utf8_output
from tools.live import fo4_laptop as L
from tools.live import fo4_test_queue as Q

#: Lines of the queue's log `status` shows.
SHOWN = 15


def problems(jobs: list) -> list:
    """Everything wrong with `jobs`, and those of a kind that needs this PC."""
    return Q.problems(jobs) + ['%s: only a job of cases runs there alone' % job.get('name', '?')
                               for job in jobs if 'cases' not in job]


def start(cfg: dict, path: Path) -> int:
    """Checks the jobs in `path`, sends the checkout and every profile's mods, then the jobs, and starts them there."""
    jobs = json.loads(path.read_text(encoding='utf-8'))['jobs']
    found = problems(jobs)
    if found:
        print('\n'.join(found))
        return 1
    for profile in dict.fromkeys(job['profile'] for job in jobs):
        L.push({**cfg, 'profile': profile})
    with tempfile.TemporaryDirectory(prefix='f3nv_queue_') as folder:
        shutil.copyfile(path, Path(folder) / 'jobs.json')
        L.send(cfg, Path(folder), '%s\\%s\\%s' % (cfg['repo'], L.QUEUES, path.stem), ['jobs.json'], fresh=True)
    print(L.ask(cfg, cfg, 'local-queue', '--name', path.stem))
    return 0


def status(cfg: dict) -> int:
    """Prints whether the test machine still works through a queue and its log's last lines; 0."""
    print('running' if L.alone(cfg) else 'not running')
    done = L.ssh_run(L.ssh(cfg, 'type "%s\\%s\\run.log"' % (cfg['repo'], L.ALONE)), tries=L.PROBE_TRIES)
    print('\n'.join(done.stdout.decode('utf-8', 'replace').splitlines()[-SHOWN:]) if done else 'no answer')
    return 0


def collect(cfg: dict, name: str, jobs: list) -> int:
    """Copies queue `name`'s results, or those of its `jobs`, into this checkout; 0 when all came."""
    out = L.REPO / L.QUEUES / name
    out.mkdir(parents=True, exist_ok=True)
    there = '%s -c -f - -C "%s\\%s\\%s" %s' % (L.REMOTE_TAR, cfg['repo'], L.QUEUES, name, L.cmdline(jobs or ['.']))
    codes = L.piped(L.ssh(cfg, there), [L.TAR, '-x', '-f', '-', '-C', str(out)])
    print('%s in %s' % (', '.join(jobs) or 'everything', out))
    return 0 if codes == (0, 0) else 1


def end(cfg: dict) -> int:
    """Ends the queue there, marks it ended, then stops its game; the stop's code."""
    L.best_effort(cfg, 'schtasks /end /tn %s' % L.ALONE_TASK)
    L.best_effort(cfg, L.kill_python('fo4_test_queue|fo4_laptop'))
    L.best_effort(cfg, 'echo 1 > "%s\\%s\\run.done"' % (cfg['repo'], L.ALONE))
    return L.stop(cfg)


def main(argv=None) -> int:
    """Runs one command; its exit code."""
    utf8_output()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='command', required=True)
    sub.add_parser('start').add_argument('jobs', type=Path)
    sub.add_parser('status')
    got = sub.add_parser('collect')
    got.add_argument('name')
    got.add_argument('jobs', nargs='*')
    sub.add_parser('end')
    args, cfg = ap.parse_args(argv), L.load_config()
    commands = {'start': lambda: start(cfg, args.jobs), 'status': lambda: status(cfg),
                'collect': lambda: collect(cfg, args.name, args.jobs), 'end': lambda: end(cfg)}
    return commands[args.command]()


if __name__ == '__main__':
    sys.exit(main())
