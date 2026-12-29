"""Converted assets kept on disk across builds: the value of a piece of work, keyed by everything it reads.

A key is the work's site and the bytes it reads (source files, images, settings); the value is pickled. Beside
it, `<entry>.ran` keeps the identity of every repo function that ran making it (ran_code, code_identity): an
entry whose functions all keep their identity is current, so an edit to code the work never ran keeps it. A
value stored without that record keeps every function of its module's import tree (code_tag.tagged_files). The
cache is this machine's only; an entry's time is when a build last used it (to the day: mark_used), and prune()
drops what no build used. The functions that made an entry count as run by the process that takes it (current,
count_makers), so a plugin built from it goes stale with them as if it had made it.

See: docs/fork/fo4_plugin_layout.md#code-identity
See: docs/fork/fo4_build_speed.md#items-kept-code
"""

import ast
import functools
import hashlib
import io
import json
import os
import pickle
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.texture.dds_codec import normal_dds
from asset_convert.texture.image_transcode import encode_dds
from fo4_import.base import dds_encode
from fo4_import.base.bc7 import bc7_dds
from fo4_import.base.file_stamps import files_under
from fo4_import.base.whole_files import mark, read_whole, replace_with
from fo4_import.nif import height
from fo4_import.nif.convert_static import glow_image, spec_image
from fo4_import.pipeline.code_identity import changed, hashes, relative, module_keys
from fo4_import.pipeline.code_tag import ROOT, tagged_files
from fo4_import.pipeline.ran_code import note, ran_while, refuse_unkept
from asset_convert import paths as data_paths

CACHE = data_paths.FO4_CACHE / 'work'
#: Days an entry of a cache prune() is given may go unused before it is deleted.
UNUSED_DAYS = 14
#: Seconds a used entry's time may lag before a lookup marks it again: prune() counts whole days.
MARK_EVERY = 86400
RAN_SUFFIX = '.ran'
#: A site's folder of per-group files, each naming its group's newest entries (store_latest).
LATEST = '_latest'
#: Entries store_latest keeps per group: two, so builds alternating between two versions of a face both hit.
LATEST_KEPT = 2
#: The file whose time is when prune() last swept, beside the caches.
PRUNED = CACHE.parent / 'pruned'
#: {code record digest (current_ran): the functions it names} of the records count_makers read.
MAKERS = {}


def key(site: str, inputs: tuple) -> str:
    """The key of `site`'s work on `inputs` (bytes, or values keyed by their repr)."""
    digest = hashlib.sha1(site.encode())
    for part in inputs:
        digest.update(b'\0' + (part if isinstance(part, bytes) else repr(part).encode()))
    return digest.hexdigest()


def _entry(site: str, inputs: tuple) -> Path:
    """The cache file of `site`'s work on `inputs`."""
    name = key(site, inputs)
    return CACHE / site / name[:2] / name


def ran_path(entry: Path) -> Path:
    """The record of the code that made cache file `entry`."""
    return entry.with_name(entry.name + RAN_SUFFIX)


def current_ran(entry: Path) -> 'str | None':
    """A SHA-1 of the code record of `entry` when every function in it keeps its identity; else None."""
    try:
        text = read_whole(ran_path(entry)).decode('utf-8')
    except OSError:
        return None
    return hashlib.sha1(text.encode()).hexdigest() if changed(json.loads(text)) is None else None


def count_makers(entry: Path, made_by: 'str | None') -> None:
    """Count the functions that made cache file `entry` as run here (ran_code.note); `made_by`: its current_ran(),
    one digest's record read once (None: nothing).
    See: docs/fork/fo4_build_speed.md#items-kept-code
    """
    if made_by is None:
        return
    if made_by not in MAKERS:
        MAKERS[made_by] = tuple(map(sys.intern, json.loads(read_whole(ran_path(entry)))))
    note(MAKERS[made_by])


def ran_of(site: str, inputs: tuple) -> dict:
    """{key: identity} of the functions that made `site`'s entry for `inputs`."""
    return json.loads(read_whole(ran_path(_entry(site, inputs))))


def stale_code(site: str, inputs: tuple) -> 'str | None':
    """The changed function that made `site`'s entry for `inputs` stale; None without an entry or a change."""
    try:
        return changed(ran_of(site, inputs))
    except OSError:
        return None


