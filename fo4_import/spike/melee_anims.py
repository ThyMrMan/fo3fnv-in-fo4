"""FO3/FNV melee and unarmed weapons on their own clips (havok.melee_clips): a keyword per class in place of FO4's
Anims1hmWeapon / Anims2hmWeapon / AnimsUnarmed, human entries in the gun race, Power Armor's in a race of their own,
and bare-handed UnarmedHuman (0xC2C27) traded onto FNV_AnimsUnarmed.

One-handed weapons keep default swings only: Rippers (AttackAnim 80) stay on FO4's Ripper clips. Two-handed melee
and unarmed weapons map every converted weapon, with slashing gauntlets (AttackAnim 38) and power fists (AttackAnim 50)
on their own attack variants sharing the base H2H folder.

See: docs/fork/fo4_combat_feel.md#attack-clips
"""

import struct

from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS, subgraph_entries
from fo4_import.havok.melee_clips import (ANIMS, SPEC_1HM, SPEC_2HM, SPEC_H2H, SPEC_H2H_3, SPEC_H2H_5, MeleeClips,
                                          MeleeSpec, traded)
from fo4_import.spike.mutant_subgraphs import additive_race
from fo4_import.spike.records import pack_kywd
from fo4_import.spike.weapon_routes import anim_type
from tes5_import.base.tes5_reader import first_sub, subrecords, walk
from tes5_import.base.writer import pack_subrecord

#: FNV WEAP animation types: hand-to-hand, one-handed melee, two-handed melee.
UNARMED, ONE_HANDED, TWO_HANDED = 0, 1, 2
#: One-handed AttackAnim values playing default swings (default, AttackLeft); Rippers (80) stay vanilla.
DEFAULT_SWINGS = (255, 26)
#: Unarmed AttackAnim values for slashing gauntlets (Attack3) and power fists (Attack5).
GAUNTLET_SWING, FIST_PUNCH = 38, 50
#: Fallout4.esm's PowerArmorRace (SADD target) and UnarmedHuman (bare-handed human WEAP).
POWER_ARMOR, UNARMED_HUMAN = 0x1D31E, 0xC2C27
#: derive_formid sites and EditorIDs (kept identical for 1HM and Power Armor FormID stability).
KEYWORD_SITE, KEYWORD_EDID = 'FNV melee anims KYWD', f'FNV_{ANIMS}'
RACE_SITE, RACE_EDID = 'FNV power armor melee RACE', 'FNV_PowerArmorRaceSubGraphDataAdditive'


# ---------------------------------------------------------------------------
# Class selection
# ---------------------------------------------------------------------------

def spec_of(rec: dict) -> 'MeleeSpec | None':
    """The MeleeSpec for FO3/FNV WEAP `rec`, or None when `rec` keeps FO4's clips."""
    kind, attack = anim_type(rec), int(rec.get('DNAM.AttackAnim', 255))
    if kind == ONE_HANDED:
        return SPEC_1HM if attack in DEFAULT_SWINGS else None
    if kind == TWO_HANDED:
        return SPEC_2HM
    if kind == UNARMED:
        return SPEC_H2H_3 if attack == GAUNTLET_SWING else SPEC_H2H_5 if attack == FIST_PUNCH else SPEC_H2H
    return None


def swings(rec: dict) -> bool:
    """Whether FO3/FNV WEAP `rec` uses converted melee or unarmed clips."""
    return spec_of(rec) is not None


def _swap_kwda(kwda: bytes, old: int, own: int) -> 'bytes | None':
    """`kwda` with `old` replaced by `own`, or None when `old` is absent."""
    ids = struct.unpack(f'<{len(kwda) // 4}I', kwda)
    return struct.pack(f'<{len(ids)}I', *(own if k == old else k for k in ids)) if old in ids else None


# ---------------------------------------------------------------------------
# Subgraph and weapon wiring
# ---------------------------------------------------------------------------

class MeleeAnims:
    """Melee and unarmed class keywords and subgraph entries, made on first use."""

    def __init__(self, builder, guns):
        """`guns`: spike.guns.Guns, whose GunClips race takes the human entries."""
        self.builder, self.guns = builder, guns
        self.own, self.replaced, self._clips = {}, {}, None

    def keywords(self, rec: dict, template: dict) -> dict:
        """{b'KWDA': `template`'s keywords with its melee/unarmed Anims keyword traded for ours}, else {}."""
        spec = spec_of(rec)
        old = self.builder.keywords.get(spec.vanilla) if spec else None
        if spec is None or old is None:
            return {}
        swapped = _swap_kwda(template.get(b'KWDA', b''), old, self._own(spec))
        return {b'KWDA': swapped} if swapped is not None else {}

    def _clips_writer(self) -> MeleeClips:
        """The shared MeleeClips writer for this build."""
        if self._clips is None:
            self._clips = MeleeClips(self.guns.gun_clips())
        return self._clips

    def _own(self, spec: MeleeSpec) -> int:
        """Our keyword for `spec`, writing its clips and human entries on first use."""
        if spec.key not in self.own:
            writer, fo4, old = self.builder.writer, self.builder.fo4, self.builder.keywords[spec.vanilla]
            fid = writer.derive_formid(KEYWORD_SITE, spec.key)
            kind = next(struct.unpack('<I', first_sub(r.body, b'TNAM'))[0] for r, _ in walk(fo4, b'KYWD')
                        if r.form_id == old)
            writer.add_record('KYWD', pack_kywd(fid, spec.edid, kind))
            written = self._clips_writer().add(old, fid, spec)
            self.own[spec.key], self.replaced[fid] = fid, old
            self.builder.counts['melee swings on FNV clips'] += len(written)
        return self.own[spec.key]

    def _write_bare_unarmed(self) -> None:
        """Override UnarmedHuman (0xC2C27) on base builds so bare-handed fighting uses FNV_AnimsUnarmed."""
        if self.builder.built or SPEC_H2H.vanilla not in self.builder.keywords:
            return
        old, own = self.builder.keywords[SPEC_H2H.vanilla], self._own(SPEC_H2H)
        rec = next((r for r, _ in walk(self.builder.fo4, b'WEAP') if r.form_id == UNARMED_HUMAN), None)
        if rec is None:
            return
        out = []
        for sig, body in subrecords(rec.body):
            if sig == b'KWDA':
                body = _swap_kwda(body, old, own) or body
            out.append(pack_subrecord(sig.decode(), body))
        self.builder.writer.add_record('WEAP', pack_fo4_record('WEAP', UNARMED_HUMAN, rec.flags, b''.join(out)))

    def write(self) -> None:
        """Write bare-handed UnarmedHuman override (base builds) and Power Armor entries for all used specs."""
        self._write_bare_unarmed()
        if not self.replaced:
            return
        builder = self.builder
        races = {r.form_id: list(subrecords(r.body)) for r, _ in walk(builder.fo4, b'RACE')
                 if r.form_id in (POWER_ARMOR, HUMAN_SUBGRAPHS)}
        pa_entries = subgraph_entries(races[POWER_ARMOR])
        entries = [e for own, old in self.replaced.items() for e in traded(pa_entries, old, own)]
        if not entries:
            return
        edid = f'{RACE_EDID}_{plugin_stem(builder.export_dir)}' if builder.built else RACE_EDID
        subs = additive_race(edid, races[HUMAN_SUBGRAPHS], entries, POWER_ARMOR)
        builder.writer.add_record('RACE', pack_fo4_record('RACE', builder.writer.derive_formid(RACE_SITE, edid), 0,
                                                          b''.join(pack_subrecord(s.decode(), b) for s, b in subs)))
