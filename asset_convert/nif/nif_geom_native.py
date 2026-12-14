"""Patch 13: native read and write for the NIF geometry-data blocks.

PyFFI still decides every layout: `build_plan` lowers its own filtered attribute list to a flat
`[(opcode, count), ...]` plan for the extension, and returns None for anything it does not know, so that block
is read by PyFFI unchanged. Output is byte-equal to PyFFI's.

See: docs/commentary/asset_convert_nif.md
"""

import os
import sys

from asset_convert import paths

_NATIVE = None
_NUMPY = None


def _numpy():
    global _NUMPY
    if _NUMPY is None:
        try:
            import numpy
        except ImportError:
            _NUMPY = False
        else:
            _NUMPY = numpy
    return _NUMPY or None


def native():
    """The compiled extension, or None if unavailable/disabled."""
    global _NATIVE
    if _NATIVE is None:
        if os.environ.get('TESCONV_NO_NATIVE_GEOM'):
            _NATIVE = False
            return None
        if _numpy() is None:
            _NATIVE = False
            return None
        try:
            import importlib.machinery
            import importlib.util
            import sysconfig
            mod = '_nifgeom_native'
            if mod in sys.modules:
                _NATIVE = sys.modules[mod]
                return _NATIVE
            dist = str(paths.NATIVE_DIST)
            suffix = sysconfig.get_config_var('EXT_SUFFIX') or '.pyd'
            path = os.path.join(dist, mod + suffix)
            if not os.path.exists(path):
                _NATIVE = False
                return None
            loader = importlib.machinery.ExtensionFileLoader(mod, path)
            spec = importlib.util.spec_from_loader(mod, loader, origin=path)
            m = importlib.util.module_from_spec(spec)
            sys.modules[mod] = m
            spec.loader.exec_module(m)
            _NATIVE = m
        except Exception:
            _NATIVE = False
    return _NATIVE or None


# ---------------------------------------------------------------------------
# The hook: Array.read / Array.write for flat float element types.
# ---------------------------------------------------------------------------

# element type name -> component count
_FLAT_FLOAT_ELEMS = {
    'Vector3': 3,
    'Color4': 4,
    'TexCoord': 2,
    'Vector4': 4,
    'Quaternion': 4,
}

_INSTALLED = False


def _holder_names(cls):
    names = _HOLDER_NAME_CACHE.get(cls)
    if names is None:
        seen = set()
        out = []
        for a in cls._get_attribute_list():
            if a.name in seen:
                continue
            seen.add(a.name)
            out.append('_%s_value_' % a.name)
        names = tuple(out)
        _HOLDER_NAME_CACHE[cls] = names
    return names


_HOLDER_NAME_CACHE = {}


def install():
    """Patch Array.read/Array.write.  Idempotent; returns True if active."""
    global _INSTALLED
    if _INSTALLED:
        return True
    mod = native()
    if mod is None:
        return False

    from pyffi.object_models.xml.array import Array, _ListWrap

    orig_read = Array.read
    orig_write = Array.write

    def _flat_spec(self):
        """(ncomp, holder_names) if this array is bulk-copyable, else None."""
        et = getattr(self, '_elementType', None)
        if et is None:
            return None
        ncomp = _FLAT_FLOAT_ELEMS.get(et.__name__)
        if ncomp is None:
            return None
        names = _holder_names(et)
        # The element must be EXACTLY ncomp unconditional float components in
        # declaration order; anything else falls back.
        if len(names) != ncomp:
            return None
        return (ncomp, names)

    def read(self, stream, data):
        spec = _flat_spec(self)
        if spec is None:
            return orig_read(self, stream, data)
        ncomp, names = spec
        self._elementTypeArgument = self.arg
        len1 = self._len1()
        if len1 > 0x10000000:
            raise ValueError('array too long (%i)' % len1)
        del self[0:self.__len__()]

        et = self._elementType
        tmpl = self._elementTypeTemplate
        argm = self._elementTypeArgument
        try:
            if self._count2 is None:
                total = len1
                rows = ((self, len1),)
            else:
                rows = []
                total = 0
                for i in range(len1):
                    len2i = self._len2(i)
                    if len2i > 0x10000000:
                        raise ValueError('array too long (%i)' % len2i)
                    row = _ListWrap(et, parent=self)
                    rows.append((row, len2i))
                    total += len2i
        except Exception:
            return orig_read(self, stream, data)

        nbytes = total * ncomp * 4
        buf = stream.read(nbytes)
        if len(buf) != nbytes:
            # Truncated: rewind and let PyFFI raise exactly as it would have.
            stream.seek(-len(buf), 1)
            del self[0:self.__len__()]
            return orig_read(self, stream, data)

        holders = []
        for row, count in rows:
            for _ in range(count):
                elem = et(template=tmpl, argument=argm, parent=row)
                for n in names:
                    holders.append(getattr(elem, n))
                row.append(elem)
        mod.fill_floats(buf, 0, holders)
        if self._count2 is not None:
            for row, _count in rows:
                self.append(row)
        return None

    def write(self, stream, data):
        spec = _flat_spec(self)
        if spec is None:
            return orig_write(self, stream, data)
        ncomp, names = spec
        self._elementTypeArgument = self.arg
        len1 = self._len1()
        if len1 != self.__len__():
            return orig_write(self, stream, data)
        if len1 > 0x10000000:
            raise ValueError('array too long (%i)' % len1)
        holders = []
        try:
            if self._count2 is None:
                for elem in list.__iter__(self):
                    for n in names:
                        holders.append(getattr(elem, n))
            else:
                for i, row in enumerate(list.__iter__(self)):
                    if len(row) != self._len2(i):
                        return orig_write(self, stream, data)
                    for elem in list.__iter__(row):
                        for n in names:
                            holders.append(getattr(elem, n))
        except AttributeError:
            return orig_write(self, stream, data)
        stream.write(mod.pack_floats(holders))
        return None

    Array.read = read
    Array.write = write
    _INSTALLED = True
    return True
