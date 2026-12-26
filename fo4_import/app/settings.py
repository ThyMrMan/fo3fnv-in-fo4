"""The app's choices: one JSON file saying where every file lives.

The file is `fo4_app.json` beside the app when one is there (portable), else in the OS's config folder. An empty
string means "detect" for a game and "default" for a folder; `defaults()` is the full shape, and a saved file is
laid over it key by key, so older files gain new keys.

See: docs/fork/fo4_gui.md#choices
"""

import json
import os
import sys
from pathlib import Path

from core import game_dirs
from core.build_resources import DEFAULT as DEFAULT_RESOURCES, PROFILES
from core.mod_sources import from_settings
from fo4_import.spike.terrain_land import DEFAULT_PRESET as DEFAULT_LOD_QUALITY, PRESETS as LOD_PRESETS

APP_DIR = Path(__file__).resolve().parents[2]
FILE_NAME = 'fo4_app.json'
#: The games the app converts from, and the folder name each gets under the work folder.
SOURCES = {'falloutnv': 'FalloutNV', 'fallout3': 'Fallout3'}
#: Each source's short name in the MO2 mod folders the app names (mod_folder_name).
MOD_TAGS = {'falloutnv': 'FNV', 'fallout3': 'FO3'}
GAMES = ('fallout4', 'falloutnv', 'fallout3')
OUTPUT_KINDS = ('folder', 'zip')
#: The bodies women's outfits can be fitted to, the default first (female_body).
FEMALE_BODIES = ('vanilla', 'cbbe')
#: Where a source's replacement file lives: in the work folder, in its output folder, or a path of the user's.
REPLACEMENT_PLACES = ('work', 'output', 'custom')
#: The work folder when none is chosen: beside the app folder, so a new release unpacked next to it finds it.
DEFAULT_WORK = 'F3NV Work'


def defaults() -> dict:
    """A fresh copy of every setting with its default."""
    return {
        'version': 1,
        'source': 'falloutnv',
        'games': {game: '' for game in GAMES},
        'mod_sources': [],
        'work_dir': '',
        'tools': {'wine': '', 'nifskope': ''},
        'resources': DEFAULT_RESOURCES,
        'lod_quality': DEFAULT_LOD_QUALITY,
        'lod_objects': True,
        'per_source': {source: {'output': {'kind': 'folder', 'path': ''},
                                'replacements': {'where': 'work', 'path': ''},
                                'scripts': '', 'profile': '', 'addons': [], 'target': ''} for source in SOURCES},
    }


def config_dir() -> Path:
    """This OS's folder for the app's settings."""
    home = Path.home()
    if sys.platform == 'win32':
        return Path(os.environ.get('APPDATA', home / 'AppData' / 'Roaming')) / 'F3NV'
    if sys.platform == 'darwin':
        return home / 'Library' / 'Application Support' / 'F3NV'
    return Path(os.environ.get('XDG_CONFIG_HOME', home / '.config')) / 'f3nv'


def settings_path() -> Path:
    """The settings file: beside the app when one is there, else in config_dir()."""
    portable = APP_DIR / FILE_NAME
    return portable if portable.is_file() else config_dir() / FILE_NAME


def load(path: 'Path | None' = None) -> dict:
    """The saved settings at `path` (default settings_path()) over defaults(); defaults() when none are saved."""
    path = Path(path) if path else settings_path()
    saved = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    settings = _merged(defaults(), saved)
    for block in settings['per_source'].values():
        if block['replacements']['where'] == 'app':
            block['replacements']['where'] = 'work'
    check(settings)
    return settings


def save(settings: dict, path: 'Path | None' = None) -> Path:
    """Write `settings` to `path` (default settings_path()); the path written."""
    check(settings)
    pack_entries(settings)
    path = Path(path) if path else settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2) + '\n', encoding='utf-8')
    return path


def check(settings: dict) -> None:
    """Refuse settings naming an unknown source, output kind, replacement place or mod source kind."""
    if settings['source'] not in SOURCES:
        raise ValueError(f"source {settings['source']!r} is not one of {tuple(SOURCES)}")
    if settings['resources'] not in PROFILES:
        raise ValueError(f"resources {settings['resources']!r} is not one of {tuple(PROFILES)}")
    if settings.get('lod_quality', DEFAULT_LOD_QUALITY) not in LOD_PRESETS:
        raise ValueError(f"lod_quality {settings['lod_quality']!r} is not one of {tuple(LOD_PRESETS)}")
    if not isinstance(settings.get('lod_objects', True), bool):
        raise ValueError(f"lod_objects {settings['lod_objects']!r} must be a boolean")
    for source, block in settings['per_source'].items():
        if block['output']['kind'] not in OUTPUT_KINDS:
            raise ValueError(f"{source}: output kind {block['output']['kind']!r} is not one of {OUTPUT_KINDS}")
        if block['replacements']['where'] not in REPLACEMENT_PLACES:
            raise ValueError(f"{source}: replacements in {block['replacements']['where']!r}, not one of "
                             f'{REPLACEMENT_PLACES}')
    mod_sources(settings)


