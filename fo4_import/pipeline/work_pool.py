"""Cached work made ahead in worker processes, so a build that then asks for each piece in its own order finds it kept.

A job is what one record needs (the meshes an armor wears, say). The main process first runs every job on kept
values alone (ran_code.kept_only); a job that would have to make something goes to a worker. Workers only fill the
work and mesh caches. They name no FormID, count nothing and write nothing into the build's data folder, so the
records and files are the same whatever order they finish in, and the same with no pool at all. A job that fails is
left for the build to meet, and count or raise, in its turn.

See: docs/fork/fo4_build_speed.md#items-pool
"""

import concurrent.futures

from core.build_resources import pool_workers
from core.process_job import join_pool_job
from fo4_import.base.source_fault import SourceFault
from fo4_import.pipeline import mesh_cache, work_cache
from fo4_import.pipeline.ran_code import NotKept, kept_only
from fo4_import.pipeline.stage_timer import counted

#: What a worker commits, for the worker count (build_resources.pool_workers).
WORKER_BYTES = 768 << 20
#: Fewer jobs than this are left to the build: starting the workers takes longer.
FEWEST = 4
#: What a worker process runs a job with (_start).
_worker = {}


def _start(caches: tuple, maker, args: tuple) -> None:
    """A worker's start: the caller's caches, maker(*`args`) to run jobs."""
    join_pool_job()
    work_cache.CACHE, mesh_cache.CACHE = caches
    _worker['run'] = maker(*args)


def _run(job) -> None:
    """Run `job` in this worker, a failure left to the build (module notes)."""
    try:
        _worker['run'](job)
    except Exception:
        return


def kept(run, job) -> bool:
    """Whether run(`job`) needs nothing made: every value it asks for is kept, or its source file is at fault."""
    try:
        with kept_only():
            run(job)
    except NotKept:
        return False
    except SourceFault:
        return True
    return True


def fill(jobs: list, run, worker: tuple, unit: str) -> int:
    """Make what the caches lack of `jobs` in worker processes, each running a job with maker(*args) of `worker`
    ((maker, args), picklable) as this process does with `run`; how many jobs were sent."""
    todo = [job for job in jobs if not kept(run, job)]
    if len(todo) < FEWEST:
        return 0
    started = ((work_cache.CACHE, mesh_cache.CACHE), *worker)
    with concurrent.futures.ProcessPoolExecutor(pool_workers(WORKER_BYTES, len(todo)), initializer=_start,
                                                initargs=started) as pool:
        for _ in counted(pool.map(_run, todo, chunksize=1), len(todo), unit):
            continue
    return len(todo)
