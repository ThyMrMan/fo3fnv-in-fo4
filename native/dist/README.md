# Prebuilt native artifacts

**Committed on purpose:** the conversion needs them, and most machines
running it have no C++ compiler.

| Artifact | Kind | Source | Used by |
|---|---|---|---|
| `_nifgeom_native.<abi>.pyd` | Python extension (64-bit) | `../src/nifgeom/` | `asset_convert.nif.nif_geom_native` — reading and writing NIF geometry arrays; built by `python native/build.py` |
| `f3_zlib.dll` | plain shared library (64-bit, ctypes; any Python version) | `../src/f3_zlib/` (zlib 1.4's deflate, unmodified) | `fo4_import.base.pinned_zlib` — every compressed byte the FO4 build writes; built by `python -m tools.generators.gen_native_c f3_zlib` ([why](../../docs/fork/fo4_pipeline.md#pinned-zlib)) |
| `xwma_enc.exe` | standalone program (64-bit) | `../src/xwma/` (Xwma-Codec's encoder, GPL-3.0, changed so Microsoft's decoder plays it) | `fo4_import.spike.voice` — the audio of every FO4 voice file, a batch of lines a launch, and `stereo_files`, its music; built by `python -m tools.generators.gen_native_c xwma_enc` ([why](../../docs/fork/fo4_ck_replacements.md#xwma-spike)) |
| `f3_bc1.dll` | plain shared library (64-bit, ctypes; any Python version) | `../src/bc1/` (our BC1 encoder, `dds_encode.bc1_blocks` in C) | `fo4_import.base.dds_encode` — face and terrain LOD textures; built by `python -m tools.generators.gen_native_c f3_bc1` ([why](../../docs/fork/fo4_facegen_plan.md#own-dds-encoder)) |

Only runtime artifacts belong here. The `.lib`, `.exp` and `.obj` files MSVC
writes go to `../build/`, which is gitignored.

## The ABI tag matters

The filename carries a Python ABI tag (`cp314-win_amd64` = CPython 3.14,
64-bit Windows), and only a matching interpreter can import it. On any other
one, rebuild with:

    python native/build.py

That needs "Build Tools for Visual Studio" with the C++ workload; the script
finds MSVC through `vswhere`.
