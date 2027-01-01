# Weapons with no rule: an automatic route

Status: BUILT, not played

**Code:** `fo4_import/spike/weapon_routes.py`, `fo4_import/spike/weapon_checks.py`,
`fo4_import/havok/gun_view.py`, `Equipment._weapon_route` (`spike/equipment.py`),
`gun_choice.paced`, `projectiles.kind_of`, `data/replacements.json` `_rules.weapon`,
`data/projectiles.json` `kinds`.

A modded weapon used to convert only if the hand table named it, or if it was
a melee weapon or a gun the build could place on a Fallout 4 template. Nobody
looks at the result, so the conversion picks a safe route itself, checks what it
made, and says what it did. This is the weapon counterpart of
[the creature routes](fo4_auto_rig_plan.md#order).

## <a id="today"></a>What happened before

1. The hand table (`replacements.json` `weapon`, by source EditorID).
2. The melee rule for animation types 0–2 (`_rules.melee`, now read as
   `_rules.weapon` with a `DEPRECATED` warning).
3. An automatic gun for animation types 3–9 with a model (`spike/gun_choice.py`).
4. Otherwise skipped (`item skipped (WEAP)`): guns with no model, guns no
   template matched, thrown weapons and mines the table left out.

## <a id="census"></a>Census (2026-11-26)

Each plugin's own WEAP records, by the route the old code gave them:

| Plugin | Own | Hand table | Melee rule | Automatic gun | Gun, no model (skipped) | Thrown/mine, no entry (skipped) |
|---|---|---|---|---|---|---|
| Fallout3.esm | 160 | 89 | 47 | 0 | 23 | 1 (`LibertyPrimeWeapBomb`) |
| Anchorage.esm | 44 | 0 | 11 | 26 | 3 (chimera guns) | 4 |
| BrokenSteel.esm | 25 | 2 | 2 | 17 | 2 (turrets) | 2 |
| PointLookout.esm | 23 | 0 | 12 | 7 | 1 | 3 |
| ThePitt.esm | 10 | 0 | 5 | 5 | 0 | 0 |

## <a id="principle"></a>The rule: gameplay from the source, looks from the template

| From the source WEAP and its PROJ | Where |
|---|---|
| damage, crit, AP cost, clip size, ammo, min spread, range | already |
| projectile count, speed, gravity, explosion damage and radius | projectile copies |
| semi-automatic fire rate | [fire rate](#fire-rate) |
| the projectile's kind, for one not listed | [projectiles](#projectiles) |

The template supplies the mesh (when not the source's own), animations, sounds
the source lacks, impact data and the projectile's look.

## <a id="order"></a>The route, in order

Each weapon takes the first route that works (`WeaponRoutes`):

1. **Its hand entry.**
2. **A listed weapon with the same model path** (`Model.MODL`, any case or
   slash), from the plugin's and its masters' WEAP records: that weapon's entry.
   Mods mostly add variants (new stats, a texture, a unique name).
3. **Its own mesh on the automatic template** (`gun_choice`; a
   [heavy gun](#heavy) on the Flamer or Missile Launcher). A rifle its arms hide
   is held as on the Assault Rifle instead ([checks](#checks)).
4. **That template's own mesh** (`stats`), only for a gun that fires and has no
   muzzle.
5. **The stand-in of its animation type** (`_rules.weapon`, all 14 types) for
   anything else: a gun with no model, a gun no template takes, a thrown weapon
   or mine with no entry. Unarmed, guns, grenades and mines stand in as
   `stats`; one- and two-handed melee and thrown weapons keep `fnv` (their own
   mesh on the tire iron, bat or grenade).

One kind goes in no inventory: a creature's modelless attack gear (FNV
Non-Playable or Embedded, no model: turret lasers, robot guns, ED-E's zap gun;
28 in FalloutNV.esm). The creature fights with its stand-in's own gear. A
playable stand-in would be carried by an armed creature (`Creatures._carried`
keeps its guns) and dropped as loot; the first FNV build made all 28. Scripts
and form lists get a [copy of their own](#creature-gear).

Each route is counted as `weapon route (<route>)`.

## <a id="creature-gear"></a>Built-in weapons scripts name (#341, not played)

Leaving attack gear out left every script that names it with an empty property:
`Cannot remove None from a container` each time `VNPCFollowersQuestSCRIPT`
counted ED-E's zap gun, and no shot at all where a script fires one. The
scripts of the games and their DLC that do more with one than add it to a list:

| Weapon | Script use |
|---|---|
| `EDEZapGun`, `EDEZapGunUpgrade` (FNV) | counted and given to ED-E by 3 scripts |
| `ARCHIMEDESI` (FNV) | `UseWeapon` by a hidden turret at Helios One |
| `LibertyPrimeLaser` (FO3) | 9 `UseWeapon` calls on the march to the Memorial |
| `Turret03Laser2HR` (FO3) | `UseWeapon` by a Raven Rock turret |
| `NVDLC04WeapEDEUnlockZapper`, `NVDLC04WeapEDEArcWelder` | 5 `UseWeapon` calls by ED-E at locks and consoles |
| `NVDLC03SonicBark` | `FireWeapon` by the X-8 cave dog |
| `DLC04MuckLobber` | `FireWeapon` by Point Lookout's muck launchers |
| 9 Mothership Zeta ship lasers and death rays | 17 `FireWeapon` lines, the ship battle's shots |

`spike/creature_gear.py` builds each one a script or a form list reaches as a
Fallout4.esm creature gun's copy, its id hashed from the source FormID: non-playable,
as all of vanilla's are (`WeapEyebot`, the turret guns, `OxygenTankTrap`, which a
script fires too), the source's damage, range and rate, its own projectile as
the FNAM override, the template's ammunition, none of its parts (vanilla's
`LibertyPrimeLaser` lists unused laser musket ones, no set marked default).

- **Which gun:** the one its first carrier's stand-in fights with (`WeapEyebot`
  for ED-E, `LibertyPrimeLaser` for Liberty Prime), as a race equips only into
  its own slots; else its animation type's (`GUNS`); FO4's bare hands for one
  with no projectile.
- **No inventory takes one.** `Items.item` still answers None, so creatures,
  leveled lists and containers are as before; `Items.form` (script properties
  and form lists) gives the copy.
- **`UseWeapon`** needs the actor to have the weapon. FNV's creature carries
  it, our stand-in does not, so the [script-package quest](fo4_pipeline.md#script-packages)
  lists it (`GunPackages`, `Guns`) and `TES4Polyfill.UseWeapon` gives it to the
  actor first. It stays with the actor, as in FNV. The first version had the
  weapon on the package's own script and gave nothing: Fallout 4 attaches a
  package's script only while one of its fragments runs, so a cast to it is
  None (Liberty Prime ran the package without the laser; in about 2,800 traced
  packages none shows a script).
- **When:** the copies are written at the start of `build_finish.finish`, once
  the creatures are known, before the sounds, meshes and closing records.

**A weapon worn on the hand is not attack gear.** Three Honest Hearts gauntlets
(the White Legs' two poisoned ones and Waking Cloud's) have no model of their
own, only the biped model list (BIPL) a fist weapon is worn by, so they were
left out too: the bone breakers' weapon list and Waking Cloud lacked them. They
take the hand-to-hand rule now, as every other gauntlet does.

## <a id="heavy"></a>Heavy guns

FNV has two holds for heavy guns: by a handle on top (animation type 8, the
minigun's) and on the shoulder (type 9, the missile launcher's). The nearest
layout ignored that and put Esther on the 10mm, Broken Steel's Tesla Cannon
on the Laser Gun, the Red Glare on the Assault Rifle, the K9000 on the pipe gun
and Zeta's drone cannon on the Railway Rifle. `heavy_gun` picks what the hand
table picks for the games' own: type 8 goes on the Flamer (18 of the table's 20),
type 9 on the Missile Launcher (all 9), and an automatic type 9 on the Flamer,
as the Missile Launcher fires one shot at a time.

The pose is FNV's own motion on any FO4 gun (pictures on three templates are the
same); what the FO4 gun decides is the kind of weapon the game and its perks see,
the sounds and parts it brings, and how it reloads.

**Esther's plate covers the crosshair** at the hip. It does in FNV too: its own
clips (`2hlaim`, `2hlattackright`) put the same part (`Object01`) on the middle
of the screen.

## <a id="muzzle"></a>The muzzle's other names

FO4 fires from `ProjectileNode`. Some FNV meshes spell it `##ProjectileNode` (the
gatling lasers) or `ProjectileNode_RHandLaser` (Zeta's droid). `gun.fnv_nodes`
takes those when the plain one is missing. Only a gun that fires needs one: the
two detonators have no projectile, and keep their own mesh now.

## <a id="frames"></a>Flickers drawn whole

Zeta's drone cannons (`dlc05blastergun.nif`, `dlc05droidcannonnonplayer.nif`)
draw their electricity as a flipbook: 189 rings, each with its own looping
visibility track, so FNV shows a few at a time. A converted gun is a still mesh
and showed them all. `gun.later_frames` finds the ones that start hidden, and
the gun is made without them; the still frame left is what FNV shows first.
Visibility tracks that play once belong to the gun's animations and are left
alone. Of 419 weapon meshes, only those two have looping ones.

## <a id="checks"></a>Checks that stand in for looking

Every gun on its own mesh is measured before anything is written
(`WeaponChecks`), the hand table's too (reported only).

| Check | Measured by | When it fails |
|---|---|---|
| muzzle | `ProjectileNode` among the FNV mesh's nodes, under [any of its names](#muzzle) | a gun that fires takes its template's own mesh: its shots would leave from the template's muzzle |
| arms | the share of the screen FO4's arms hide in the converted `WPNIdleSighted`, the camera lift applied, the gun in front of them left out (`gun_view.Arms.cover`; `tools/nif/gun_quick_convert.py` reports it too) | a rifle over `ARMS_LIMIT` (10%) keeps its mesh and is held as on the Assault Rifle, if that hides less |
| clips | whether its clips converted | reported (`clips=template`) |

**Why a rifle no longer loses its mesh.** The first check counted how much of the
right hand was in view, wherever it was, and a gun over the limit was replaced by
Fallout 4's gun. So the silenced .22 SMG, the riot shotgun and the marksman carbine
turned into pipe guns and assault rifles. But only the hold was wrong, and the hold
comes from the template: the same gun built on the Assault Rifle keeps the arms
out of the way. Its layout fits less well, which only moves where the hands grip.

The limit comes from played guns: the rifles kept measure 3–9%, the bad ones 31%.
A pistol is aimed over the hand (11–23%) and a built-in magnified scope draws over
everything, so those are reported and never fail.

**Census (every export on disk, 688 guns, offline, 2026-12-27).** Every gun
with a mesh keeps it but one, a fireball `Master Build` fires with no muzzle (its
three dummies have no gun mesh at all). None falls back to `arms in view`, and none
plays the template's clips. Beside `Master Build`, YUP and JSawyer:

| Change from the built plugins | Guns |
|---|---|
| Fallout 4's mesh to their own, nearest hold | 39 |
| Fallout 4's mesh to their own, Assault Rifle's hold (now 2–8%) | 30 |
| a type stand-in to their own mesh | 5 |
| own mesh, moved to the right [heavy gun](#heavy) | 10 |

The hand table's guns are not moved: its highest rifles are the unique Varmint
Rifle (13%) and the BB guns (11%).

## <a id="template-leaks"></a>What the template keeps to itself (#474, #495)

A gun starts as a copy of a Fallout 4 gun, and four things came along that were
that gun's own:

- **`FeaturedItem`**, the keyword that makes picking an item up open the full
  screen inspect view. Ten vanilla weapons have it (the Deliverer, Alien Blaster,
  Junk Jet, Broadsider and Cryolator among them), so 13 converted guns (and 3 of
  YUP's copies) opened it every time. `Equipment._write_weapon` drops it from every
  weapon.
- **The template's object effect (`EITM`)**: the Flamer's burn and the Railway
  Rifle's stagger, on 24 guns that do neither in FO3 or FNV. A gun on its own
  mesh drops it (`OWN_GUN_DROPPED`); its own FNV effect is still added
  (`_hit_effect`), so FNV's flamers burn by FNV's.
- **The NPC Add Ammo List (`LNAM`; #495, in code, not built).** A living actor
  given a weapon also gets a roll of its list (`AddCalcedObjectToInventoryFunctor`,
  0x1404279d0 in the 2019 PC symbols). FO3 and FNV put ammo in the actor's own
  items, so whoever carried one of 112 of FalloutNV.esm's 267 guns, or 65 of
  Fallout3.esm's 153, also had Fallout 4 ammo no converted gun loads. A gun that
  loads converted ammo drops the list (`left_behind`); one still on its template's
  ammo (a robot's or turret's) keeps it.
- **A part's ammo.** 11 vanilla parts set the gun's ammo and that list
  (`Ammo` 61, `NPCAmmoList` 75). One is on a converted gun by default: the Alien
  Blaster's magazine, so both games' Alien Blaster and FO3's Firelance loaded
  Fallout 4's alien cells and not their own alien power cells. Such a part is now a
  copy without the two properties (`Guns.own_parts`), as one setting the projectile
  already was. New records, no FormID moves.

## <a id="projectiles"></a>Projectiles by kind

A source projectile not in `projectiles.json` `map` takes the stand-in of its
kind (`kind_of`): FNV `DATA.Type` (missile, lobber, beam, flame; continuous beam
counts as beam), a missile with Hitscan as a bullet, an explosive lobber with a
trigger distance or the `Detonates` flag as a mine, and the Explosion flag
choosing the explosive stand-in. Counted as `projectile by kind, <kind>`.

## <a id="fire-rate"></a>Fire rate

FNV's `DNAM.ShotsPerSec` (xEdit "Attack Shots/Sec") is the gun's real rate:
12.0 for the automatic carbine, 3.125 for the 9mm, 0.448 for the anti-materiel
rifle. The GECK computes it from the attack animation and its multiplier.

Fallout 4's rate, from `Fallout4.exe` (the Pip-Boy rate at `0x4796d0` is
`fDispRoFMult` 10 × shots a second; it matched the wiki's figures for nine guns
and three receivers):

- semi-automatic: Speed / Attack Delay;
- automatic: `fDispRoFShotsPerFile` 20 × Speed / attack seconds. The game
  measures the attack seconds from the behavior graph at load (`0x47ee50`), not
  from the record;
- bolt action: 1 / (bolt clip / Speed + attack seconds).

`gun_choice.paced` sets a semi-automatic gun's Attack Delay to Speed /
ShotsPerSec, counted as `guns paced to FNV fire rate`. Automatic guns and
bolt-action copies keep the template's rate:

- an automatic receiver OMOD sets Speed itself (10mm, SMG and pipe gun to 1.4,
  assault rifle to 1.25), so the WEAP's Speed is ignored;
- that the real automatic rate follows the `WeaponFire` events in the loop is
  inferred, not measured.

## <a id="report"></a>The report

Every build writes `<plugin>.weapons.tsv` beside the plugin in its build
records: EditorID, FormID, route, target, why it dropped a step, and each
check's value. Sort by route to find the drops and stand-ins, then promote any
fix to a hand entry.

First builds (2026-11-26), routes per plugin's own weapons:

| Plugin | Hand table | Hand table, own mesh | Same model | Own mesh | Template mesh | Type rule | Attack gear left out | Paced |
|---|---|---|---|---|---|---|---|---|
| FalloutNV.esm | 67 | 49 | 7 | 20 | 7 | 72 | 32 | 65 |
| Fallout3.esm | 56 | 29 | 7 | 0 | 0 | 38 | 19 | 41 |

Those 7 template-mesh guns keep [their own mesh](#checks) since 2026-12-27.
Fallout 3's only new weapon is `LibertyPrimeWeapBomb` (thrown, on the frag
grenade).

Routes on their own mesh read `own mesh`, `own mesh, clear hold` (moved to the
Assault Rifle's hold) or `own mesh, arms in view` (no hold cleared them).

## <a id="later"></a>Later: an automatic firing test

The autoplay harness ([autoplay](../plans/fo4_autoplay.md)) could equip each new weapon
in a test cell, fire it once, and log that a projectile spawned and the ammo
count dropped.

## <a id="saves"></a>FormIDs and saves

Weapons keep their ids from their source FormIDs (`tests/test_fo4_weapon_ids.py`).
A weapon that changes route changes its record's contents, not its id. A weapon
that starts converting gets an id no save can hold. A part copy's id is its gun and
its slot, so no id moves when a gun changes template; a slot the new template lacks
loses its copy (26 for the 10 re-templated heavy guns, 7 new), and a saved gun
drops that part.

## <a id="open"></a>Open questions

- **Automatic fire rate.** Count the `WeaponFire` events in vanilla's automatic
  loop, then write Speed on the receiver OMOD the copy attaches.
- **Grip and on-screen checks**, with limits from played guns. The [hold viewer](fo4_gun_hold_viewer.md#when) measures both.
- **NPCs' ammunition.** 355 guns keep the template's "NPC Add Ammo List" (`LNAM`).
- **Damage-per-second check**, once both rates are carried over.
- **Same assets by bytes.** Mods that copy a vanilla model under a new path.

## <a id="steps"></a>Build order

Built: route logging and the report, the stand-ins by type, the same-model
route, the checks with the drop to the template's mesh, semi-automatic fire
rate, projectiles by kind. Left: the [open](#open) items and the firing test.
