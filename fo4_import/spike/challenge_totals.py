"""The FNV misc stats our scripts count for challenges from data: health from stimpaks and food.

F3NV_ChallengeSource carries its plugin's healing items (heal_values), counted as the player uses one. Speech
Successes and Failures come from the dialogue lines (speech_checks); barter, repairs and Miss Fortune need no data.

See: docs/fork/fo4_pipeline.md#challenges-totals
"""

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.consumable_effects import fnv_effects

#: FNV's Health actor value.
HEALTH = 16
#: ENIT.Flags bits: food counts as Health From Food, medicine as Health From Stimpaks.
FOOD, MEDICINE = 0x2, 0x4
#: CTDA operator (high three bits): equal.
EQUAL = 0x00


def healing(rec: dict) -> tuple:
    """(health FNV consumable `rec` gives outside Hardcore, in it), its effects a held perk changes left out; an
    instant effect gives its magnitude."""
    totals = [0.0, 0.0]
    for _, magnitude, _, duration, av, perks, hardcore, _ in fnv_effects(rec):
        if av != HEALTH or magnitude <= 0 or any(_passes(c, 1.0) for c in perks):
            continue
        for mode in (0, 1):
            if all(_passes(c, float(mode)) for c in hardcore):
                totals[mode] += magnitude * max(duration, 1)
    return tuple(round(t) for t in totals)


def _passes(cond: dict, value: float) -> bool:
    """Whether `==` condition `cond` passes on `value`."""
    return cond['op_flags'] & 0xE0 == EQUAL and cond['value'] == value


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
