"""Run the Fallout 4 story cases on a dedicated test machine, from this one, over SSH.

On this PC:
    python -m tools.live.fo4_laptop setup --host laptop --repo "C:\\F3NV" --mo2 "D:\\Modlists\\fo3fnv-in-fo4"
    python -m tools.live.fo4_laptop push              # send what changed: this checkout, test DLLs, the mods
    python -m tools.live.fo4_laptop run tests/story/fo3_opening [--set SEX=male] [--from CASE] ...
    python -m tools.live.fo4_laptop smoke [--profile P]  # about 2 minutes: does the profile start, load and draw
    python -m tools.live.fo4_laptop record [--game falloutnv] -- --seconds 300 --menu "coc <cell>"  # the original game
    python -m tools.live.fo4_laptop fetch [--out DIR] # the run's Papyrus, F4SE and crash logs, the timeline
    python -m tools.live.fo4_laptop query "sqo FNV_VCG01"   # a console line in the game a run kept (status, stop)

`push` sends only files whose size or time differ, as one tar stream, and
removes files gone from a pushed mod folder, the story cases or an earlier push. `push --profile "New Vegas"` and
`run --profile "New Vegas" ...` use another MO2 profile than the saved one. `run` and `record` start the game
through a scheduled task, so it opens on the logged-in desktop (a program
started over SSH cannot), visible and in front, and stream the run's log. A
lost connection is followed again; a run whose log stops growing is ended.
The test machine needs: OpenSSH Server with this PC's key, Python 3.14 with
requirements.txt, Steam (offline is fine), Fallout 4 with F4SE, the MO2
folder, and a logged-in session that never sleeps or locks; `record` also
needs Fallout 3 1.7.0.3 with FOSE 1.3 beta 2 (`setup --fallout3`) or New Vegas
1.4.0.525 with xNVSE (`setup --falloutnv`).

See: docs/fork/fo4_story_tests.md#laptop
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from core.mod_sources import enabled_mods, mo2_layout, profile_dir
from fo4_import.app import settings as S
from tools.live import fo4_evidence
from tools.live import fo4_test_instance as T
from tools.live.source_record import GAMES
from tools.validate.fo4_install_check import machine_from

REPO = T.REPO
SYSTEM32 = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
#: Windows' own tools: Git's GNU tar reads `C:` in a path as a remote host.
TAR, SSH = str(SYSTEM32 / 'tar.exe'), str(SYSTEM32 / 'OpenSSH' / 'ssh.exe')
#: Non-interactive, and a dead connection ends within a minute instead of hanging.
SSH_OPTIONS = ('-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15', '-o', 'ServerAliveInterval=15',
               '-o', 'ServerAliveCountMax=4')
#: Seconds a best-effort stop command gets: on 2026-12-07 `schtasks /end` ended there but its ssh session stayed open.
STOP_SECONDS = 60
#: A short probe's seconds per try and its tries: on 2026-12-16 an `if exist` probe's session stayed open 53 minutes.
PROBE_SECONDS, PROBE_TRIES = 60, 3
#: Seconds a `stat` or `remove` over a whole mod folder gets per try.
ASK_SECONDS = 600
#: Seconds a tar stream (a push or a fetch) gets in all.
TRANSFER_SECONDS = 2 * 3600
#: ssh exit codes from here up: its connection failed, was lost or it died; how often and how far apart to follow again.
LOST, RECONNECTS, RECONNECT_SECONDS = 255, 6, 20
#: Seconds without a new log line after which a run is ended as stalled, and the exit code that says so.
STALL_SECONDS, STALLED = 25 * 60, 4
#: Seconds a followed command may print nothing here before its ssh is ended as lost: the far side ends a stall first.
QUIET_SECONDS = STALL_SECONDS + 5 * 60
#: Seconds a test-machine instance command (status, console, stop) may print nothing before its ssh is ended.
INSTANCE_SECONDS = 300
#: The test machine's tar, by full path for the same reason.
REMOTE_TAR = r'"%SystemRoot%\System32\tar.exe"'
CONFIG = S.config_dir() / 'fo4_laptop.json'
TASK = 'F3NVStoryCases'
#: The task of a queue the test machine works through by itself (fo4_alone), and its task files' folder in the checkout.
ALONE_TASK, ALONE = 'F3NVQueue', Path('temp') / 'queue_alone'
#: Where the queues' results go, a folder each, in either checkout.
QUEUES = Path('temp') / 'test_queue'
#: `host` in the test machine's own settings: its commands run there, without ssh.
HERE = '.'
PROFILE_FILES = ('modlist.txt', 'plugins.txt', 'loadorder.txt', 'fallout4.ini', 'fallout4prefs.ini',
                 'fallout4custom.ini')
#: What `fetch --kind all` brings back from the instance profile, with the newest run's evidence.
LOG_PATHS = ('Documents/My Games/Fallout4/Logs/Script', 'Documents/My Games/Fallout4/F4SE', 'run.log')
#: What `fetch --kind smoke` brings back when a profile's smoke run fails.
SMOKE_PATHS = ('run.log', 'smoke.png', 'Documents/TESSandbox.log', 'Documents/My Games/Fallout4/Logs/Script/Papyrus.0.log')
#: Log scopes `fetch` and `pack-logs` accept.
FETCH_KINDS = ('all', 'fo4', 'record', 'smoke')
#: Where `fetch` copies them first: tar stops at a log the game is still writing.
SNAPSHOT = 'fetch'
#: Where a recording of an original game keeps its task files, log and timeline on the test machine.
RECORD_DIR = REPO / 'temp' / 'source_record'
#: The original games `record` plays (source_record.GAMES), each with its install folder saved by `setup`.
RECORDED = tuple(GAMES)
#: The test DLL folders `push` sends beside the checkout.
TEST_BINS = ('fo4_runtime/fo4_test/bin', 'fo4_runtime/source_test/bin')
#: The ignored folders of generated case files (fo4_stage_sweep, with --routes, and source_case) a run may name.
GENERATED_CASES = ('temp/stage_sweep', 'temp/route_sweep', 'temp/source_cases')
#: The generated case files: Fallout 4 story cases, and the original games' driver steps (source_case).
CASE_FILES = ('*.f4test', '*.srcase')
#: Folders the test machine never writes in, mirrored exactly by a checkout push: the cases, tracked and generated.
CHECKOUT_CASES = ('tests/story',) + GENERATED_CASES
#: This PC's list, per test machine and repo, of the checkout files its last push sent (pushed_files).
PUSHED = S.config_dir() / 'fo4_laptop_pushed.json'


# ---------------------------------------------------------------------------
#  This PC
# ---------------------------------------------------------------------------

def load_config() -> dict:
    """The saved test machine (host, repo, mo2, profile)."""
    if not CONFIG.is_file():
        raise SystemExit('no test machine set up; run `setup` first')
    return json.loads(CONFIG.read_text(encoding='utf-8'))


def cmdline(args) -> str:
    """`args` as one cmd.exe command line: quoted where cmd would split or pipe them."""
    return ' '.join('"%s"' % a.replace('"', '\\"') if not a or any(c in a for c in ' \t|&<>^();,') else a
                    for a in args)


def kill_python(modules: str) -> str:
    """The command ending the Python there that runs tools.live's `modules` (a|b)."""
    return ('powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object '
            "{ $_.CommandLine -match 'tools.live.(%s)' -and $_.Name -eq 'python.exe' } | "
            'ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"' % modules)