def lod_shadows(settings: dict) -> bool:
    """Whether the LOD bake writes terrain shadow maps; kept out of defaults().
    See: docs/fork/fo4_terrain_lod_plan.md#shadow-maps
    """
    return settings.get('lod_terrain_shadows') is True


def game_dir(settings: dict, game: str) -> 'Path | None':
    """Where `game` is installed: the user's choice, else detected, else None."""
    chosen = settings['games'].get(game)
    return Path(chosen) if chosen else game_dirs.find(game)


def work_dir(settings: dict) -> Path:
    """Exports, caches, logs: the user's choice, else DEFAULT_WORK beside the app.
    See: docs/fork/fo4_gui.md#work-folder
    """
    return Path(settings['work_dir']) if settings['work_dir'] else APP_DIR.parent / DEFAULT_WORK


def export_root(settings: dict) -> Path:
    """The export folder in work_dir()."""
    return work_dir(settings) / 'export'


def output_dir(settings: dict, source: str) -> Path:
    """`source`'s output: the user's choice, else default_output_dir()."""
    chosen = settings['per_source'][source]['output']['path']
    return Path(chosen) if chosen else default_output_dir(settings, source)


def mod_folder_name(source: str, name: str) -> str:
    """MO2 mod folder of `name` from `source`: `F3NV FNV - Dead Money`."""
    return f'F3NV {MOD_TAGS[source]} - {name}'


def default_output_dir(settings: dict, source: str) -> Path:
    """`source`'s output when none is chosen: `output/<game>` in work_dir()."""
    return work_dir(settings) / 'output' / SOURCES[source]


def scripts_dir(settings: dict, source: str) -> Path:
    """`source`'s converted scripts: the user's choice, else the default."""
    chosen = settings['per_source'][source]['scripts']
    return Path(chosen) if chosen else default_scripts_dir(settings, source)


def default_scripts_dir(settings: dict, source: str) -> Path:
    """`source`'s scripts when none are chosen: `scripts/<master>` in work_dir()."""
    return work_dir(settings) / 'scripts' / f'{SOURCES[source]}.esm'


def replacement_file(settings: dict, source: str) -> Path:
    """`source`'s replacement file, at the place the user chose (REPLACEMENT_PLACES)."""
    block = settings['per_source'][source]['replacements']
    if block['where'] == 'custom':
        if not block['path']:
            raise ValueError(f'{source}: replacements are set to a custom path, but no path is given')
        return Path(block['path'])
    if block['where'] == 'output':
        return output_dir(settings, source) / 'replacements.json'
    return work_dir(settings) / 'replacements' / f'{source}.json'


def pack_entries(settings: dict) -> list:
    """The texture packs listed, `{'folder', 'games'}` each; ValueError on a bad one. Kept out of defaults() and check().
    See: docs/fork/fo4_gui.md#texture-packs
    """
    entries = settings.get('texture_packs', [])
    for pack in entries:
        if not pack['folder'] or not set(pack['games']) <= set(SOURCES):
            raise ValueError(f'texture pack {pack!r} needs a folder and games among {tuple(SOURCES)}')
    return entries


def texture_packs(settings: dict, source: str) -> list:
    """The texture packs chosen for `source`, a later one winning.
    See: docs/fork/fo4_gui.md#texture-packs
    """
    return [Path(pack['folder']) for pack in pack_entries(settings) if source in pack['games']]


def female_body(settings: dict, source: str) -> str:
    """The body `source`'s women's outfits are fitted to (FEMALE_BODIES); kept out of defaults() and check().
    See: docs/fork/fo4_bodies_cbbe.md#body-choice
    """
    chosen = settings['per_source'][source].get('female_body', FEMALE_BODIES[0])
    if chosen not in FEMALE_BODIES:
        raise ValueError(f"{source}: women's body {chosen!r} is not one of {FEMALE_BODIES}")
    return chosen


def mod_sources(settings: dict) -> list:
    """The enabled mod sources (core.mod_sources.ModSource), in order."""
    return from_settings(settings['mod_sources'])


def _merged(base: dict, over: dict) -> dict:
    """`base` with `over`'s keys laid on top, nested dicts merged key by key."""
    out = dict(base)
    for key, value in over.items():
        out[key] = _merged(base[key], value) if isinstance(value, dict) and isinstance(base.get(key), dict) \
            else value
    return out
