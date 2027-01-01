# xNVSE script language on Fallout 4

**Code:** Cleanroom UI's `papyrus/CRUI_Array.psc` (shipped through `fo4_import/cleanroom.py`),
`script_convert/nvse_falloutnv.py` (expressions and assignments),
`script_convert/loop_jumps.py`, `script_convert/udf_fallout4.py`, and the
parser in `script_convert/source/`.

How the legacy xNVSE syntax lowers to Fallout 4 Papyrus. Scope and survey:
[nvse_port.md](research/nvse_port.md#usage-survey). The new C-like syntax,
lambdas, `Label`/`Goto` and event handlers are out of scope.

The lowering (arrays, `^`, bitwise operators, loop flags, Global
functions) is Fallout 4 only: on Skyrim `uses_nvse` is always false and the
old notes stay. The parser changes apply to every game, since they only
read syntax: `let`/`:=`/compound assignment, `eval`, declaration lists,
typed function parameters, hex and binary literals, `sv_Destruct`, and a
`Call` inside a function passing its own caller on. Checked by converting
every script of FalloutNV.esm (2,576), Fallout3.esm (1,257) and
Oblivion.esm (2,393) before and after: the output is byte-identical.

## <a id="assignment"></a>Assignment and `eval`

`let x := e`, `set x to e`, a bare `x = e`, and the compound forms
`+= -= *= /= ^=` all become one assignment; a compound one is spelled out
(`x = x + e`), and `^=` becomes `Math.Pow`. `int a, b` and `int i = 5`
declare every name and keep the value as an assignment where it was, and
`if eval (int i = 5) > 0` becomes that and `if i > 0`. A type inside brackets
declares its variable wherever it stands: in an `elseif`, after `&&`
(`(ref rArmor = Player.GetEqObj 10) && ...`), or where a command puts its answer
(`GetAngleEx (float x) (float y) (float z)`): 26 lines in 12 mods
([#626](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/626)). `GetAngleEx` and
`GetPosEx` (JIP LN) set each variable from its own axis.
A compound one is cast to its target's type as a `set` is: Extra Goodies'
`NVDLC02FollowersBanterSCRIPT` writes `fTimer -= GetSecondsPassed` into a
`short`, and `fTimer = fTimer - TES4_SecondsPassed` (Float into Int) failed
to compile. `let array_var x := e` also declares `x` (Better Brotherhood's
self-destruct terminal handler).
`/* ... */` comments, also over several lines, become `;` lines.
`if eval e` and `while eval e` drop the `eval`; Papyrus evaluates the whole
expression anyway. A script that declares its own variable `Eval`
(Oblivion's `Dark17FollowingScript`) keeps reading it as that variable.

Papyrus refuses most uses of a `Var` without a cast, so every array element
read is cast by where it sits: to the other side's type in a comparison,
Float in arithmetic (String beside a String `+`), Bool as a condition or
under `!`, Form as a command argument, and Actor or ObjectReference as a
receiver (Actor when the command needs one, the same rule that types a
plain `ref`). xNVSE's hex and binary literals (`0xB7E7`, `0b101`) become
decimal. `sv_Destruct a, b` sets each string to `""`.

## <a id="arrays"></a>Arrays

**Representation:** every `array_var` is a Papyrus `Var[]` whose element 0
holds the array's kind: 1 Array (a list), 2 Map (numeric keys), 3
StringMap. A list's values follow from element 1; a map stores key, value
pairs from element 1, in key order. `None` is xNVSE's null array
(`ar_Null`). Every operation is a global function on `CRUI_Array`.

Why this shape:

- **One type for all three kinds.** Arrays cross scripts
  (`JLM.aItems`, a UDF returning one) and a variable's kind is often unknown
  where it is used. A typed Papyrus array (`Form[]`) would need the kind and
  the element type at every use; `Var[]` with a kind tag needs neither.
- **References, like xNVSE.** Papyrus arrays are passed by reference, so
  `let a := b` aliases and a write through either is seen by both, as in
  xNVSE.
- **Truth matches.** A Papyrus array is true when its length is above 0.
  The kind element keeps a valid but empty array true, as an xNVSE array id
  is; `None` is false.
- **Nested arrays** go through `F3NV_Arrays.VarOf` and `ArrayOf`
  ([below](#nested-arrays)): Papyrus cannot put an array in a `Var` itself.

| xNVSE | Papyrus |
|---|---|
| `ar_Construct "StringMap"` | `CRUI_Array.Construct("StringMap")` |
| `ar_List a, b, c` | `CRUI_Array.List(3, a, b, c)` (at most 20, as xNVSE) |
| `arr[k]` (read) | `CRUI_Array.Get(arr, k) as <type>` |
| `let arr[k] := v` | `CRUI_Array.Set(arr, k, v)`; a list grows only by writing one past its end |
| `ar_Size` / `ar_HasKey` / `ar_Find` | `Size` (-1 for null) / `HasKey` / `Find` |
| `ar_BadNumericIndex` | `-99999`, xNVSE's own value (`Commands_Array.cpp`) |
| `ar_Append` / `ar_Erase` / `ar_Copy` | `Append` / `Erase` / `Copy` |
| `*arr` / `&v` | `Unbox` / `Box` |
| `ForEach it <- arr` | an index loop; `it` is set to `Iterator(arr, i)`, a StringMap with `key` and `value` |

`Find` compares with `SameValue`: Papyrus refuses `==` between two `Var`s
("cannot compare var types"), so forms compare by identity, strings
ignoring case and the rest as numbers, using FO4's `is` operator.

**Limits:** FO4 creates arrays of at most 128 elements with `new`;
`CRUI_Array` only ever creates one element and grows with `Add`. Maps are
searched linearly; the surveyed mods hold a few dozen entries at most.

### <a id="array-arguments"></a>Shared arrays, returned arrays and `Ar_Map`

Party Banter 2.0 (`Party Banter 2.esm`) keeps its whole conversation table in one
array of a quest's script, and 2,415 lines writing it were left out
([#710](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/710)).

- **A variable of another script.** `cross_ref._script_declarations` reads every
  type xNVSE declares (`parser.VAR_TYPES`), so `pb2Quest.aBanterData[k]` is an
  array wherever it is used. It used to know only numbers and `ref`, and reported an
  `array_var` or `string_var` as not declared.
- **A function that returns an array.** `Call Fn` is an array when
  `udf_fallout4.result_type` says `Var[]`.
- **`Ar_Map k::v, ...`** is `TES4Polyfill.ArrayMap(<keys>, <values>)`, both made by
  `CRUI_Array.List`: a StringMap, or a Map when the first key is a number.
- **An array command as an argument** takes its own arguments:
  `Ar_Append a Ar_Map "k"::v, "l"::w` appends one map. `Ar_List` and `Ar_Map` take
  the rest of the line; `Ar_Construct`, `Ar_Copy`, `Ar_DeepCopy`, `Ar_Size` and
  `Ar_Keys` take one.
- **A quoted name is a text** as a key or an element. Party Banter's keys are the
  EditorIDs of its topics (`["pb2ArcadeCass1"]`), and each was read as the topic
  itself. A bare name is still the form.
- **Two elements compare by what they hold.** `a[x] == b[y]`, and `a[x] != 0`, use
  `CRUI_Array.SameValue`: as Floats every form is 0, so two topics were always the
  same and a stored one was never `!= 0`.
- **A `ref` filled from an array** and given to a quest command is declared `Quest`,
  and one given to `MoveTo` an ObjectReference (`symbols._FIRST_ARGUMENT`), so its
  assignment is cast. `SayTo`'s target and topic are cast where they are used.

### <a id="nested-arrays"></a>An array inside another

xNVSE's inner array is a reference: `let a["k"]["l"] := 2`, or a write through a
variable set from `a["k"]`, changes the one `a` holds. F4SE's
`Utility.VarToVarArray` and `VarArrayToVar` copy it (each unpacks into a C++
vector and allocates a new array), so such a write changed a copy nobody kept.
Party Banter 2's table of 28 companion pairs stayed 28 empty maps in play, and
no pair ever talked ([#710](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/710)).

- `F3NV_Arrays.ArrayOf(Var)` and `VarOf(Var[])` (`arrays.cpp` in F3NV.dll) hand
  over the array itself: the game counts a reference when a value holding an
  array is copied. A save keeps it as it kept F4SE's.
- `Ar_Copy` shares inner arrays, `Ar_DeepCopy` (`F3NV_Arrays.DeepCopy`) copies
  them too, as in xNVSE. While every read copied, the two were the same.
- **An absent key.** `Get` answers None, and `None as Int` leaves the compiler's
  temporary variable None: each later assignment to it in that function logs
  "Mismatched types assigning to variable named ::temp3". Such an error points
  at a read before it.

### <a id="calls-by-name"></a>Passing an array to a function called by name

`CallFunctionNoWait` and `CallGlobalFunctionNoWait` unbox each argument, then
Fallout4.exe (1.11.240, RVA `0x213f940`) requires its type to be exactly the
declared parameter type. An array sent through `VarOf` therefore needs
a `Var[]` parameter. A `Var` parameter refuses it with `Type mismatch for
argument 1.` and an empty stack, before the function runs, so an error check
that looks for a script name misses it. `TES4Polyfill.DispatchEvent` calls the
`TES4Event_*` wrappers this way.

## <a id="loops"></a>Loops, `Break` and `Continue`

`While`/`Loop` is a Papyrus `While`. `ForEach it <- arr` on an array
becomes an index loop over a copy of the array reference
(`TES4_Each<n>`, `TES4_EachIndex<n>`); `it` is set to
`CRUI_Array.Iterator(arr, i)`, a StringMap with `key` and `value` as in
xNVSE. A `ForEach` over anything else (a container, a form list) is kept as
a comment: those iterate engine objects CRUI_Array does not model.

Papyrus has no `break` or `continue`, so a loop that uses them gets two
flags: `TES4_Skip<n>` (cleared at the top of each pass) and `TES4_Break<n>`
(added to the loop's condition). `Continue` sets the skip flag, `Break`
sets both, and every statement after one that may jump is wrapped in
`If !TES4_Skip<n>`. A loop without either is emitted unchanged.

## <a id="functions"></a>User-defined functions

A script whose only block is `Begin Function {a, b}` becomes a script with
one `Global` function, `TES4Call`. xNVSE gives every call fresh variables, so
the script's variables become the function's locals. A Global function reads
no properties, so every form the converted code uses becomes an extra parameter
after the declared ones; a form left only in a note, or read into a number
(`GetBaseKarma X`), does not (JSawyer Ultimate: 8 wrong-type errors in the log). Each caller declares the same forms as `Auto Const`
properties under the same names, which the importer fills by name, and
passes them on: `Call Fn x` becomes `TES4_Fn.TES4Call(Self, x, SomeForm)`.
A caller whose every call sits in a kept-as-comment block (JSawyer
Ultimate's `NVJSawyerPreLoadQuestSCRIPT`, a `begin MenuMode 4` script)
declares none of them: about 100 unused NPC properties there bound NPC
bases to Actor types and filled the Papyrus log with wrong-type errors.
A function calling another passes the callee's forms too, so
`udf_fallout4.finish_calls` closes the set over the call graph after every
script has converted and rewrites the calls and declarations once.
A caller that declares a passed form as another type casts it to the
function's: The Frontier's `TFGenericScript` declares its own quest
`TFGenericQuest` as `Quest`, and `TFLoadMapMarkersFunction` takes it as
`FALLOUTNV_TFGenericScript`, which Papyrus will not convert implicitly.
A function that is its own event's handler (JSawyer's
`NVJSawyerEvOnStimpakUseCompanion`, the companion wheel's stimpak button) is
called from an event function on its own host quest, which passes `Self` as the
host. Both hold for a function with a result (`Int Function TES4Call`) as well; the
search for its header read only the ones without, and Freepost's drop box was handed
a form it had no parameter for.

A command with an implicit reference (`GetItemCount X`, `RemoveItem X`)
acts on the calling reference, `akCallingRef`; written bare in a Global
function it named nothing (Goodies' `GoodiesSecuritronUpgradeUDF`).

`SetFunctionValue v` sets the result variable; `Return` returns it.
Typed parameters (`Begin Function {ref rItem, int iCount}`) are declared
from the header. A `ref` one the function itself sets to a record is a `Form`:
Modern Night Vision's `UpdateEffect` falls back to a bottle cap, was typed
`MiscObject`, and refused the armor its callers pass
([#660](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/660)). A `Call` whose target is an expression
(`Call (GetFormFromMod ...)`) is left as a note: the function is chosen at
run time. A script with more blocks than its Function block keeps the
older instance `TES4Call`, which callers on Fallout 4 cannot reach
statically; the surveyed mods have none.

Dialogue results, quest stages, packages, patrol points, terminals and perks
call user functions too. Their scripts are assembled from several conversions,
so `udf_fallout4.calls_in` reads the calls back from the finished text, and
the forms are declared under the `ScriptName` line. Before this only scripts
(SCPT) got the forms: a result script calling a function that names a form
failed to compile with "Not enough arguments provided" (YUPDate's sink perk,
The Frontier's companion and achievement calls).

### <a id="function-result"></a>What a function returns

`let rForm := Call Fn` types `rForm` by what `Fn` returns. A function's type is
that of the first value its `SetFunctionValue` sets, known only once its script
converts, so `udf_fallout4.result_type` converts it on the first question and
keeps the answer for the run. Without it a base record's `Form` was assigned to
an ObjectReference (JSawyer's `NVJSawyerFnSafeBuildRef`, called for every item
it patches). The value may be an expression or a command as well as a variable:
Functional Post Game Ending's `SetFunctionValue GetGameDaysPassed 2281 10 13`
was typed Int, Fallout 4's compiler refuses a decimal there, the fallback
dropped the line, and the riots timed by it never ended. A decimal among several
values makes the function a Float, and a test's answer is cast to an Int. A variable typed Form is cast where a command needs a form list or
a spell.

### <a id="delayed-calls"></a>Delayed calls

`CallAfterSeconds`, `CallAfter`, `CallAfterFrames` and `CallWhen` each start a
function of the script on its own thread, which waits and then runs the lambda
or user function.

- **The delay** may be any expression; one that is not a number is worked out
  when the call is made and passed as `afDelay`.
- **Mode 1** counts in menus too (`Utility.WaitMenuMode`); 0 and none wait in
  the game only. Mode 2, menus but not a pause, waits as 0.
- **Arguments after the mode** go to the lambda or function. About 20 calls in
  the 80 trial mods pass some, and they were dropped.
- **The parameters are set after the wait.** They are the script's own variables,
  which a second call of the lambda sets too. One that some call gives a record is a Form:
  a weapon given to it was cast to a reference, and lost.
- **`CallWhen`'s flags** say who gets the arguments: 1 the function, 2 the
  condition. They may be written as a sum, `(1 + 2 + 16)`. The condition may be a lambda
  or a user function.
- `CallFunctionNoWait` takes an argument of exactly the declared type, no parent
  or child of it (Fallout 4's own `ScriptObject.psc` says so), so a reference
  travels as `Form` through a typed local, and an array
  [as a Var](#calls-by-name).

### <a id="lambda-variables"></a>Lambdas, their variables and their results

Papyrus has no function inside a function. A lambda becomes a function of the
script (`TES4Lambda1`, ...), so three things are worked out for it
(`source/lambda_scope.py`):

- **Its own variables.** In xNVSE each lambda is a script of its own, and two of
  them may call an `int` and a `ref` by one name. Such a variable is renamed
  `<name>_L<number>` where the types differ, in the lambdas inside it as well.
- **The variables around it.** On an instance script they are the script's own,
  shared. A user function's are locals, as a [result script's](#delayed-in-fragments)
  are, so the ones both sides name are passed after the lambda's parameters. The
  lambda gets a copy: what it sets there does not come back. Event handlers
  cannot be given any: 1 variable in 1 of the trial mods is lost so, and 14 in 7
  scripts were lost by delayed calls.
- **A lambda in a variable.** `ref rFn = (begin function {...} ... end)`, set
  once, is that lambda wherever `rFn` stands. `call rFn 3` runs it at once and
  gives its result, typed by its first `SetFunctionValue`. One started with a
  delay from two places stays a note.
- **Where one ends.** `{int iBtn} => expr` is one expression. An arrow at the end
  of its line starts a function of several lines, down to the line that opens with
  its closing bracket; the command's next arguments follow that bracket (Freepost's
  `CallWhen ({} =>` ... `) ({} => MenuMode == 0)`).

### <a id="delayed-in-fragments"></a>Delayed calls in a result script

`CallAfterSeconds`, `CallAfterFrames` and `CallWhen` in a dialogue result,
package or stage put their function on the fragment's own script, as on any
other. A fragment is one function, so the lambda does not see its variables:
the reference it runs on (`akSpeakerRef`) and any variable both sides name are
passed as arguments. Lambdas are numbered across all of a script's fragments.
Event handlers set from a result script stay a note.

### <a id="function-files"></a>Functions in files of their own

`CompileScript "<path>"` gives the function in a file under
`Data\NVSE\user_defined_functions` (`.gek` or `.txt`, one `begin Function`
each). A mod with loose scripts keeps nearly all its functions there: 885 of the
924 uses in the Nuclear Sunset modlist name the path as a literal, 862 of those a
file of the same mod.

- **The file is a script** named by its path in lower case:
  `CompileScript "Shovels Bury People/OnHit.gek"` is
  `F3NVFile_shovels_bury_people_onhit_gek`. `script_runner` adds the files the
  plugin's scripts and ScriptRunner files load, and those that they load in turn;
  no other file is converted.
- **A path may leave that folder:** `"..\CompileScript\ModernMinimap\MainLoop.gek"`
  is `Data\NVSE\CompileScript\ModernMinimap\MainLoop.gek`. Six surveyed uses are
  such, the main loops of Modern Minimap and Local Map Overhaul
  ([#647](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/647)).
- **The command is that name** (`source/file_functions`), put in when a script is
  read. `Call`, event handlers and delayed calls then take it as they take any
  function's name. A variable set once, to a file, is that name too.
- A path built at run time, and a file of another mod, stay in the comment they
  were.

**A ScriptRunner file that returns early.** JIP LN runs each file as a script, so
a `return` ends that file only. Ours run one after another in one quest script,
where it ended all of them, the load files of that start included. A file with a
`return` of its own becomes a function too when the mod has more than one file:
11 of the 38 such mods in that list have one.

## <a id="format-strings"></a>Format strings

`sv_Find`, `sv_Count`, `sv_Replace`, `sv_Insert`, `sv_Compare` and `sv_Set`
open with a format string, its values, then the string variable
(`kParams_sv_Replace` and its neighbors in xNVSE's `Commands_String.h`):
`sv_Replace "%.0f|%.0f", iOld, iNew, sStr` has two values before `sStr`. The
literal's specifiers say how many; at least one argument is left for the string.

### <a id="message-text"></a>The text of a message

`script_convert/message_format.py` fills the text of `Message`, `MessageBox`,
their `Ex` forms, the console prints and `sv_Construct`. As in xNVSE, `%r` is a
line break, `%q` a quotation mark, `%e` nothing and `%%` a percent sign, and
none of them takes a value. `%r` used to take one: the B42 Recoil message
`Update xNVSE.%rRequired version: 6.39 or higher.%rInstalled version: %g` showed
the version in place of the first line break and `%g` as it stands. A text that
is an expression (`MessageEx (player.AuxVarGetStr "*x" 4)`) is converted; it was
quoted as source text. In `MessageExAlt` and `MessageBoxExAlt` such a text can hold
specifiers, known only as the script runs, so
`F3NV_Extender.FormatText` (`message_box.cpp`) prints its specifiers then, with up to
four values; `%r` and `%g` used to show as they stand
([#711](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/711)).

Papyrus writes a Float as `50.000000`, so one that fills a specifier, or that `$`
or `ToString` makes a text, goes through `FormatText` too and prints as the
specifier says (`$` as `%g`: `50`). A `MessageExAlt` text can start with an icon, a
sound (`$name`) or a face (`#3`), each ended by a bar. A Fallout 4 notification has
none of them, so only what follows the last bar is shown.

### <a id="element-text"></a>An array element as text

An element is read as the type its place wants. A place that turned out to want text used
to cast the finished read again, `(CRUI_Array.Get(...) as Form) as String`, which is empty
for a string and a number; it now casts the element itself
([#752](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/752)). Nine lines in four mods.

## <a id="slices"></a>Slices of a string

`s[a:b]` is the text from character `a` to `b`, both included; one below 0
counts from the end, and a missing one is that end of the text. Outside the text
xNVSE gives an empty string. `TES4Polyfill.StrSlice` does the same, and
`s[a:b] = t` becomes `s = TES4Polyfill.StrSetSlice(s, a, b, t)`. At least 13 of
the trial mods use slices; each was read as one element of an array.

## <a id="not-converted"></a>Not converted

Left as `;NE:` notes: `Label`/`Goto`, `CompileScript` of a path that is not a
literal or not in the mod ([the rest](#function-files) converts), clicks on New Vegas's menus
([but the companion wheel's](#menu-clicks)), and MCM/UI commands. The new C-like syntax is not
read either; no plugin or loose file on hand uses it
([the count](../plans/fo4_modlists.md#loose-scripts)). Lambdas and `SetEventHandler` convert since 2026-11-30 (not
played) on scripts with an instance and for events FO4 has, and in
[user functions and variables](#lambda-variables); the rest (event handlers set
in a fragment, a variable set to more than one lambda) stay notes ([G18](fo4_plan_closing_drift.md#g18)). An array the converter cannot prove is an
xNVSE array (a cross-script one when the other script was not exported, or
an engine list such as `GetActorsByProcessingLevel`) reads as `None` with a
note.

## <a id="value-types"></a>The type of a value

xNVSE casts between numbers, tests, text and forms by itself, Papyrus only from
Int to Float. So every converted part of an expression carries its type
(`Raw.ptype`), and a call of one of our helpers has the type its own script
declares (`script_convert/call_types.py` reads it from `F3NV_Extender.psc` and
`TES4Polyfill.psc`). A value assigned to a variable of another type, stored with
`AuxVarSetFlt`, used in arithmetic (`2 - FileExists x`) or ordered
(`GetMapMarkerVisible < 2`) is cast. The right
side of `x *= a > b` keeps its brackets: it was written `x * a > b`, another
number.

## <a id="unknown-functions"></a>Functions the converter has no row for

`script_convert/data/extender_functions.json` lists every script function of
xNVSE, JIP LN, FOSE, JohnnyGuitar and ShowOff, and the games' own, with what it
returns, read from their command tables by
`tools/generators/gen_extender_functions.py` (3,594
functions: 3,029 numbers, 242 forms, 196 arrays,
127 strings). A bare read
(`GetDebugMode`), a read on a reference (`Ref.GetMapMarkerRep`) or a call
with arguments of one the converter does not convert is a `;NE: TODO` note
whose value has the function's own type: `0`, `None` or `""`. Before, a bare
or dotted one stayed a raw name and the whole script failed to compile:
TLD's `TLDQuestscript` (`GetMapMarkerRep`) and JSawyer Ultimate's
`NVJSawyer0ApparelPatcher` (`GetDebugMode`), with every script naming them.

## <a id="short-names"></a>Commands with a second, short name

xNVSE and JIP LN register many commands under two names (`DEFINE_COMMAND_ALT`):
`GBO` is `GetBaseObject`, `GetEqObj` is `GetEquippedObject`. The converter knew
only the long name of 23 of them, so a call by the short one became an empty
value. The parser now reads the short name as the long one
(`SHORT_NAMES`, `script_convert/source/parser.py`), unless the script declares
a variable of that name. In the Nuclear Sunset modlist (234 plugins and 241
mods with loose scripts) `GBO` is called 160 times in 36 mods, `GetEqObj` 204
times in 30 and `GFFM` 70 times in 11. No Fallout 3, New Vegas or DLC script
uses one, and no script at hand has one as a variable or an EditorID. A pair is
listed when the converter handles one of its names: add the short name with the
command's row.

The commands of weapons, armor and forms were added later, 46 names in all:
`GetObjectType` (`GetType`), `IsPA`, `GetWeapType`, `GetNumProj`, `GetClipSize`
and so on. 15 of 80 script-only mods call one, 72 times: `GetObjectType` 16
times in 4, `IsPA` 11 in 6. Until then `rNPC.GetObjectType == 42` was always
false, so a script's test for a person or a door never passed.

The games' own commands have two names as well. In the command tables of
`FalloutNV.exe` (845 commands) and `Fallout3.exe` (772), 308 have a second
name, and the converter knew only one of 50 pairs. Two of those are used:
`GetLineOfSight` (we had only `GetLOS`) by Point Lookout (6 calls), Old World
Blues (1) and Uncanny Valley (2), and `GetAR` for `GetActionRef` by one mod (14
calls). The Point Lookout calls make the swamp's hallucinations vanish when
looked at and appear only out of sight; the Old World Blues one lets the giant
roboscorpion use its weapon once it sees the player. Names a script could
mean otherwise (`this`, `save`, `an`, `craft`) are left out. JIP LN's `fSin`,
`fCos`, `fTan`, `fAsin`, `fAcos`, `fAtan` and `fAtan2` do what xNVSE's `dSin`
and the rest do, in degrees, and are read as those.

## <a id="ini-files"></a>Settings in INI files

JIP LN's `GetINIFloat` and its kind and ShowOff's `..._Cached` ones read and
write `Data\Config\<file>`, or the plugin's own INI when no file is named, through
`F3NV_Extender`. A mod's `Config` folder comes along with its assets. A path that climbs out of `Config`
(`..\MCM\Translations\x.ini`, `../nvse/...`) is refused, so such a read gives its
default.

- ShowOff's reads take the default to give when the setting or its file is
  missing: `GetINIFloat_Cached` is the short name of
  `GetINIFloatOrDefault_Cached`. Its default used to be dropped, so such a
  setting read 0: 527 of the 640 calls in the 80 trial mods give one.
- `GetINIFloatOrCreate_Cached` also adds the missing setting, but only to
  ShowOff's cache in memory; the file changes when the mod calls
  `SaveCachedIniFile`. It reads as the one above (141 calls), and adds nothing.
- `SetINIValue_Cached` and `SetINIInteger_Cached` write the file at once, so a
  change the mod never saves is kept, where FNV forgets it. The comment they
  may give is dropped. A value we can't convert writes nothing, so the setting
  keeps what it had. `SaveCachedIniFile`, `ReloadIniCache` and
  `ClearFileCacheShowOff` have nothing to do.

## <a id="editor-ids"></a>EditorIDToFormID

JohnnyGuitar's `EditorIDToFormID "<name>"` finds a record by its EditorID,
mostly one of a DLC or another mod that may not be there. Fallout 4 forgets
nearly all EditorIDs once a plugin is loaded, so the converter looks the name up
(`script_convert/named_records.py`) and writes one of two calls (`GetFormFromMod` with
an id written out gets the same). Both give nothing while the plugin is not installed,
as in FNV, and need no property (a [placed person](#placed-people) does):

- `Game.GetFormFromFile(<object id>, "<plugin>")` where the build keeps the source
  id: a game's record of most types, and every placed reference but people and creatures.
- `F3NV_Extender.FormNamedIn("<name>", "<plugin>")` where it may not: a type the
  games' builds number again (weapons, armor, ammo, consumables, people, creatures,
  sounds, combat styles, explosions and more, `_RENUMBERED`), a record an add-on
  puts in a master's id range, and any other mod's record, as a light plugin
  numbers them all again. `F3NV.dll` finds it by [name](#name-tables). For a record
  of the mod itself or a master it is `FormNamed`.

FalloutNV.esm's 71,778 named records show which types these are: all 254 built weapons,
2,823 NPCs, 780 creatures and 1,324 sounds have a new id. Before, such a look-up by id
found nothing, or another record: 34 of the 277 literal look-ups in 142 trial mods
(25 people, 3 weapons, 2 creatures, 2 combat styles, 1 armor, 1 explosion).

<a id="placed-people"></a>**Placed people and creatures are numbered again too**
(`npcs.ACHR_KEY`): all 6,301 of FalloutNV.esm's and all 5,348 of Fallout3.esm's. One of the
script's own plugin or a master is therefore a property, which the build fills by its
ledger. It is always named by FormID ([FormID properties](fo4_pipeline.md#formid-properties)):
Party Banter 2 gives Michelle the EditorID `rMichelle`, also a variable of the script. One of any other plugin is
`FormNamedIn`, which finds it only where a table has it. Before, the call had the FNV id
and gave `None`. In the 44 exported plugins with scripts, 7 of 7 look-ups of a placed person
were lost: Michelle in Party Banter 2, so Cass's round at the 188 never began, and six
people of Better Brotherhood.

The masters' records come first, then those of the games' own plugins, then the
imported mods', as far as they are exported. So a mod that asks for a Fallout 3
record, which FNV has only with Tale of Two Wastelands, gets it when the
converted Fallout 3 is loaded too. A name in none of them is `None`, with a
note: convert the mod again after exporting the one that has it.

The 80 trial mods have 364 such calls in 26 mods. Of the 352 names given as
plain text (two can be on one line), 49 are FalloutNV.esm's, 86 its DLC's, 127
Fallout 3's and 90 in no export here.

A name only the running script knows, put together (`"AuthorisationStamp" +
location`, which Freepost buys its stamps by) or read from an INI or JSON file, is
looked up by `F3NV.dll` in the [name tables](#name-tables).

An argument that is itself a command (`ListAddForm MyList (EditorIDToFormID
"X")`, `GetInCell (...)`, `SetStage (...) 5`) is converted and cast to the type
its place needs. Its text used to become a property nothing filled.

An item another mod adds in a master's id range (the courier packs' own, in
FalloutNV.esm's) has a name no plugin the script knows of holds. Goodies hands out eight
of them without the packs as masters. The compiled script still lists the ids, so where
as many of them as of its names belong to nothing here, each name is looked up as the
script runs (`resolve_scro_aliases`). Before, four of its scripts did not compile.

## <a id="name-tables"></a>Name tables: GetEditorID and names known at run time

Every record the converter makes from a source record has the source EditorID, after `FNV_`
or `FO3_`, in the built plugin. `F3NV.dll` (`names.cpp`, `plugin_names.h`) reads them from
the plugin's own file when a script first asks, so it always has the FormIDs of the build
that is installed, and no game or mod is built again for it. Only record headers are
read: under 0.1 s for FalloutNV.esm and 0.34 s for Fallout3.esm, once per game start. A plugin
without `FalloutHelpers.esl` as a master is not a converted one and is skipped. On 76
installed plugins its answers match a separate reader's.

Placed references are built without an EditorID. The build of a mod
writes theirs to `F4SE\Plugins\F3NV\Names\<plugin>.txt` (`fo4_import/spike/name_tables.py`);
when one of its scripts looks a name up as it runs, also those of both games' plugins, as far
as they are exported. People and creatures are in a table by their new id, so those of a game that is
no master of the mod are left out. Tables from builds before #757 have every record, by its source id;
the plugin's own names win over them.

A record that was not converted has no name here: the games' builds leave out what
nothing uses (993 of FalloutNV.esm's NPCs, 1,866 of its sounds).

- `EditorIDToFormID <text>` is `F3NV_Extender.FormNamed(<text>, "<plugin>")`: the
  mod's own record, then its masters' (the last first), then any loaded plugin's.
  FO3 and FNV share names, so the mod's own game comes first.
- `GetEditorID` (JohnnyGuitar) is `F3NV_Extender.EditorIDOf(<form>)`. A reference
  without a name gives its base's. A record in no table gives the EditorID Fallout 4
  keeps itself (quests, keywords, globals), else `""`. So does an actor base the
  game makes from a leveled list.

Of 142 built, listed and trial mods, 13 have `EditorIDToFormID` calls of this kind (44) and 12
have `GetEditorID` (23). Many read the name from an array, whose element is cast to
String (`PARAM_TYPES`): as a Form, the default, a text element is `None`. Not yet played.

### <a id="config-names"></a>Records only a config file names

The Frontier's cars (Master Build) need both: the script reads
`Config\TheFrontier\TFDC\<the car's EditorID>.ini`, and that file names the car's
sounds, weapon, key and wreck (`rSoundSkid=TFDCSquealSkid`). Its 152 names in 17 files are
all records of the mod, 119 of them sounds. A build leaves out a sound nothing it converts uses, so
when a mod's scripts look records up by name, its build makes each
record a setting in its `Config` INI files names (`script_runner.make_named`), before
the sounds and meshes are written. Before all this, using a car showed "Vehicle file not
found" and a destroyed one left no wreck. Not yet built or played.

## <a id="variables-by-name"></a>SetVariable and GetVariable

xNVSE's `[ref.]SetVariable <name> <number> [quest]` and `GetVariable` reach a
variable of another script by its name. Papyrus can do the same to a property
(`SetPropertyValue`), and a converted script's variables are properties, so they are
`TES4Polyfill.SetScriptVariable` and `GetScriptVariable`. Both take the names of the
scripts the owner can have: the one its variable is typed as, else every script,
the masters' included, that declares the name. The number is set as the type the variable
has. The Frontier copies a car's 70 handling settings from its INI this way, by
names the script never spells.

A note stays where neither the owner's script nor the name is known (a name and an
owner both from a JSON file), and where no script on hand declares the name. A
variable renamed because Fallout 4 reserves its name is found by a spelled name
only.

<a id="get-ref-variable"></a>`GetRefVariable` is for reference variables:
`TES4Polyfill.GetScriptForm`. On a number it gives no form in New Vegas either. Script
numbers are doubles, and the command keeps the low 32 bits of the variable
(`Commands_Script.cpp`, `eScriptVar_GetRef`), which are 0 for any small whole number. So
where every script declaring the name declares a number, the converter writes `None`.
Party Banter 2 asks 32 times whether a companion's `Waiting` is 0 or 1 this way: `== 0`
is always true and `== 1` never, there as here, so companions told to wait join its
talks in both games.

## <a id="actor-detected"></a>IsActorDetected

The game's own command, without an argument: whether anyone detects the actor.
`Fallout3.exe` `0x797800` calls `0x8D4E10`, which walks the loaded (high process) actors
and answers yes at the first **person** (vtable `+0x218`, true for `Character` only) whose
detection level of the actor is 3. Friends count, creatures and the player do not; one
in combat with the actor who has lost it for some seconds is passed over. FalloutNV.exe
has the same command (`0x5CDA20`), its code encrypted on disk.
`TES4Polyfill.ActorDetected` asks `IsDetectedBy` of the people within 5000 units, the
farthest FO3/FNV detect anyone. Party Banter 2 picks its 14 "EnemyDetected" talks by it;
before, they were never chosen.

## <a id="water-immersion"></a>GetWaterImmersionPerc

How much of an actor's height is under water, 0 to 1 (JIP LN; `FalloutNV.exe`
`0x885560`): the water surface less the actor's feet, by its height.
`F3NV_Extender.WaterImmersion` (`water.cpp`) does the same with Fallout 4's own water
surface (`0x518BA0`) and actor height (vtable `+0x340`). Anything but an actor reads
0. Before it was a note, so The Frontier's `< 0.5` test read as false and every car
said it had sunk.

## <a id="stop-sound"></a>StopSound, StopSoundAlt and IsSoundPlaying

JIP LN stops, or asks about, every playing copy of a sound; with a reference, only the
copies playing from it (`StopSoundAlt <sound> <ref>`; the other two take it as a second
argument, and a reference before the dot is not read). Papyrus can only stop a copy by the
number `Sound.Play` gave, which a second script does not have. `F3NV.dll` (`sounds.cpp`)
notes the number at `Sound.Play`'s one start (`0x1188F39`), by sound and reference, and
`F3NV_Extender.StopSound` and `IsSoundPlaying` use the game's own stop (`0x162DE20`) and
"is playing" (`0x162DE60`). A copy started less than half a second ago counts as playing,
as the game may not have started it yet.

Only sounds a script plays are known: not a record's own loop, nor one from before a
save was loaded. Master Build has about 115 `StopSound`, 16 `StopSoundAlt` and 22
`IsSoundPlaying`; Uncanny Valley and the Unofficial Fallout 3 Patch one each
([#573](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/573)). Not yet played.

## <a id="weapon-type"></a>GetWeaponType

A Fallout 4 weapon has no field for FNV's 14 weapon types, but the build gives
every converted weapon a keyword for its own (`FNV_WeaponAnim<type>`,
[type tests](fo4_perks.md#type-tests)). `GetWeaponType` reads that keyword in
`F3NV.dll` (`F3NV_Extender.GetWeaponFloat`, trait 20), so weapons already built
answer without a new build. One of Fallout 4's own weapons has none and gives
the nearest type: fists 0, one-handed 1, two-handed 2, pistol 3, rifle 5,
automatic 6, heavy gun 8, grenade 10, mine 11. Until then every weapon read as
0. Five of 80 script-only mods call it, 8 times, and Master Build 5 times.

`GetProjectileRefWeapon` and `GetProjectileRefSource` (who fired it) read a
projectile in the world (`F3NV_Extender.ProjectileForm`): its weapon at `+0x238`,
which Fallout 4's own hit copies (`0xE37220`), and its shooter's handle at
`+0x1A8`. Anything that is not a projectile gives `None`. 3D Grenade Indicator
and Master Build use them.

A command read on a reference without arguments (`ref.LNGetName`) is known by
`KNOWN_COMMANDS`. A handler missing there was taken for a variable of the
reference's script and stayed raw text the compiler rejects; `LNGetName` was,
29 times in 5 mods. Add a new handler that takes no argument to
`FALLOUT_HANDLED_COMMANDS`.

## <a id="default-open"></a>SetDefaultOpen

`SetDefaultOpen` sets the reference's "Open by Default" flag, then opens or
closes it at once without its animation (`FalloutNV.exe` `0x5CEBF0`). Fallout 4
scripts cannot set the flag, and `SetOpen` leaves the door in that state in the
save, so it converts as `SetOpenState` does. The door plays its animation. Used
by Uncanny Valley (16 calls), by no game or DLC.

## <a id="small-commands"></a>Small JIP LN commands on Fallout 4's own calls

| Command | Becomes | Calls in Nuclear Sunset |
|---|---|---:|
| `LNGetName` | the form's `GetName()`; a placed reference's base form's, as a reference has no name of its own | 268 |
| `GetGameDaysPassed` | the global `GameDaysPassed` | 139 |
| `DismemberLimb` | `Actor.Dismember`, with FNV's body part numbers as names | 95 |
| `IsInCombatWith` | whether the target is in `Actor.GetAllCombatTargets()` | 51 |
| `GetDistance2D` | the distance from the X and Y positions | 26 |

Added for Into the Deep and The Long 15 (calls in every mod at hand):

| Command | Becomes | Calls |
|---|---|---:|
| `RemoveItemTarget` | `RemoveItem` with its container argument, without a message | 13 |
| `StopIdle` | `TES4Polyfill.StopIdle`, as `PickIdle` ([how](fo4_idles.md#stop-idle)) | 56 |
| `GetPCDetectionState` | `TES4Polyfill.PlayerDetection()`: 3 in combat, 2 when anyone but a teammate detects the player, else 0. JIP's 1 (caution) is never given | 14 |
| `SetFullNameAlt`, `SetActorFullNameAlt` | the base record's `SetName`. F4SE does not save a changed name, FNV does | 11 |
| `GetGlobalTimeMultiplier` | 1: scripts divide `GetSecondsPassed` by it, and ours is real time already | 8 |
| `Clamp` | `Math.Min` of `Math.Max` | 6 |
| `GetItemValue` | The form's `GetGoldValue()` | 2 |
| `RemoveFormFromFormlist` | `RemoveAddedForm`, so only a form a script added | 6 |
| `ActorHasEffect` | the same test as `HasMagicEffect` | 5 |
| `SetOnDyingEventHandler` | the death event ([any reference](#engine-events)), a moment later than FNV's | 2 |
| `IsWeaponRanged` | the FormLists of the gun and launcher animation types | 1 |

Read as 0, `GetPCDetectionState` left Long 15's break-in tests always true, so
every burglary was seen, and `GetGlobalTimeMultiplier` divided by zero in the
timers of Into the Deep's elevators and radiation. Not yet played.

Not converted: `SetRefFlag 256` (a door's Inaccessible flag, which our build
turns into a lock; every call at hand comes with a `Lock` or `Unlock`),
`SetCombatDisabled`, `SetMapMarkerName`, `ShowBookMenu`, `SetLoadScreenTexture`.

`GetGameDaysPassed [year month day]` counts from that date in FNV, by default
2281-10-13, six days before the game starts. The converted games run on
Fallout 4's calendar, so the date is dropped and the count starts with the
game. Scripts nearly always compare two such counts, which gives the same
answer. Not yet played.

## <a id="quest-failed"></a>GetQuestFailed and FailQuest

A failed quest is completed too, in FNV and in Fallout 4: the engine's Fail
Quest sets both flags on the quest (`TESQuest` +0xF4, completed 0x02, failed
0x40; 0x66A9F0). Papyrus can ask only for the first, and cannot fail a quest.
`GetQuestFailed` therefore became nothing, and Dry Wells' "completed and not
failed" test passed for a failed quest as well; `if GetQuestFailed x == 0 && ...`
became `If 0 && ...` and never ran. The Nuclear Sunset list calls it 32 times.

Both now ask `F3NV.dll` (`quest_fail.cpp`): `F3NV_Extender.QuestFailed` reads
the flag and `F3NV_Extender.FailQuest` calls the engine's own function, which
is all JIP LN's does in FNV (0x60CAF0). The earlier `FailQuest` failed every
objective and stopped the quest without marking it failed, so the quest did not
read as completed or failed afterwards. Not yet played.

**As a condition (#604, not played).** The extenders' `GetQuestFailed` (index
8549) also gates lines, packages, objective targets and message buttons. No
Fallout 4 condition reads the failed flag, so each such line was left out. The
census: The Long 15 asks 237 times about 29 quests (219 lines, 7 packages, 9
objective targets, 2 buttons), 6 of them about 3 quests of FalloutNV.esm; Dry
Wells 42 times about 12 quests. FO3, FNV and their DLC never do.

It is written as `GetStageDone <quest> 65535`, a stage no quest has, and
`F3NV.dll` answers that one stage with the flag (`quest_fail.cpp`,
`HookStageDone`). The engine calls each condition through its command table
(0x2EEA120, 0x50 bytes an entry, the function at +0x40; 0x76A0E0) and hands
over the stage as written, so the DLL replaces `GetStageDone`'s pointer and
passes every other stage on. Without the DLL the test reads 0, not failed,
which is what nearly all of these ask for. Globals kept in step by the scripts,
as the [objective conditions](../commentary/record_convert_conditions.md#fallout-objective-conditions)
use, would miss a quest that belongs to a master: its stages are not the mod's.

## <a id="teammates"></a>GetTeammates and GetPlayerTeammateCount

FNV keeps a list of the player's teammates, one told to wait included. Fallout
4's `Game.GetPlayerFollowers()` holds only those following now, and others a
package treats as followers. The companion wheel already follows each
teammate as `SetPlayerTeammate` makes or drops it
(`F3NV_CompanionWheel.Following`), so `TES4Polyfill.Teammates` takes that list,
or the game's before the wheel has one, and keeps who still is a teammate.
Nuclear Sunset calls `GetTeammates` 30 times and `GetPlayerTeammateCount` 7;
Zion Trail's warning about bringing companions was `If false`. Not yet played.

## <a id="script-helpers"></a>Helpers a script carries

A conversion that needs state of the script's own calls a helper function
the script declares: `TES4_AnimPlaying` (IsAnimPlaying) and
`TES4_PCMovedCell` (JIP's GetPCMovedCell: 1 when the player's cell differs
from the one this script saw at its last call). `script_helpers.with_helpers`
appends each helper a script calls but does not define as `write_psc`
writes it, so a fragment script (terminal, dialogue, package, quest) gets
it as a record script does. Fifteen terminal fragments that read
IsAnimPlaying failed to compile without it (the 2026-11-13 builds).

## <a id="no-wait"></a>Natives that do not wait a frame

Papyrus runs a native on the game's own thread, once a frame, unless it
carries F4SE's `kFunctionFlag_NoWait`. A script that reads and changes a few
hundred records one value at a time then waits a frame for each: in the
recorded test runs each of Agua Fria's perk patches took about 80 ms, of
which the native itself was about 3 µs, one pass took 64 s on average and up
to 163 s when passes overlapped, and `iXPBase`, set at the end, was not there
after 45 s. `AnyThread` (`extender.cpp`) now gives the flag to the natives
that read or store single values or hold a lock. The rest keep waiting,
because they grow or shrink an engine list or act on an actor: the base
inventory, effect list and leveled list changes, `FormFlags`, `SetOpenKey`,
`SetBaseKarma`, the INI writers and the weapon calls. Not yet timed in game.

## <a id="loaded-type"></a>GetLoadedTypeArray gives converted forms only

In FNV the array holds the game's and its mods' records. In Fallout 4 the
same engine list also holds Fallout4.esm's and its DLC's, so a mod that
patches every weapon patched those too, and took that much longer.
`GetLoadedTypeCount` and `GetLoadedTypeSlice` leave out every plugin the
converter did not write. FNV's creatures (43) and leveled creatures (44)
are Fallout 4 NPCs and leveled NPCs, so 42 and 45 give those too and 43 and
44 give none; a mod that walks both visits each form once.

## <a id="weapon-out"></a>SetWeaponOut and a refused draw

FO4's draw (`0xC5D5A0`) starts an animation action. When the action cannot
start, because the actor is in another one, it sets the weapon state to 1
("wants to draw") and returns; nothing asks again. That is why the same
`SetWeaponOut 1` check passed in one test run and failed in the ones before
and after it. `TES4Polyfill.SetWeaponOut` now starts `FinishWeapon`, which
asks again twice a second, for up to five seconds, while the state is still
waiting (`F3NV_Extender.RetryWeapon`); a holster asked for meanwhile clears
that state, so it is not undone. `SetWeaponOut 0` used to do nothing, because
Papyrus has no call for it; it now goes through `SetWeaponDrawn`, the same
engine call JIP uses. `SetAlert 1` draws the same way. Not yet played.

## <a id="engine-events"></a>Events of any reference

A Fallout 4 remote event needs one reference to listen to. xNVSE's
`SetEventHandler` does not: `OnStartCombat ... "second"::PlayerRef` is every
actor that attacks the player, `OnLoad ... "first"::Stimpak` every placed
stimpak. Where the handler names a single reference, the remote event is still
used; otherwise the script calls `F3NV_Extender.ListenForEvent`, and `F3NV.dll`
(`events.cpp`) joins the game's own event source:

| xNVSE event | Fallout 4 event | First form | Second form |
|---|---|---|---|
| `OnStartCombat` | `TESCombatEvent`, state 1 | the actor | its target |
| `OnDeath`, `SetOnDyingEventHandler` | `TESDeathEvent`, once dead | the dead | the killer |
| `OnHit`, `SetOnHitEventHandler` (JIP LN) | `TESHitEvent` | who was hit | the attacker |
| `OnLoad` | `TESObjectLoadedEvent`, loaded | the reference | none |
| `OnMagicEffectHit` | `TESMagicEffectApplyEvent` | the target | the magic effect |
| `OnSell` | `TESContainerChangedEvent` | the item | the player |
| `SetOnFastTravelEventHandler` (JIP LN) | none; the engine's one call to fast travel (`0xD56D2D`) | the reference the player lands at | none |
| `OnCrosshairOn`, `OnCrosshairOff` (JIP LN) | none; see [the crosshair](#crosshair) | the reference | none |

A filter passes when it is the event's form, that reference's base, or a
FormList with either. An FNV magic effect in a FormList becomes the family
keyword (`TES4FX_<effect>`) that every converted copy of the effect carries, and
an effect passes when the list has one of its keywords. A filter naming a record
the build did not make registers nothing: `None` is no filter, so Goodies' fire
handler once ran for every effect in the game, and up to 983 calls waited at once
([#394](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/394)). A filter in a
script variable is passed as it is; empty, it is no filter in xNVSE either. A
match starts `TES4Polyfill.EngineEvent`, which calls the script's `TES4On_<event>_<handler>`. As in xNVSE, listeners last until the
game closes. Differences: the handler runs a moment after the event instead of
inside it, and `Ar_List` filters stay a note.

**Fast travel** used to be Papyrus's `OnPlayerTeleport`. That has no argument, so a
handler that takes the marker was never called, and it also fires at every load
door, where Fast Travel Expenses would have charged its fee
([#653](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/653)).

### <a id="handler-this"></a>Whom a handler runs on

JIP LN runs some handlers on a reference, which their code reads as `this`, and gives them
fewer arguments than the event has:

| Command | Runs on | Arguments |
|---|---|---|
| `SetOnHitEventHandler` | who was hit: anyone, without a filter | none |
| `SetOnCrippledLimbEventHandler` | whose limb it is | the limb, as Fallout 4's actor value, not FNV's number (no mod on hand uses it) |
| `SetOnUseAidItemEventHandler` | who used the item | the item |

A lambda is a function of the script that registers it, where `this` was that script's own
quest. Such a lambda now gets the reference as its last parameter, `akCallingRef`; a user
function gets it as its caller. `SetOnHitEventHandler` used to listen to the player only
and to pass the target and the attacker, so Enhanced Creatures' handlers, which start
with `ref r5T = this`, did not compile
([#717](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/717)). Events of xNVSE's own
`SetEventHandler` run on nothing. Not yet played.

### <a id="actor-value-events"></a>Actor value changes

JohnnyGuitar's `SetOnActorValueChangeEventHandler <1|0> <handler> <flags> <code>`
runs a handler when one of the player's values changes;
`SetOnNPCActorValueChangeEventHandler` takes a filter before the code and hears
everyone else, or all of them for the base record xMarker. About 100 exports at
hand use them 23 times in 9 mods, once for others
([#658](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/658)).

Papyrus has no such event. Fallout 4 tells an actor value of a change in one
place (`0xCC9E80`), which every setter and modifier of an actor's value reaches
with the old value and the change, as FNV's do at the call JohnnyGuitar hooks.
`F3NV.dll` takes the one call in it (`0xCC9FCB`, `events.cpp`) and keeps
JohnnyGuitar's rules: a change shows only when the value rounded down differs,
the values come rounded down unless flag 1 is set, and flag 2 gives the value the
actor really holds. The handler gets FNV's value code, the old value and the new
one, after who changed for others. `TES4Polyfill.StatEvent` starts it, a moment
after the change.

A value Fallout 4 has no counterpart for (Chameleon, 49) and a handler for every
value at once stay a note. A value that changes because another did (carry weight
with Strength) sends nothing, in FNV either. Not yet played.

**A sale** is an item other than caps moving from the player to the vendor or
the vendor's chest while the barter menu is open; Fallout 4's own sell event
fires only for items with a script or a unique ID. Fallout 4 moves everything
when the trade is accepted, and Papyrus waits for the menu to close, so by then
there is no sold reference: `GetSoldItemInvRef` gives the item's base form,
`GetRefCount` on it the number sold (`SoldCount`), its condition reads as full,
and `GetMenuTargetRef 1053` the last sale's vendor.

`GetMenuTargetRef` also answers for the container menu (1008), the dialogue
menu (1009) and the companion wheel (1075).

**Still notes:** ShowOff's quest and objective events. Not yet played.

### <a id="before-activation"></a>Before an activation

`SetEventHandlerAlt "ShowOff:OnPreActivate" <function> 0::<activated> 1::<by whom>`
runs a function before something is activated, on the activated reference, and
`SetFunctionValue 0` in it stops the activation
([#711](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/711); Freepost's drop
boxes, one door in Party Banter 2.0). The filters count from 0, unlike `first::`
and `1::` of xNVSE's own events. `2::1` runs a function only while nothing has
stopped the activation, and the highest `"priority"::` runs first (1 when left out).

Every activation in Fallout 4 is one call of `0x5144B0`, and Papyrus cannot answer
inside it. `F3NV.dll` (`activation.cpp`) therefore answers "not activated" for one
that a function wants, as the game does for a blocked reference, asks the functions
in turn, and makes the same call once the last one let it through, a few frames
later. `BlockActivation` would not do: the filter is mostly a base record, for every
box made from it. The same activation again within a second counts as one key press.
A script's own `Activate` from its `OnActivate` (default processing only) is not
asked about again.

A function that sets no result stops nothing in xNVSE, though its result reads as 0.
So the result of a function some script registers for this event starts as 1. A
lambda as the handler stays a note; no plugin on hand has one. Not yet played.

### <a id="new-game-handlers"></a>New game handlers

`SetEventHandler "NewGame" <function>` runs the function when a game starts, not
when a save loads. The script asks `F3NV_Extender.NewGame("<script>:<function>")`,
which answers true once for each function in a game no save was loaded into. Until
[#711](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/711)'s first test the
name was the script's alone, so only the first of several functions ran: Freepost
sets two, and its drop boxes hang on the second. F4SE's new game message comes
from the main menu's New alone (`0x106FA20`), so a game a `coc` starts, every
laptop test, had none; it now counts as new.

### <a id="started-saves"></a>Start-up work and saves

A mod's start-up script runs at New Vegas's start menu (`begin MenuMode 4`): it
reads its INI into temporary values (names with `*`), and sets its event
handlers, which the game then holds until it closes, whatever save is loaded.
Fallout 4 runs the script only once a save is loaded, and a Papyrus event
registration lives in that save. Three rules make up for it:

- **Temporary values outlast a load,** as in JIP LN, which clears only the saved
  ones (`internal/serialization.h`, `ProcessDataChangedFlags`). Keywords from
  `AssignKeyword` do too. Clearing them set Freepost's storage to carry nothing
  after a second load, since its script reads the INI once per launch.
- **A save whose scripts never started up counts as a new launch.** The co-save
  lists the scripts that asked `GetGameRestarted` or `GetGameLoaded` (`STRT`). When
  one that asked since launch isn't in the loaded save's list, every script starts
  up again with no temporary value: a script may skip its start-up when a
  temporary value says it is done. F3NV.log says `scripts start up anew` or `scripts
  go on`. A start-up script that multiplies a record's value multiplies it twice
  then, as nothing puts the record back.
- **A start-up quest runs the load handlers it sets for the save it started in**
  (`TES4_JustLoaded`, from `OnInit`): `PostLoadGame` came before it could listen.
  A new game runs only its `NewGame` handlers.

### <a id="message-box-buttons"></a>Message boxes with a function

JIP LN's `MessageBoxExAlt <function> "^title^text|button|button"` shows a box whose
title and buttons come from the text, and gives the function the number of the
button pressed, from 0. Papyrus shows only a Message record's buttons, so
`F3NV_Extender.ButtonBox` (`message_box.cpp`) queues the box with the call
`Message.Show` ends in (`0x1078F50`). A box without a button gets OK. A script that
greys out a button through the menu's tiles (`SetUIFloatAlt "MessageMenu\..."`) has
no effect: the button can be pressed. Not yet played.

## <a id="crosshair"></a>What is under the crosshair

`F3NV.dll` (`crosshair.cpp`) answers these ([#633](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/633)):

| Script | Fallout 4 |
|---|---|
| `GetCrosshairRef` | `F3NV_Extender.CrosshairRef`: the reference Fallout 4's own crosshair picked, the one the HUD names |
| `ObjectUnderReticle <min> <max>` | `F3NV_Extender.RefInSight`: a ray, for anything between those distances |
| `SetEventHandler "OnCrosshairOn"`, `"OnCrosshairOff"` | `F3NV_Extender.ListenForEvent` |
| `PlaceAtReticle <base> <count> <min> <max>` | `TES4Polyfill.PlaceAtReticle`, at `F3NV_Extender.AimPoint`: where a shot along the crosshair would end |

- **The ray** is cast as the game's own grab casts one (0xD6B8DA): from the
  camera, on the item picker layer. That layer meets people, bodies, items,
  furniture, doors, statics and the ground, and no triggers or water. The first
  thing hit is the answer, so somebody behind a wall is not seen; the ground
  gives `None`. In third person the distances count from the player, not from
  the camera behind them.
- **`PlaceAtReticle`** is the game's own command (FNV `0x5DF040`), and three
  calls use it, all for Euclid's C-Finder: its targeting light and the strike
  of ARCHIMEDES II ([#865](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/865)). FNV casts from the player's eyes along
  the camera, on the projectile layer, no farther than `max` or 50,000 units.
  With nothing in the way the spot is the ray's far end. It puts one object
  there, turned as the player is, and gives 1; or gives 0 when no loaded cell
  holds the spot. It reads the count and the least distance and uses neither.
  Ours does the same. bhkPickData keeps the hit's distance, and its
  `GetHitFraction` (`0x1878C70`) divides that by the ray's length. Papyrus's
  `SetPosition` picks the cell from the new position (`0x514F80`), so the spot
  may be cells away.
- **The events** come once a frame at most, when the reference changes: Off for
  the old one, then On for the new. None is sent while a save loads. Both rules
  are JIP LN's. `"OnCrosshairOn:27"` hears only references whose base has that
  FNV type code (27 container, 28 door), and `"first"::` filters work as for the
  other events.
- **A sleeper in a converted bed** is under the crosshair, not the bed: the
  picker is redirected before scripts read it (`sleeper.cpp`).
- `GetCrosshairWater` reads as `None`: Fallout 4's crosshair does not pick water.

Fallout 4 lets the player activate things from its own distance, so a reference
can come under the crosshair a little nearer or farther than in New Vegas. Not
yet played.

## <a id="compass"></a>The compass, cloaks and the map marker

| Script | Fallout 4 ([#650](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/650)) |
|---|---|
| `IsCompassHostile` (JohnnyGuitar) | `F3NV_Extender.CompassHostile`: the test Fallout 4's own compass makes (`0xDA55C0`), at FO3/FNV's range |
| `IsActorInvisibleToPlayer` (ShowOff) | `F3NV_Combat.HiddenFromPlayer`: cloaked, and the player has no Enhanced Sensors; the test V.A.T.S. makes |
| `GetCustomMapMarker` (JohnnyGuitar) | `F3NV_Extender.CustomMapMarker`: the marker the player set, the player's `+0xBC4` |

Fallout 4's compass shows only enemies in combat with the player. FNV's also
shows those that would attack. Not yet played.

## <a id="pip-boy-mode"></a>GetPipBoyMode

JohnnyGuitar gives the engine's own state: 0 closed, 3 open, 4 closing, the rest on
the way up. Papyrus knows open or not, so it reads 3 or 0
([#626](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/626)). Not yet played.

## <a id="load-doors"></a>Load doors

`IsLoadDoor` (xNVSE) is `F3NV_Extender.LoadDoor`, and `GetTeleportDoor` (JIP LN) and
`GetLinkedDoor` (xNVSE) are `TeleportDoor`: both read the reference's teleport data,
as the originals do. Papyrus has only `GetTeleportCell`
([#654](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/654)). Not yet played.

## <a id="get-refs"></a>GetRefs and GetRefsInCell

`GetRefs <type> <depth> <taken> <distance> <angle> <base>` and
`GetRefsInCell <cell> <type> ...` list the references of the loaded cells
([#644](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/644)). Papyrus cannot:
`FindAllReferencesWithKeyword` refuses an empty keyword (`0x1155430`) and gives
an empty array, so every type but the actor ones used to find nothing.
`F3NV_Extender.RefsInArea` (`cell_refs.cpp`) walks the cells as the game's own
search does (`0x2DAA30`):

- **Depth** counts exterior cells around the player's: 0 that cell, 1 three by
  three, -1 all that are loaded. An interior is its one cell. The worldspace's
  persistent references count by where they stand, at -1 in a loaded cell:
  WastelandNV's persistent cell has 1,592 people and creatures from all over the
  map, which filled the list. `GetRefsInCell` counts from
  the cell it is given, and lists nothing when it is given none.
- **Type** is the FNV code: 0 any, 200 any actor, 201 any item, 42 people, 43
  creatures (told apart by race, as `GetIsCreature` does), 51 projectiles, which
  Fallout 4 keeps in a list of their own. The player is never in the list.
- **Distance and angle** are measured from the calling reference, and ignored
  without one. A base form limits the list to its references.
- Weapon mods, caravan cards, chips and caravan money are miscellaneous items in
  Fallout 4: 31 finds them, their own codes (103, 115, 108, 116) nothing.
- A list holds 120 references, the nearest when there are more; xNVSE's has no
  limit. An item somebody took is deleted here, so `<taken>` changes nothing.

Not yet played.

## <a id="input"></a>Keys, controls and gamepad buttons

| Script | Fallout 4 |
|---|---|
| `SetOnKeyDown/UpEventHandler <handler> <1/0> [key]`, `SetEventHandler "OnKeyDown:28"` | `F3NV_Extender.ListenForInput` |
| `SetOnControlDown/UpEventHandler <handler> <1/0> [control]`, `"OnControlDown:13"` | the same |
| `SetEventHandler "OnButtonDown:8192"` (a gamepad button mask) | the same |
| `SetOnTriggerDown/UpEventHandler <handler> <1/0> <0 left, 1 right>` | the same |
| `IsKeyPressed`, `IsControlPressed` | `KeyPressed`, `ControlPressed` |
| `GetControl`, `GetAltControl` | `ControlKey` |

F4SE's own key events never reach a script while the Pip-Boy is open, and give
Windows key codes. So `F3NV.dll` (`input.cpp`) looks at the keys once a frame,
as JIP LN does, and takes the numbers FNV scripts use: DirectInput scan codes,
mouse buttons from 256, the wheel as 264 and 265. A handler gets the number it
was called for.

- **Keys** are heard everywhere, menus included; **controls** only while no
  menu is open. Both rules are JIP LN's.
- **A control** (0 to 27) is what the player bound to Fallout 4's control of the
  same purpose: a script listening for FNV's Activate hears Fallout 4's. Two have
  none: Grab (27) is always Z, and Wait (15) is the converter's own wait key.
  A gamepad's stick is not heard as Forward, Back, Left or Right.
- **Turning one off** without a key ends every key of that handler.
- The handler runs a moment after the press, not inside it; a script keeps the
  game from acting on a key by [switching it off](#switched-keys).
- Handlers last until the game closes, as in FNV.

The DLL calls `TES4Polyfill.InputEvent`, which starts the script's
`TES4On_<event>_<handler>`. The name is all that identifies a handler, so a
function turned off in another script than the one that turned it on is found;
a lambda's name also carries its script's.

## <a id="switched-keys"></a>Keys a script switches off or presses

| Script | `F3NV_Extender` |
|---|---|
| `DisableKey`, `EnableKey <key> [mask]` | `SwitchOffKey` |
| `DisableControl`, `EnableControl <control> [mask]` | `SwitchOffControl` |
| `IsKeyDisabled`, `IsControlDisabled` | `KeyOff`, `ControlOff` |
| `TapKey`, `HoldKey`, `ReleaseKey <key>`, `TapControl <control>` | `TapKey`, `HoldKey`, `TapControl` |

Every button the game hears passes one function,
`BSInputEventQueue::AddButtonEvent` (`0x1673C00`), called from two places
(`0x16760DF`, `0x1676205`); menus, the player's controls and our own Wait key
all read that queue. `F3NV.dll` stands in for the function at both:

- **A key switched off** never reaches the queue. If the game had it down, it
  hears one release. As in xNVSE, `OnKeyDown` and `OnControlDown` handlers still
  hear the key, and `IsKeyPressed` reads it as up.
- **A tapped or held key** is queued like a real one: down with the seconds so
  far each frame, then a release. Only the game gets it, not Windows.
- `DisableControl` works on what the control is bound to at that moment, a key
  and a mouse button, never a gamepad button. That is xNVSE's rule too.
- `mask` 1 is the player's own presses, 2 scripts' presses, 3 or none both.
- It lasts until the game closes, and no save keeps it.

In the mods counted, Advanced 3rd Person Camera switches off the change of view
(control 13) while its own key works, and The Frontier's vehicles tap the
Pip-Boy's control to open it for a driver. With `UsePOVKey = 2`, not its
default, the first mod keeps the key off and tells a tap from a hold by JIP's
`AuxTimer` commands, which do not convert: the player could then no longer
change the view.

Three handler families of the same mods stay notes. `SetOnRenderUpdateEventHandler`
and JohnnyGuitar's `SetJohnnyOnRenderUpdateEventHandler` (15 lines) move tiles of
New Vegas's own menus every drawn frame, and Fallout 4 has neither the tiles nor a
script fast enough. `SetOnPlayGroupEventHandler` (31 lines) names animation groups,
which Fallout 4 does not have.

## <a id="main-loop"></a>SetGameMainLoopCallback

`[ref.]SetGameMainLoopCallback <handler> <1/0> [frames] [modes]` (`SGMLC`) runs
a function every so many frames, on the reference it was called on or the
player. `F3NV_Extender.SetMainLoop` does it from the game's own loop:

- **Frames count as sixtieths of a second,** and none runs more often than ten
  times a second (`frames` 1 to 6 are the same). A Papyrus function cannot run
  every frame.
- **A turn that has not returned is not started again;** the next waits.
- `modes` adds 1 for game mode, 2 for menu mode and 8 to end it at the next load.
  A callback on a reference that is gone ends.

What FNV did on each frame, such as moving something smoothly, therefore steps.

## <a id="menu-clicks"></a>SetOnMenuClickEventHandler

A click handler names a tile of one of New Vegas's own menus. Of the 33 uses in
the 80 mods counted, 32 act on tiles Fallout 4 does not have (the start menu's
rows, the map, hacking, repair and mod menus), and stay notes. The companion
wheel is the one such menu this project shows, so a handler on its buttons is
registered for `MenuClick:1075:<tile id>`, which `F3NV_CompanionWheel` sends
with FNV's menu id, tile id and tile name before the button acts.

A handler that ends in `SetFunctionValue` converts without that line: neither
game reads an event handler's result here.

## <a id="texts"></a>Descriptions, objectives and disabled messages

The game does not keep a description in memory: `TESDescription::Get`
(`0x30EA10`) reads it from the plugin file whenever a menu, F4SE's
`GetDescription` or `Message.Show` asks. `F3NV.dll` (`texts.cpp`) answers first
with the text `SetFormDescription` gave. A form that has no description in
Fallout 4 (a miscellaneous item, so most converted weapon mods) is left alone.

`SetMessageDisabled` makes a message, or each one in a FormList, empty and no
longer a box; Fallout 4 shows nothing for such a message. `SetObjectiveText`
changes the text of the objective itself. None of the three is kept in a save,
in JIP either: the mods set them again at each load. `GetOptionalPatch` is
always 0, because JIP's optional patches do not exist here. `SetCellFlag`
converts for flag 5, a public cell (`Cell.SetPublic`), the only one the
surveyed mods change. Not yet played.

## <a id="base-karma"></a>GetBaseKarma reads the source record

Fallout 4 keeps no karma, only our alignment keywords, which `SetBaseKarma`
rewrites. `GetBaseKarma` was read as 0. JSawyer Ultimate reads four people's
karma as its good, very good, evil and very evil values and gives them to
others, so each of those lost its alignment. Of a named actor the converter now
writes the record's `ACBS.Karma`; of a variable it stays a note.

A person placed once is passed as the placed actor, which `SetBaseKarma` used
to turn away: 16 of the people JSawyer names, such as Colonel Hsu and the King
([#1000](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/1000), not built). It
changes their base now (`BaseOf`). The people of a list are passed as the
list's entries.

## <a id="vendor-lists"></a>AddItemToLeveledList and PipBoyRadio in the games' own scripts

Neither had a conversion, so both were notes in the base games too:

| Command | Lines left out |
|---|---|
| `AddItemToLeveledList` | Honest Hearts 11, Old World Blues 5, Lonesome Road 4, Point Lookout 2: the DLC's goods never reached the vendors |
| `PipBoyRadioOff`, `PipBoyRadio 0` | 30 over FO3, FNV and nine DLC: the radio played on through captures and endings |
| `PipBoyRadio 1`, `PipBoyRadio tune` | FO3 1, FNV 2, Dead Money 1, Old World Blues 2 |

The first is `TES4Polyfill.LeveledListAddForm`, the others
`Game.TurnPlayerRadioOn` and `Game.SetPlayerRadioFrequency`. A save past the
quest stage that adds the goods doesn't get them.

## <a id="set-base-form"></a>SetBaseForm puts another item in the item's place

JIP LN changes a reference's base in place. Papyrus can't, so
`TES4Polyfill.SetBaseForm` places a reference of the new base at the old one,
gives it the old one's owner and disables the old one. The old reference keeps
its base, so a script reading it back still sees the old item. JSawyer Ultimate
is the only user: it swaps stimpaks and purified water lying in the world as
they load, and skips references made in play, so the new item is left alone.

## <a id="operators"></a>Operators

xNVSE's precedence (`ScriptUtils.cpp`, the operator table):
`||`, `&&`, equality, comparison, `|`, `&`, `<<`/`>>`, `+`/`-`,
`*`/`/`/`%`, `^`, then the unary `!`, `~`, `-`, `$` (to string), `#` (to
number), `*` (unbox) and `&` (box). A command after a unary operator takes its
arguments first: `!IsFormValid rA || b` is `!(IsFormValid rA) || b`. `^` becomes `Math.Pow`; the bitwise
operators become F4SE's `Math.LogicalNot`/`LogicalAnd`/`LogicalOr`/`LeftShift`/`RightShift`.
`::` (pairs) and `->` occur only in event-handler calls, which stay out of
scope; `->` stays Morrowind's member arrow.
