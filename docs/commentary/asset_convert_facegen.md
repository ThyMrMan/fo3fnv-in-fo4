# asset_convert/character/facegen_tri.py - faces, skin tone and tints

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/character/facegen_egt.py`, `tes5_import/actors/npc_face_mapper.py`, `tests/test_import.py`

## Where the color actually lives
<a id="where-color-actually-lives"></a>

Oblivion authors skin color in the **RACE record**, in two parts:

1. **The body/face part `ICON` texture paths.** Emitted per gender under
   `NAM1`/`MNAM`/`FNAM`, positionally (`INDX` then `MODL`/`ICON`).
2. **The RACE record's own `FGTS` vector** — 50 float32 FaceGen
   Texture-Symmetric coefficients.

The split is exact and is the whole design:

| races | own texture? | race FGTS |
|---|---|---|
| GoldenSaint, Argonian, Khajiit, DarkElf, Orc, Dremora, DarkSeducer | yes | **all zeros** |
| HighElf, Redguard, Nord, Breton, Imperial, WoodElf | no — all share `Characters\Imperial\HeadHuman.dds` | **non-zero** |

A race either ships its own skin textures, or shares another race's and
**recolors them with FGTS**. That is why High Elves are gold and Redguards
brown despite pointing at the same tan human texture. There is no race without
authored color; earlier analysis that found "missing" colors was reading only
the textures.
