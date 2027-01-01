"""The build's command line (fo4_import.pipeline.run), apart from the build so that a plan can check a recorded
command against it without loading the converter.

See: docs/fork/fo4_plugin_layout.md#one-truth
"""

import argparse
from pathlib import Path

from core import build_resources

DESCRIPTION = "Build an FNV or FO3 plugin (or some of its cells) for Fallout 4: the plugin, its assets and archives."


class _Checked(argparse.ArgumentParser):
    """A parser whose errors are exceptions, not an exit."""

    def error(self, message: str) -> None:
        """Raise `message`."""
        raise ValueError(message)


def parser(kind=argparse.ArgumentParser) -> argparse.ArgumentParser:
    """The command line's parser, a `kind`."""
    ap = kind(prog='fo4_import.pipeline.run', description=DESCRIPTION)
    ap.add_argument('--export', required=True, type=Path, help='FalloutNV.esm export folder')
    ap.add_argument('--out', required=True, type=Path, help='Plugin to write')
    ap.add_argument('--data', required=True, type=Path, help='Data folder for meshes, materials and textures')
    ap.add_argument('--scripts', type=Path,
                    help='Folder for the FNV scripts, converted there first (script_convert.pipeline --target fallout4)')
    ap.add_argument('--world', nargs='*', default=[],
                    help='FNV worldspace editor IDs to build (all: every one; reached: every one a load door or script '
                         'reaches); the first takes --region or --around, the rest are built whole. A source '
                         'with masters ignores these: it builds what it adds and edits')
    ap.add_argument('--whole', action='store_true', help='Build the first --world whole too')
    ap.add_argument('--no-test-cell', dest='test_cell', action='store_false',
                    help="Leave out QASmoke's test chest and stand-in doors (doors leading out of the build are "
                         'counted instead)')
    ap.add_argument('--region', type=int, nargs=4, metavar=('X0', 'Y0', 'X1', 'Y1'),
                    help='The rectangle of grid cells to build, corners included')
    ap.add_argument('--around', type=int, nargs=2, default=(0, 0), metavar=('X', 'Y'),
                    help='Without --region: the center cell of a square block')
    ap.add_argument('--radius', type=int, default=1, help='Without --region: cells around the center (1: 3x3)')
    ap.add_argument('--profile', help='A replacement profile laid over the defaults: a name in '
                                      'fo4_import/data/profiles, or a JSON path')
    ap.add_argument('--replacements', type=Path, help='A replacement table laid over the defaults and profile (JSON)')
    ap.add_argument('--plugin-dirs', nargs='*', default=(), help='Folders holding plugins the table names')
    ap.add_argument('--mod-sources', type=Path,
                    help="The app's settings file (fo4_import.app.settings); its mod sources are searched for "
                         'plugins after --plugin-dirs')
    ap.add_argument('--workers', type=int, default=0,
                    help='Mesh conversion processes (default: as many as the resource profile allows)')
    ap.add_argument('--resources', choices=sorted(build_resources.PROFILES),
                    help=f'How much of the machine the build may use (default: ${build_resources.ENV_VAR}, else '
                         f'{build_resources.DEFAULT}); low leaves half the cores and memory free, full uses all')
    ap.add_argument('--keep-loose', action='store_true',
                    help="Keep the loose copies of what the plugin's archives hold (a build folder fo4_deploy copies)")
    ap.add_argument('--light', action='store_true',
                    help="Build a light (ESL-flagged) plugin: the mod's opt-in, chosen before its first build and "
                         'kept after it')
    ap.add_argument('--switch-plugin-type', action='store_true',
                    help='Confirm building an already built plugin as the other type (light or full): every own '
                         'FormID moves, which breaks saves that use it')
    ap.add_argument('cell', nargs='?', help='FNV interior cell editor ID (none: a DLC with no cell of its own)')
    return ap


def refused(argv: list) -> str:
    """Why the build does not take recorded arguments `argv`; '' when it does."""
    try:
        parser(_Checked).parse_args(argv)
    except ValueError as e:
        return f'its recorded command no longer fits the build ({e})'
    return ''
