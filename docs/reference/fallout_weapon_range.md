# Weapon range and projectile flight: Fallout 3 / New Vegas against Fallout 4

Whether damage falls off with distance, what a projectile's speed, gravity
and range do, and what we write. Spread and firing are in
[fallout_ranged_combat.md](fallout_ranged_combat.md), damage in
[fallout_damage.md](fallout_damage.md).

**Marks.** ✔ read in code or data. ◇ inferred. ▫ wiki only.
`FalloutNV.exe` 1.4.0.525 (`references/fnv_decomp/src/`), `Fallout4.exe`
1.11.240. Settings are written **plugin value (exe default)**. `Fallout3.exe`
1.7.0.4 has the same V.A.T.S. range rules (0x5bf650: thrown 0 % past Max ×
2, grenade odds falling from 128 to Max × 2, Range Fixed 0 % past Max) ✔;
the absence of damage falloff was not traced in FO3 ◇.

## Range

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| WEAP Min / Max Range | **AI only** (how near or far to stand) ▫; no damage code reads range, no falloff setting exists ✔ | **damage falloff**: full to Min, falling to the Out-of-Range mult at Max, that mult beyond: with m from perk entry 0x8d on both ranges, d ≤ Min × m → 1, d ≥ Max × m → the Out-of-Range mult, between them a straight line (0x6cd5b0; WEAP instance +0xD0 / +0xD4 / +0xE0, base form fallbacks) ✔; called from hit-data setup (0xe36e0b, no player test, so every attacker) and projectile code (0xe46b75), the result multiplying weapon damage ✔ (◇ which two refs the distance spans) |
| V.A.T.S. | thrown weapons 0 % past Max × 2; grenades fall linearly from 128 to Max × 2; a gun flagged **Range Fixed** (Flags2 0x20) 0 % past Max (`GetHitChance` 0x646f70) ✔ | — |
| Vanilla values | FalloutNV.esm projectile guns: Max 1024 (33), 2000 (33), 768 (22); 15 Range Fixed, nearly all flamers ✔ | base guns **256 / 256, mult 0.5** (combat and double-barrel shotguns 0.1, Flamer 0.7, Fat Man 1500 / 2500) ✔; real ranges come from mods (305 OMODs scale Min, 304 Max) ✔ |

## Projectiles

| Rule | FNV / FO3 | FO4 |
|---|---|---|
| PROJ | gravity, speed, range (60 of 80 gun projectiles 10000); 23 Hitscan, which ray-traces at once but delays damage by distance ÷ speed ▫ | Beam for bullets and lasers (no vanilla Hitscan), Missile and Lobber 15000 range ✔ |
| Penetration, ricochet | none ✔ | ricochet (fRicochetMaxChanceMult 0.25, perk entry 0x2C, 0xe44bb2) ✔; V.A.T.S. penetration perk entries |

## Ours

| Value | Ours |
|---|---|
| Player guns' range | the template's ranges and **its Out-of-Range mult**, through copies of its default mods (`equipment.py`), FNV's entry mods replacing parts ✔ code; the effective range per gun not measured ◇ |
| Creature guns' range | **FNV's AI Min / Max** (`equipment.Equipment._gun`, read by `_fnv_fields`) with the template's mult ✔: e.g. damage falls past 1024 for a securitron SMG |
| Range Fixed | not carried (template flags kept but Automatic) |
| PROJ | `projectile_copies.flight`: FNV's range always; speed and gravity only on Missile / Lobber / Arrow stand-ins ✔. 21 FNV hitscan projectiles on Beams (no damage delay ◇); 15 travelling FNV shots (laser and pulse beams, incinerators, Tesla) on Beam or Flame stand-ins lose speed and gravity |

## Summary for the run session

1. **Guns now lose damage with distance; FNV's never did.** Every gun keeps
   an FO4 Out-of-Range mult (0.5, shotguns 0.1). Creature guns fall off past
   FNV's AI range (often 768–2000). Lever: write the Out-of-Range mult 1.0
   (DNAM +32) on every converted gun, so range only steers the AI.
2. FNV's Range Fixed (flamers: no V.A.T.S. shot past Max) is not carried.
3. Incinerator and other travelling shots on beam stand-ins fly at the
   stand-in's speed, without FNV's gravity.
4. FO4's ricochet and V.A.T.S. penetration perks act on converted guns; FNV
   had neither.
5. Unchecked: whether FO4's combat AI reads weapon range
   (fCombat\*OptimalRange settings exist), against
   `fo4_own_rig.md`'s "not an AI range".
