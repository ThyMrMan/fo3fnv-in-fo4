# Skill books and magazines: Fallout 3 / New Vegas against ours

What reading a skill book does in the engine, how FNV's magazines work, and
what our build does. Perk entry points are in
[fallout_perk_entry_points.md](fallout_perk_entry_points.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`; the installed exe is encrypted, so FNV rests
on the decomp). Settings are written **plugin value (exe default)**.

## Skill books

Read handler 0x515040 (`staging/blk_00500000_od_rtti_variant_decl_variant.cpp:1580–1608`),
from the activate / equip switch, BOOK case (`actor.cpp:57981–57995`) ✔:

| Rule | Mark |
|---|---|
| Skill from BOOK Teaches (0xFF: none) | ✔ |
| **Points = fBookPerkBonus, FalloutNV.esm 3 (exe 1); FO3 has no such setting: its read handler hard-codes 1** (0x73cea0); then perk entry 11 (Comprehension: Add 1, the only such perk in either game) | ✔ |
| `ModActorValue` on the skill: permanent, the modifier not the base ◇ | ✔ call |
| **Refused in combat** ("You cannot read a book during combat!"); the book is kept | ✔ |
| Skipped at a base value of 200 or more ◇ (staging unit); books can push past 100 | ◇ |
| Used up only when read; "%s increased by %d"; misc stat Books Read (FO3 stat 0xf, beside Locks Picked 4 and Computers Hacked 5) | ✔ |
| No tie to level-up points or Educated | ◇ |

## Magazines (FNV)

Magazines are **ALCH**, all in the data ✔: each of the 14 `MagazineNV*`
records carries four Increase Skill effects gated by HasPerk Retention and
Comprehension: +10 for 60 s, +10 for 180 s (Retention), +20 for 60 s
(Comprehension), +20 for 180 s (both). Retention has no effects of its own.

## Ours

| Rule | Ours |
|---|---|
| Books | `spike/readables.py`: VMAD on `F3NV_SkillBook` with the skill, points and the entry-11 perks; 17 FNV, 16 FO3 books |
| **Points** | **the plugin's fBookPerkBonus, else 3.0** (`readables.py:61`) ✔: **FO3 books give 3 (4), FO3's 1 (2)**; FNV DLCs come out right only because the fallback equals FalloutNV.esm's value |
| Script | `F3NV_SkillBook.OnRead`: adds the points, removes one copy; **no combat refusal, no cap, no message** |
| Magazines | `consumable_effects.py`: Increase Skill → a FortifyStrength copy on the skill, HasPerk conditions kept: all four variants match ✔ |
| Books Read stat | not incremented ◇ (the challenge may never count our books) |

## Summary for the run session

1. **FO3 skill books give 3 points (FO3: 1).** Fallback in `readables.py:61`
   should be the exe default 1.0, read from the masters' GMST first (a DLC
   has none of its own).
2. Reading in combat works in ours; FNV refuses and keeps the book.
3. No "Speech increased by 3" message, no Books Read count.
4. Magazines need nothing. `fo4_spikes.md` (HasPerk read as without the perk)
   is stale; `fo4_pipeline.md` has the current rule.
5. Changes to `script_convert/static_scripts/` rebuild `--scripts-only` for
   every masterless plugin.
