"""FO3/FNV CTDA fields that TES4's 24-byte layout does not carry.

A Fallout CTDA is 28 bytes: TES4's 20 shared bytes, then an explicit Run On
u32 and a Reference u32 in place of TES4's unused tail.  Its function indices
and its actor-value parameters follow Fallout's own tables.

See: docs/commentary/record_convert_conditions.md#fallout-ctda
"""


#: A CTDA at least this long carries Fallout's Run On / Reference tail.
FALLOUT_CTDA_SIZE = 28

#: FO3/FNV GetObjectiveCompleted / GetObjectiveDisplayed -> the objective state each reads.
OBJECTIVE_FUNCS = {420: 'Done', 421: 'Shown'}