#: Stops the story-case runner the task started, which `schtasks /end` leaves running.
RUNNER_KILL = kill_python('fo4_story_cases|fo4_test_instance|source_record')


def ssh(cfg: dict, command: str) -> 'list | str':
    """The command running cmd.exe `command` there: over ssh, or as it is at HERE."""
    return 'cmd /c ' + command if cfg['host'] == HERE else [SSH, *SSH_OPTIONS, cfg['host'], command]


def remote(cfg: dict, *args: str) -> list:
    """The command running this module with `args` on the test machine (ssh)."""
    if cfg['host'] == HERE:
        return [sys.executable, '-u', '-m', 'tools.live.fo4_laptop', *args]
    return ssh(cfg, 'cd /d "%s" && py -3.14 -u -m tools.live.fo4_laptop %s' % (cfg['repo'], cmdline(args)))


def ssh_run(command: list, data: bytes = b'', seconds: float = PROBE_SECONDS, tries: int = 1):
    """Runs ssh `command` with `data` on its stdin, output captured, killed after `seconds`, up to `tries` times while
    it times out or its connection fails; the last CompletedProcess, None when the last try timed out.
    See: docs/fork/fo4_story_tests.md#ssh-timeouts
    """
    done = None
    for attempt in range(1, tries + 1):
        try:
            done = subprocess.run(command, input=data, capture_output=True, timeout=seconds)
        except subprocess.TimeoutExpired:
            print('%s: no end after %d s (try %d of %d): ended' % (str(command)[-120:], seconds, attempt, tries),
                  flush=True)
            done = None
            continue
        if done.returncode < LOST:
            return done
    return done


