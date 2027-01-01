"""FO3/FNV `GetCurrentAIPackage <op> <type code>` on Fallout 4, against the form lists the build writes per type.

The engine answers with its runtime package type, not the record's PKDT type: 5 is combat and 6 the talk an
actor is in, and the rest map to one PKDT type each. Fallout 4's Papyrus reads the package, so a code tests
whether it is in the list of every package of that type (fo4_import.spike.package_types writes it).

See: docs/fork/fo4_plan_closing_drift.md#g17
"""

import operator

from script_convert.target import is_fallout4

#: Runtime type code (GetCurrentAIPackage) -> the PKDT.Type of the packages that run as it.
RUNTIME_TYPES = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 13: 5, 14: 6, 15: 7, 16: 8, 17: 9, 18: 10, 19: 11, 36: 12, 37: 13,
                 35: 14, 34: 15, 33: 16}
#: Runtime type codes of packages the engine makes itself -> their Fallout 4 read ({0} the actor).
ENGINE_TYPES = {5: '{0}.IsInCombat()', 6: 'TES4Polyfill.InTalk({0})'}
#: A type list's FormList property -> its PKDT.Type.
LIST_TYPES = {f'TES4PackageType{code}': kind for code, kind in RUNTIME_TYPES.items()}
#: Comparison operators a type code is tested with.
_TESTS = {'==': operator.eq, '!=': operator.ne, '<': operator.lt, '<=': operator.le, '>': operator.gt,
          '>=': operator.ge}


def _is_type(conv, actor: str, code: int) -> str:
    """The Papyrus that is true while `actor` runs a package of type `code`; declares the list it reads."""
    if code in ENGINE_TYPES:
        return ENGINE_TYPES[code].format(actor)
    prop = f'TES4PackageType{code}'
    conv.sc.property_refs[prop] = 'FormList'
    return f'{prop}.HasForm({actor}.GetCurrentPackage())'


def type_test(conv, actor: str, op: str, code: int) -> 'str | None':
    """The Papyrus of `<actor>.GetCurrentAIPackage <op> <code>` on Fallout 4: any of the types that meet it, or none of
    those that do not, whichever are fewer. None for another game, or when every known type answers alike."""
    if not (is_fallout4() and conv.xref and conv.xref.is_fallout()):
        return None
    known = sorted({*ENGINE_TYPES, *RUNTIME_TYPES})
    met = [kind for kind in known if _TESTS[op](kind, code)]
    unmet = [kind for kind in known if kind not in met]
    if not met or not unmet:
        return None
    sign, fewer = ('', met) if len(met) <= len(unmet) else ('!', unmet)
    tests = ' || '.join(_is_type(conv, actor, kind) for kind in fewer)
    return f'{sign}({tests})' if len(fewer) > 1 else f'{sign}{tests}'
