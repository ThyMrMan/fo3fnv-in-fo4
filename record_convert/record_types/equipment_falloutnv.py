"""FO3/FNV weapon animation types, and the list each kind of weapon is in."""


#: FO3/FNV weapon animation types after Hand to Hand (0): 1 Melee (1 Hand) to 13 Thrown (1 Hand).
_ANIM_TYPES = range(1, 14)

#: FO3/FNV weapon animation type -> the FormList of its weapons, which converted GetWeaponAnimType reads.
WEAPON_ANIM_LISTS = {kind: f'TES4WeapAnimType{kind}' for kind in _ANIM_TYPES}
