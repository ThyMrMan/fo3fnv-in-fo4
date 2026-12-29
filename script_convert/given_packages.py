"""FO3/FNV packages scripts give an actor (AddScriptPackage), as Fallout 4 runs them.

Both games start one without testing its conditions or schedule, and once it is
done the actor's own packages take over. On Fallout 4 an alias runs it: that
tests both, and keeps a finished package. So given() frees such a package of
its tests, and its end fragment takes the actor off it (given_end).

See: docs/fork/fo4_pipeline.md#script-package-done
"""

import re

from fo4_import.pipeline.export_index import export_records, script_texts
from record_convert.packages.scripts_falloutnv import DIALOGUE_TYPE, talks_to_npc
from script_convert.package_end_idles import MUST_COMPLETE
from script_convert.target import SCRIPT_PACKAGES_PROPERTY, SCRIPT_PACKAGES_SCRIPT, is_fallout4

#: The key given() adds to a package that starts whatever its tests say.
GIVEN = 'ScriptGiven'
#: FNV PKDT types whose copy finishes: Find, Escort, Travel, Flee Not Combat, Patrol, Use Weapon.
FINISHING = frozenset({'0', '2', '6', '10', '13', '16'})
#: A comment (to the escaped line's end), or an AddScriptPackage call and its package.
_CALL = re.compile(r'(?i);.*?(?=\\r|\\n|\n|$)|AddScriptPackage[\s,]+"?(\w+)')


def given_names(export_dir) -> set:
    """Lower-case EditorIDs of the packages `export_dir`'s script texts give."""
    return {name.lower() for text in script_texts(export_dir) if 'addscriptpackage' in text.lower()
            for name in _CALL.findall(text) if name}


def finishes(rec: dict) -> bool:
    """Whether script package `rec` ends by itself in both games.
    See: docs/fork/fo4_pipeline.md#script-package-done
    """
    held = int(rec.get('PKDT.Flags', 0) or 0) & MUST_COMPLETE and int(rec.get('PSDT.Duration', 0) or 0)
    return talks_to_npc(rec) or rec.get('PKDT.Type') in FINISHING and not held and rec.get('PKPT.Repeatable') != '1'


def given(packages, export_dir) -> list:
    """`packages` (PACK records), those `export_dir`'s scripts give that finish or talk marked GIVEN; one no actor
    lists without its conditions and schedule, which then never count."""
    names = given_names(export_dir)
    own = {rec[key] for sig in ('NPC_', 'CREA') for rec in export_records(export_dir, sig) for key in rec
           if key.startswith('AIPackage[')}

    def freed(rec: dict) -> dict:
        """`rec`, marked and freed if a script gives it."""
        if rec.get('EditorID', '').lower() not in names or not (finishes(rec) or rec.get('PKDT.Type') == DIALOGUE_TYPE):
            return rec
        kept = rec if rec['FormID'] in own else {k: v for k, v in rec.items() if not k.startswith(('Condition', 'PSDT.'))}
        return {**kept, GIVEN: '1'}

    return [freed(rec) for rec in packages]


def ends(rec: dict) -> bool:
    """Whether the end fragment of `rec` takes its actor off it (given_end)."""
    return bool(rec.get(GIVEN)) and finishes(rec)


def given_end(rec: dict, section: str) -> tuple:
    """({property: type}, FO4 lines) closing the OnEnd of a `rec` that ends()."""
    if section != 'OnEnd' or not is_fallout4() or not ends(rec):
        return {}, []
    return {SCRIPT_PACKAGES_PROPERTY: SCRIPT_PACKAGES_SCRIPT}, [f'  {SCRIPT_PACKAGES_PROPERTY}.Finished(akActor, Self)']
