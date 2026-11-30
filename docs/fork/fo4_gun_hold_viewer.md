# The gun hold viewer

**Code:** `fo4_import/app/hold/` (`trial.py` converts a gun and finds its clips,
`figure.py` poses the body, `ik.py` finds where the left-hand IK is off, `measure.py` the hands, `window.py` the viewer,
`report.py` the all-guns list), drawn by `fo4_import/app/preview/`.

Shows how an FO4 body holds a converted FNV gun, without a build or the game.

## <a id="run"></a>Running it

```bash
py -3.14 -m fo4_import.app.hold                          # the window
py -3.14 -m fo4_import.app.hold --report                 # every gun, worst first
py -3.14 -m fo4_import.app.hold --report WeapNVVarmintRifle --png shots
```

`--export` names the FNV or FO3 export, `--out` the trial folder (kept between
runs), `--dirs` built mod folders to read textures from. Picking a gun the
first time converts it in a second process, so **Reconvert** runs the code as
it is on disk.

## <a id="when"></a>When to use it

First, for any question about how an NPC or player holds a gun in third person:
a report of a bad hold, a change to `gun_clips.py`, `gun_third.py`,
`gun_blend.py` or a gun's template. It needs the export and Fallout 4, no build.

1. Open the gun and the clip in the report, and turn on FO4's own: if FO4's gun
   looks the same, it is FO4's motion, or the viewer ([limits](#limits)).
2. Before changing code, keep a baseline: `--report --tsv before.tsv --out
   <folder A>`. After it, the same with another `--out` and TSV, so the old
   trials stay to be looked at. `--kept` measures a folder again without
   converting, after a change to the viewer itself.
3. Compare the two TSVs' totals per template, and look at pictures of the worst
   clips (`--png`): a clean count is not a good-looking hold.

A change to what the viewer draws is checked on FO4's own gun first: it must
draw FO4's hold right. Twice a wrong picture was the viewer, not the gun (the
gun's root transform, the IK on relaxed pistols).

## <a id="clips"></a>Which clip plays

