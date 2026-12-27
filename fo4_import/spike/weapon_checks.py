"""The checks a gun built on its own mesh (weapon_routes step 3) is measured by before anything is written:

- muzzle: a gun that fires has a ProjectileNode in its mesh (FO4 fires from that node; without one the shots leave
  from where the template's muzzle sits, inside or beside the FNV mesh). One without goes on its FO4 gun's mesh;
- clips: its clips converted (a gun without plays its template's);
- arms: while a rifle aims, FO4's arms hide no more of the screen (ARMS_LIMIT) than on the rifles played and kept
  (gun_view.Arms.cover of its converted WPNIdleSighted, the camera lift applied). One over it is built on the
  gun whose hold keeps them down (Guns.fallback) instead; its mesh stays its own. A pistol is aimed over the
  hand, and a built-in scope draws over everything, so theirs is reported only.

See: docs/fork/fo4_weapon_routes_plan.md#checks
"""

from fo4_import.base.install import game_archives
from fo4_import.havok.gun_view import Arms
from fo4_import.nif.gun import MUZZLE
from fo4_import.pipeline.work_cache import standing
from fo4_import.spike.gun_choice import STANCES, built_in_scope
from fo4_import.spike.weapon_routes import anim_type

#: The most of the screen a rifle's arms hide while aiming; the rifles played and kept: 3-9%, the bad ones 31%.
ARMS_LIMIT = 0.10
SIGHTED = 'WPNIdleSighted'
#: The routes of a gun on its own mesh: the nearest FO4 gun's hold, the clear one's, and neither under ARMS_LIMIT.
OWN, CLEAR, IN_VIEW = 'own mesh', 'own mesh, clear hold', 'own mesh, arms in view'


class WeaponChecks:
    """Runs the checks for one build's guns (`guns`: spike.guns.Guns), FO4's arms read once and on first use;
    `listed`(gun): its hand entry or None (WeaponRoutes.listed)."""

    def __init__(self, guns, listed=lambda rec: None):
        """Checks over `guns`."""
        self.guns, self.listed, self.arms, self.ahead = guns, listed, None, None

    def measured(self, rec: dict, chosen: tuple) -> tuple:
        """({check: value as reported}, the share of the screen the arms hide or None) of gun `rec` on choose()'s
        `chosen`."""
        fires = int(rec.get('DNAM.Projectile') or '0', 16) != 0
        checks = {'muzzle': 'yes' if MUZZLE in chosen[2][3] else 'no' if fires else 'none needed'}
        kept = self.guns.preview(rec, chosen, SIGHTED)
        if kept is None or kept[0] is None or kept[1] is None:
            return {**checks, 'clips': 'template'}, None
        lift = float(kept[0].lift or 0.0)
        share = standing('arms_cover', Arms.__module__, (kept[1], lift, kept[2]),
                         lambda: self._arms().cover(kept[1], lift, kept[2]))
        return {**checks, 'arms': 'unread' if share is None else f'{share:.0%}'}, share

    def settled(self, rec: dict, chosen: tuple) -> tuple:
        """(choose()'s answer to build gun `rec` on, its route (OWN, CLEAR, IN_VIEW), why it is not `chosen`, {check:
        value}); the first None for a fired gun with no muzzle. The plugin's other guns are settled with the first,
        so their second clips are made in the pool."""
        if self.ahead is None:
            self.guns.warm_clips()
            pairs = [(r, c) for r, c in self.guns.unlisted() if self.listed(r) is None]
            self.ahead = {id(c): (c, done) for (_, c), done in zip(pairs, self._settle(pairs))}
        held = self.ahead.pop(id(chosen), None)
        return held[1] if held is not None and held[0] is chosen else self._settle([(rec, chosen)])[0]

    def _settle(self, pairs: list) -> list:
        """settled() of each of `pairs` [(gun record, choose()'s answer)]."""
        first = [self.measured(rec, chosen) for rec, chosen in pairs]
        others = [self.guns.fallback(rec, chosen) if self._hidden(rec, chosen, share) else None
                  for (rec, chosen), (_, share) in zip(pairs, first)]
        self.guns.warm_on([(rec, other) for (rec, _), other in zip(pairs, others) if other is not None])
        return [self._answer(rec, chosen, found, other)
                for (rec, chosen), found, other in zip(pairs, first, others)]

    def _answer(self, rec: dict, chosen: tuple, found: tuple, other: 'tuple | None') -> tuple:
        """settled() of gun `rec` measured as `found` on `chosen`, with its fallback `other` when it has one."""
        checks, share = found
        if checks['muzzle'] == 'no':
            return None, 'template mesh', 'no ProjectileNode in its mesh', checks
        if not self._hidden(rec, chosen, share):
            return chosen, OWN, '', checks
        why = f'{share:.0%} of the screen behind the arms on {chosen[0].weapon}'
        if other is None:
            return chosen, IN_VIEW, why, checks
        theirs, less = self.measured(rec, other)
        if less is None or less >= share:
            return chosen, IN_VIEW, f'{why}, {theirs.get("arms", "no clips")} on {other[0].weapon}', checks
        return other, IN_VIEW if less > ARMS_LIMIT else CLEAR, why, theirs

    def _hidden(self, rec: dict, chosen: tuple, share: 'float | None') -> bool:
        """Whether rifle `rec`, aimed with no scope on `chosen`, has `share` too high."""
        return (share is not None and share > ARMS_LIMIT and STANCES.get(anim_type(rec)) == 'rifle'
                and not (built_in_scope(rec) and self.guns.choices.magnified_scope(chosen[0].includes)))

    def _arms(self) -> Arms:
        """FO4's first-person arms, read once."""
        if self.arms is None:
            self.arms = Arms(game_archives().read)
        return self.arms
