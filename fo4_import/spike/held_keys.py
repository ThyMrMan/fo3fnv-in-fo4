"""Which generated records of a master a plugin's own edits reach.

A mod holding a master's gun, person or armor changes that record, so in game its version wins over the master's,
as any plugin lower in the load order does. Our build makes further records of the same source (the person's NPC_,
the gun's mods and keywords) under generated ids. Those are the mod's edit too: a generated record is held when its
ledger key names a record the plugin holds, or one carrying its edit (edits_inside), by FormID or EditorID. Dialogue is not judged here: a line's edits are
put on the master's own copy of it (line_edits), and a quest's topics and scenes hold no text of their own.

See: docs/fork/fo4_plugin_layout.md#mod-edits
"""

import re

from fo4_import.base.master_ledgers import source_ids
from fo4_import.pipeline.export_index import export_masters, held_types, own_records
from fo4_import.spike.npcs import MADE_SITE

#: The kinds of made record (a key's first word) that only carry dialogue.
DIALOGUE = frozenset({'INFO', 'DIAL', 'DLBR', 'SCEN', 'QUST', 'SMQN'})
#: A word of a key that can be an EditorID.
WORD = re.compile(r'\w{4,}')


class Holds:
    """Whether a master's generated record comes of a record the plugin overrides: Holds(site, key)."""

    def __init__(self, export_dir, carriers: 'dict | None' = None):
        """The masters' records the plugin exported at `export_dir` holds, and `carriers` (edits_inside.Edits)."""
        own = len(export_masters(str(export_dir)))
        held = [rec for sig in held_types(export_dir) for rec in own_records(export_dir, sig)
                if int(rec['FormID'], 16) >> 24 < own] + [rec for _, rec in (carriers or {}).values()]
        self.ids = frozenset(int(rec['FormID'], 16) for rec in held)
        self.names = frozenset(rec['EditorID'].lower() for rec in held if rec.get('EditorID'))

    def __call__(self, site: str, key) -> bool:
        """Whether `key` at ledger `site` names one, dialogue aside."""
        if site == MADE_SITE and str(key).split(' ', 1)[0] in DIALOGUE:
            return False
        named = WORD.findall(key.lower()) if isinstance(key, str) else ()
        return not self.ids.isdisjoint(source_ids(key)) or not self.names.isdisjoint(named)
