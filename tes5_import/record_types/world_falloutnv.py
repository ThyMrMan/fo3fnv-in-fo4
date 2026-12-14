"""Whether an export comes from Fallout 3 or New Vegas, by record types no other game has."""

import os

from core.plugin_masters import master_chain, master_dir


#: Record types only FO3/FNV emit; their presence identifies the source game.
FALLOUT_ONLY_SIGS = ('NAVM', 'TERM', 'MSTT', 'IDLM', 'PWAT', 'CCRD', 'REPU')


def export_is_fallout(export_dir: str) -> bool:
    """Whether an export, or a master's, holds a record type only FO3/FNV write.
    See: docs/fork/fo4_pipeline.md#fallout-detection
    """
    folders = (export_dir, *(master_dir(export_dir, name) for name in master_chain(export_dir)))
    return any(os.path.isfile(os.path.join(folder, f'{sig}.txt')) for folder in folders for sig in FALLOUT_ONLY_SIGS)
