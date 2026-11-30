# The creature viewer

**Code:** `fo4_import/app/creature/` (`trial.py` converts a creature,
`figure.py` poses ours and FNV's, `session.py` pairs them, `measure.py` the
checks, `window.py` the viewer, `report.py` the all-creatures list), drawn by
`fo4_import/app/preview/`. Built 2026-11-30.

Shows any creature on its [own rig](fo4_own_rig.md) beside FNV's original, clip
by clip, and checks them all, without a build or the game.

## Contents

- [Running it](#run)
- [When to use it](#when)
- [What it converts](#trial)
- [The two sides](#sides)
- [What it checks](#measures)
- [First run](#first-run)
- [Limits](#limits)

## <a id="run"></a>Running it

```bash
py -3.14 -m fo4_import.app.creature                        # the window
py -3.14 -m fo4_import.app.creature --report               # every creature
py -3.14 -m fo4_import.app.creature FNVGecko --report --tsv c.tsv --png shots
```

A creature is named by its rig's project (`FNVGecko`). `--export` names the
export (an add-on's shows the creatures it adds records for), `--out` the trial
folder (kept between runs; give each export its own), `--kept` checks the trials
as they are. All of New Vegas takes about 30 seconds to check with 10 processes.
Picking a creature the first time converts it in a second process, so
**Reconvert** runs the code as it is on disk.

The window shows ours left and FNV's right on the ground, or one over the
other; **Move as it walks** adds each side's root motion; **Check every clip**
marks the flagged clips with `!`. The words give the clip's FNV text keys.

The TSV has a row per body, a row per flagged clip, and the FNV clips of the
folder that no role plays, by animation group.

## <a id="when"></a>When to use it

First, for a report of a creature that looks or moves wrong, and before and
after a change to `fo4_import/rig/`, a rig table entry, or the KF decoder.

1. If FNV's side shows the same fault, it is FNV's own clip, the KF decoder
   (both sides use it), or something only the game does ([limits](#limits)).
2. If only ours does, it is the conversion.
3. If neither does, it is the behavior graph, records or game:
   `tools.validate.fo4_graph_check` is the next tool.

## <a id="trial"></a>What it converts

Every rig the export's own creatures use: the table's and the
[derived](fo4_auto_rig_plan.md#derive) ones, by the build's own code (`Rigs`
with no plugin): skeleton.hkx, clips, skeleton.nif, the graph and each body.
Stand-in creatures (Fallout 4's own bodies and clips) are not shown. Records
(race, body parts, movement) are not written. Sound events are stand-ins that
only tell whether FNV has the sound.

## <a id="sides"></a>The two sides

- **Ours** is read back from the files the game would load: the hkx skeleton
  and clip, the root motion, the skinned NIF with its BoneData.
- **FNV's** is worked out from its own NIF and KF: the skeleton NIF's nodes, the
  clip's channels over their rest, `NiSkinData` binds, the weights of
  `NiSkinPartition` (what FNV draws with), rigid parts on their `Prn` bone.
  It shares only the KF decoder and the root motion split with the converter.
  FNV's shapes wear ours' materials.
- Vertices are paired by shape name, UV and place: at rest or in the body's own
  file's pose, whichever pairs closer.

Locked bones (`lockTranslation`) play their translation here: vanilla clips move
locked bones up to 23 units (the yao guai's belly, the radscorpion's claws, dogs'
collarbones).

## <a id="measures"></a>What it checks

| Kind | Flagged when |
|---|---|
| unwritten | the clip failed to convert |
| body | a vertex over 1.5 units from FNV's (every fourth frame) |
| bone | a bone over 0.25 units or 2 degrees from FNV's, any frame |
| motion | the root over 0.5 units or 2 degrees from FNV's |
| floor | the lowest point over 1 unit under FNV's |
| slide | feet on the ground slide over 10% of the clip's speed more than FNV's |
| loop | a looping clip's last frame is over 2 units, and 3 times its usual step, from its first |
| jump | a played-once clip starts or ends over 35% of the body's longest side from the idle it blends with |
| held | a drawn bone [without a track](#held) |
| speed | the run is not 5% faster than the walk |
| hit | an attack with no Hit key, or one after its state ends; a gun that never fires |
| sound | a sound key FNV has no sound for |
| shape, texture | of the body: a shape FNV draws is gone; a shape without a texture |
| rest, skeleton, ragdoll | a vertex off FNV's at rest; skeleton.nif against skeleton.hkx; an FNV ragdoll body or a pose bone not in ours |

`loop`, `jump`, `held`, `speed`, `hit` and `sound` judge the clip itself, so FNV's
side has the same fault when the conversion is faithful. A wheel that turns shows
as a `loop`.

### <a id="held"></a>Bones a clip has no track for

FNV shows the clip below it, FO4 the skeleton's rest; the converter gives the clip
[the idle's tracks](fo4_own_rig.md#untracked), as it did for the
[heavy guns](fo4_gun_animation.md#no-weapon-track). Flagged when a bone the
body hangs on, with no track in the KF, starts over 5 degrees or 1 unit from the
idle in ours (CombatIdle for attacks and hit reactions, else Idle). FNV's side
plays the clip over the idle by the same code, so a wrong rule there would not show.

## <a id="first-run"></a>First run (2026-11-30)

Found in the viewer, not checked in game. The spore carrier, Tunneler (16 to 24 units)
and Raven (2 to 3) bodies it found off FNV's ([binds](fo4_own_rig.md#own-binds)), the fire ant's silent attacks
([sound keys](fo4_own_rig.md#sound-keys)), and the Think Tank's and Creeper's untracked bones
([below](fo4_own_rig.md#untracked)) are fixed; the rest are not.

Every check passes: gecko, mantis, nightstalker, centaur, giant rat, giant ant,
queen ant, spore plant, spore carrier, Raven, fire ant; FO3's centaur, ant and queen;
Honest Hearts' green gecko; the Think Tank; Anchorage's Chimera; the Tunnelers. The Pitt and Broken
Steel add no own rig.

| Creature | What is wrong | Whose |
|---|---|---|
| `FNVCharacters_male` (derived, LegionCreature) | WalkForward is `dlc05cryopodcowboyexit.kf`; whether it is ever placed is not checked | ours |
| Securitron, cazador, hillfolk, Zeta's maintenance robot | hit reactions or attacks start 50-142 units from CombatIdle; FNV's own poses, but our hit state is entered without a blend and may pop | check in game |
| Cazador | Idle (stinger 33.6) and TurnLeft (antennae 58.4) do not close | FNV's clip |
| Securitron | its wheel does not close | harmless |
| Anchorage's spider mine | run as slow as the walk (77) | small |

## <a id="limits"></a>Limits

- One clip at a time: no graph, blends, look-at, foot IK or ragdoll motion, so a
  `jump` shows only where the graph's blend is short.
- A second body of a rig is only compared at rest and in three clips (its
  skeleton and clips are the first body's).
- Ragdoll shapes and joint limits are not compared or drawn, nor are particles,
  shader animation, gun models, sound and the attack's reach.
- Dynamic idles (`rig.idle_clip`) are not converted here.
- A bone name a skeleton repeats (the Chimera's add-on nodes) is not compared.
