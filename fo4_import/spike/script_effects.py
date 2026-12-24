"""FNV spells of script effects as FO4's, made when a converted script names one (a Spell property).

An FNV effect is a script effect when its associated item (MGEF DATA.AssocItem)
is a script. It becomes an FO4 Script-archetype effect carrying that script's
conversion (attach.ObjectScripts.vmad), on the DATA of Fallout4.esm's scripted
area effect (TEMPLATES) with FNV's flags (FLAGS), cast and delivered as the
spell uses it: an ability is a constant effect, any other spell fire and
forget, delivered at the effect's range (one FNV casts on its caster around
it is a cloak: _cast_on_self, _cloak). The spell keeps FNV's FormID, name,
type, magnitudes, areas and durations. A spell with any other effect, an
effect condition or a script that did not convert is left out, counted.
Every copy of one FNV effect carries its family keyword (`TES4FX_<effect>`),
which a converted HasMagicEffect or IsSpellTarget tests.

See: docs/fork/fo4_pipeline.md#disguises
See: docs/commentary/record_convert_magic.md#effect-families
"""

import re
import struct
from pathlib import Path

from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_records, script_texts
from fo4_import.spike.consumable_effects import CAST_AT, effect_pair
from fo4_import.spike.destruction import fo4_names
from fo4_import.spike.perks import pack_spell
from fo4_import.spike.records import pack_keywords, pack_kywd
from script_convert.constants import mgef_family_keyword_name
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: Fallout4.esm's DATA of every script effect, ETYP of every spell, and DATA of every cloak (DetectLifeSpell's).
TEMPLATES = ('BloodyMessNearbyEffect', 'BloodyMessNearbySpell', 'DetectLifeChem')
#: FNV MGEF flag bit -> FO4's (xEdit layouts); FNV's others (allowed ranges, use skill) have no FO4 bit.
FLAGS = {0: 0, 1: 1, 2: 2, 7: 9, 8: 10, 9: 11, 10: 12, 12: 14, 24: 26, 27: 27, 28: 28}
#: FNV SPIT flag -> FO4's: area effect ignores LOS, disable absorb/reflect. FO4's Manual Cost Calc (cost 0).
SPELL_FLAGS, MANUAL_COST = {0x10: 0x80000, 0x40: 0x200000}, 0x1
#: FNV effect range -> FO4 delivery: self, touch, aimed.
DELIVERY = {'Self': 0, 'Touch': 1, 'Target': 2}
#: `[<ref>.]<command> <spell>` in FO3/FNV script text: a cast on the caster (SELF_CASTS) or Cast.
CAST = re.compile(r'(?i)(?<!\w)(cios|castimmediateonself|cast)[ \t]+,?[ \t]*(\w+)')
SELF_CASTS = frozenset(('cios', 'castimmediateonself'))
#: A script comment, to the line's end.
COMMENT = re.compile(r';[^\r\n]*')
#: FNV spell types Ability and Addiction (constant while held, never cast as a consumable's); FO4 casting types.
ABILITY, ADDICTION, CONSTANT, FIRE_AND_FORGET = 4, 10, 0, 1
#: FO4 MGEF DATA offsets of the flags and the associated item (casting type and delivery: CAST_AT).
FLAGS_AT, ASSOC_AT = 0x00, 0x08
#: FO4 casting type and SPIT flags of a cloak's inner spell (Fallout4.esm's DetectLifeCloakChemSpell's).
CONCENTRATION, CLOAKED_SPELL_FLAGS = 2, 0x380000
#: derive_formid site of a cloak's effect and inner spell (key: FNV spell EditorID, `effect` / `spell`).
CLOAK_SITE = 'FNV cloak'
#: derive_formid site of an effect (key: FNV EditorID, casting type, delivery).
SITE = 'FNV script effect'
#: derive_formid site of an effect's family keyword (key: FNV EditorID, lower case).
FAMILY_SITE = 'FNV effect family'
#: FNV effect -> Fallout4.esm keyword on FO4's effect of the item standing in for its source (effect-family-stand-ins).
FAMILY_STAND_INS = {
    **dict.fromkeys(('AddictRedAGAlcohol', 'AddictRedAGJet', 'AddictRedAGMorphine', 'AddictRedAGPsycho',
                     'AddictRedAGSteady', 'AddictRedAGTurbo', 'AddictRedCHQuantum', 'AddictRedCHRebound',
                     'AddictRedCHTobacco', 'AddictRedENBuffout', 'AddictRedENHydra', 'AddictRedPEMentats',
                     'AddictRedSTAntNectar'), 'AddictionEffect'),
    'MorphineEffect': 'StackMedXDamageResist',
}
#: Export keys of one FNV spell effect.
EFFECT_KEYS = ('EFID', 'Magnitude', 'Area', 'Duration', 'Type', 'ConditionCount')


