"""Which repo functions ran in this process: sys.monitoring (PEP 669) reports each function's first start and is
told not to report it again, so it costs one event per function. capture() collects what runs inside it (it
re-arms the reports first), for a cache entry keyed on the code that made it. A capture holds only what its
own thread runs (a build's memory sampler and progress threads run beside every capture). A capture for a site
keeps everything that ran for that site in this process so far, so work a per-process memo did for an earlier
entry stays in every later entry's record.

See: docs/fork/fo4_plugin_layout.md#code-identity
See: docs/fork/fo4_build_speed.md#keys
"""

import atexit
import contextlib
import functools
import os
import sys
import threading

from fo4_import.pipeline.code_identity import SEP, hashes, relative

#: This module's sys.monitoring tool id and name (0-2 and 5 are the debugger, coverage, profiler, optimizer slots).
TOOL, NAME = 4, 'f3nv ran code'
#: The recording's own files (its audit hook runs inside every capture): never part of what made a value.
RECORDERS = frozenset(f'fo4_import/pipeline/{name}.py' for name in ('build_inputs', 'ran_code', 'code_identity',
                                                                     'code_tag', 'journal', 'journal_state'))
#: Every repo function key that ran in this process since start().
RAN = set()
#: {repo file: the keys of RAN in it}.
RAN_BY_FILE = {}
#: {site: every repo function key that ran inside a capture of that site in this process}.
SITES = {}
#: (thread id, set) of each capture open now, innermost last.
_CAPTURES = []
#: Build parts (docs/fork/fo4_plugin_layout.md#build-parts); `records` is the default.
RECORDS, MESHES, ARCHIVES, SCRIPTS = 'records', 'meshes', 'archives', 'scripts'
#: The environment variable naming the build part a process is in; a pool worker inherits its stage's.
PART_ENV = 'F3NV_BUILD_PART'
#: {build part: every repo function key that started while this process was in it} (enter_part).
PARTS = {}
#: The build part this process is in now ([None]: none entered).
_PART = [None]
#: Whether this process is inside kept_only().
_KEPT_ONLY = [False]


class NotKept(Exception):
    """Cached work no cache keeps, asked for inside kept_only()."""


def _started(code, offset: int):
    """Record `code`'s first start in this thread's captures: a repo function or class body (not a lambda,
    comprehension, module, or the __annotate__ Python makes for annotations, which its class or function's identity
    holds). It is reported again while another thread holds a capture, so that capture still sees it start."""
    rel = relative(code.co_filename)
    if rel is None or rel in RECORDERS or code.co_qualname.endswith(('>', '__annotate__')):
        return sys.monitoring.DISABLE
    key, me = rel + SEP + code.co_qualname, threading.get_ident()
    RAN.add(key)
    RAN_BY_FILE.setdefault(rel, set()).add(key)
    if _PART[0] is not None:
        PARTS[_PART[0]].add(key)
    for owner, seen in tuple(_CAPTURES):
        if owner == me:
            seen.add(key)
    return sys.monitoring.DISABLE if all(owner == me for owner, _ in tuple(_CAPTURES)) else None


def start() -> None:
    """Report repo functions' first starts in this process from now on (again harmless)."""
    if sys.monitoring.get_tool(TOOL) == NAME:
        return
    sys.monitoring.use_tool_id(TOOL, NAME)
    sys.monitoring.register_callback(TOOL, sys.monitoring.events.PY_START, _started)
    sys.monitoring.set_events(TOOL, sys.monitoring.events.PY_START)
    atexit.register(stop)


def enter_part(part: 'str | None') -> 'str | None':
    """Note each repo function's first start in build `part` from now on, the reports re-armed when the part
    changes (None, or not reporting: nothing); the part this process was in.
    See: docs/fork/fo4_plugin_layout.md#build-parts
    """
    was = _PART[0]
    if not part or part == was or sys.monitoring.get_tool(TOOL) != NAME:
        return was
    _PART[0] = part
    PARTS.setdefault(part, set())
    os.environ[PART_ENV] = part
    sys.monitoring.restart_events()
    return was


def part_now() -> 'str | None':
    """The build part this process is in (enter_part), None outside one."""
    return _PART[0]


def stop() -> None:
    """Stop reporting (at exit, before module globals are torn down)."""
    if sys.monitoring.get_tool(TOOL) == NAME:
        sys.monitoring.set_events(TOOL, 0)
        sys.monitoring.register_callback(TOOL, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(TOOL)


def note(keys) -> None:
    """Count repo functions `keys` as run here: those a kept value was made by, so what reads it goes stale with them.
    See: docs/fork/fo4_build_speed.md#items-kept-code
    """
    for key in [k for k in keys if k not in RAN]:
        RAN_BY_FILE.setdefault(key.split(SEP)[0], set()).add(key)
    RAN.update(keys)
    if _PART[0] is not None:
        PARTS[_PART[0]].update(keys)
    for owner, seen in tuple(_CAPTURES):
        if owner == threading.get_ident():
            seen.update(keys)


@contextlib.contextmanager
def kept_only():
    """Inside the block, cached work raises NotKept instead of being made (refuse_unkept)."""
    was, _KEPT_ONLY[0] = _KEPT_ONLY[0], True
    try:
        yield
    finally:
        _KEPT_ONLY[0] = was


def refuse_unkept() -> None:
    """Raise NotKept inside kept_only(): called where cached work would be made."""
    if _KEPT_ONLY[0]:
        raise NotKept


@contextlib.contextmanager
def capture(site=None):
    """A set filled with the key of every repo function that starts inside the block (re-arming every report);
    given `site` (hashable), it is SITES[site]: also what ran in this process's earlier captures of `site`."""
    start()
    seen = set() if site is None else SITES.setdefault(site, set())
    held = threading.get_ident(), seen
    _CAPTURES.append(held)
    sys.monitoring.restart_events()
    try:
        yield seen
    finally:
        del _CAPTURES[max(i for i, open_now in enumerate(_CAPTURES) if open_now is held)]


def site_of(make):
    """The code `make` runs (through functools.partial and bound methods), standing for its site."""
    while isinstance(make, functools.partial):
        make = make.func
    make = getattr(make, '__func__', make)
    return getattr(make, '__code__', type(make))


@functools.cache
def cached_function(key: str) -> bool:
    """Whether repo function `key` is wrapped by a functools cache (a memo its callers skip into)."""
    rel, qualname = key.split(SEP)
    found = sys.modules.get(rel.removesuffix('.py').replace('/', '.'))
    for part in qualname.split('.'):
        found = getattr(found, part, None)
    return hasattr(found, 'cache_info')


def ran_alone(make) -> tuple:
    """(make()'s value, {key: identity}): what ran inside this call, plus everything that ran in this process
    (RAN_BY_FILE) in a file this call ran in or a file holding a cached function (cached_function) its site ran
    before: a memo's work, filled by any caller, without other entries' code (ran_while keeps all of the site's).
    See: docs/fork/fo4_build_speed.md#keys
    """
    refuse_unkept()
    earlier = SITES.setdefault(site_of(make), set())
    before = set(earlier)
    with capture() as mine:
        value = make()
    earlier |= mine
    files = {k.split(SEP)[0] for k in mine} | {k.split(SEP)[0] for k in before if cached_function(k)}
    return value, hashes(mine.union(*(RAN_BY_FILE.get(f, ()) for f in files)))


def ran_while(make) -> tuple:
    """(make()'s value, {key: identity} of what ran for site_of(make) so far)."""
    refuse_unkept()
    with capture(site_of(make)) as seen:
        value = make()
    return value, hashes(seen)
