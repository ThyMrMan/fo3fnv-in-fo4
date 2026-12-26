"""See a converted person's face beside FNV's own, or measure many, without a build.

    py -3.14 -m fo4_import.app.face [<NPC EditorID>]
    py -3.14 -m fo4_import.app.face [<NPC EditorID>...] --report [--tsv faces.tsv] [--png shots] [--kept]

With no --report it opens the window. --convert only converts (what the window's Reconvert runs). --kept checks the
trials already under --out without converting them again.

See: docs/fork/fo4_face_viewer.md#run
"""

import argparse
from pathlib import Path

from PySide6.QtWidgets import QApplication

from fo4_import.app.face import report
from fo4_import.app.face.trial import Workshop
from fo4_import.app.face.window import FaceWindow
from fo4_import.app.preview.viewer import surface_format


def arguments() -> argparse.Namespace:
    """The command line (the module notes); each export's trials go in a folder of their own."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('people', nargs='*', help='NPC EditorIDs (GSSunnySmiles)')
    ap.add_argument('--export', type=Path, default=Path('export/FalloutNV.esm'), help='The FNV or FO3 export folder')
    ap.add_argument('--out', type=Path, help='The trial folder, kept between runs (default: temp/face_view/<export>)')
    ap.add_argument('--dirs', nargs='*', default=(), type=Path, help='Built mod folders to read other textures from')
    ap.add_argument('--convert', action='store_true', help='Only convert the named people')
    ap.add_argument('--report', action='store_true', help='Measure the named people, else --count of the export')
    ap.add_argument('--count', type=int, default=20, help='With --report and no names: how many people')
    ap.add_argument('--kept', action='store_true', help='With --report: check the trials as they are')
    ap.add_argument('--workers', type=int, default=4, help='With --report: processes')
    ap.add_argument('--tsv', type=Path, help='With --report: the table')
    ap.add_argument('--png', type=Path, help='With --report: a folder for a picture sheet per person')
    args = ap.parse_args()
    args.out = args.out or Path('temp/face_view') / args.export.resolve().name
    return args


def run_report(args: argparse.Namespace) -> int:
    """Measure the people, print the table and write what was asked; the exit code."""
    print('\t'.join(report.HEADER), flush=True)
    found = report.rows(args)
    if args.tsv:
        report.write(found, args.tsv)
    return 0


def convert(args: argparse.Namespace) -> int:
    """Convert the named people into the trial folder; 1, with the reason printed, when one cannot be."""
    shop = Workshop(args.export, args.out)
    try:
        for edid in args.people:
            shop.trial(edid)
    except ValueError as error:
        print(error)
        return 1
    return 0


def show(args: argparse.Namespace) -> int:
    """Open the window (on the first named person); the exit code."""
    surface_format()
    app = QApplication.instance() or QApplication([])
    window = FaceWindow(args.export, args.out, tuple(args.dirs), Workshop(args.export, args.out).people())
    window.show()
    if args.people:
        window.pick(args.people[0])
    return app.exec()


def main() -> int:
    """Run what the command line asks; the exit code."""
    args = arguments()
    if args.convert:
        return convert(args)
    return run_report(args) if args.report else show(args)


if __name__ == '__main__':
    raise SystemExit(main())
