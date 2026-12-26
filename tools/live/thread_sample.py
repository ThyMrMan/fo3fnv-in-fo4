"""Where every thread of a running 64-bit process is, to tell why it stopped answering: CPU time over a moment, then the
instruction and the return addresses on the stack, as module+RVA. Each thread is suspended only while it is read.

    py -3.14 -m tools.live.thread_sample PID [--seconds N] [--out FILE] [--dump FILE]

See: docs/fork/fo4_story_tests.md#hang
"""
import argparse
import bisect
import ctypes
import msvcrt
import struct
import sys
import time
from ctypes import wintypes as W
from pathlib import Path

K32 = ctypes.WinDLL('kernel32', use_last_error=True)
#: Process rights: query information, read memory.
PROCESS_RIGHTS = 0x0400 | 0x0010
#: Process right to list its handles, for a dump.
DUP_HANDLE = 0x0040
#: What a dump holds: the modules' data, handles, unloaded modules, what the stacks point at, thread times.
DUMP_TYPE = 0x1 | 0x4 | 0x20 | 0x40 | 0x1000
#: Thread rights: suspend and resume, get context, query information.
THREAD_RIGHTS = 0x0002 | 0x0008 | 0x0040
SNAP_THREADS = 4
#: CONTEXT (x64): size, offsets of ContextFlags, Rsp and Rip, and the flags for control and integer registers.
CONTEXT_SIZE, FLAGS_AT, RSP_AT, RIP_AT, CONTEXT_FLAGS = 1232, 0x30, 0x98, 0xF8, 0x100003
#: Stack bytes searched for return addresses, how many are listed, and how often a busy thread's position is read.
STACK_BYTES, FRAMES, POSITIONS = 16384, 24, 12
#: Share of the sampled time a thread must run to count as busy.
BUSY = 0.5


# ---------------------------------------------------------------------------
# Windows' structures and calls
# ---------------------------------------------------------------------------

class ThreadEntry(ctypes.Structure):
    """THREADENTRY32."""

    _fields_ = tuple((name, W.DWORD) for name in ('size', 'usage', 'tid', 'pid', 'base', 'delta', 'flags'))


class ModuleInfo(ctypes.Structure):
    """MODULEINFO."""

    _fields_ = (('base', ctypes.c_void_p), ('size', W.DWORD), ('entry', ctypes.c_void_p))


for _name, _result, _args in (
        ('OpenProcess', W.HANDLE, (W.DWORD, W.BOOL, W.DWORD)), ('OpenThread', W.HANDLE, (W.DWORD, W.BOOL, W.DWORD)),
        ('CloseHandle', W.BOOL, (W.HANDLE,)), ('CreateToolhelp32Snapshot', W.HANDLE, (W.DWORD, W.DWORD)),
        ('Thread32First', W.BOOL, (W.HANDLE, ctypes.POINTER(ThreadEntry))),
        ('Thread32Next', W.BOOL, (W.HANDLE, ctypes.POINTER(ThreadEntry))),
        ('SuspendThread', W.DWORD, (W.HANDLE,)), ('ResumeThread', W.DWORD, (W.HANDLE,)),
        ('GetThreadContext', W.BOOL, (W.HANDLE, ctypes.c_void_p)),
        ('GetThreadTimes', W.BOOL, (W.HANDLE,) + (ctypes.POINTER(ctypes.c_uint64),) * 4),
        ('ReadProcessMemory', W.BOOL, (W.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                       ctypes.POINTER(ctypes.c_size_t))),
        ('K32EnumProcessModulesEx', W.BOOL, (W.HANDLE, ctypes.c_void_p, W.DWORD, ctypes.POINTER(W.DWORD), W.DWORD)),
        ('K32GetModuleInformation', W.BOOL, (W.HANDLE, W.HMODULE, ctypes.POINTER(ModuleInfo), W.DWORD)),
        ('K32GetModuleBaseNameW', W.DWORD, (W.HANDLE, W.HMODULE, W.LPWSTR, W.DWORD))):
    getattr(K32, _name).restype, getattr(K32, _name).argtypes = _result, _args