def _effects(rec: dict) -> list:
    """FNV spell `rec`'s effects: EFFECT_KEYS' text per effect."""
    count = int(rec.get('EffectCount', 0) or 0)
    return [tuple(rec.get(f'Effect[{i}].{k}', '') for k in EFFECT_KEYS) for i in range(count)]


def _number(text: str) -> int:
    """An export integer field; 0 when blank."""
    return int(text or 0)


def self_cast_spells(texts) -> frozenset:
    """Lower-case names of the spells script `texts` cast, and cast only with CIOS / CastImmediateOnSelf."""
    kinds = {}
    for text in texts:
        for command, spell in CAST.findall(COMMENT.sub('', text)):
            kinds.setdefault(spell.lower(), set()).add(command.lower() in SELF_CASTS)
    return frozenset(spell for spell, found in kinds.items() if found == {True})


class ScriptEffects:
    """FO4 spells of FNV's script effects, each written once through a cell builder (`spell`)."""

    def __init__(self, builder, export_dir: Path):
        """Index FNV's spells and script effects."""
        self.builder, self.made, self.made_effects, self.templates = builder, {}, {}, None
        scripts = {r['FormID'] for r in export_records(export_dir, 'SCPT')}
        self.effects = {r['EditorID']: r for r in export_records(export_dir, 'MGEF')
                        if r.get('EditorID') and r.get('DATA.AssocItem') in scripts}
        self.spells = {r['EditorID'].lower(): r for r in export_records(export_dir, 'SPEL') if r.get('EditorID')}
        self.ids = {int(r['FormID'], 16): edid for edid, r in self.spells.items()}
        self.by_family = {mgef_family_keyword_name(edid).lower(): r for edid, r in self.effects.items()}
        self.effect_ids = {int(r['FormID'], 16): edid for edid, r in self.effects.items()}
        self.families, self.stand_in_families = {}, None
        self.export_dir, self.self_cast, self.live_effects = export_dir, None, None

    def spell(self, edid: str) -> 'int | None':
        """The FO4 spell of FNV spell `edid` (any case), written once; None for another name or one left out."""
        key = edid.lower()
        if key in self.spells and key not in self.made:
            self.made[key] = None
            self.made[key] = self._spell(self.spells[key])
        return self.made.get(key)

    def spell_of(self, fnv: int) -> 'int | None':
        """spell() of the FNV spell with FormID `fnv`; None for another form."""
        return self.spell(self.ids[fnv]) if fnv in self.ids else None

    def effect(self, edid: str, cast: int, delivery: int) -> 'int | None':
        """The FO4 script effect of FNV effect `edid` cast and delivered so; None for another effect or one whose
        script did not convert."""
        rec = self.effects.get(edid)
        if rec is None or not self.builder.scripts.name(int(rec['DATA.AssocItem'], 16)):
            return None
        return self._effect(rec, cast, delivery)

    def family(self, edid: str) -> int:
        """The family keyword every copy of FNV effect `edid` carries, written once."""
        name = mgef_family_keyword_name(edid)
        if name not in self.families:
            self.families[name] = fid = self.builder.writer.derive_formid(FAMILY_SITE, edid.lower())
            self.builder.writer.add_record('KYWD', pack_kywd(fid, name, 0))
            self.builder.counts['KYWD (effect families)'] += 1
        return self.families[name]

    def family_named(self, prop: str) -> 'int | None':
        """family() of the FNV script effect a `TES4FX_<effect>` property names, else its FAMILY_STAND_INS keyword;
        None for another effect or a script effect whose script did not convert (no copy can carry it)."""
        rec = self.by_family.get(prop.lower())
        if rec is None or not self.builder.scripts.name(int(rec['DATA.AssocItem'], 16)):
            return self._stand_in_family(prop.lower())
        return self.family(rec['EditorID'])

    def family_of(self, fnv: int) -> 'int | None':
        """family_named() of FNV script effect FormID `fnv`; None for another form."""
        edid = self.effect_ids.get(fnv)
        return self.family_named(mgef_family_keyword_name(edid)) if edid else None

    def _stand_in_family(self, prop: str) -> 'int | None':
        """The Fallout4.esm keyword FAMILY_STAND_INS gives the effect `prop` (lower case) names; None for another.
        See: docs/fork/fo4_pipeline.md#effect-family-stand-ins
        """
        if self.stand_in_families is None:
            keywords = fo4_names(self.builder.fo4, b'KYWD')
            self.stand_in_families = {mgef_family_keyword_name(edid).lower(): keywords[kw]
                                      for edid, kw in FAMILY_STAND_INS.items()}
        return self.stand_in_families.get(prop)

    def consumed(self, edid: str) -> 'int | None':
        """effect() of FNV effect `edid` on a consumable: fire and forget, on self."""
        return self.effect(edid, FIRE_AND_FORGET, DELIVERY['Self'])

    def _converts(self, effect: tuple) -> bool:
        """Whether an FNV effect is an unconditioned, converted script effect."""
        rec = self.effects.get(effect[0])
        return bool(rec) and not _number(effect[5]) and bool(self.builder.scripts.name(int(rec['DATA.AssocItem'], 16)))

    def _spell(self, rec: dict) -> 'int | None':
        """Write FNV spell `rec` as FO4's; its FormID, or None (counted) unless every effect _converts or, for a
        spell that is no ability or addiction, its effects convert as a consumable's (_plain_spell)."""
        effects, held = _effects(rec), _number(rec.get('SPIT.Type')) in (ABILITY, ADDICTION)
        if effects and not all(self._converts(e) for e in effects) and not held:
            return self._plain_spell(rec)
        if not effects or not all(self._converts(e) for e in effects):
            self.builder.counts['SPEL left out (not all unconditioned script effects)'] += 1
            return None
        kind = _number(rec.get('SPIT.Type'))
        cast, delivery = CONSTANT if kind == ABILITY else FIRE_AND_FORGET, DELIVERY.get(effects[0][4], 0)
        if self._cast_on_self(rec, effects):
            pairs, delivery = self._cloak(rec, effects, cast), DELIVERY['Self']
        else:
            pairs = b''.join(effect_pair(self._effect(self.effects[e[0]], cast, DELIVERY.get(e[4], 0)),
                                         float(e[1] or 0), _number(e[2]), _number(e[3])) for e in effects)
        fnv_flags = _number(rec.get('SPIT.Flags'))
        flags = MANUAL_COST | sum(fo4 for fnv, fo4 in SPELL_FLAGS.items() if fnv_flags & fnv)
        fid = self.builder.fnv_id(rec['FormID'])
        self._write_spell(fid, f'FNV_{rec["EditorID"]}', rec.get('FULL', ''), (kind, flags, cast, delivery), pairs)
        return fid

    def _cloak(self, rec: dict, effects: list, cast: int) -> bytes:
        """The one effect pair of FNV spell `rec` cast on self around its caster: a cloak (DetectLifeSpell's) of the
        widest area (as magnitude and area) and longest duration, at least 1 s, whose inner spell (concentration,
        aimed) carries `effects` with no area, each keeping the id it had cast `cast` at FNV's range, then at Self.
        Both new records are hashed at CLOAK_SITE.
        See: docs/fork/fo4_pipeline.md#cast-on-self
        """
        edid, derive, live = rec['EditorID'], self.builder.writer.derive_formid, self._live_effects()
        aimed = DELIVERY['Target']
        written = lambda e: tuple(cd for cd in ((cast, DELIVERY.get(e[4], 0)), (cast, DELIVERY['Self']))
                                  if (e[0], *cd) not in live)
        pairs = b''.join(effect_pair(self._effect(self.effects[e[0]], CONCENTRATION, aimed, written(e)),
                                     float(e[1] or 0), 0, _number(e[3])) for e in effects)
        inner = derive(CLOAK_SITE, f'{edid} spell')
        self._write_spell(inner, f'FNV_{edid}_Cloaked', '',
                          (0, MANUAL_COST | CLOAKED_SPELL_FLAGS, CONCENTRATION, aimed), pairs)
        cloak, data = derive(CLOAK_SITE, f'{edid} effect'), bytearray(self._templates()[2][b'DATA'])
        struct.pack_into('<I', data, ASSOC_AT, inner)
        struct.pack_into('<II', data, CAST_AT, cast, DELIVERY['Self'])
        self._write_effect(cloak, f'FNV_{edid}_Cloak', '', b'', bytes(data))
        area = max(_number(e[2]) for e in effects)
        return effect_pair(cloak, float(area), area, max(1, *(_number(e[3]) for e in effects)))

    def _cast_on_self(self, rec: dict, effects: list) -> bool:
        """Whether FNV applies spell `rec` around its caster: a Touch effect has an area, and every script cast of it
        is a CIOS / CastImmediateOnSelf (self_cast_spells). FNV's CIOS casts on the caster even without the MGEF's
        editor Self bit (e.g. Honest Hearts' NVDLC02DarkDaturaAttackSpell).
        See: docs/fork/fo4_pipeline.md#cast-on-self
        """
        touch = [e for e in effects if e[4] == 'Touch']
        if not any(_number(e[2]) for e in touch):
            return False
        if self.self_cast is None:
            self.self_cast = self_cast_spells(script_texts(self.export_dir))
        on_self = rec['EditorID'].lower() in self.self_cast
        self.builder.counts['SPEL made a cloak (cast on self)'] += on_self
        return on_self

    def _live_effects(self) -> set:
        """{(mgef_edid, cast, delivery)} used by non-cloak ENCH/SPEL records, which a cloak must not claim as legacy."""
        if getattr(self, 'live_effects', None) is None:
            out, folder = set(), getattr(self, 'export_dir', None)
            for sig in ('ENCH', 'SPEL') if folder else ():
                for rec in export_records(folder, sig):
                    effects = _effects(rec)
                    if sig == 'SPEL' and (rec.get('EditorID') or '').lower() in (self.self_cast or ()) \
                            and any(e[4] == 'Touch' and _number(e[2]) for e in effects):
                        continue
                    kind = _number(rec.get('SPIT.Type' if sig == 'SPEL' else 'ENIT.Type'))
                    cast = CONSTANT if (sig == 'SPEL' and kind == ABILITY) or (sig == 'ENCH' and kind == 3) else FIRE_AND_FORGET
                    out.update((e[0], cast, DELIVERY.get(e[4], 0)) for e in effects)
            self.live_effects = out
        return self.live_effects

    def _plain_spell(self, rec: dict) -> 'int | None':
        """FNV spell `rec` (no ability) as an FO4 fire-and-forget spell on self, its effects a consumable's
        (consumable_effects.Effects.pairs: the Vault 13 canteen's heal and thirst); None, counted, when none
        converts.
        See: docs/fork/fo4_plugin_layout.md#courier-packs
        """
        pairs = self.builder.consumables.effects.pairs(rec)
        if not pairs:
            self.builder.counts['SPEL left out (no effect converts)'] += 1
            return None
        fid = self.builder.fnv_id(rec['FormID'])
        self._write_spell(fid, f'FNV_{rec["EditorID"]}', rec.get('FULL', ''),
                          (_number(rec.get('SPIT.Type')), MANUAL_COST, FIRE_AND_FORGET, DELIVERY['Self']), pairs)
        return fid

    def script_spell(self, scpt: int, edid: str) -> 'int | None':
        """A fire-and-forget spell `edid`, delivered on self, of one script effect running FNV script `scpt`'s
        conversion, written once on FormIDs hashed at SITE (key: `edid`); None when the script did not convert."""
        if edid not in self.made:
            self.made[edid] = self.vmad_spell(edid, self.builder.scripts.vmad(scpt), DELIVERY['Self']) \
                if self.builder.scripts.name(scpt) else None
        return self.made[edid]

    def vmad_spell(self, edid: str, vmad: bytes, delivery: int) -> int:
        """Write fire-and-forget spell `edid` of one script effect carrying `vmad`, delivered so, on FormIDs hashed
        at SITE (key: `edid`); its FormID."""
        effect = self.vmad_effect(edid, vmad, delivery)
        fid = self.builder.writer.derive_formid(SITE, edid)
        self._write_spell(fid, edid, '', (0, MANUAL_COST, FIRE_AND_FORGET, delivery), effect_pair(effect, 0.0, 0, 0))
        return fid

    def vmad_effect(self, edid: str, vmad: bytes, delivery: int, cast: int = FIRE_AND_FORGET, flags: int = 0) -> int:
        """Write script effect `edid`Effect carrying `vmad`, cast so, with MGEF `flags`; its FormID."""
        effect = self.builder.writer.derive_formid(SITE, f'{edid} effect')
        data = bytearray(self.effect_data(cast, delivery))
        struct.pack_into('<I', data, FLAGS_AT, flags)
        self._write_effect(effect, f'{edid}Effect', '', vmad, bytes(data))
        return effect

    def ability(self, edid: str, pairs: bytes) -> int:
        """Write ability `edid` of effect `pairs` (FormID hashed at SITE); its FormID."""
        fid = self.builder.writer.derive_formid(SITE, edid)
        self._write_spell(fid, edid, '', (ABILITY, MANUAL_COST, CONSTANT, DELIVERY['Self']), pairs)
        return fid

    def _write_spell(self, fid: int, edid: str, name: str, spit: tuple, pairs: bytes) -> None:
        """Write spell `edid` of effect `pairs`; `spit`: (type, flags, casting type, delivery)."""
        kind, flags, cast, delivery = spit
        data = struct.pack('<IIIfIIffI', 0, flags, kind, 0.0, cast, delivery, 0.0, 0.0, 0)
        template = {b'ETYP': self._templates()[1][b'ETYP'], b'SPIT': data}
        self.builder.writer.add_record('SPEL', pack_spell(fid, edid, name, template, pairs))
        self.builder.counts['SPEL (script effects)'] += 1

    def _effect(self, rec: dict, cast: int, delivery: int, written: tuple = ()) -> int:
        """The FO4 script effect of FNV effect `rec` cast and delivered so, written once on its hashed FormID; it
        keeps the id of the keys earlier builds wrote it under (`written`: (cast, delivery) pairs, oldest first)."""
        key = f'{rec["EditorID"]} {cast} {delivery}'
        if key not in self.made_effects:
            derive, olds = self.builder.writer.derive_formid, tuple(f'{rec["EditorID"]} {c} {d}' for c, d in written)
            fid = derive(SITE, key, legacy=olds) if olds else derive(SITE, key)
            self.made_effects[key] = fid
            data = bytearray(self.effect_data(cast, delivery))
            fnv_flags = _number(rec.get('DATA.Flags'))
            struct.pack_into('<I', data, FLAGS_AT, sum(1 << fo4 for fnv, fo4 in FLAGS.items() if fnv_flags >> fnv & 1))
            self._write_effect(fid, f'FNV_{rec["EditorID"]}_{cast}{delivery}', rec.get('FULL', ''),
                               self.builder.scripts.vmad(int(rec['DATA.AssocItem'], 16)), bytes(data),
                               (self.family(rec['EditorID']),))
        return self.made_effects[key]

    def _write_effect(self, fid: int, edid: str, name: str, vmad: bytes, data: bytes, keywords: tuple = ()) -> None:
        """Write effect `edid` carrying `vmad` (none when empty) and `keywords`, its DATA `data`."""
        body = pack_string_subrecord('EDID', edid) + (pack_subrecord('VMAD', vmad) if vmad else b'')
        body += pack_string_subrecord('FULL', name) + pack_keywords(keywords) + pack_subrecord('DATA', data)
        body += pack_subrecord('SNDD', b'') + pack_subrecord('DNAM', b'\0')
        self.builder.writer.add_record('MGEF', pack_fo4_record('MGEF', fid, 0, body))
        self.builder.counts['MGEF (script effects)'] += 1

    def effect_data(self, cast: int, delivery: int) -> bytes:
        """A Script-archetype MGEF DATA (the TEMPLATES effect's) cast and delivered so, with no flags."""
        data = bytearray(self._templates()[0][b'DATA'])
        struct.pack_into('<I', data, FLAGS_AT, 0)
        struct.pack_into('<II', data, CAST_AT, cast, delivery)
        return bytes(data)

    def _templates(self) -> tuple:
        """{tag: data} of Fallout4.esm's TEMPLATES (effect, spell), read once."""
        if self.templates is None:
            found = {}
            for rec, _ in walk(self.builder.fo4, b'MGEF', b'SPEL'):
                subs = dict(subrecords(rec.body))
                found.setdefault(subs.get(b'EDID', b'').rstrip(b'\0').decode(), subs)
            self.templates = tuple(found[name] for name in TEMPLATES)
        return self.templates