def ask(cfg: dict, payload, *args: str):
    """Runs a test-machine command with `payload` as JSON on its stdin (ssh_run, twice at most); the JSON it printed
    last."""
    done = ssh_run(remote(cfg, *args), json.dumps(payload).encode('utf-8'), ASK_SECONDS, tries=2)
    if done is None or done.returncode:
        why = done.stderr.decode('utf-8', 'replace') if done else 'no answer in %d s' % ASK_SECONDS
        raise SystemExit('%s failed on %s: %s' % (args[0], cfg['host'], why))
    return json.loads(done.stdout.decode('utf-8').strip().splitlines()[-1])


def stats(root: Path, rels) -> dict:
    """{rel: [size, whole-second mtime]} of the files `rels` under `root` that exist."""
    out = {}
    for rel in rels:
        path = root / rel
        if path.is_file():
            st = path.stat()
            out[rel] = [st.st_size, int(st.st_mtime)]
    return out


def tree(root: Path, folders) -> list:
    """Every file under each of `folders`, as `/` paths relative to `root`."""
    return [p.relative_to(root).as_posix() for folder in folders for p in (root / folder).rglob('*') if p.is_file()]


def has_checkout(cfg: dict) -> bool:
    """Whether the test machine holds this tool yet, to answer `stat`."""
    probe = 'if exist "%s\\tools\\live\\fo4_laptop.py" echo yes' % cfg['repo']
    done = ssh_run(ssh(cfg, probe), tries=PROBE_TRIES)
    if done is None or done.returncode >= LOST:
        raise SystemExit('%s did not answer a probe in %d tries' % (cfg['host'], PROBE_TRIES))
    return b'yes' in done.stdout


def alone(cfg: dict) -> bool:
    """Whether the test machine works through its own queue (fo4_alone), not ended."""
    folder = '%s\\%s' % (cfg['repo'], ALONE)
    done = ssh_run(ssh(cfg, 'if exist "%s\\run.cmd" if not exist "%s\\run.done" echo yes' % (folder, folder)), tries=PROBE_TRIES)
    return done is not None and b'yes' in done.stdout


