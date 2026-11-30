"""FO3/FNV `GetCurrentAIPackage == <type code>` on Fallout 4, against the form lists the build writes per type.

The engine answers with its runtime package type, not the record's PKDT type: 5 is combat and 6 the talk an
actor is in, and the rest map to one PKDT type each. Fallout 4's Papyrus reads the package, so a code tests
whether it is in the list of every package of that type (fo4_import.spike.package_types writes it).

See: docs/fork/fo4_plan_closing_drift.md#g17
"""

from script_convert.target import is_fallout4

#: Runtime type code (GetCurrentAIPackage) -> the PKDT.Type of the packages that run as it.
RUNTIME_TYPES = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 13: 5, 14: 6, 15: 7, 16: 8, 17: 9, 18: 10, 19: 11, 36: 12, 37: 13,
                 35: 14, 34: 15, 33: 16}
#: Runtime type codes of packages the engine makes itself -> their Fallout 4 read ({0} the actor).
ENGINE_TYPES = {5: '{0}.IsInCombat()', 6: 'TES4Polyfill.InTalk({0})'}
#: A type list's FormList property -> its PKDT.Type.
LIST_TYPES = {f'TES4PackageType{code}': kind for code, kind in RUNTIME_TYPES.items()}


def type_test(conv, actor: str, op: str, code: int) -> 'str | None':
    """The Papyrus of `<actor>.GetCurrentAIPackage <op> <code>` on Fallout 4; None for another game or code."""
    if not (is_fallout4() and conv.xref and conv.xref.is_fallout()):
        return None
    if code in ENGINE_TYPES:
        test = ENGINE_TYPES[code].format(actor)
    elif code in RUNTIME_TYPES:
        prop = f'TES4PackageType{code}'
        conv.sc.property_refs[prop] = 'FormList'
        test = f'{prop}.HasForm({actor}.GetCurrentPackage())'
    else:
        return None
    return test if op == '==' else f'!{test}'
