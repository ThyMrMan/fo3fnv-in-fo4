"""FNV's spin attacks (attackspin, attackspin2: miniguns, flamers) as FO4's charge and automatic fire clips.

A spin clip is three parts by its text keys: up to `Fire` it spins up, `Fire` to `Loop` repeats while the trigger is
held, and from `Loop` it spins down. FO4's are WPNChargeUp*, WPNFireAuto* and WPNChargeDown*.

See: docs/fork/fo4_gun_animation.md#minigun-barrel
"""

from asset_convert.havok.gun_vocabulary_falloutnv import LOOP_ACTION
from asset_convert.havok.hkx_anim import held_to, slice_clip

#: The FNV attack actions' name of a spin, and the text keys (lower case) its repeated part lies between.
SPIN, FIRE_KEY, LOOP_KEY = 'attackspin', 'fire', 'loop'
#: The parts of a spin clip (cut_piece's pieces) the charge clips play.
UP, DOWN = 'spin up', 'spin down'
CHARGES = (('WPNChargeUp', UP), ('WPNChargeUpSighted', UP), ('WPNChargeDown', DOWN), ('WPNChargeDownSighted', DOWN))


def spun(rows: list, cls: str, attack: str, exists) -> list:
    """Plan `rows` [(FO4 clip, FNV stem, piece)] of class `cls` with spin `attack`'s clip in the charge and automatic
    fire clips' place, where `exists`(stem); `rows` unchanged for another attack."""
    if not attack.startswith(SPIN):
        return rows
    charges = [(clip, cls + attack, piece) for clip, piece in CHARGES] if exists(cls + attack) else []
    kept = [row for row in rows if row[0] not in {c[0] for c in charges}]
    swapped = lambda stem: stem.replace(LOOP_ACTION, attack)
    return [(clip, swapped(stem) if exists(swapped(stem)) else stem, piece) for clip, stem, piece in kept] + charges


def spans(clip) -> 'tuple | None':
    """When FNV `clip`'s repeated part starts and ends; None without its keys."""
    keys = {k.strip().lower(): float(t) for t, k in clip.text_keys or ()}
    return (keys[FIRE_KEY], keys[LOOP_KEY]) if {FIRE_KEY, LOOP_KEY} <= keys.keys() else None


def part(clip, piece: str, length: float):
    """`clip`'s UP or DOWN part, the way down lasting at least `length` (the graph's triggers run to a second in), or
    for any other `piece` the part it repeats; None (all of `clip` for the repeated part) without spans()."""
    times = spans(clip)
    if piece == UP:
        return times and slice_clip(clip, 0.0, times[0])
    if piece == DOWN:
        return times and held_to(slice_clip(clip, times[1], float(clip.times[-1])), length)
    return slice_clip(clip, *times) if times else clip
