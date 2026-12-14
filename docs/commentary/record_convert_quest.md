# tes5_import/base/object_scripts.py - quests and quest scripts

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `record_convert/dialogue/quest.py`, `script_convert/converter.py`, `record_convert/dialogue/converter.py`, `tes5_import/base/object_scripts.py`, `script_convert/constants.py`

## Why an actor script must move to its placed reference
<a id="actor-script-relocation"></a>

**Code:** `tes5_import/base/object_scripts.py:_relocate_actor_scripts_to_refs`

Three independent reasons an actor script MUST live on the reference, not on
the base `NPC_`/`CREA`:

1. **`GetVMScriptVariable(ref, "::var_var")` reads the property off a script
   attached to the *reference named in param1*** (the ACHR), not off the base
   record — verified against Skyrim.esm, where 100% of vanilla func-630 package
   conditions name a REFR that carries its own VMAD holding the variable. A
   base-attached script propagates to instances for property *access* (fragment
   writes work), but the condition *read* fails, so the quest package never wins
   its arbitration and the actor stays put (Pinarus/FGC01Rats,
   Arielle/MG04Restore, ~142 actors).

2. **Reference events never fire on a base-attached script.** `OnPackageEnd` and
   friends are declared on `Actor`/`ObjectReference` (vanilla Scripts.zip);
   `NPC_` is an ActorBase, so an event-driven script bound there is inert. This
   silently killed every converted quest that sequences on package completion —
   CharacterGen sets stage 12 from Renote's `OnPackageEnd`, so the chain stopped
   at stage 10 and the Emperor/guards had no `GetStage ==` package to select at
   all.

3. **Self-reference calls have no target on a base record.** A bare `enable` /
   `moveto` / `startcombat` acts on the calling REFERENCE; an ActorBase is not
   one, so the call does nothing. Oblivion's standard scripted-entrance idiom is
   an initially-disabled placement whose own GameMode block enables it on a cue,
   which makes this the difference between the actor appearing and never
   existing — Celebro, the Nehrim intro companion, was absent from the start
   cell for exactly this reason (`MQ00CelebroScript`:
   `if GetStage MQ00 == 5 / enable`).

Vanilla does exactly this split: instance-identified logic lives on the ACHR
(masterAmbushScript, 464 placements), while generic per-actor behaviour stays on
the base (WIDeadBodyCleanupScript, defaultGhostScript).

The script is COPIED onto the reference; the base keeps its entry. A reference
whose VMAD names the same script as its base gets ONE merged instance, not two
(measured in a Nehrim save: `NQRatte02`'s base and its two placed rats all carry
`NQ00Ratte02Script`, and each rat has exactly one instance). Removing the base
entry — the old "single placement" rule — stripped the script from every actor
spawned from that base at runtime: Nehrim's rat holes `PlaceAtMe` the rat
bases, and a spawned `NQRatte01`/`NQRatte03` had no `OnDeath`, so the respawn
ring died after one spawn. Vanilla keeps `Actor` scripts with `OnDeath` on the
base (`WIDeadBodyCleanupScript`: 210 NPC_, 0 ACHR), so reason 2 above does not
hold for `OnDeath`.

## Bugs found and FIXED on this branch
<a id="bugs"></a>

### 1. `End ;comment` silently dropped whole event blocks — the biggest find
[script_convert/converter.py](../../script_convert/converter.py) `_parse_source` only recognized a bare `end`
line. Shivering Isles scripts end blocks with `End ;OnActivate`, `End GameMode`, etc. — the End line fell
into the block body and the block was **silently discarded** (and a following `Begin` also discarded the
accumulated previous block). 15 scripts were affected, 11 of them quest-critical: the entire OnActivate
of `SE09AddItemsScript` (four `SetStage SE09` calls — **SE09 Ritual of Ascension was uncompletable**),
`SE02OrcCaptainScript` OnDeath, `SEDoorToShiveringIslesScript`, `SE02GatekeeperScript`,
`SERelmynaVerenimScript`, `SEJayredIceVeinsScript`, `SE09AltarScript`, `SE09BodyPartActivatorScript`,
`BejeenScript`, `EyeOfNocturnalScript` (Daedric quest Nocturnal), `SE04FelldewScript`.
**Downstream casualties:** SE10 stage 3 and SEObelisks stage 90 are set by SE09's stage-200 result — three
quests healed by one fix. Fix: recognize `End` + trailing comment/label, close an open block when a new
`Begin` starts, keep an unterminated final block.

