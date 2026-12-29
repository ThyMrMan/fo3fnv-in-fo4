"""FO3/FNV script packages (AddScriptPackage) on Fallout 4: a quest whose collection aliases run them.

FO4's Papyrus has no AddScriptPackage; its own way to give an actor a
package from script is an alias whose package list holds it, which runs
ahead of the actor's own. The build writes one start-game quest,
FNV_TES4ScriptPackages: a collection alias per package any converted script
names, alias i running Packages[i] of its F3NV_ScriptPackages script.
Converted AddScriptPackage puts the actor in that package's alias (out of
any other, as FNV keeps one script package per actor); RemoveScriptPackage
takes it out. A Dialogue package is done once its actor talks: the talk
opening (F3NV_Greeting) drops it (Talks), as FNV does; FO4's force greet
standing in for it never ends by itself. Converted scripts reach the quest through their
TES4ScriptPackages property. A package that finishes ends too, by its end
fragment (Ends, given_packages.py). After those aliases, one alias per held actor
(held_actors) keeps it at its placed spot until a script package of its own
runs. A plugin whose master holds the quest writes its own (quest_id), whose
Hub is the master's: every plugin's quest registers with the hub at game
start, and Add, Remove and Talked look across them all, so a package from
any loaded plugin runs and an actor keeps one script package across them.
A package without FNV's hold flags (Loose) lets an unloaded actor go.

See: docs/fork/fo4_pipeline.md#script-packages
"""

from pathlib import Path

from fo4_import.base.vmad import quest_fragments
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import records as R
from fo4_import.spike.given_keyword import SITE, write_given_keyword
from fo4_import.spike.npcs import USE_PACKAGES, template_source
from fo4_import.spike.packages import always_valid, listed
from record_convert.packages.aliases import build_script_assigned_packages
from script_convert.given_packages import ends
from script_convert.package_end_idles import MUST_COMPLETE, MUST_REACH
from script_convert.target import SCRIPT_PACKAGES_SCRIPT

#: The quest's EditorID (its FormID is hashed from it); its script and property are script_convert.target's.
EDID = 'FNV_TES4ScriptPackages'
#: The key, at SITE, of a plugin's own quest when its master holds EDID's.
PLUGIN_KEY = 'plugin quest'
#: The keyword every package alias puts on its actors, so Remove skips the alias search for one in none (its key).
KEYWORD = 'F3NV_InScriptPackage'
#: Fallout4.esm's DefaultStayAtEditorLocation: Travel near the editor location, radius 0, no conditions.
STAY_AT_EDITOR = 0x003641
#: FNV PKDT type Dialogue, and PLDT type near editor location (its wait spot is where the actor is placed).
DIALOGUE, NEAR_EDITOR = '15', '3'
#: Records whose scripts may call AddScriptPackage, and those naming its packages and actors.
SCRIPTED, NAMED = ('SCPT', 'INFO', 'QUST', 'PACK', 'NPC_', 'CREA'), ('PACK', 'ACHR', 'ACRE', 'REFR', 'NPC_', 'CREA')


def hub_id(builder) -> int:
    """The game's script-package quest FormID (the hub): own or the master's."""
    return builder.writer.derive_formid(SITE, EDID)


def quest_id(builder) -> int:
    """The build's own script-package quest FormID: the hub, or a DLC's own."""
    hub = hub_id(builder)
    return hub if hub >> 24 == builder.writer.own_index else builder.writer.own_formid(SITE, PLUGIN_KEY)


def given_actors(builder) -> dict:
    """{FNV package: the actors, references or bases, the build's scripts give it} (AddScriptPackage, comments skipped)."""
    by_type = {sig: export_records(builder.export_dir, sig) for sig in SCRIPTED}
    names = {int(r['FormID'], 16): r['EditorID'] for sig in NAMED for r in export_records(builder.export_dir, sig)
             if r.get('EditorID')}
    return build_script_assigned_packages(by_type, names)


def loose(rec: dict) -> bool:
    """Whether FNV drops script package `rec` once its actor unloads.
    See: docs/fork/fo4_pipeline.md#script-package-unloaded
    """
    return rec.get('PKDT.Type') != DIALOGUE and not int(rec.get('PKDT.Flags', 0) or 0) & (MUST_COMPLETE | MUST_REACH)


def own_lists(builder, given: dict) -> dict:
    """{actor of `given` (given_actors): the FNV packages it lists, by its template; None by a leveled list's}."""
    bases = {int(r['FormID'], 16): r for sig in ('NPC_', 'CREA') for r in export_records(builder.export_dir, sig)}
    placed = {int(r['FormID'], 16): int(r['NAME'], 16) for sig in ('ACHR', 'ACRE')
              for r in export_records(builder.export_dir, sig)}
    out = {}
    for actor in {a for actors in given.values() for a in actors}:
        rec, left = template_source(bases, bases.get(placed.get(actor, actor), {}), USE_PACKAGES)
        out[actor] = None if left else [int(fnv, 16) for fnv in listed(rec)]
    return out


