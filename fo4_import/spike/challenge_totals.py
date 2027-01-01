"""The FNV misc stats our scripts count for challenges from data: health from stimpaks and food.

F3NV_ChallengeSource carries its plugin's healing items (heal_values), counted as the player uses one. Speech
Successes and Failures come from the dialogue lines (speech_checks); barter, repairs and Miss Fortune need no data.

See: docs/fork/fo4_pipeline.md#challenges-totals
"""

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.consumable_effects import fnv_effects
from fo4_import.spike.say_topics import HARDCORE

#: FNV's Health actor value.
HEALTH = 16
#: ENIT.Flags bits: food counts as Health From Food, medicine as Health From Stimpaks.
FOOD, MEDICINE = 0x2, 0x4
#: The effect tests any player passes: GetIsReference of the player, GetIsID of the player's base.
THE_PLAYER = frozenset({('GetIsReference', 0x14), ('GetIsID', 0x7)})


def healing(rec: dict) -> tuple:
    """(health FNV consumable `rec` gives outside Hardcore, in it) a player with no perk and no item its effects ask
    for; an instant effect gives its magnitude."""
    totals = [0.0, 0.0]
    for _, magnitude, _, duration, av, conditions in fnv_effects(rec):
        for mode in (0, 1) if av == HEALTH and magnitude > 0 else ():
            if all(_passes(c, mode) for c in conditions):
                totals[mode] += magnitude * max(duration, 1)
    return tuple(round(t) for t in totals)


def _passes(cond: dict, hardcore: int) -> bool:
    """Whether FNV `cond` passes on a bare player with Hardcore mode at `hardcore`."""
    asked = cond['func'], cond['p1']
    return C.compare(cond, float(hardcore if cond['func'] == HARDCORE else asked in THE_PLAYER))


def heal_values(builder, export_dir) -> dict:
    """F3NV_ChallengeSource's healing properties: this plugin's own consumables that heal, as the build made them."""
    rows = []
    for rec in export_records(export_dir, 'ALCH'):
        fnv, flags = int(rec['FormID'], 16), int(rec.get('ENIT.Flags', 0) or 0)
        made = builder.items.shared.get(fnv) or builder.items.made.get(fnv)
        off, on = healing(rec)
        if made and builder.ids.is_own(fnv) and flags & (FOOD | MEDICINE) and (off or on):
            rows.append((made, off, on, int(bool(flags & FOOD))))
    items, off, on, food = zip(*rows) if rows else ((),) * 4
    return {'HealItems': ('objects', list(items)), 'Heals': ('ints', list(off)),
            'HardcoreHeals': ('ints', list(on)), 'HealFood': ('ints', list(food))}
