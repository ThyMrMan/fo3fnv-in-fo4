"""Every weapon's hold checked: convert, pose and measure each, worst first, as a table, a TSV and pictures.

See: docs/fork/fo4_gun_hold_viewer.md#run
"""

import collections
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fo4_import.app.hold import measure
from fo4_import.app.hold.figure import Rig
from fo4_import.app.hold.session import Session
from fo4_import.app.hold.trial import Trial, Workshop, converted
from fo4_import.app.preview.materials import Materials
from fo4_import.app.preview.render import Camera, render_image

#: What a worker process keeps: its Workshop (None: trials on disk are used), files and rig.
_STATE = {}
#: Where the pictures look from, and their size in pixels (first person: from the player's eyes, 16:9).
VIEW, SIZE = Camera(yaw=70.0, pitch=5.0, zoom=2.6), (800, 800)
WIDE_SIZE = 960, 540
HEADER = ('gun', 'template', 'clips', 'flagged', *measure.KINDS, 'worst', 'worst clip')


def start(export: Path, out: Path, make_files, convert: bool) -> None:
    """Set up a worker: the files `make_files()` opens, a Workshop to `convert`."""
    _STATE['files'], _STATE['out'] = make_files(), out
    _STATE['rig'] = Rig(_STATE['files'])
    _STATE['shop'] = Workshop(export, out) if convert else None


def row(trial: Trial, actor: str, sex: str) -> tuple:
    """(trial's HEADER row, [(clip, source, warnings)]) as `actor` holds it on `sex`'s body."""
    session = Session(_STATE['files'], _STATE['rig'], trial, actor, sex)
    found = session.worst_first()
    counts = collections.Counter(kind for _, each in found for kind in {w[0] for w in each})
    worst, clip = max(((w, c) for c, each in found for w in each), key=lambda x: x[0][1], default=(('', 0.0, ''), ''))
    cells = (trial.gun, trial.template, len(session.clips), len(found), *(counts[k] for k in measure.KINDS), worst[2], clip)
    return cells, [(c, session.clips[c][1], each) for c, each in found]


def one(job: tuple) -> 'tuple | None':
    """row() of `job` (weapon record, how it converts, actor, sex), converted first; None when it does not convert."""
    rec, only, actor, sex = job
    shop = _STATE['shop']
    trial = shop.trial(rec, only) if shop else Trial.load(_STATE['out'], rec['EditorID'])
    return None if trial is None else row(trial, actor, sex)


def rows(args, make_files) -> list:
    """Every named (or every) weapon's row(), the most flagged clips first, printed as they come."""
    jobs = [(rec, only, args.actor, args.sex) for rec, only in converted(args.export, args.guns, args.kind)]
    out, setup = [], (args.export, args.out, make_files, not args.kept)
    with ProcessPoolExecutor(max(1, min(args.workers, len(jobs))), initializer=start, initargs=setup) as pool:
        for (rec, *_), made in zip(jobs, pool.map(one, jobs)):
            print(f'{rec["EditorID"]}: ' + ('does not convert' if made is None else
                                            f'{made[0][3]} of {made[0][2]} clips flagged; {made[0][-2]}'), flush=True)
            out += [made] if made else []
    return sorted(out, key=lambda r: -r[0][3])


def write(found: list, path: Path) -> None:
    """Write `found` (rows) as TSV: the guns, then every flagged clip."""
    with path.open('w', newline='', encoding='utf-8') as f:
        table = csv.writer(f, delimiter='\t')
        table.writerow(HEADER)
        table.writerows(cells for cells, _ in found)
        table.writerow(())
        table.writerow(('gun', 'clip', 'source', 'warnings'))
        for cells, clips in found:
            table.writerows((cells[0], clip, source, '; '.join(w[2] for w in each)) for clip, source, each in clips)


def picture(session: Session, materials: Materials, clip: str, shown: tuple, path: Path) -> bool:
    """Render the first frame of `clip` (`shown`: (IK, FO4's own)) to `path`; whether the clip reads."""
    if session.show(clip, 0, *shown) is None:
        return False
    parts = session.figure.parts()
    path.parent.mkdir(parents=True, exist_ok=True)
    eye = session.eye(clip, shown[1])
    size = WIDE_SIZE if eye else SIZE
    render_image(parts, [materials.surface(p) for p in parts], size, eye or VIEW).save(path)
    return True


def pictures(found: list, args, files, rig: Rig) -> None:
    """Under --png, our worst --shots clips of each gun of `found` beside FO4's own."""
    materials = Materials(files)
    for cells, clips in found:
        session = Session(files, rig, Trial.load(args.out, cells[0]), args.actor, args.sex)
        for clip, _, _ in clips[:args.shots]:
            for vanilla in (False, True):
                name = f'{cells[0]}_{clip}{"_fo4" if vanilla else ""}.png'
                picture(session, materials, clip, (args.ik, vanilla), args.png / name)
