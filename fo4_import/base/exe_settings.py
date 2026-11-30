"""Text game settings FalloutNV.exe holds as defaults, which the export lacks (FalloutNV.esm sets only its changes).

The executable's data keeps each text setting's name, its padding and then its default. The Steam copy's code is
encrypted; its data is not.

See: docs/fork/fo4_pipeline.md#reputation-messages
"""

import functools
from pathlib import Path

from fo4_import.base.install import FALLOUTNV_ESM

#: FalloutNV.exe, in the installed game's folder.
EXE = FALLOUTNV_ESM.parent.parent / 'FalloutNV.exe'


def default_text(name: str, exe: Path = EXE) -> str:
    """Text setting `name`'s default in game executable `exe`; '' without the file or the setting."""
    data = _data(exe)
    at = data.find(b'\0' + name.encode() + b'\0')
    if at < 0:
        return ''
    start = at + len(name) + 2
    while start < len(data) and data[start] == 0:
        start += 1
    return data[start:data.find(b'\0', start)].decode('cp1252')


@functools.cache
def _data(exe: Path) -> bytes:
    """`exe`'s bytes; b'' without the file."""
    return exe.read_bytes() if exe.is_file() else b''
