# Faction armor disguises: New Vegas against ours

Which part of FNV's disguises is engine and which is content, and what breaks
one. Our build is described in
[fo4_pipeline.md#disguises](../fork/fo4_pipeline.md#disguises) (built, not
played); this page checks it against the original.

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`).

## Engine: nothing disguise-specific

- FACT has no disguise field (xEdit `wbDefinitionsFNV.pas:4735–4755`) ✔.
- No GMST, decomp function or HUD indicator mentions disguises ✔. The only
  engine part is the ordinary faction reaction, changed by the script's
  `SetAlly`, which sets the fight reaction both ways (0x5c8120,
  `tesscriptfunctions.cpp:1096`) ✔.
- **FO3 has no disguises** (0 hits in any FO3 SCPT) ✔. FO4 has an unused
  Disguise effect archetype (0 vanilla MGEF) and one scripted disguise
  (`RR303Script`, keyword `RR302BoSDisguise`) ✔.

## Content

| Piece | What it does | Mark |
|---|---|---|
| Armor factions | `ArmorNCRFactionNV` etc., Hidden from PC, Track Crime; an `...Enemy` twin lists the factions that attack its wearer | ✔ |
| Outfit scripts (6: NCR, Legion, Brotherhood, Khans, Powder Gangers, White Glove) on the armor in 5 FLSTs | **OnEquip**: save and zero all 5 reputations, start `DisguiseFactionPulseQuest`, ally PlayerFaction with the armor faction, join the Enemy twin (Brotherhood and Khans by story globals); **OnUnequip** undoes it and adds reputation earned meanwhile; companions refuse the armor | ✔ |
| Pulse | the quest casts `DisguiseFactionPulseActorEffect` on the player every 1 s: Touch, area 25, 5 s; its effect takes a **sniffer** out of its armor faction while in range | ✔; ◇ the unit of 25 |
| Sniffers | on combat with the player while targeted: `SendAssaultAlarm Player NCRFactionNV` and the sniffer faction; a linked handler within 512 speaks the challenge topic | ✔ |
| Messages | message boxes on equip and unequip, a corner reminder every 300 s, a one-time tutorial (all MESG) | ✔ |

Members (NPC_ + CREA): NCR armor 866 / sniffers 184, Legion 256 / 50,
Brotherhood 82 / 8, Khans 63 / 21, Powder Gangers 66 / 9, White Glove 9 / 1 ✔.
Dialogue: 73 INFO conditions `GetEquipped` a FactionGear list, 2
`GetInFaction ArmorNCRFactionNV` ✔.

**What breaks one**: a sniffer within the pulse falls back on its real
faction (no line-of-sight test); unequipping; attacking an ally is an
ordinary crime ◇; enemies of the faction attack through the Enemy twin ✔.

## Ours

All of it converts as content (scripts on the armor, the pulse quest and
spell, `setally`, `isspelltarget`, `OnStartCombat`, form-list `GetEquipped`;
`tests/test_fo4_disguises.py`).

| Gap | Where |
|---|---|
| **`SendAssaultAlarm` loses both arguments**: becomes `sniffer.SendAssaultAlarm()`, the sniffer as victim; its crime faction raises the alarm, and our NPCs have none ([crime](fallout_crime_and_aggression.md)) ◇ so only the sniffer fights | `script_convert/constants_falloutnv.py:200` |
| Whether FO4's Touch area spreads from a spell cast on the player, and whether `IsEquipped` / the condition take a form list (already flagged) | not played |

## Summary for the run session

1. The design matches FNV: disguises are content, and FO4 has no engine
   disguise to map to.
2. **A sniffer's alarm may reach no one**: `SendAssaultAlarm` drops FNV's
   faction argument and our NPCs have no crime faction. Lever: give the
   alarm FNV's faction (e.g. `StartCombat` for that faction's members near
   the player), or fix CRIF as in the crime page's lever.
3. First play test: equip NCR armor near an NCR sniffer (one of 184).
