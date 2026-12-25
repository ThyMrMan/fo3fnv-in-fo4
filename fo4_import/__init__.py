"""FO3/FNV export text -> a binary Fallout 4 plugin.

Layout:

- base/   the writer and the tables every domain shares

Sits beside record_convert and reuses its record framing; only the FO4 layouts
live here. Imports only os, like record_convert nothing of ours: it runs before
anything of the package loads numpy, so every program of it gets one math thread.

See: docs/fork/research/fo4_target.md#pipeline
See: docs/commentary/performance.md#blas-threads-commit
"""

import os

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
