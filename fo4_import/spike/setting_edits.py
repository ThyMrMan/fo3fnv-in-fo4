"""A mod's game settings on the rule records the game build made from them.

FNV reads a rule's numbers from game settings. Our game build puts many of them into its own records: Fallout 4's
settings, the skill gates perk's kill XP, the player's ability, the Hardcore quest. A mod changing such a setting
makes those records again with its value, but holds only the setting, so master_overrides would drop them as changed
by the build alone. changed() tells which are made from values the mod's own settings change; their makers add those
to builder.held, the mod's edits.

See: docs/fork/fo4_plugin_layout.md#mod-settings
"""

import json

from fo4_import.pipeline.export_index import export_masters, own_records
from record_convert.character_data_falloutnv import ENGINE_SETTINGS, game_of


def _values(export_dir) -> dict:
    """{EditorID: value} of the numeric GMSTs the plugin at `export_dir` holds."""
    return {rec['EditorID']: float(rec['DATA.Value']) for rec in own_records(export_dir, 'GMST')
            if rec.get('EditorID', '')[:1] in ('f', 'i') and 'DATA.Value' in rec}


def master_settings(export_dir, settings: dict) -> dict:
    """`settings` (fnv_settings of `export_dir`) as its masters leave them: each setting the plugin holds at its last
    master's value holding it, else the game's exe's, else gone."""
    own = _values(export_dir)
    if not own:
        return settings
    with open(ENGINE_SETTINGS[game_of(str(export_dir))], encoding='utf-8') as handle:
        before = json.load(handle)['settings']
    for folder in export_masters(str(export_dir)):
        before.update(_values(folder))
    return {**{name: value for name, value in settings.items() if name not in own},
            **{name: before[name] for name in own if name in before}}


def changed(builder, made) -> set:
    """The keys of `made`(settings), a dict of what rule records are made from, whose value the plugin's own settings
    change from its masters'; none in a build without masters."""
    if not builder.built:
        return set()
    ours, theirs = made(builder.combat.settings), made(builder.combat.master_settings)
    return {key for key, value in ours.items() if theirs.get(key) != value}
