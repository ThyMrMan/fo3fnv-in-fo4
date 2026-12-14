"""FO3/FNV export text -> a binary Fallout 4 plugin.

Layout:

- base/   the writer and the tables every domain shares

Sits beside record_convert and reuses its record framing; only the FO4 layouts
live here. Deliberately empty of imports, like record_convert.

See: docs/fork/research/fo4_target.md#pipeline
"""
