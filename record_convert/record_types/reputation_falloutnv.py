"""The globals an FO3/FNV reputation and karma are kept in.

See: docs/commentary/record_convert_character_data.md#fallout-reputation
"""


#: A reputation's globals in FormList order, with the value each starts at (None: its maximum).
SLOTS = (('Infamy', 0.0), ('Fame', 0.0), ('Mixed', 1.0), ('Good', 1.0), ('Bad', 1.0), ('Max', None))

#: The karma global, and FO3/FNV's Karma actor value.
KARMA_GLOBAL, KARMA_AV = 'TES4Karma', 23
