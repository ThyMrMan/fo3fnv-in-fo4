"""The sounds a New Vegas outfit makes as its wearer moves: a footstep set on an armor addon with no model.

See: docs/fork/fo4_pipeline.md#armor-foley
"""

import struct

from fo4_import.base.armor_addon import CHILD_RACES
from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from record_convert.base.plugin_reader import subrecords, zstr
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: derive_formid site (key: source FormID of the sound or the armor whose list it is, and the record's part).
SITE = 'FNV armor foley'
#: ARMO SNAM: sound, chance of 100, type.
SOUND_ENTRY = struct.Struct('<IB3xI')
#: The step tags FO4's animations send walking, running or sneaking, and sprinting.
STEPS, SPRINT = ('FootLeft', 'FootRight'), ('FootSprintLeft', 'FootSprintRight')
#: FSTS's paces in XCNT's order (walk, run, sprint, sneak, swim): the SNAM types heard in each, and its tags.
PACES = (((18, 21), STEPS), ((19, 22), STEPS), ((19, 22), SPRINT), ((17, 20), STEPS), ((), ()))
#: Fallout4.esm's DefaultFootstepSetXXX, what a body with no set plays, and Material__GenericMaster, every ground.
DEFAULT_SET, ANY_GROUND = 0x0003E091, 0x000223D2
#: IPCT DATA of an impact with a sound alone (FSTWalkStopImpact's).
SOUND_ONLY = bytes.fromhex('0000803e0200000000007041000080410100000001000000')
#: Fallout4.esm's HumanRace, and the other races its clothes draw on that our people have.
RACES = (0x00013746, 0x000EAFB6, *CHILD_RACES)
#: The biped slot the addon takes ([U] Torso) from the outfit's own, and the body's ([33]), as BOD2 bits.
SLOT, BODY = 1 << 6, 1 << 3
#: Fallout4.esm clothes' ARMA DNAM.
PRIORITIES = bytes.fromhex('000000000200001700000000')


def sounds_of(armors: dict, fnv: int) -> tuple:
    """(armor whose list source armor `fnv` uses, {type: its first sound}); `armors`: {FormID: subrecords}."""
    subs = dict(armors.get(fnv, ()))
    owner = fnv if any(subs.get(b'BNAM', b'')) else struct.unpack('<I', subs.get(b'TNAM', bytes(4)))[0]
    found = {}
    for tag, body in armors.get(owner, ()):
        if tag == b'SNAM' and len(body) == SOUND_ENTRY.size:
            sound, chance, kind = SOUND_ENTRY.unpack(body)
            found.update({kind: sound} if chance and kind not in found else {})
    return owner, found


def without_slot(bod2: bytes, taken: int = SLOT) -> bytes:
    """`bod2` leaving the biped bits `taken` to another addon."""
    return struct.pack('<I', struct.unpack('<I', bod2)[0] & ~taken)


def default_steps(bod2: bytes) -> list:
    """The ARMA subrecord naming the normal steps, for an addon on the body."""
    return [(b'SNDD', struct.pack('<I', DEFAULT_SET))] if struct.unpack('<I', bod2)[0] & BODY else []


class ArmorFoley:
    """The foley addons of one build, one per list of sounds, written when an outfit first uses them."""

    def __init__(self, builder):
        """On `builder`'s source armors."""
        self.builder, self.made = builder, {}
        self.armors = {rec.form_id: subrecords(rec.body) for rec, _ in source_walk(b'ARMO')}

    def addon(self, fnv: int) -> int:
        """The ARMA playing source armor `fnv`'s sounds on each step; 0 when it has none."""
        owner, sounds = sounds_of(self.armors, fnv)
        if owner not in self.made:
            self.made[owner] = self._addon(owner, sounds) if sounds else 0
        return self.made[owner]

    def _write(self, sig: str, key: str, edid: str, subs: bytes) -> int:
        """Write record `edid` of `subs`, once per `key`; its FormID."""
        fid = self.builder.writer.derive_formid(SITE, f'{key} {sig}')
        if (key, sig) not in self.made:
            self.made[key, sig] = fid
            body = pack_string_subrecord('EDID', f'FNV_Foley_{edid}') + subs
            self.builder.writer.add_record(sig, pack_fo4_record(sig, fid, 0, body))
            self.builder.counts[f'{sig} (armor foley)'] += 1
        return fid

    def _steps(self, sound: int, tags: tuple) -> list:
        """The FSTPs playing source SOUN `sound` on any ground at `tags`; [] without its file."""
        descriptor = self.builder.sounds.descriptor(sound)
        if not descriptor:
            return []
        name, key = self.builder.sounds.records[sound]['EditorID'], f'{sound:08X}'
        played = pack_subrecord('DATA', SOUND_ONLY)
        played += b''.join(pack_subrecord(tag, struct.pack('<I', descriptor)) for tag in ('SNAM', 'NAM1'))
        impact = self._write('IPCT', key, name, played)
        impacts = self._write('IPDS', key, name, pack_subrecord('PNAM', struct.pack('<II', ANY_GROUND, impact)))
        return [self._write('FSTP', f'{key} {tag}', name + tag,
                            pack_subrecord('DATA', struct.pack('<I', impacts)) + pack_string_subrecord('ANAM', tag))
                for tag in tags]

    def _addon(self, owner: int, sounds: dict) -> int:
        """The ARMA and footstep set of armor `owner`'s `sounds`; 0 when none has a file. The set's DATA lists the
        last pace first."""
        paces = [next((self._steps(sounds[kind], tags) for kind in kinds if kind in sounds), []) for kinds, tags in PACES]
        if not any(paces):
            return 0
        steps, name = [step for pace in reversed(paces) for step in pace], zstr(dict(self.armors[owner])[b'EDID'])
        sets = pack_subrecord('XCNT', struct.pack('<5I', *map(len, paces)))
        sets += pack_subrecord('DATA', struct.pack(f'<{len(steps)}I', *steps))
        race, *more = (struct.pack('<I', fid) for fid in RACES)
        subs = pack_subrecord('BOD2', struct.pack('<I', SLOT)) + pack_subrecord('RNAM', race)
        subs += pack_subrecord('DNAM', PRIORITIES) + b''.join(pack_subrecord('MODL', other) for other in more)
        subs += pack_subrecord('SNDD', struct.pack('<I', self._write('FSTS', f'{owner:08X}', name, sets)))
        return self._write('ARMA', f'{owner:08X}', name, subs)
