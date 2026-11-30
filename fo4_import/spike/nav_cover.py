"""FNV's navmesh cover as FO4's: the NVNM cover array, its triangle mappings and the triangles' cover flags.

FNV keeps a 4-bit cover value and two end bits for each of a triangle's first two edges in its cover flags (its
NVCA lists the triangles with any). FO4's flags only name the edges with cover; an array of cover edges holds each
one's height, the heights it joins and how far to step out at each end, and a mapping leads a triangle's edge there.

See: docs/fork/fo4_pipeline.md#navmesh-cover
"""

import struct

#: FO4 cover edge: first and second vertex (left and right as an actor faces the wall), packed data.
COVER = struct.Struct('<HHI')
#: FO4 cover mapping: triangle << 2 | edge, cover edge.
MAPPING = struct.Struct('<HH')
#: FNV cover values: the first that is cover (a ledge; 0 an open edge, 1 a wall with none) and the tallest.
LEDGE, MAX_VALUE = 2, 15
#: FO4 heights: its tallest, and its ledge (a height step is 8 units; FNV's value step is 16).
MAX_HEIGHT, LEDGE_HEIGHT = 31, 2
#: FNV's end bits beside an edge's cover value: the actor can step out at its first vertex, at its second.
OUT_AT_FIRST, OUT_AT_SECOND = 0x10, 0x20
#: FO4's step-out distance (8-unit steps) written for FNV's end bit: vanilla's most common.
STEP_OUT = 1
#: Shifts of the packed data: height, joined heights left and right, step-out left and right, first of a chain.
HEIGHT, JOIN_LEFT, JOIN_RIGHT, OUT_LEFT, OUT_RIGHT, CHAIN = 3, 8, 11, 14, 17, 31


def height(value: int) -> int:
    """FNV cover `value` (16-unit steps) as FO4's height (8-unit steps)."""
    if value == LEDGE:
        return LEDGE_HEIGHT
    return MAX_HEIGHT if value == MAX_VALUE else value * 2


def edges(tris: list) -> list:
    """[(left vertex, right vertex, height, end bits, triangle, edge)] of FNV triangles' outside edges with cover.

    FO4 takes cover on an edge no triangle or edge link is joined to.
    """
    out = []
    for index, tri in enumerate(tris):
        for slot in (0, 1):
            value = tri[7] >> 6 * slot
            if value & 0xF >= LEDGE and tri[3 + slot] < 0 and not tri[6] >> slot & 1:
                out.append((tri[slot + 1], tri[slot], height(value & 0xF), value, index, slot))
    return out


def chains(found: list) -> list:
    """edges() as runs that share their end vertices, left to right; a closed run ends where it starts."""
    starts, out, left = {}, [], dict.fromkeys(found)
    for edge in found:
        starts.setdefault(edge[0], edge)
    ends = {edge[1] for edge in found}
    for edge in sorted(found, key=lambda e: e[0] in ends):
        run = []
        while edge in left:
            del left[edge]
            run.append(edge)
            edge = starts.get(edge[1])
        if run:
            out.append(run)
    return out


def _join(a: tuple, b: tuple) -> int:
    """The height (32-unit steps, at least 1) two joined cover edges share."""
    return max(1, min(a[2], b[2]) >> 2)


def _data(run: list, i: int) -> int:
    """The packed data of cover edge `i` of chain `run`."""
    edge, closed = run[i], run[-1][1] == run[0][0]
    data = edge[2] << HEIGHT | (i == 0) << CHAIN
    if i or closed:
        data |= _join(run[i - 1], edge) << JOIN_LEFT
    if i + 1 < len(run) or closed:
        data |= _join(edge, run[(i + 1) % len(run)]) << JOIN_RIGHT
    if edge[3] & OUT_AT_SECOND:
        data |= STEP_OUT << OUT_LEFT
    return data | STEP_OUT << OUT_RIGHT if edge[3] & OUT_AT_FIRST else data


def cover(tris: list) -> tuple:
    """(cover edges packed, mappings packed, {triangle: cover flags}) of FNV triangles (navmesh.FNV_TRIANGLE)."""
    packed, maps, flags = [], [], {}
    for run in chains(edges(tris)):
        for i, edge in enumerate(run):
            maps.append(MAPPING.pack(edge[4] << 2 | edge[5], len(packed)))
            packed.append(COVER.pack(*edge[:2], _data(run, i)))
            flags[edge[4]] = flags.get(edge[4], 0) | 1 << edge[5]
    return packed, maps, flags
