"""Record Fallout 3 or New Vegas itself playing a stretch, as the story runs' answer key.

    python -m tools.live.source_record --game fallout3 --dir "C:\\Program Files\\GOG Galaxy\\Games\\Fallout 3" \\
        --seconds 240 --menu "coc Vault101d" --cell "startquest CG00;setstage CG00 0" --until "stage\\|CG00\\|[^|]*\\|10$"
    python -m tools.live.source_record --game falloutnv --dir "...\\Fallout New Vegas" --menu "coc GSDocMitchellHouse"
    python -m tools.live.source_record --game falloutnv --dir ... --case tests/story/fnv_opening --set SEX=male --repeat 2

Installs SourceRecorder.dll into the game's script extender plugin folder, starts the game
with FOSE or NVSE and the recorder's settings, prints the timeline as it grows, and closes
the game when `--until` matches a line, `--case`'s cases have all run, or `--seconds` pass.
Beside the timeline it writes
`<timeline>.run.json`: what made the run (exe, extender, recorder, plugins by size and CRC)
and its settings. Needs Fallout 3 1.7.0.3 with FOSE 1.3 beta 2 (FOSE refuses Steam's
1.7.0.4), or New Vegas 1.4.0.525 with xNVSE.

See: docs/fork/fo4_source_recording_plan.md#format
"""
import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zlib
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from tools.live import source_case

REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / 'tes_runtime' / 'source_test' / 'bin' / 'SourceRecorder.dll'
#: The timeline schema the recorder writes (recorder.h kSchema).
SCHEMA = 4
#: The line the case driver writes once every case has run.
CASES_DONE = r'^\d+\|cases\|'
#: The driver's line for a case that failed.
CASE_FAILED = r'^\d+\|case\|[^|]+\|failed\|'
#: Earlier recorder builds that must not load beside this one.
STALE = ('F3Recorder.dll',)
#: Seconds the recorder has to write its first line before the run is called failed.
START_SECONDS = 120
#: A running game writes its clock every second, so a timeline this long unchanged at the end means it stopped.
QUIET_SECONDS = 20


@dataclass(frozen=True)
class Game:
    """Where one original game keeps its exe, its extender's loader and plugin folder."""
    exe: str
    loader: str
    plugins: str
    #: The extender DLL an exe names when it loads the extender itself.
    xse_dll: bytes
    #: The Steam app id a Steam copy needs in steam_appid.txt to run outside Steam ('' when none).
    steam_app: str = ''


GAMES = {
    'fallout3': Game('Fallout3.exe', 'fose_loader.exe', 'Data/FOSE/Plugins', b'fose_1_7.dll'),
    'falloutnv': Game('FalloutNV.exe', 'nvse_loader.exe', 'Data/NVSE/Plugins', b'nvse_1_4.dll', '22380'),
}
GAMES['ttw'] = GAMES['falloutnv']
#: Fallout.ini values a game's runs need, by (section, key); TTW and plain New Vegas share one Fallout.ini.
INI_VALUES = {
    'falloutnv': {('General', 'SCharGenQuest'): '00102037', ('BackgroundLoad', 'bBackgroundLoadLipFiles'): '0'},
    'ttw': {('General', 'SCharGenQuest'): '001FFFF8', ('BackgroundLoad', 'bBackgroundLoadLipFiles'): '1'},
}
#: CSIDL_PERSONAL: the Documents folder, wherever OneDrive moved it.
DOCUMENTS = 5


def documents() -> Path:
    """The user's Documents folder as Windows resolves it."""
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, DOCUMENTS, None, 0, buf)
    return Path(buf.value)


def set_ini(path: Path, values: dict, add: bool) -> None:
    """Gives each (section, key) of `values` its value in an INI file, keeping the file's read-only flag. A key
    missing from its section is added only when `add`; a file that doesn't exist is left alone.
    See: docs/fork/fo4_source_recording_plan.md#ttw-setup
    """
    if not path.is_file():
        return
    lines, section, done = path.read_text(encoding='latin-1').splitlines(), '', set()
    for i, line in enumerate(lines):
        head = re.match(r'\s*\[([^\]]+)\]', line)
        section = head[1].lower() if head else section
        key = line.split('=', 1)[0].strip().lower()
        hit = next((k for k in values if (k[0].lower(), k[1].lower()) == (section, key) and k not in done), None)
        if hit and '=' in line:
            lines[i] = '%s=%s' % (line.split('=', 1)[0], values[hit])
            done.add(hit)
    for sec, key in [k for k in values if add and k not in done]:
        at = next((i for i, x in enumerate(lines) if x.strip().lower() == '[%s]' % sec.lower()), None)
        if at is None:
            lines.append('[%s]' % sec)
            at = len(lines) - 1
        lines.insert(at + 1, '%s=%s' % (key, values[(sec, key)]))
    mode = path.stat().st_mode
    path.chmod(mode | 0o200)
    path.write_text('\r\n'.join(lines) + '\r\n', encoding='latin-1', newline='')
    path.chmod(mode)


