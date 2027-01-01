"""FNV activators as FO4 ACTI records, for the cell spike.

An activator keeps its name, model and converted script (attach.py). One
without a model is a trigger volume: its references keep FNV's primitive. An
activator FNV drinks water from (sink, toilet) takes vanilla's
drinkFromFountainScript, casting FNV's own drinking spell (water_spells).
The export lacks ACTI VNAM and WNAM and WATR XNAM; they are read from the source plugin.

See: docs/fork/fo4_spikes.md#spike-2-activators
"""

import struct
from pathlib import Path

from fo4_import.base.install import plugin_walk
from fo4_import.base.source_fault import without_fault
from fo4_import.base.vmad import object_scripts, read_entry
from fo4_import.pipeline.mesh_cache import cached_convert
from fo4_import.spike import records as R
from fo4_import.spike.prompts import base_prompts
from fo4_import.pipeline.export_index import export_file
from fo4_import.spike.water_spells import water_spells_of
from record_convert.base.plugin_reader import first_sub, walk

#: Vanilla sink whose drinkFromFountainScript (sounds, drinking idle) drinkable FNV activators take.
DRINK_TEMPLATE, DRINK_SCRIPT = 'PlayerHouse_Ruin_KitchenSink01Activator', 'drinkfromfountainscript'
#: The activation prompt of a drinkable activator.
DRINK_PROMPT = 'Drink'
#: Sequences FNV loops on an object by itself; FO4 does so on a static (vanilla windmill, fans), not an ACTI.
AUTO_LOOPS = ('Idle', 'SpecialIdle')


def fnv_links(raw: bytes, sig: bytes, tag: bytes) -> dict:
    """{FormID: FormID} of FNV records of type `sig` with a FormID subrecord `tag`."""
    return {r.form_id: struct.unpack('<I', v)[0] for r, _ in plugin_walk(raw, sig) for v in [first_sub(r.body, tag)] if v}


def auto_loops(nif) -> bool:
    """Whether converted FO4 NifFile `nif` holds a sequence FNV plays on its own (AUTO_LOOPS)."""
    return any(kind == 'NiControllerSequence' and isinstance(block, dict) and nif.strings[block['name']] in AUTO_LOOPS
               for kind, block in nif.blocks)


def drink_template(fo4: bytes) -> tuple:
    """(script, {property: FormID}, {property: value}) of DRINK_TEMPLATE's drinking script."""
    for r, _ in walk(fo4, b'ACTI'):
        if (first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode() == DRINK_TEMPLATE:
            vmad = first_sub(r.body, b'VMAD')
            pos = 6
            for _ in range(struct.unpack_from('<H', vmad, 4)[0]):
                entry, pos = read_entry(vmad, pos)
                if entry[0].lower() == DRINK_SCRIPT:
                    return entry
    raise SystemExit(f'no {DRINK_TEMPLATE} in Fallout4.esm')


class Activators:
    """FO4 ACTI records for FNV activators, written through a cell builder (whose `scripts` attach theirs)."""

    def __init__(self, builder, export_dir: Path):
        """Activators made through `builder`."""
        self.builder, self.drink, self.export_dir = builder, drink_template(builder.fo4), export_dir
        self.water, self.water_spell = fnv_links(None, b'ACTI', b'WNAM'), fnv_links(None, b'WATR', b'XNAM')
        self.use_sounds = fnv_links(None, b'ACTI', b'VNAM')

    def record(self, fid: int, rec: dict, model: str, bounds: tuple, dest: bytes = b'') -> bytes:
        """The FO4 ACTI of FNV activator `rec` with converted `model` ('' for a trigger), `bounds` and destruction
        subrecords `dest`."""
        fnv_fid, vmad = int(rec['FormID'], 16), b''
        prompt = base_prompts().get(fnv_fid, DRINK_PROMPT if fnv_fid in self.water else '')
        if fnv_fid in self.water:
            vmad = self._drink(self.water[fnv_fid])
        elif 'SCRI' in rec:
            vmad = self.builder.scripts.vmad(int(rec['SCRI'], 16))
        receiver = self.builder.radio.receiver(fnv_fid)
        record = R.pack_acti(fid, f'FNV_{rec["EditorID"]}', rec.get('FULL', ''), model, bounds, vmad, prompt,
                             self.builder.sounds.loop(rec, 'SNAM'), receiver, dest, self._use_sound(fnv_fid, receiver))
        self.builder.radio.add_on(fnv_fid, record)
        return record

    def _use_sound(self, fnv: int, receiver: bytes) -> int:
        """FNV activator `fnv`'s use sound; 0 where FO4 has its own (water, a radio).
        See: docs/fork/fo4_pipeline.md#use-sounds
        """
        silent = receiver or fnv in self.water or fnv not in self.use_sounds
        return 0 if silent else self.builder.sounds.descriptor(self.use_sounds[fnv])

    def ambient(self, rec: dict, model: str) -> bool:
        """Whether FNV activator `rec` only plays its mesh's own loop: no script, name, water or station, and FNV
        `model` converted (the mesh cache) holds an AUTO_LOOPS sequence; not for a model missing or with a source
        fault (counted). See: docs/fork/fo4_look.md#emissive"""
        fnv_fid = int(rec['FormID'], 16)
        if 'SCRI' in rec or rec.get('FULL') or not model or fnv_fid in self.water:
            return False
        if fnv_fid in self.builder.radio.stations_of:
            return False
        path = export_file(self.export_dir, 'meshes', model.replace('/', '\\').lower())
        converted = without_fault(cached_convert, path, self.export_dir) if path.exists() else None
        self.builder.counts['activator loop not read (a source fault)'] += path.exists() and converted is None
        return converted is not None and auto_loops(converted.nif)

    def _drink(self, water: int) -> bytes:
        """The drinking script VMAD for FNV water type `water`."""
        script, objects, values = self.drink
        objects = {**objects, 'spellOnDrink': water_spells_of(self.builder).drink(self.water_spell.get(water, 0))}
        return object_scripts([(script, objects, values)])
