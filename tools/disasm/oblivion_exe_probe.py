"""Read-only probe of an unpacked exe (Oblivion, Fallout 3, GECKs): strings, pointer xrefs, callers, disassembly,
static game settings and their readers, script command entries, and `push IMM` call sites.

    python tools/disasm/oblivion_exe_probe.py --exe <exe> --setting "fActionPoints"
    python tools/disasm/oblivion_exe_probe.py --exe <exe> --command GetIsSex
    python tools/disasm/oblivion_exe_probe.py --exe <exe> --push-call 0x27 --target 0x59bf50

See: docs/reference/python_tools.md#exe-probe
"""
import argparse
import collections
import re
import struct

import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32, CS_MODE_64

#: A game setting's name in the image: a type letter, a capital, then the rest, between NULs.
SETTING_NAME = re.compile(rb'(?<=\0)([fiubs][A-Z][A-Za-z0-9_:]{2,80})(?=\0)')
#: CommandInfo: long name, short name, opcode, help, needs parent, params, param table, execute, parse, eval.
COMMAND = struct.Struct('<IIIIHHIIII')
#: Opcodes of script and condition functions.
OPCODES = range(0x1000, 0x3000)


class Exe:
    """An exe's memory-mapped image (`img`, indexed by RVA), its image base and a capstone decoder."""

    def __init__(self, path):
        """Load the exe at `path`, 32- or 64-bit."""
        self.pe = pefile.PE(path)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.img = self.pe.get_memory_mapped_image()
        self.is64 = self.pe.FILE_HEADER.Machine == 0x8664
        self.ptr_size = 8 if self.is64 else 4
        self.md = Cs(CS_ARCH_X86, CS_MODE_64 if self.is64 else CS_MODE_32)
        self.md.detail = False

    def read(self, va, n):
        """`n` bytes of the image at `va`."""
        return self.img[va - self.base:va - self.base + n]

    def find_all(self, needle, step=1):
        """VAs of every occurrence of bytes `needle` in the image."""
        out, i = [], 0
        while (i := self.img.find(needle, i)) >= 0:
            out.append(self.base + i)
            i += step
        return out

    def find_str(self, s):
        """VAs of every occurrence of `s` (text or bytes)."""
        return self.find_all(s.encode('latin1') if isinstance(s, str) else s)

    def find_ptr(self, va):
        """Every location holding the little-endian pointer value `va`."""
        return self.find_all(struct.pack('<Q' if self.is64 else '<I', va), self.ptr_size)

    def section(self, name):
        """The section named `name` (b'.text', b'.rdata')."""
        return next(s for s in self.pe.sections if s.Name.rstrip(b'\x00') == name)

    def find_lea_rip(self, target_va):
        """x64 REX.W `lea reg, [rip + disp32]` (ModRM mod 00, rm 101) whose address is `target_va`. Approximate."""
        text = self.section(b'.text')
        rva0, img, out = text.VirtualAddress, self.img, []
        for off in range(rva0, rva0 + text.Misc_VirtualSize - 7):
            if 0x48 <= img[off] <= 0x4F and img[off + 1] == 0x8D and img[off + 2] & 0xC7 == 0x05:
                if self.base + off + 7 + struct.unpack_from('<i', img, off + 3)[0] == target_va:
                    out.append(self.base + off)
        return out

    def find_call_rel(self, target_va):
        """E8 rel32 CALLs whose target is `target_va` (approximate; scans .text)."""
        text = self.section(b'.text')
        rva0, img = text.VirtualAddress, self.img
        return [self.base + off for off in range(rva0, rva0 + text.Misc_VirtualSize - 5)
                if img[off] == 0xE8 and self.base + off + 5 + struct.unpack_from('<i', img, off + 1)[0] == target_va]

    def disasm(self, va, count=40):
        """Up to `count` instructions decoded linearly from `va`."""
        return list(self.md.disasm(self.read(va, count * 8), va))[:count]

    def dword(self, va):
        """The little-endian u32 at `va`, or None outside the image."""
        rva = va - self.base
        return struct.unpack_from('<I', self.img, rva)[0] if 0 <= rva <= len(self.img) - 4 else None

    def settings(self, pattern):
        """32-bit static settings {vtable, value, name} named by regex `pattern`: (name, value VA, default, readers)."""
        rdata = self.section(b'.rdata')
        vtables = range(self.base + rdata.VirtualAddress, self.base + rdata.VirtualAddress + rdata.Misc_VirtualSize)
        wanted = re.compile(pattern.encode())
        for match in SETTING_NAME.finditer(self.img):
            name = match.group(1).decode()
            if not wanted.search(match.group(1)):
                continue
            for ref in self.find_ptr(self.base + match.start(1)):
                if self.dword(ref - 8) in vtables:
                    raw = self.read(ref - 4, 4)
                    value = struct.unpack('<f', raw)[0] if name[0] == 'f' else struct.unpack('<i', raw)[0]
                    yield name, ref - 4, round(value, 6), self.find_ptr(ref - 4)

    def commands(self, name):
        """CommandInfo entries whose long or short name is `name`: (entry VA, its COMMAND fields)."""
        for text in self.find_str(b'\0' + name.encode() + b'\0'):
            for ref in self.find_ptr(text + 1):
                for entry in (ref, ref - 4):
                    fields = COMMAND.unpack(self.read(entry, COMMAND.size))
                    if fields[2] in OPCODES:
                        yield entry, fields

    def push_calls(self, imm, target=None):
        """`push imm` then a direct call within 3 instructions: (push VA, call target), only to `target` if given."""
        text = self.section(b'.text')
        code = self.img[text.VirtualAddress:text.VirtualAddress + text.Misc_VirtualSize]
        needle = bytes([0x6A, imm]) if imm < 0x80 else b'\x68' + struct.pack('<I', imm)
        at = 0
        while (at := code.find(needle, at)) >= 0:
            insns = list(self.md.disasm(code[at:at + 32], self.base + text.VirtualAddress + at))[:4]
            at += 1
            calls = [int(i.op_str, 16) for i in insns[1:] if i.mnemonic == 'call' and i.op_str.startswith('0x')]
            if insns and insns[0].mnemonic == 'push' and calls and target in (None, calls[0]):
                yield insns[0].address, calls[0]


