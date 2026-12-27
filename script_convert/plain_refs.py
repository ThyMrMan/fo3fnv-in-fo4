"""Plain types for the placed references a script names without using their own script.

Fallout 4 fills a property only with an object of its declared type. One declared as the converted script its object
runs is refused once a mod gives that object another script; FO3 and FNV link by record, whatever it runs.

See: docs/commentary/script_convert.md#plain-reference-types
"""

import re

from script_convert.constants import PLACED_REF_SIGS, script_prefix
from script_convert.resolve import resolve_property_formid
from script_convert.target import is_fallout4

#: Record types a property names an actor by: its placed references and, for a once-placed one, its base.
_ACTORS = frozenset({'ACHR', 'ACRE', 'NPC_', 'CREA'})
#: A property a record fills with a form: its type, its name.
_LINK = re.compile(r'^(\w+)( Property (\w+) Auto Const)[ \t]*$', re.M)
#: What follows a reference that needs its script: a variable, or an event or function the converter wrote.
_OWN_MEMBER = r'\.(?:\w+\b(?!\()|(?:TES4|On)\w*\()'


def _plain_type(xref, name: str) -> str:
    """'Actor' or 'ObjectReference' for the placed reference `name` stands for; '' for anything else."""
    fid = resolve_property_formid(xref, name)
    kind = xref.record_type.get(fid, '')
    if kind in _ACTORS:
        return 'Actor'
    return 'ObjectReference' if kind in PLACED_REF_SIGS or xref.unique_placed_ref(fid) else ''


def _code(text: str) -> str:
    """`text` without its comments."""
    return re.sub(r';.*', '', text)


def plain_refs(text: str, xref) -> str:
    """Script `text` with each link to a placed reference declared by its plain type, unless the script uses a
    variable or converted function of the object's own script."""
    if xref is None or not is_fallout4():
        return text
    code = _code(text)

    def declared(match) -> str:
        """The property line of LINK match `match`, by its plain type where that serves."""
        kind, rest, name = match.groups()
        if not kind.startswith(script_prefix()) or re.search(rf'\b{name}{_OWN_MEMBER}', code, re.I):
            return match[0]
        return (_plain_type(xref, name) or kind) + rest

    return _LINK.sub(declared, text)
