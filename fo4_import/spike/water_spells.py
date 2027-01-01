"""FNV water's spell (WATR XNAM) as Fallout 4's drinking and contact spells, at FNV's magnitudes.

FNV's water type names one spell: drinking casts it, and standing in the
water adds its radiation magnitude × fWadeRadiationDamageMult (swimming:
fSwimRadiationDamageMult; 0.1 both in FNV and FO3) in rads a second
(TESWaterForm::InitItem reads it and the health magnitude from the spell).
FO4's water names two: drinking (XNAM) and contact (YNAM), both raising the
same 0 to 1000 rads; FO4 applies the contact spell's magnitude every second.
Each FNV spell becomes a drinking spell copied from vanilla's clean or
irradiated one, its health and rads FNV's, its other effects a consumable's
(the Hardcore thirst, Broken Steel's poisoned basin), and, when it irradiates,
a contact spell at its rads × the wading setting.

See: docs/fork/fo4_pipeline.md#water-spells
"""

from fo4_import.base.strings import as_text
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_records, setting
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.derived_stats import PLAYER
from fo4_import.spike.radiation import named, spell_at
from record_convert.base.writer import pack_subrecord

#: Fallout4.esm's drinking spells of clean and irradiated water and its contact spell.
CLEAN, IRRADIATED, CONTACT = 'WaterFountainCleanDrinking', 'WaterRadiationDrinking', 'WaterRadiationHazard'
#: Fallout4.esm's effect every water contact spell there, in the DLC and here holds.
CONTACT_EFFECT = 'WaterRadiationHazardEffect'
#: The FNV effects of a water spell FO4's drinking spells hold first and second.
HEALTH, RADIATION = 'RestoreHealth', 'DamageRadiationLevel'
#: The game's share of a water spell's rads a second in the water (GMST, FalloutNV.exe's default).
WADE_SETTING = ('fWadeRadiationDamageMult', 0.1)
#: ledger sites (key: the FNV spell).
DRINK_SITE, CONTACT_SITE = 'FNV water drinking', 'FNV water contact'


def water_spells_of(builder) -> 'WaterSpells':
    """`builder`'s WaterSpells, made on first use and shared."""
    builder.water_spells = builder.water_spells or WaterSpells(builder)
    return builder.water_spells


def spare_waders(builder) -> None:
    """Override CONTACT_EFFECT to reach the player, or anyone swimming: rads start at the source's depth
    (combat_feel.WATER_DEPTH), and would kill the Commonwealth's NPCs standing in shallow water.
    See: docs/reference/fallout_water.md#water-depth-ours
    """
    fid, subs = named(builder.fo4, b'MGEF', CONTACT_EFFECT)
    body = b''.join(pack_subrecord(tag.decode(), as_text(tag, data)) for tag, data in subs)
    body += R.pack_ctda(C.OR_NEXT, 1.0, C.FO4.index('GetIsID'), PLAYER) + R.pack_ctda(0, 1.0, C.FO4.index('IsSwimming'))
    builder.writer.add_record('MGEF', pack_fo4_record('MGEF', fid, 0, body))


def magnitude(spell: dict, effect: str) -> tuple:
    """(magnitude, seconds) of FNV SPEL `spell`'s effect `effect`; zeros without it."""
    for i in range(int(spell.get('EffectCount', 0))):
        if spell[f'Effect[{i}].EFID'] == effect:
            return float(spell[f'Effect[{i}].Magnitude']), int(spell[f'Effect[{i}].Duration'])
    return 0.0, 0


class WaterSpells:
    """FO4 drinking and contact spells for FNV water spells, written once each through a cell builder."""

    def __init__(self, builder):
        """Index FNV's spells and read Fallout4.esm's templates."""
        self.builder, self.drinks, self.contacts = builder, {}, {}
        self.fnv = {int(r['FormID'], 16): r for r in export_records(builder.export_dir, 'SPEL')}
        self.templates = {name: named(builder.fo4, b'SPEL', name) for name in (CLEAN, IRRADIATED, CONTACT)}

    def drink(self, fnv: int) -> int:
        """The drinking spell of FNV spell `fnv`, written once; vanilla's clean one when FNV has no such spell."""
        if fnv not in self.drinks:
            spell = self.fnv.get(fnv)
            self.drinks[fnv] = self._drink(fnv, spell) if spell else self.templates[CLEAN][0]
        return self.drinks[fnv]

    def contact(self, fnv: int) -> int:
        """The contact spell of FNV spell `fnv` (its rads × WADE_SETTING a second), written once; 0 when it does
        not irradiate."""
        if fnv not in self.contacts:
            spell = self.fnv.get(fnv, {})
            rads = magnitude(spell, RADIATION)[0] * setting(self.builder.export_dir, *WADE_SETTING)
            self.contacts[fnv] = self._write(CONTACT_SITE, fnv, CONTACT, f'FNV_{spell["EditorID"]}Contact',
                                             [(rads, 0)]) if rads else 0
        return self.contacts[fnv]

    def _drink(self, fnv: int, spell: dict) -> int:
        """The drinking spell of FNV `spell`, written when its effects' tests can be; its FormID."""
        rads, effects = magnitude(spell, RADIATION), self.builder.consumables.effects
        more = effects.pairs(spell, but=(HEALTH, RADIATION))
        fits = [magnitude(spell, HEALTH), rads, (0.0, 0)]
        effects.when_ready(lambda: self._write(DRINK_SITE, fnv, IRRADIATED if rads[0] else CLEAN,
                                               f'FNV_{spell["EditorID"]}', fits, effects.tests(spell, more)))
        return self.builder.writer.derive_formid(DRINK_SITE, f'{fnv:08X}')

    def _write(self, site: str, fnv: int, template: str, edid: str, fits: list, more: bytes = b'') -> int:
        """Write a copy of `template` as `edid` with effects at `fits`, then effects `more`; its FormID."""
        fid = self.builder.writer.derive_formid(site, f'{fnv:08X}')
        body = spell_at(self.templates[template][1], edid, fits) + more
        self.builder.writer.add_record('SPEL', pack_fo4_record('SPEL', fid, 0, body))
        self.builder.counts['water spells'] += 1
        return fid
