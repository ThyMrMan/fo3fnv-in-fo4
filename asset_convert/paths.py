"""Fixed folders: the repo, the bundled programs, and where export, output and logs go.

Every module asks here, so moving one into another package cannot change the
folder it reads.
"""

import os
from pathlib import Path

#: Repository root: the directory holding `fo4_import/` and `external/`.
REPO = Path(__file__).resolve().parent.parent

#: Names the folder holding the export, output and logs (the Fallout 4 app's work folder).
DATA_ENV = 'F3NV_DATA'


def data_root() -> Path:
    """The folder holding export/, output/ and logs/: $F3NV_DATA, else this checkout.
    See: docs/fork/fo4_gui.md#work-folder
    """
    return Path(os.environ.get(DATA_ENV) or REPO)


#: Default export, output and log trees (data_root() at import), overridden by an explicit root.
DATA = data_root()
EXPORT = DATA / 'export'
OUTPUT = DATA / 'output'
#: The Fallout 4 build's caches.
FO4_CACHE = OUTPUT / 'fo4_cache'

#: Third-party executables committed under `external/`.
EXTERNAL = REPO / 'external'
LODGEN = REPO / 'external' / 'lodgen' / 'LODGenx64.exe'

#: Our xWMA encoder (native/src/xwma), built by `python -m tools.generators.gen_native_c`.
XWMA_ENC = REPO / 'native' / 'dist' / ('xwma_enc.exe' if os.name == 'nt' else 'xwma_enc')

#: Compiled native extension modules built by `python native/build.py`.
NATIVE_DIST = REPO / 'native' / 'dist'
