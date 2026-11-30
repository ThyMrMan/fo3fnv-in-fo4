"""FNV's gun spread sum and the cone of fire that stands for a gun's Min Spread and the player's sway together.

FalloutNV.exe's sum S (0x646910) adds a penalty per stance, is scaled by the skill and floored. It scales the gun's
sway, an authored loop of WOBBLE degrees (rms) off aim at S = 1, which the bullet follows, its Min Spread cone on
top. FO4 has no such sway, so a cone takes the size with the same rms miss: a uniform radius R has rms R / sqrt(3),
and R(S) = sqrt(Min Spread^2 + 3 WOBBLE^2 S^2) degrees.

See: docs/fork/fo4_plan_aim_sway.md#opt-1
"""

import math
import struct
from dataclasses import dataclass, replace

#: S's stance penalties (FalloutNV.exe): standing, unaimed, walking, running; its floor.
STANDING, UNAIMED, WALKING, RUNNING, FLOOR = 0.1, 0.2, 0.1, 0.2, 0.01
#: S standing at the hip, running at the hip, crouched at the hip, aimed standing.
HIP, HIP_RUNNING, HIP_CROUCHED, AIMED = STANDING + UNAIMED, STANDING + UNAIMED + RUNNING, UNAIMED, STANDING
#: rms degrees off aim at S = 1 of each animation type's wobble NIF: pistols 1HP, rifles 2HR, the rest 2HA/2HH/2HL.
WOBBLE = {3: 4.42, 4: 4.42, 5: 4.40, 6: 4.63, 7: 4.40, 8: 4.63, 9: 4.63}
#: FNV WEAP DNAM offsets: animation type (u32), Flags1 (u8), Min Spread (float), projectile count (u8), Flags2 (u32).
ANIM, FLAGS1, MIN_SPREAD, PROJECTILES, FLAGS2 = 0, 12, 16, 42, 56
#: Flags1 Has Scope; Flags2 Scope from Mod.
HAS_SCOPE, SCOPE_FROM_MOD = 0x4, 0x2000
#: Keyword marking a weapon whose cone never varies (several projectiles: FNV's sway moves the whole pattern).
FIXED_CONE = 'FNV_FixedCone'


@dataclass(frozen=True)
class GunSpread:
    """An FNV gun's Min Spread (degrees), its wobble, whether its cone is fixed, whether it has its own scope."""
    spread: float
    wobble: float
    fixed: bool
    scoped: bool

    def radius(self, total: float, spread: float) -> float:
        """R(`total`) with Min Spread `spread`, in degrees."""
        return spread if self.fixed else math.sqrt(spread ** 2 + 3 * (self.wobble * total) ** 2)

    def ratio(self, total: float) -> float:
        """R(`total`) over R(HIP); 1 for no cone at all."""
        hip = self.radius(HIP, self.spread)
        return self.radius(total, self.spread) / hip if hip else 1.0

    def cone(self) -> tuple:
        """(min, max, sneak mult, iron sights mult) of its FO4 aim model, the angles full ones.
        See: docs/fork/fo4_plan_aim_sway.md#opt-1
        """
        hip = self.radius(HIP, self.spread)
        sights = self.spread / hip if self.scoped and hip else self.ratio(AIMED)
        return 2 * hip, 2 * self.radius(HIP_RUNNING, self.spread), self.ratio(HIP_CROUCHED), sights

    def scope_cut(self) -> float:
        """The factor less 1 an added scope puts on the iron sights mult."""
        aimed = self.radius(AIMED, self.spread)
        return 0.0 if self.scoped or not aimed else self.spread / aimed - 1.0

    def spread_cuts(self, less: float) -> tuple:
        """The factors less 1 on cone()'s angles and sights mult at `less` Min Spread."""
        low, high, _, sights = self.cone()
        cut = replace(self, spread=max(self.spread - less, 0.0)).cone()
        return tuple(new / old - 1.0 if old else 0.0 for new, old in zip((cut[0], cut[1], cut[3]), (low, high, sights)))


def gun_spread(dnam: bytes) -> 'GunSpread | None':
    """The GunSpread of an FNV WEAP `dnam`; None when it is too short."""
    if len(dnam) < FLAGS2 + 4:
        return None
    flags2 = struct.unpack_from('<I', dnam, FLAGS2)[0]
    wobble = WOBBLE.get(struct.unpack_from('<I', dnam, ANIM)[0], 0.0)
    return GunSpread(struct.unpack_from('<f', dnam, MIN_SPREAD)[0], wobble, dnam[PROJECTILES] > 1 or not wobble,
                     bool(dnam[FLAGS1] & HAS_SCOPE and not flags2 & SCOPE_FROM_MOD))


def aimed_sum(standing: bool, walking: bool, skill: float) -> float:
    """S aimed, at `skill`'s factor (1 at skill 0)."""
    return max(FLOOR, (STANDING * standing + WALKING * walking) * skill)
