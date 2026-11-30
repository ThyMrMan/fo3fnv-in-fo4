"""Every own-rig creature checked: convert, pose and compare each body and clip with FNV's, as a table, a TSV and pictures.

See: docs/fork/fo4_creature_viewer.md#run
"""

import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fo4_import.app.creature import measure
from fo4_import.app.creature.session import SIDES, Session
from fo4_import.app.creature.trial import Trial, Workshop
from fo4_import.app.hold.figure import Trials
from fo4_import.app.preview.materials import Materials
from fo4_import.app.preview.render import Camera, render_image

#: What a worker process keeps: its Workshop (None: trials on disk are used) and where it reads.
_STATE = {}
#: Where the pictures look from (a little right of ahead), and their size in pixels.
VIEW, SIZE = Camera(yaw=70.0, pitch=8.0, zoom=1.9), (1200, 800)
#: The clips a second body's skin is compared in.
POSES = ('CombatIdle', 'AttackPower', 'RunForward')
HEADER = ('project', 'body', 'clips', 'flagged', *measure.KINDS, *measure.RIG_KINDS, 'worst')


def start(export: Path, out: Path, dirs: tuple, convert: bool) -> None:
    """Set up a worker over `export` and trial folder `out`."""
    _STATE.update(export=export, out=out, dirs=dirs, shop=Workshop(export, out) if convert else None)
    _STATE['rigs'] = _STATE['shop'].projects() if convert else {}


def checked(session: Session, clips: bool) -> list:
    """[(clip role or '' for the rig, warnings)] of the flagged; a second body's clips are its first's (`clips` False:
    only their skins are compared)."""
    materials = Materials(session.files)
    found = [('', measure.rig_warnings(session, materials))]
    if clips:
        found += [(role, measure.warnings(session, role)) for role in session.trial.clips]
    else:
        found += [(role, measure.body(session, role)) for role in POSES if role in session.trial.clips]
    return [f for f in found if f[1]]


def row(project: str, body: str, found: list, count: int) -> tuple:
    """The HEADER row of `project`'s `body` with `found` flagged of `count` clips."""
    kinds = [kind for _, each in found for kind in {w[0] for w in each}]
    words = next((f'{role or "rig"}: {w[2]}' for role, each in found for w in each), '')
    return (project, body, count, sum(1 for role, _ in found if role),
            *(kinds.count(k) for k in (*measure.KINDS, *measure.RIG_KINDS)), words)


def one(project: str) -> tuple:
    """([(row(), flagged)] per body of `project`, its Trial), converted first; the error's words for a failed one."""
    out, shop = _STATE['out'], _STATE['shop']
    try:
        trial = shop.trial(_STATE['rigs'][project]) if shop else Trial.load(out, project)
        made, files = [], Trials(out, _STATE['dirs'])
        for i, body in enumerate(trial.bodies):
            found = checked(Session(files, _STATE['export'], trial, body), i == 0)
            made.append((row(project, body, found, len(trial.clips)), found))
        return made, trial
    except (ValueError, KeyError, IndexError, OSError, RuntimeError, AttributeError) as error:
        return [], f'{type(error).__name__}: {error}'


def names(args) -> list:
    """The projects to check: the named ones, else every one of the export (the kept trials' with --kept)."""
    if args.creatures:
        return args.creatures
    if args.kept:
        return sorted(p.name.split('.')[0] for p in args.out.glob('*.creature.json'))
    return sorted(Workshop(args.export, args.out).projects())


def rows(args) -> list:
    """[(project, its bodies' (row, flagged), its Trial or an error)], printed as they come."""
    jobs, out = names(args), []
    setup = (args.export, args.out, tuple(args.dirs), not args.kept)
    with ProcessPoolExecutor(max(1, min(args.workers, len(jobs))), initializer=start, initargs=setup) as pool:
        for project, (made, trial) in zip(jobs, pool.map(one, jobs)):
            for cells, _ in made:
                print(f'{project} {cells[1]}: {cells[3]} of {cells[2]} clips flagged; {cells[-1]}', flush=True)
            if not made:
                print(f'{project}: {trial if isinstance(trial, str) else "no body"}', flush=True)
            out.append((project, made, trial))
    return out


def write(found: list, path: Path) -> None:
    """Write `found` (rows()) as TSV: the bodies, every flagged clip, then the FNV clips nothing plays."""
    with path.open('w', newline='', encoding='utf-8') as f:
        table = csv.writer(f, delimiter='\t')
        table.writerow(HEADER)
        table.writerows(cells for _, made, _ in found for cells, _ in made)
        table.writerows([(), ('project', 'body', 'clip', 'warnings')])
        for project, made, _ in found:
            table.writerows((project, cells[1], role or '(rig)', '; '.join(f'{w[0]}: {w[2]}' for w in each))
                            for cells, flagged in made for role, each in flagged)
        table.writerows([(), ('project', 'FNV group', 'clips not played')])
        table.writerows((project, group, ', '.join(clips)) for project, _, trial in found
                        if isinstance(trial, Trial) for group, clips in sorted(trial.unused.items()))


def picture(session: Session, role: str, frame: int, path: Path, sides: str = SIDES[0]) -> None:
    """Render `frame` of `role` (`sides`) to `path`."""
    parts = session.show(role, frame, sides)
    path.parent.mkdir(parents=True, exist_ok=True)
    render_image(parts, session.surfaces(parts, Materials(session.files)), SIZE, VIEW).save(path)


def pictures(found: list, args) -> None:
    """Under --png, each body at rest and its first --shots flagged clips' middle frames, ours left, FNV's right."""
    for project, made, trial in found:
        for cells, flagged in made:
            session = Session(Trials(args.out, tuple(args.dirs)), args.export, trial, cells[1])
            roles = [role for role, _ in flagged if role and session.clip(role)][:args.shots]
            for role in ['Idle', *roles]:
                middle = session.clip(role)[0].count // 2 if session.clip(role) else 0
                picture(session, role, middle, args.png / f'{project}_{Path(cells[1]).stem[:40]}_{role}.png')
