"""Whether an actor's base has no health, which is how FO3, FNV and Oblivion place a corpse.

See: docs/commentary/record_convert_actors.md#fallout-starts-dead
"""

from ..base.text_reader import get_int


def is_dead_base(rec: dict) -> bool:
    """Whether NPC_/CREA `rec` (templates followed) loads dead: base health 0.

    See: docs/commentary/record_convert_actors.md#fallout-starts-dead
    """
    return any(key in rec and get_int(rec, key) <= 0 for key in ('DATA.Health', 'DATA.BaseHealth'))
