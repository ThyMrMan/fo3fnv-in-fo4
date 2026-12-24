"""FNV acoustic environments (ASPC ANAM, the EAX presets) as Fallout 4 reverb records of the same parameters.

FO4's REVB holds an I3DL2 reverb (decay time, high-frequency reference, room
and reflection levels, delays, diffusion, density), the parameters an EAX
preset sets, so each of FNV's 30 environments becomes a REVB of its preset
(PRESETS, the EAX and I3DL2 preset table; levels in mB, times in seconds).
Vanilla's IntNauticalRoomsSmallReverb is the EAX bathroom, which gives FO4's
units: milliseconds, whole dB, hundredths, a reflection delay of 255 steps
over 300 ms. A reverb's class is the vanilla one's nearest it (acoustics.REVERBS).

See: docs/fork/fo4_pipeline.md#acoustic-reverb
"""

import struct

from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.records import pack_u32
from record_convert.base.writer import pack_subrecord

#: EAX number -> name, room, room HF, decay, HF ratio, reflections, delay, reverb, delay, diffusion, density, HF Hz.
PRESETS = {
    1: ('Default', -10000, 0, 1.0, 0.5, -10000, 0.02, -10000, 0.04, 100, 100, 5000),
    2: ('Generic', -1000, -100, 1.49, 0.83, -2602, 0.007, 200, 0.011, 100, 100, 5000),
    3: ('PaddedCell', -1000, -6000, 0.17, 0.1, -1204, 0.001, 207, 0.002, 100, 100, 5000),
    4: ('Room', -1000, -454, 0.4, 0.83, -1646, 0.002, 53, 0.003, 100, 100, 5000),
    5: ('Bathroom', -1000, -1200, 1.49, 0.54, -370, 0.007, 1030, 0.011, 100, 60, 5000),
    6: ('Livingroom', -1000, -6000, 0.5, 0.1, -1376, 0.003, -1104, 0.004, 100, 100, 5000),
    7: ('StoneRoom', -1000, -300, 2.31, 0.64, -711, 0.012, 83, 0.017, 100, 100, 5000),
    8: ('Auditorium', -1000, -476, 4.32, 0.59, -789, 0.02, -289, 0.03, 100, 100, 5000),
    9: ('ConcertHall', -1000, -500, 3.92, 0.7, -1230, 0.02, -2, 0.029, 100, 100, 5000),
    10: ('Cave', -1000, 0, 2.91, 1.3, -602, 0.015, -302, 0.022, 100, 100, 5000),
    11: ('Arena', -1000, -698, 7.24, 0.33, -1166, 0.02, 16, 0.03, 100, 100, 5000),
    12: ('Hangar', -1000, -1000, 10.05, 0.23, -602, 0.02, 198, 0.03, 100, 100, 5000),
    13: ('CarpetedHallway', -1000, -4000, 0.3, 0.1, -1831, 0.002, -1630, 0.03, 100, 100, 5000),
    14: ('Hallway', -1000, -300, 1.49, 0.59, -1219, 0.007, 441, 0.011, 100, 100, 5000),
    15: ('StoneCorridor', -1000, -237, 2.7, 0.79, -1214, 0.013, 395, 0.02, 100, 100, 5000),
    16: ('Alley', -1000, -270, 1.49, 0.86, -1204, 0.007, -4, 0.011, 100, 100, 5000),
    17: ('Forest', -1000, -3300, 1.49, 0.54, -2560, 0.162, -613, 0.088, 79, 100, 5000),
    18: ('City', -1000, -800, 1.49, 0.67, -2273, 0.007, -2217, 0.011, 50, 100, 5000),
    19: ('Mountains', -1000, -2500, 1.49, 0.21, -2780, 0.3, -2014, 0.1, 27, 100, 5000),
    20: ('Quarry', -1000, -1000, 1.49, 0.83, -10000, 0.061, 500, 0.025, 100, 100, 5000),
    21: ('Plain', -1000, -2000, 1.49, 0.5, -2466, 0.179, -2514, 0.1, 21, 100, 5000),
    22: ('ParkingLot', -1000, 0, 1.65, 1.5, -1363, 0.008, -1153, 0.012, 100, 100, 5000),
    23: ('SewerPipe', -1000, -1000, 2.81, 0.14, 429, 0.014, 648, 0.021, 80, 60, 5000),
    24: ('Underwater', -1000, -4000, 1.49, 0.1, -449, 0.007, 1700, 0.011, 100, 100, 5000),
    25: ('SmallRoom', -1000, -600, 1.1, 0.83, -400, 0.005, 500, 0.01, 100, 100, 5000),
    26: ('MediumRoom', -1000, -600, 1.3, 0.83, -1000, 0.01, -200, 0.02, 100, 100, 5000),
    27: ('LargeRoom', -1000, -600, 1.5, 0.83, -1600, 0.02, -1000, 0.04, 100, 100, 5000),
    28: ('MediumHall', -1000, -600, 1.8, 0.7, -1300, 0.015, -800, 0.03, 100, 100, 5000),
    29: ('LargeHall', -1000, -600, 1.8, 0.7, -2000, 0.03, -1400, 0.06, 100, 100, 5000),
    30: ('Plate', -1000, -200, 1.3, 0.9, 0, 0.002, 0, 0.01, 100, 75, 5000),
}
#: REVB DATA: decay ms, HF reference, four levels in dB, decay HF ratio, reflection and reverb delays, diffusion, density.
DATA = '<HHbbbbBBBBBB'
#: Reflection delay steps and the milliseconds they cover (the I3DL2 limit).
DELAY_STEPS, DELAY_LIMIT = 255, 300
#: ledger site of a reverb (key: the EAX environment number).
REVERB_SITE = 'FNV reverb'


def decibels(level: int) -> int:
    """`level` mB in whole dB, as a signed byte holds."""
    return max(-128, min(127, int(level / 100)))


def data(preset: tuple) -> bytes:
    """REVB DATA of PRESETS row `preset`."""
    _, room, room_hf, decay, ratio, reflect, reflect_s, reverb, reverb_s, diffusion, density, reference = preset
    return struct.pack(DATA, round(decay * 1000), reference, decibels(room), decibels(room_hf), decibels(reflect),
                       decibels(reverb), round(ratio * 100), int(reflect_s * 1000 * DELAY_STEPS / DELAY_LIMIT),
                       round(reverb_s * 1000), diffusion, density, 0)


class Reverbs:
    """FO4 REVBs for EAX environments, written once each through a cell builder."""

    def __init__(self, builder):
        """Reverbs made through `builder`."""
        self.builder, self.made = builder, {}

    def reverb(self, environment: int, kind: int) -> int:
        """The REVB of EAX `environment` in reverb class `kind`, written once; 0 for none (0 or unknown)."""
        if environment not in PRESETS:
            return 0
        if environment not in self.made:
            fid = self.made[environment] = self.builder.writer.derive_formid(REVERB_SITE, environment)
            body = pack_subrecord('EDID', f'FNV_Reverb{PRESETS[environment][0]}'.encode() + b'\0')
            body += pack_subrecord('DATA', data(PRESETS[environment])) + pack_u32('ANAM', kind)
            self.builder.writer.add_record('REVB', pack_fo4_record('REVB', fid, 0, body))
            self.builder.counts['reverbs'] += 1
        return self.made[environment]
