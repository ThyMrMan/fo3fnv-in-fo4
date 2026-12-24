"""Paced copies of Fallout 4 attack races. FO3 and FNV actors start attacks with no cooldown and no hit staggers, so
an NPC whose attack race (ATKR, else its race) gives an attack a Recovery Time or a stagger borrows a copy of that
race with every attack paced (creature_attacks.paced), as 1,779 Fallout4.esm NPCs borrow another race's attacks through ATKR alone. The copy attacks as FNV NPCs do:
standing swings only (the plain swing, which plays FNV's left and right swings), power attacks at FNV's
DefaultCombatstyle share.

See: docs/fork/fo4_combat_feel.md#attack-pace
"""

import struct

from fo4_import.spike.combat_styles import FNV_DEFAULT
from fo4_import.spike.creature_attacks import ATKD, POWER, attacks_of, paced, power_share, weights, with_attacks
from fo4_import.spike.void_actors import copy_record
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: derive_formid site of a paced race copy (key: the Fallout4.esm race's EditorID).
SITE = 'FNV paced attack race'
#: Fallout4.esm's moving and behind plain swings; FNV NPCs swing standing, left or right (PLAIN_SWING).
MOVING_SWINGS = frozenset({'meleeattackleftstart', 'meleeattackrightstart', 'meleeattackforwardstart',
                           'meleeattackbackstart', 'meleeattackbehindstart'})
#: The plain standing swing's attack event: AttackStandingA/B, FNV's left and right swings (havok/melee_clips).
PLAIN_SWING = 'meleeattackstart'


def needs_pacing(body: bytes) -> bool:
    """Whether RACE record `body` has an attack `paced` would change."""
    return any(paced(data) != data for tag, data in subrecords(body) if tag == b'ATKD')


def fnv_attacks(body: bytes, share: float) -> list:
    """Each ATKD of RACE `body` as FNV NPCs attack: paced, MOVING_SWINGS off, and PLAIN_SWING weighted against the
    power attacks so they take `share` of FO4's pick (creature_attacks.weights)."""
    attacks = [(list(ATKD.unpack_from(a)), a, e.rstrip(b'\0').decode().lower()) for a, e, _ in attacks_of(body)]
    plain, power = weights(1, sum(v[1] > 0 and bool(v[3] & POWER) for v, _, _ in attacks), share)
    out = []
    for values, atkd, event in attacks:
        if event in MOVING_SWINGS:
            values[1] = 0.0
        elif event == PLAIN_SWING:
            values[1] = plain
        elif values[1] > 0 and values[3] & POWER:
            values[1] = power
        out.append(paced(ATKD.pack(*values) + atkd[ATKD.size:]))
    return out


class AttackRaces:
    """Each Fallout4.esm race an NPC attacks as, paced, written once on first use."""

    def __init__(self, builder):
        """Index Fallout4.esm's races by FormID; nothing is written yet."""
        self.builder, self.made = builder, {}
        self.races = {rec.form_id: rec for rec, _ in walk(builder.fo4, b'RACE')}

    def of(self, race: int) -> 'int | None':
        """The paced copy of race `race`, written on first use; None when no attack of it has a recovery."""
        if race not in self.made:
            rec = self.races.get(race)
            self.made[race] = self._write(rec) if rec is not None and needs_pacing(rec.body) else None
        return self.made[race]

    def _write(self, rec) -> int:
        """Write race `rec` as its paced copy F3NV_<EditorID>Paced (fnv_attacks); its FormID."""
        edid = dict(subrecords(rec.body))[b'EDID'].rstrip(b'\0').decode('cp1252')
        fid = self.builder.writer.derive_formid(SITE, edid)
        atkds = iter(fnv_attacks(rec.body, power_share(self.builder.combat_styles.records[FNV_DEFAULT])))

        def edit(tag: bytes, data: bytes) -> bytes:
            return pack_subrecord(tag.decode(), next(atkds) if tag == b'ATKD' else data)
        self.builder.writer.add_record('RACE', copy_record(rec, fid, f'F3NV_{edid}Paced', edit=edit))
        self.builder.counts['RACE (paced attacks)'] += 1
        return fid

    def edit(self, subs: bytes) -> bytes:
        """NPC subrecords `subs` borrowing the paced copy of their attack race (ATKR, else RNAM); unchanged when
        they list their own attacks or the race needs no pacing."""
        found = dict(subrecords(subs))
        race = found.get(b'ATKR') or found.get(b'RNAM')
        copy = None if b'ATKD' in found or race is None else self.of(struct.unpack('<I', race)[0])
        if copy is None:
            return subs
        self.builder.counts['NPC_ on a paced attack race'] += 1
        return with_attacks(copy, b'')(subs)
