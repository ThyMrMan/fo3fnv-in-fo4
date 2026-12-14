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
| **Refused in combat** ("You cannot read a book during combat!"), in FO3 too (0x73cea0); the book is kept | ✔ |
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
| Points | fBookPerkBonus through the masters, else 1 (`export_index.setting`): FNV 3, FO3 1 ✔ |
| Script | `F3NV_SkillBook.OnRead`: refuses in combat and keeps the book; else adds the points, counts, shows "Speech increased by 3" under the source's skill name, closes the page and removes one copy (in code 2026-12-14, not built or played). No cap at a base of 200 |
| Magazines | `consumable_effects.py`: Increase Skill → a FortifyStrength copy on the skill, HasPerk conditions kept: all four variants match ✔ |
| Books Read stat | FO4's `Skill Books Read`, the one our [challenges](../fork/fo4_pipeline.md#challenges) count. The engine raises it (0xc516a0) only for a book with its magazine keyword, and shows it in the Pip-Boy as Magazines Found ✔ |
| Page | Neither game shows one; FO4 opens its BookMenu. The script closes it with the message its own Cancel sends (0x1033ab0). A book refused where it lies keeps its page, so Take still works |

## What still differs

1. A skill book activated in the world is read there; FO3/FNV only take it,
   and read it from the Pip-Boy.
2. The message shows on the HUD, so after a read from the Pip-Boy it waits
   until that closes ◇.