### 2. Reserved-EditorID properties never bound in VMAD (MS14 uncompletable)
`_safe_property_name` renames a quest EditorID that collides with a vanilla Skyrim script (`MS14` →
`myMS14`) in the generated Papyrus, but the VMAD binders looked the **sanitized** name up as an EditorID,
found nothing, and silently skipped the binding → `myMS14` was None at runtime and every
`myMS14.SetStage(...)` in 8 dialogue fragments plus the attached scripts did nothing. **MS14 (Nothing You
Can Possess) was uncompletable.** Fix: `resolve_property_formid()` in
[script_convert/constants.py](../../script_convert/constants.py) reverses the `my` rename on lookup miss; used by
both the INFO-fragment binder ([record_convert/dialogue/converter.py](../../record_convert/dialogue/converter.py)) and the
object-script binder (tes5_import/base/object_scripts.py). Verified: TIF props
now bind `myMS14 → 01017606`, and SE09AddItemsScript's props now include `SE09` + all activator refs.

### 4. LIGH records never got their object-script VMAD
`convert_LIGH` was the only script-capable converter that hand-rolls its header and never spliced
`get_object_vmad()` — so `SE06FlameOfAgnonSCRIPT` (sets SE06 stages 9/190, the Flame of Agnon mechanic)
was converted+compiled but attached to nothing. Fixed in
tes5_import/record_types/items.py; all other types go through
`_common_header_subs`, which splices it.

### 5. QUST VMAD declared fragments the .psc doesn't define
The importer's fragment filter counted a whitespace-only (`"\r\n"`) stage result script; the psc
generator's filter (`script.strip()`) didn't. `TES4_QF_E3` and `TES4_QF_SEObelisks` VMADs referenced a
`Fragment_Stage_0100_Item_0` that doesn't exist. Fixed by aligning the importer filter
([record_convert/dialogue/converter.py](../../record_convert/dialogue/converter.py) `_quest_stage_fragments`).

## Defects found and fixed (round 4)
<a id="defects-2-2-2-2"></a>

### R4-1. Oblivion's three crime flags collapsed into one, and were read as gold

TES4 keeps three independent per-faction booleans — `GetPCFactionMurder`,
`GetPCFactionAttack`, `GetPCFactionSteal`. Murder and Attack were **both** mapped
onto `GetCrimeGoldViolent()`, making them indistinguishable, and all three were
compared against the source's `== 1`, which against a *gold amount* means
"exactly 1 gold of bounty" — a value no crime ever produces.

The collision is not theoretical: two scripts test murder and attack in the same
`if`/`elseif` chain, deliberately distinguished.

* `FGExpulsionScript` — `GetPCFactionMurder BlackwoodCompanyFaction` expels
  immediately; `GetPCFactionAttack BlackwoodCompanyFaction` only expels once
  `FGD08Infiltration` reaches stage 70. With both branches identical the elseif
  was unreachable and the stage gate destroyed.
* `TGCastOut` — the entire Thieves Guild expulsion driver. Stage 20 (attack) and
  stage 30 (murder, which also increments `MurderCount`) were the same test, so
  stage 30 was dead.

Census of all 64 call sites (SCPT/INFO/QUST) settles how to fix it: **every read
is `== 1` and every write is `0`.** Not one site writes 1 — the engine sets these
flags, scripts only test and clear them. So a synthesized global (the round-2
`TES4GoldFenced` pattern) cannot work: nothing would ever set it.

Skyrim keeps `GetPCFactionMurder` (`0x10C3`) and `GetPCFactionAttack` (`0x10C7`)
as condition functions but exposes no Papyrus native for any of the three, and
SKSE adds none (checked `references/skse64-master`). It also **dropped Steal
entirely** — opcode `0x10C5` is `GetPCEnemyofFaction` in Skyrim, not
`GetPCFactionSteal`. What *is* reachable is the crime-gold split, and Skyrim's
CRVA prices murder and assault separately:

| | Murder | Assault | Trespass | Pickpocket |
|---|---|---|---|---|
| vanilla CRVA (all 14 real crime factions) | **1000** | **40** | 5 | 25 |

The 25x gap is the discriminator. Reconstruction:

```
Steal  → GetCrimeGoldNonViolent() > 0
Attack → 0 < GetCrimeGoldViolent() < 1000
Murder → GetCrimeGoldViolent() >= 1000
```

Constants live in `script_convert/constants.py` (`TES4_MURDER_BOUNTY` etc.) and
the importer writes the same numbers, so the two sides stay in step.

## Defects found and fixed (round 1)
<a id="defects-2-2-2-2-2-2-2"></a>

### 1. `GetInCell` matched one cell instead of the whole prefix family

The big one — **167 of 396 `GetInCell` calls were permanently false.**

TES4 matches the `GetInCell` argument as an EditorID **prefix**, not an
identity, so `GetInCell Chorrol` is true in all **86** cells whose EditorID
starts with `Chorrol` (`ChorrolCastle`, `ChorrolMagesGuild`, `ChorrolExterior*`,
…). Oblivion leans on this so heavily that **62 CELL records exist purely as the
named anchor of a family** and hold no refs at all — several say so in their own
`FULL` field:

```
00024802  Chorrol           FULL=Dummy Cell
0001EFDB  CloudRulerTemple  FULL=Dummy cell for GetInCell
000319D9  Bravil            FULL=Dummy cell so GetInCell function will work
```

The converter emitted `ref.GetParentCell() == Chorrol`, comparing against an
empty anchor cell the player can never stand in — so the test never passed.
MQ02's Chorrol and Weynon Priory stage advances were both dead this way.

Census over all scripts:

| | args | calls |
|---|---|---|
| matched >1 cell (broken) | 91 | **167** |
| matched exactly 1 cell (fine) | 124 | 229 |

Largest families: `IC` 431 cells, `Anvil` 91, `Leyawiin` 91, `Skingrad` 87,
`Chorrol` 86, `Bravil` 85, `Bruma` 72.

**Fix.** `CrossRefGraph.get_cell_family()` resolves the prefix family from the
CELL index; the `GetInCell` handler emits a generated per-family helper
(`TES4_IsIn<Name>`) and calls it. A single-cell match still emits the plain
equality, so nothing regressed. Families are keyed case-insensitively, so
`Chorrol` / `chorrol` and `SummitMistManor` / `Summitmist` share one helper.

Files: `script_convert/cross_ref.py`, `script_convert/converter.py`,
`script_convert/pipeline.py`.

Result: **87 distinct helpers across 109 scripts, 302 call sites.**

Two traps hit while implementing this, both worth remembering:

* The CK compiler rejects a local named `parent`
  (*"function variable parent already defined in the same scope"*), so the
  helper uses `TES4_parentCell`.
* **Fragment scripts assemble their own file.** `QF_*` (quest stage) and `TIF_*`
  (INFO) bodies called the helper but never emitted it, giving
  *"undefined function TES4_IsIn…"*. `convert_fragment` now preserves
  `_cell_families` across calls and both pipeline paths append
  `get_cell_family_helpers()` — the INFO path only when `has_script`, since
  `conv` does not exist otherwise.

## Verified-correct behaviours from round 6 (do NOT "fix" these)
<a id="section-2-2-2"></a>

* **`SetAV Aggression 40` → `SetActorValue("Aggression", 2)`** (`MG08`, `MG14`,
  `MG09`). TES4 stores aggression 0-100; TES5 defines it as a 0-3 enum
  (xEdit `wbAggressionEnum`) and rejects an out-of-range write outright. The
  bucketing mirrors the record-side thresholds in
  `tes5_import/record_types/actors.py`.
* **`If (X.GetCrimeGoldNonViolent() > 0) as Int == 1`** (`MGExpulsion02Script`,
  `DarkExiledScript`). The parenthesisation looks wrong but Papyrus is
  left-associative, so it reads `((expr) as Int) == 1` — the round-2 chained
  Bool/Int rule. Compiles clean under the CK compiler.
* **`if MenuMode == 0` → `If 0 == 0`** (`Dark18MotherScript`). Permanently true,
  and that is correct: Skyrim's `OnUpdate` never fires while a menu is open, so
  the guard's condition always holds where the body now runs.