MINIDUMP = ctypes.WinDLL('dbghelp', use_last_error=True).MiniDumpWriteDump
MINIDUMP.restype = W.BOOL
MINIDUMP.argtypes = (W.HANDLE, W.DWORD, W.HANDLE, W.DWORD) + (ctypes.c_void_p,) * 3


# ---------------------------------------------------------------------------
# Reading the process
# ---------------------------------------------------------------------------

def thread_ids(pid: int) -> list:
    """The ids of `pid`'s threads."""
    snap, entry, out = K32.CreateToolhelp32Snapshot(SNAP_THREADS, 0), ThreadEntry(), []
    entry.size = ctypes.sizeof(entry)
    more = K32.Thread32First(snap, ctypes.byref(entry))
    while more:
        if entry.pid == pid:
            out.append(entry.tid)
        more = K32.Thread32Next(snap, ctypes.byref(entry))
    K32.CloseHandle(snap)
    return out


def modules(process) -> list:
    """[(base, end, name)] of the process's modules, by base."""
    handles, needed, out = (W.HMODULE * 2048)(), W.DWORD(), []
    K32.K32EnumProcessModulesEx(process, handles, ctypes.sizeof(handles), ctypes.byref(needed), 3)
    for handle in handles[:needed.value // ctypes.sizeof(W.HMODULE)]:
        info, name = ModuleInfo(), ctypes.create_unicode_buffer(260)
        if K32.K32GetModuleInformation(process, handle, ctypes.byref(info), ctypes.sizeof(info)):
            K32.K32GetModuleBaseNameW(process, handle, name, 260)
            out.append((info.base, info.base + info.size, name.value))
    return sorted(out)


def read(process, address: int, size: int) -> bytes:
    """Up to `size` bytes at `address`, fewer at the end of what is mapped."""
    while size >= 8:
        buffer, got = ctypes.create_string_buffer(size), ctypes.c_size_t()
        if K32.ReadProcessMemory(process, address, buffer, size, ctypes.byref(got)):
            return buffer.raw[:got.value]
        size //= 2
    return b''


def cpu(thread) -> float:
    """Seconds of CPU `thread` has used."""
    times = [ctypes.c_uint64() for _ in range(4)]
    K32.GetThreadTimes(thread, *map(ctypes.byref, times))
    return (times[2].value + times[3].value) / 1e7


def registers(process, thread, stack: bool) -> tuple:
    """(instruction address, stack bytes) of `thread`, suspended for the read; the stack only when asked for."""
    raw = ctypes.create_string_buffer(CONTEXT_SIZE + 16)
    at = (ctypes.addressof(raw) + 15) & ~15
    ctypes.c_uint32.from_address(at + FLAGS_AT).value = CONTEXT_FLAGS
    if K32.SuspendThread(thread) == 0xFFFFFFFF:
        return 0, b''
    try:
        if not K32.GetThreadContext(thread, at):
            return 0, b''
        rip, rsp = (ctypes.c_uint64.from_address(at + off).value for off in (RIP_AT, RSP_AT))
        return rip, read(process, rsp, STACK_BYTES) if stack else b''
    finally:
        K32.ResumeThread(thread)


# ---------------------------------------------------------------------------
# Naming what was read
# ---------------------------------------------------------------------------

def named(mods: list, address: int) -> str:
    """`address` as module+RVA, '' outside every module."""
    at = bisect.bisect_right(mods, (address, float('inf'), '')) - 1
    return '%s+%X' % (mods[at][2], address - mods[at][0]) if at >= 0 and address < mods[at][1] else ''


def follows_call(code: bytes) -> bool:
    """Whether `code`, the 7 bytes before an address, ends in a call."""
    return code[2] == 0xE8 or any(code[7 - n] == 0xFF and code[8 - n] >> 3 & 7 == 2 for n in (2, 3, 4, 6, 7))


def frames(process, mods: list, stack: bytes) -> list:
    """The return addresses on `stack`, innermost first (stale ones included), at most FRAMES."""
    out = []
    for (value,) in struct.iter_unpack('<Q', stack[:len(stack) & ~7]):
        name = named(mods, value)
        if name and len(code := read(process, value - 7, 8)) == 8 and follows_call(code[:7]):
            out.append(name)
            if len(out) == FRAMES:
                break
    return out


# ---------------------------------------------------------------------------
# Sampling
# ---------------------------------------------------------------------------

def sample(pid: int, seconds: float = 2.0) -> list:
    """Each thread of `pid`, busiest first: `tid`, `busy` (share of `seconds` it ran), `at` (its instruction; a busy
    one's at POSITIONS moments) and `stack` (frames())."""
    process = K32.OpenProcess(PROCESS_RIGHTS, False, pid)
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    threads = {tid: handle for tid in thread_ids(pid) if (handle := K32.OpenThread(THREAD_RIGHTS, False, tid))}
    try:
        mods, before, began = modules(process), {tid: cpu(h) for tid, h in threads.items()}, time.perf_counter()
        time.sleep(seconds)
        lasted = time.perf_counter() - began
        busy = {tid: (cpu(h) - before[tid]) / lasted for tid, h in threads.items()}
        out = []
        for tid in sorted(threads, key=lambda t: -busy[t]):
            rip, stack = registers(process, threads[tid], True)
            at = [rip] + [registers(process, threads[tid], False)[0] for _ in range(POSITIONS if busy[tid] > BUSY else 0)]
            out.append({'tid': tid, 'busy': busy[tid], 'stack': frames(process, mods, stack),
                        'at': [named(mods, a) or hex(a) for a in dict.fromkeys(at)]})
        return out
    finally:
        for handle in (*threads.values(), process):
            K32.CloseHandle(handle)


def dump(pid: int, path: Path) -> None:
    """Writes a minidump of `pid` (DUMP_TYPE: stacks and what they point at, not the whole heap) to `path`."""
    process = K32.OpenProcess(PROCESS_RIGHTS | DUP_HANDLE, False, pid)
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        with open(path, 'wb') as out:
            if not MINIDUMP(process, pid, msvcrt.get_osfhandle(out.fileno()), DUMP_TYPE, None, None, None):
                raise OSError('MiniDumpWriteDump failed: 0x%X' % (ctypes.get_last_error() & 0xFFFFFFFF))
    finally:
        K32.CloseHandle(process)


def report(threads: list) -> str:
    """sample()'s threads as text, how many are busy first."""
    spinning = [t for t in threads if t['busy'] > BUSY]
    lines = ['%d threads, %d busy: %s' % (len(threads), len(spinning), 'a busy thread may be looping' if spinning
                                          else 'nothing runs, they wait on each other or on the system')]
    for t in threads:
        lines += ['', 'thread %d  busy %3.0f%%  at %s' % (t['tid'], 100 * t['busy'], ', '.join(t['at']))]
        lines += ['    %s' % name for name in t['stack']]
    return '\n'.join(lines) + '\n'


def main(argv=None) -> int:
    """Samples the process named on the command line and prints or writes the report."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pid', type=int)
    ap.add_argument('--seconds', type=float, default=2.0, help='how long CPU use is measured')
    ap.add_argument('--out', type=Path, help='write the report here instead of printing it')
    ap.add_argument('--dump', type=Path, help='also write a small memory dump here')
    args = ap.parse_args(argv)
    text = report(sample(args.pid, args.seconds))
    if args.dump:
        dump(args.pid, args.dump)
    if args.out:
        args.out.write_text(text, encoding='utf-8')
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
