"""Regenerate script_convert/data/extender_functions.json: every script function of xNVSE, JIP LN, FOSE, JohnnyGuitar
and ShowOff, and of the games themselves, with what it returns (number, form, string or array).

The sources are read from `references/`, or from the folders given; JohnnyGuitar and ShowOff are the GitHub
repositories carxt/JohnnyGuitarNVSE and Demorome/ShowOff-NVSE. The games' own come from their programs' command tables.

Usage:
  python tools/generators/gen_extender_functions.py [--sources DIR ...] [--exes FalloutNV.exe Fallout3.exe]

See: docs/fork/nvse_script_language.md#unknown-functions
"""
import argparse
import json
import re
import struct
from pathlib import Path

import pefile

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'script_convert' / 'data' / 'extender_functions.json'
#: A script extender's registration of a command: its name, then an optional return type.
ADD = re.compile(r'\bADD_CMD(?:_VER)?(?:_RET)?\(\s*(\w+)\s*(?:,\s*kRetnType_(\w+))?')
#: A plugin's: the kind in the macro's name, the command, then perhaps the kind.
REG = re.compile(r'^(?!\s*#define).*?\bREG_(?:TYPED_)?CMD(?:_(\w+))?\(\s*(\w+)\s*(?:,\s*(\w+))?', re.M)
#: (command table file, its registration pattern) per extender, in a folder of sources.
TABLES = (
    ('xNVSE/nvse/nvse/CommandTable.cpp', ADD),
    ('FOSE/src/fose/fose/CommandTable.cpp', ADD),
    ('JIP-LN-NVSE/jip_nvse.cpp', REG),
    ('JohnnyGuitarNVSE/JG/internal/JG/JohnnyCommands.cpp', REG),
    ('ShowOff-NVSE/SHOWOFF-NVSE/ShowOffNVSE.cpp', REG),
)
#: A command's second name: DEFINE_..._ALT...(name, alt, ...), or xNVSE's DEFINE_GET_INV...(name, alt, ...).
ALT = re.compile(r'DEFINE_\w*(?:ALT|INV)\w*\(\s*(\w+)\s*,\s*(\w+)')
#: Registered return type -> the kind of value the converter's inert read must have.
KINDS = {'Form': 'form', 'FRM': 'form', 'FORM': 'form', 'String': 'string', 'STR': 'string', 'Array': 'array',
         'ARR': 'array'}
#: A game's command table: rows of {name, second name, opcode, ...}, the script commands' opcodes from here on.
ROW_SIZE, FIRST_OPCODE, OPCODES = 0x28, 0x1000, 0x400
#: The games' second names a script could mean otherwise. See: docs/fork/nvse_script_language.md#short-names
AMBIGUOUS = frozenset({'this', 'save', 'an', 'craft'})


def _registered(path: Path, pattern: re.Pattern) -> dict:
    """{command name: kind} of one command table."""
    out = {}
    for match in pattern.finditer(path.read_text(encoding='utf-8', errors='replace')):
        if pattern is REG:
            name = match.group(2)
            kind = match.group(1) if match.group(1) in KINDS else match.group(3) or ''
        else:
            name, kind = match.group(1), match.group(2) or ''
        out[name] = KINDS.get(kind, 'number')
    return out


def _alternates(folder: Path) -> dict:
    """{command name: its second name} declared anywhere under `folder`."""
    out = {}
    for path in folder.rglob('*'):
        if path.suffix.lower() in ('.h', '.cpp'):
            out.update(ALT.findall(path.read_text(encoding='utf-8', errors='replace')))
    return out


def game_commands(exe: Path) -> list:
    """The script commands of a game program's own table, then their second names of four letters or more."""
    pe = pefile.PE(str(exe), fast_load=True)
    base, image = pe.OPTIONAL_HEADER.ImageBase, pe.get_memory_mapped_image()

    def text(address: int) -> str:
        """The C string at `address`, '' where none is."""
        at = address - base
        found = re.match(rb'\w+(?=\0)', image[at:at + 80]) if 0 < at < len(image) else None
        return found[0].decode('ascii') if found else ''

    best = []
    for match in re.finditer(re.escape(struct.pack('<I', FIRST_OPCODE)), image):
        row, names = match.start() - 8, []
        while row >= 0 and struct.unpack_from('<I', image, row + 8)[0] - FIRST_OPCODE in range(OPCODES):
            first, second = struct.unpack_from('<II', image, row)
            names.append((text(first), text(second)))
            row += ROW_SIZE
        best = max(best, names, key=len)
    return [first for first, _second in best if first] + [
        second for _first, second in best if len(second) > 3 and second.lower() not in AMBIGUOUS]


def main():
    """Read every table, add each command's second name with its kind, and write OUT sorted; a typed
    registration wins over an untyped one of the same name."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--sources', nargs='+', type=Path, default=[ROOT / 'references'])
    parser.add_argument('--exes', nargs='*', type=Path, default=[])
    args = parser.parse_args()
    kinds = {name.lower(): 'number' for exe in args.exes for name in game_commands(exe)}
    print(f'{len(kinds)} names in the games')
    for name, pattern in TABLES:
        path = next(folder / name for folder in args.sources if (folder / name).is_file())
        found = _registered(path, pattern)
        for name, alt in _alternates(path.parent).items():
            if name in found:
                found[alt] = found[name]
        for name, kind in found.items():
            if kinds.get(name.lower(), 'number') == 'number':
                kinds[name.lower()] = kind
    OUT.write_text(json.dumps(dict(sorted(kinds.items())), indent=0) + '\n', encoding='utf-8')
    print(f'Wrote {len(kinds)} functions -> {OUT}')


if __name__ == '__main__':
    main()