def piped(first: list, second: list, seconds: float = TRANSFER_SECONDS) -> tuple:
    """Runs `first | second`, both ended after `seconds` in all; their exit codes, None for one that was ended."""
    with subprocess.Popen(first, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as head:
        start = time.monotonic()
        try:
            tail = subprocess.run(second, stdin=head.stdout, timeout=seconds).returncode
        except subprocess.TimeoutExpired:
            tail = None
        head.stdout.close()
        try:
            code = head.wait(timeout=max(1, seconds - (time.monotonic() - start)))
        except subprocess.TimeoutExpired:
            head.kill()
            code = None
    if None in (code, tail):
        print('%s | %s: no end after %d s: ended' % (first[-1][:60], second[-1][:60], seconds), flush=True)
    return code, tail


def send_files(cfg: dict, local_root: Path, remote_root: str, rels: list) -> None:
    """Sends `rels` under `local_root` as one tar stream (piped), from a file list of this push's own.
    See: docs/fork/fo4_story_tests.md#push-list
    """
    with tempfile.TemporaryDirectory(prefix='f3nv_push_') as folder:
        listing = Path(folder) / 'files.txt'
        listing.write_text('\n'.join(rels) + '\n', encoding='utf-8')
        codes = piped([TAR, '-c', '-f', '-', '-C', str(local_root), '-T', str(listing)],
                      ssh(cfg, '(if not exist "%s" mkdir "%s") & %s -x -f - -C "%s"'
                          % (remote_root, remote_root, REMOTE_TAR, remote_root)))
        if codes != (0, 0):
            raise SystemExit('sending %s failed' % local_root)


def send(cfg: dict, local_root: Path, remote_root: str, rels: list, prune: tuple = (), fresh: bool = False,
         earlier: list = ()) -> None:
    """Sends the `rels` under `local_root` that differ on the test machine (all of them when `fresh`),
    then removes there what `prune` folders hold, and the `earlier` pushed files, that `rels` does not.
    See: docs/fork/fo4_story_tests.md#push-order
    """
    local = stats(local_root, rels)
    asked = {'files': list(local) + [r for r in earlier if r not in local], 'under': list(prune)}
    there = {} if fresh else ask(cfg, asked, 'stat', '--root', remote_root)
    changed = [r for r in local if r not in there or there[r][0] != local[r][0] or there[r][1] < local[r][1]]
    stale = [r for r in there if r not in local]
    if changed:
        send_files(cfg, local_root, remote_root, changed)
    if stale:
        ask(cfg, stale, 'remove', '--root', remote_root)
    size = sum(local[r][0] for r in changed)
    print('%s: %d sent (%.1f MB), %d removed, %d unchanged' % (
        local_root, len(changed), size / 2 ** 20, len(stale), len(local) - len(changed)))


def checkout_files() -> list:
    """This checkout's files as git sees them (tracked and new, ignored left out), the test DLLs and the
    generated cases."""
    listed = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'],
                            cwd=REPO, capture_output=True, check=True).stdout.decode('utf-8').split('\0')
    dlls = [p.relative_to(REPO).as_posix() for folder in TEST_BINS for p in (REPO / folder).glob('*.dll')]
    cases = [p.relative_to(REPO).as_posix() for folder in GENERATED_CASES for kind in CASE_FILES
             for p in (REPO / folder).rglob(kind)]
    return [rel for rel in listed if rel] + dlls + cases


def pushed_files(cfg: dict, rels: 'list | None' = None) -> list:
    """The checkout files last pushed to `cfg`'s repo (PUSHED); saves `rels` as the new list when given."""
    key = '%s|%s' % (cfg['host'], cfg['repo'])
    known = json.loads(PUSHED.read_text(encoding='utf-8')) if PUSHED.is_file() else {}
    if rels is not None:
        PUSHED.parent.mkdir(parents=True, exist_ok=True)
        PUSHED.write_text(json.dumps({**known, key: sorted(rels)}), encoding='utf-8')
    return known.get(key, [])


def push_checkout(cfg: dict) -> None:
    """Stops a game a run kept (it locks the bridge's DLLs), then sends this checkout, removing there the files an
    earlier push sent and the cases (CHECKOUT_CASES) this checkout no longer has. The test machine itself (HERE) only
    stops the game.
    See: docs/fork/fo4_story_tests.md#laptop
    """
    if cfg['host'] == HERE:
        stop(cfg)
        return
    fresh = not has_checkout(cfg)
    if not fresh:
        stop(cfg)
    rels = checkout_files()
    send(cfg, REPO, cfg['repo'], rels, CHECKOUT_CASES, fresh=fresh, earlier=pushed_files(cfg))
    pushed_files(cfg, rels)


def push(cfg: dict) -> int:
    """Sends this checkout (push_checkout), the profile's enabled mods and its profile files to the test machine, which
    has them already when it works alone (HERE); 0."""
    if cfg['host'] == HERE:
        push_checkout(cfg)
        return 0
    general, folders = mo2_layout(machine_from(S.load()).mo2)
    profile = profile_dir(general, folders, cfg['profile'])
    push_checkout(cfg)
    mods = enabled_mods(profile / 'modlist.txt')
    send(cfg, folders['mods'], cfg['mo2'] + '\\mods', tree(folders['mods'], mods), tuple(mods))
    send(cfg, profile, '%s\\profiles\\%s' % (cfg['mo2'], cfg['profile']), list(PROFILE_FILES))
    return 0


def end_quiet(proc, heard: dict, seconds: float) -> None:
    """Kills `proc` once `seconds` pass with no output since `heard['at']`, setting `heard['ended']`."""
    while proc.poll() is None:
        if time.monotonic() - heard['at'] > seconds:
            print('no output for %d s: ssh ended as lost' % seconds, flush=True)
            heard['ended'] = True
            proc.kill()
            return
        time.sleep(min(5, seconds))


