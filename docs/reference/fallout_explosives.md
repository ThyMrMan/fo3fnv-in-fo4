# Explosions, mines and grenades: Fallout 3 / New Vegas against Fallout 4

How explosion damage falls off with distance, how armor and line of sight
apply, when a mine triggers and how long it waits, and grenade fuses.
Explosion knockdown is in [fallout_injury.md](fallout_injury.md#knockdown);
NPC grenade throws in [fallout_ranged_combat.md](fallout_ranged_combat.md#weapons).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**; FO3 and FO4 share the mine and
explosion values below unless stated. `Fallout3.exe` 1.7.0.4 was read only
where a row says FO3.

## Explosion damage

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Falloff | **1 − (d ÷ R)²**, 0 past R; one radius (`ProcessHits` 0x9b00a0 → 0x647920) | **1 inside the inner radius**, then 1 − ((d − inner) ÷ (outer − inner))² (0xe27dba → 0x6cc460) | ✔ |
| Armor | One hit per actor in range: × (1 − DR, cap 90 %), − DT once, at least 20 % of the damage (`HitDamage` 0x9b5a30); non-actors take it raw | no DT; **DR as for hits**: the explosion hit data reaches the same resist step as gun hits (0xe376a0 → 0xe38a00, which calls `CalcResistedPercentage` 0x6cb2e0 at 0xe38c3d with the damage-resistance AV and perk entry 0x25) | ✔ formula; FNV ◇ that explosions use it; FO4 ✔ |
| Line of sight | A ray from the blast point (pulled back 24) to the actor; EXPL flag 0x10 Ignore LOS skips it; some actors also get 6 offset rays (0x9b1810) | the same test (0xe29e10, only when EXPL 0x10 is clear): one ray from the blast point + a direction × fExplosionLOSBufferDistance 24 to the target's bound center, hits nearer than fExplosionLOSBuffer 3 ignored; **no 6-ray fan** ✔ (◇ what the direction vector is) | ✔ |
| Source | EXPL flag 0x20 Push Explosion Source Ref Only; fExplosionSourceRefMult **3 (1)** ◇ use | the same settings | ◇ |
| FO3 | Falloff the same (0x5bde70). Damage (0x83ff20) = EXPL damage by condition × **the attacker's weapon skill term**, so grenades scale with skill; then damage perks, **DR only (no DT, no floor)**, critical, sneak ([damage](fallout_damage.md#fallout-3)). Ignore LOS and the LOS buffers the same (0x842600). Rads over a second falloff go to the player only | — | ✔; ◇ which EXPL field is the rad radius |
| FO3 knockdown | Skipped for a target already down. EXPL flag 0x4 always; flag 0x8 by 0x5beac0: the target must survive; down if the hit > fKnockdownBaseHealthThreshold **(75)** % of base Health, else if > fKnockdownCurrentHealthThreshold **50 (25)** % of current Health, chance min((0.3 × damage) ÷ (10 × Agility), fKnockdownChance 0.25) on `rand % 1000`. The push only past fExplosionForceKnockdownMinimum **(0.15)** falloff | | ✔ decompiled |

## Mines

| Rule | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Trigger | Within PROJ Alt. Trigger Proximity (× fMineExteriorRadiusMult **1.6 (1)** outdoors), any living actor the owner may fight; **the owner's allies never trigger it**; sneaking is not checked (0x9c39e0, `projectile.cpp:11916–11980`) | the same (0xe51597–0xe5173b) | ✔ |
| The player | Perk entry 4 rolled once (from 100); a miss means the player never triggers that mine | perk entry 3, the same once-only roll | ✔ |
| Delay | **fMinesDelayMin 0.2 (0.1) + PROJ timer × Explosives ÷ 100** for the player and creatures; NPCs the minimum; FO3 the same, and the same once-only perk roll (0x84c1d2–0x84c266) | 0.2 + PROJ timer for the player, **no Explosives term** | ✔ |
| Own mines | iProjectileMineShooterCanTrigger **1 (0)** lets an NPC set off its own; **the player never does** ([below](#own-mines)); a faction owner's (XOWN) members never do (0x9c3930) | the same test (0xe48440), the setting **0** | ✔ |
| Beeps | every 0.25 s until 2 s remain, then down to 0.1 s (fMinesBlinkSlow / Max / Fast) | the same (0xe50ba3) | ✔ |
| Lifetime | Mines never expire; grenades after fGrenadeAgeMax 90 s | fMineAgeMax 0 = never, unless the PROJ has a lifetime (0xe31ca3) | ✔ |
| Disarming | PROJ Can Be Disabled; **no Explosives check**; gives iMineDisarmExperience **5 (0)** XP and the Mines Disarmed stat when the countdown had started or the mine was hostile (0x9c43e0) ✔; that activating calls it ◇ | iMineDisarmExperience has **no reader**: no XP ✔; a disarm by the player (0xe471f0, player test 0xe4727e) sends a MineDisarmed event (0xd51b60) ✔, whose handler (0xc524d0) adds to the Mines Disarmed stat ◇ one reading; no countdown or hostility condition | ✔ |

Placed mines: FalloutNV.esm 174 (frag 131, Powder Ganger 33), 108 owned
(Powder Gangers 33, Fiends 29); Fallout3.esm 350, 225 owned (Raiders 75);
DLCs Dead Money 8, Honest Hearts 12, Lonesome Road 29, Old World Blues 74,
The Pitt 53, Point Lookout 5, Broken Steel 2 ✔.

<a id="own-mines"></a>**The player's own mine never hurts them, in any of the
three games.** The trigger test (FNV 0x9c3930, FO3 0x84bef0, FO4 0xe48440) asks
the setting first, then needs the shooter's reaction to the victim to be
neutral or enemy. For the player as both it is **ally**: their faction,
`PlayerFaction`, has an ally relation to itself in FalloutNV.esm, Fallout3.esm
and Fallout4.esm, it is the only relation among the player's 22 factions, and
no game treats an actor against itself apart (FNV 0x8b87a0, FO3 0x7dbf30, FO4
0xc8e510) ✔. The FNV wiki's explosives page says the same. The setting
matters for a shooter whose factions are not allied with themselves (343 of
FalloutNV.esm's 682 factions have no such row). `own_mine` (2026-12-13) read no
damage on our build, as it should.

<a id="disarm-xp"></a>**Disarm XP (`F3NV.dll` 15, not played;
`fo4_runtime/fo4_condition/mine_xp.cpp`).** FO3 (0x852db0) and FNV (0x9c43e0)
pay and count a disarm only when the mine's countdown runs (the timer is
FLT_MAX until then) or the trigger test above passes for the player, so a
player's own mine pays nothing. FO4's disarm (0xe471f0, one call at 0xe3241d)
counts every mine. The call is redirected: for a mine whose projectile a
converted plugin holds, the player's disarm pays `iMineDisarmExperience`
(through the engine's reward, 0xca71b0, as `RewardPlayerXP` does) and is
counted by the source's rule; vanilla's mines keep FO4's.

<a id="disarm-all"></a>**`DisableAllMines` (`F3NV.dll`, 2027-01-01, not
played; [#1016](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1016)).** FO3
(0x5384d0) goes through every live projectile and silently disarms each mine
that isn't disarmed yet. Fallout 3 calls it when the player opens the
purifier's side door during Scientific Pursuits and as Dad's last scene
begins, so a mine laid in the rotunda can't spoil it. FO4 has the same disarm
(0xe471f0), which refuses a projectile without `Can Be Disabled` (flag 0x20)
by itself; `F3NV_Extender.DisarmMines` calls it for each, with no one named, so
nothing is counted or paid.

<a id="vats-objects"></a>**Objects as V.A.T.S. targets are missing in FO4.** FO3
(0x97ced0) sweeps the area for references whose destruction data is V.A.T.S.
Targetable (DEST flags bit 0, flipped per reference by `SetVatsTarget`; the
test 0x75e390) and adds them to its target list: 23 bases in FalloutNV.esm and
25 in Fallout3.esm carry the flag (cars, trucks, generators, electric boxes,
fire extinguishers, dynamite), and seven scripts in FNV and six in FO3 turn it
on once the player has activated the trap (tripwire, grenade bunch, mailbox,
baby carriage, rigged terminal, laser tripwire). FO4 keeps the flag, the
console command (0x5d6c40) and the test (0x509d90), but **nothing calls the
test**, so writing the flag or restoring the command would change nothing ✔.
It needs FO4's target list extended, for all these objects at once.

## Traps

All script; the only engine part is the trap's Havok trigger volume
([fo4_pipeline.md#trap-triggers](../fork/fo4_pipeline.md#trap-triggers)) ✔.
FO3 and FNV share the scripts: skill gates from the `NQlvl` quest (plate 22,
tripwire 37, bear 23, mine 28, bouquet 30, shotgun 45 …; Repair for
mechanisms, Explosives for explosives, Science for sensors), XP 2–20 by lock
band, Light Step avoids triggering. FO4's `TrapBase` scripts have no skill
check: anyone disarms and gets `TrapDisarmedReward` and XP ✔.

## Grenades

Fuse = PROJ Alt. Trigger Timer (frag and plasma 2.5 s); no cooking found
◇. A live grenade put in someone's inventory blows after 2 s ✔. Thrown
weapons (not grenades) fly × (1 + (STR − requirement) × 0.05) for the player
✔ (`projectile.cpp:5796–5812`).

## What we convert

| Rule | Ours |
|---|---|
| Explosion damage, force, radius | `projectile_copies.blast`: FNV's into a copy of the FO4 stand-in; **the stand-in's inner radius is scaled with the outer** |
| EXPL flags | **Not copied**: the stand-in's win. FNV's 154 EXPL: Ignore LOS on 20, Knock Down Always on 14, By Formula on 48, Push Source Only on 2 |
| IS radius | Not carried |
| EXPL radiation, placed object | A hazard with a lifetime; the object itself ([remains](../fork/fo4_pipeline.md#explosion-remains)) |
| Fuses | `projectile_copies.thrown` copies FNV's proximity and timer when the stand-in has Alt. Trigger; C-4 waits for the detonator ([C-4](../fork/fo4_thrown_weapons.md#timers)) |
| Placed mines | `spike/mines.py` `Mines.projectile` → the written weapon's projectile, our copy with **FNV's fuse** (frag 3.0 s, FO4's own 1.5) ✔ code |
| Mine owners | `placement.owned` keeps XOWN; **factions that own only mines lack Can Be Owner**: `factions.owners` scans REFR and CELL, not PGRE (FNV 2 factions / 7 mines, FO3 5 / 69). Harmless: FO4's owner test checks membership and rank, never Can Be Owner (0x562c90); the flag only adds a player-standing rule (0xd74840) ✔ |
| Trap scripts | converted by the script stage (skill checks, Light Step, rewards, `DamageObject`); **`setVatsTarget 1` dropped** in 5 scripts (tripwire, grenade bunch, mailbox, two quest traps) |

## Summary for the run session

1. **Explosions hit harder near the center than in FNV.** `blast` keeps a
   scaled inner radius, and FO4 deals full damage inside it; FNV's falloff
   starts at the center. Lever: inner = 0 (the inner radius may also size
   light and impact effects ◇).
2. **EXPL flags are the stand-in's**: 48 FNV explosions knock down by
   formula and 14 always, 20 ignore line of sight; ours follow whatever the
   FO4 stand-in carries. Lever: copy FNV's knockdown, LOS and source bits
   (the same bit values in both).
3. **Mine delay ignores Explosives** in FO4; FNV's delay grows with the
   victim's ◇ Explosives skill. Not fixable by data.
4. Mine triggering (allies and the player's own safe, once-only perk roll)
   matches.
5. Mine owner factions lack Can Be Owner (`factions.owners` skips PGRE),
   but FO4's owner test never reads the flag (read in the exe): members
   still own their mines. Nothing to fix.
6. Disarming a mine gives no XP in FO4 (FNV 5): `F3NV.dll` pays it
   ([disarm XP](#disarm-xp)).
7. Trapped tripwires, bouquets and mailboxes are no longer V.A.T.S. targets
   (`setVatsTarget` dropped).