* **`GetSecondsPassed` → the fixed poll interval** (`Dark18MotherScript`). Every
  timer increments by `0.1` and the loop re-registers at `0.1`, so
  `TraitorTimer > 48` really is ~48 seconds.
* **Dropping the 4-argument `Say`'s speaker override** (`Dark02WateryScript`'s
  `CapDoorRef.Say Dark02PirateDoor 1 DarkPirate6`). Round-3 rule — but see
  round 8, which re-derived *why*: the "emitting ref is already the intended
  speaker" reasoning given here is wrong (`CapDoorRef` is a door, `DarkPirate6`
  an NPC_). The drop is still correct, for the reasons recorded in round 8.
* **`GetQuestRunning X == 1` folding to `X.IsRunning()`** (`MG16Script`), and
  `GetIsCurrentPackage X == 1` to a bare equality (`Dark03AccidentsScript`).
* **`MG16Script`'s comment promising to "add Amulet to her inventory" while the
  code never does.** The omission is in the TES4 original; reproducing it is
  fidelity.
* **`FGD02Script`-style faithful reproduction of source oddities** — `MG09Script`
  has a stray backtick and an `if` block nested inside a branch it does not
  belong to, and `MGMageConversationFollowScript` has an unbalanced extra
  `endif`. Both are in the originals and both convert without changing meaning.
* **`GetSitState` keeping the raw 0/2/3/4 encoding** (`Dark03AccidentsScript`'s
  `>= 1`). Round-3 verified.

## <a id="quest-conversion"></a>QUST conversion: what the module owns

**Code:** `record_convert/dialogue/quest.py`

Split out of `dialog_converter.py`, which had grown to 2,759 code lines. The
seam was chosen by counting call-graph edges across every candidate cut, not by
the file's own section banners -- those claim seven sections, but one connected
component of 34 functions spans four of them. The minimum cut leaves 4 edges,
all running one way: dialogue reads `compute_quest_priorities`,
`_quest_state_ctdas`, `_has_quest_state_condition` and `_bark_choice_gate_bytes`
from the quest module, and nothing in the quest module imports dialogue.

### <a id="engine-globals"></a>Engine globals: dropping the record is half the contract

**Code:** `tes5_import/record_types/common.py` `convert_GLOB`

Skyrim already ships `gamehour`, `gamedayspassed`, `gameday`, `gamemonth`,
`gameyear` and `timescale` at the SAME FormIDs Oblivion uses, so `convert_GLOB`
emits no record for them -- our own copies would only be duplicate EditorIDs.

That is only half of it. VMAD properties naming those globals must also be
bound UNSHIFTED, via `constants.ENGINE_GLOBAL_FORMIDS`; they must not be
shifted into our index. For a long time only the record-dropping half existed,
which left every such property bound to a nonexistent form.

An earlier comment credited `script_convert._GLOBAL_CANONICAL` with fixing the
references. It does not -- it only canonicalizes the NAME.

One converter runs for all stages: `convert_fragment` deliberately accumulates
`_property_refs` across calls, which is how the QF_ generator collects the union
of every fragment's references.

### <a id="global-default-overrides"></a>Global default overrides

**Code:** `tes5_import/record_types/common.py` `_GLOBAL_DEFAULTS`

Nehrim's `VarDistantBlur` (default 1) turns on a fake depth-of-field effect.
`DistantBlurSphereQuestScript` moves `NDistantBlur.nif`, an inward-facing
`refractF` sphere with a 5,700-unit radius (0.4 scale indoors), onto the player
every tick. Converted to Skyrim refraction (fire bit, strength 0.25, one 512²
normal map stretched over the whole sphere), it draws as a vertical band that
slides everything behind it right to left. Skyrim's weather imagespaces already
carry vanilla depth of field, so the global ships as -1, Nehrim's own "off"
value: the quest does nothing and `DistantBlurSphereScript` disables the sphere.
The diary item (`GlobaltagebuchScript`) can still switch it back on.

Census of the ~100 `refractF` shapes in the Oblivion, Nehrim and Morroblivion
exports: this sphere is the only one with every normal inward (others 0.00–0.75)
and the largest by far (next is the 722-unit Oblivion gate). That geometry test
was the non-hardcoded alternative considered.

