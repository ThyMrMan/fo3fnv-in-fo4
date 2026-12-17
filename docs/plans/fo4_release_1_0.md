# The way to 1.0

Status: PLAN

What 1.0 means, the release that comes before it, and the work that waits
until after it. Each piece's status is in its GitHub issue; the
[roadmap](../fork/ROADMAP.md) holds the state by area.

## <a id="definition"></a>What 1.0 means

**1.0 is both games played through once by hand, start to finish.** For each
game, one person plays:

| Game | The run | Issue |
|---|---|---|
| Fallout: New Vegas | The opening, the main quest to one ending, the side quests, the four story DLC | [#211](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/211) |
| Fallout 3 | The opening, the main quest, the side quests, the five DLC | [#104](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/104) |

A bug that stops a run, or makes a quest play differently from the original,
blocks 1.0. Everything else found on the way is an ordinary issue. Both
playthroughs and their blockers carry the GitHub milestone
[`1.0`](https://github.com/ThyMrMan/fo3fnv-in-fo4/milestone/1).

One ending per game is enough. Not part of 1.0: the add-on packs (Gun
Runners' Arsenal, the courier packs) and converted mods, which are tested
separately; the other endings and faction routes; and anything in
[after 1.0](#after).

## <a id="public-release"></a>The public release, before 1.0

When the automated test runs end, one release is announced to players. The
playthroughs above can then come from outside testers as well as from the
user. Before it is announced:

1. **The install works on a machine that has never seen the project.** Release
   plan phase 2, the [clean-machine run](../fork/fo4_plan_release.md#phases),
   with the install check (phase 1, built). Every unclear README step gets
   fixed.
2. **The app finds MO2 itself** (phase 3), so a tester's MO2 at another path
   works.
3. **A tester can report a bug without the project's tools.** The bug
   template (`.github/ISSUE_TEMPLATE/bug.yml`) asks for the game, the release
   and what happened; it should also say where the Papyrus and F3NV logs are
   and ask for them.
4. **What an update promises about saves** is written in the release notes:
   which updates keep a save working (any build, since the
   [FormID ledger](../fork/fo4_pipeline.md#formid-ledger) keeps ids) and which
   do not.
5. **The Skyrim leftovers are gone from the names people read**
   ([#90](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/90),
   [#100](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/100)).

Phases 5 and 6 of the release plan (DLC and the DLL from the app, updates
from the app) make testing easier but don't block the announcement.

## <a id="risk"></a>A risk to plan for

`F3NV.dll` loads only on Fallout 4 1.11.240. A Fallout 4 update stops every
install until the DLL is rebuilt for it. Moving the DLL onto Address Library
and the shared CommonLibF4 base ([spin-off order](../fork/spin_offs.md#order),
step 2) removes that, and the spin-off mods need the same base. It should be
done before players depend on the project in numbers.

## <a id="after"></a>After 1.0

The planned features
([`status:planned`](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues?q=is%3Aissue+is%3Aopen+label%3Astatus%3Aplanned))
fall into four tracks. None starts before the user picks it.

| Track | Issues | First piece |
|---|---|---|
| Converting more | [#106](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/106) any mod, [#107](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/107) a modlist, [#105](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/105) both games together | One index of the masters' records that every phase reads, so a mod's references to its master resolve ([master blindness](../../CLAUDE.md#master-blindness)); plans: [load order](fo4_load_order.md), [modlists](fo4_modlists.md) |
| Looks and frame rate | [#109](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/109) to [#115](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/115) | [#115](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/115), the side-by-side screenshots, since it checks the rest |
| Reaching more players | [#123](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/123) Wabbajack, [#124](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/124) Linux and macOS, [#125](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/125) other languages, [#126](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/126) spin-off mods | Release plan phases 5 to 7 |
| Fallout 4's own systems | [FO4ification](fo4ification.md) | Its [design questions](fo4ification.md#questions) |
