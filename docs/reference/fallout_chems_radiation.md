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
| Usage monitor | per chem (UMON effect, FNV MGEF 0x14F, which the export leaves unnamed): Jet 30 a dose for 108,000 s, so doses 1–2 safe, dose 3 20 %, dose 4 50 %. FalloutNV.esm: 15 chems carry one, every one with a withdrawal | chance = ALCH ENIT addiction chance (0 skips the roll, as in FNV), or, when the chem carries the usage-monitor effect (Fallout4.esm's `UMON`, 0x14B, made in code at 0x268200 if missing; vanilla only on Nuka-Cola Quantum), (the active magnitudes of **that chem's** monitor effect item − fAddictionUsageMonitorThreshold **70** in Fallout4.esm too) × 0.01 (0xb8be00); then perk entry 0xb; then rand % 100 < chance × 100; addicting dispels those monitors ✔ | ✔ |
| `AddictionOdds<chem>` | — | **added through entry 0xb**: Fallout4.esm's `AddictionManager` (on the player record) holds one Add Actor Value Mult × 0.01 entry per `AddictionKeyword<chem>` on the item (tab 1), and one for `ObjectTypeAlcohol` unless Party Boy/Girl; each addiction actor value starts at −70 and the chem's odds effect raises it (Jet's by 25) | ✔ |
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
| Effect of rads | **Sickness stages** (RADS records): 200 END −1; 400 END −2, AGI −1; 600 END −3, AGI −2, STR −1; 800 END −3, STR −2, AGI −2; 1000 death; FO3's RADS and spells carry the same stages ✔. FNV also a `Regen` effect of 2–8 under `HasPerk RadChild` (Rad Child's health regeneration; Value Modifier on Health, no Recover flag) ✔; FO3 has none ✔ | **max Health × (1000 − rads') ÷ 1000** (0x6c9fd0: fRadiationHealthMin 0, fRadiationHealthCurve 1, fLethalRads 1000), where rads' is rads after perk entry 106 (Mod Rads for Rad Health Max), which Fallout4.esm's `ImmuneToRadiation` Sets to 0 | ✔ |
| Rad Resistance | (END − 1) × 2 (`blk_00640000_od.cpp:3576`; FO3 the same settings, 0x57dbe8) | **not derived**: RadResistExposure and RadResistIngestion are registered with no derivation function (0x6fa021, 0x6fa063), so no Endurance term, only base plus effects ✔ | ✔ |
| How resistance cuts rads | percent: rads × (1 − resist ÷ 100), resist held to 0–**fPlayerMaxResistance 85** for the player, 0–100 for others (FO3 0x7fe4a0, five callers; no plugin sets the cap) ✔ FO3, ◇ FNV | **a curve**, not a percent (0x6cb2e0, its result multiplies the effect's magnitude at 0xcdec7f): with resist > 0, × clamp(((fRadsDamageFactor **0.15 (1)** × rads + fRadsDamageBase 0) ÷ (fRadsArmorFactor 1 × resist + fRadsArmorBase 0)) ^ fRadsArmorDmgReductionExp **0.365 (0.5)**, fRadsMinDamageReduction 0.01, fRadsMaxDamageReduction **0.99 (0.85)**); with none, × 1. So resist 8 lets 30 % of 2 rads through and 54 % of 10 | ✔ FO4 |
| Who sickens | the player only: `OnActorValueStageChange` (0x8c5350) returns for anyone else, casts the new stage's spell and removes the old one | everyone FO4's cut reaches | ✔ |
| Death | the top stage (1000, `Radiation1000`: Damage Health 10000) | max Health reaches 0 at fLethalRads 1000; nothing else reads fLethalRads to kill (its other readers, 0xb09193, 0xb092a2 and 0x10519f5, are HUD and status flags) | ✔ |
| Sources | water × 0.1 wading or swimming (`actor.cpp:134382`); food on perk entry 44. FO3 explosions give rads over a second falloff, **to the player only** (0x841cd5) | | ✔; ◇ FO3's EXPL field |
| Rad-X, RadAway | +25 resist for 240 s; −50 at once (Hardcore 5 / s for 10 s) | | ✔ data |

## What we convert

| Rule | Ours |
|---|---|
| Addiction | `spike/addiction.py`: FO4's addiction spell for alcohol, Psycho, Jet, Mentats, Buffout, Med-X; others an addiction spell of their own **built on Jet's**. See [addiction](#addiction-ours) |
| Chem effects | `consumable_effects.EFFECTS`: Stimpak → `RestoreHealthGeneric` (no limb restore, as FNV); RadAway → `RestoreRadsChem`; Rad-X → `FortifyResistRadsRadX`; Restore All Limbs → the six `RestoreCondition*`; the usage monitor → `UMON` |
| Perks | entries 23 → 11 (FO4's addiction entry, right), 12 → 6, 25 → 13, 44 → a stat ability (`perks.ENTRY_POINTS`) |
| Radiation sources | XRAD → FO4 hazards at FNV's rate and radius (`spike/radiation.py`) |
| Sickness stages | the combat rules perk; see [sickness](#sickness-ours). The RADS records themselves still route to the engine (`record_routes.py`) |

<a id="sickness-ours"></a>**Radiation sickness (built 2026-12-09, not
played; `spike/radiation_sickness.py`, `spike/derived_stats.py`).** The
combat rules perk (every actor) carries entry 106 Set 0 under `GetValue
Rads < ` the top RADS threshold (1000 in both games) **or** `GetIsID Player`
0, so FO4 cuts no max Health below it and kills the player at it, as the top
stage does, and no one else: before, an NPC in irradiated water would have
died after some minutes. The ability
`FNV_RadiationSickness` it lends holds each lower stage's spell effects
(`Perks.constant_effect`, as perk abilities and withdrawals convert) to
`Rads` from its threshold to under the next, and to `GetIsID Player`. The
derived stats ability adds RadResistExposure (END − 1) × 2 beside poison's
(END − 1) × 5. FO4's curve (above) is set to FNV's percent by its own seven
settings, which nothing else reads (`combat_feel.RAD_PERCENT`, not played):
damage factor 0, damage base 100, armor factor −1, armor base 100, exponent
−1, most 1, least 1 − fPlayerMaxResistance ÷ 100 = 0.15, so a dose is
multiplied by (100 − resist) ÷ 100 whatever its size. The cap is one value for
all, so an NPC past 85 is held to 85 where FNV allows 100, and the
Commonwealth's rad gear follows the same rule. Whether FO4's HUD still draws its red rads span is not checked. Checks: `zz_mechanics/16_radiation`,
`zz_nv_mechanics/05_radiation`.

<a id="perk-list-race"></a>**The range is tested before the spell's own
conditions (D90, 2026-12-13, no plugin built yet).** The HUD's health meter (0x9fcfc0)
tests the conditions of every active effect on the player not flagged Hide in
UI (0x1087f90) each time it updates, on a job thread and also while a save
loads. `HasPerk` (0x5a3d40) walks the player's perk list under its lock
(actor +0x420, lock +0x434, 0xc91f90). Two engine functions change that list
without the lock ✔: `Actor::Revert` (0xc8cc70) frees it (0xc8d410) before it
clears the pointer, and `Actor::LoadGame` (0xc8abd0) publishes a new one, then
fills it (0x986b40): the array's count is set first, over memory that is not
cleared (0x1659bf0), so `HasPerk` can read a slot not written yet. That is how
one load crashed (+0x625779, 2026-12-13): a bad perk entry, not the first in
the list. Which of the two functions was running is inferred, not traced.

FO4 stops at the first failed condition (0x768e20), so with `Rads` first the
perk list is read only within a stage's range. Before, Broken Steel's
Radiation200 asked for Rad Tolerance first, at any rads. Vanilla has the same
window: 88 shown ability effects in Fallout4.esm test `HasPerk`, and 198 on
its consumables; ours have 28 (Fallout3.esm), 1 (BrokenSteel), 7
(FalloutNV.esm), 2 (OldWorldBlues) and 3 (LonesomeRoad) on abilities, most of
them of perks with ranks. New Vegas's four sickness effects that test a perk
are hidden, so its HUD never read them.

**The window itself** is closed in the engine
(`tes_runtime/fo4_condition/perk_list.cpp`, F3NV.dll 14; compiled
2026-12-13, not played): the calls at 0xc8d410 and 0xc8b4e4 are redirected.
The player's list pointer is emptied under its write lock (0x1659480,
0x16596e0) before the list is freed or filled, and the filled list is stored
again under the lock, so a reader meanwhile finds no perks. This covers every
effect, vanilla's too; other actors' lists keep the game's calls. The log
line is `perk list hidden during a load: hooked`.

<a id="addiction-ours"></a>**Addiction (built 2026-12-09; whether it
works in play is [not known](#addiction-check)).**
FNV's usage monitor maps to Fallout4.esm's `UMON` at FNV's magnitude and
duration, so FO4's roll is FNV's: (Σ − 70) ÷ 100 per chem, though its Σ
is not. The chems carry
no `AddictionOdds*` effect and no `AddictionKeyword*`, and alcohol no
`ObjectTypeAlcohol`: `AddictionManager` would add the addiction actor
value (−70 plus odds) ÷ 100 to the chance, which FNV has no term for. An
own addiction is now its withdrawal spell alone (its actor value, odds
effect and keyword are no longer written). Blast radius on FalloutNV.esm:
15 chems with a monitor, 34 with a withdrawal (28 on FO4's spells, 6 own),
15 alcohol items without the keyword; Fallout3.esm: 8 monitors, 16
withdrawals. Checks: `zz_mechanics/17_addiction`,
`zz_nv_mechanics/06_addiction`.

<a id="monitor-no-sum"></a>**FO4 never sums the doses** ✔. A dose of a chem
whose monitor is already active starts no second effect in either game: the
running one has its elapsed time set to 0 and its magnitude rewritten. FO3
(0x99f5f0) and FNV (0x823210) write old + new. FO4 (0xb8c940) works out the
new dose's magnitude from a constant 0 and discards it: the call at 0xb8cb27
reads the running effect's magnitude and 0xb8cb2c stores it back. So Σ is always one dose, and a chem whose monitor is at or under
70 never addicts: all 24 built ones (largest 30). Vanilla hides it, since
only Nuka-Cola Quantum carries `UMON`.

**The fix** (`tes_runtime/fo4_condition/addiction.cpp`, F3NV.dll 13;
loaded and hooked 2026-12-13, its effect [not known](#addiction-check)): the call at 0xb8cb27 goes through a stub that also
passes the new dose (the add's data, rsi), and a chem from a converted plugin
gets old + new. Vanilla chems keep FO4's rule. The log line is `chem doses
add up: hooked`.

<a id="addiction-check"></a>**`HasSpell` cannot see an addiction** ✔. It
walks the spells an actor was given, its base's and its race's
(0x140ce1960). The roll (0x140b8be00) casts the withdrawal spell, and the
game finds an addiction among the active effects (0x140b8c370). Both
addiction cases asked `HasSpell` for AbAddictionJet (04BAE1), so their
six-Jet check always failed and their two-Jet check always passed: the runs up
to 2026-12-13 say nothing about addiction. They now ask `HasMagicEffect` for
`abAddictionCount` (1EB997), which that spell carries with no condition, as it
does `CA_AddictionEffect` (02A74C): 0 after two Jets, 1 after six. Not run yet.

## Summary for the run session

1. **Radiation sickness**: built ([sickness](#sickness-ours)); FO4's
   resistance curve stays.
2. **Addiction odds**: built ([addiction](#addiction-ours)).
3. **No Pip-Boy limb healing**: FNV spends a stimpak on a chosen limb;
   ours has no counterpart (the stimpak heals no limbs, as FNV's).
4. **Medicine scaling** on stimpaks: built under D36
   ([fallout_healing.md](fallout_healing.md)).
