"""FO3/FNV packages their end idle holds on Fallout 4, and how long.

Both engines keep a finished Must Complete package that has an end idle until
the idle is over. FO3/FNV see it end; Fallout 4 never does, so the package's
OnEnd fragment waits the idle's length, then re-evaluates the actor.

See: docs/fork/fo4_pipeline.md#end-idle-hold
"""

from fo4_import.nif import fnv_file
from fo4_import.pipeline.export_index import asset_root, export_records
from pyffi.formats.nif import NifFormat
from record_convert.packages.scripts_falloutnv import DIALOGUE_TYPE

#: FNV general flag Must Reach Location, which FO4's re-pick ignores, and Must Complete, which holds a Travel alike.
MUST_REACH, MUST_COMPLETE = 0x2, 0x4
#: The key with_end_seconds adds to a held package's record.
END_SECONDS = 'EndIdleSeconds'
#: FNV IDLE LoopMax of an idle that plays until something stops it.
FOREVER = 255


def minutes(rec: dict) -> int:
    """`rec`'s duration; 60 for a set hour with none, which FO4 never runs.
    See: docs/fork/fo4_pipeline.md#package-holds
    """
    return (int(rec.get('PSDT.Duration', 0)) or int(rec.get('PSDT.Time', -1)) != -1) * 60


def reaches(rec: dict) -> bool:
    """Whether FNV package `rec` is held until it arrives, with no duration.
    See: docs/fork/fo4_pipeline.md#package-holds
    """
    flags = int(rec.get('PKDT.Flags', 0) or 0)
    return bool(rec.get('PKDT.Type') != DIALOGUE_TYPE and flags & MUST_REACH and not minutes(rec))


def holds_end(rec: dict) -> bool:
    """Whether the FO4 copy of FNV package `rec`, finished, waits for its end idle.
    See: docs/fork/fo4_pipeline.md#end-idle-hold
    """
    complete = int(rec.get('PKDT.Flags', 0) or 0) & MUST_COMPLETE and not minutes(rec)
    return bool(int(rec.get('OnEnd.Idle') or '0', 16) and rec.get('PKDT.Type') != DIALOGUE_TYPE
                and (complete or reaches(rec)))


def idle_seconds(idle: dict, meshes) -> float:
    """How long FNV idle `idle` plays, from its clip under `meshes`; 0 when it plays forever or has no clip."""
    loops, clip = int(idle.get('DATA.LoopMax', 0) or 0), meshes / idle.get('Model.MODL', '').replace('\\', '/')
    if loops == FOREVER or not clip.is_file():
        return 0.0
    ends = [r.stop_time - r.start_time for r in fnv_file.read(clip).roots if isinstance(r, NifFormat.NiControllerSequence)]
    return round(max(ends, default=0.0) * max(loops, 1), 2)


def with_end_seconds(packages, export_dir) -> list:
    """`packages`, each that holds_end and whose idle plays a set time with END_SECONDS, that time."""
    if not export_dir or not any(map(holds_end, packages)):
        return list(packages)
    idles = {r['FormID'].upper(): r for r in export_records(export_dir, 'IDLE')}
    meshes = asset_root(export_dir, 'meshes')
    return [{**rec, END_SECONDS: idle_seconds(idles.get(rec['OnEnd.Idle'].upper(), {}), meshes)} if holds_end(rec) else rec
            for rec in packages]
