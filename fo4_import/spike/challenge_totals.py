"""The FNV misc stats our scripts count for challenges: health from stimpaks and food, and failed Speech checks.

F3NV_ChallengeSource carries its plugin's healing items (heal_values), counted as the player uses one; a Speech
check's failing answer line carries SPEECH_SCRIPT (speech_failed). Barter, repairs and Miss Fortune need no data.

See: docs/fork/fo4_pipeline.md#challenges-totals
"""

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.challenges import counting_quest
from fo4_import.spike.consumable_effects import fnv_effects
from fo4_import.spike.say_topics import raws
from fo4_import.spike.skill_tags import skill_check

SPEECH_SCRIPT = 'F3NV_SpeechFailed'
#: FNV's Health and Speech actor values.
HEALTH, SPEECH = 16, C.FNV_AV_NAMES.index('Speech')
#: ENIT.Flags bits: food counts as Health From Food, medicine as Health From Stimpaks.
FOOD, MEDICINE = 0x2, 0x4
#: CTDA operators (high three bits): less, less or equal; equal.
LESS, EQUAL = (0x80, 0xA0), 0x00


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


def speech_failed(builder, rec: dict) -> list:
    """The helper scripts of FNV answer line `rec`: SPEECH_SCRIPT on a Speech check's failing line of a build with
    challenges."""
    challenges = getattr(builder, 'challenges', None)
    if not challenges or not challenges.kept or not _fails(rec):
        return []
    builder.counts['Speech check failures counted'] += 1
    return [(SPEECH_SCRIPT, {'Challenges': counting_quest(builder.writer)}, {})]


def _fails(rec: dict) -> bool:
    """Whether FNV line `rec` is gated below a Speech number."""
    return any((check := skill_check(raw)) and check[0] == SPEECH and C.parse(raw)['op_flags'] & 0xE0 in LESS
               for raw in raws(rec))
