# The model compare window

**Code:** `fo4_import/app/compare/` (`library.py` the objects and their
versions, `trial.py` converts one, `bench.py` does so in the background, `measure.py` how far apart two look,
`split.py` the divided view, `window.py` the window, `report.py` the list of
all), drawn by `fo4_import/app/preview/`.

Shows a placed Fallout 3 or New Vegas object in any two of its versions (the
game's, a texture pack's, each replacer mod's), turned and lit together with a
divider between them, and keeps which one you pick. Nothing is built.

## Contents

- [Running it](#run)
- [Versions](#versions)
- [Trials](#trials)
- [Measures](#measures)
- [Picks](#picks)
- [The picks as a pack](#stage)
- [Limits](#limits)

## <a id="run"></a>Running it

```bash
py -3.14 -m fo4_import.app.compare --mods <folder of mods> --base <NVTUP>
py -3.14 -m fo4_import.app.compare --out <folder>                    # the same again
py -3.14 -m fo4_import.app.compare --report --only clutter --count 60 --png shots
```

`--mods` is a folder with one folder per unpacked mod; `--base` names the packs
every mod lies over, the winning one first. Both are remembered in `--out`.

| Do | With |
|---|---|
| Move the divider | The slider, or drag near the line |
| Turn, zoom | Drag elsewhere, wheel |
| Show one whole side, then the other | Space |
| Keep the left or the right version | 1, 2 |
| Next, previous object | Page Down, Page Up |

## <a id="versions"></a>Versions

An object is a placed model of the export. Its versions are:

1. **Original**, from the export alone.
2. **The base packs**, where they replace its mesh or a color or bump texture it
   names (a reflection map, which many objects share, doesn't count).
3. **Each mod** that does, its files over the bases. An installer's options each
   have a folder with their own `meshes` or `textures`; each is a version, with
   the mod's other folders searched after it.
4. **Each object a swap list names for it.** Base Object Swapper lists
   (`BaseObjectSwapper/*.ini`, their `[Forms]` sections) name other base
   objects; those are found in the plugins (`.esp`, `.esm`) anywhere in
   `--mods`.

## <a id="trials"></a>Trials

A version is converted by the build's own code (`statics.write_assets`, with the
mod's folders in `F3NV_OVERLAYS` as an [asset overlay](fo4_plugin_layout.md#asset-overlays)
has them) into `<out>/trials/<mod>`, without collision. One already there is
not made again: delete its folder after changing a mod or the converter.

## <a id="measures"></a>Measures

Both versions are pictured from four sides, about the first one's bounds.

- **Outline:** the area both cover over the area either covers.
- **Color:** the mean CIE Lab distance where both are, averaged over squares of
  12 pixels, so it is the color that counts and not the grain.
- **Triangles,** and **texture detail:** the texels a game unit gets on the
  middle of the surface. It is the size of the texture, not how sharp the
  picture in it is.

| Called | Outline at least | Color at most |
|---|---|---|
| hard to notice | 97% | 4 |
| small change | 94% | 9 |
| clear change | 88% | 18 |
| different look | | |

## <a id="picks"></a>Picks

`<out>/picks.json`: `{model: version name}`, written at each pick.

## <a id="stage"></a>The picks as a pack

```bash
py -3.14 -m fo4_import.app.compare --out <folder> --stage <new folder>
```

**Code:** `fo4_import/app/compare/stage.py`. It gathers every pick that is a mod's
into one folder of meshes and textures, and [the overlay](fo4_plugin_layout.md#asset-overlays)
converts that like any pack (`--mods <new folder>`). The base pack's own overlay
loads before it.

- **A mod's textures get names of their own:** the first four characters of the
  file name become a hash of the mod and the name, in the file and in the mesh.
  So a picked plate changes that plate and nothing else that shares its texture.
  Of the first 236 picks' 354 textures, 11 are also on objects picked from
  elsewhere, placed about 430 times.
- **What the mod leaves out comes from the base pack,** under its own name.
- A pick without a mesh of its own is left out and counted.

## <a id="limits"></a>Limits

- The light and shine are the preview's, not the game's, and it draws no
  reflections, so a metal made for them looks dull or black here.
- A mod's `.bsa` is not read.
- Glows and beams (effects that add light) are not drawn; glass is. A soft shadow
  under an object (toilets, bedrolls, barrel piles) shows as a white patch: its
  fade is in the vertex colors, which the preview leaves out for effects.
- The words don't know what an object is. Look before keeping: a cue ball swapped
  for a ping-pong ball, and a sink with a jet of water added, both measured as a
  small change or less.
- A swap object that only changes a model's textures in its record is left out.
- Chances, conditions and places in a swap list are not read.
