"""The form lists of every package of one FO3/FNV type, which converted GetCurrentAIPackage tests read.

See: docs/fork/fo4_plan_closing_drift.md#g17
"""

from fo4_import.spike import records as R
from script_convert.package_types_falloutnv import LIST_TYPES


class PackageTypes:
    """The package type lists scripts name; `write` fills them once every package is made."""

    def __init__(self, builder):
        """No list asked for yet."""
        self.builder, self.named = builder, set()

    def list_form(self, name: str) -> 'int | None':
        """Type list `name`'s FormID, written by write(); None for another name."""
        if name not in LIST_TYPES:
            return None
        self.named.add(name)
        return self.builder.writer.derive_formid('FLST', name)

    def write(self) -> None:
        """Write each list named: the FO4 packages of its type this build made or its built masters hold."""
        packages = self.builder.packages
        for name in sorted(self.named):
            of_type = (fnv for fnv, rec in packages.packs.items() if rec.get('PKDT.Type') == str(LIST_TYPES[name]))
            forms = {packages.made.get(fnv) or self._held(int(fnv, 16)) for fnv in of_type} - {None, 0}
            self.builder.writer.add_record('FLST', R.pack_flst(self.list_form(name), name, sorted(forms)))
        self.builder.counts['package type lists'] = len(self.named)

    def _held(self, fnv: int) -> 'int | None':
        """A built master's form of FNV package `fnv`; None for one it left out."""
        ids, held = self.builder.ids, self.builder.in_masters
        fid = None if ids.is_own(fnv) else ids.held(fnv)
        return fid if held is None or fid in held else None
