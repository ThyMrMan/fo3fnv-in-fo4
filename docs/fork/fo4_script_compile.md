# Converted scripts that failed to compile

**Code:** `script_convert/cross_ref.py` (`build_ref_as_int_map`), `script_convert/symbols.py`
(`_classify_assignment`), `script_convert/converter.py` (cell-family helpers).

NVWillow.esp (Nov 10 build) compiled 868 of 926 scripts. Every script in its folder, compiled
the same way against the FalloutNV.esm sources, went from 956 of 1,015 to 1,015 of 1,015 with
the fixes below. 18 failures had errors of their own;
the other ~40 failed only because a script they use (a property type) had no `.pex`.
A missing `.pex` also breaks scripts that did compile: each read of a property typed with
that script is None, so `falloutnv_willow1script.OnTimer` logs
"Cannot call McCarranNonNCR() on a None object" on every tick.

## <a id="ref-as-number"></a>A `ref` that holds a number

TES4's `ref` can hold a number, and mods do this: `ref RaulBGnow` / `set RaulBGnow to
RaulREF.GetItemCount Bubblegum`. Papyrus then has an ObjectReference given an Int.

The variable becomes a number when every value set into it is one and it is never used
as a reference (`var.Call`): Float when one of those values can have a fraction (a
decimal, or a Float command), else Int. These values count as numbers:
- a literal;
- arithmetic;
- a command whose converted return type is Int or Float (`GetItemCount`, `GetAV`,
  `GetPos X`, ...);
- a global's EditorID.

Two places apply the rule:
- `symbols._classify_assignment`, for a script's own sets;
- `cross_ref.build_ref_as_int_map`, across scripts.

The cross-script scan now also reads the plugin's INFO and QUST result scripts. Willow's
dialogue writes `Set AWillow4a.RaulBG to RaulREF.GetItemCount Bubblegum`, and those lines
were never seen before.

`GetPos` and `GetAngle` had no return type of their own, as Papyrus puts the axis in the
name (`GetPositionX`). So The Frontier's training targets (`ref xpos` /
`set xpos to linkedREF.getpos x`, 24 sets in all exports, none in the games or their DLC)
kept an ObjectReference that takes no number
([#704](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/704)).

## <a id="digit-names"></a>EditorIDs that start with a digit

A cell or worldspace EditorID such as `2EOVault21` is not a valid Papyrus name. Properties
get a `d` prefix (`safe_property_name`). The cell-family helpers wrote the raw name in their
`If TES4_parentCell == ...` tests, so the test named a property that did not exist.

## <a id="region-case"></a>A region written in another case

`IsPlayerInRegion vMapMojaveOutpostregion` names `vMapMojaveOutpostRegion`. TES4 names
are case-insensitive. The command row registered its GlobalVariable type under the name
as written, and the record resolver registered ObjectReference under the EditorID. Both
landed in one script as two entries differing only in case. The declaration kept the
first one in sorted order, ObjectReference, so `TES4Polyfill.InRegion` was passed the
wrong type. Row-typed arguments now key on the record's EditorID too (`property_of` in
`emit/commands.py`).

With one key, a row that takes any form (`types={0: 'Form'}`, such as `AddItemHealthPercent`)
would overwrite the Weapon, Book or Armor the resolver had found. The split keys had hidden
this, because the capitalized EditorID sorted first. `_register` keeps the native type over
a generic Form or ObjectReference. It never keeps a generated script class: an armor base
whose object script would be the type cannot fill an ObjectReference script property.

Measured on FalloutNV.esm against HEAD: 97 of 17,507 sources change. Apart from name case,
every change is Form becoming Book (131), Weapon (30) or Armor (25), and all 97 compile but
one. The exception is `QJJasWilkinsScript` (`OnDeath` on an ObjectReference script), which
fails the same way at HEAD. The ref-as-number, base-form and cross-script sets match HEAD
exactly on FalloutNV.esm and Fallout3.esm.

## <a id="nvse-version"></a>GetNVSEVersion

Mods check `GetNVSEVersion < 2` to warn that NVSE is missing. The converted build stands
in for xNVSE: it reads 6, with revision 4 and beta 9, from `nvse_version.h` in
`references/xNVSE`. Before this, the name had no row and converted as an undefined
variable.

## <a id="result-script-tabs"></a>Result scripts read with their tabs

`_scan_plugin_result_scripts` turned only `\r\n` and `\n` back into line breaks. An
indented line kept its `\t`, so `\tSet AWillow4a.CapsInHand to ...` was never seen as a
`set`. It now uses the export's own `unescape_value`. This feeds both the ref-as-number
scan and the cross-script Property scan.

## <a id="remote-int"></a>Reading another script's numeric `ref`

`remote_type_of` answered from the TES4 declaration (`ref`, so ObjectReference). So
`AWillow4a.PCsexpartners == 0` became `== None` against what is now an Int. It now checks
the ref-as-number map first, just as it already checked the Actor promotion.

## <a id="ondeath-on-a-reference"></a>OnDeath on a reference script

A script that sits on both containers and creatures extends ObjectReference, and Fallout 4
refuses an `Event OnDeath` there ("new event ondeath cannot be defined because the script
is not flagged as native"). Fallout 3's `FFER05LootBoxSCRIPT` (three containers, one
brahmin) failed this way, and with it every script naming it (`FFERepeatA`, `FFER15LootBox`,
`FFER73LootBox`). The block now becomes Fallout 4's remote event,
`Event Actor.OnDeath(Actor akSender, Actor akKiller)`, registered with
`RegisterForRemoteEvent` on the script's own actor from OnCellAttach, OnLoad and OnInit,
next to OnHit's `RegisterForHitEvent`. On a container the actor cast is None and
nothing registers. Code: `target.remote_death`, `assemble.lifecycle`.

## <a id="player-faction-mirror"></a>No PlayerFaction mirror on Fallout 4

`setfactionreaction X PlayerFaction n` also called `TES4Polyfill.MirrorPlayerFactionRelation`,
which copies the change onto Skyrim's own PlayerFaction. The Fallout 4 polyfill has no such
function (it is in `FALLOUT4_UNUSED_HELPERS`), and FO3/FNV's PlayerFaction already is Fallout
4's (`factions.ENGINE_FACTIONS`), so the converter no longer writes the call there. Fallout 3's
`MS01QuestScript` (Big Town) failed to compile on it. Through `BigtownSentryScript`, so
did every dialogue line's end fragment that runs a generic `SayToDone`, Dad's "boy or a girl?"
line included: the birth stopped before the sex choice.

## <a id="ref-widening"></a>A `ref` widened to Form

A TES4 `ref` holds references, base records and the number 0 alike. Papyrus will not put a
base record (`let rCrosshairsLast := JailShoes`, an Armor) in an ObjectReference, so a `ref`
that also holds one is declared Form, the one type that takes both. Only a value an
ObjectReference cannot hold widens it: an ObjectReference, an Actor or a converted script's
type stays as is (`symbols.fits_reference`).

`_mixed_record_type`, the case of a `ref` also cleared with 0, widened on any record type
it was given, and read `player` as its NPC_ record, an ActorBase. The player is emitted
`Game.GetPlayer()`, an Actor, as the record-kinds pass already knew. Fallout 3's
`MQ01Script` sets `targetRef` to 0, the player and four actors' references, so it became
Form, and passing it as the target of `SayWhenFree` (an ObjectReference) failed to compile.
Both passes now share `_assigned_type` (the player is an Actor) and `fits_reference`, so
`MQ01Script` and the ten scripts that name it compile (Sarah Lyons' squad, `QF_MQ01` and
its lines).

### <a id="ref-from-call"></a>A `ref` set from a call

A call that returns a narrow type (`GetEquippedObject`), or a user function whose
[result](nvse_script_language.md#function-result) no reference holds, names the type the
variable is declared as. A bare record name does not: the variable is usually given real
references elsewhere, so it widens to Form. The kind of node decides, not the type it
produces: `Armor` is both a narrow return type and the type of an ARMO property, and
declaring the variable `Armor` for the property broke every other assignment to it.

### <a id="ref-one-use"></a>A `ref` typed by one of its uses (#693)

A command that names a record types the property it names: `PlaySound3D x` makes `x` a Sound,
`ListGetNthForm x 0` a FormList. For the script's own `ref` that was wrong whenever the
variable also held something else, and it came too late, after the line that fills it was
already written without a cast. Item Cards sets `rAmmo` to `GetWeaponAmmo`, a single ammo or a
list of them, and the line was dropped. Such a variable now stays the Form it was decided to
be, and the one use casts it: `(rAmmo as FormList).GetAt(0)` (`emit/commands.py` `_held`).

- A `ref` set from calls of two kinds is a Form; the last one used to win.
- `GetRace` names its type like the other calls that return a record.
- A `ref` set only to a record Papyrus has no narrower type for is a Form, no ObjectReference.
- A variable named like a placed record in another case (`rMichelle`) kept the record's type,
  because the names were compared with their case.
- A `ref` set to one kind of record and given to a command that takes another is a Form too:
  Enhanced Creatures sets `rECRForm` to a spell and later calls `ListClear rECRForm`.
- A `ref` another script fills from a command that returns any form is a Form in both. Master
  Build's cars got neither their weapon nor their engine sounds: `TFDCController` reads them
  with `EditorIDToFormID` and sets them on `TFDCDrive`, cast to a reference. The names come from
  its INI as the game runs, so the sounds needed the name tables too (#746, #757).

Converted before and after: 15 scripts of the 80 trial mods and 9 of the 62 set and built mods
differ, none of either game. Compiled with the scripts that use them (19 and 15), those with a
line the compiler refuses fell from 13 to 4 and from 9 to 1, and no script got worse. What is left names a record or variable of a mod that is
not installed, or reads `this` in an event handler (#717).

## <a id="package-events"></a>Package blocks run from the package's fragments (2026-11-16, not yet played)

`begin OnPackageStart|Done|End|Change <package>` became Fallout 4's `OnPackageStart` and
`OnPackageEnd`/`OnPackageChange` actor events, guarded on the package. Those events never
reach a converted actor script: every scripted actor's `OnPackageStart` traces `pkgstart`,
and no log has a single one. In Fallout 3's baby steps, Dad walked to
`CG01DadExitRoomMarker` and stood in the open playroom door, because
`OnPackageDone CG01DadCloseDoor` (stage 18 closes and locks the door) never ran. His
`CG01DadCloseGate` package, which sets stage 16 from its own OnEnd script, did run. Vanilla
answers a package from its fragments too: one vanilla script uses the events.

On Fallout 4 the block is now a function on its own script, `TES4_<block>_<package>()`, and
the named package's fragments call it on the actor through a cast that is None for any
other actor, as SayToDone does: Start in OnBegin, Done in OnEnd (completed), Change in
OnChange (left), End in both. A package that a block names gets that fragment even with no
script of its own. `package_events.package_hooks` reads the scripts and packages once, and
the converter (`PF_` script) and the importer (VMAD flags) share it through
`package_sections(rec, hooked)`. Fallout 3 has 67 such blocks in 35 scripts, New Vegas 36 in
20.

## <a id="record-compared-to-zero"></a>A record compared to 0 on first sight

Willow writes `... && NovacPlayersRoom == 0` with a bare cell name. The `== 0` to
`== None` rewrite asked for the name's type before anything had registered the cell as
a property, so it kept `== 0` on a Cell. `is_ref_typed` now falls back to the record's
own property type.

## <a id="actor-locals"></a>A `ref` that holds a person

A `ref` variable becomes an `Actor` when the script calls an actor's command on it. This is
decided before the script is written out, because the line that fills the variable needs
`as Actor`. The check read the command table without its Fallout 4 rows, so `GetTalkedToPC`
(a note in the old table, an actor's value on Fallout 4) made the variable an `Actor` only
after the line was written: `myself4 = FFERepeatB.TempRef4`, with no cast, broke the
Unofficial Fallout 3 Patch's `FFER57SlaveSCRIPT`. It reads the Fallout 4 rows now
([#491](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/491)).

A variable the script asks the kind of (`GetType`, `GetObjectType`, `IsActor`, `GetIsItem`),
or asks what only a door or a container can answer (`IsLoadDoor`, `GetTeleportDoor`,
`GetOpenState`, `GetLocked`, `GetLockLevel`), stays an `ObjectReference`, and each actor call
casts it. So does one that has to be a `Form`
([#649](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/649)). Handed to `KillActor` as the
killer it is cast too: YUP asks `IsActor` in its twelve
dismemberment scripts, and `linkedRef.killactor linkedRef 7` lost its line without it. A crosshair handler that shows one
prompt for a person and another for a door otherwise got `akFirst as Actor`: nothing at all
for the door ([#633](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/633)).

## <a id="bool-in-number"></a>A yes or no answer kept in a number

`set bLoaded to IsModLoaded "DeadMoney.esm"` puts a `Bool` in an `Int`, which Papyrus refuses
without `as Int`. The cast came from a list of function names that lacked `IsModLoaded` and
every call a Fallout 4 row writes, so such lines were dropped. The rows' own `bare_bool` and
`cmp_bool` flags now say which calls those are
([#649](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/649)).

## <a id="dropped-statements"></a>A statement that cannot compile

One bad line makes Papyrus refuse a whole script, and a quest, a person or a terminal goes
silent. Fallout 3 skips such a line and runs the rest. Most are the mod's own mistakes: a
reference it no longer has, `IsInCombat` asked of a faction, a FormID typed under an old
plugin index.

`fo4_import/base/salvage.py` compiles such a script without the lines the compiler names.
A statement becomes a comment starting `;DROPPED:`, the test of an `If`, `ElseIf` or `While`
becomes `False`, and a local variable keeps its declaration without the value. It tries up
to six times, since one error can hide another. The script stays failed when the bad line is
a declaration, a `Return`, or an assignment inside a `While` (dropping a counter would make
the loop endless).

- The converted source is left as it was. The changed copy goes to
  `output/fo4_cache/compile_stamps/<output folder>/salvaged`, where scripts that use it find it.
  It goes when the script is compiled again or has no source any more, so an old copy never
  hides the corrected script.
- Such a script is compiled again on every run (`needs_compile`), so the line comes back as soon
  as what it names is there. Before, it counted as compiled and waited for its own text to change.
  Party Banter 2 was built on 2026-12-29 before New Vegas's helpers had `ActorDetected`, and its
  check for being noticed stayed without that test through the next round, which had it: every
  such talk could play with nobody near (laptop, 2026-12-30). It was the only such script of
  56,747 in 43 built mods.
- Every dropped line is printed with its error, and the script keeps its errors in
  `compile_state.json` (`own`, and the lines in `dropped`), so the compile baseline still
  counts them. A dropped line is a lead: check that it is the mod's mistake, not ours.
- Of 33 built plugins, one has a script that fails: Operation Anchorage's unused
  `TestPhilElectricSwordBSCRIPT`.
