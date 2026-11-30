"""See a converted FNV creature beside FNV's own, or check them all, without a build.

    py -3.14 -m fo4_import.app.creature [<project>]
    py -3.14 -m fo4_import.app.creature [<project>...] --report [--tsv creatures.tsv] [--png shots] [--kept]

A project is a rig's name (FNVGecko). With no --report it opens the window. --convert only converts (what the
window's Reconvert runs). --kept checks the trials already under --out without converting them again.

See: docs/fork/fo4_creature_viewer.md#run
"""

import argparse
import functools
from pathlib import Path

from PySide6.QtWidgets import QApplication

from fo4_import.app.creature import report
from fo4_import.app.creature.trial import Workshop
from fo4_import.app.creature.window import CreatureWindow
from fo4_import.app.hold.figure import Trials
from fo4_import.app.preview.viewer import surface_format


def arguments() -> argparse.Namespace:
    """The command line (the module notes)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('creatures', nargs='*', help='Rig projects (FNVGecko)')
    ap.add_argument('--export', type=Path, default=Path('export/FalloutNV.esm'), help='The FNV or FO3 export folder')
    ap.add_argument('--out', type=Path, default=Path('temp/creature_view'), help='The trial folder, kept between runs')
    ap.add_argument('--dirs', nargs='*', default=(), type=Path, help='Built mod folders to read textures from')
    ap.add_argument('--convert', action='store_true', help='Only convert the named creatures')
    ap.add_argument('--report', action='store_true', help='Check the named (else every) creature')
    ap.add_argument('--kept', action='store_true', help='With --report: check the trials as they are')
    ap.add_argument('--workers', type=int, default=4, help='With --report: processes')
    ap.add_argument('--tsv', type=Path, help='With --report: the table, every flagged clip, the unplayed FNV clips')
    ap.add_argument('--png', type=Path, help='With --report: a folder for pictures')
    ap.add_argument('--shots', type=int, default=2, help='With --png: flagged clips per body')
    return ap.parse_args()


def run_report(args: argparse.Namespace) -> int:
    """Check the creatures, print the table and write what was asked; the exit code."""
    found = report.rows(args)
    print('\t'.join(report.HEADER))
    for _, made, _ in found:
        for cells, _ in made:
            print('\t'.join(str(c) for c in cells))
    if args.tsv:
        report.write(found, args.tsv)
    if args.png:
        report.pictures(found, args)
    return 0


def convert(args: argparse.Namespace) -> int:
    """Convert the named creatures into the trial folder; 1 when one is no own rig."""
    shop = Workshop(args.export, args.out)
    rigs = shop.projects()
    for name in args.creatures:
        if name in rigs:
            shop.trial(rigs[name])
    return 0 if args.creatures and set(args.creatures) <= set(rigs) else 1


def show(args: argparse.Namespace) -> int:
    """Open the window (on the first named creature); the exit code."""
    surface_format()
    app = QApplication.instance() or QApplication([])
    rigs = Workshop(args.export, args.out).projects()
    window = CreatureWindow(args.export, args.out, rigs, functools.partial(Trials, args.out, tuple(args.dirs)))
    window.show()
    if args.creatures:
        window.pick(args.creatures[0])
    return app.exec()


def main() -> int:
    """Run what the command line asks; the exit code."""
    args = arguments()
    if args.convert:
        return convert(args)
    return run_report(args) if args.report else show(args)


if __name__ == '__main__':
    raise SystemExit(main())
