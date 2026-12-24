"""FNV impact data sets (IPDS) and their impacts (IPCT) as Fallout 4's: what an explosion leaves on each surface.

The two games' impacts share a layout (effect model, 24-byte DATA, decal
data, decal texture set, two sounds); FNV's last DATA long is FO4's flags
and result bytes. FNV's set names one impact per surface (MATERIALS); FO4's
lists (material, impact) pairs sorted by material, where a material left out
takes its parent's (EXPGenericImpactSet lists 4 of 147). FNV shows an actor
by the surface its record names, so Organic and Metal also cover FO4's actor
materials.

See: docs/fork/fo4_pipeline.md#projectile-looks
"""

import struct

from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.decals import decal_data
from record_convert.base.plugin_reader import first_sub, walk
from record_convert.base.writer import pack_subrecord

#: FNV IPDS surface -> the FO4 materials (MATT) it covers.
MATERIALS = {'Stone': ('Material_Stone',), 'Dirt': ('Material_Dirt',), 'Grass': ('MaterialGrass',),
             'Glass': ('Material_Glass',), 'Metal': ('Material_Metal', 'MaterialActorMetal'),
             'Wood': ('Material_Wood',), 'Organic': ('Material_Organic', 'Material_Actor'),
             'Cloth': ('Material_Cloth',), 'Water': ('Material_Water',), 'HollowMetal': ('MaterialMetalHollow',),
             'OrganicBug': ('MaterialOrganicInsect', 'MaterialActorInsect'), 'OrganicGlow': ('MaterialActorGlowing',)}
#: IPCT DATA's length shared by both games (to the sound level), and its No Decal Data flag.
SHARED, NO_DECAL = 20, 0x1
#: derive_formid sites (key: FNV FormID).
SITES = {'IPDS': 'FNV IPDS', 'IPCT': 'FNV IPCT'}


def impact_data(data: bytes, has_decal: bool) -> bytes:
    """FNV IPCT DATA as FO4's: No Decal Data unless `has_decal`."""
    return data[:SHARED] + struct.pack('<BBH', 0 if has_decal else NO_DECAL, 0, 0)


class Impacts:
    """The impact sets of one build, each written once through its writer."""

    def __init__(self, builder):
        """Index Fallout4.esm's materials and FNV's impacts, sets and decal texture sets."""
        self.builder, self.made = builder, {}
        self.materials = {(first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode('cp1252'): r.form_id
                          for r, _ in walk(builder.fo4, b'MATT')}
        self.records = {sig: {int(r['FormID'], 16): r for r in export_records(builder.export_dir, sig)}
                        for sig in (*SITES, 'TXST')}

    def data_set(self, fnv: int) -> int:
        """The FO4 IPDS of FNV impact set `fnv`; 0 for none or an empty one."""
        return self._made('IPDS', fnv, self._pairs)

    def impact(self, fnv: int) -> int:
        """The FO4 IPCT of FNV impact `fnv`, made once; 0 for none."""
        return self._made('IPCT', fnv, self._impact)

    def _made(self, sig: str, fnv: int, body) -> int:
        """`body(FNV record)` written as a `sig` named for FNV record `fnv`, once; 0 when there is no such record or
        the body is empty."""
        if (sig, fnv) not in self.made:
            rec = self.records[sig].get(fnv)
            subs = body(rec) if rec else b''
            fid = self.builder.writer.derive_formid(SITES[sig], f'{fnv:08X}') if subs else 0
            self.made[sig, fnv] = fid
            if fid:
                edid = pack_subrecord('EDID', f'FNV_{rec["EditorID"]}'.encode('cp1252') + b'\0')
                self.builder.writer.add_record(sig, pack_fo4_record(sig, fid, 0, edid + subs))
                self.builder.counts[f'{sig} (FNV impacts)'] += 1
        return self.made[sig, fnv]

    def _pairs(self, rec: dict) -> bytes:
        """FNV IPDS `rec`'s PNAM pairs: (FO4 material, impact), by material."""
        pairs = []
        for surface, names in MATERIALS.items():
            impact = self.impact(int(rec.get(f'DATA.{surface}') or '0', 16))
            pairs += [(self.materials[name], impact) for name in names if impact]
        return b''.join(pack_subrecord('PNAM', struct.pack('<II', *pair)) for pair in sorted(pairs))

    def _impact(self, rec: dict) -> bytes:
        """FNV IPCT `rec`'s body after its name: model, data, decal and sounds."""
        path = self.builder.mesh(rec['Model.MODL'])[0] if rec.get('Model.MODL') else ''
        decal = self._decal(int(rec.get('DNAM') or '0', 16)) if rec.get('DODT') else 0
        subs = pack_subrecord('MODL', f'{path}\0'.encode('cp1252')) if path else b''
        subs += pack_subrecord('DATA', impact_data(bytes.fromhex(rec['DATA']), bool(decal)))
        if decal:
            subs += pack_subrecord('DODT', decal_data(bytes.fromhex(rec['DODT'])))
            subs += pack_subrecord('DNAM', struct.pack('<I', decal))
        for tag in ('SNAM', 'NAM1'):
            sound = self.builder.sounds.descriptor(int(rec.get(tag) or '0', 16))
            subs += pack_subrecord(tag, struct.pack('<I', sound)) if sound else b''
        return subs

    def _decal(self, fnv: int) -> int:
        """The FO4 texture set of FNV decal `fnv`, placed or not; 0 for none.
        See: docs/fork/fo4_pipeline.md#projectile-looks
        """
        rec = self.records['TXST'].get(fnv)
        return self.builder.unplaced_base(fnv, 'TXST', rec) or 0 if rec is not None else 0
