"""Cleanroom UI's movies for the Pip-Boy and the transfer menus, installed with the masterless build.

CleanroomUI.dll loads CRUI_Pipboy.swf into the open Pip-Boy menu (pipboy.cpp)
for the CND line, the repair and ammo lists and other mods' item-card lines;
View on a pad opens CRUI_PipboyActions.swf. It loads CRUI_Transfer.swf into the
container and barter menus (transfer.cpp) for their CND line. Built by
Cleanroom UI (fo4_import.cleanroom).

See: docs/fork/swf_framework.md#pipboy
"""

from pathlib import Path

from fo4_import import cleanroom

#: The movies in a data folder, as Cleanroom UI's build writes them.
FILES = ('Interface/CRUI_Pipboy.swf', 'Interface/CRUI_PipboyActions.swf', 'Interface/CRUI_Transfer.swf')
#: DEPRECATED: our own movie before Cleanroom UI's, which F3NV.dll loaded; install deletes it.
OLD_MOVIE = 'Interface/F3NV_Pipboy.swf'


def install(data_dir: Path) -> int:
    """Copy the movies into `data_dir` and delete OLD_MOVIE; the count installed."""
    (Path(data_dir) / OLD_MOVIE).unlink(missing_ok=True)
    return len(cleanroom.install(data_dir, FILES))
