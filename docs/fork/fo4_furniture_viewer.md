# The furniture and idle viewer

**Code:** `fo4_import/app/furniture/` (`spots.py` every furniture marker and
idle with the clips the converter gives it, `around.py` what stands around a
placed one, `session.py` the two bodies, `measure.py` the checks,
`sequence.py` clips in turn and their seams, `window.py` the viewer,
`report.py` the list of all), drawn by `fo4_import/app/preview/`.
Built 2026-11-30; sequences 2026-12-01.

Shows a converted NPC on any furniture, or in any idle, beside FNV's own, and
checks them all, without a build or the game.

## Contents

- [Running it](#run)
- [When to use it](#when)
- [The two sides](#sides)
- [What stands around](#around)
- [What it checks](#measures)
- [Clips in turn](#sequence)
- [First run](#first-run)
- [Limits](#limits)

## <a id="run"></a>Running it

```bash
py -3.14 -m fo4_import.app.furniture                              # the window
py -3.14 -m fo4_import.app.furniture BarKeep                      # filtered
py -3.14 -m fo4_import.app.furniture --report                     # every furniture
py -3.14 -m fo4_import.app.furniture BarKeep --report --png shots
py -3.14 -m fo4_import.app.furniture --report --idles --tsv i.tsv
py -3.14 -m fo4_import.app.furniture "idle: LooseCrouchTalkA" --idles --report --sequence "LooseCrouchTalkA*2 LooseCrouchTalkB"
```

A spot is named by any part of its name: `furniture: BarKeep#0 (slot 22)`
(marker 0 of the FURN, FNV's marker slot), `idle marker: …`, `idle: …`.
`--export` names the export (New Vegas's by default; give each its own
`--out`), `--sex Male` the bodies, `--workers` the processes. Every New Vegas
furniture takes about 30 seconds with 8 processes.

The window has the spots, a placement to show the furniture in, its clips, and
a frame slider. Ours is left and FNV's right, or one over the other. The words
give the keywords, both files, and how far each hand, the feet and the seat are
over what is under them.

## <a id="when"></a>When to use it

First, for an NPC that sits, leans, lies or works in the wrong place, and
before and after a change to `fo4_import/spike/furniture*.py`,
`idle_markers.py` or `human_clip.py`.

1. If FNV's side floats too, the placement or what is around it is off, not the
   animation.
2. If only ours does, compare the clip: a vanilla FO4 clip was made for FO4's
   furniture heights. An own pose ([the bar](fo4_pipeline.md#bar-lean)) plays
   FNV's.
3. If neither does, it is the records or the game: which keyword the FURN has,
   and whether its clips are in the [file data](research/anim_text_data.md#furniture-entries).

## <a id="sides"></a>The two sides

**Ours** is what the converter's own code writes: the packed FURN is read back
for its markers and keywords, and the first keyword with a subgraph entry of
HumanRaceSubGraphData picks the clips. Vanilla clips come from
`Fallout4 - Animations.ba2`; an own pose or idle is converted into the trial
folder. The body is FO4's, at our marker; a clip named enter ends there.

**FNV's** is FNV's naked body in the KF it plays at that marker: an own pose's
source, the slot's enter animation held at its end, or its special idle. Bip01's
travel since the clip's first frame moves the actor, so turning clips (seats)
land as in the game (an own seat pose's clips play from that landing). The decoder's split of root motion drops that travel for
turning clips, which is why the raw tracks are read.

## <a id="around"></a>What stands around

The furniture's own FNV mesh, and, for a placed one, the solid objects
(STAT, FURN, MSTT, ACTI, CONT, SCOL, DOOR, TERM) of its cell within 70 units of
the marker, at the first placement by FormID; the window lists them all. Terrain
is left out: the ground is the marker's height.

## <a id="measures"></a>What it checks

Each is ours against FNV's, at the middle of the clip shown first.

| Kind | Flagged when |
|---|---|
| `nothing` | no FO4 animation plays here and FNV plays one, or its file is missing |
| `hand`, `foot`, `seat` | FNV's rests within 4 units of a surface and ours is over 2.5 further off it, and over it (hands of a standing actor only) |
| `place` | our body stands over 12 units from FNV's |
| `limb` | (idles) a hand or foot over 6 units from FNV's at any tenth frame |
| `seam` | where one play meets the next, our body jumps over 6 units more than FNV's ([clips in turn](#sequence)) |

## <a id="sequence"></a>Clips in turn

The window's **Sequence** box (or `--sequence`) plays clips one after another,
each as often as `*N` says: `PoseA_Idle1*3 PoseA_Exit`. A name that is not
one of the spot's clips borrows an idle spot's clip (its EditorID, else any
part of its name), so a furniture pose can be followed by an idle, and two
idles can be played in turn. The slider then runs over the whole sequence.

- **Ours** plays each clip whole every time, as Fallout 4 loops a clip
  (`dyn_ActivationLoop` and a furniture's held loop repeat the whole file,
  [loop counts](fo4_idles.md#loop-counts)).
- **FNV's** plays the start once, its `StartLoop`-`EndLoop` section each
  time, and the end once, as FNV does. A clip a pose already cuts or loops
  plays whole each time.
- **Seams** are where one play meets the next. Each side's jump is the
  farthest the pelvis, head, hands or feet move across it, without the
  marker or root travel. The words list every seam's two jumps.
- With no sequence, `--report` plays a looping clip twice: a pose's held
  clip (`PoseA_Idle1`), or an idle FNV loops forever.

First run (Fallout 3, male, 2026-12-01): no furniture's held clip jumps (234
spots; a stool's loop moves 0.05 on both sides). 19 of 674 idles did, all
forever loops replayed whole every few seconds: `LooseCG00*Section*` (6.9 to
534), `DialogArmsCrossedTalkA` 39.4, `LooseMQ08ColAutumnLooksDown` 68.9,
`LooseMQ11SarahLyonsDeath` 182.6. Forever clips now hold their section for a
minute ([forever hold](fo4_idles.md#forever-hold)), so the report names the
same idles with the wrap after about 60 s. Dad's Bible verse, a counted loop,
shows the old bug when asked for: `LooseCrouchTalkA*2` jumps 43.9 (FNV's 0.1),
the kneel-down played over; into `LooseCrouchTalkB` jumps 3.4 against FNV's
3.3, so the two clips join as FNV's do.

An idle spot's clips are written as the build writes them (counted loops
baked, forever ones held), and FNV's side plays a counted loop as often; the
`limb` check compares the frames both sides play.

## <a id="first-run"></a>First run

New Vegas, female, first placement: 48 of 312 furniture spots and idle markers
flagged, with the [bar](fo4_pipeline.md#bar-lean) already fixed. Fallout 3: 20
of 234. The stools were the second find: FO4's bar-stool sit is 4 to 5 over
FNV's seats (18 spots, 737 placed), [fixed](fo4_pipeline.md#stools) the same
day. 25 special-idle furniture (428 placed) played nothing, as FO4's
special-idle groups have no match: 22 now play
[FNV's own idles](fo4_pipeline.md#special-idles), 3 have none in FNV either and
are no longer flagged. `FFCaptiveMarker` (10 and 13 placed), FO4's prisoner
sit, was the third, [fixed](fo4_pipeline.md#captives); Fallout 3's WallMarker
the fourth, [fixed](fo4_pipeline.md#wall-lean); the floor sits the fifth,
[fixed](fo4_pipeline.md#floor-sit). 2 and 5 are left (male, 2026-11-30):

- <a id="suburban-bench"></a>Fallout 3's `BenchSuburban02Clean` (3 flags, 0
  placed, nothing refers to it). Its mesh numbers its three seats 17, 18 and 19
  (floor sit, captive, wall lean), where `BenchSuburban01Clean` and the dirty
  `BenchSuburban02` have 14 at the same spots. Both copies of each marker's slot
  agree (as all 406 in the two games), so no authored value makes them chairs.
  It gets no seat, so nothing plays. A spot without a seat of ours no longer
  shows clips: the chair's had been held against FNV's floor sit.

- FloorWorkMarker and FFCaptiveMarker (kneeling) flag the seat, which is not a
  float: the COM is 1.3 from FNV's pelvis and the knees 1.4 from FNV's. The two
  bodies' thigh points reach differently far down to the knee.
- Idles (male, 2026-11-30): 230 of 803 in New Vegas had a hand or foot over 6 from
  FNV's, 73 of them 12 to 95 off; now 136, none over 8.9 (dynamic idles have no arm
  chains). Fallout 3: 112, none over 8.9. Neither the marker nor the measure was at
  fault: our clips kept Bip01's place in the body
  ([travel](fo4_idles.md#travel)), exits from a chair or bed the most.

## <a id="limits"></a>Limits

- It does not run the behavior graph: which flavor plays, blends, and head
  tracking are the game's. A sequence plays what the clips hold, not what
  the graph or a package does between them (a stop to standing, a refused
  idle, a package standing the actor up).
- A sequence restarts each play's root travel in the window; the seam check
  leaves travel out.
- Hands are felt against what is under them; a hand on a wall or rail is not.
- The check is only on the first placement and one frame; the window shows the
  rest. An unplaced spot has only its own mesh around it.
- A `hand` of 30 or more is a pose that differs, not a float.
- A [creature's marker](fo4_pipeline.md#creature-furniture) (Liberty Prime's)
  shows no clips: the figures are human.
- FNV's bodies are naked and both stand at scale 1.