Third person only. The entry is picked as the game picks it (most actor
keywords, then most target keywords, [mechanism](fo4_gun_animation.md#mechanism)),
from the gun's own entries and the vanilla ones it can still match. A clip is
the first of the entry's folders that has it. The list holds the whole poses:
no additive layers, no paired clips. Each says where it comes from: FNV's
motion, FO4's changed to hold our gun, or FO4's untouched.

A clip is posed as [the game's graph](fo4_gun_animation.md#assembly) does: the
gun's bones, its grip, the fingers and the left-hand target come from
`WPNAssemblyPose` (reloads, throws and slave clips: their own), and the left
hand is then put on the target, [where the game does](#ik-off).

## <a id="measures"></a>What is measured

Every distance is in game units; a hand is its middle finger's base
(`LArm_Finger21`, `RArm_Finger21`), as the gun clip measurements use. Each is
taken for our gun and for FO4's own clip on FO4's own whole gun (receiver and
default parts), and a warning compares the two, since FO4's pose is authored
for its gun.

| Warning | When |
|---|---|
| Left or right hand off the gun | Ours is 2 units farther from the gun than FO4's is from its own, where FO4's hand is on its gun (4 units) |
| Left-hand target off the hand | The target is on the gun in FO4's clip, and ours is over 4 units from the hand: the arm is pulled that far |
| Arm overstretched | A target the arm can't reach, where FO4's can be |
| Gun in the body | The gun is 3 units deeper in the torso than FO4's |
| Jump | The gun sits over 10 units, or 15 degrees, from where our idle holds it in the chest's frame, beyond what FO4's own clips do |

Reloads, equipping and throws are not flagged for a hand off the gun: the hand
works something else.

## <a id="ik-off"></a>Where the left-hand IK is off

The game's graph turns the left-hand IK off in places, and so does the viewer
(`ik.py`), for our gun and for FO4's. Read from `weaponbehavior.hkx`, from the
state machine that moves the body (`WeaponRootSM`):

- Clips whose every place in the graph is under a modifier generator that sets
  `LeftHandIKOn` off while it runs (`BSIsActiveModifier`, inverted) or takes the
  IK's fraction to 0 (`BSAssignVariablesModifier_LeftHandIK_Off`): equip and
  unequip, throws, vaults, bashes, pickups, big staggers, some cover
  transitions, cover reloads, jump landings. A clip it also plays normally is
  drawn with the IK.
- Guns whose subgraph entry names `NoHandIKRelaxedWeaponWrappingBehavior.hkx`,
  which FO4's pistols do, and so our pistols and revolvers on them: also every
  clip of a state that sends `RelaxedStateEnter` (relaxed idle, walks, runs and
  turns, the sprint). Reloads and the gun's own clips are left out: they play
  relaxed only over a sprint.
  `NoHandIKWeaponWrappingBehavior.hkx` turns it off in every clip.
- A clip's own `LeftHandIKDeactivate`, `LeftHandIKActivate` and
  `EnableLeftHandIK` events, from their time on (`Pistol\posea_idle1` has the
  first at its start).

With the IK off, a left hand away from the gun is not flagged unless FO4's is on
its own, and the target and reach are not checked. The window's box turns the IK
off everywhere; it can't turn it on where the game has it off.

## <a id="first-run"></a>Every gun, before and after (2026-11-30)

78 New Vegas guns converted by the default chart, as an NPC, male, about five
minutes to convert and measure with 6 processes (77 s to measure alone with
12). f3nv-0.23's clips against the
[assembly pose fix](fo4_gun_animation.md#assembly), not played. Flagged clips
per kind, the average of the template's guns:

| Template | Guns | Flagged | Left | Right | Out of reach | Torso | Jump |
|---|---|---|---|---|---|---|---|
| 10mm | 8 | 76 → 44 | 0 → 0 | 0 → 0 | 2 → 2 | 2 → 1 | 70 → 40 |
| 44 | 5 | 74 → 45 | 0 → 0 | 0 → 0 | 0 → 1 | 1 → 1 | 72 → 44 |
| AssaultRifle | 8 | 142 → 101 | 108 → 3 | 0 → 0 | 2 → 0 | 3 → 1 | 79 → 40 |
| DoubleBarrelShotgun | 2 | 106 → 53 | 2 → 1 | 0 → 0 | 2 → 0 | 0 → 0 | 72 → 38 |
| Flamer | 6 | 82 → 42 | 58 → 38 | 0 → 0 | 1 → 1 | 17 → 3 | 43 → 0 |
| HuntingRifle | 15 | 109 → 41 | 34 → 0 | 0 → 0 | 1 → 0 | 8 → 5 | 72 → 25 |
| LaserGun | 11 | 121 → 74 | 34 → 13 | 1 → 1 | 2 → 2 | 48 → 20 | 81 → 38 |
| Minigun | 1 | 96 → 75 | 95 → 51 | 96 → 0 | 95 → 75 | 3 → 0 | 42 → 0 |
| MissileLauncher | 2 | 164 → 98 | 6 → 2 | 0 → 0 | 47 → 8 | 66 → 48 | 70 → 22 |
| PipeBoltAction | 3 | 150 → 66 | 85 → 1 | 1 → 1 | 21 → 0 | 13 → 10 | 85 → 39 |
| PipeGun | 7 | 102 → 48 | 42 → 1 | 0 → 0 | 7 → 0 | 0 → 0 | 74 → 42 |
| PipeRevolver | 3 | 65 → 39 | 0 → 0 | 0 → 0 | 0 → 1 | 0 → 0 | 65 → 39 |
| PlasmaGun | 3 | 140 → 80 | 116 → 3 | 1 → 1 | 4 → 0 | 0 → 0 | 78 → 44 |
| RailwayRifle | 1 | 171 → 42 | 170 → 1 | 1 → 1 | 0 → 0 | 0 → 0 | 71 → 24 |
| SubmachineGun | 3 | 82 → 55 | 0 → 1 | 0 → 0 | 0 → 0 | 4 → 0 | 76 → 38 |

- All guns: the left hand off the gun in 3,278 clips, now 478; the right hand in
  115, now 19; jumps 5,597, now 2,569. Guns with a loose left hand in over 20
  clips: 22, now 5 (Flamer, both Incinerators, Minigun Unique, Recharger
  Pistol).
- The jumps left are FO4's cover, kneeling and blind-fire clips, which FNV has no
  motion for, and clips the gun never plays (a single shot's automatic fire).
- The Flamer, Incinerators and Minigun Unique: the left arm stays 5 units short
  of the gun in relaxed and moving clips, 2 in the ready idle. The Recharger
  Pistol's left hand is 3.8 off.
- With the [IK off](#ik-off) FO4 clips put the hand where the FO4 gun has it, 2 to 9 units
  off ours, for a moment: jump landings, the sneak to cover and unequip, three or
  four clips a gun.
- A "pulled" warning only says the IK moves the hand that far from FO4's clip,
  not that it misses the gun.

## <a id="limits"></a>Limits

- The game's live animation graph does not run: no blending, aim layers or
  recoil.
- [Left-hand IK off](#ik-off) is per clip, from its start: the clip triggers that
  end it early (the end of an equip) and its fades are not followed.
- It lists clips a gun never plays (a single shot's automatic fire).
- A nude FO4 body, male or female. No power armor or super mutants.
