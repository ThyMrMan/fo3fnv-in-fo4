"""FNV chem addiction as FO4's: a counterpart chem's addiction spell, else one of its own built as vanilla's are.

FNV's ENIT names a withdrawal spell and an addiction chance. Both exes roll the chance, or, on a chem carrying the
usage monitor (consumable_effects, Fallout4.esm's UMON), its active magnitudes less fAddictionUsageMonitorThreshold.
A converted chem whose withdrawal is in COUNTERPARTS takes the counterpart chem's addiction spell at FNV's chance.
Any other FNV withdrawal gets an Addiction-type spell of its own on Jet's (SHAPES) carrying FNV's effects
(perks.constant_effect) with FO4's MARKERS for FNV's FNV_MARKER, written after perks (write_spells). Vanilla's
AddictionOdds effects and AddictionKeyword keywords stay off the chems: AddictionManager would add their actor value.

See: docs/fork/fo4_pipeline.md#chem-addiction
"""

import struct

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.perks import pack_spell
from record_convert.base.writer import pack_subrecord

#: FNV withdrawal spell -> the Fallout4.esm chem whose addiction it becomes.
COUNTERPARTS = {'WithdrawalAlcohol': 'BeerGwinnettStout_Cold', 'WithdrawalPsycho': 'Psycho', 'WithdrawalJet': 'Jet',
                'MS09WithdrawalUltrajet': 'Jet', 'WithdrawalMentats': 'Mentats', 'WithdrawalBuffout': 'Buffout',
                'WithdrawalMorphine': 'MedX'}
#: FO4 ENIT offset of the addiction spell and chance.
ADDICTION_AT = 8
#: Fallout4.esm's withdrawal spell an own one is shaped on.
SHAPES = ('AbAddictionJet',)
#: Vanilla withdrawal spell effects beside the stat losses: the companions' reaction and the addictions count.
MARKERS = ('CA_AddictionEffect', 'abAddictionCount')
#: FNV's withdrawal marker effect (MARKERS stand in for it); FNV spell type Addiction.
FNV_MARKER, FNV_ADDICTION = 'AddictionEFFECT', '10'
#: derive_formid site of an own addiction's spell (key: 'SPEL' and the FNV withdrawal's EditorID).
SITE = 'FNV addiction'
#: The FNV condition function reading an actor value.
AV_TEST = 'GetActorValue'


class Addictions:
    """FO4 addiction spells per FNV withdrawal spell: Fallout4.esm's counterpart chems', else own ones."""

    def __init__(self, builder, chems: dict, names: dict, shapes: dict):
        """`chems`: {EditorID: subrecords} (COUNTERPARTS'); `names`: {FormID: EditorID};
        `shapes`: {EditorID: subrecords} of SHAPES."""
        self.builder, self.names, self.shapes = builder, names, shapes
        self.spells = {w.lower(): addiction_spell(chems[chem]) for w, chem in COUNTERPARTS.items()}
        self.withdrawals = {r['EditorID'].lower(): r for r in export_records(builder.export_dir, 'SPEL')
                            if r.get('SPIT.Type') == FNV_ADDICTION}
        self.unwritten, self.perks_written = [], False

    def spell(self, withdrawal: str) -> 'int | None':
        """FO4 addiction spell of FNV `withdrawal` (EditorID, any case), or None.
        See: docs/fork/fo4_pipeline.md#chem-addiction
        """
        key = withdrawal.lower()
        return self.spells[key] if key in self.spells or self._own(key) else None

    def apply(self, withdrawal: str, chance: float) -> 'bytes | None':
        """ENIT's addiction spell and chance for an FNV chem with `withdrawal`; None for no withdrawal, counted when
        it names no FNV addiction spell."""
        if not withdrawal:
            return None
        spell = self.spell(withdrawal)
        if spell is None:
            self.builder.counts['ALCH addiction left out (no withdrawal spell)'] += 1
            return None
        own = withdrawal not in COUNTERPARTS
        self.builder.counts['ALCH addiction (own)' if own else 'ALCH addiction (FO4 counterpart)'] += 1
        return struct.pack('<If', spell, chance)

    def _own(self, key: str) -> bool:
        """Make the own addiction spell of the FNV withdrawal whose lower-case name is `key`, queued (write_spells);
        False when it names no FNV addiction spell."""
        rec = self.withdrawals.get(key)
        if rec is None:
            return False
        self.spells[key] = fid = self.builder.writer.derive_formid(SITE, f'SPEL {rec["EditorID"]}')
        self.builder.counts['addiction (own)'] += 1
        self.unwritten.append((fid, rec))
        if self.perks_written:
            self.write_spells()
        return True

    def write_spells(self) -> None:
        """Write the own withdrawal spells _own queued, and from now on each as it is made; after perks.write,
        whose form map their effects' conditions read (perks.constant_effect)."""
        self.perks_written, shape = True, self.shapes[SHAPES[0]]
        markers = b''.join(pack_subrecord('EFID', b) + pack_subrecord('EFIT', shape[i + 1][1])
                           for i, (s, b) in enumerate(shape)
                           if s == b'EFID' and self.names.get(struct.unpack('<I', b)[0]) in MARKERS)
        for fid, rec in self.unwritten:
            self.builder.writer.add_record('SPEL', pack_spell(fid, f'FNV_{rec["EditorID"]}', rec.get('FULL', ''),
                                                              dict(shape), self._effects(rec) + markers))
        self.unwritten.clear()

    def _effects(self, rec: dict) -> bytes:
        """EFID/EFIT pairs and conditions of FNV withdrawal `rec`'s effects but FNV_MARKER; one left out, counted."""
        out = b''
        for key in (f'Effect[{i}]' for i in range(int(rec.get('EffectCount', 0) or 0))):
            if rec[f'{key}.EFID'] == FNV_MARKER:
                continue
            settled = self._settled(rec, key)
            made = settled and self.builder.perks.constant_effect(settled, key)
            self.builder.counts['withdrawal effect' if made else f'withdrawal effect left out ({rec[f"{key}.EFID"]})'] += 1
            out += made[0] + made[1] if made else b''
        return out

    def _settled(self, rec: dict, key: str) -> 'dict | None':
        """`rec` with effect `key`'s tests of an actor value FO4 lacks settled: nothing sets one, so it reads 0
        (withdrawals test IgnoreCrippledLimbs == 0); a passing test is left out, None when one fails."""
        raws = [rec[f'{key}.Condition[{j}].Raw'] for j in range(int(rec.get(f'{key}.ConditionCount', 0) or 0))]
        kept = []
        for raw in raws:
            cond = C.parse(raw)
            other = cond['func'] != AV_TEST or not 0 <= cond['p1'] < len(C.FNV_AV_NAMES)
            if other or actor_value_form(C.fnv_av_name(cond['p1']), self.builder.perks.helper_index) is not None:
                kept.append(raw)
            elif not C.compare(cond, 0.0):
                return None
        out = {k: v for k, v in rec.items() if not k.startswith(f'{key}.Condition')}
        return {**out, f'{key}.ConditionCount': str(len(kept)), **{f'{key}.Condition[{j}].Raw': raw
                                                                  for j, raw in enumerate(kept)}}


def addiction_spell(subs: list) -> int:
    """The addiction spell of a Fallout4.esm chem's subrecords `subs` (its ENIT's)."""
    return struct.unpack_from('<I', dict(subs)[b'ENIT'], ADDICTION_AT)[0]
