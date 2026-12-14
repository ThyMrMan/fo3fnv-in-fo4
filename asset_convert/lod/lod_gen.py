"""Running LODGenx64 on an input file, which bakes a worldspace's object LOD tiles.

A model LODGen cannot read kills its whole run, so that model is taken out of
the input and the run tried again.

See: docs/commentary/asset_convert_terrain.md#lodgen-nullreference-retry
"""

import re as _re
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

from asset_convert import paths

sys.path.insert(0, str(paths.REPO))
from core.unattended import run_unattended
from core.subprocess_flags import windows_cmd

#: LODGen 3.0.36.0; 2.2.0.0 let one bad model kill the process. See run_lodgen().
LODGEN_EXE = paths.LODGEN


# ---------------------------------------------------------------------------
# LOD mesh resolution helpers
# ---------------------------------------------------------------------------


#: Min OBND dimension (units) to reach the level-8 ring; level 4 has no gate.
LOD8_MIN_SIZE = 800.0

#: Same for level 16, the ring the WORLD MAP renders.
LOD16_MIN_SIZE = 1200.0


# ---------------------------------------------------------------------------
# Running LODGen
# ---------------------------------------------------------------------------


_LODGEN_ERR_RE = _re.compile(r'Error processing (\S+)')

#: One line per finished tile; counting them detects a run that died partway.
_LODGEN_TILE_RE = _re.compile(r'Finished LOD level \d+ coord ')

#: The one fault 3.x does not catch per object — it unwinds the whole run.
_LODGEN_FATAL = 'NullReferenceException'


def run_lodgen(lodgen_input: Path, output_dir: Path, timeout: 'float | None' = None) -> bool:
    """Invoke LODGen to bake the worldspace's object-LOD .bto tiles.

    Success is judged by tiles produced, never the exit code (3.x returns
    nonzero when any object failed). A run killed by `NullReferenceException`
    is retried without the faulting models; False means the bake is still
    incomplete, or a run took over `timeout` seconds (None: no limit) and was
    killed.
    See: docs/commentary/asset_convert_terrain.md#lodgen-nullreference-retry
    See: docs/fork/fo4_pipeline.md#lodgen-unattended
    """
    if not LODGEN_EXE.exists():
        print(f"  ERROR: LODGen not found at {LODGEN_EXE}")
        return False

    banned: set = set()
    for attempt in range(_LODGEN_MAX_ATTEMPTS):
        out, code, timed_out = _invoke_lodgen(lodgen_input, timeout)
        if timed_out:
            print(f"  ERROR: LODGen ran past {timeout:.0f} s and was killed; object LOD not written")
            return False
        skipped = sorted(set(_LODGEN_ERR_RE.findall(out)))
        if skipped:
            print(f"  WARNING: LODGen could not process {len(skipped)} "
                  f"model(s); they have no distant LOD and will pop in at "
                  f"load distance: {', '.join(skipped)}")

        fatal = [e for e in skipped if e not in banned]
        if _LODGEN_FATAL not in out or not fatal:
            break
        banned |= set(fatal)
        print(f"  LODGen died on {_LODGEN_FATAL} after "
              f"{len(_LODGEN_TILE_RE.findall(out))} tile(s) — every later tile "
              f"was lost. Re-running without {', '.join(fatal)} "
              f"(attempt {attempt + 2}).")
        if not _drop_lodgen_refs(lodgen_input, banned):
            break

    tiles = _lodgen_output_dir(lodgen_input)
    baked = len(list(tiles.glob('*.bto'))) if tiles else 0
    if not baked:
        print(f"  WARNING: LODGen produced no .bto tiles (exit code {code})")
        return False
    if banned and _LODGEN_FATAL in out:
        print(f"  WARNING: LODGen still died after excluding {len(banned)} "
              f"model(s); object LOD is INCOMPLETE ({baked} tiles).")
        return False
    return True


#: Bounds a pathological input; a clean run never retries at all.
_LODGEN_MAX_ATTEMPTS = 4


def _invoke_lodgen(lodgen_input: Path, timeout: 'float | None'):
    """Run LODGen once, unattended (run_unattended); (combined stdout+stderr, exit code, timed out).

    PathOutput is embedded in the input file, so LODGen reads it from there.
    Output is streamed, not captured: a bake runs for minutes.
    See: docs/commentary/asset_convert_terrain.md#lodgen-output-must-stream
    """
    cmd = [
        str(LODGEN_EXE),
        str(lodgen_input),
        "--dontFixTangents",
        "--removeUnseenFaces",
    ]
    print(f"  Running: {' '.join(cmd)}")
    return run_unattended(windows_cmd(cmd), timeout, cwd=str(LODGEN_EXE.parent))


def _drop_lodgen_refs(lodgen_input: Path, banned: set) -> bool:
    """Rewrite the input without `banned` EditorIDs. True if anything changed.

    A reference row is the 9 REFR fields followed by `base_entry`, so the base
    record's EditorID — which is the name LODGen prints in its error — sits at
    index 9. Header lines carry no tab and are copied through untouched.
    """
    try:
        text = lodgen_input.read_text(encoding='utf-8', errors='replace')
    except OSError:
        return False
    lines = text.splitlines()
    kept = [ln for ln in lines
            if len(ln.split('\t')) <= _LODGEN_EDID_FIELD
            or ln.split('\t')[_LODGEN_EDID_FIELD] not in banned]
    if len(kept) == len(lines):
        return False
    try:
        lodgen_input.write_text('\n'.join(kept) + '\n', encoding='utf-8')
    except OSError:
        return False
    return True


#: Index of the base EditorID in a LODGen reference row (9 REFR fields first).
_LODGEN_EDID_FIELD = 9


def _lodgen_output_dir(lodgen_input: Path):
    """The PathOutput directory declared in a LODGen input file."""
    try:
        for line in lodgen_input.read_text(encoding='utf-8',
                                           errors='replace').splitlines():
            if line.startswith('PathOutput='):
                return Path(line.split('=', 1)[1].strip())
            if '\t' in line:  # reference rows follow the header
                break
    except OSError:
        pass
    return None
