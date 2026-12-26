"""FO3/FNV creatures' built-in weapons (weapon_routes.attack_gear) as records scripts can use.

A creature's built-in weapon (ED-E's zap gun, a turret's laser) has no model, and its FO4 stand-in fights with its
own, so no inventory takes one. Scripts still count, add and remove it, fire it from a marker (`FireWeapon`: Mothership
Zeta's ship guns) or have an actor use it (`UseWeapon`: Liberty Prime), and form lists name it. Each one a script or a
list reaches becomes a non-playable copy of an FO4 creature gun, firing its own FO3/FNV projectile: the gun its first
carrier's stand-in fights with, else its animation type's (GUNS), or FO4's bare hands for one with no projectile.

The copies wait for write(): the creatures, whose stand-ins pick the gun, are indexed after the first lists are made.

See: docs/fork/fo4_weapon_routes_plan.md#creature-gear
"""

from fo4_import.spike.replacements import BASE, Replacement

#: FNV animation type -> the Fallout4.esm creature gun of a weapon with no carrier's (EYEBOT for a type not here).
GUNS = {5: 'TurretMountedLaserGun01', 6: 'TurretMountedLaserGun01', 7: 'SentryBotRightMinigun',
        8: 'SentryBotRightMinigun', 9: 'SentryBotLeftMiniRocketLauncher'}
#: Fallout4.esm's eyebot gun, and the unarmed weapon a weapon without a projectile copies.
EYEBOT, UNARMED = 'WeapEyebot', 'UnarmedHuman'
#: The weapon route report's name for these.
ROUTE = "creature gear (for scripts, in no inventory)"


class CreatureGear:
    """One build's built-in creature weapons: their FormIDs, and those waiting to be written."""

    def __init__(self, write_weapon):
        """`write_weapon(FNV FormID, WEAP record, its Replacement)` writes one."""
        self.write_weapon, self.made, self.waiting = write_weapon, {}, []
        #: {FO4 FormID: EditorID} of Fallout4.esm's non-playable weapons.
        self.names = {}

    def keep(self, fnv: int, rec: dict, fid: int, builder) -> None:
        """Take in weapon `rec` (`fnv`), written as `fid`: by write(), or now after it."""
        self.made[fnv] = fid
        if self.waiting is None:
            self.write_weapon(fnv, rec, self.entry(fnv, rec, builder))
        else:
            self.waiting.append((fnv, rec))

    def entry(self, fnv: int, rec: dict, builder) -> Replacement:
        """What weapon `rec` is written on: `builder`'s first carrier's stand-in's gun, else its type's."""
        creatures = getattr(builder, 'creatures', None)
        gun = self.names.get(creatures.stand_in_gun(fnv)) if creatures else None
        if not int(rec.get('DNAM.Projectile', '0') or '0', 16):
            gun = UNARMED
        gun = gun or GUNS.get(int(rec.get('DNAM.FalloutAnimType', -1)), EYEBOT)
        return Replacement(BASE, gun, 'stats', category='weapon', origin='route')

    def write(self, builder) -> int:
        """Write the waiting ones; how many."""
        waiting, self.waiting = self.waiting, None
        for fnv, rec in waiting:
            self.write_weapon(fnv, rec, self.entry(fnv, rec, builder))
        return len(waiting)
