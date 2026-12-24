"""Record readers, the plugin writer and FO3/FNV record rules that fo4_import and script_convert share.

- base/         the export text reader, the plugin reader and the writer
- dialogue/     which topics and lines reach the player
- packages/     packages that scripts and patrol points give actors
- actors/       flee margin and corpse rules
- navmesh/      pathgrids, land heights and navmesh constants
- record_types/ FO3/FNV record rules
- generated/    tables a tool wrote (see its README)

No imports here: every leaf module runs this file first.
"""
