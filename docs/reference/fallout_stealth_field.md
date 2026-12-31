# Stealth Boys, Chameleon and Invisibility: Fallout 3 / New Vegas against Fallout 4

Which records cloak an actor, what the cloak does to detection and to the
look, and what our Stealth Boy, cloak spells and stealth armor become. The
detection formula is in [fallout_detection.md](fallout_detection.md); our
mapping in [fo4_perks.md](../fork/fo4_perks.md).

**Marks.** ✔ read in code or data. ◇ inferred. `FalloutNV.exe` 1.4.0.525
(`references/fnv_decomp/src/`), `Fallout4.exe` 1.11.240. Archetypes and actor values were read from
the ESMs themselves (the MGEF export drops them). `Fallout3.exe` 1.7.0.4
has the same on/off detection (0x7db0e0 flags Invisibility or Chameleon >
0; the scorer 0x57e300 then drops the sight term) and refraction
(0x98cbb0) ✔; **fMagicPlayerMinimumInvisibility has no reader in FO3** ✔.

## FO3 and FNV

| Rule | Source | Mark |
|---|---|---|
| One cloak effect in each game: `StealthBoyInvis` (archetype 12 Chameleon, actor value 49, Self, no shader record); **no Invisibility (11) effect in any of the 16 ESMs** | ESMs | ✔ |
| FNV Stealth Boy: Chameleon 75 + Sneak +100 for 120 s, 240 s with Stealth Girl, and `StealthField` (`scaonactor`: stops combat alarms); FO3: 75 for 120 s + Sneak +100 | ALCH | ✔ |
| `StealthBoyInvisibilitySpell`: FNV 95 + Sneak 100, FO3 75; added by scripts only (22 FNV `AddSpell` lines: nightkin, Jacobstown) | SPEL, SCPT | ✔ |
| Anchorage `DLC02EnchStealthArmor`: Chameleon 5 while sneaking + a shader script effect + Sneak 15; Chinese stealth armor and the DLC stealth suits are Sneak bonuses only | ENCH | ✔ |
| Detection: any Chameleon or Invisibility above 0 zeroes the sight score (on/off, magnitude unused) | [detection](fallout_detection.md) | ✔ / ◇ test |
| Look: a refraction fade from clamp(AV ÷ 100) between fChameleonMinRefraction 0.01 and Max 1.0; the player at least fMagicPlayerMinimumInvisibility 0.1 | `chameleoneffect.cpp:1065–1069`, `actor_magic.cpp:76` | ✔ |
| **Attacking does not break it**: no flag or code found; the nightkin scripts remove the spell themselves on an attack (`GetAnimAction`) | | ◇ |

## FO4

Chameleon (49) and Invisibility (11) build **the same effect**,
`InvisibilityEffect` (creator 0xb7fd20), a Value Modifier on the
Invisibility actor value (0x2F3) ✔. Detection (0xcc00c0) reads it as a
percentage ✔:

- **Invisibility ≥ 100**: fully hidden; sight × fSneakStealthBoyMult 0 and
  no fSneakVisualMinValue floor (0x6c8b01–0x6c8b91);
- below 100: the visibility multiplier (+0x58, with cover, light and object
  visibility) × (100 − Invisibility) × 0.01 (0xcc0980), which scales the
  distance-curve term (0xcc1068; ◇ that it is the sight term).

The refraction follows clamp(value ÷ 100) between fInvisibilityMinRefraction
0.4 and Max 0.95 (plugin). **Only archetype 11 (Invisibility) breaks**:
0xce2d10 dispels it (via 0xb8a380) on a successful activation (0x514ba2), a
melee hit by the actor (0xcd55b2, in the queued attack-target task 0xcd5110),
a spell cast (0xb785e7) and the actor starting dialogue with the player
(vtable slot 82, 0xc59e40, through `MenuTopicManager`; the dispel at
0xc5a060; Skyrim's `SetDialogueWithPlayer` ◇ by analogy), so an NPC that
force-greets loses its own Invisibility; **Chameleon (49), the Stealth
Boy's archetype, is never dispelled** ✔. These four are the only callers of
0xce2d10, and no other caller of the dispel 0xb8a380 passes 11 ✔. 0xcd5110
is task 9, queued only from `HitFrameHandler` (0xdfcd90 → 0xc46600), and
dispels only when the swing connects (0xcd5599): **gun fire and projectile
hits never break it**; a landed melee swing or gun bash does ✔. Stealth
Boy (0004F4A6): `ChameleonEffectStealthBoy` 99 for 30 s plus
`InvisibilityEffectStealthBoyTransition` (the player's image-space effect);
the legendary Chameleon armor 20 while still and sneaking ✔.

## Ours

| Source | Ours | Mark |
|---|---|---|
| Stealth Boy | `ChameleonEffectStealthBoy` at FNV's 75 and 120 / 240 s (`consumable_effects.py:54`), Stealth Girl as HasPerk, Sneak as `FNV_FortifySneak`, `StealthField` as `StopCombatAlarm()` | ✔ |
| Cloak spells, armor | `AssaultronStealthEFFECT` at FNV's magnitude (`perks.CONSTANT_EFFECTS`), conditions kept | ✔ |
| Shaders | a shader played beside adding or removing a hiding spell → FO4 `StealthBoyInvisibilityEffect` (`effect_shaders.py:43–66`); `NightkinCloakFXShader` mapped | ✔ |
| Anchorage armor shader effect | `DLC02StealthArmorEnchantmentSCRIPT` as a [worn script effect](../fork/fo4_pipeline.md#worn-scripts) (not built): it plays and stops the shader as the cloak starts and ends | ✔ |

## Summary for the run session

1. **Cloaks are weaker than FNV's** (read in the exe): FNV hides fully at
   any magnitude; FO4 leaves (100 − magnitude) % of detection, so the
   Stealth Boy leaves 25 % (vanilla 99 leaves 1 %), FNV's cloak spell 5 %,
   FO3's 25 %, and Anchorage's stealth armor **95 %**. Lever: write **100**
   wherever FNV's magnitude is above 0 (99 is not full hiding).
2. Neither source game changes the screen while hidden (no image space
   modifier for it in any ESM, no script). Ours shows FO4's:
   `ChameleonEffectStealthBoy` applies `StealthBoyImod00` itself. Only FO4's
   short transition on top of it is left out.
3. Anchorage stealth armor's shimmer: converted, not built.
4. The cloak survives attacks in both games: FO4 breaks only archetype 11
   Invisibility (on activation, melee hits, spell casts, starting dialogue
   with the player), and every cloak of
   ours is archetype 49 Chameleon (read in the exe). Keep it that way: a
   mapping to an Invisibility effect would break on the first melee hit.
