"""See where a converted NPC's body lands on FNV furniture and in FNV idles beside FNV's own, or check them all, without a
build.

    py -3.14 -m fo4_import.app.furniture [<spot>]
    py -3.14 -m fo4_import.app.furniture [<spot>...] --report [--idles] [--tsv spots.tsv] [--png shots]
    py -3.14 -m fo4_import.app.furniture <spot> --sequence "<clip or idle>[*N] ..." [--report]

A spot is any part of its name (BarKeep, "idle marker", Stool01L#0). With no --report it opens the window.

See: docs/fork/fo4_furniture_viewer.md#run
"""

import argparse
from pathlib import Path

from PySide6.QtWidgets import QApplication

from fo4_import.app.furniture import report
from fo4_import.app.furniture.session import FNV_BODIES, Session
from fo4_import.app.furniture.spots import Shop
from fo4_import.app.furniture.window import FurnitureWindow
from fo4_import.app.hold.figure import Trials
from fo4_import.app.preview.viewer import surface_format


def arguments() -> argparse.Namespace:
    """The command line (the module notes)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('spots', nargs='*', help='Parts of spot names')
    ap.add_argument('--export', type=Path, default=Path('export/FalloutNV.esm'), help='The FNV or FO3 export folder')
    ap.add_argument('--out', type=Path, default=Path('temp/furniture_view'), help='The trial folder, kept between runs')
    ap.add_argument('--dirs', nargs='*', default=(), type=Path, help='Built mod folders to read textures from')
    ap.add_argument('--sex', choices=list(FNV_BODIES), default='Female', help='The bodies')
    ap.add_argument('--sequence', help='Clips (or idles) in turn, each with an optional *N: "PoseA_Idle1*2 Exit"')
    ap.add_argument('--report', action='store_true', help='Check the named (else every) spot')
    ap.add_argument('--idles', action='store_true', help='With --report: the idles too')
    ap.add_argument('--workers', type=int, default=4, help='With --report: processes')
    ap.add_argument('--tsv', type=Path, help='With --report: the table as a file')
    ap.add_argument('--png', type=Path, help='With --report: a folder for pictures of the flagged (or named) spots')
    return ap.parse_args()


def run_report(args: argparse.Namespace) -> int:
    """Check the spots, print the flagged and write what was asked; the exit code."""
    found = report.rows(args)
    if args.tsv:
        report.write(found, args.tsv)
    if args.png:
        report.pictures(found, args)
    return 0


def show(args: argparse.Namespace) -> int:
    """Open the window (filtered to the first named spot); the exit code."""
    surface_format()
    app = QApplication.instance() or QApplication([])
    window = FurnitureWindow(Session(Shop(args.export, args.out), Trials(args.out, tuple(args.dirs)), args.sex))
    window.show()
    window.order.setText(args.sequence or '')
    if args.spots:
        window.find.setText(args.spots[0])
    return app.exec()


def main() -> int:
    """Run what the command line asks; the exit code."""
    args = arguments()
    return run_report(args) if args.report else show(args)


if __name__ == '__main__':
    raise SystemExit(main())
