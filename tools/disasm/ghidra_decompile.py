"""Decompile Fallout3.exe or Fallout4.exe functions to C with a headless Ghidra project analyzed once.

    python tools/disasm/ghidra_decompile.py --game fo3 --import          # one-time import and analysis
    python tools/disasm/ghidra_decompile.py --game fo3 0x7f1ce0 0x6f5b50
    python tools/disasm/ghidra_decompile.py --game fo4 --rva 0xcc0a25

Ghidra and its JDK live outside the repo: GHIDRA_HOME, JAVA_HOME and GHIDRA_PROJECTS (default under D:/Tools).
See: docs/reference/python_tools.md#ghidra-decompile
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.subprocess_flags import POPEN_FLAGS

#: Per game: Ghidra program name, exe path and image base.
GAMES = {
    'fo3': ('Fallout3.exe', r'D:\SteamLibrary\steamapps\common\Fallout 3 goty\Fallout3.exe', 0x400000),
    'fo4': ('Fallout4.exe.unpacked.exe', r'D:\SteamLibrary\steamapps\common\Fallout 4\Fallout4.exe.unpacked.exe',
            0x140000000),
}
#: Project names inside GHIDRA_PROJECTS.
PROJECTS = {'fo3': 'Fallout3', 'fo4': 'Fallout4'}
#: Our Ghidra scripts (DecompileAt, DisableAddressTables).
SCRIPTS = Path(__file__).parent / 'ghidra'
#: Tries, 3 s apart, while another headless run holds the project lock.
LOCK_RETRIES = 40


def headless(game, *args, quiet=False):
    """Run analyzeHeadless on `game`'s project with `args`, waiting while another run holds the project lock.

    Ghidra's log shows unless `quiet` and the run succeeds. Returns the exit code.
    """
    home = os.environ.get('GHIDRA_HOME', r'D:\Tools\ghidra_12.2_PUBLIC')
    env = dict(os.environ, JAVA_HOME=os.environ.get('JAVA_HOME', r'D:\Tools\jdk-25.0.5.1+2'),
               JAVA_TOOL_OPTIONS=r'-Dapplication.settingsdir=D:\Tools\ghidra_settings',
               GHIDRA_HEADLESS_MAXMEM=os.environ.get('GHIDRA_HEADLESS_MAXMEM', '6G'))
    projects = os.environ.get('GHIDRA_PROJECTS', r'D:\Tools\ghidra_projects')
    cmd = [os.path.join(home, 'support', 'analyzeHeadless.bat'), projects, PROJECTS[game], *args]
    for _ in range(LOCK_RETRIES):
        run = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False,
                             **POPEN_FLAGS)
        if 'Unable to lock project' not in run.stdout:
            break
        time.sleep(3)
    if not quiet or run.returncode:
        print(run.stdout, run.stderr, file=sys.stderr)
    return run.returncode


def decompile(game, addresses):
    """C for the functions containing each VA, as one string."""
    out = Path(tempfile.mkdtemp()) / 'decompiled.c'
    headless(game, '-process', GAMES[game][0], '-noanalysis', '-readOnly',
             '-scriptPath', str(SCRIPTS), '-postScript', 'DecompileAt.java',
             str(out), *(f'{a:#x}' for a in addresses), quiet=True)
    return out.read_text(encoding='utf-8') if out.exists() else ''


def main():
    """Parse the command line; import the exe or print the decompiled functions."""
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', choices=GAMES, required=True)
    ap.add_argument('--import', dest='do_import', action='store_true', help='import and analyze the exe once')
    ap.add_argument('--rva', action='store_true', help='addresses are RVAs; add the image base')
    ap.add_argument('addresses', nargs='*')
    a = ap.parse_args()
    if a.do_import:
        sys.exit(headless(a.game, '-import', GAMES[a.game][1], '-overwrite', '-scriptPath', str(SCRIPTS),
                          '-preScript', 'DisableAddressTables.java'))
    base = GAMES[a.game][2] if a.rva else 0
    sys.stdout.reconfigure(encoding="utf-8")
    print(decompile(a.game, [int(x, 16) + base for x in a.addresses]))


if __name__ == '__main__':
    main()
