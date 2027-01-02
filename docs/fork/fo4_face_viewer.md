# The face viewer

**Code:** `fo4_import/app/face/` (`trial.py` makes a face, `figure.py` builds
FNV's own, `session.py` what is drawn, `measure.py` the numbers, `window.py`
the viewer, `report.py` the list and pictures), drawn by
`fo4_import/app/preview/`.

Shows any converted person's face beside FNV's own, and beside the same head
in FNV's shape, without a build or the game (#113).

## Contents

- [Running it](#run)
- [When to use it](#when)
- [What it makes](#trial)
- [The faces shown](#sides)
- [What it measures](#measures)
- [First results](#results)
- [Limits](#limits)

## <a id="run"></a>Running it

```
py -3.14 -m fo4_import.app.face
py -3.14 -m fo4_import.app.face Benny --export export/FalloutNV.esm
py -3.14 -m fo4_import.app.face Benny DocMitchell --report --png shots --tsv faces.tsv
py -3.14 -m fo4_import.app.face --report --count 20 --export export/Fallout3.esm
```

It needs the source game's export, an installed Fallout 4, and nothing built.
The first run on a machine measures Fallout 4's face bases (about two
minutes, kept in `output/fo4_cache/`).

- **The window** lists the people of `--export`. Picking one converts it in a
  second process (5 to 20 seconds) and keeps it; the next time it opens from
  disk, and **Reconvert** makes it again after a code change.
- Dragging turns every head together. **Front** looks straight on, the light
  slider swings the light to the side, and **Hair** and **Colors** turn those
  off. Gray heads lit from the side show shape best.
- `--report` prints a row per person and with `--png` writes a sheet each:
  the heads across; front and three-quarter view in color, then both in gray
  with the light from the side.
- `--kept` reports on the faces already converted, without converting again.
- `--dirs` names built mods to read other textures from.

Kept faces go in `temp/face_view/<export>/<EditorID>/`.

## <a id="when"></a>When to use it

First, for anything about a person's looks: shape, skin, eyes, hair, beard or
brows. Look before and after a change to `fo4_import/face/`, on the same
people, in both games and a DLC. For a body, clothes or a pose, use the
other viewers.

## <a id="trial"></a>What it makes

`trial.py` calls the build's own code, so a face here is the one a build
makes: `Npcs` picks the head parts, colors and sliders onto a plugin of one
person, and the faces stage (`facegeom`, `facegen_skin`, `facegen_own`)
writes the head and its textures. The skin step then runs once per look,
each into a folder of its own (`reshaped/` for Reshaped). The head is built
once more with no sliders: the *unshaped* head, which the measures start from.

## <a id="sides"></a>The faces shown

| Name | What it is |
|---|---|
| FNV's | FNV's race head with the person's own FaceGen shape and color, its eyes, mouth, hair, brows and beard, placed on Fallout 4's head by the alignment the fit uses |
| Today | What a build ships |
| Reshaped | What the faces stage writes for a person named by `--reshape`: Fallout 4's mesh [wrapped onto FNV's head](fo4_facegen_plan.md#wrapped-heads), its light following the shape |

Hair, beards and brows are the same Fallout 4 parts in both.

### <a id="blending"></a>How hair is blended

- The back of a one-sided blended sheet is not drawn, as in the games. FNV
  doubles its hair cards, one facing each way. Drawn from behind too, a fading
  sideburn was twice as dense, and the viewer hid #421.
- Fallout 4 blends in linear light. The viewer blends in the colors as stored,
  as FNV does, so it gives a Fallout 4 part the alpha that looks the same there.
  That is exact for [hair 0.3 times as bright as skin](fo4_facegen_plan.md#own-hair-blend)
  and close for the rest.

## <a id="measures"></a>What it measures

All over the front half of the face (`measure.py`):

- **Held:** the share of Reshaped's move away from the unshaped head that a
  look has. 100% is all of it, 0% is no nearer than the unshaped head, and
  below 0% is farther from it.
- **Off:** the mean distance, in head units, from FNV's surface.

Held counts every vertex, so it is a harsher number than the fit's own, which
compares proportions ([how faces work today](fo4_facegen_plan.md#today)).
Numbers don't see a likeness: look at the pictures too.

## <a id="results"></a>First results (2026-12-25)

Reshaped here is the older bake (`face/bake.py`), shown before the
[wrapped heads](fo4_facegen_plan.md#wrapped-heads) replaced it; those are 0.063
to 0.084 off. Relit was the same head with its normals following the shape.
30 people, 17 from New Vegas and its mods, 6 from Fallout 3 and 7 from Dead
Money's and Honest Hearts' exports:

| | Today | Reshaped |
|---|---|---|
| Held, median (range) | 3% (−33% to 19%) | 100% |
| Off FNV's surface, median (range) | 0.155 (0.135 to 0.248) | 0.106 (0.092 to 0.117) |
| Light off, medians | 1° to 4° | 4° to 7° |
| Light off, 90th percentiles | 3° to 10° | 8° to 17° |

- **Today's faces share one face.** In gray they are close to the same man
  and the same woman; 10 of the 30 are farther from the reshaped face than
  the unshaped head is. What tells people apart now is skin, hair and brows.
- **Reshaped is nearer** in jaw, nose, mouth and cheeks, in every one of the
  30. It still lost FNV's brow ridge and scowl, which the wrapped heads keep.
- **Relighting matters only with the reshaped face.** On today's it can hardly
  be seen. On the reshaped one it brings out FNV's folds, with small blotches
  by the nostrils and mouth corners on some.

## <a id="limits"></a>Limits

- The preview has one light and no skin shader; it does not show how the game
  lights a face. Hair with a flow map is shaded by the game's own
  [formula](fo4_hair_shading.md#formula). Whether the game works a head's normals out again by itself
  is not known.
- Heads only: no body, clothes, hats or animation.
- Overlays are left out: the eyes' wet layer and shadow, the mouth's shadow,
  and the gore of a cut neck.
- FNV's hair keeps its authored length (`LNAM` is ignored).
- People the build fits no face to are refused with the reason: children,
  ghouls, and those whose looks come from a leveled list.