def print_extras(e, a):
    """Print the --setting, --command and --push-call results asked for in parsed arguments `a`."""
    for name, va, value, readers in e.settings(a.setting) if a.setting else ():
        print(f'{name} value@{va:#x} = {value}  read at {", ".join(f"{r:#x}" for r in readers[:12])}')
    for entry, f in e.commands(a.command) if a.command else ():
        print(f'{entry:#x} opcode {f[2]:#x} needs ref {f[4]} params {f[5]} @ {f[6]:#x} '
              f'execute {f[7]:#x} parse {f[8]:#x} eval {f[9]:#x}')
    if a.push_call:
        target = int(a.target, 16) if a.target else None
        sites = list(e.push_calls(int(a.push_call, 16), target))
        rows = [(f'{s:#x}', f'{t:#x}') for s, t in sites] if target else \
            [(f'{t:#x}', str(n)) for t, n in collections.Counter(t for _, t in sites).most_common(20)]
        for row in rows:
            print(*row)


def main():
    """Parse the command line and print each probe asked for."""
    ap = argparse.ArgumentParser()
    ap.add_argument('--exe', required=True)
    ap.add_argument('--str', dest='s')
    ap.add_argument('--xref', help='hex VA; find 4-byte LE pointers to it')
    ap.add_argument('--callers', help='hex VA; find E8 CALLs targeting it')
    ap.add_argument('--lea', help='hex VA; x64 find LEA reg,[rip+disp] to it')
    ap.add_argument('--disasm', help='hex VA to disassemble from')
    ap.add_argument('--count', type=int, default=40)
    ap.add_argument('--setting', help='regex; static game settings, their defaults and the code reading them')
    ap.add_argument('--command', help="a script or condition function's CommandInfo by long or short name")
    ap.add_argument('--push-call', help='hex immediate; push IMM sites followed by a direct call')
    ap.add_argument('--target', help='hex VA; with --push-call, only calls to this function')
    a = ap.parse_args()
    e = Exe(a.exe)
    print_extras(e, a)
    if a.s:
        for h in e.find_str(a.s):
            print(f'{h:#x}')
    if a.xref:
        for h in e.find_ptr(int(a.xref, 16)):
            print(f'{h:#x}')
    if a.callers:
        for h in e.find_call_rel(int(a.callers, 16)):
            print(f'{h:#x}')
    if a.lea:
        for h in e.find_lea_rip(int(a.lea, 16)):
            print(f'{h:#x}')
    if a.disasm:
        for ins in e.disasm(int(a.disasm, 16), a.count):
            print(f'{ins.address:#x}: {ins.mnemonic}\t{ins.op_str}')


if __name__ == '__main__':
    main()
