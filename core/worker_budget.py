"""The parallel-worker count every stage asks for.

`TESCONV_WORKERS`, a positive integer, is the user's choice and wins: the Fallout 4 app sets it, and child
processes and pool workers inherit it. Otherwise it is the logical CPU count minus 3, at least 1. Never more than
the machine has.
"""
import os

__all__ = ["worker_count", "cpu_total", "WORKERS_ENV_VAR"]

WORKERS_ENV_VAR = "TESCONV_WORKERS"


def cpu_total() -> int:
    """Total logical CPUs on this machine (never below 1)."""
    return max(1, os.cpu_count() or 4)


def worker_count() -> int:
    """Number of parallel workers a pipeline stage should use.

    The user's ``TESCONV_WORKERS`` choice wins if set; otherwise the default is
    ``cpu_total() - 3`` floored at 1. Always clamped to ``[1, cpu_total()]``.
    """
    total = cpu_total()

    override = os.environ.get(WORKERS_ENV_VAR, "").strip()
    if override:
        try:
            chosen = int(override)
        except ValueError:
            chosen = 0
        if chosen > 0:
            return max(1, min(chosen, total))

    return max(1, total - 3)