def module_ran(module: str) -> dict:
    """{key: identity} of every function in `module`'s import tree (store's fallback)."""
    rels = {relative(str(p)) for p in tagged_files(module).values()}
    return hashes(k for rel in rels if rel for k in module_keys(rel))


def write_ran(entry: Path, ran: dict) -> None:
    """Keep `ran` as `entry`'s code record."""
    replace_with(ran_path(entry), json.dumps(ran, sort_keys=True).encode('utf-8'))


def lookup(site: str, module: str, inputs: tuple, default=None):
    """The value kept for `site`, `inputs` while current(); else `default`."""
    if current(site, inputs) is None:
        return default
    return kept(site, inputs)


def kept(site: str, inputs: tuple):
    """The value kept for `site` and `inputs`, unchecked (current())."""
    return pickle.loads(read_whole(_entry(site, inputs)))


def current(site: str, inputs: tuple) -> 'str | None':
    """current_ran() of `site`'s entry for `inputs`, the entry marked used and its makers counted (count_makers) when
    current; None when absent or stale. `module` (lookup, store) does not decide the entry."""
    entry = _entry(site, inputs)
    try:
        used = entry.stat().st_mtime
    except OSError:
        return None
    made_by = current_ran(entry)
    if made_by is not None:
        mark_used(entry, used)
        count_makers(entry, made_by)
    return made_by


def mark_old(path: Path, used: float) -> bool:
    """Touch `path` unless `used` (its time) is under MARK_EVERY old; whether it was touched.
    See: docs/fork/fo4_build_speed.md#gun-parses
    """
    if time.time() - used < MARK_EVERY:
        return False
    mark(path)
    return True


def mark_used(entry: Path, used: float) -> None:
    """mark_old() `entry` and, when touched, its code record."""
    if mark_old(entry, used):
        mark(ran_path(entry))


def store(site: str, module: str, inputs: tuple, value, ran: 'dict | None' = None):
    """Keep `value` for `site` and `inputs`, made by the functions `ran` ({key: identity}; None: every function
    of `module`'s import tree); `value`. When another process holds the entry open (two mesh workers making the
    same map), its copy stands."""
    entry = _entry(site, inputs)
    entry.parent.mkdir(parents=True, exist_ok=True)
    if replace_with(entry, pickle.dumps(value)):
        write_ran(entry, ran if ran is not None else module_ran(module))
    return value


def store_latest(site: str, module: str, group: tuple, inputs: tuple, value, ran: 'dict | None' = None):
    """store() `value`, keeping `group`'s LATEST_KEPT newest entries under `site` (LATEST lists them) and deleting
    older ones, as an NPC's faces, so a replaced entry does not wait out UNUSED_DAYS; `value`.
    See: docs/fork/fo4_build_resources.md#disk
    """
    entry, marker = _entry(site, inputs), CACHE / site / LATEST / key(site, group)
    try:
        names = marker.read_text(encoding='utf-8').split()
    except OSError:
        names = []
    store(site, module, inputs, value, ran)
    names = [entry.name] + [n for n in names if n != entry.name]
    for name in names[LATEST_KEPT:]:
        old = CACHE / site / name[:2] / name
        old.unlink(missing_ok=True)
        ran_path(old).unlink(missing_ok=True)
    marker.parent.mkdir(parents=True, exist_ok=True)
    replace_with(marker, '\n'.join(names[:LATEST_KEPT]).encode('utf-8'))
    return value


def cached(site: str, module: str, inputs: tuple, make, read: bool = True):
    """make()'s value, kept for `site` and `inputs` with the code that ran making it (module notes); `read` False:
    only has it kept, and gives None."""
    if current(site, inputs) is not None:
        return kept(site, inputs) if read else None
    value, ran = ran_while(make)
    store(site, module, inputs, value, ran)
    return value if read else None


def signature(site: str, module: str, inputs: tuple, make) -> tuple:
    """(signature of the inputs and the kept value's code, cached()'s getter)."""
    getter = functools.partial(cached, site, module, inputs, make)
    getter(read=False)
    return f'{key(site, inputs)}:{current_ran(_entry(site, inputs))}', getter


