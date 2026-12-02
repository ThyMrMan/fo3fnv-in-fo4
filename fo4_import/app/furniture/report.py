"""Every spot checked: pose both bodies at each furniture's first place and compare what they touch, as a table, a TSV and
pictures.

See: docs/fork/fo4_furniture_viewer.md#run
"""

import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fo4_import.app.creature.session import SIDES
from fo4_import.app.furniture import measure, sequence
from fo4_import.app.furniture.session import Session
from fo4_import.app.furniture.spots import IDLE, Shop
from fo4_import.app.hold.figure import Trials
from fo4_import.app.preview.materials import Materials
from fo4_import.app.preview.render import Camera, render_image

#: What a worker process keeps: its Session.
_STATE = {}
#: Where the pictures look from, and their size in pixels.
VIEW, SIZE = Camera(yaw=120.0, pitch=12.0, zoom=1.7), (1200, 700)
HEADER = ('spot', 'places', 'keywords', 'clips', *measure.KINDS, 'warnings')


def start(export: Path, out: Path, dirs: tuple, sex: str, order: str = '') -> None:
    """Set up a worker over `export`, `out`, checking sequence `order`."""
    _STATE['session'], _STATE['order'] = Session(Shop(export, out), Trials(out, dirs), sex), order


def placed(session: Session, spot) -> list:
    """`spot`'s placed references; [] for an idle."""
    return [] if spot.kind == IDLE else session.scenery.places.of(spot.base)


def one(key: str) -> tuple:
    """The HEADER row of spot `key`, and its warnings."""
    session, spot = _STATE['session'], _STATE['session'].shop.spots[key]
    try:
        places = placed(session, spot)
        session.pick(spot, places[0] if places else None)
        found = measure.warnings(session, spot.first()) + sequence.check(session, spot.first(), _STATE['order'])
    except (ValueError, KeyError, IndexError, OSError, RuntimeError, AttributeError) as error:
        places, found = [], [('nothing', 1.0, f'{type(error).__name__}: {error}')]
    kinds = [kind for kind, _, _ in found]
    return (key, len(places), ' '.join(spot.words), len(spot.clips), *(kinds.count(k) for k in measure.KINDS),
            '; '.join(words for _, _, words in found)), found


def names(shop: Shop, args) -> list:
    """The spots holding a named word, else every one; idles only when asked."""
    wanted = [w.lower() for w in args.spots]
    kept = [k for k in shop.spots if any(w in k.lower() for w in wanted)] if wanted else list(shop.spots)
    return [k for k in kept if wanted or args.idles or shop.spots[k].kind != IDLE]


def rows(args) -> list:
    """[(row, warnings)] of every spot asked for, printed as they come."""
    jobs, out = names(Shop(args.export, args.out), args), []
    setup = (args.export, args.out, tuple(args.dirs), args.sex, args.sequence or '')
    with ProcessPoolExecutor(max(1, min(args.workers, len(jobs))), initializer=start, initargs=setup) as pool:
        for cells, found in pool.map(one, jobs, chunksize=4):
            if found:
                print(f'{cells[0]} ({cells[1]} placed): {cells[-1]}', flush=True)
            out.append((cells, found))
    print(f'{sum(1 for _, found in out if found)} of {len(out)} spots flagged')
    return out


def write(found: list, path: Path) -> None:
    """Write `found` (rows()) as TSV."""
    with path.open('w', newline='', encoding='utf-8') as f:
        table = csv.writer(f, delimiter='\t')
        table.writerow(HEADER)
        table.writerows(cells for cells, _ in found)


def picture(session: Session, name: str, frame: int, path: Path, sides: str = SIDES[0]) -> None:
    """Render `frame` of clip `name` (`sides`) to `path`."""
    parts = session.show(name, frame, sides)
    path.parent.mkdir(parents=True, exist_ok=True)
    render_image(parts, session.surfaces(parts, Materials(session.files)), SIZE, VIEW).save(path)


def pictures(found: list, args) -> None:
    """Under --png, each flagged spot's held clip (every one's, when spots are named), ours and FNV's."""
    session = Session(Shop(args.export, args.out), Trials(args.out, tuple(args.dirs)), args.sex)
    for cells, flagged in found:
        spot = session.shop.spots[cells[0]]
        if (flagged or args.spots) and spot.clips:
            places = placed(session, spot)
            session.pick(spot, places[0] if places else None)
            name = ''.join(c if c.isalnum() else '_' for c in cells[0])
            picture(session, spot.first(), session.count(spot.first()) // 2, args.png / f'{name}.png')