def passing(cfg: dict, *args: str, quiet: float = QUIET_SECONDS) -> tuple:
    """Runs a test-machine command, passing its output through, its ssh ended after `quiet` seconds without output
    (end_quiet); (its exit code, LOST when ended, the bytes passed).
    See: docs/fork/fo4_story_tests.md#ssh-timeouts
    """
    seen, heard = 0, {'at': time.monotonic(), 'ended': False}
    with subprocess.Popen(remote(cfg, *args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as proc:
        threading.Thread(target=end_quiet, args=(proc, heard, quiet), daemon=True).start()
        while chunk := proc.stdout.read1(65536):
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
            seen, heard['at'] = seen + len(chunk), time.monotonic()
    return LOST if heard['ended'] else proc.returncode, seen


def followed(cfg: dict, *args: str) -> int:
    """Runs a test-machine command that follows a task, and after a lost connection follows the same task from where
    its log broke off, up to RECONNECTS times in a row; its exit code.
    See: docs/fork/fo4_story_tests.md#relaunch
    """
    code, seen = passing(cfg, *args)
    tries = 0
    while (code >= LOST or code < 0) and tries < RECONNECTS:
        tries += 1
        print('connection lost; following again in %d s' % RECONNECT_SECONDS, flush=True)
        time.sleep(RECONNECT_SECONDS)
        code, more = passing(cfg, 'local-follow', '--offset', str(seen))
        seen, tries = seen + more, 0 if more else tries
    return code


def run(cfg: dict, case_args: list) -> int:
    """The story cases on the test machine (game kept on a failure); exit code."""
    keep = [] if '--keep' in case_args else ['--keep-on-fail']
    return followed(cfg, 'local-run', '--mo2', cfg['mo2'], '--profile', cfg['profile'], '--', *keep, *case_args)


def smoke(cfg: dict) -> int:
    """The profile's smoke run on the test machine; 0 when every check passes."""
    return followed(cfg, 'local-smoke', '--mo2', cfg['mo2'], '--profile', cfg['profile'])


def record(cfg: dict, game: str, record_args: list) -> int:
    """Records the original `game` on the test machine; the recording's exit code."""
    if not cfg.get(game):
        raise SystemExit('no %s folder set up; run `setup ... --%s DIR`' % (game, game))
    return passing(cfg, 'local-record', '--game', game, '--dir', cfg[game], '--', *record_args)[0]


def instance(cfg: dict, args: list) -> int:
    """A fo4_test_instance command on the test machine's game; its code."""
    return passing(cfg, 'local-instance', '--', *args, quiet=INSTANCE_SECONDS)[0]


def best_effort(cfg: dict, command: str) -> None:
    """Runs `command` on the test machine for STOP_SECONDS at most, unread."""
    ssh_run(ssh(cfg, command), seconds=STOP_SECONDS)


def stop(cfg: dict) -> int:
    """Ends the run task, the case runner it leaves (RUNNER_KILL), then the game; refused from this PC while the test
    machine works through its own queue (alone)."""
    if cfg['host'] != HERE and alone(cfg):
        raise SystemExit('%s works through its own queue: see tools.live.fo4_alone (status, end)' % cfg['host'])
    best_effort(cfg, 'schtasks /end /tn %s' % TASK)
    best_effort(cfg, RUNNER_KILL)
    return instance(cfg, ['stop'])


def fetch(cfg: dict, out: Path, kind: str = 'all') -> int:
    """Copies the last run's logs (`kind`: all, fo4, record or smoke) from the test machine into `out`; 0."""
    out.mkdir(parents=True, exist_ok=True)
    args = ('pack-logs',) if kind == 'all' else ('pack-logs', '--kind', kind)
    unpacked = piped(remote(cfg, *args), [TAR, '-x', '-f', '-', '-C', str(out)])[1]
    print('logs in %s' % out)
    return LOST if unpacked is None else unpacked


# ---------------------------------------------------------------------------
#  The test machine
# ---------------------------------------------------------------------------

def stat_command(root: Path) -> int:
    """Prints {rel: [size, mtime]} for the stdin JSON's `files` and every file under its `under` folders."""
    asked = json.load(sys.stdin)
    root.mkdir(parents=True, exist_ok=True)
    print(json.dumps(stats(root, asked['files'] + tree(root, [u for u in asked['under'] if (root / u).is_dir()]))))
    return 0


def remove_command(root: Path) -> int:
    """Deletes the files the stdin JSON list names under `root`; prints how many."""
    names = json.load(sys.stdin)
    for rel in names:
        (root / rel).unlink(missing_ok=True)
    print(json.dumps(len(names)))
    return 0


def module(name: str, args: list) -> str:
    """The command line running this checkout's module `name` with `args`."""
    return '"%s" -u -m %s %s' % (sys.executable, name, cmdline(args))


def task_script(folder: Path, commands: list) -> Path:
    """Writes `folder`/run.cmd: `commands` in turn while they succeed, output to run.log, exit code to run.done."""
    log = folder / 'run.log'
    lines = ['@echo off', 'cd /d "%s"' % REPO, 'type nul > "%s"' % log]
    lines += ['if %%errorlevel%% equ 0 %s >> "%s" 2>&1' % (command, log) for command in commands]
    lines.append('echo %%errorlevel%% > "%s"' % (folder / 'run.done'))
    script = folder / 'run.cmd'
    script.write_text('\r\n'.join(lines) + '\r\n', encoding='utf-8')
    return script


def follow(log: Path, done: Path, offset: int = 0) -> int:
    """Prints `log` from byte `offset` as it grows (its bytes as written, so no character is split or unprintable)
    until `done` holds an exit code, which it returns; a log that stops growing for STALL_SECONDS ends the run
    (end_stalled)."""
    grew = time.time()
    while True:
        finished = done.read_text().strip() if done.is_file() else ''
        chunk = b''
        if log.is_file():
            with open(log, 'rb') as f:
                f.seek(offset)
                chunk = f.read()
            offset += len(chunk)
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
        elif time.time() - grew > 60:
            raise SystemExit('the run never started: is a user logged on to the desktop?')
        if finished:
            return int(finished)
        grew = time.time() if chunk else grew
        if time.time() - grew > STALL_SECONDS:
            return end_stalled()
        time.sleep(1)


def end_stalled() -> int:
    """Ends the run task, its runner and the game, whose log stopped growing; STALLED."""
    print('no new output for %d minutes: ending the run' % (STALL_SECONDS // 60), flush=True)
    subprocess.run('schtasks /end /tn %s' % TASK, shell=True, capture_output=True)
    subprocess.run(RUNNER_KILL, shell=True, capture_output=True)
    T.stop(T.Instance(1, visible=True))
    return STALLED


def launch(folder: Path, commands: list, task: str = TASK, rights: str = 'LIMITED') -> None:
    """Starts `commands` in the logged-on desktop session through scheduled `task`, its files in `folder`; `rights`
    HIGHEST are an ssh session's, which it takes to remake a task that session made."""
    folder.mkdir(parents=True, exist_ok=True)
    for stale in (folder / 'run.log', folder / 'run.done'):
        stale.unlink(missing_ok=True)
    script = task_script(folder, commands)
    subprocess.run(['schtasks', '/create', '/f', '/tn', task, '/sc', 'once', '/st', '00:00', '/it',
                    '/rl', rights, '/tr', '"%s"' % script], check=True, capture_output=True)
    subprocess.run(['schtasks', '/run', '/tn', task], check=True, capture_output=True)


def start_task(folder: Path, commands: list) -> int:
    """Runs `commands` in the logged-on desktop session (launch) and follows them."""
    launch(folder, commands)
    return follow(folder / 'run.log', folder / 'run.done')


def local_run(mo2: str, profile: str, case_args: list) -> int:
    """Builds the instance and runs the story cases visibly; their exit code."""
    build = module('tools.live.fo4_test_instance', ['build', '--mo2', mo2, '--profile', profile])
    cases = module('tools.live.fo4_story_cases', ['--visible', *case_args])
    return start_task(T.Instance(1, visible=True).profile, [build, cases])


def local_smoke(mo2: str, profile: str) -> int:
    """Builds the instance and runs its smoke checks visibly; their exit code."""
    build = module('tools.live.fo4_test_instance', ['build', '--mo2', mo2, '--profile', profile])
    return start_task(T.Instance(1, visible=True).profile,
                      [build, module('tools.live.fo4_test_instance', ['--visible', 'smoke'])])


def local_queue(name: str) -> int:
    """Starts the queue in temp/test_queue/`name`/jobs.json, its results beside it, under this machine's own settings:
    the stdin JSON's, at HERE; 0.
    See: docs/fork/fo4_story_tests.md#alone
    """
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({**json.load(sys.stdin), 'host': HERE}, indent=2), encoding='utf-8')
    out = REPO / QUEUES / name
    queue = module('tools.live.fo4_test_queue', [str(out / 'jobs.json'), '--out', str(out)])
    launch(REPO / ALONE, [queue], ALONE_TASK, 'HIGHEST')
    print(json.dumps('started %s' % name))
    return 0


def local_follow(offset: int) -> int:
    """Follows the running task's log again from byte `offset`; its exit code."""
    folder = T.Instance(1, visible=True).profile
    return follow(folder / 'run.log', folder / 'run.done', offset)


def local_record(game: str, folder: str, record_args: list) -> int:
    """Records `game` from `folder` on the desktop; the recording's exit code."""
    out = RECORD_DIR / ('%s_timeline.log' % game)
    return start_task(RECORD_DIR, [module('tools.live.source_record',
                                          ['--game', game, '--dir', folder, '--out', str(out), *record_args])])


def smoke_sources(inst: T.Instance, copy: Path) -> list:
    """Files packed for a failed smoke run: its log, shot, sandbox/F4SE logs and crashes since its task began."""
    sources = [(inst.profile / rel, copy / rel) for rel in SMOKE_PATHS]
    sources += [(inst.my_games / rel, copy / 'Documents/My Games/Fallout4' / rel)
                for rel in fo4_evidence.LOGS if rel.startswith('F4SE/')]
    cmd = inst.profile / 'run.cmd'
    began = cmd.stat().st_mtime - 5 if cmd.is_file() else time.time() - 600
    sources += [(p, copy / 'Documents/My Games/Fallout4/F4SE' / p.name)
                for p in inst.my_games.glob(fo4_evidence.CRASH_LOGS) if p.stat().st_mtime >= began]
    return sources


def pack_sources(inst: T.Instance, copy: Path, kind: str) -> list:
    """(src, dst) pairs to stage into `copy` for `pack_logs(kind)`."""
    if kind == 'fo4':
        return [(inst.profile / 'run.log', copy / 'run.log')] + [
            (run, copy / fo4_evidence.FOLDER) for run in fo4_evidence.runs(inst)[-1:]]
    if kind == 'record':
        return [(RECORD_DIR, copy / RECORD_DIR.name)]
    if kind == 'smoke':
        return smoke_sources(inst, copy)
    return ([(inst.profile / rel, copy / rel) for rel in LOG_PATHS]
            + [(run, copy / fo4_evidence.FOLDER) for run in fo4_evidence.runs(inst)[-1:]]
            + [(RECORD_DIR, copy / RECORD_DIR.name)])


def pack_logs(kind: str = 'all') -> int:
    """Writes a copy of the requested log scope (`kind`) to stdout as a tar stream; tar's exit code."""
    inst = T.Instance(1, visible=True)
    copy = inst.path(SNAPSHOT)
    shutil.rmtree(copy, ignore_errors=True)
    copy.mkdir(parents=True)
    for src, dst in pack_sources(inst, copy, kind):
        for path in ([src] if src.is_file() else src.rglob('*')):
            if path.is_file():
                target = dst if path == src else dst / path.relative_to(src)
                target.parent.mkdir(parents=True, exist_ok=True)
                fo4_evidence.keep_end(path, target)
    sys.stdout.flush()
    return subprocess.run([TAR, '-c', '-f', '-', '-C', str(copy), '.'], stdout=sys.stdout.buffer).returncode


# ---------------------------------------------------------------------------
#  Command line
# ---------------------------------------------------------------------------

def add_record_commands(sub) -> None:
    """`record` on this PC and `local-record` on the test machine; options after `--` go to the recorder."""
    sub.add_parser('record').add_argument('--game', choices=RECORDED, default=RECORDED[0])
    local = sub.add_parser('local-record')
    local.add_argument('--game', choices=RECORDED, required=True)
    local.add_argument('--dir', required=True)
    for name in ('record', 'local-record'):
        sub.choices[name].add_argument('case_args', nargs=argparse.REMAINDER)


def parse_args(argv=None):
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='command', required=True)
    setup = sub.add_parser('setup')
    for name in ('host', 'repo', 'mo2'):
        setup.add_argument('--' + name, required=True)
    setup.add_argument('--profile', default='Fallout 3')
    for game in RECORDED:
        setup.add_argument('--' + game, default='', help='the %s install, for `record`' % game)
    for name in ('push', 'run', 'smoke'):
        sub.add_parser(name).add_argument('--profile', default='', help='MO2 profile instead of the saved one')
    sub.choices['run'].add_argument('case_args', nargs=argparse.REMAINDER)
    add_record_commands(sub)
    fetched = sub.add_parser('fetch')
    fetched.add_argument('--out', type=Path, default=REPO / 'temp' / 'laptop_logs')
    fetched.add_argument('--kind', choices=FETCH_KINDS, default='all')
    for name in ('stat', 'remove'):
        sub.add_parser(name).add_argument('--root', type=Path, required=True)
    for name in ('local-run', 'local-smoke'):
        local = sub.add_parser(name)
        local.add_argument('--mo2', required=True)
        local.add_argument('--profile', required=True)
    sub.choices['local-run'].add_argument('case_args', nargs=argparse.REMAINDER)
    sub.add_parser('local-follow').add_argument('--offset', type=int, required=True)
    sub.add_parser('local-queue').add_argument('--name', required=True)
    sub.add_parser('pack-logs').add_argument('--kind', choices=FETCH_KINDS, default='all')
    sub.add_parser('query').add_argument('text', help='a console line for the game a run kept (--keep-on-fail)')
    ask = sub.add_parser('ask', help="one bridge command for the kept game, e.g. ask invoke 'SPECIALMenu editingName'")
    ask.add_argument('cmd')
    ask.add_argument('text', nargs='?', default='')
    sub.add_parser('status')
    sub.add_parser('stop')
    sub.add_parser('local-instance').add_argument('case_args', nargs=argparse.REMAINDER)
    return ap.parse_args(argv)


def save_setup(args) -> int:
    """Saves the test machine's address and folders; 0."""
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({k: getattr(args, k) for k in ('host', 'repo', 'mo2', 'profile', *RECORDED)},
                                 indent=2),
                      encoding='utf-8')
    print('saved %s' % CONFIG)
    return 0


def chosen_profile(args) -> dict:
    """The saved test machine, with `--profile` in place of its profile when given."""
    cfg = load_config()
    return {**cfg, 'profile': args.profile or cfg['profile']}


def main(argv=None) -> int:
    """Runs one command; its exit code."""
    args = parse_args(argv)
    rest = [a for a in getattr(args, 'case_args', []) if a != '--']
    commands = {
        'setup': lambda: save_setup(args),
        'push': lambda: push(chosen_profile(args)),
        'run': lambda: run(chosen_profile(args), rest),
        'smoke': lambda: smoke(chosen_profile(args)),
        'record': lambda: record(load_config(), args.game, rest),
        'fetch': lambda: fetch(load_config(), args.out, args.kind),
        'stat': lambda: stat_command(args.root),
        'remove': lambda: remove_command(args.root),
        'local-run': lambda: local_run(args.mo2, args.profile, rest),
        'local-smoke': lambda: local_smoke(args.mo2, args.profile),
        'local-follow': lambda: local_follow(args.offset),
        'local-queue': lambda: local_queue(args.name),
        'local-record': lambda: local_record(args.game, args.dir, rest),
        'pack-logs': lambda: pack_logs(args.kind),
        'query': lambda: instance(load_config(), ['console', args.text]),
        'ask': lambda: instance(load_config(), ['request', args.cmd, args.text]),
        'status': lambda: instance(load_config(), ['status']),
        'stop': lambda: stop(load_config()),
        'local-instance': lambda: T.main(['--visible', *rest]),
    }
    return commands[args.command]()


if __name__ == '__main__':
    sys.exit(main())