def apply_ini(game: str, folder: 'Path | None' = None) -> None:
    """Writes the game's INI_VALUES into Fallout.ini (adding missing keys) and FalloutPrefs.ini (existing keys)."""
    values = INI_VALUES.get(game)
    if values:
        folder = folder or documents() / 'My Games' / 'FalloutNV'
        set_ini(folder / 'Fallout.ini', values, add=True)
        set_ini(folder / 'FalloutPrefs.ini', values, add=False)


def install(game: Game, folder: Path) -> None:
    """Copies the recorder into the game's extender plugin folder, removing earlier builds, and gives a Steam copy
    its steam_appid.txt so it runs as started instead of quitting to restart through Steam.
    See: docs/fork/fo4_story_tests.md#source-recorder
    """
    plugins = folder / game.plugins
    plugins.mkdir(parents=True, exist_ok=True)
    for name in STALE:
        (plugins / name).unlink(missing_ok=True)
    shutil.copy2(PLUGIN, plugins / PLUGIN.name)
    app_id = folder / 'steam_appid.txt'
    if game.steam_app and (folder / 'steam_api.dll').is_file() and not app_id.is_file():
        app_id.write_text(game.steam_app, encoding='ascii')


def launcher(game: Game, folder: Path) -> Path:
    """The game's exe when it loads its extender itself, else the extender's loader."""
    exe = folder / game.exe
    return exe if game.xse_dll in exe.read_bytes() else folder / game.loader


def launch(game: Game, folder: Path, out: Path, menu: str, cell: str, skip: str = '', answer: bool = True,
           cases: 'Path | None' = None) -> None:
    """Starts the game with its extender and the recorder writing to `out`, running `cases`' steps if given."""
    env = dict(os.environ, SOURCE_RECORD=str(out), SOURCE_RECORD_MENU=menu, SOURCE_RECORD_CELL=cell,
               SOURCE_RECORD_SKIP=skip, **({'SOURCE_RECORD_ANSWER': '1'} if answer else {}),
               **({'SOURCE_RECORD_CASE': str(cases)} if cases else {}),
               **({'SteamAppId': game.steam_app, 'SteamGameId': game.steam_app} if game.steam_app else {}))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    subprocess.Popen([str(launcher(game, folder))], cwd=folder, env=env)


def stop(game: Game) -> None:
    """Closes the game."""
    subprocess.run(['taskkill', '/im', game.exe, '/f'], capture_output=True)


def follow(out: Path, seconds: float, until) -> tuple:
    """Prints the timeline as it grows; (lines, matched) once `until` matches or time is up."""
    lines, offset, start, matched = [], 0, time.time(), False
    while not matched and time.time() - start < seconds:
        if not lines and time.time() - start > START_SECONDS:
            break
        if out.is_file():
            with open(out, 'rb') as f:
                f.seek(offset)
                chunk = f.read()
            text = chunk[:chunk.rfind(b'\n') + 1]
            offset += len(text)
            for line in text.decode('utf-8', 'replace').splitlines():
                print(line, flush=True)
                lines.append(line)
                matched = matched or bool(until and until.search(line))
        time.sleep(0.5)
    return lines, matched


def summary(lines: list) -> str:
    """How many of each kind of line, and every fault."""
    kinds = Counter(line.split('|')[1] for line in lines if line.count('|') >= 1)
    faults = [line for line in lines if '|fault|' in line]
    return 'kinds: %s\n%s' % (dict(sorted(kinds.items())), '\n'.join(faults) or 'no faults')


def file_facts(path: Path, crc: bool = False) -> dict:
    """A file's name, size and SHA-1 (or CRC-32, as plugin lists give it), or just its name when missing."""
    if not path.is_file():
        return {'name': path.name}
    digest, value = hashlib.sha1(), 0
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            if crc:
                value = zlib.crc32(block, value)
            else:
                digest.update(block)
    key, text = ('crc32', '%08X' % value) if crc else ('sha1', digest.hexdigest())
    return {'name': path.name, 'size': path.stat().st_size, key: text}


