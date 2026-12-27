# The gun hold viewer

**Code:** `fo4_import/app/hold/` (`trial.py` converts a gun and finds its clips,
`figure.py` poses the body, `ik.py` finds where the left-hand IK is off, `measure.py` the hands, `window.py` the viewer,
`report.py` the all-weapons list, `melee.py` [melee](#melee), `first.py` [first person](#first-person)), drawn by `fo4_import/app/preview/`.

Shows how an FO4 body holds a converted FNV gun or [melee weapon](#melee), without
a build or the game.

## <a id="run"></a>Running it

```bash
py -3.14 -m fo4_import.app.hold                          # the window
py -3.14 -m fo4_import.app.hold --report                 # every weapon, worst first
py -3.14 -m fo4_import.app.hold --report WeapNVVarmintRifle --png shots
py -3.14 -m fo4_import.app.hold --report --actor 'First person'   # the player's view
```

`--export` names the FNV or FO3 export, `--out` the trial folder (kept between
runs), `--dirs` built mod folders to read textures from. Picking a gun the
first time converts it in a second process, so **Reconvert** runs the code as
it is on disk.

## <a id="when"></a>When to use it

First, for any question about how an NPC or player holds a gun, in third person or first:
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

In third person ([first person](#first-person) differs). The entry is picked as the game picks it (most actor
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
[assembly pose](fo4_gun_animation.md#assembly) and
[heavy gun](fo4_gun_animation.md#no-weapon-track) fixes, not played. Flagged clips
per kind, the average of the template's guns:

| Template | Guns | Flagged | Left | Right | Out of reach | Torso | Jump |
|---|---|---|---|---|---|---|---|
| 10mm | 8 | 76 → 46 | 0 → 0 | 0 → 0 | 2 → 2 | 2 → 1 | 70 → 42 |
| 44 | 5 | 74 → 49 | 0 → 0 | 0 → 0 | 0 → 1 | 1 → 1 | 72 → 47 |
| AssaultRifle | 8 | 142 → 101 | 108 → 3 | 0 → 0 | 2 → 0 | 3 → 1 | 79 → 40 |
| DoubleBarrelShotgun | 2 | 106 → 54 | 2 → 1 | 0 → 0 | 2 → 0 | 0 → 0 | 72 → 39 |
| Flamer | 6 | 82 → 38 | 58 → 6 | 0 → 0 | 1 → 1 | 17 → 10 | 43 → 23 |
| HuntingRifle | 15 | 109 → 41 | 34 → 0 | 0 → 0 | 1 → 0 | 8 → 5 | 72 → 25 |
| LaserGun | 11 | 121 → 74 | 34 → 13 | 1 → 1 | 2 → 2 | 48 → 20 | 81 → 39 |
| Minigun | 1 | 96 → 35 | 95 → 5 | 96 → 0 | 95 → 4 | 3 → 6 | 42 → 23 |
| MissileLauncher | 2 | 164 → 98 | 6 → 2 | 0 → 0 | 47 → 8 | 66 → 48 | 70 → 22 |
| PipeBoltAction | 3 | 150 → 66 | 85 → 1 | 1 → 1 | 21 → 0 | 13 → 10 | 85 → 39 |
| PipeGun | 7 | 102 → 51 | 42 → 1 | 0 → 0 | 7 → 0 | 0 → 0 | 74 → 44 |
| PipeRevolver | 3 | 65 → 43 | 0 → 0 | 0 → 0 | 0 → 1 | 0 → 0 | 65 → 42 |
| PlasmaGun | 3 | 140 → 81 | 116 → 3 | 1 → 1 | 4 → 0 | 0 → 0 | 78 → 45 |
| RailwayRifle | 1 | 171 → 42 | 170 → 1 | 1 → 1 | 0 → 0 | 0 → 0 | 71 → 24 |
| SubmachineGun | 3 | 82 → 57 | 0 → 1 | 0 → 0 | 0 → 0 | 4 → 0 | 76 → 40 |

- All guns: the left hand off the gun in 3,278 clips, now 237; the right hand in
  115, now 19; jumps 5,597, now 2,810; torso 995, now 517. Guns with a loose left
  hand in over 20 clips: 22, now 1 (Recharger Pistol, 3.8 units).
- The jumps left: most are FO4's cover, kneeling and blind-fire clips (about
  1,200), which FNV has no motion for, and our sneaking ones (over 830), which are
  [FNV's own pose](#fo3). Heavy guns joined those with
  [FNV's clips](fo4_gun_animation.md#no-weapon-track): 23 each.
- The heavy guns' left hand is now off in 5 to 7 clips each (51 to 77 before, the
  Grenade Machinegun and Plasma Caster 0): FO4's sneaking turns, jump landing and
  the assembly pose's own body. The Grenade Machinegun is 4 to 5.6 units into the
  torso in 20 to 26 clips, the Plasma Caster in 7.
- With the [IK off](#ik-off) FO4 clips put the hand where the FO4 gun has it, 2 to 9 units
  off ours, for a moment: jump landings, the sneak to cover and unequip, three or
  four clips a gun.
- A "pulled" warning only says the IK moves the hand that far from FO4's clip,
  not that it misses the gun.

### <a id="fo3"></a>Fallout 3 (2026-11-30)

25 of 55 playable guns (the default chart gives the other
30 an FO4 gun: lasers, plasma, 10mm pistol, sawed-off, Minigun, launchers and
their uniques), as an NPC, male.

| Template | Guns | Flagged | Left | Right | Out of reach | Torso | Jump |
|---|---|---|---|---|---|---|---|
| 10mm | 3 | 42 → 42 | 0 → 0 | 0 → 0 | 0 → 0 | 1 → 1 | 41 → 41 |
| 44 | 2 | 43 → 43 | 0 → 0 | 0 → 0 | 1 → 1 | 0 → 0 | 42 → 42 |
| AssaultRifle | 7 | 88 → 88 | 3 → 3 | 0 → 0 | 0 → 0 | 1 → 1 | 24 → 24 |
| CombatShotgun | 2 | 24 → 24 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 22 → 22 |
| Flamer | 2 | 77 → 29 | 77 → 6 | 0 → 0 | 2 → 1 | 0 → 0 | 0 → 23 |
| HuntingRifle | 6 | 46 → 46 | 0 → 0 | 0 → 0 | 0 → 0 | 8 → 8 | 23 → 23 |
| LaserGun | 1 | 44 → 44 | 0 → 0 | 0 → 0 | 0 → 0 | 2 → 2 | 42 → 42 |
| SubmachineGun | 2 | 36 → 36 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 36 → 36 |

- Before and after the [heavy gun fix](fo4_gun_animation.md#no-weapon-track) (both
  with the assembly pose fix): the left hand off in 172 clips, now 30: the Flamer
  and Burnmaster 77 each, now 6; the rest is seven assault and sniper rifles' jump
  landings and sneak transitions. The right hand is never off.
- Jumps (717; 671 before the heavy guns took FNV's clips): 322 FO4's cover, kneeling and blind-fire clips, 184 ours and 86
  FO4's sneaking. Ours are FNV's own pose: its ready aim points an assault rifle
  23 degrees down and 16 aside standing and 29 down sneaking, a hunting rifle 10
  and 10, a pistol 7 and 0 (`2haaim`, `sneak2haaim` and so on, the same to the
  degree as our clips), and its shots level. FO4's ready clips are level in both.
- Torso: the Hunting Rifles and BB guns, up to 5 units in crouched cover and 3 to
  4 in the sneaking idle and the aimed shot.

## <a id="limits"></a>Limits

- The game's live animation graph does not run: no blending, aim layers or
  recoil.
- [Left-hand IK off](#ik-off) is per clip, from its start: the clip triggers that
  end it early (the end of an equip) and its fades are not followed.
- A nude FO4 body, male or female. No power armor or super mutants.
- Melee and unarmed have [limits of their own](#melee-limits).

## <a id="first-person"></a>First person

**Code:** `fo4_import/app/hold/first.py`. Actor **First person** in the window
and `--actor 'First person'` in the report: FO4's first-person arms holding the
weapon in the clips of the player's own entries (`Actors\Character\_1stPerson`),
drawn from the `Camera` bone as a 16:9 screen shows it. "From the player's eyes"
off looks at it from anywhere.

- The graph plays first-person clips whole: no `WPNAssemblyPose`, no left-hand
  IK, so a hand is where the clip puts it.
- In a sighted clip the camera goes up by the zoom's height, what the parts add
  (property 72) and our clips' lift (`clip_lift`), as the built
  records add up. FO4's own guns drawn so have their sights in the middle of the
  screen, which is the check on the camera.
- Guns list no clip they never play: automatic fire on a single shot, the bolt
  on a gun without the bolt-action flag. The tables above were made before, and
  count them.

The hands, the torso, jumps and pulls are measured as above; four more warnings
compare ours with FO4's weapon in the same clip:

| Warning | When |
|---|---|
| Off screen | FO4's weapon is 30% on screen or more, ours under a quarter of that |
| Cut end | More than 3 points of the arms' open ends are in view beyond FO4's |
| Crosshair covered | The weapon is in front of the crosshair, FO4's isn't, and the sights are down |
| Sights off | Sights up, FNV's sighting point is over 1 unit off the camera's axis |

### <a id="lossless"></a>Lossless clips

826 of FO4's 1,790 first-person clips (the idles, the additive layers) are
`hkaLosslessCompressedAnimation`, which the spline reader skips.
`fo4_import/havok/lossless.py` reads them: the frame count at 0xd8; translations
at 0x38 (moving), 0x48 (still) and 0x58 (four `uint16` a track), rotations the
same at 0x68, 0x78 and 0x88. A `uint16`'s low two bits say still (1), moving
(2, stored frame by frame) or identity; the rest is the place in the array.
All 2,389 clips tried decode, and the Hunting Rifle's idle starts where its shot
does (0.06).

### <a id="first-person-run"></a>Before and after (2026-11-30, not built)

| | Weapons | Flagged | Clips |
|---|---|---|---|
| New Vegas, before | 158 | 74 | 437 |
| New Vegas, after | 158 | 40 | 287 |
| Fallout 3, before | 76 | 23 | 101 |
| Fallout 3, after | 76 | 8 | 62 |

Part of the drop is the clips no longer listed. Fallout 3 was measured before
the launchers' change (the third below). Found and fixed:

- **`WPNIdleGunDown` was FO4's untouched** on 26 New Vegas and 6 Fallout 3 guns,
  the left hand off the gun: it is lossless, so `gun_clips` could not read it.
- **Heavy guns' left hand was 9.5 to 18.6 off** while sprinting, gun down,
  landing and spinning up (Flamer, Incinerators, Minigun, Plasma Caster): FO4's
  arm can't reach the handle in those clips.
  [They hold FNV's aim](fo4_gun_animation.md#fall-through).
- **Launchers covered the view** in a sprint; they hold FNV's aim too.
- **Sights too low**: the Laser RCW by 1.4, guns on the Hunting Rifle by 0.25.
  The template's parts raise the camera as well, and the lift now leaves that out.

Third person did not change: 3,869 flagged clips (NPC, guns) before and after,
the same ones.

Still flagged:

- <a id="tesla-beaton"></a>**Tesla-Beaton Prototype**: fixed 2026-11-30 (not built,
  approved), on the `MissileLauncher` by `replacements.json` as the Tesla Cannon. On
  the `LaserGun` it had 19 of 27 clips flagged, the right hand 3.9 off and the
  housing over the crosshair; now 0. As an NPC 101 of 248 to 112 of 247: the ready
  pose's right hand is on it (10 off before), jumps 32 to 17, and the torso 63 clips
  to 67, 3.1 to 4.9 deep in all but one (7.1). Records: the gun keeps its FormID and so
  does its barrel part; its receiver, grip and sights copies (`0251F150`, `02E81062`,
  `028C8E5E`) go, and its two Anims keywords are other ones. A saved copy of the gun
  loses those three parts. The four Tesla chain effects (nobody holds them) stay on
  the laser gun, 19 clips each.
- Left hand 3.6 to 4.2 off (FO4 1.7) on the lever guns, Fallout 3's Hunting Rifle
  and the Tri-beam. The template's hand is measured to its receiver alone.
  Aiming at FO4's own finger gained 0.3 and was dropped.
- Crosshair covered: cameras, binoculars, Gauss and laser rifles in a sprint, the
  big melee weapons and gauntlets in a bash or stagger. Tall or long weapons, and
  the pictures look right. The straight razor and bladed gauntlets are small or
  long where FO4's weapon is not.
- The .357's wobble clip: sights 1.2 off.

### <a id="first-person-limits"></a>Limits

No additive layers (recoil, sway, sneak offset), no blend of the charge clips'
parts, no near plane. Textures are drawn only from folders that have them.

## <a id="melee"></a>Melee and unarmed

**Code:** `fo4_import/app/hold/melee.py`. The window lists them with the guns;
`--report --kind melee` checks only them (`--kind guns` only guns).

```bash
py -3.14 -m fo4_import.app.hold --report --kind melee --workers 12   # 35 s for New Vegas
```

They are the WEAPs of `DNAM.FalloutAnimType` 0 to 2 (hand to hand, one-handed,
two-handed) a build copies an FO4 weapon for, unplayable ones counted. Ours is
FNV's mesh converted as the build does ([fists](fo4_spikes.md#spike-4-fists)
too), or FO4's own weapon when there is none or the chart only takes its stats; FO4's is the copied weapon with its default parts. FO4's is
drawn in the clips its own entry names (`1HM`, `1HMShort`, `2HM`, `H2H`,
`BoxingGlove` under `Actors\Character\Animations`), ours in the same with
[FNV's clips](fo4_combat_feel.md#attack-clips) in the places they take. The weapon hangs from the `Weapon` bone: there is no
`WPNAssemblyPose`, and the ready clip is `idle`.

A hand off the weapon and the weapon in the torso are measured as
[for guns](#measures). Targets, reach and jumps are not. One more warning, **roll**, in the ready clip
(not for fists, which are posed on the hand):

- The direction the right hand points about the weapon's length (wrist to
  middle finger, in the `Weapon` bone's frame), in FNV's hold animation
  (`1hmaim.kf`, `2hmaim.kf`) and in FO4's clip. Over 30 degrees apart, the
  weapon is turned in the hand.
- Flagged only when it shows: the mesh so turned lies over 0.5 units (mean)
  off itself. A bat or pipe looks the same turned; so do some thin blades
  (the combat knife), whose edge still faces the wrong way.

### <a id="fist-graph"></a>FO4's fist graph

`Knuckles`, `PowerFist`, `DeathclawGauntlet` and `BoxingGlove` play under
`PowerFistWrappingBehavior.hkx`: `MeleeBehavior` with a `BSBoneSwitchGenerator`
taking some bones from `BoxingGlove\PowerFistRightHandBlend` (one pose). They are
bound to `PowerFistCharacterProperty` of `RaiderCharacter.hkx` (the human
character): `RArm_Hand`, all right fingers, `Weapon` and its children, the IK
targets and `AnimObjectR1` to `R3`. The viewer holds them so. In the clips alone
the `Weapon` bone turns in the hand (to 119 degrees) in 43 of 149: sneaking,
jumps, relaxed walks; knuckles had 9 clips with the hand off, gauntlets and power
fists 1 to 5 in the torso, none in the game. Our
[fist meshes](fo4_spikes.md#spike-4-fists) are made in that pose.

### <a id="melee-first-run"></a>Before and after (2026-11-30, not built)

As an NPC, male, 135 clips a weapon (149 unarmed). After counts 14 more weapons
(fists with no `MODL`).

| | Weapons | Flagged | Roll |
|---|---|---|---|
| New Vegas, before | 71 | 37 | 31 |
| New Vegas, after | 80 | 15 | 0 |
| Fallout 3, before | 46 | 20 | 12 |
| Fallout 3, after | 51 | 14 | 0 |

No fist is flagged. Most still flagged are off in 1 to 3 clips. Clips flagged: Thermic Lance 87 to
12, Chainsaw 15 to 0, Shishkebab 9 to 1.

Found and fixed:

- **Every FNV melee mesh was turned 173 (one-handed) or 174 degrees
  (two-handed) in the hand.** FNV's wrist is at -X of the weapon with the
  fingers toward +X, FO4's the reverse. So edges, axe heads and hooks faced
  backward ([turned half round now](fo4_spikes.md#spike-4-melee)): machetes, cleavers, fire axe, hatchet, Ripper, tire iron, nail
  boards, shovel, golf clubs, swords. The same at each place along the length
  (one-handed -0.7 FNV, 0.6 FO4).
- **Unarmed weapons showed FO4's brass knuckles**, not their own mesh: the 26
  on `Knuckles` (21 New Vegas, 5 Fallout 3; power fists, ballistic fist, zap
  glove, displacer glove). The chart's `hand_to_hand` rule took stats only;
  they [show FNV's now](fo4_spikes.md#spike-4-fists).
- **The Shishkebab's fuel tank hung at the hand.** Its mesh has a `Backpack`
  part FNV puts on `Bip01 Spine2`; the build took that part off guns only.

Still flagged:

- <a id="thermic-lance"></a>**Thermic Lance**, on the `BaseballBat`: 12 clips, left
  as they are. In the ready clip the right hand is 2.4 from it, in FNV's own hold
  2.6. FO4's relaxed two-handed walks (8 clips) slide the right hand to 22.9 along
  it, where the shaft bends off its axis (3.6 to 4.7 off); 2 relaxed turns use one hand. Its 51
  units behind the hand brush the torso in a recoil and a dodge (5.4, 5.1). The
  other two-handed bases are no better (Sledgehammer 15, SuperSledge 16, PoolCue
  10, Board 11; each adds the block to the torso or hand flags); those with
  none (PipeWrench, TireIron, the swords) hold it in one hand, FNV in two. FNV's
  own clips fixed it ([below](#melee-fnv-clips)).
- Torso: sledgehammers, super sledges and pool cues in 1 to 3 clips each (jumps
  and landings; a longer shaft than the bat's). The Behemoth's hydrant is a giant's, on a
  human body here.

### <a id="melee-fnv-clips"></a>On FNV's own clips (2026-12-27, not built)

A few weapons of each kind on [FNV's melee clips](fo4_combat_feel.md#attack-clips),
clips flagged:

| Weapon | NPC, of 135 (149 unarmed) | First person, of 24 (22 unarmed) |
|---|---|---|
| New Vegas: switchblade, tire iron | 0, 0 | 3, 3 |
| New Vegas: baseball bat, Thermic Lance | 1, 2 | 5, 12 |
| New Vegas: brass knuckles, power fist, deathclaw gauntlet | 0, 0, 0 | 1, 2, 5 |
| Fallout 3: combat knife, lead pipe | 0, 0 | 3, 3 |
| Fallout 3: baseball bat, sledgehammer | 1, 2 | 6, 3 |
| Fallout 3: brass knuckles, power fist, deathclaw gauntlet | 0, 0, 0 | 1, 3, 5 |

- Third person: only the weapon brushing the torso (3.5 to 5.2) in a jump, dodge
  or sprint.
- First person, most are the weapon off screen in a swing's first frame, the only
  one checked: FNV's swings start wound up out of view and cross it a few frames
  later, FO4's start from the ready pose. Drawn frame by frame, they do.
- The bat's left hand is 3.3 from it in the first-person idle and run (FO4's 0.9):
  not looked at in the game.
- The first frame hides what a later one shows: the hands opening on a
  two-handed weapon in every first-person swing was seen only frame by frame
  ([fixed](fo4_combat_feel.md#attack-clips)).

### <a id="melee-limits"></a>Limits

- The left hand is drawn where the clip puts it. The melee graphs set
  `LeftHandIKOn` only by a `BSIsActiveModifier`, have no IK modifier, and the
  target sits at the `Weapon` bone's origin, so the IK is taken as off; not
  checked in the game.
