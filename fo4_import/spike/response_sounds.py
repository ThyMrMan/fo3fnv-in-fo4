"""The sounds FNV responses name (INFO TRDT): what a dog barks or a song plays in place of a recording.

The export leaves them out, so they are read from the source plugins.

See: docs/fork/fo4_pipeline.md#response-sounds
"""

import functools
import struct

from fo4_import.base.install import source_walk
from record_convert.base.plugin_reader import subrecords

#: Byte offsets of a response's number (u8) and sound (SOUN FormID) in FNV TRDT; older records end before the sound.
NUMBER_AT, SOUND_AT = 12, 16
#: FNV topic type Radio, whose lines' sounds are songs their station's playlist plays.
RADIO_TOPIC = '7'


@functools.cache
def response_sounds(skip: int = 0) -> dict:
    """{FNV INFO FormID: [(a response's number, its SOUN or 0)] in order} of the source's lines naming a sound, as the
    source stack after its first `skip` plugins reads them (source_walk)."""
    out = {}
    for rec, _ in source_walk(b'DIAL', b'INFO', bodies=(b'INFO',), skip=skip):
        found = [(data[NUMBER_AT], struct.unpack_from('<I', data, SOUND_AT)[0]) for tag, data in subrecords(rec.body)
                 if tag == b'TRDT' and len(data) >= SOUND_AT + 4] if rec.sig == b'INFO' else []
        if any(sound for _, sound in found):
            out[rec.form_id] = found
    return out


def on_radio(dials: dict, rec: dict) -> bool:
    """Whether FNV line `rec` is of a radio topic (`dials`: {FormID: DIAL})."""
    return dials.get(rec['ParentDIAL'].upper(), {}).get('DATA.Type') == RADIO_TOPIC


def line_sounds(builder, dials: dict, rec: dict) -> tuple:
    """The SNDR (`builder.sounds`) each response of FNV line `rec` plays, 0 for its recording; () when none names
    one and on the radio."""
    named = {} if on_radio(dials, rec) else dict(response_sounds().get(int(rec['FormID'], 16), ()))
    if not named:
        return ()
    numbers = [int(rec.get(f'Response[{i}].ResponseNumber') or i + 1) for i in range(int(rec.get('ResponseCount') or 0))]
    return tuple(builder.sounds.descriptor(named.get(number, 0)) for number in numbers)
