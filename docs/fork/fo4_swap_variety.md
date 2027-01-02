# The variety add-on

**Code:** `fo4_import/swap_variety.py`.

Some New Vegas mods don't replace an object, they give each placed one a look at
random: a milk crate with one of 300 labels, a bedroll in one of 12 colors. They
do it with Base Object Swapper, which has a Fallout 4 version
([mod 67528](https://www.nexusmods.com/fallout4/mods/67528)). This makes such
mods into an optional add-on for a built game.

## Contents

- [Running it](#run)
- [What it makes](#makes)
- [The two swap lists](#lists)
- [What a player needs](#needs)
- [Limits](#limits)
- [The first one made](#first)

## <a id="run"></a>Running it

```bash
py -3.14 -m fo4_import.swap_variety --out <folder> --name F3NVVariety \
    --export export/FalloutNV.esm --built <built FalloutNV.esm> \
    --mods <swapper mod> <the mod whose plugin holds its objects> \
    --only MilkCrate01 "NVBedroll?" --without "P6*NukaCola*"
```

`--only` and `--without` take patterns of the names in the mods' lists. No build
of the game is needed, and none of its files change.

## <a id="makes"></a>What it makes

- **A light plugin.** Each look is a copy of the built record it stands in for,
  with the mod's model and its bounds. So a bedroll keeps its sleeping places,
  a crate can still be knocked about. Ids are kept in the add-on's
  [ledger](fo4_pipeline.md#formid-ledger), keyed by type and the mod's EditorID.
- **Archives** with the looks' meshes, collision included, materials and
  textures. A texture or material the built game ships at the same path is left
  out, so a texture pack made for the game still wins.
- **`<name>_SWAP.ini`.**

A look that is one of the game's own records (the barrel lists mix them in) is
named by its own id, not copied.

## <a id="lists"></a>The two swap lists

| | New Vegas | Fallout 4 |
|---|---|---|
| Where | `BaseObjectSwapper/*.ini` | `*_SWAP.ini` in `Data` |
| An object's name | EditorID or FormID | `0x1234~Plugin.esm`, or EditorID |
| Keeping its own look | The object is in its own list | A chance: `chanceS(91)` for 10 looks |

An object named in its own list is a chance to stay as it is. The Fallout 4
library logs `BASE formID == SWAP formID` as a failure, so the add-on writes a
chance instead. `chanceS` is fixed per placed object: it looks the same each time
the game loads.

## <a id="needs"></a>What a player needs

Base Object Swapper 2.2.1, F4SE and the Address Library. Its library declares
every game version from 1.11.137 on. Without the swapper the add-on does nothing.

Leave Baka Framework out, though the swapper's page asks for it: with Baka
Framework 5.0.0 our game didn't start, and without it the swapper read our list
(6 form swaps, no conflicts) and swapped. The list names objects by form id, so
nothing in it needs EditorIDs.

Its page advises against swapping statics, because Fallout 4 bakes them into
combined meshes. A converted world has none, so that does not apply.

## <a id="limits"></a>Limits

- **Seen on the laptop** (New Vegas, 1.11.240): barrels in two places and a
  bedroll had new looks, the same ones after a restart. Frame rates stayed
  within 0.6 fps of those without the add-on. Milk crates weren't in a picture
  yet, nor were the DLC or Fallout 3.
- Distant objects (LOD) keep the normal look.
- An object that only changes a model's textures in its record is left out, as
  are places and conditions in a list (`[Forms|cell]` lines are read as plain
  ones, so name what you want with `--only`).
- A look of something that can be picked up is an item of its own, so two
  looks don't stack. None of the three objects below is one.

## <a id="first"></a>The first one made

Milk crates, bedrolls and the three steel barrels, for New Vegas: 323 looks (298,
20 and 5), 93 MB, made in 23 seconds. Every look has collision, and no mesh,
material or texture is missing. It reaches 1,101 placed objects:

| | New Vegas | Honest Hearts | Lonesome Road | Dead Money | Old World Blues |
|---|---|---|---|---|---|
| Milk crates | 447 | 83 | 29 | 62 | 33 |
| Steel barrels | 215 | 4 | 0 | 0 | 43 |
| Bedrolls | 150 | 24 | 4 | 0 | 7 |

The DLC need no add-on of their own: they place New Vegas's objects. Fallout 3's
milk crate takes the same 298 looks (`--export` and `--built` of Fallout3.esm).

A bedroll's flat white sheet in the preview is its shadow: the preview does not
read a mesh's point colors, which are black there, as in FNV's own mesh.
