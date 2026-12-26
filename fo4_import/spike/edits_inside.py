"""The masters' records a plugin changes without holding them, and the records only made when something asks.

Our build writes some source records inside others: an enchantment's effects into each gun's own on-hit enchantment,
an ammo effect into the round's mod. A mod changing the enchantment changes in FO3/FNV every gun on it, held or not,
so those guns are the mod's edit here too (Edits.carriers). Others are made only when a build meets something using
them (a package on its actor, a water type in its cell), which a mod editing just that record does not (remake).

See: docs/fork/fo4_plugin_layout.md#edits-inside
"""

import re

from fo4_import.pipeline.export_index import export_masters, export_records, master_records, own_records
from fo4_import.spike import attack_spells, combat_styles
from fo4_import.spike.placeable_water import OPEN_SITE, WATER_SITE
from fo4_import.spike.projectile_copies import SITES

#: {type: its fields naming a record our build writes inside its own}.
CARRIES = {sig: re.compile(fields) for sig, fields in {
    'SPEL': r'Effect\[\d+\]\.EFID', 'ENCH': r'Effect\[\d+\]\.EFID', 'ALCH': r'Effect\[\d+\]\.EFID',
    'EXPL': 'EITM', 'ARMO': 'EITM', 'WEAP': r'EITM|CRDT\.Effect', 'PERK': r'Effect\[\d+\]\.Ability',
    'AMMO': r'RCIL\[\d+\]'}.items()}
#: The types only ever written inside another.
INSIDE = ('MGEF', 'AMEF')
#: The types made only as a weapon firing or loading them is, and that weapon's fields naming them.
SHOT, FIRED = ('PROJ', 'AMMO'), ('DNAM.Projectile', 'NAM0')
#: Export fields that are no edit.
BOOKKEEPING = frozenset({'RecordFlags', 'VersionControl', 'FormVersion', 'Unknown'})


def content(rec: dict) -> dict:
    """What export record `rec` says: its filled fields, BOOKKEEPING aside."""
    return {key: value for key, value in rec.items() if value != '' and key not in BOOKKEEPING}


def unnamed(rec: dict, below: dict) -> bool:
    """Whether `rec`'s export lost an effect name its master's copy `below` has.
    See: docs/commentary/fo3fnv_export_records.md#master-effects
    """
    return any(value == '' and key.endswith('.EFID') and below.get(key) for key, value in rec.items())


class Edits:
    """What the plugin exported at `export_dir` changes in its masters' records: `changed` {type: {FormID: record}}
    of those it holds and says otherwise (of the types this module names), `carriers` {FormID: (type, record)} of
    those it does not hold that have a changed one written inside them, `shooters` the weapons that make its changed
    projectiles and rounds."""

    def __init__(self, export_dir):
        """Compare the plugin's overrides with the newest master's copy, then find what carries them."""
        self.dir, self.masters = export_dir, export_masters(str(export_dir))
        self.held = {rec['FormID'].upper() for sig in CARRIES for rec in own_records(export_dir, sig)}
        self.changed = {sig: self._changed(sig) for sig in {*INSIDE, *SHOT, *CARRIES, *(s for sigs in REMADE for s in sigs)}}
        self.carriers = self._carriers()
        self.shooters = self._shooters()

    def _changed(self, sig: str) -> dict:
        """{FormID: record} of the master `sig` records the plugin holds with other content."""
        own = {int(rec['FormID'], 16): rec for rec in own_records(self.dir, sig)}
        below = {}
        for folder in self.masters if any(fid >> 24 < len(self.masters) for fid in own) else ():
            below.update((int(rec['FormID'], 16), rec) for rec in master_records(str(self.dir), folder, sig))
        return {fid: rec for fid, rec in own.items() if fid in below and content(rec) != content(below[fid])
                and not unnamed(rec, below[fid])}

    def _names(self, recs) -> set:
        """What a field naming one of `recs` can hold: its FormID, its EditorID (EFID)."""
        return {name for rec in recs for name in (rec['FormID'].upper(), rec.get('EditorID', '').upper()) if name}

    def _carriers(self) -> dict:
        """{FormID: (type, record)} not held, that name a changed record, or another carrier, in a CARRIES field."""
        names, out = self._names(rec for recs in self.changed.values() for rec in recs.values()), {}
        for sig, fields in CARRIES.items() if names else ():
            for rec in export_records(self.dir, sig):
                if any(fields.fullmatch(key) and value.upper() in names for key, value in rec.items()):
                    names |= self._names([rec])
                    if rec['FormID'].upper() not in self.held:
                        out[int(rec['FormID'], 16)] = sig, rec
        return out

    def _shooters(self) -> set:
        """The FormIDs of the weapons firing, or loading (one or in a list), a changed projectile or round."""
        shot = {f'{fid:08X}' for sig in SHOT for fid in self.changed.get(sig, ())}
        shot |= {f'{fid:08X}' for fid, (sig, _) in self.carriers.items() if sig in SHOT}
        if shot:
            shot |= {rec['FormID'].upper() for rec in export_records(self.dir, 'AMMO')
                     if rec.get('DAT2.Projectile', '').upper() in shot}
            shot |= {rec['FormID'].upper() for rec in export_records(self.dir, 'FLST')
                     if any(key.startswith('LNAM[') and value.upper() in shot for key, value in rec.items())}
        return {int(rec['FormID'], 16) for rec in export_records(self.dir, 'WEAP') if shot
                if any(rec.get(key, '').upper() in shot for key in FIRED)}

    def of(self, *sigs: str) -> dict:
        """{FormID: record} of the changed records and carriers of types `sigs`."""
        out = {fid: rec for fid, (sig, rec) in self.carriers.items() if sig in sigs}
        for sig in sigs:
            out.update(self.changed.get(sig, {}))
        return out


