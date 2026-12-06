# Chems, addiction, healing and radiation: Fallout 3 / New Vegas against Fallout 4

How a chem's addiction chance builds with repeated doses, when withdrawal
shows, what stimpaks and food heal outside Hardcore, and what radiation does.
Hardcore needs and Hardcore stimpaks are in
[fo4_hardcore.md](../fork/fo4_hardcore.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Settings are
written **plugin value (exe default)**. FO3 shares FNV's records' shape and
settings. `Fallout3.exe` 1.7.0.4 was read only where a row says FO3.

## Addiction

**The same algorithm in both engines** ✔ (FNV `ApplyAddiction` 0x824e70,
`magictarget.cpp:1896`; FO4 0xb8bf80–0xb8c04e): sum the magnitudes of the
chem's usage-monitor effects still active on the actor; chance = (sum −
fAddictionUsageMonitorThreshold **70 (25)**, both plugins) ÷ 100; perk
entry FNV 23 / FO4 0xb (Chem Resistant × 0.5); roll d100. FO3 is the same
(0x9a02d0, decompiled: threshold, entry 23, `rand % 100`) ✔, and **an
item with no usage-monitor effect rolls its own ALCH addiction chance**
instead ✔.

| | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Usage monitor | per chem (UMON effect): Jet 30 a dose for 108,000 s, so doses 1–2 safe, dose 3 20 %, dose 4 50 % | chance = ALCH ENIT addiction chance, or, when the chem carries the hard-coded usage-monitor effect (MGEF 0x14B, made in code at 0x268200 if missing), (its active magnitudes − fAddictionUsageMonitorThreshold) × 0.01; then perk entry 0xb; then rand % 100 < chance × 100 (Address Library ID 2226412) ✔. **`AddictionOdds<chem>` is not summed**: it reaches the roll only through entry 0xb ◇ (the AddictionManager perk not read) | ✔ / ◇ |
| Withdrawal | The addiction spell is cast at once, its effects held while a matching chem is active, so penalties appear when it wears off ◇ (`activeeffect.cpp:469`) | chem addiction spell | ✔ cast; ◇ timing |
| Chemist | entry 25 × 2: positive chem durations doubled | — | ✔ |

## Healing outside Hardcore

| | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Stimpak | **30 Health at once** (36 with Fast Metabolism); no limb effect | 6 / s for 5 s **plus every limb restored** | ✔ |
| Scaling | Medicine items × 1 + 2 × Medicine ÷ 100, then perk entry 12; food by Survival ([fallout_healing.md](fallout_healing.md#healing-items)) | perk entry 6 | ✔ |
| Limbs | **The Pip-Boy limb page spends one stimpak on a chosen limb** (`surgerymenu.cpp:3589`); Doctor's Bag all | the stimpak | ✔ |

## Radiation

| | FNV / FO3 | FO4 | Mark |
|---|---|---|---|
| Effect of rads | **Sickness stages** (RADS records): 200 END −1; 400 END −2, AGI −1; 600 END −3, AGI −2, STR −1; 800 END −3, STR −2, AGI −2; 1000 death; FO3's RADS and spells carry the same stages ✔. FNV also a Health "Regen" 2–8 per stage ◇ meaning; FO3 has none ✔ | **max Health × (1000 − rads) ÷ 1000** (fLethalRads 1000, curve 1; 0x6c9fd0) | ✔ |
| Rad Resistance | (END − 1) × 2 (`blk_00640000_od.cpp:3576`; FO3 the same settings, 0x57dbe8) | **not derived**: RadResistExposure and RadResistIngestion are registered with no derivation function (0x6fa021, 0x6fa063), so no Endurance term, only base plus effects ✔ | ✔ |
| Sources | water × 0.1 wading or swimming (`actor.cpp:134382`); food on perk entry 44. FO3 explosions give rads over a second falloff, **to the player only** (0x841cd5) | | ✔; ◇ FO3's EXPL field |
| Rad-X, RadAway | +25 resist for 240 s; −50 at once (Hardcore 5 / s for 10 s) | | ✔ data |

## What we convert

| Rule | Ours |
|---|---|
| Addiction | `spike/addiction.py`: FO4's addiction for alcohol, Psycho, Jet, Mentats, Buffout, Med-X; others get their own actor value, odds effect and spell **built on Jet's**; FNV's UMON dropped (`consumable_effects.UNNAMED`) |
| Chem effects | `consumable_effects.EFFECTS`: Stimpak → `RestoreHealthGeneric` (no limb restore, as FNV); RadAway → `RestoreRadsChem`; Rad-X → `FortifyResistRadsRadX`; Restore All Limbs → the six `RestoreCondition*` |
| Perks | entries 23 → 11 (FO4's addiction entry, right), 12 → 6, 25 → 13, 44 → a stat ability (`perks.ENTRY_POINTS`) |
| Radiation sources | XRAD → FO4 hazards at FNV's rate and radius (`spike/radiation.py`) |
| Sickness stages | **Dropped**: RADS routes to the engine (`record_routes.py:40`) |

## Summary for the run session

1. **Radiation sickness has no SPECIAL losses.** RADS is dropped, so 200–800
   rads cost no Endurance, Agility or Strength; FO4 instead cuts max Health
   by 0.1 % per rad (60 % left at 400 rads, where FNV costs END −2 and
   AGI −1). Death at 1000 matches. Lever: abilities by rads, from the RADS
   stages.
2. **Addiction odds ramp differently**: FNV sums each chem's own monitor
   (Jet 30 a dose for 30 h, safe for two doses); ours uses FO4's +25 odds,
   and every converted own addiction ramps like Jet.
3. **No Pip-Boy limb healing**: FNV spends a stimpak on a chosen limb;
   ours has no counterpart (the stimpak heals no limbs, as FNV's).
4. **No Medicine scaling** on stimpaks: up to × 3 in FNV
   ([fallout_healing.md](fallout_healing.md)).
