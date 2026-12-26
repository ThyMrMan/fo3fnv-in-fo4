"""Named faces, or a spread of an export's, converted and measured beside FNV's: a table, a TSV and picture sheets.

See: docs/fork/fo4_face_viewer.md#run
"""

import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

from fo4_import.app.face.measure import measured
from fo4_import.app.face.session import HEADS, Session
from fo4_import.app.face.trial import Trial, Workshop
from fo4_import.app.preview.render import Camera, render_image

#: What a worker process keeps: its Workshop (None: the trials on disk are used) and its settings.
_STATE = {}
#: A sheet's rows, each (camera yaw, light swing in degrees, hair, colors); a head's picture size; its words' height.
VIEWS = ((90, 0, True, True), (50, 0, True, True), (90, 55, False, False), (50, 55, False, False))
CELL, WORDS = 380, 22
#: The looks measured, and what their columns are called.
COLUMNS = (('Today', 'today'), ('Reshaped', 'reshaped'))
HEADER = ('npc', 'name', 'sex', 'own skin', 'fit miss', *(f'{name} {what}' for _, name in COLUMNS for what in (
    'held', 'off', 'light median', 'light p90')))


# ---------------------------------------------------------------------------
# One face
# ---------------------------------------------------------------------------

def camera(session: Session, yaw: float, light: float) -> Camera:
    """The view every head of `session` is drawn from."""
    return Camera(yaw=yaw, pitch=0.0, zoom=2.35, about=session.about, light=light)


def row(session: Session) -> tuple:
    """The HEADER row of `session`'s face."""
    trial, cells = session.trial, []
    for look, _ in COLUMNS:
        m = measured(session, look)
        cells += [round(m.held, 3), round(m.off, 3), round(m.light[0], 1), round(m.light[1], 1)]
    return trial.edid, trial.name, 'F' if trial.female else 'M', 'yes' if trial.own else '', trial.miss, *cells


def sheet(session: Session) -> Image.Image:
    """Every head of `session` (HEADS across) in every one of VIEWS (down), named."""
    out = Image.new('RGB', (CELL * len(HEADS), WORDS + CELL * len(VIEWS)), (30, 32, 36))
    draw = ImageDraw.Draw(out)
    for x, name in enumerate(HEADS):
        draw.text((x * CELL + 8, 5), name if x else f'{name}: {session.trial.name}', fill=(230, 230, 230))
        for y, (yaw, light, hair, colors) in enumerate(VIEWS):
            seen = render_image(*session.show(name, hair, colors), (CELL, CELL), camera(session, yaw, light))
            out.paste(seen.convert('RGB'), (x * CELL, WORDS + y * CELL))
    return out


# ---------------------------------------------------------------------------
# Many
# ---------------------------------------------------------------------------

def start(args) -> None:
    """Set up a worker for command line `args`."""
    _STATE.update(args=args, shop=None if args.kept else Workshop(args.export, args.out))


def one(edid: str) -> 'tuple | str':
    """NPC `edid`'s HEADER row, its face converted first and its sheet written with --png; a failed one's words."""
    args, shop = _STATE['args'], _STATE['shop']
    try:
        trial = shop.trial(edid) if shop else Trial.load(args.out, edid)
        session = Session(args.export, args.out, trial, tuple(args.dirs))
        if args.png:
            args.png.mkdir(parents=True, exist_ok=True)
            sheet(session).save(args.png / f'{edid}.png')
        return row(session)
    except (ValueError, KeyError, IndexError, OSError, AttributeError, StopIteration) as error:
        return f'{edid}: {type(error).__name__}: {error}'


def names(args) -> list:
    """The NPCs to check: the named ones, else the trials kept (--kept), else --count of the export's, spread."""
    if args.people:
        return args.people
    if args.kept:
        return sorted(p.parent.name for p in args.out.glob('*/face.json'))
    people = sorted(Workshop(args.export, args.out).people())
    return people[::max(1, len(people) // args.count)][:args.count]


def rows(args) -> list:
    """The checked NPCs' HEADER rows, or a failed one's words, printed as they come."""
    jobs, out = names(args), []
    with ProcessPoolExecutor(max(1, min(args.workers, len(jobs))), initializer=start, initargs=(args,)) as pool:
        for made in pool.map(one, jobs):
            print(made if isinstance(made, str) else '\t'.join(map(str, made)), flush=True)
            out.append(made)
    return out


def write(found: list, path: Path) -> None:
    """Write `found` (rows()) as TSV, the failed ones after."""
    with path.open('w', newline='', encoding='utf-8') as f:
        table = csv.writer(f, delimiter='\t')
        table.writerow(HEADER)
        table.writerows(made for made in found if not isinstance(made, str))
        table.writerows((made,) for made in found if isinstance(made, str))
