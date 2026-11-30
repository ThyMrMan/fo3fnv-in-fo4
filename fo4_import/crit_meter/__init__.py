"""FO4's V.A.T.S. critical meter taken out: our movie F3NV_NoCritMeter.swf, which CleanroomUI.dll loads into the HUD
(its list Menus/F3NV.ini) to keep the meter hidden; the meter's charge settings are 0 (combat_feel).

See: docs/fork/fo4_pipeline.md#crit-meter
"""

from pathlib import Path

from fo4_import.base import mxmlc
from fo4_import.base.mxmlc import REPO

SOURCES = Path(__file__).resolve().parent / 'as3'
CACHE = REPO / 'temp' / 'fo4_crit_meter'
#: The document class, and the movie under Interface.
DOCUMENT = 'F3NV_NoCritMeter'
MOVIE = f'{DOCUMENT}.swf'
#: Cleanroom UI's list of our movies for the game's menus (docs/swf_framework.md#inject in Cleanroom UI).
LIST = 'F4SE/Plugins/CleanroomUI/Menus/F3NV.ini'
LIST_TEXT = f'; F3NV: FO4\'s critical meter hidden (criticals are FNV\'s)\r\n[HUDMenu]\r\nsMovie={MOVIE}\r\n'


def install(data_dir: Path) -> int:
    """Write the movie and its list into `data_dir`; 2 when both are, 0 when the movie could not be built."""
    if mxmlc.install(data_dir, f'Interface/{MOVIE}', SOURCES, DOCUMENT, CACHE) is None:
        return 0
    target = Path(data_dir) / LIST
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(LIST_TEXT, encoding='utf-8', newline='')
    return 2
