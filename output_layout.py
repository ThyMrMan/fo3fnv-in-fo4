"""Where a plugin's export and converted output live.

Plugins imported from one mod share a folder named for the mod: its assets at
the top, each plugin's records in a folder of their own below. A plugin from a
game folder has both in one. Every join of a plugin name onto the export or
output folder goes through here.
"""

from pathlib import Path

from asset_convert import paths as data_paths

# Marks the export ROOT. Used to tell `export/<mod>/<plugin>/`
# (records nested inside a mod) from a plain `export/<plugin>/`.
REGISTRY_FILENAME = "sources.json"


# --- Shared-folder resolution ----------------------------------------------
# Plugins imported together from one mod archive share ONE asset payload but

def _registry():
    """`source_registry`, or None when it cannot be imported at all."""
    try:
        from asset_convert.sources import source_registry
    except ImportError:
        return None
    return source_registry


def asset_root(export_dir, plugin: str) -> Path:
    """`export/<group-or-plugin>/` — the SHARED meshes/textures/sound/trees."""
    reg = _registry()
    if reg is None or not export_dir:
        return Path(export_dir or '') / plugin
    return reg.asset_root(export_dir, plugin)


def record_dir(export_dir, plugin: str) -> Path:
    """`export/<group>/<plugin>/` — THIS plugin's records and own caches."""
    reg = _registry()
    if reg is None or not export_dir:
        return Path(export_dir or '') / plugin
    return reg.record_dir(export_dir, plugin)


def plugin_out_root(out_root, plugin: str, export_dir=None) -> Path:
    """The folder in `out_root` holding `plugin`'s converted artefacts.

    Mirrors the export side: plugins imported together from one mod archive
    share a single folder named for the mod, so the three converted ESMs of a
    resource pack sit side by side rather than in three trees that each hold a
    private copy of the same meshes.

    `export_dir` is where the source registry lives; without it (or for a
    plugin that is not an imported mod) this is `out_root/<plugin>` exactly as
    it has always been.
    """
    reg = _registry() if export_dir else None
    name = reg.asset_root_name(export_dir, plugin) if reg else plugin
    return Path(out_root) / name


# ---------------------------------------------------------------------------
#  One handle per plugin
# ---------------------------------------------------------------------------

DEFAULT_EXPORT = data_paths.EXPORT
DEFAULT_OUTPUT = data_paths.OUTPUT


class PluginPaths:
    """Every path belonging to one plugin. Read attributes, never build paths.

    Cheap to construct: each attribute resolves on access and the registry
    behind it is cached, so holding one of these is not holding a snapshot.
    """

    __slots__ = ("plugin", "export_root", "out_root")

    def __init__(self, plugin: str, export_root=None, out_root=None):
        self.plugin = plugin
        self.export_root = Path(export_root
                                if export_root is not None else DEFAULT_EXPORT)
        self.out_root = Path(out_root
                             if out_root is not None else DEFAULT_OUTPUT)

    @property
    def records(self) -> Path:
        """`export/<group>/<plugin>/` — this plugin's .txt dump and caches."""
        return record_dir(self.export_root, self.plugin)

    @property
    def assets(self) -> Path:
        """`export/<group>/` — meshes/textures/sound/trees, shared by the mod."""
        return asset_root(self.export_root, self.plugin)

    @property
    def source(self) -> Path:
        """`export/<group>/_source/` — plugin binaries and retained archive."""
        return self.assets / "_source"

    @property
    def out(self) -> Path:
        """`output/<group>/` — where converted artefacts land."""
        return plugin_out_root(self.out_root, self.plugin, self.export_root)

    @property
    def esm(self) -> Path:
        """`output/<group>/<plugin>` — the converted plugin file itself."""
        return self.out / self.plugin

    def master(self, master: str) -> "PluginPaths":
        """The same handle for one of this plugin's MASTERS.

        Masters are where the plain join hurt most: a master that IS converted
        resolved to a path that does not exist, the importer diffed every
        override against nothing, and the only symptom was a warning.
        """
        return PluginPaths(master, self.export_root, self.out_root)

    def __repr__(self):
        return f"PluginPaths({self.plugin!r})"


def paths(plugin: str, export_root=None, out_root=None) -> PluginPaths:
    """The path handle for `plugin`. The one entry point worth memorising."""
    return PluginPaths(plugin, export_root, out_root)


def assets_for(export_subdir) -> Path:
    """The SHARED asset tree that `export_subdir`'s records belong to.

    Most of the pipeline is handed a plugin's RECORD directory (the folder of
    .txt dumps) and then reaches sideways for assets: `export_dir / 'meshes'`,
    `export_dir / 'collision_cache.bin'`, `export_dir / 'sound' / 'voice'`.
    That worked only while records and assets shared one folder. For an
    imported mod the records are one level deeper than the assets, so those
    joins point at a folder that does not exist and the lookup silently
    answers "nothing" -- no mesh bounds, no collision, no voice.

    Given `export/<Mod>/<plugin>/` this returns `export/<Mod>/`; given a
    plain `export/<plugin>/` it returns it unchanged. Pass a record dir and
    read assets from the result.
    """
    d = Path(export_subdir)
    parent = d.parent
    # `<root>/<mod>/<plugin>` is the only nested shape: the grandparent is the
    # export root, marked by the registry file sitting in it.
    if (parent.parent / REGISTRY_FILENAME).is_file() and not (
            d / REGISTRY_FILENAME).is_file():
        if (parent / REGISTRY_FILENAME).is_file():
            return d          # d is directly under the root: not nested
        return parent
    return d
