#!/usr/bin/env python3
"""A NIF's header, and the block classes a game's exe can build (read from its RTTI)."""
import re
import struct


def ru32(b, o):
    return struct.unpack_from('<I', b, o)[0]


def ru16(b, o):
    return struct.unpack_from('<H', b, o)[0]


def parse_header(b):
    """Decode the header far enough to walk the block payloads."""
    nl = b.index(b'\n')
    o = nl + 1
    o += 4 + 1 + 4          # version, endian, user version
    nb = ru32(b, o); o += 4
    o += 4                  # bs stream version
    for _ in range(3):      # author / process script / export script
        ln = b[o]; o += 1 + ln
    nt = ru16(b, o); o += 2
    types = []
    for _ in range(nt):
        ln = ru32(b, o); o += 4
        types.append(b[o:o + ln].decode('latin-1')); o += ln
    tidx = [ru16(b, o + 2 * i) for i in range(nb)]; o += 2 * nb
    sizes = [ru32(b, o + 4 * i) for i in range(nb)]; o += 4 * nb
    ns = ru32(b, o); o += 4
    o += 4                  # max string length
    for _ in range(ns):
        ln = ru32(b, o); o += 4
        o += ln
    ng = ru32(b, o); o += 4
    o += 4 * ng
    return dict(nb=nb, types=types, tidx=tidx, sizes=sizes, hdr_end=o)


def rtti_names(exe):
    """Set of class names with RTTI type descriptors in the executable.

    The descriptors are plain strings in the file's data sections, so the raw
    bytes of an unpacked exe hold every one.
    """
    with open(exe, 'rb') as fh:
        img = fh.read()
    return {m.group(1).decode('latin-1')
            for m in re.finditer(rb'\.\?AV([A-Za-z_][A-Za-z0-9_]*)@@', img)}