def deferred(site: str, inputs: tuple, make) -> tuple:
    """signature() of this module's `site` work on `inputs`."""
    return signature(site, __name__, inputs, make)


def _spec_dds(source: bytes, smooth: float, red: 'int | None', channel: int = 3) -> bytes:
    """normal_dds() of spec_image(source, smooth, channel), made square (its longer side) as normal_dds needs, its
    red channel set to `red` when given."""
    image = spec_image(source, smooth, channel)
    side = max(image.shape[:2])
    if image.shape[0] != image.shape[1]:
        image = np.array(Image.fromarray(image, 'RGB').resize((side, side), Image.BILINEAR))
    if red is not None:
        image[:, :, 0] = red
    return normal_dds(image)


def reframed_dds(image: bytes, across: tuple, down: tuple, size: int) -> bytes:
    """encode_dds() of a `size`-pixel square resampled from image `image`: each output point at fraction p across
    (down) the image shows `image` at fraction a * p + b, (a, b) = `across` (`down`); black outside it."""
    source = Image.open(io.BytesIO(image)).convert('RGBA')
    (ax, bx), (ay, by) = across, down
    affine = (ax * source.width / size, 0.0, bx * source.width, 0.0, ay * source.height / size, by * source.height)
    return encode_dds(source.transform((size, size), Image.AFFINE, affine, Image.BICUBIC, fillcolor=(0, 0, 0, 255)))


def reframed_map(image: bytes, across: tuple, down: tuple, size: int) -> tuple:
    """deferred() reframed_dds of world map image `image`."""
    return deferred('reframed_map', (image, across, down, size),
                    functools.partial(reframed_dds, image, across, down, size))


def spec_map(source: bytes, smooth: float, red: 'int | None' = None, channel: int = 3) -> tuple:
    """deferred() FO4 specular map of `source`'s `channel` (_spec_dds)."""
    inputs = (source, smooth, red, channel)[:3 if channel == 3 else 4]
    return deferred('spec_map', inputs, functools.partial(_spec_dds, *inputs))


def _spec_height_dds(source: bytes, heights: bytes, *how) -> bytes:
    """_spec_dds(source, *how) as BC7, `heights` in its alpha and blue 0."""
    shine = np.array(Image.open(io.BytesIO(_spec_dds(source, *how))).convert('RGB'))
    shine[:, :, 2] = 0
    return bc7_dds(np.dstack([shine, height.pixels(heights, shine.shape[1::-1])]))


def spec_height_map(source: bytes, heights: bytes, smooth: float, red: 'int | None' = None, channel: int = 3) -> tuple:
    """deferred() specular map with a height map in its alpha (_spec_height_dds)."""
    inputs = (source, heights, smooth, red, channel)
    return deferred('spec_height_map', inputs, functools.partial(_spec_height_dds, *inputs))


def _height_dds(heights: bytes) -> bytes:
    """`heights` in the alpha of an even shine map, 255, 255, 0 (BC3 keeps it so).
    See: docs/fork/fo4_shader_mods.md#height
    """
    alpha = height.pixels(heights)
    return dds_encode.encode(np.dstack([np.full_like(alpha, v) for v in (255, 255, 0)] + [alpha]), dds_encode.BC3)


def height_map(heights: bytes) -> tuple:
    """deferred() map of a surface without shine, only heights (_height_dds)."""
    return deferred('height_map', (heights,), functools.partial(_height_dds, heights))


def _glow_dds(diffuse: bytes, glow: bytes, cut: 'int | None') -> bytes:
    """encode_dds() of glow_image(diffuse, glow, cut)."""
    return encode_dds(glow_image(diffuse, glow, cut))


def glow_map(diffuse: bytes, glow: bytes, cut: 'int | None') -> tuple:
    """deferred() FO4 glow map of FNV diffuse and glow map bytes (_glow_dds)."""
    return deferred('glow_map', (diffuse, glow, cut), functools.partial(_glow_dds, diffuse, glow, cut))