The override changes only the record's default. A save that already stored the
global keeps its value.

### <a id="resolving-target-markers-per-stage"></a>Resolving target markers per stage

**Code:** `target_runtime_conditions` / `quest_objectives` in
`record_convert/dialogue/quest.py`; the override builder regenerates the same run.

Oblivion gates each `QSTA` with conditions, mostly `GetStage <op> N` on the
quest's own FormID -- "show this marker during this part of the quest". Those are
settled at build time with `GetStage == stage_idx` (`GetStageDone N` as
`stage_idx >= N`), since in Skyrim the displayed objective already stands for the
stage. The chain is an AND of OR-groups (type-byte bit 0 ORs with the NEXT
condition): a group one settled gate satisfies is dropped, a group left with
nothing to test kills the target on that objective, and every other condition
becomes a CTDA on the `QSTA`.

Those runtime conditions are not rare: 433 of Oblivion.esm's 2,115 target
conditions (`GetQuestVariable` 154, `GetDeadCount` 105, `GetInCellParam` 69,
`GetInCell` 67, `GetScriptVariable` 16, others 22) and 35 of Nehrim.esm's 242.
They are what picks one of SE02's eight Gatekeeper refs (quest variable 26) and
switches the Jayred/Relmyna markers between the arrows and tears branches.
Treating them as passing -- the previous design -- lit every candidate at once:
twelve markers on SE02 objective 7, seven of them on disabled refs.

`GetStage` on ANOTHER quest is a runtime fact too, and stays a CTDA.

Oblivion evaluated target conditions on the player: SE11b's tree target, placed
in `XPMilchar03`, is gated `GetInCell XPMilchar03 == 1`, which is only meaningful
of the player. A Skyrim target condition's subject is the target itself, and
vanilla writes player tests as Run On = Reference `PlayerRef` (GetInCell 131,
GetItemCount 60, GetInWorldspace 30 of the Skyrim.esm QSTA CTDAs), so every
converted Subject condition is retargeted there. Oblivion's own target
conditions never set Run On Target (0 of 2,115; 0 of 242).

Known gap: the override builder has no `script_vars`, so a translation plugin
that changes a variable-gated target reads the variable through the
unresolved-name sentinel (value 0).

### <a id="authored-objectives"></a>Authored objectives (FO3/FNV)

**Code:** `tes5_import/dialogue/quest_falloutnv.py`, called from `convert_QUST`.

An export carrying `Objective[]` blocks
([what FNV authors](fo3fnv_export_records.md#objectives)) is written
verbatim: `QOBJ` = the authored index, `FNAM` 0, `NNAM` = the authored text,
one `QSTA` per target with the target's own conditions after it (Skyrim.esm
carries CTDAs under QSTA the same way). Targets become forced-reference
aliases through the same `alias_by_fid` table the derived path fills, so
alias packages and the ANAM count are unchanged.

The derived objective-per-journal-stage path is skipped for such a quest, and
the quest is journal type 8 (Side) whether or not any stage has `CNAM` text:
most FNV stages have none, and a type-0 quest never lists in the journal no
matter how many objectives its scripts display.

Target conditions go through `convert_ctda_list_with_strings` so a
`GetQuestVariable` gate (160 of FNV's 1,229 target conditions) becomes the
`GetVMQuestVariable` read with its CIS2 name, rather than a dropped marker.

## FO3/FNV stage log text is not journal text (2026-09-30, untested in game)
<a id="fallout-stage-log-text"></a>

**Code:** `dialogue/quest.py` `_stage_log_entry`, `_quest_has_journal`

FO3/FNV's Pip-Boy lists quests by their objectives; a stage's Log Entry text
never displays, and authors used it for notes. FO3 `CG03Test` ("G.O.A.T. script
quest") holds one stage per skill with notes like "Check if barter skill (skill
1) is now one of the 3 highest skills?"; written as Skyrim `CNAM` journal text,
the G.O.A.T. put that helper quest in the journal for good. For a Fallout
source a stage entry keeps its QSDT and conditions but no `CNAM`, and log text
no longer makes a quest's DNAM type visible: only authored objectives do.
