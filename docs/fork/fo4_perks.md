# FNV perks on Fallout 4

**Status:** census done 2026-10-20; PERK records (step 2), the level-up list (step 3) and real `HasPerk` (step 4) built 2026-10-20/21, not played; skill gates built 2026-10-21, teammate perks 2026-10-22, stat abilities 2026-10-29, not played (played so far: Companion Suite out of the perk list 2026-10-22, the nightstalkers' script ability 2026-10-27). Next: the play-test (step 5).

Before step 2 no FNV perk converted. The level-up menu's perk list (`FNV_Perks` in
LevelUpMenuEx's ini, replaced by [our own menu](fo4_level_up_plan.md) since 2026-11-12) was empty, FO4's perk chart is off, the 10 traits were
perks with a name and description only, and every `HasPerk` condition counted
as false, so perk-gated dialogue never showed and consumable effects that need
a perk were left out ([character menus](fo4_spikes.md#spike-2-vcg01)).

## <a id="plan"></a>Plan

1. **Census** (below): FNV's perk effects against FO4's entry points.
2. **PERK records**: FNV's perks on their own FormIDs, with ranks, level and
   skill requirements, and the effects the census maps; abilities and quest
   stage effects carried over.
3. **The menus**: `FNV_Perks` filled (requirements, ranks, a perk every
   other level as FNV), and the traits' effects.
4. **Tests of perks**: `HasPerk` real in dialogue, recipes, idles and
   scripts, and the consumable effects left out for it brought back.
5. **Play-test** in the region: take a perk at a level-up, see a line it
   gates (Lady Killer, Confirmed Bachelor), and a trait's effect.

## <a id="records"></a>PERK records (step 2)

`fo4_import/spike/perks.py`. Every FNV perk keeps its FormID, name,
description, minimum level, playable and hidden flags, and its requirements
(the perk's conditions, through the dialogue condition converter).

- **Ranks.** FO4 chains ranks as separate records (NNAM: vanilla's
  `QuickHands01` → `QuickHands02`, each carrying the chain's rank count),
  and an actor keeps every rank taken. FNV keeps ranks in one record, and
  only the current rank's effects apply: Swift Learner is ×1.1, ×1.2, ×1.3
  and Toughness +3 then +6, Action Boy's abilities +15 then +30 AP. So
  each FNV rank is its own record (FNV's FormID for the first), and an
  earlier rank's effects carry one more condition, `HasPerk <next rank> ==
  0`: on the owner tab of an entry point, on each effect of an ability.
- **Entry points** keep FNV's function, value and condition tabs (both
  games' tab 0 is the perk owner, then weapon and target). FO4's tab count
  per entry point is read from Fallout4.esm's perks; one vanilla never uses
  takes the owner tab only. An effect testing a tab FO4's entry point lacks
  (FNV's To Hit Chance has weapon and target tabs, FO4's Mod VATS Hit
  Chance only the owner) is left out, counted.
- **Vanilla effects.** Computer Whiz, Paralyzing Palm, Concentrated Fire
  and Grim Reaper's Sprint carry the effect of `Hacker04`,
  `IronFist05`, `ConcentratedFire01` and `GrimReaperSprint01` on the same
  FO4 entry point, conditions and value included.
- **Abilities** become FO4 abilities (SPEL, `AbPerkQuickHands`'s type):
  each FNV effect on vanilla's constant effect of the same FO4 actor value
  and kind (`AbFortify*`/`AbReduce*`/`abRestore*`, by the Detrimental 0x4
  and Recover 0x2 flags both games use), or a copy of `AbFortifyStrength`,
  `AbReduceCarryWeight` or `abRestoreHealth` on it. An effect without
  Recover changes the value every second (FNV's `Regen`, the limb
  restores, `GhoulRadHeal`; FO4's `abRestoreHealth`); until 2026-10-27
  those became permanent raises.
- <a id="ability-scripts"></a>**An ability's script effect** is
  `script_effects`' constant script effect beside the others
  (`Perks.constant_effect`), its conditions kept. Before
  ([#898](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/898), not built or
  played) it was left out, so these perks did nothing, or half: the Monocyte
  Breeder implant, Rad Absorption, Nerves of Steel, Nuclear Anomaly, Solar
  Powered's healing, Old World Blues' Skilled (only its experience loss) and
  Atomic!'s message, YUP's Thought You Died. Zeta's aliens get their shield's
  shimmer the same way. 13 abilities in 32 exports. One ability is one record:
  a script's spell property and a perk share it (`ScriptEffects.made`).
- <a id="bloody-mess"></a>**Bloody Mess** is an actor value the engine makes
  itself, 0x2ED, with no record in Fallout4.esm: Fallout4.exe names its actor
  values from 0x2BC up (0x6fd272), and vanilla's `PerksQuest` stage 300 sets it
  to 1 for `BloodyMessPerk01`. FNV's ability effect raises it by 1; it was left
  out before, so only the 5 % damage worked
  ([what it does](../reference/fallout_injury.md)).
- <a id="actor-abilities"></a>**Actors' abilities** (FNV creatures' and,
  since 2026-12-31, people's actor effect lists, from the template with Use
  Actor Effect List 0x8) convert the same way (`Perks.actor_abilities`): the
  NPC's spell list (`SPCT`, `SPLO` after `RNAM`)
  gets the ability's FNV FormID at once, and the record is written with
  the perks, when its conditions' form map exists. FalloutNV.esm's
  creatures carry 38 spells, all abilities: resistances (Rad, Poison and
  Fire Immunity at FNV's number, as Rad-X), Damage Resistance, crit
  chance, water breathing, regeneration. Damage Threshold is FO4's DamageResist
  ([why](fo4_pipeline.md#damage-threshold)), crit chance a helper actor value.
  Every ability effect of both games converts (checked 2027-01-01) but the
  instant deaths of the last Hardcore and radiation stages, two radio
  broadcasts and the Pip-Boy light, which other parts of the build stand for.
  A script-effect ability (the glow, `GlowingOneGlowSpell`) is
  `script_effects`' constant script effect (`Perks.ability` falls back to
  it). FNV's `GetRadiationLevel` condition asks whether the actor stands in
  radiation ([how](fo4_pipeline.md#radiation-level)), so the ghouls'
  `GhoulRadHeal` (heal while in it, burning the rads off) keeps its two
  effects.
  **People's** lists were not read before
  ([#881](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/881), not built or
  played): 170 of FalloutNV's 3,816 people have abilities (Toughness 102,
  Finesse 61, a veteran ranger's +30 damage resistance 50, the ghouls'
  healing 13) and 78 of Fallout3's 1,647 (the ghouls 67, doctors' Medicine
  8). The engine casts only spells of type Ability from the list (`CastSpellOnCaster`,
  0x815600), so the rest stay out: `Ruthless` (19 legionaries),
  `ParalyzingPalm`, and `LegionExplorerAura` and `SporeCarrierRegen`, which
  the game's own scripts cast.
- <a id="script-abilities"></a>**Abilities a script adds** (a Spell
  property naming an FNV ability, `Perks.named_ability`, after
  `script_effects` for script-effect spells) convert the same way. FNV's
  Chameleon effect `StealthBoyInvis` has no FO4 actor value; it becomes
  `AssaultronStealthEFFECT` (`CONSTANT_EFFECTS`), Fallout4.esm's constant
  Chameleon effect behind `assaultronStealthSpell`, vanilla's NPC cloak
  ability (the other constant one, `ChameleonEffectArmorMod`, carries the
  armor's script). FO4 reads its magnitude as a stealth percentage and
  only 100 hides fully (read in Fallout4.exe), while FNV hides fully at
  any magnitude, so any magnitude above 0 is written as 100
  (`consumable_effects.fo4_magnitude`, the Stealth Boy item too;
  [D54](fo4_found_differences.md#d54)). So Jacobstown's
  nightstalkers (`JacobstownNightstalkerScript`) get
  `StealthBoyInvisibilitySpell` again, cloaked with Sneak +100 until
  hit (played 2026-10-27); before then its property was empty.
- **Quest stages** stay quest stage effects, on a quest the build has.
  FNV stores the stage as one byte with `0xCD` fill above it (the export
  reads Scrounger's as 0xCD46; Generic's stage is 70, and Intense
  Training's 0xCD65 to 0xCD6E are Generic's 101 to 110), so the low byte
  is the stage.
- **FNV type tests**: keyword tests ([type tests](#type-tests)).
- **Shared fixes.** `GetPermanentActorValue` is FO4's `GetPermanentValue`
  (it carries 99 of the requirements: 74 perks' requirements failed
  before); FNV's `RadResist` is FO4's `RadResistExposure` (0x2EA), as the
  consumables already map Rad-X.

**Built 2026-10-20** (Goodsprings to Primm region, not played): 207 PERK
records (176 perks, 31 later ranks), 41 ability spells, 25 copied constant
effects; 0 FormIDs from counted keys; FO4Edit's check clean.
Requirements convert for 175 of 176 perks. The 35 effects on FNV's type
tests convert since the [type tests](#type-tests) (34; one more now fails
on another condition): 79 weapons and 21 creatures carry the keywords, and
no condition in the plugin uses the three functions. Left out: 10
effects on other conditions, 3 on tabs FO4 lacks, 2 quest stage
effects on quests outside the build, and the entry points with no
counterpart or still to design ([census](#census)); ability effects on
crit chance (5, FO4 has no actor value: its crit chance is an entry
point), Damage Threshold (1) and the script effects (5; they convert
[since 2026-12-31](#ability-scripts)).

## <a id="hasperk"></a>The level-up list and HasPerk (steps 3 and 4)

- **Level-up list.** Since 2026-11-12 our own level-up menu lists the perks
  and LevelUpMenuEx is dropped; a build deletes the INI below
  ([level-up](fo4_level_up_plan.md#dropped)). Before that: LevelUpMenuEx read `FNV_Perks` (the PRKF INI's
  `PerksList`) and, per perk, its rank count, required level and next rank
  (its strings: `numranks`, `reqlevel`, `ranksInfo`; ownership through
  `GetPerkRank`), so FO4's rank chains fit it as they are. The list holds
  FNV's playable perks that are not traits or hidden, first ranks only,
  by level then name: 91 (`perks.Perks.playable`). Traits stay on
  `FNV_Traits`. A perk point comes every `LevelsPerPerk` levels (FNV: 2)
  from `F3NV_CharacterRules`; the INI's own `PPPerLevel` stays 0.
- **HasPerk.** FNV's HasPerk holds at any rank, and an FO4 actor keeps
  every rank of a chain, so an FNV perk is its first-rank record
  everywhere (`Perks.form_map`):
  - dialogue, idle and perk conditions (the condition form map): the 32
    region lines blocked on `HasPerk` now pass it (8 build; the rest stop
    on other conditions);
  - recipes (`crafting._condition`): the 17 perk-gated recipes, Vigilant
    Recycler, Hand Loader and Nuka Chemist, were skipped and now build;
  - consumable effects (`consumable_effects`): 129 effect tests in the
    region. Before, an effect needing a perk was dropped and one needing
    a perk's absence ran for everyone;
  - converted scripts' `Perk` properties fill by FNV EditorID
    (`Perks.named`; `WildWasteland` alone in 13 scripts).

## <a id="type-tests"></a>Weapon and creature type tests

`fo4_import/spike/type_tests.py`. Three FNV condition functions test
data FO4's records do not carry: `IsWeaponSkillType` (a weapon's skill,
WEAP DNAM +104), `GetWeaponAnimType` (the animation group of FNV's 14
types, DNAM +0) and `GetIsCreatureType` (FNV's 8 creature types, CREA DATA +0; FO4 marks
kinds of actor with `ActorType*` keywords). FO4 still lists all three, so
they converted by name and were never true. FNV uses them in 35 perk
effects, 13 dialogue conditions and 21 idle conditions (2026-10-20
census).

The build stamps a keyword for each on what it converts, from FNV's own
fields (the export omits both, so they are read from the source plugin):
`FNV_WeaponSkill<skill>` and `FNV_WeaponAnim<type>` on every converted
weapon, `FNV_CreatureType<type>` on every converted creature. A test
becomes a keyword test as vanilla writes them (a census of Fallout4.esm's
perks, idles and lines): `HasKeyword` on a perk's weapon or item tab (the
subject is the weapon: vanilla's 67 `WeaponTypeHeavyGun` tests) and on a
creature, `WornHasKeyword` on an actor for the weapon it holds (vanilla's
idles test `WeaponTypePistol` that way). Which perk tabs hold an item comes
from xEdit's FNV table (`wbPERKCondition`: Weapon, Item, Attacker Weapon).

`GetWeaponAnimType` returns the type's animation group, not the type
(fixed 2026-11-30; until then each test hit the type one above): the idles
of both games test 1 for `VATSH2H`, 2 for `VATS1HM`, 3 for `VATS2HM`, 4 for
every `1HP`, 5 for every `2HR`, 6 for every `2HA` and 7 for `2HH`
(`3rdP2HHStimpak`). So 4 is both pistol types and 5 both rifles. Every
perk test of it now converts right: Gunslinger and Run 'n Gun (4), Commando
(5 or 6), Super Slam (below 3, 3) and Unstoppable Force (at most 3). The
order of the groups from 9 up (grenades, mines) is inferred; no test in
either game tells them apart.

A weapon or creature is looked up by its whole FormID, load-order byte
included. Until 2026-12-31 three lookups dropped that byte (these
keywords, the gun's [own spread](fo4_combat_feel.md#base-accuracy) and the
creature's [Combat Skill](fo4_build_next.md#creature-skill)), so a DLC's or
mod's own record found nothing, or the master's record of the same number
([#925](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/925)). Own
weapons marked, before and after: Dead Money 1 and 57 of 57, Old World
Blues 3 and 50 of 50, Point Lookout 0 and 23 of 23, Weapons of the New
Millenia 0 and 52 of 52. Creatures with their Combat Skill: Dead Money 0
and 77 of 77, Old World Blues 1 and 346 of 346, Point Lookout 0 and 66 of
66. Both base games were already right.

An animation group compared by range (`<= 3`, `!= 8`) becomes the OR of the
matching types' keywords, or, when more than half match, the AND of the
others' keywords absent; an AND inside an OR group cannot be written and is
left out. Only the ten types a hand holds count (groups 1 to 8): a grenade or
mine sits in a slot of its own in FO4, never in hand, and its keyword beside a
gun would pass a test of the gun. Our own keywords rather than FO4's `WeaponType*`: they carry
FNV's authored type exactly (an FNV rifle on an FO4 template keeps FNV's
skill), where FO4's keywords describe the template.

<a id="bare-hands"></a>**Bare hands are an Unarmed, hand to hand weapon in FNV**
(since 2026-12-31, [#931](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/931);
not played). `GetWeaponAnimType` (0x5A09B0) answers 1 and `IsWeaponSkillType`
(0x5A0AB0) 1 for Unarmed when nothing is held. Our keywords sit on converted
weapons only, so every perk about unarmed attacks did nothing with fists. A test
of the Unarmed skill or of type 0 now asks FO4's own marks:

- **Of a weapon** (a perk's weapon tab, the hit's weapon): `WeaponTypeUnarmed`
  (0x05240E). It is on FO4's fists, its creatures' attacks and the template of
  every unarmed weapon we convert (32 in FalloutNV.esm, 9 in Fallout3.esm, none
  without it in the DLC and mods but Point Lookout's `DLC04muckLobber`, which
  swamplurks throw). Two creature weapons of FNV's Melee Weapons skill carry it
  as well, ED-E's stun baton and Mister Handy's buzzsaw: the DT bonuses take the
  first skill that fits ([DT bonuses](fo4_pipeline.md#dt-bonuses)).
- **Of an actor:** FO4's `GetWeaponAnimType == 0`. `WornHasKeyword` walks the
  actor's inventory for equipped items (0x507940), and fists are none: the
  engine stands the race's unarmed weapon (race +0x5F8) in for an empty slot
  (0xCD0F80). `GetWeaponAnimType` (0x59F4B0) reads the type of the weapon held
  (WEAP `DNAM` byte 54), 0 for hand to hand and for nothing held; vanilla's
  `MeleeAttackPerkParalyzingPalm` asks it so, and its hand to hand kill moves
  rule out the other weapons instead of asking for the keyword. All 41 marked
  weapons of both games are of type 0.

<a id="always-true"></a>**A test that is always or never true settles** before it
is translated (`conditions.RESULTS`, same date). `GetWeaponAnimType` gives 1 to
8 on FO4, so `!= 0`, `> 0` and `>= 1` always hold and `== 9` never does;
`GetIsCreatureType` and `IsWeaponSkillType` give 0 or 1, so the
`GetIsCreatureType == 6` of Old World Blues' three heart perks never holds, in
New Vegas either. Before, a test that always held stopped its whole effect or
line, like one FO4 cannot make: Honest Hearts' Tribal Wisdom, Ninja with YUP or
the Unofficial Fallout 3 Patch, Super Slam with YUP, JSawyer Ultimate or Agua
Fria, and eight attack shouts in Fallout 3 and Point Lookout.

<a id="blocking"></a>**A blocking target.** `GetAnimAction == 7` (xNVSE's
`ANIM_ACTION_BLOCK`) is FO4's `IsBlocking`, which the game answers from the
actor itself (0x5A2680): Unstoppable Force, left out until 2026-12-31. FO4 has no
counterpart of the other actions; Point Lookout's three lines on 13, an idle a
script plays, stay left out (`IsIdlePlaying` always answers 0).

### <a id="biped-slots"></a>Biped slots (GetEquippedObject)

FNV's `GetEquippedObject <slot>` names one of FNV's 20 biped slots (0
Head, 2 UpperBody, 5 Weapon, 10 Hat, ...). FO4 has no FNV slot numbers:
a converted armor takes its FO4 template's slots, so there is no fixed
table from one to the other. The converter wrote every slot as
`GetEquippedWeapon`, so `GetEquippedObject 0` (the head) read the gun.

The build stamps `FNV_BipedSlot<n>` on every converted armor, one per bit
of its authored `BMDT` biped flags (KSIZ/KWDA after RNAM when the template
has none, as all 456 Fallout4.esm armors with keywords place them). The
converter writes slot 5 as `GetEquippedWeapon()` and any other slot as
`F3NV_Items.EquippedIn(actor, FNV_BipedSlot<n>)`: the first item F4SE's
`GetWornItem` reports in FO4 slots 30-61 that carries the keyword, typed
Armor. The binder makes the keyword on demand for the property, as it
does `FNV_CreatureType*`. Every authored call (FalloutNV.esm, Master
Build, NVWillow, Better Brotherhood) passes a literal slot; a variable
slot is a `;NE:` note reading None.

Limit: an armor the replacements table maps to a vanilla FO4 item
(`"as": "item"`, the Pip-Boy alone by default) is FO4's own record and carries
no slot keyword, so a slot test never finds it.

## <a id="skill-gates"></a>Lock and terminal gates (built 2026-10-21, not yet played)

FNV opens a lock or terminal of level L (0 to 100) only at Lockpick or
Science L or more. FO4 numbers lock levels alike (xEdit: 0 and 25 Novice,
50 Advanced, 75 Expert, 100 Master; vanilla places 0 and 25 freely) and our
build already writes FNV's levels unchanged. FO4 gates the tiers by perk
entry points, not ranks: each Locksmith rank sets Set Player Gate Lockpick
(62) to 1, 2, 3 (Fallout4.esm Locksmith01-03), each Hacker rank Set Player
Gate Hacking (98) the same.

`FNV_SkillGates` (`perks.gate_effects`) is one hidden, unplayable perk of
six entry-point effects: each gate Set Value 1, 2 and 3 on the condition
GetValue(Lockpick or Science) >= 50, 75 and 100 (the helper plugin's skill
actor values), the higher tier at a higher priority so it applies last. The
conditions are read live, so the gate follows the skill (and its buffs) as
it changes. `F3NV_NewGame` gives the player the perk as it starts and on
every load (a save from before it gets it too). FO4's own Locksmith and
Hacker perks are untouched (the FO4 perk chart is off).

FNV's Easy tier (25) needs Lockpick or Science 25, but FO4's Novice tier
has no gate. Those locks run `F3NV_FalloutLock`, which refuses the player
below the skill ([fo4_pipeline.md](fo4_pipeline.md#lock-script)).

The same perk carries the [Force Lock](../reference/fallout_lock_hack_pickpocket.md#force-lock)
choice (`lock_rules.force_lock`, built in code 2026-12-14, not played): an
Activate entry (14) on a lock, with the fragment script `F3NV_ForceLock`.

## <a id="teammate-perks"></a>Teammate perks (companion side built 2026-10-22, not yet played)

FNV's `AddPerk <perk> 1` and `RemovePerk <perk> 1` (the teammates flag) put
a perk on the player's teammate list. FNV applies its entry points to each
active companion, never to the player, and each perk's owner tab names its
companion (`GetIsID`). The flag is on 11 calls in 10 scripts and line
results, on 6 perks:

| Perk | Companion | FNV effect | On FO4 today |
|---|---|---|---|
| Hand of Vengeance | Cass | Guns damage ×1.15 (entry point 0) | Mod Weapon Attack Damage (35) |
| Old Vaquero | Raul | attack speed ×1.33 (43) | left out: no FO4 counterpart ([census](#census)) |
| Causeless Rebel | Veronica | attack speed ×1.3 (43) | left out, as Old Vaquero |
| Bonds of Steel | Veronica | DT +4 (56) | left out when built (2026-10-22); entry 56 has been a DamageResist ability since 2026-10-29 ([stat abilities](#stat-abilities)) |
| Companion Suite | Cass | Shotgun Surgeon's target DT (58), an ability | left out: DT; the ability, as below |
| Calm Heart | Cass (wiki) | an ability: `CalmHeartScript` sets Health base +50 | left out: a script effect, and no companion named |

**How FO4 does it.** FO4 has no teammate flag; a perk acts on its holder
only. Vanilla's Inspirational is the pattern: the player holds
`Inspirational01`, and the companions' NPC records hold
`CompanionInspirational` (PRKR on 9 NPCs), whose entry points test
`PlayerRef.HasPerk(Inspirational0x)`. Neither other option fits: adding the
perk to each follower by script needs a list of followers and a re-add
when one joins, and a player perk's entry points act on the player (the
ability types too).

**What the build does** (`fo4_import/spike/teammates.py`):
- `teammate_edids` reads the flagged calls in the export's scripts and line
  results (SCPT, INFO, QUST). Those perks are the player's, with no
  effects: holding one only switches its companion perk on. They are
  hidden (DATA), since FNV kept them on its teammate list, not the
  player's. Companion Suite showed in the perk list before that
  (played 2026-10-22).
- Each one gets a companion perk, `FNV_<perk>_Teammates` (FormID from
  `PERK <FNV FormID> teammates`, hidden, unplayable). It carries FNV's entry
  points, their owner tab gated first by `GetPlayerTeammate == 1` and
  `PlayerRef.HasPerk(<the FNV perk>) == 1`, so it works only while the
  companion follows, as FNV's. Abilities are left out (counted): FNV never
  applied Companion Suite's (the wiki calls it "a bugged perk with no real
  effects"), and Calm Heart's is a script effect.
- The companions the owner tabs name (`GetIsID == 1`) hold it: PRKZ and
  PRKR on their NPC record (`npcs.with_perks`). A perk naming none (Calm
  Heart) gets no companion perk (counted).
- The converter turns the flagged call into the player's
  `AddPerk`/`RemovePerk`, as without the flag, so a script's
  `Player.HasPerk CalmHeart` reads true too.

Doc Mitchell's exit trigger (`VCG01RemoveDocCarebearModeTriggerSCRIPT`)
runs `Player.AddPerk CompanionSuite 1`. Before 2026-10-21 the player got
its ability (`PerkCompanionSuite` 0015C570: carry weight -75, DR +50, Sneak
+100) and Sneak showed 115. Now the player's Companion Suite has no effects,
so a save that holds it from then is fixed too. FNV's other
`AddPerk CompanionSuite` calls name the companion (`CraigBooneREF.AddPerk`):
the companion holds the effectless perk, as FNV's companions held one that
did nothing.

The region build has no FNV companion that a perk names (Cass, Raul and
Veronica live outside it). Their `GetIsID` cannot convert there, so the
companion perks are written without effects and no NPC holds one.
- **Calm Heart.** The +50 Health is a script effect; it needs Cass named and
  the effect as a Health ability.
- **Attack speed and Damage Threshold.** These entry points come with the
  census's open rows.

## <a id="stat-abilities"></a>Stat abilities (built 2026-10-29, not yet played)

FNV entry points on the holder's own stats have no FO4 entry point; each
becomes an ability, as FO4's own perks do it (`AbPerkQuickHands`). The
perk's effect turns into a spell of one constant effect on the FO4 actor
value, under the effect's owner conditions (`STAT_ENTRIES` in
`fo4_import/spike/perks.py`):

| FNV entry point | FO4 actor value | Multiply Value m becomes |
|---|---|---|
| 37 reload speed (Rapid Reload ×1.25) | ReloadSpeedMult (0x2D3) | (m − 1) × the speed Agility gives ([Agility](fo4_combat_feel.md#agility-speeds)); Quick Hands writes 0.35 |
| 38 draw and holster speed (Quick Draw ×1.5) | the helper's `TES4EquipSpeedMult` (0x849), which F3NV.dll plays | as 37 |
| 39 AP regeneration (Nerves of Steel ×1.2) | ActionPointRate (0x2D8) | (m − 1) × 6 |
| 42 run speed (Travel Light) | SpeedMult | (m − 1) × 100 |
| 44 radiation consumed (Lead Belly) | RadResistIngestion (0x2E9) | −(m − 1) × 100 |
| 43 attack speed (Fast Shot, Slayer) | WeaponSpeedMult (0x312) | m - 1, on a base of 1 ([attack speed](#attack-speed)) |
| 51 fast travel while over-encumbered (Long Haul) | FastTravelOverEncumbered (0x101CB8), as vanilla Strong Back 4 sets it | Set Value as is |
| 56 defender Damage Threshold (Toughness, implants) | DamageResist (FNV DT) | Add Value as is |

A weapon tab on 37, 38 or 43 is asked of the holder, about the weapon in
hand: `GetIsID` of a weapon becomes `GetEquipped`, `IsInList`
`IsWeaponInList` (YUP's Old Vaquero asks two lists and a skill).

An Add Value keeps its value. The AP-rate units are inferred: Action Boy's
+25% writes 1.5, so FO4's base rate is taken as 6. The effect is
Fallout4.esm's own on that value when one exists (`AbFortifyReloadSpeedMult`,
`AbFortifyActionPointRate`); a value with none, given by FormID, is left out
and counted. A DT effect whose weapon tab names weapon skills (Stonewall,
Hit the Deck) raises a helper value per skill
([DT bonuses](fo4_pipeline.md#dt-bonuses)); one that tests the attacker goes
on an entry of its own ([attackers](fo4_pipeline.md#dt-attacker)). A companion perk's stat effects
convert too since 2026-11-30, gated like its entry points. The attacker's DT (58, Piercing
Strike) becomes Mod Target Damage Resistance (37) Add −value, which the DT
hook reads ([damage threshold](fo4_pipeline.md#damage-threshold)).

## <a id="attack-speed"></a>Attack speed (built 2026-11-30, not yet played)

FNV multiplies an attack's animation speed by entry 43's perks
(`actor.cpp`, `FUN_005e58f0(43, ...)`). Fallout4.exe 1.11.240 reads
`WeaponSpeedMult` for the same thing, traced in the exe:

- the actor value is made at `+0x6FAC77` with index 0x56, so form 0x312
  (`+0x6FD272`: index + 0x2BC), kept at +0x290 of the actor value singleton
  (`+0x263440`);
- `ActorWeaponSpeedChannel` (vtable `+0x2569378`, RTTI
  `BSTAnimationGraphDataChannel<Actor, float, ActorWeaponSpeedChannel>`)
  feeds the graph variable `weaponSpeedMult`; its poll `+0xCC3CA0` goes to
  `+0xDF5080`, which takes the equipped weapon and calls `+0x6CB180`;
- `+0x6CB180` returns the actor's WeaponSpeedMult x the weapon's Speed
  (instance +0xC8, form +0x260), polled live and not only at equip, for
  melee and guns alike. A value of 0 or less counts as 1, so the value is
  the **whole** multiplier: +0.2 alone would be a fifth of the speed.

So the player has an ability of WeaponSpeedMult 1 (`FNV_AttackSpeed`,
`combat_feel.attack_speed_base`, given by F3NV_NewGame and on every load) and
each perk adds m - 1 while its weapon test holds on the weapon its holder
has out: WornHasKeyword for a weapon skill, IsWeaponInList (398) for Loose
Cannon's and Old Vaquero's lists, made with the perks. A companion's perk
brings its own base of 1. Two perks at once add (1.3 and 1.05 give 1.35)
where FNV multiplies (1.365). An automatic gun fires at its own rate in FNV
too, so what is left to see in game is only whether FO4's automatic guns
follow the value ([the test](fo4_plan_closing_drift.md#g12)).

FalloutNV.esm's 8 effects convert: Causeless Rebel, Slayer, Loose Cannon,
the Melee challenge perk's 2, Old Vaquero, Trigger Discipline and Fast Shot;
Dead Money's Elijah's Last Words, Old World Blues' Atomic, Lonesome Road's
Rushing Water and Ain't Like That Now too.

## <a id="owner-only"></a>Entry points that ask only their owner (built 2026-12-31, not yet played)

Three of FNV's entry points hand their conditions the weapon, where FO4's
counterpart has the owner's tab alone (the tab counts are in the engine's table),
so an effect testing the weapon was left out. `weapon_stats.owner_tabs`:

- **V.A.T.S. hit chance (8 → 123):** the weapon is the one held, so its skill
  tests are asked of its owner (`WornHasKeyword`): Fast Shot's x0.8 and Trigger
  Discipline's x1.2.
- **A throw's speed (59 → 103) and an explosion's damage (72 → 100):** FO4 tells
  the entry nothing of the weapon, and it is not the one held. The entry covers
  throws alone in FO4 (FNV's every projectile, `projectile.cpp`), and the
  player's explosions. So each source weapon the entry covers, every thrown one
  or every one of the Explosives skill, is put to the effect's tests, and the
  tests go when at least half pass: Loose Cannon's list of thrown weapons
  (x0.75), YUP's `GetWeaponAnimType == 9` on Loose Cannon and Heave, Ho!,
  JSawyer's and Agua Fria's Splash Damage and Demolition Expert. YUP's fix for
  one grenade rifle (`YUPThumpThumpFIX`) tests that gun and stays left out, or it
  would double every throw.

Left out still: Sneering Imperialist's V.A.T.S. bonus, which tests the target.

## <a id="move-spread"></a>Run 'n Gun (built 2026-11-30, not yet played)

Entry 54 is not aiming speed: FNV's spread (`ComputeWeaponDamageModifier`,
0x646910) adds a walk or run term and divides it by entry 54's product, so
Run 'n Gun's 2 halves the spread of moving. Our cone opens by moving
([aim and sway](fo4_plan_aim_sway.md#built)), so at the hip with a one-handed
gun the perk multiplies it (134) by FNV's ratio of the sums: walking
(0.3 + 0.1/2) / (0.3 + 0.1) = 0.875, running (0.3 + 0.2/2) / (0.3 + 0.2) =
0.8. Not aimed (moving does not open that cone) nor on a fixed cone. The
ratio is the sway's, so a wide Min Spread is cut a little too.

## <a id="held-marker"></a>"Perk not held" on recipes (built 2026-11-29, not yet played)

FNV hides 4 recycling recipes once Vigilant Recycler is taken
(`HasPerk VigilantRecycler != 1`), because the perk's own recipes replace
them. FO4's crafting menu shows every HasPerk in a recipe's conditions as
"Requires <perk> 1", whatever the comparison. Played 2026-11-29: "Recycling,
Energy Cell" showed Vigilant Recycler as a requirement and crafted without
it. The test passed; the label was wrong. Vanilla never negates HasPerk on a
recipe: Fallout4.esm has 1,180 `== 1` and 24 `>= 1`, DLCCoast.esm has 149 and
3, and neither has a `!=`.

So a recipe's "not held" test (true at 0, false at 1) becomes
`HasMagicEffect <marker> == 0`. `Perks.held_marker` gives that perk's first
rank, which is held at every rank, an ability with one hidden effect: a copy
of `AbFortifyStrength` with the Hide in UI flag (0x8000) and magnitude 0.
`FNV_<perk>_Held` is the spell; its effect FormID is keyed by the perk's
EditorID. A held test keeps HasPerk.

## <a id="activate"></a>Activate choices, leveled lists, buy prices, skill points (built 2026-12-08, not yet played)

[D39](fo4_found_differences.md#d39). Code: `fo4_import/spike/perks.py`
(`_params`, `_vmad`), `script_convert/perk_fragments.py`.

- **Activate (FNV 27 → FO4 14).** Mirrors vanilla Cannibal01: DATA
  `0e 09 02` (entry 14, Add Activate Choice, 2 tabs: owner, target), the
  tabs, EPFT 4, EPFB, EPF2 the button label, EPF3 the script flags, no EPFD.
  The script stage writes `PK_<FormID>` (`extends Perk Hidden`) with one
  `Fragment_Entry_NN(ObjectReference akTargetRef, Actor akActor)` per FNV
  activate effect, converting its result script with `akTargetRef` as the
  implicit subject, as terminals do. The perk's VMAD is xEdit's
  `wbVMADFragmentedPERK`, the TERM layout byte for byte, so it is
  `terminal_fragments` with the EPFB entry id as the index. Without the
  converted script the effect is left out and counted. Vanilla
  MisterSandman01 calls `StartVampireFeed`, waits 3 s and kills; FNV's
  `StartMisterSandman` is `TES4Polyfill.StartMisterSandman`, which does the
  same. `StartCannibal` already existed.
- **Add Leveled List On Death (FNV 21 → FO4 9),** function 8, EPFT 3, EPFD
  the converted LVLI (left out, counted, when the list is not converted). No
  FO4 master uses entry 9 or 17, so the tab count comes from Fallout4.exe: the
  entry point table at 0x2F07200 (32-byte stride), filled by the initializer
  near 0x8A3B0, gives entry 9 the same 2-tab block (Perk Owner, Target) as
  entries 8 and 14; `ENGINE_TABS`. The +0x18 field is the function kind
  (1 leveled list, 2 activate). **The engine skips an entry whose count is not
  its own** (`0x6234A0`): entry 17 was written with one tab, not three, until
  [#1037](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1037), so the
  perks against critical hits did nothing. Of 32 built plugins' perk entries no
  other count was wrong.
- **Buy price (FNV 17 → FO4 Mod Buy Prices 8),** Master Trader's ×0.75; FO4's
  barter reads entry 8 for the buy price.
- **Educated (FNV 10)** → an ability raising the helper actor value
  `SkillPointsBonus` (0x845); `F3NV_CharacterRules.TopUp` adds it to each
  level's skill points. Only Add Value converts; Logan's Loophole's Set
  Value 0 is left out, counted.
- **Hoarder (FNV 22, carry weight)** → an ability on `CarryWeight`, as
  vanilla StrongBack01.

Blast radius (each export's PERKs through `Perks._effects`): FalloutNV.esm
5 activate choices (Cannibal, Dine and Dash, Ghastly Scavenger, Mister
Sandman, Robotics Expert) and Educated; Fallout3.esm 3 activates, 2 leveled
lists (Contract Killer, Lawbringer), Master Trader, Educated; the FO3 DLCs
the same; Honest Hearts adds Tribal Wisdom; Old World Blues Hoarder, Them's
Good Eating, X-13 Robot Compliance; Lonesome Road Certified Tech.

<a id="scripted-abilities"></a>**Scripted abilities and hit spells**
(`perk_specials.py`). Mysterious Stranger (28), Pack Rat (55) and Heavyweight
(73) are each an ability whose one effect runs a script; Meltdown (46) and
knockdowns (52) cast a spell through Apply Combat Hit Spell (51). An effect's
casting type (MGEF DATA +0x50: 0 constant, 1 fire and forget, 2 concentration)
must be its spell's: in Fallout4.esm 273 of the 274 effects of constant
abilities are 0 and none is 2. Until 2026-12-27 the three abilities' effects
were written 2 and Meltdown's 0, the only four mismatches in our built plugins,
and the abilities' scripts did not start, or only sometimes
([#255](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/255)).

Still open, no clean lever: Lead Belly's water (26;
`RadResistIngestion` covers food too); weapon strength requirement (53) is never read; detection (70-71). Entry 69
(Enhanced Sensors) sets the helper's VatsSeesCloaked, which F3NV.dll's
V.A.T.S. rule reads ([V.A.T.S.](../reference/fallout_vats.md#vats-ours)).

## <a id="alignment"></a>Alignment tests (GetIsAlignment; built 2026-12-09, not yet played)

[D39](fo4_found_differences.md#d39). Code: `fo4_import/spike/alignments.py`,
`character_data_falloutnv.actor_alignments`. Found by `zz_mechanics/08_perks`
`contract_killer`: Contract Killer's and Lawbringer's victim tabs are
GetIsAlignment (FO3/FNV 474), which `ctda_fnv_remap.py` passed through as
FO4's 473. FO4's function exists (xEdit `wbDefinitionsFO4`) but FO4's NPC_
has no karma field, so it never matched and no ear or finger dropped.

- **Actors carry a keyword.** Each converted NPC and creature whose karma
  (ACBS, followed through Use Traits templates and leveled lists whose
  entries agree, the same rule the kill karma lists use) sorts it very evil,
  evil, good or very good by the game's `fAlign*` thresholds gets
  `FNV_AlignmentVeryEvil`, `…Evil`, `…Good` or `…VeryGood` (type-keyword site,
  hashed from the EditorID). Neutral actors get none. A template actor whose
  FO4 template flags take Keywords gets its template's, the same as FO3/FNV
  take karma with Traits. This follows the creature type keywords
  ([type-tests](#type-tests)), FO4's own way of marking actor categories.
- **A test becomes HasKeyword** on the same subject; Neutral is "none of the
  four" (four ANDed `== 0` tests, so it cannot sit inside an OR group; then
  the record is left out, counted like any unconvertible condition).
  Negation becomes the opposite comparison, OR'd.
- **The player has no keyword.** A test on a line's Target (the player FO3/FNV
  dialogue speaks to) or on the player reference reads `GetActorValue Karma`
  in the band (`<= −750`, `−750 < k <= −250`, `−250 < k < 250`,
  `250 <= k < 750`, `>= 750`), which the dialogue converter already turns into
  the karma global (`KARMA_READS`).

Blast radius (exports, 2026-12-09): 9 GetIsAlignment conditions in 7
records. Fallout3.esm: Contract Killer (Good or Very Good) and Lawbringer
(Evil or Very Evil) on the victim, INFO 000ABFE0 (speaker Good) and 000ABFE1
(speaker Neutral). FalloutNV.esm: 3 Legate Lanius lines (00159694, 00159695
Very Evil, 0015944A Very Good) on the target: the karma global. No FO3 or
FNV DLC has one; no package or quest does. Actors given a keyword (upper
bound, before what the build converts): Fallout3.esm 1,441 (NPC_ 663 evil,
454 good, 13 very evil, 7 very good; CREA 304 evil), FalloutNV.esm 1,540
(NPC_ 714 evil, 290 good, 32 very evil, 10 very good; CREA 482 evil, 12
good). Only new KYWD records and KWDA entries; no existing FormID moves.

## <a id="census"></a>Census (2026-10-20)

Sources: the FalloutNV.esm export (`export/FalloutNV.esm/PERK.txt`), FNV's
and FO4's entry-point lists in xEdit (`wbDefinitionsFNV.pas`, 74 entry
points; `wbDefinitionsFO4.pas` `wbEntryPointsEnum`, 158), the Fallout4.esm
dump (538 perks).

**FNV's 176 perks:** 101 playable, 10 traits, 65 others (challenge rewards,
quest, companion and implant perks, the hidden ones). Their effects: 143
entry points, 49 abilities, 20 quest stages. 16 perks have no effect at all
and exist only to be tested (Wild Wasteland, Child at Heart, Terrifying
Presence, the recipe perks such as Nuka Chemist).

FO4's perk records keep FNV's three effect types (quest stage, ability,
entry point), so abilities and quest stages carry over as they are; an
ability needs its spell's effects converted, as for consumables.

### Entry points

FO4 renumbered and renamed the list (Skyrim's plus Fallout's), so each FNV
entry point maps by meaning. Of the 143 entry-point effects:

| Class | Entry points | Effects |
|---|---|---|
| Direct: an FO4 entry point of the same meaning | 18 | 85 |
| With changes: another FO4 entry point, an ability, or our own system | 16 | 29 |
| No FO4 counterpart | 19 | 29 |

**Direct** (FNV → FO4): Calculate Weapon Damage (0) → Mod Weapon Attack
Damage (35, 40 effects in 26 perks, the largest); critical chance 1 → 1;
critical damage 2 → 2; mine explode chance 4 → 3; limb damage 6 → Mod
Incoming Limb Damage 4; To Hit Chance (V.A.T.S. accuracy) 8 → Mod VATS Hit
Chance 123; experience 9 → Mod Exp 22; book skill points 11 → Mod Book
Actor Value Bonus 5; recovered health 12 → 6; addiction chance 23 → 11;
positive chem duration 25 → 13; ignore running during detection 31 → 15;
ignore broken lock 32 → 16; gun spread 34 → Mod Cone-of-fire Mult 134;
enemy critical chance 36 → 17; Action Point Cost 40 → Mod VATS Attack
Action Points 79; throwing velocity 59 → Mod Actor Grenade Speed Mult 103;
explosion radius 72 → Mod Player Explosion Scale 100.

**With changes:**
- Damage Threshold: defender (56, 7 effects: Toughness, Stonewall, Hit the
  Deck, implants) and attacker (58, 3: Piercing Strike, Shotgun Surgeon).
  FO4 has no Damage Threshold; the nearest are Mod Armor Rating (85) or Mod
  Incoming Weapon Damage (36), and Mod Target Damage Resistance (37). Built
  2026-10-29, not played: the defender's (56) as an ability on DamageResist,
  the attacker's (58) as Mod Target Damage Resistance (37)
  ([stat abilities](#stat-abilities)); Stonewall and Hit the Deck stay drift.
- Activate (27, 5: Cannibal, Mister Sandman, Robotics Expert, Ghastly
  Scavenger) → FO4's Activate (14): the activation choice runs a script
  fragment, from FNV's result script. Built 2026-12-08, not played
  ([activate](#activate)); unmapped until then.
- Reload speed (37, Rapid Reload), AP regeneration (39, Nerves of Steel) and
  run speed (42, Travel Light) → abilities, as FO4's own perks do
  (`AbPerkQuickHands` carries `AbFortifyReloadSpeedMult`; also
  `AbFortifyActionPointRate`, `AbFortifyActorSpeedMult`).
- Radiation consumed (44, Lead Belly) → an ability on `RadResistIngestion`,
  as FO4's Lead Belly.
- Knockdown chance (52, Super Slam, 2) and Meltdown (46) → Apply Combat Hit
  Spell (51), a spell that knocks down or explodes. **Not mapped** (no
  authored spell or chance to carry; [activate](#activate)).
- Paralyzing Palm (29) → VATS Apply Paralyzing Palm Spell (155); Concentrated
  Fire (33) → Mod VATS Concentrated Fire Chance Bonus (109); Grim Reaper's
  Sprint (35, +20 AP per V.A.T.S. kill) → Mod VATS Player AP On Kill Chance
  (107), which in FO4 restores all AP: drift.
- Mysterious Stranger (28) → FO4's own Mysterious Stranger mechanism. **Not
  mapped:** FO4's MysteriousStranger01 has no effects; the engine tests the
  perk itself.
- Computer Whiz (20, retry a locked terminal) → Mod Terminal Lockout Time
  (127).
- Pack Rat (55, half weight for light items) → a weight entry point (31 or
  32) with a condition on the item's weight. **Not mapped** (31/32's
  meanings unverified).
- Educated (10, +2 skill points per level in FNV, +3 in FO3) → the character
  rules, which hand out FNV's skill points. Built 2026-12-08 through
  `SkillPointsBonus` ([activate](#activate)).
- Add Leveled List On Death (21, FO3's Contract Killer and Lawbringer) → 9;
  buy price (17, Master Trader) → 8; carry weight (22, Hoarder) → an
  ability. Built 2026-12-08 ([activate](#activate)).

**No FO4 counterpart** when censused (29 effects). Since closed: attack
speed (43, [attack speed](#attack-speed)), Run 'n Gun (54,
[spread](#move-spread)), Long Haul (51, [stat abilities](#stat-abilities)),
weapon condition (68), casings (57) and equip speed (38, Quick Draw,
[stat abilities](#stat-abilities)). Left: Jury Rigging (48); detection and spotting (69-71,
companion perks); V.A.T.S. helper chance (67). The unarmed special attacks
(61, 62, 64 to 66) are [moves](#unarmed-moves); 63 has no perk.

<a id="elsewhere"></a>**Made elsewhere, or nothing to make** (`perks.ELSEWHERE`: not counted as
left out): Miss Fortune (41) is [F3NV_Challenges'](fo4_pipeline.md#miss-fortune);
Jury Rigging (48) and weapon condition (68) are `condition.py`'s; casings (57,
Hand Loader, Vigilant Recycler) `ammo_casings.py`'s; Scribe Counter (64) is a
[move](#unarmed-moves); Weapon Handling (53) belongs to the
[requirement spread](fo4_pipeline.md#requirement-spread). See Enemy Health (47)
needs nothing, FO4 always shows it. Attack cost (3, Ain't Like That Now) changes
attacks outside V.A.T.S. only, which cost no Action Points in New Vegas.

<a id="unarmed-moves"></a>**Unarmed special moves (built 2026-11-30, not
played; approximate).** `unarmed_moves.py`. FNV swaps the power attack's
animation for the move's. The player gets those clips too (below); the move's
effect is cast on the actor hit (Apply Combat Hit Spell, 51) when an unarmed
weapon ([FO4's `WeaponTypeUnarmed`](#bare-hands), which the fists carry) power
attacks while moving the move's way:
- Legion Assault (61), forward, and Khan Trick (65 right, 66 left): FO4's
  own stagger (`PerkStagger` 0x1D33D6);
- Ranger Takedown (62), backward: FO4's `ParalyzeEffect` (0x18526E) for 2
  seconds, which drops the target (2 is FNV's knockdown spell duration).

`GetMovementDirection` is 1 forward, 2 right, 3 back, 4 left, and
`IsPowerAttacking` the power attack test: Fallout4.esm's
`MeleeBackwardPowerAttack` (3), `MeleeRightPowerAttack` (2),
`MeleeLeftPowerAttack__` (4), and `IronFist03`. Whether the direction still
reads as the attack lands is the thing to check. `havok/melee_clips.py` writes
FNV's five special clips (`h2hattackcustom1power`, `2power`, `4power`, `5power`,
`h2hcounter`) into unused `MeleeBehavior.hkx` slots in both views, and
`F3NV.dll` (`unarmed_moves.cpp`) hooks `hkbClipGenerator::activate`
(vtable `0x263DD38` slot 7) to swap the player's unarmed attack clip binding
for Legion Assault (61), Ranger Takedown (62), Khan Trick (65/66) and Scribe
Counter (64, within 1200 ms of a blocked hit in `hits.cpp`). Unused entry
point 63 has no perk in FalloutNV.esm. The swap needs FalloutNV.esm loaded and
the player to have the move's perk; without them, and with a fist weapon that
still carries FO4's own `AnimsUnarmed`, whose folder has no such clip, the
engine's function runs alone. NPCs never play the moves' clips.

### Where FNV tests perks

`HasPerk` (condition function 449) in 142 conditions: 123 dialogue lines
(Wild Wasteland 26, Terrifying Presence 26, Black Widow 18, Confirmed
Bachelor 12, Child at Heart, Lady Killer and Cherchez La Femme 9 each,
Cannibal 6, Animal Friend and Power Armor Training 3), 17 recipes (Vigilant
Recycler 8, Hand Loader 6, Nuka Chemist 3), one perk and one idle. Scripts
call `HasPerk` 51 times (Wild Wasteland 14, Stonewall 9, Light Step 10, the
challenge perks once each). All of these become real once the perks exist:
FO4 has `HasPerk` as a condition and in Papyrus.