def prune(folders: tuple, days: int = UNUSED_DAYS) -> int:
    """Delete every file under `folders` (cache roots) no build used or wrote for `days` days, at most once a day
    (PRUNED's time); the count.
    See: docs/fork/fo4_build_speed.md#fixed
    """
    try:
        if time.time() - PRUNED.stat().st_mtime < 86400:
            return 0
    except OSError:
        pass
    PRUNED.parent.mkdir(parents=True, exist_ok=True)
    PRUNED.touch()
    before = time.time() - days * 86400
    old = [e for f in folders if Path(f).is_dir() for e in files_under(f) if e.stat().st_mtime < before]
    return sum(_unused(entry.path, before) for entry in old)


def _unused(path: str, before: float) -> bool:
    """Delete `path` unless another build used it since it was listed; whether it went."""
    try:
        if os.stat(path).st_mtime >= before:
            return False
        os.unlink(path)
    except OSError:
        return False
    return True


def versioned_inputs(version, inputs: tuple) -> tuple:
    """Work-cache inputs of a versioned site: `inputs` and its version."""
    return (*inputs, f'version {version}')


def lookup_versioned(site: str, version, inputs: tuple, default=None):
    """lookup() of versioned `site`'s value for `inputs` and `version`; else `default`."""
    return lookup(site, '', versioned_inputs(version, inputs), default)


def store_versioned(site: str, version, inputs: tuple, value):
    """store() `value` under versioned_inputs, with an empty code record; `value`."""
    return store(site, '', versioned_inputs(version, inputs), value, {})


def versioned(site: str, version, inputs: tuple, make, read: bool = True):
    """make()'s value, kept for `site` on `inputs` and `version` alone: the site's `<SITE>_VERSION`, bumped by hand
    when a result changes (tests/fo4_versions.py checks it), and no code record deciding it; `read` False: only has
    it kept, and gives None.
    See: docs/fork/fo4_build_speed.md#keys
    """
    if not read and current(site, versioned_inputs(version, inputs)) is not None:
        return None
    missing = object()
    value = lookup_versioned(site, version, inputs, missing)
    if value is missing:
        refuse_unkept()
        value = store_versioned(site, version, inputs, make())
    return value if read else None


def store_bytes(site: str, data: bytes) -> str:
    """Keep `data` once under `site`, keyed by its SHA-1 with an empty code record; the SHA-1."""
    digest = hashlib.sha1(data).hexdigest()
    if not _entry(site, (digest,)).exists():
        store(site, '', (digest,), data, {})
    return digest


def _bytes_entry(site: str, digest: str) -> 'tuple | None':
    """(store_bytes' entry of `digest` under `site`, its time) while it and its code record exist; else None. The
    record is always empty, so it is not read."""
    entry = _entry(site, (digest,))
    try:
        used = entry.stat().st_mtime
        ran_path(entry).stat()
    except OSError:
        return None
    return entry, used


def stored_bytes(site: str, digest: str) -> 'bytes | None':
    """The bytes store_bytes kept under `site` as `digest`, marked used; None when gone."""
    found = _bytes_entry(site, digest)
    if found is None:
        return None
    mark_used(*found)
    return pickle.loads(read_whole(found[0]))


def named_strings(package: str = 'fo4_import') -> set:
    """Every string constant in `package`'s code, where a site in use is named."""
    return {node.value for path in (ROOT / package).rglob('*.py') for node in ast.walk(ast.parse(path.read_bytes()))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def prune_unnamed(root: Path = CACHE) -> list:
    """Delete every site folder of work cache `root` that no code names (named_strings); their names.
    See: docs/fork/fo4_build_speed.md#keys
    """
    named = named_strings()
    gone = sorted(site.name for site in os.scandir(root) if site.is_dir() and site.name not in named)
    for name in gone:
        shutil.rmtree(Path(root) / name)
    return gone


def prune_unrecorded(folders: tuple) -> int:
    """Delete every file under `folders` (cache roots) that is no code record and has none: an entry no lookup
    takes, or a partial left by a stopped build (so run it with no build running); the count.
    See: docs/fork/fo4_build_speed.md#keys
    """
    bare = []
    for folder in folders:
        names = {entry.path for entry in files_under(folder)} if Path(folder).is_dir() else set()
        bare += [path for path in names if not path.endswith(RAN_SUFFIX) and path + RAN_SUFFIX not in names]
    for path in bare:
        os.unlink(path)
    return len(bare)
