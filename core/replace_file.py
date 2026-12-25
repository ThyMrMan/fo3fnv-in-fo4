"""Put a finished file in the place of the one it replaces, waiting while another program has that one open.

Windows refuses to replace an open file, and a viewer, xEdit or a virus scanner may hold one for a moment.

See: docs/fork/fo4_build_resources.md#replace-when-free
"""

import os
import time
from pathlib import Path

#: Seconds a file in use is waited for, and between tries.
PATIENCE, PAUSE = 300, 1


def replace_when_free(new, target, patience: float = PATIENCE, pause: float = PAUSE) -> None:
    """Move file `new` onto `target`, trying again for `patience` seconds while `target` is in use (said once).
    Still refused: `new` is removed and PermissionError names `target`."""
    until, told = time.monotonic() + patience, False
    while True:
        try:
            os.replace(new, target)
            return
        except PermissionError as e:
            if time.monotonic() >= until:
                Path(new).unlink(missing_ok=True)
                raise PermissionError(f"Cannot write to '{target}': another program has it open (xEdit, the game, "
                                      f'a viewer?). Original error: {e}') from e
        if not told:
            print(f'{Path(target).name} is open in another program: waiting up to {patience / 60:.0f} min for it',
                  flush=True)
            told = True
        time.sleep(pause)
