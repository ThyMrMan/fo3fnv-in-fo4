"""The Default Package List (DPLT) of an FNV actor whose own packages can all be invalid at once.

FNV then keeps the package the actor runs. FO4 asks the Default Package List first and keeps the running one only
when that fails too, and its DefaultMasterPackage never fails. So such an actor gets FO4's list with that last
package as a copy of its own, valid only while none of the actor's own packages is the one running.

See: docs/fork/fo4_pipeline.md#package-fallback
"""

import struct

from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.conditions import FO4
from fo4_import.spike.records import pack_ctda, pack_flst, with_sub
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: Fallout4.esm's DefaultMasterPackageList and its last entry, DefaultMasterPackage, which has no condition.
MASTER_LIST, MASTER_PACKAGE = 0x022B33, 0x042A1C
#: derive_formid sites of an actor's fallback package and list (key: the FNV actor whose packages they follow).
PACKAGE_SITE, LIST_SITE = 'FNV PACK fallback', 'FNV DPLT'
#: The tags vanilla's DPLT (all 1,874) comes right before.
DPLT_BEFORE = (b'CRIF', b'FTST', b'QNAM')
#: FO4's GetIsCurrentPackage.
CURRENT_PACKAGE = FO4.index('GetIsCurrentPackage')


class Fallbacks:
    """Writes each actor's fallback package and list, once."""

    def __init__(self, builder):
        """Vanilla's list and package are read when the first actor needs them."""
        self.builder, self.made, self.vanilla = builder, {}, None

    def edit(self, npc: dict, packages: list):
        """The DPLT edit of an actor running FNV actor `npc`'s packages, `packages` (FO4) all of them."""
        key = int(npc['FormID'], 16)
        if key not in self.made:
            self.made[key] = self._write(key, f'FNV_{npc["EditorID"]}Fallback', packages)
        return with_sub(b'DPLT', struct.pack('<I', self.made[key]), DPLT_BEFORE)

    def _write(self, key: int, name: str, packages: list) -> int:
        """Write the package and list named `name` of FNV actor `key`; the list's FormID."""
        before, body = self._read()
        writer = self.builder.writer
        package, fid = writer.derive_formid(PACKAGE_SITE, key), writer.derive_formid(LIST_SITE, key)
        writer.add_record('PACK', gated(package, name, body, packages))
        writer.add_record('FLST', pack_flst(fid, f'{name}List', [*before, package]))
        self.builder.counts['FLST (default packages keeping the last one)'] += 1
        return fid

    def _read(self) -> tuple:
        """(the packages before MASTER_PACKAGE on FO4's list, MASTER_PACKAGE's body)."""
        if self.vanilla is None:
            listed = next(r.body for r, _ in walk(self.builder.fo4, b'FLST') if r.form_id == MASTER_LIST)
            forms = [struct.unpack('<I', data)[0] for tag, data in subrecords(listed) if tag == b'LNAM']
            body = next(r.body for r, _ in walk(self.builder.fo4, b'PACK') if r.form_id == MASTER_PACKAGE)
            self.vanilla = [f for f in forms if f != MASTER_PACKAGE], body
        return self.vanilla


def gated(fid: int, name: str, body: bytes, packages: list) -> bytes:
    """Package `body` as record `fid` named `name`, valid while none of `packages` is the actor's current one."""
    idle = b''.join(pack_ctda(0, 0.0, CURRENT_PACKAGE, package) for package in packages)
    out = b''
    for tag, data in subrecords(body):
        data = f'{name}\0'.encode('cp1252') if tag == b'EDID' else data
        out += pack_subrecord(tag.decode(), data) + (idle if tag == b'PSDT' else b'')
    return pack_fo4_record('PACK', fid, 0, out)
