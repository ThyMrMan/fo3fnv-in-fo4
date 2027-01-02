"""Compare the versions of FNV's or FO3's placed objects: the game's, upscale packs' and replacer mods'.

    py -3.14 -m fo4_import.app.compare --mods <folder of mods> --base <NVTUP>
    py -3.14 -m fo4_import.app.compare --report [--only "clutter kitchen"] [--count 60] [--tsv F] [--png DIR]
    py -3.14 -m fo4_import.app.compare --stage <new folder>

With no --report or --stage it opens the window. --export, --mods and --base are remembered in --out.

See: docs/fork/fo4_model_compare.md#run
"""

import argparse
import json
from pathlib import Path

from PySide6.QtWidgets import QApplication

from fo4_import.app.compare import report
from fo4_import.app.compare.bench import Bench
from fo4_import.app.compare.library import Library
from fo4_import.app.compare.stage import stage
from fo4_import.app.compare.window import CompareWindow, read_picks
from fo4_import.app.preview.viewer import surface_format


def arguments() -> argparse.Namespace:
    """The command line (the module notes)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--export', type=Path, help='The export folder (default: export/FalloutNV.esm)')
    ap.add_argument('--mods', type=Path, help='A folder with a folder per unpacked mod')
    ap.add_argument('--base', nargs='*', type=Path, help='The packs every mod lies over, the winning one first')
    ap.add_argument('--out', type=Path, default=Path('temp/model_compare'), help='Trials and picks, kept between runs')
    ap.add_argument('--report', action='store_true', help='Measure, without the window')
    ap.add_argument('--only', default='', help='With --report: models whose path holds one of these words')
    ap.add_argument('--count', type=int, default=20, help='With --report: how many, the most placed first')
    ap.add_argument('--tsv', type=Path, help='With --report: the table')
    ap.add_argument('--png', type=Path, help='With --report: a folder for a picture sheet per object')
    ap.add_argument('--stage', type=Path, help='Gather the picks into this new folder as a pack for pipeline.overlay')
    ap.add_argument('--workers', type=int, default=4, help='Converting processes')
    return ap.parse_args()


def remembered(out: Path, given: dict) -> dict:
    """The folders `given` on the command line, those left out as the last run in `out` had them; kept for the next."""
    kept = out / 'folders.json'
    folders = {'export': 'export/FalloutNV.esm', 'mods': '', 'base': []}
    folders.update(json.loads(kept.read_text(encoding='utf-8')) if kept.is_file() else {})
    folders.update({name: value for name, value in given.items() if value is not None})
    out.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps(folders, indent=1), encoding='utf-8')
    return folders


def run_report(args: argparse.Namespace, library: Library, bench: Bench) -> int:
    """Print the table as it is measured and write what was asked; the exit code."""
    if args.png:
        args.png.mkdir(parents=True, exist_ok=True)
    lines = ['\t'.join(report.HEADER)]
    print(lines[0], flush=True)
    for row in report.rows(library, bench, report.chosen(library, args.only, args.count), args.png):
        lines.append('\t'.join(map(str, row)))
        print(lines[-1], flush=True)
    if args.tsv:
        args.tsv.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    bench.close()
    return 0


def show(library: Library, bench: Bench) -> int:
    """Open the window; the exit code."""
    surface_format()
    app = QApplication.instance() or QApplication([])
    window = CompareWindow(library, bench)
    window.show()
    return app.exec()


def main() -> int:
    """Run what the command line asks; the exit code."""
    args = arguments()
    given = {'export': args.export and str(args.export.resolve()), 'mods': args.mods and str(args.mods.resolve()),
             'base': args.base and [str(b.resolve()) for b in args.base]}
    folders = remembered(args.out, given)
    library = Library(Path(folders['export']), args.out, Path(folders['mods']), tuple(folders['base']))
    if args.stage:
        for name, n in stage(library, read_picks(args.out), args.stage).items():
            print(f'{n:6d} {name}')
        return 0
    bench = Bench(Path(folders['export']), args.out.resolve(), args.workers)
    return run_report(args, library, bench) if args.report else show(library, bench)


if __name__ == '__main__':
    raise SystemExit(main())
