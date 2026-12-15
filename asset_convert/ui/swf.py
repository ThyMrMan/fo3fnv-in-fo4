"""Reading and writing a SWF movie's tags.

The movie is opened, its tags listed, and written back; everything not
replaced is copied byte for byte. A tag is a u16 (code << 6 | length), length
0x3F meaning a u32 length follows. Sizes are in twips, 1/20 of a pixel.
"""

import struct
import zlib

# Tag codes this module names. Anything else round-trips as opaque bytes.
TAG_END = 0
TAG_EXPORT_ASSETS = 56
TAG_DEFINE_SCALING_GRID = 78

# Character-defining tags, keyed by code -> whether the id is the first u16.
# Used only to answer "which tag defines character N?", so every entry here
# puts the CharacterID at offset 0, which is true of every tag listed.
_DEFINES_CHARACTER = frozenset({
    2, 4, 6, 7, 10, 11, 13, 14, 20, 21, 22, 32, 33, 34, 35, 36, 37, 39,
    46, 48, 60, 75, 83, 84,
})


class Tag:
    """One SWF tag: a code and its opaque payload.

    Payload is kept as raw bytes rather than a parsed structure so that a tag
    this module does not understand survives a load/save round trip exactly.

    `force_long` remembers that the source used the 6-byte header form for a
    payload short enough for the 2-byte one. Both are legal and mean the same
    thing, but Bethesda's exporter emits the long form for some small tags, and
    re-encoding them shorter makes a "patched one shape" diff 160 bytes wide
    for no reason. Preserving the form keeps an untouched movie byte-identical,
    which is what lets the tests assert that ONLY the intended tags changed.
    """

    __slots__ = ('code', 'data', 'force_long')

    def __init__(self, code: int, data: bytes, force_long: bool = False):
        self.code = code
        self.data = bytes(data)
        self.force_long = force_long

    @property
    def character_id(self):
        """The CharacterID this tag defines, or None if it defines none."""
        if self.code in _DEFINES_CHARACTER and len(self.data) >= 2:
            return struct.unpack_from('<H', self.data, 0)[0]
        return None

    def __repr__(self):
        cid = self.character_id
        return (f'<Tag code={self.code} len={len(self.data)}'
                + (f' id={cid}' if cid is not None else '') + '>')


class Swf:
    """A parsed SWF: the stage header plus a flat list of top-level tags."""

    def __init__(self, version, frame_size, framerate, framecount, tags):
        self.version = version
        self.frame_size = frame_size      # raw RECT bytes, passed through
        self.framerate = framerate        # 8.8 fixed, as stored
        self.framecount = framecount
        self.tags = tags

    # -- reading ----------------------------------------------------------
    @classmethod
    def parse(cls, raw: bytes) -> 'Swf':
        sig = raw[:3]
        version = raw[3]
        if sig in (b'CWS', b'CFX'):
            body = zlib.decompress(raw[8:])
        elif sig == b'ZWS':
            import lzma
            # LZMA SWF stores a 4-byte compressed length then a raw 5-byte
            # LZMA props header; rebuild the .lzma framing decompress wants.
            props = raw[12:17]
            body = lzma.LZMADecompressor(
                format=lzma.FORMAT_ALONE,
                filters=None).decompress(props + b'\xff' * 8 + raw[17:])
        elif sig in (b'FWS', b'GFX'):
            body = raw[8:]
        else:
            raise ValueError(f'not a SWF (signature {sig!r})')

        off = _rect_end(body, 0)
        framerate, framecount = struct.unpack_from('<HH', body, off)
        off += 4
        frame_size = body[:_rect_end(body, 0)]

        tags = []
        while off < len(body):
            (packed,) = struct.unpack_from('<H', body, off)
            off += 2
            code = packed >> 6
            length = packed & 0x3F
            long_form = length == 0x3F
            if long_form:
                (length,) = struct.unpack_from('<I', body, off)
                off += 4
            tags.append(Tag(code, body[off:off + length],
                            force_long=long_form and length < 0x3F))
            off += length
            if code == TAG_END:
                break
        return cls(version, frame_size, framerate, framecount, tags)

    # -- writing ----------------------------------------------------------
    def serialize(self, compress: bool = True) -> bytes:
        body = bytearray(self.frame_size)
        body += struct.pack('<HH', self.framerate, self.framecount)
        for tag in self.tags:
            n = len(tag.data)
            # The long form is legal at ANY length; prefer the short one unless
            # the source used the long form here (see Tag.force_long).
            if n < 0x3F and not tag.force_long:
                body += struct.pack('<H', (tag.code << 6) | n)
            else:
                body += struct.pack('<HI', (tag.code << 6) | 0x3F, n)
            body += tag.data

        total = 8 + len(body)
        if compress:
            return b'CWS' + bytes([self.version]) + struct.pack('<I', total) \
                + zlib.compress(bytes(body), 9)
        return b'FWS' + bytes([self.version]) + struct.pack('<I', total) \
            + bytes(body)

    # -- lookup -----------------------------------------------------------
    def index_of_character(self, character_id: int) -> int:
        """Index into self.tags of the tag defining `character_id`.

        Raises rather than returning -1: every caller here is patching a
        character it has already established exists, so a miss means the input
        movie is not the one the patch was written against, and continuing
        would silently produce an unmodified file.
        """
        for i, tag in enumerate(self.tags):
            if tag.character_id == character_id:
                return i
        raise KeyError(f'no tag defines character {character_id}')

    def exports(self) -> dict:
        """{export_name: character_id} over every ExportAssets tag."""
        out = {}
        for tag in self.tags:
            if tag.code != TAG_EXPORT_ASSETS:
                continue
            (count,) = struct.unpack_from('<H', tag.data, 0)
            off = 2
            for _ in range(count):
                (cid,) = struct.unpack_from('<H', tag.data, off)
                off += 2
                end = tag.data.index(b'\x00', off)
                out[tag.data[off:end].decode('latin1')] = cid
                off = end + 1
        return out

    def scaling_grid_index(self, character_id: int):
        """Index of the DefineScalingGrid for `character_id`, or None."""
        for i, tag in enumerate(self.tags):
            if (tag.code == TAG_DEFINE_SCALING_GRID and len(tag.data) >= 2
                    and struct.unpack_from('<H', tag.data, 0)[0] == character_id):
                return i
        return None

    def next_character_id(self) -> int:
        used = [t.character_id for t in self.tags]
        return max([c for c in used if c is not None], default=0) + 1


# ---------------------------------------------------------------------------
# Bit-level writers
# ---------------------------------------------------------------------------


def _rect_end(body: bytes, off: int) -> int:
    """Byte offset just past the RECT starting at `off`."""
    nbits = body[off] >> 3
    return off + (5 + nbits * 4 + 7) // 8