def run_header(args, lines: list) -> dict:
    """What made this run and how it was set up, from the install and the timeline's `start` and `mod` lines.
    See: docs/fork/fo4_source_recording_plan.md#format
    """
    game, folder = GAMES[args.game], args.dir
    fields = [line.split('|') for line in lines]
    start = next((f[2:] for f in fields if len(f) > 2 and f[1] == 'start'), [])
    return {
        'schema': SCHEMA, 'game': args.game, 'recorded': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'runtime': start[1:], 'exe': file_facts(folder / game.exe),
        'extender': file_facts(folder / game.xse_dll.decode()), 'recorder': file_facts(PLUGIN),
        'plugins': [dict(index=f[2], **file_facts(folder / 'Data' / f[3], crc=True))
                    for f in fields if len(f) > 3 and f[1] == 'mod'],
        'settings': {'menu': args.menu, 'cell': args.cell, 'until': args.until, 'seconds': args.seconds,
                     'case': [str(p) for p in args.case], 'set': args.set, 'from': args.first, 'to': args.last},
    }


def case_file(args, out: Path) -> 'Path | None':
    """The driver's step file for `--case`: a `.srcase` as given, else the Fallout 4 cases converted beside `out`."""
    paths = [p if p.is_absolute() else REPO / p for p in args.case]
    if not paths:
        return None
    if len(paths) == 1 and paths[0].suffix == '.srcase':
        return paths[0]
    values = dict(v.split('=', 1) for v in args.set)
    return source_case.write(paths, args.game, values, out.with_suffix('.srcase'), first=args.first, last=args.last)


def stop_at(args, cases: 'Path | None') -> str:
    """The line ending a run: `--until`, else the cases' end or a failed one."""
    if args.until or not cases:
        return args.until
    return CASES_DONE if args.keep_going else '%s|%s' % (CASES_DONE, CASE_FAILED)


def run_once(args, out: Path, cases: 'Path | None') -> int:
    """One recording into `out`; 0 when the recorder ran, `--until` (or, with cases, their end) was reached and
    no case failed."""
    game = GAMES[args.game]
    apply_ini(args.game)
    launch(game, args.dir, out, args.menu, args.cell, args.skip, not args.keep_messages, cases)
    pattern = stop_at(args, cases)
    until = re.compile(pattern) if pattern else None
    try:
        lines, matched = follow(out, args.seconds, until)
    finally:
        stop(game)
    if not lines:
        print('the recorder wrote nothing: is the game at the version its extender supports?')
        return 1
    if not matched and time.time() - out.stat().st_mtime > QUIET_SECONDS:
        print('the timeline went quiet %d s before the end: a game paused in the background? '
              'It needs bAlwaysActive=1 and a window. See: docs/fork/fo4_story_tests.md#recorder-schema-2' % QUIET_SECONDS)
    header = out.with_name(out.name + '.run.json')
    header.write_text(json.dumps(run_header(args, lines), indent=1), encoding='utf-8')
    print(summary(lines))
    failed = any(re.search(CASE_FAILED, line) for line in lines)
    return 0 if (matched or not until) and not failed else 1


def record(args) -> int:
    """Installs, then records `--repeat` times (`<timeline>`, `<timeline>_2`, ...); the worst exit code."""
    out = args.out or REPO / 'temp' / 'source_record' / ('%s_timeline.log' % args.game)
    install(GAMES[args.game], args.dir)
    cases = case_file(args, out)
    runs = [out] + [out.with_name('%s_%d%s' % (out.stem, n, out.suffix)) for n in range(2, args.repeat + 1)]
    return max(run_once(args, run, cases) for run in runs)


def parse_args(argv=None):
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--game', choices=sorted(GAMES), required=True)
    ap.add_argument('--dir', type=Path, required=True, help="the game's install folder")
    ap.add_argument('--out', type=Path, help='the timeline (default: temp/source_record/<game>_timeline.log)')
    ap.add_argument('--seconds', type=float, default=300)
    ap.add_argument('--menu', default='', help="console lines, ';'-separated, run at the main menu")
    ap.add_argument('--cell', default='', help='console lines run once the player is first in a cell')
    ap.add_argument('--until', default='', help='a regex: stop when a timeline line matches')
    ap.add_argument('--skip', default='', help='New Vegas: "events" and/or "lines" leaves that part out')
    ap.add_argument('--keep-messages', action='store_true',
                    help='New Vegas: leave message boxes for a player instead of pressing Enter on them')
    ap.add_argument('--case', type=Path, nargs='*', default=[],
                    help='Fallout 4 story case files or folders (converted with source_case), or one .srcase')
    ap.add_argument('--set', action='append', default=[], help='NAME=value for ${NAME} in the cases')
    ap.add_argument('--from', dest='first', default='', help='start at this case, loading the save before it')
    ap.add_argument('--to', dest='last', default='', help='stop after this case')
    ap.add_argument('--keep-going', action='store_true', help='after a failing case, run the rest')
    ap.add_argument('--repeat', type=int, default=1, help='record the run this many times')
    return ap.parse_args(argv)


if __name__ == '__main__':
    sys.exit(record(parse_args()))
