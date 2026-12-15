"""The INI file Fallout 4 reads for FalloutHelpers.esl: engine settings every converted game needs.

At start Fallout 4 reads Data/<plugin>.ini for each plugin active in plugins.txt, after the player's own INI files
and before any record loads.

See: docs/fork/fo4_pipeline.md#script-attach
"""

from pathlib import Path

#: The file's name in the Data folder: FalloutHelpers.esl is active in every converted game.
FILE = 'FalloutHelpers.ini'
#: (section, setting, value): scripts attach to their records as those load, not on a background thread.
SETTINGS = (('General', 'bBackgroundLoadVMData', 0),)


def install(data_dir: Path) -> int:
    """Write FILE holding SETTINGS into `data_dir`; how many settings it sets."""
    lines = [line for section, name, value in SETTINGS for line in (f'[{section}]', f'{name}={value}')]
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    (Path(data_dir) / FILE).write_text(''.join(f'{line}\r\n' for line in lines), encoding='ascii', newline='')
    return len(SETTINGS)
