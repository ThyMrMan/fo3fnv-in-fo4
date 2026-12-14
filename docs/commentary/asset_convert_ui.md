# asset_convert/ui/ui_menus.py - Oblivion UI in Skyrim

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/ui/swf.py`, `asset_convert/ui/ui_cursor.py`, `asset_convert/ui/ui_menus.py`, `tests/test_ui_convert.py`

## The approach: reskin, never rebuild
<a id="approach-reskin-never-rebuild"></a>

`ui_menus.patch_message_box` opens the user's own vanilla `messagebox.swf` and
replaces **character definitions only**. Every AS2 class, every
`GameDelegate` callback and the whole timeline are copied through untouched.

That is the entire safety argument. `asset_convert/ui/swf.py` round-trips an
unmodified movie **byte-identically** (including Bethesda's use of the 6-byte
tag header for short tags — `Tag.force_long`), so any difference in the output
is a change the patch made deliberately, and the test asserts exactly which
characters may differ. The engine's interface contract with the movie cannot
drift: a bad reskin looks wrong, it never stops responding.

No Bethesda asset is redistributed — every input is read off the machine the
tool runs on, like the rest of the pipeline.

---
