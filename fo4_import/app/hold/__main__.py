"""See how an FO4 body holds converted FNV weapons, or check them all, without a build.

    py -3.14 -m fo4_import.app.hold [<FNV WEAP EditorID>]
    py -3.14 -m fo4_import.app.hold [<FNV WEAP EditorID>...] --report [--tsv holds.tsv] [--png shots] [--kept]

With no --report it opens the window. --convert only converts (what the window's Reconvert runs). --kept measures
the trials already under --out without converting them again.

See: docs/fork/fo4_gun_hold_viewer.md#run
"""

import argparse
import functools
from pathlib import Path

from PySide6.QtWidgets import QApplication

from fo4_import.app.hold import report
from fo4_import.app.hold.figure import BODIES, Rig, Trials
from fo4_import.app.hold.trial import ACTORS, KINDS, Workshop, converted
from fo4_import.app.hold.window import HoldWindow
from fo4_import.app.preview.viewer import surface_format


def arguments() -> argparse.Namespace:
    """The command line (the module notes)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('guns', nargs='*', help='FNV WEAP EditorIDs')
    ap.add_argument('--export', type=Path, default=Path('export/FalloutNV.esm'), help='The FNV or FO3 export folder')
    ap.add_argument('--out', type=Path, default=Path('temp/gun_hold'), help='The trial folder, kept between runs')
    ap.add_argument('--dirs', nargs='*', default=(), type=Path, help='Built mod folders to read textures from')
    ap.add_argument('--actor', choices=list(ACTORS), default='NPC')
    ap.add_argument('--sex', choices=list(BODIES), default='Male')
    ap.add_argument('--kind', choices=KINDS, default='all', help='With --report: which weapons')
    ap.add_argument('--convert', action='store_true', help='Only convert the named guns')
    ap.add_argument('--report', action='store_true', help='Check the named (else every) weapon, worst first')
    ap.add_argument('--kept', action='store_true', help='With --report: measure the trials as they are')
    ap.add_argument('--workers', type=int, default=4, help='With --report: processes')
    ap.add_argument('--tsv', type=Path, help='With --report: the table and every flagged clip')
    ap.add_argument('--png', type=Path, help='With --report: a folder for pictures of the worst clips')
    ap.add_argument('--shots', type=int, default=2, help='With --png: clips per gun')
    ap.add_argument('--no-ik', dest='ik', action='store_false', help='With --png: without the left-hand IK')
    return ap.parse_args()


def run_report(args: argparse.Namespace, make_files) -> int:
    """Check the guns, print the table and write what was asked; the exit code."""
    found = report.rows(args, make_files)
    print('\t'.join(report.HEADER))
    for cells, _ in found:
        print('\t'.join(str(c) for c in cells))
    if args.tsv:
        report.write(found, args.tsv)
    if args.png:
        files = make_files()
        report.pictures(found, args, files, Rig(files))
    return 0


def convert(args: argparse.Namespace) -> int:
    """Convert the named weapons into the trial folder; 1 when one does not convert."""
    shop = Workshop(args.export, args.out)
    made = [shop.trial(rec, only) for rec, only in converted(args.export, args.guns)]
    return 0 if made and all(made) else 1


def show(args: argparse.Namespace, make_files) -> int:
    """Open the window (on the first named gun); the exit code."""
    surface_format()
    app = QApplication.instance() or QApplication([])
    window = HoldWindow(args.export, args.out, make_files)
    window.show()
    if args.guns:
        window.pick(args.guns[0])
    return app.exec()


def main() -> int:
    """Run what the command line asks; the exit code."""
    args = arguments()
    make_files = functools.partial(Trials, args.out, tuple(args.dirs))
    if args.convert:
        return convert(args)
    return run_report(args, make_files) if args.report else show(args, make_files)


if __name__ == '__main__':
    raise SystemExit(main())