def remake(builder, edits: Edits) -> None:
    """Make through `builder` the changed records and carriers nothing it placed asked for, each only where a built
    master made it; counted.
    See: docs/fork/fo4_plugin_layout.md#edits-inside
    """
    for sigs, make in REMADE.items():
        for fid, rec in sorted(edits.of(*sigs).items()):
            builder.counts[f'edits remade ({rec["Signature"]})'] += bool(make(builder, fid, rec))
    for fid in sorted(edits.shooters):
        if _theirs(builder, fid):
            builder.items.item(fid)


def _theirs(builder, fid: int) -> bool:
    """Whether a built master holds source record `fid` 1:1."""
    return builder.ids.held(fid) in builder.in_masters


def _message(builder, fid: int, rec: dict) -> bool:
    """Make message `rec` again."""
    return _theirs(builder, fid) and bool(builder.scripts.message(rec['EditorID']))


def _package(builder, fid: int, rec: dict) -> bool:
    """Make package `rec` again, for the first actor running it."""
    packages, fnv = builder.packages, rec['FormID']
    return _theirs(builder, fid) and bool(packages.package(fnv, builder.npcs.form_map, packages.runner(fnv)))


def _leveled(builder, fid: int, rec: dict) -> bool:
    """Make leveled actor list `rec` again."""
    return _theirs(builder, fid) and builder.npcs.actor_form(rec['FormID']) is not None


def _spell(builder, fid: int, rec: dict) -> bool:
    """Make spell `rec` again: an actor's or script's (1:1), a creature's attack (AttackSpells)."""
    edid, attacks = rec['EditorID'], builder.creatures.attack_spells
    if builder.writer.from_master(attack_spells.SITE, edid) is not None:
        attacks.attack(fid)
    elif not _theirs(builder, fid):
        return False
    return bool(not _theirs(builder, fid) or builder.perks.named_ability(edid) or builder.scripts.effects.spell(edid))


def _style(builder, fid: int, rec: dict) -> bool:
    """Make combat style `rec` again on every body a master made it on."""
    styles, site = builder.combat_styles, combat_styles.SITE
    names = {0: '', **{stand: edid for stand, (edid, _) in styles.bodies.items()}}
    found = [stand for stand, name in names.items()
             if builder.writer.from_master(site, combat_styles.style_key(fid, name)) is not None]
    return any([styles.of(fid, stand) for stand in found])


def _water(builder, fid: int, rec: dict) -> bool:
    """Make water type `rec` again, a pool's and an outdoor one's, as the masters did."""
    water, key = builder.placeable_water, f'{fid:08X}'
    found = [out for out, site in ((False, WATER_SITE), (True, OPEN_SITE))
             if builder.writer.from_master(site, key) is not None]
    return any([water.of(fid, out) for out in found])


def _explosion(builder, fid: int, rec: dict) -> bool:
    """Make explosion `rec` again on every stand-in a master made it on."""
    copies, site = builder.projectiles.copies, SITES['EXPL']
    found = [stand for stand in copies.vanilla
             if builder.writer.from_master(site, f'{fid:08X} {stand:08X}') is not None]
    return any([copies.explosion(stand, fid) for stand in found])


#: {source types: the maker that makes one of them again}.
REMADE = {('MESG',): _message, ('PACK',): _package, ('LVLN', 'LVLC'): _leveled, ('SPEL',): _spell, ('CSTY',): _style,
          ('WATR',): _water, ('EXPL',): _explosion}
