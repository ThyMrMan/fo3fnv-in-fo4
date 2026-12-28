"""FNV script `UseWeapon` calls as Fallout 4 Use Weapon packages, run as script packages.

FNV's `<actor>.UseWeapon <weapon> <stand at> <target> <shots> [crouch reload] [hold when blocked] [always hit]
[no damage]` has the actor shoot a number of times, then go back to its packages. FO4's Papyrus has no such
call, so the script conversion names a Package property after the call (FALLOUT4_USE_WEAPON_PREFIX, the
arguments but the target joined by '__') and TES4Polyfill.UseWeapon runs it through the script-package quest
(script_packages). The build makes that package here: a copy of vanilla's UseWeapon instance at the stand-at
reference (where the actor is when that is none the build has), the weapon by its FNV EditorID (the
template's when it does not convert), one shot per volley for the call's count, the call's four Bools, and
the target as the actor's linked ref on the helper keyword, which the Polyfill sets from the call's target
(a script variable as often as a placed reference). Its OnEnd (F3NV_UseWeaponPackage) takes it back out. A
creature's built-in weapon (creature_gear), which its stand-in does not carry, is kept in `packages.guns` for the
script-package quest, which gives it to the actor first: neither game has an actor use a weapon it lacks.

See: docs/fork/fo4_pipeline.md#script-use-weapon
"""

import struct

from fo4_import.base.vmad import package_fragments
from fo4_import.helpers_plugin import form_id
from fo4_import.spike.packages import NEAR_REFERENCE, NEAR_SELF, SHOT_INPUT, TARGET_LINKED, TARGET_OBJECT, \
    WEAPON_INPUT, pack_package
from fo4_import.spike.script_packages import quest_id
from script_convert.constants import FALLOUT4_HELPER_USE_WEAPON_TARGET, FALLOUT4_USE_WEAPON_PREFIX
from record_convert.base.writer import pack_subrecord

#: derive_formid site of a call's package (key: its property name).
SITE = 'FNV script UseWeapon'
#: The package's end fragment script, and its flag (OnEnd only).
SCRIPT, ON_END = 'F3NV_UseWeaponPackage', 0x02
#: The call's arguments after the stand-at reference, in order, with FNV's defaults (GECK UseWeapon).
FLAGS = (('Volleys To Fire', 1), ('Crouch Reload?', 1), ('Hold When Blocked?', 1), ('Always Hit?', 0),
         ('Do No Damage?', 0))


def use_weapon_package(packages, prop: str, reference) -> int:
    """The FO4 package of script UseWeapon property `prop`, written once through `packages` (spike.packages);
    `reference(name)` is the built reference an FNV EditorID names, else None."""
    made = packages.calls
    if prop not in made:
        builder = packages.builder
        weapon, stand, *rest = prop[len(FALLOUT4_USE_WEAPON_PREFIX):].split('__')
        fid = made[prop] = builder.writer.derive_formid(SITE, prop)
        ref = reference(stand)
        place = struct.pack('<iIi', NEAR_REFERENCE, ref, 0) if ref else struct.pack('<iIi', NEAR_SELF, 0, 0)
        keyword = form_id(FALLOUT4_HELPER_USE_WEAPON_TARGET, builder.scripts.helper_index)
        inputs = {SHOT_INPUT: struct.pack('<iIi', TARGET_LINKED, keyword, 0)}
        item = builder.items.by_name(weapon)
        inputs.update({WEAPON_INPUT: struct.pack('<iIi', TARGET_OBJECT, item, 0)} if item else {})
        if item in builder.items.gear.values():
            packages.guns[fid] = item
        vmad = pack_subrecord('VMAD', package_fragments(SCRIPT, ON_END, {'Packages': quest_id(builder),
                                                                         'TargetLink': keyword}))
        builder.writer.add_record('PACK', pack_package(fid, {'EditorID': prop[len('TES4'):]},
                                                        packages.vanilla['UseWeapon'], place, b'', vmad,
                                                        _values(packages.slots['UseWeapon'], rest), inputs))
        builder.scripts.used.append(SCRIPT)
        builder.counts['PACK UseWeapon (script call)'] += 1
    return made[prop]


def _values(slots: dict, args: list) -> dict:
    """{value slot: CNAM} of a call's shot count and Bools (FLAGS, FNV's default where `args` lacks one or a
    script variable gives it), one shot per volley."""
    values = {'Volley Fire?': b'\0', 'Volley Shots Min': struct.pack('<i', 1), 'Volley Shots Max': struct.pack('<i', 1)}
    for (name, default), arg in zip(FLAGS, [*args, *[None] * len(FLAGS)]):
        number = int(arg) if arg and arg.lstrip('-').isdigit() else default
        values[name] = struct.pack('<i', max(number, 1)) if name == 'Volleys To Fire' else bytes([bool(number)])
    return {slots[name]: value for name, value in values.items() if name in slots}
