# TES4 → TES5 actor conversion

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `record_convert/record_types/actor_common.py`, `npc.py`, `creature.py`

Why the actor converters are shaped the way they are. `actor_common.py` holds
what NPC_ and CREA both need; `npc.py` and `creature.py` hold what only one of
them does.

## <a id="crime-factions-derived"></a>Crime factions are derived from the scripts

Oblivion's crime functions read per-faction flags the engine maintains for any
faction the player can offend; there is no TES4 "this is a crime faction" flag
to carry across. Skyrim instead requires Track Crime (DATA bit 6) plus nonzero
CRVA amounts before it accumulates crime gold at all, so the set has to be
derived.

Scanning the scripts is the generic way: whatever faction a plugin actually
tests with `Get/SetPCFaction{Murder,Attack,Steal}` is by definition one whose
crimes it tracks. Matching is on EditorID rather than FormID, so a plugin
defining its own crime faction gets the same treatment as vanilla's `0005D556`.

SCTX arrives with `\r\n` still escaped; the regex only needs the function name
and its first argument, so no unescaping is needed.

These are the GUILD factions a script asks about. The bounty guards act on is
a separate crime faction per realm, which every NPC reports to through `CRIF`;
see [fo4_runtime_crime.md](fo4_runtime_crime.md#bounty-realms).

### <a id="fallout-crime-factions"></a>FO3/FNV major crimes make the victim's Track Crime factions enemies (built 2026-10-02, untested in game)

**Code:** `record_types/crime_falloutnv.py`, `convert_FACT`, `npc._crime_faction_of`,
`static_scripts/TES4_FalloutCrime.psc`, `base/story_nodes.py`.

FO3 and FNV keep no bounty. The GECK's Category:Crime states the rule:

- **Major crimes** (assault, murder) make the victim *and every faction of
  the victim flagged Track Crime* enemies of the player. That flag is FACT
  `DATA.Flags2` bit 0, set on 112 of Fallout3.esm's factions and 188 of
  FalloutNV.esm's.
- **Minor crimes** (theft, pickpocketing, trespass) make only the victim one.
- The faction's "player is an enemy" flag clears when the crimes behind it
  expire. Scripts set and clear it with `SetPCEnemyOfFaction`,
  `ClearFactionPlayerEnemyFlag` and `ClearActorsFactionsPlayerEnemyFlag`, and
  read it with `GetPCEnemyOfFaction` and `GetActorFactionPlayerEnemy`.

Skyrim has the same per-faction flag (`Faction.SetPlayerEnemy`, and the
condition `GetPCEnemyofFaction`). It only notices a crime against an actor
that has a crime faction, though: `OnStoryKillActor`'s crime status is "0 = No
crime Faction for target". So the conversion has two halves.

**Detection.** An FO3/FNV NPC's `CRIF` is the first listed of its own Track
Crime factions; an NPC in none gets no `CRIF`. A Track Crime FACT converts
with Skyrim's Track Crime flag and the vanilla crime amounts, but Arrest and
Attack On Sight are off. No FO3/FNV class carries the Guard flag (0 of each
game's CLAS records), so the bounty Skyrim keeps on that faction moves no one.
Which of an NPC's tracking factions holds it therefore changes nothing, though
it matters a lot how many NPCs have the choice to make: 425 of FO3's 781
tracked actors are in two or more Track Crime factions, and 1,476 of FNV's
2,690.

**Consequence.** `TES4_FalloutCrime` does what Fallout's crime list did. Four
quests sit under each of Skyrim.esm's kill event (`0x13010`, after its last
child `WIKillEventsBranchNode`) and its assault event (`0x2C494`, after
`WIAssautRememberNode`), on Shares Event nodes. They follow the exes' rule,
not the GECK's ([which factions](../reference/fallout_crime_and_aggression.md#faction-enmity)):
a person's murder (`ActorTypeNPC`) by the player or a teammate sets every
Track Crime faction the victim is in, from the `TES4TrackCrimeFactions` list,
as the player's enemy, seen or not; an assault crime by the player, or a
creature's death, sets only each one the victim or an actor in the player's
cell that detects the player (`TES4Witnesses`, SKSE's cell scan) shares.
Converted `SendAssaultAlarm` runs the same assault rule on the victim it
picks (`TES4AssaultAlarm`). Two nodes sharing a previous sibling is vanilla-legal:
`WIAssaultNode` and `WIAssautRememberNode` both follow `DBSuspensionAssault`,
and the rules plugin's kill node follows `WIKillEventsBranchNode` too.

**The script commands.** Papyrus can set the flag but has no read for it, so
every converted set goes through `TES4_FalloutCrime.TES4SetEnemy`. That also
keeps `TES4PlayerEnemyFactions`, a FormList the save carries, in step. The
converted reads test that list:

| Source command | Uses (FO3 / FNV) | Converted to |
|---|---|---|
| `SetPCEnemyOfFaction F n` | 0 / 11 scripts, 8 INFOs | `TES4SetEnemy(F, n != 0, list)` |
| `ClearFactionPlayerEnemyFlag F` | 2 / 2, 1 INFO | `TES4SetEnemy(F, False, list)` |
| `GetPCEnemyOfFaction F` | 0 / 5 scripts | `TES4IsEnemy(F, list)`; dialogue conditions keep the native function |
| `ref.ClearActorsFactionsPlayerEnemyFlag` | 1 QUST / 0 | `TES4ClearActor(ref, list)` |
| `ref.GetActorFactionPlayerEnemy` | 0 / 3 | `TES4AnyEnemy(ref, list)` |

Before this, all of them converted to `;NE:` markers or a constant 0.

**Open: expiry.** FO3 clears a faction's flag once its crimes expire. No game
setting holds that time (the GECK's examples assume 3 days), and the Fallout
wiki only reports that towns forget. Until the duration is read out of
Fallout3.exe, a flag set by a crime stays until a script clears it.

TES4 has no `Flags2`, so Oblivion keeps the realm faction.

Superseded designs:
- **One Track Crime faction per realm, Attack On Sight.** It put all of FO3
  in `TES4CrimeFaction_Fallout3`. Killing Ellen DeLoria in Vault 101 turned
  Megaton hostile (2026-10-01 play-test).
- **The largest of the NPC's own tracking factions as `CRIF`, with Attack On
  Sight.** It kept a town on one faction, but member count is no FO3 rule. It
  still reported a crime to one faction instead of all of them.

### <a id="evil-factions"></a>Members of an Evil faction are no crime victims

TES4, FO3 and FNV FACT `DATA.Flags` bit 1 is Evil (xEdit `wbDefinitionsTES4`,
`wbDefinitionsFO3`): any crime against a member carries no bounty (UESP
Oblivion talk:Factions). Skyrim has no such flag; an actor is a crime victim
exactly when it has a crime faction. So an NPC whose factions, this plugin's
or a master's, are ALL Evil gets no `CRIF` and no crime-faction membership,
the same treatment as one that attacks on sight. Guard classes keep theirs.

🛑 **One non-Evil faction makes the actor a victim again** (same UESP page:
"as soon as they are in a single non-evil faction they cause a bounty").
Morroblivion puts nearly every actor in `0factMorrowind` (Hidden + Evil) beside
its town or guild faction. Testing ANY Evil faction stripped crime status from
3,120 of Morrowind_ob's 3,146 NPCs; only 749 are in Evil factions alone. In
Oblivion.esm the two readings give 886 and 770, and in Nehrim.esm 325 and 269.
All of `AbtruennigeMagier`'s members are in that faction alone.

Aggression alone cannot catch this: Nehrim's `AbtruennigeMagier` mages in
`NQ00Karick` have Aggression 5, so they were written as crime victims and the
player got a bounty for the hit the quest asks for. Census: 117 Evil factions
in Oblivion.esm, 25 in Nehrim.esm, 44 in FalloutNV.esm, none in Morrowind.esm.

## <a id="aggression-tiers"></a>Aggression and confidence are TIERS, not scalars

Both games gate combat on the SAME two axes, only renamed, so the mapping
models the TES4 rule directly rather than bucketing aggression alone.

**TES4** (UESP Oblivion:Aggression / Oblivion:Disposition): an actor attacks a
target when `disposition(actor→target) < aggression - 5`. Starting disposition
toward the player ≈ the actor's Personality, shifted by race/faction reactions;
"enemies are programmed to have NEGATIVE dispositions towards you." Aggression
≤ 5 never attacks; ≥ 106 attacks anyone regardless of disposition.

**TES5** replaces the 0-100 disposition scalar with a discrete combat reaction
(Enemy/Neutral/Friend/Ally) and makes aggression a TIER saying which reactions
it will attack:

| Tier | Name | Attacks |
|---|---|---|
| 0 | Unaggressive | nobody unless provoked |
| 1 | Aggressive | Enemies on sight |
| 2 | Very Aggressive | Enemies AND Neutrals on sight |
| 3 | Frenzied | anybody on sight |

**The key point:** aggression is not "how hostile is this actor", it is "WHICH
REACTION TIER does it attack". Who it is hostile TO lives in the faction graph,
in BOTH games. UESP Skyrim:NPCs#Aggression states it directly: "Together with
the FACTION RELATIONSHIP COMBAT MODIFIER this governs whether the NPC initiates
combat". The player is a Neutral to anyone with no relation to PlayerFaction,
so tier 2 is the line between "hunts its faction enemies" and "hunts you".

Worked through for Nehrim's Benno, a dog in MarauderFaction + BanditFaction
with aggr=30, Personality=10:

    Benno → a bandit : 10 + (-100) = -90 < 25   → attacks   (Enemy)
    Benno → player   : 10 +     0  =  10        → no faction relation at all

MarauderFaction and BanditFaction relate ONLY to each other (-100) and to
CreatureFaction (+20); NEITHER has any relation to PlayerFaction. Benno is
aggressive toward MARAUDERS, not toward you — and Oblivion's own CreatureDog
carries byte-identical data, which is why UESP lists Dog under "Aggressive
Animals" while the dog still never mauls the player on sight.

That is the whole bug the current rule avoids: collapsing a per-target rule
onto one global tier and then resolving it against the player. Any actor whose
hostility is expressed purely as faction relations must land on tier 1 — the
faction graph (converted faithfully into XNAM Group Combat Reaction) then does
the targeting exactly as it does in vanilla Skyrim, whose own horses, deer,
elk, cows, goats, foxes and sabre cats are ALL Aggression 0 for the same reason.

### The calibrated rule

UESP Oblivion:Animals draws the exact distinction needed for the dogs: randomly
generated dogs "are Bandit or marauder dogs ... that are hostile towards you,
ALTHOUGH THEY WILL NOT NECESSARILY ATTACK ON SIGHT", while "the other dogs in
the game are all pets of townspeople and are friendly". "Hostile but not on
sight" is precisely tier 1; "on sight" is tier 2.

Two terms decide it:

* **Prey membership** — vanilla's marker for harmless. Its 43 members are
  horses, deer and sheep, several at aggression 100, so no aggression threshold
  can exclude them (this is what broke earlier attempts).
* **The attack MARGIN**, `(aggr-5) - disposition`: how decisively the TES4 rule
  fires. Measured across Oblivion's creatures, known predators have a median
  margin of 48 and tame animals -47, while Benno scores just 8 — hostile in
  principle, not a threat on sight.

FO3/FNV does not go through any of this: it already stores both axes in the
TES5 enums. See
[record_convert_falloutnv_actors.md](record_convert_falloutnv_actors.md#aggression-is-already-a-tier).

## <a id="confidence-tiers"></a>Confidence: only Cowardly or Foolhardy, plus an own-health threshold

**Code:** `record_convert/actors/confidence.py`, `attack_score.py`; scripted
changes in [script_convert.md](script_convert.md#confidence-through-the-polyfill).

The two engines mean different things by confidence, so no tier ladder can map
one onto the other:

- **Oblivion** (Oblivion.exe, below): an actor flees when its flee score beats
  every attack it could make. Confidence, its own health and its own best attack
  all count; the enemy plays no part. UESP's "percentage of health lost before
  fleeing" is wrong: Confidence 60 or more never flees in Oblivion.esm, and a
  weak Confidence 10 animal flees on sight.
- **Skyrim** (CK wiki AI Data Tab; 1.6.1170): tiers 0-3 flee when the actor's
  strength divided by its enemy's falls below the tier's setting.
  `fConfidenceCowardly/Cautious/Average/Brave` are 1000 (exe default) / 0.375 /
  0.15 / 0.0375 in Skyrim.esm; the table at 0x1fd51e8 maps tier to setting.
  Strength (0x6b66b0) is current Health ÷ (1 − armor reduction), so it is an
  effective-hit-point ratio; the flee test at 0x70ac60 is
  `setting > own ÷ enemy`, and the combat group re-sums both sides every
  `fCombatThreatRatioUpdateTime` (5 s, 0x80a5f0). Only Foolhardy (4) never flees.

The Nehrim intro shows the difference. The twelve trolls at the Shadowshriek
Mine exit (`MQ00troll01Ausgang`) are authored with Health 1 and Confidence 80 so
they charge through Merzul's wall of fire and die at it (their script kills any
troll within 300 units of a fire marker). Under the old ladder (80 → Brave) a
1-HP troll against the player or Merzul (365 HP) scored far below 0.0375 and ran
away at once, and Merzul walked through the fire after them.

So every converted actor is Cowardly or Foolhardy, which switches Skyrim's
strength comparison off, and Oblivion's own rule decides between them.

### <a id="flee-margin"></a>The flee margin

With M = max(threshold, best attack score), solving F > M for health gives

`flee when (1 − health) × Q > margin`,  `Q = fAIFleeHealthMult ÷ −fAIFleeConfMult`,
`margin = Confidence + (M − fAIFleeConfBase) ÷ −fAIFleeConfMult`.

Q is 20 for Oblivion.esm and 40 for Nehrim. Margin ≤ 0 flees on sight
(Cowardly), margin ≥ Q never flees (Foolhardy), and in between the actor is
Foolhardy until health falls to 1 − margin/Q. Margin rises by exactly the change
in Confidence, so a script's SetAV only shifts it.

- Every TES4 actor joins hidden `TES4ConfidenceFaction` at rank = its authored
  Confidence and `TES4FleeMarginFaction` at rank = its margin. The attack term
  is capped at Q (it can only mean "never"), and Fleeing Disabled sets it to Q.
- An actor inside the window carries the `TES4ConfidenceFlee` ability: one
  effect per rank k = 1 … ⌈Q⌉−1, conditioned `GetFactionRank(margin) == k AND
  GetActorValuePercent(Health) <= 1 − k/Q`. The engine re-evaluates ability
  conditions itself.
- Each effect's script (`TES4_ConfidenceFlee`) calls
  `TES4Polyfill.ApplyConfidence` on start and finish, which picks Cowardly or
  Foolhardy from the live margin, health and Q. Changing the tier mid-fight
  restarts the fight ([why](script_convert.md#confidence-restarts-combat)).
- Q lives in the Constant global `TES4FleeHealthScale`, read by the effect
  script and by `TES4Polyfill.SetConfidence`.

The factions, global and ability are created by the masterless plugin and
adopted by a dependent through `master_index.find_by_edid`, like
`TES4NoFallDamage`. Vanilla has no constant-effect Demoralize to copy (all 21
of its Demoralize effects are cast), which is why the flee goes through the
Confidence tier instead.

### <a id="morrowind-flee"></a>Morrowind: Flee 100 or never

The Morrowind exporter writes Confidence = 100 − Flee. OpenMW's
`vanillaRateFlee` (`aicombataction.cpp`) scores
`(1 − health%) × fAIFleeHealthMult + Flee × fAIFleeFleeMult` plus a distance
bias of at most `iFightDistanceBase`, and flees only at 100: below Flee 100 the
score tops out near 57, and Flee ≥ 100 flees at once. So a Morrowind actor is
Cowardly (Flee ≥ 100) or Foolhardy and gets no threshold; FO3/FNV already author
the Skyrim tier. Neither source creates the faction or ability.

## <a id="combat-styles"></a>Combat styles: Oblivion's percentages inverted onto Skyrim's multipliers (2026-09-27, confirmed in game: Nehrim mine exit, Charactergen)

**Code:** `tes5_import/actors/combat_style.py`; export layout in
`fo3fnv_export/record_types/actors.py` (`_CSTD_FIELDS`, xEdit wbDefinitionsTES4).

Every TES4 CSTY converts to a Skyrim CSTY with the same FormID, and an actor's
ZNAM points at its own converted style. Before this, CSTY was skipped: creatures
got csWolf (flanking, circle 0.5, walk-back 0.4) or DefaultCombatstyle by
`DATA.Type`, so every authored style was lost, and the exporter read CSTD at
wrong offsets (Flags read at 84, not 80).

**No style means Oblivion's game settings.** An Oblivion actor without ZNAM
fights by `iAIDefault*`/`fAIDefault*` (CS wiki Combat Style). Their compiled-in
values come from Oblivion.exe's setting initializers (`push value; push name`):
dodge 75, left/right 50, block 30, attack 40, power attack 25, stagger bonuses 5,
and so on; Oblivion.esm overrides the stagger attack bonus to 30. The masterless
plugin writes `TES4DefaultCombatStyle` from exe values plus master and own
GMSTs; a dependent adopts it, rewriting it only when it authors one of those
settings.

**Skyrim's side, from SkyrimSE 1.6.1170.** Each chance is
`min + (max − min) × mult` (0x1408dc070, unclamped), with the Min/Max settings
read from their static `{vtable, value, name}` objects
(`tools/disasm/ck_settings_dump.py --pattern`):

| Chance | Multiplier (style offset) | Min–Max |
|---|---|---|
| Attack (0x8dcc20) | Offensive (+0x20), × group term when several attack the player | 0.05–1.0 |
| Block (0x8dce60) | Defensive (+0x24) | 0–1 |
| Circle (0x8dc3c0) | CSCR Circle (+0x68) | 0–0.75 |
| Fallback (0x8dc300) | CSCR Fallback (+0x6c) | 0–0.5 |
| Strafe (0x8ddb30) | CSLR Strafe (+0x78) | 0–0.75 |

An attack against a staggered target is multiplied by
max(Attack Staggered, Power Attack Staggered).

**The mapping** inverts Oblivion's per-decision chance onto the multiplier that
gives the same Skyrim chance. CSAD values come from the record only when the
Advanced flag is set (Oblivion's getters at 0x4a9e70 test it), else from the
settings:

- Attack: (Attack% + attack skill base) × Attack Not Under Attack Mult.
- Block: (Block% + block skill base) × Block While Under Attack Mult.
- Circle: Dodge% × Dodge Not Under Attack Mult × Left/Right%. Strafe copies it.
- Fallback: the non-left/right dodges × back ÷ (back + forward), using the
  Not Under Attack / Not Attacking multipliers. Oblivion's direction chooser
  (0x546e10) weights back and forward by those multipliers times a 1–5 roll.
- Attack Staggered: the chance with the Recoil/Stagger bonus ÷ the chance
  without; Power Attack Staggered: (PA% + its bonus) ÷ PA%.
- Prefers Ranged: vanilla csHumanMissile's 3.2 ranged, 0.83 melee, with the
  ranged mult on magic and staff too.
- Fleeing Disabled: the actor never flees ([flee margin](#flee-margin)).
  TrollStyle carries it, so Nehrim's exit trolls never flee.
- Bash mults are 0 (Oblivion has no bash). Group offensive, avoid threat,
  special attack, flanking and flight keep the TESCombatStyle constructor
  values. DATA is Dueling.

Not expressible per style: actor skill, fatigue and speed terms, timers,
power-attack direction chances, standoff and switch distances, range mults,
rushing attacks, yield and Do Not Acquire. FO3/FNV and Morrowind sources keep
the old vanilla fallback.

## <a id="vendor-factions"></a>Vendor factions

TES4 `AIDT.Services` is a bitmask on the actor; Skyrim expresses the same idea
as membership in a vendor FACT carrying a VEND formlist of item keywords. A
vendor only trades items whose keywords appear in its faction's VEND formlist,
so `_TES4_SERVICE_BIT_TO_SKYRIM_KEYWORDS` MUST stay in sync with the keywords
the item converters emit (`VENDOR_KYWD` in `record_types/common.py`).

Training (bit 14), Recharge (bit 16) and Repair (bit 17) have no vendor keyword
equivalent — Training is handled by CLAS, the others are TES4-only.

`_vendor_faction_cache` maps a service bitmask to a shared vendor FACT, used
for merchants with no dedicated merchant chest — they trade from their carried
inventory only. `_merchant_faction_by_npc` holds the per-merchant factions,
which carry a VENC (Merchant Container) pointing at the actor's own converted
Oblivion merchant chest so the barter menu stocks its full merchandise.

## <a id="origin-faction"></a>The plugin-origin marker faction

Every actor a file defines joins it, and dialogue that states no plugin-scoped
audience of its own is gated on it (see `dialog_conditions.needs_origin_gate`).

Without it, two converted plugins loaded together cross-talk: Oblivion's
guard/crime/directions/rumour lines are scoped only by `GetIsRace` (or by a
NEGATIVE `GetIsID`), and conversion rewrites `GetIsRace` to a VANILLA Skyrim
race every plugin shares, so Nehrim NPCs passed them. Race was Oblivion's
plugin boundary only because Oblivion was the only file loaded.

EVERY converted plugin creates its own, root or dependent, and gates its own
new lines on it. A plugin's actors join its own and every converted master's
(`origin_memberships`, found by EditorID through
`ChainedMasterIndex.find_all_by_edid`), so dialogue flows DOWN the master chain
and never up or across: Oblivion's generic lines reach Morroblivion's actors,
Morroblivion's never reach Oblivion's, and neither reaches Nehrim's or
vanilla Skyrim's. Dependents' actors used to join nothing: measured on
TR_Mainland, 0 of 9,264 NPCs carried the compatibility patch's origin faction
while 4,322 of the patch's 4,647 voiced barks were gated on it, so nearly every
vanilla Morrowind bark was silent on every Tamriel Rebuilt actor.

🛑 **Only the masters the plugin's own header lists count, never the inherited
ones.** A plugin also indexes its masters' masters so it can adopt their support
records (see phase 0).
Those inherited masters sit below the header's first slot (`get_formid_index_offset`),
and `reset_origin_faction` skips their factions. When they were joined, every
Tamriel_Data, TR_Mainland and Sky_Main NPC (633, 9,243 and 950) became a member
of Oblivion.esm's faction. Oblivion's greetings then passed for them, since they
share Oblivion's voice types. Those greetings sit in quests up to priority 90 and
the Morrowind barks in `TES4GenericHELO` at 0, so the Oblivion line won and the
Morrowind ones went unheard.

Dependents used to stay ungated, so a DLC could hand the master's NPCs new
generic lines. Measured on the Morroblivion build before the change: 95 new
lines were scoped only by an Oblivion.esm class or faction, 624 only by a voice
type Morroblivion shares with Oblivion, and 14 non-scene lines by nothing at
all, so vanilla Skyrim followers qualified too. A line that names a master's NPC
with `GetIsID` is still ungated: naming an individual is deliberate. An
OVERRIDE of a master's INFO keeps the master's audience and is never gated.

A barrier door is owned by the origin faction only in the plugin that creates
the support records (see below).

### <a id="barrier-door-ownership"></a>It also unlocks AI barrier doors

**Code:** `tes5_import/record_types/world.py` `convert_REFR`

Skyrim's AI only passes a locked door it OWNS or holds the key for — the 255
vanilla doors NPCs path through are exactly those (guards with gate keys,
homeowners). Oblivion's AI ignored locks entirely, so a Requires-Key keyless
barrier door with a consume script stranded actors: the CharacterGen back gate
stranded Glenroy.

Owning those doors to the plugin-origin faction grants every converted actor of
a root master the engine's own owner exemption, and costs nothing elsewhere
because the faction carries no crime data. The player is not a member, so the
lock still reads Requires Key and activation stays blocked; the OnActivate
preamble restores the lock after each AI passage.

### <a id="open-by-default"></a>Open by Default: unlocked refs only

**Code:** `tes5_import/record_types/world.py` `_refr_open_by_default`

TES4 `ONAM` ("Open by Default") is written as vanilla writes it: `XACT` = 13
right after `NAME`, an empty `ONAM` right before `DATA` (all 354 vanilla ONAM
refs). Both engines load it the same way, as bit 8 of the ref's action extra
data, and pose the door open when its 3D loads (1.6.1170: the REFR loader's
ONAM case at `0x2d8436`; Oblivion.exe: `0x4d9f94`, pose at `0x4df54a`).

A LOCKED ref is written closed. Confirmed in-game: CharacterGen's
`CGAmbushCBackGate` portcullis (level 100, `ONAM`) must start closed and
stood open when ONAM was passed through; the party passes it through the
barrier-door ownership above. No vanilla ONAM ref carries `XLOC` (0 of 354).
Unlocked refs need it: Nehrim's `SchattenrufGitterTuer01Ref` trap gate
(`SchattenrufGitterTuerScript`) only acts while `GetOpenState == 1`, so a
closed start left it permanently shut. Counts: 106 ONAM refs in Oblivion.esm
(4 locked), 45 in Nehrim.esm (3 locked).

## <a id="faction-relations"></a>FACT relations: Ally and Friend are not interchangeable

TES4 Relations become TES5 XNAM — `Faction(FormID) Modifier(S32)
GroupCombatReaction(U32)`. The enum is xEdit `wbFactionRelations`
(wbDefinitionsCommon): **0 Neutral, 1 Enemy, 2 ALLY, 3 FRIEND**.

**FO3/FNV author the reaction.** Their XNAM is 12 bytes, the same three
fields as Skyrim's, and the enum is the same. The exporter read only the first
eight (`Relation[i].Faction`, `Disposition`) and the importer derived the
reaction from the modifier, which New Vegas leaves at 0 almost everywhere, so
every one of FalloutNV.esm's 1,314 relations became Neutral, a faction's
Ally-to-itself included. Very Aggressive actors attack neutrals, so in the
third played run geckos killed geckos and Primm's Powder Gangers and convicts
killed each other. The exporter now writes `Relation[i].CombatReaction` when
the XNAM has it, and `_relation_reaction` takes it as authored; TES4's
eight-byte XNAM still reads its disposition.

Ally and Friend were previously swapped here (3 written for Ally, 2 for
Friend). Confirmed two ways: the xEdit definition, and a census of Skyrim.esm
where 160 of 200 faction SELF-relations use 2 — a faction is Ally to itself,
never merely Friend.

**Why the swap was a live bug, not cosmetic.** Ally is the tier that makes
members ASSIST each other into combat (UESP Skyrim:Factions — reaction combines
with aggression and Assistance to decide who joins a fight). Oblivion's CG data
has `BladesCG → MythicDawnCG` at +100, which in TES4 is only a disposition
bonus ("these people like each other"); TES4 starts the intro fight with
`StartCombat`, not with the faction graph. Converted with the swap, that +100
became Ally, so the Emperor's guards assisted the Mythic Dawn and turned on the
player — who is a Neutral — instead of on the assassins.

**Reaction thresholds also tightened.** TES4 dispositions are a 0-100 SCALAR
shifting how much an actor likes a target, whereas TES5's Ally is a hard "fight
alongside them" contract. Reserving Ally for a faction's relation to ITSELF
(Oblivion's universal idiom for "we are one group", 147 of 660 relations) keeps
the assist graph vanilla-shaped; a positive relation to a DIFFERENT faction
means "friendly", which is Friend. This is what stops a converted plugin from
silently wiring bystanders into someone else's fight.

## <a id="health-offset"></a>Health is written as an OFFSET, not a pool

**Code:** `tes5_import/record_types/npc.py` (`_health_and_level`),
`actor_common.py` (`convert_CLAS`), audited by `tools/audit/actor_health_audit.py`.

Every playable/Dremora RACE that `RACE_MAP` targets ships Starting Health 50.0
(verified: all 11 target races in Skyrim.esm decode to 50.0/50.0/50.0). The
engine's max health depends on ACBS bit 0x10, **Auto calc stats**
(SkyrimSE 1.6.1170 disassembly):

| NPC | Health | Where |
|---|---|---|
| manual (0x10 clear) | `StartingHealth + HealthOffset` — no level term | TESNPC ActorValueOwner getter `0x3c0130`, Health case → `0x3a9000` reads the ACBS offset |
| auto-calc (0x10 set) | `StartingHealth + HealthOffset + (L-1)*fNPCHealthLevelBonus + (L-1)*iAVDhmsLevelUp*wH/(wH+wM+wS)` | `0x3bf630`, run only when vtable slot 62 (`0x3a8e10`: form type NPC_ and ACBS & 0x10) is true |

`fNPCHealthLevelBonus` = 5.0, `iAVDhmsLevelUp` = 10 (Skyrim.esm GMSTs); `wH/wM/wS`
are CLAS DATA bytes 32–34, the class's Health/Magicka/Stamina weights. The player
(FormID 7) reads a different GMST at the same site. The auto-calc formula matches
935 of 935 vanilla auto-calc, non-PCLM, untemplated NPCs (899 exact, 34 off by one
from the distributor's rounding, and 2 corpses whose negative pool is stored as a
wrapped uint16). The class share goes to magicka and stamina too; a total weight of
0 skips the distribution entirely (checked at `0x3c516b`).

`ACBS.HealthOffset` (int16 at byte 20) is the AUTHORED control; `DNAM.Health` is
only a cache — vanilla proves it is not a function of the record at all (52 groups
of NPCs with identical race/class/level/offset carry different DNAM.Health, e.g.
55 / 51 / 0 / 20971), matching UESP's "otherwise seems to be random".

TES4 `DATA.Health` is the actor's FINAL hit-point pool: typed into the CS for a
fixed-stat NPC, or the CS's calculated result for an auto-calc one (UESP
Oblivion:NPCs#Health). So a faithful conversion solves for the offset:

- **manual**: `offset = pool − 50`, Level untouched.
- **auto-calc**: `offset = pool − 50 − (L−1)*5`. Converted classes write zero HMS
  weights, the same as creature classes, so no class share lands on top.
- **PC Level Mult**: `offset = pool − 50`; the level term tracks the player.

The old rule subtracted `(L−1)*5` from every NPC. A manual NPC got that much less
health, and every one whose pool was below `50 + (L−1)*5` spawned dead: Oblivion
had 9 (Thaurron, level 10, pool 40 → −5; Torbern; Tandilwe) and 299 more low, and
Nehrim had 67 dead and 975 low. The 1/1/1 class weights meanwhile added
`(L−1)*10/3` to each auto-calc NPC (Oblivion 397 of 440 too high, e.g. Umbra
394 → 557). After the fix, `actor_health_audit.py` measures 1,410 of 1,413
fixed-level Oblivion NPCs exact and 0 spawning dead.

When an auto-calc offset overflows int16, Level is raised so its bonus absorbs
the surplus and the offset is re-solved for the remainder, capped at the U16
field limit. That division rounds UP: too few levels leaves the remainder above
the int16 cap and the final clamp would silently lose it. A manual NPC has no
level term to spend, so its pool caps at `50 + 32767`; the three remaining
Oblivion mismatches are the 100,000-health `TestStair`/`TestArena01`/`TestArena02`.

DNAM offsets 36/38/40 are the engine's calculated Health/Magicka/Stamina cache,
not authored stats. The TES4 totals are written there so the cache agrees with
what the engine computes from the offsets (it recomputes on load regardless).
Magicka is Oblivion's SpellPoints; stamina is Fatigue.

## <a id="corpses-start-dead"></a>Corpses carry Starts Dead, not just 0 health

**Code:** `record_convert/actors/starts_dead.py`, `record_types/world.py` (`convert_ACHR`)

TES4 authors a corpse prop as an actor whose base has `DATA.Health=0`. The
health offset reproduces that pool exactly, so the actor loads with 0 health —
but alive: it dies on its first update and never equips its outfit, so it lay
naked (Nehrim `Leiche01Startcelle`, ref `xx1A9288`). The outfit record itself
was correct throughout.

Bethesda's own CK tutorial (`Bethesda_Tutorial_Clutter`) states that "simply
setting the health of an actor doesn't actually cause it to be dead at game
time"; a corpse needs the reference's **Starts Dead** flag, ACHR record flag
`0x200`. Vanilla agrees: ~1,140 of Skyrim.esm's 10,504 ACHRs carry it, and no
vanilla NPC starts at 0 health (the lowest offset is −49). No TES4 ACHR uses
`0x200`, so setting it collides with nothing. Counts: 905 refs in Nehrim, out
of 915 that place a 0-health base (212 bases); 787 such refs in Oblivion.

**A corpse a script resurrects keeps the health path.** The Papyrus
`Resurrect` native (1.6.1170 rva `0x9e99f0`) calls a check at `0x2dd710` —
form type `0x3E` (ACHR) and record flag bit 9 — and on a hit logs "is dead from
the editor and cannot be resurrected" and returns. So a ref named in any
`X.Resurrect` call site (by ref or base EditorID), or placing a base whose own
script calls a bare `Resurrect`, is left unflagged. Nehrim has 10 such refs
(Daromith, the Bestiarium minotaur, the Schattenruf Verbranntes Wesen …); they
still lie unclothed until raised. A resurrect through a ref variable cannot be
resolved statically.

Creatures share the rule: `creature_health_offset` pins a 0 pool at −32768,
and their refs get the same flag.

<a id="fallout-starts-dead"></a>**FO3/FNV: a corpse is a base with health 0,
as in Oblivion.** No Fallout ACHR carries `0x200`. `Fallout3.exe` loads a
reference dead (`FUN_00760ed0`) when its base health (`FUN_00714f70`) is 0 or
less (`FUN_00762120`). Health follows the actor's stats template; a leveled
list as template means alive.

This note used to name NPC_/CREA record flag bit 19 (`0x80000`, xEdit "Unknown
19") as the mark. Nearly every corpse has it, but so do living people, and no
reader of it in the exe (`0x57c760`) kills. The flag made corpses of Shorty,
Mother Maya, Sister, The Pitt's arena fighters, ED-E, Fisto, the Freeside
vagrant, three Great Khans and Old World Blues' robots. Shorty being dead from
the start also gave Big Town's Dusty and Flash their "I tried to rescue your
friends" greeting.

Asked of both original games with `GetDead` (2026-12-12, one or two placements
per affected base, 62 in Fallout 3 and 36 in New Vegas, 8 of those not
loaded): every base with health 0 was dead, flag or not; every flagged base
with health was alive, but for those [a script kills](#scripted-corpses). Placed actors whose state changes:

| Plugin | Now alive | Now dead |
|---|---|---|
| Fallout3 | 73 | 0 |
| Anchorage | 1 | 0 |
| ThePitt | 9 | 0 |
| PointLookout | 0 | 3 |
| Zeta | 1 | 3 |
| BrokenSteel | 21 | 0 |
| FalloutNV | 11 | 13 |
| OldWorldBlues | 24 | 0 |
| LonesomeRoad | 9 | 0 |

Dead Money and Honest Hearts do not change.

<a id="scripted-corpses"></a>**Some Fallout 3 corpses are killed by a script.**
The `...DISMEMBER`, `MS06...DEAD` and `DeadSuperMutant2Melee` super mutants
(10 to 250 health) load alive, then an invisible `GenericDismemberment...`
activator beside each kills its linked reference in `OnLoad`
(`GenericBipedHeadDismembermentSCRIPT`: `linkedRef.killactor linkedRef 1`). The settler
`FFEU04NPC1` runs such a script on itself.
Ours converts to `Kill(linkedRef)`; the severed body part is not converted.