def falls_back(builder, given: dict, own: dict) -> set:
    """The packages of `given` (given_actors) whose every actor surely has another once let go: its `own` list
    (own_lists) holds the package too, or an always valid one.
    See: docs/fork/fo4_pipeline.md#script-package-unloaded
    """
    free = {int(fid, 16) for fid, r in builder.packages.packs.items() if always_valid(r)}

    def covered(actor: int, package: int) -> bool:
        """Whether `actor`'s own list takes over from `package`."""
        return bool((free | {package}) & set(own[actor] or ()))

    return {package for package, actors in given.items() if all(covered(a, package) for a in actors)}


def over_when_done(builder, given: dict, own: dict) -> set:
    """The FNV packages over once done: `given` no actor with no `own`.
    See: docs/fork/fo4_pipeline.md#script-package-done
    """
    kept = {package for package, actors in given.items() if any(own[a] == [] for a in actors)}
    return {int(fid, 16) for fid, r in builder.packages.packs.items() if ends(r)} - kept


def held_actors(builder, given: dict) -> list:
    """FO4 references, sorted, of the built actors `given` (given_actors) an FNV Dialogue package waiting near
    their editor location: FNV has them stand there when the script runs. Those outside the build are counted.
    See: docs/fork/fo4_pipeline.md#greet-hold
    """
    waits = {int(fid, 16) for fid, r in builder.packages.packs.items()
             if r.get('PKDT.Type') == DIALOGUE and r.get('PLDT.Type') == NEAR_EDITOR}
    actors = {a for p, refs in given.items() if p in waits for a in refs}
    builder.counts['held actor outside the build'] += len(actors - builder.actor_refs.keys())
    return sorted({builder.actor_refs[a] for a in actors & builder.actor_refs.keys()})


def write_script_packages(builder) -> int:
    """Write the build's script-package quest (quest_id) for the packages scripts named (Packages.scripted_made),
    the FNV Dialogue ones among them (Talks), those over once done (Ends), those that let an unloaded actor go
    (Loose, FallBack), those firing a built-in weapon (GunPackages, Guns), and the held actors (held_actors); a
    plugin's own one names the game's (Hub). How many packages."""
    made, quest, hub = builder.packages.scripted_made(), quest_id(builder), hub_id(builder)
    edid, links = (EDID, {}) if quest == hub else (f'{EDID}_{Path(builder.export_dir).stem}', {'Hub': hub})
    given = given_actors(builder)
    lists, packages, held = own_lists(builder, given), [fid for _, fid in made], held_actors(builder, given)
    covered, over = falls_back(builder, given, lists), over_when_done(builder, given, lists)
    recs = {r.get('EditorID'): r for r in builder.packages.packs.values()}
    own = [(fid, recs[name]) for name, fid in made if name in recs]
    talks = [fid for fid, rec in own if rec.get('PKDT.Type') == DIALOGUE]
    let_go = [(fid, int(rec['FormID'], 16) in covered) for fid, rec in own if loose(rec)]
    name = KEYWORD if quest == hub else f'{KEYWORD}_{Path(builder.export_dir).stem}'
    keyword, given_too = builder.writer.derive_formid(SITE, name), write_given_keyword(builder.writer)
    builder.writer.add_record('KYWD', R.pack_kywd(keyword, name, 0))
    vmad = quest_fragments('', [], scripts=[(SCRIPT_PACKAGES_SCRIPT, {**links, 'InPackage': keyword},
                                             {'Packages': ('objects', packages), 'Talks': ('objects', talks),
                                              'Ends': ('objects', [fid for fid, r in own if int(r['FormID'], 16) in over]),
                                              'Loose': ('objects', [fid for fid, _ in let_go]),
                                              'FallBack': ('objects', [fid for fid, covered in let_go if covered]),
                                              'GunPackages': ('objects', list(builder.packages.guns)),
                                              'Guns': ('objects', list(builder.packages.guns.values())),
                                              'Holds': ('int', len(held))})])
    aliases = [(i, f'Package{i}', None, (fid,), 0, 0, (keyword, given_too)) for i, fid in enumerate(packages)]
    aliases += [(len(packages) + i, f'Hold{i}', ref, (STAY_AT_EDITOR,), 0, 0, (), True) for i, ref in enumerate(held)]
    builder.writer.add_record('QUST', R.pack_fnv_quest(quest, edid, '', 0, vmad, [], [], aliases, True))
    builder.scripts.used.append(SCRIPT_PACKAGES_SCRIPT)
    builder.counts['actors held at their placed spot'] = len(held)
    return len(packages)
