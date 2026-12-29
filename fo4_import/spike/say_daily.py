"""FO3/FNV Say Once a Day across a line's copies: one actor value per line, kept on whoever said it.

FO3/FNV remember a Say Once a Day line on its speaker for 12 game hours, and
the topic goes on to its next line meanwhile. Fallout 4's own Reset Hours is
one clock per INFO for every speaker, and the build says one line through
several INFOs (a greeting, an answer, a chat, a script's Say). So the line gets
an actor value holding the game day its speaker may say it again: each copy
sets it as it begins (the F3NV_SaidToday script) and passes only once
GameDaysPassed has reached it. A radio line is left out: its program must
always have a next line.

See: docs/fork/fo4_pipeline.md#say-once-a-day
"""

import struct

from fo4_import.base.support_records import pack_avif
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from script_convert.radio_lines import is_radio

#: FNV INFO DATA second flags' Say Once a Day.
SAY_DAILY = 0x01
#: Fallout4.esm's GameDaysPassed, and it as a CTDA's comparison value.
GAME_DAYS = 0x39
DAYS_VALUE = struct.unpack('<f', struct.pack('<I', GAME_DAYS))[0]
#: The derive_formid site of the actor values (key: the FNV line), and the script each line carries.
SITE, SCRIPT = 'FNV say once a day', 'F3NV_SaidToday'
#: The CTDA test: at most a global.
UNTIL = 0xA0 | C.USE_GLOBAL


def says_daily(rec: dict) -> bool:
    """Whether FNV line `rec` is Say Once a Day and no radio line."""
    return bool(int(rec.get('DATA.Flags2', 0) or 0) & SAY_DAILY) and not is_radio(rec)


class SayDaily:
    """The Say Once a Day lines' actor values: `rests` {FNV line: AVIF}, made on first use by `writer`."""

    def __init__(self, writer):
        """No lines yet."""
        self.rests, self.writer = {}, writer

    def _rest(self, line: str) -> int:
        """FNV line `line`'s actor value: a master's when its build made one."""
        line = line.upper()
        if line not in self.rests:
            self.rests[line] = self.writer.derive_formid(SITE, line)
        return self.rests[line]

    def rested(self, line: str) -> bytes:
        """The CTDA passing while the speaker may say FNV line `line`."""
        return R.pack_ctda(UNTIL, DAYS_VALUE, C.FO4.index('GetValue'), self._rest(line))

    def script(self, line: str, also: str = '') -> tuple:
        """The script entry resting FNV line `line`, and `also`, for its speaker."""
        rests = {'Until': self._rest(line), **({'AlsoUntil': self._rest(also)} if also else {})}
        return SCRIPT, {**rests, 'GameDaysPassed': GAME_DAYS}, {}

    def records(self) -> list:
        """The actor values, in line order."""
        return [pack_avif(fid, f'FNV_SaidToday_{line}', '') for line, fid in sorted(self.rests.items())]
