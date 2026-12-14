"""FO3/FNV patrol points: Skyrim's own patrol data, the embedded script run by the arrival topic.

A FO3/FNV patrol point (a REFR on a Patrol package's linked chain) carries an
idle time, an idle, an embedded script and a topic. Skyrim's REFR keeps the
idle time, the Patrol Script Marker and a topic natively (XPRD XPPA INAM
PDTO, 3,179 vanilla markers), and a patroller says that topic as it arrives.
A marker with a script names a silent topic of its own instead, whose one
INFO runs the marker's PM_ fragment on the arriving actor; that fragment says
the marker's own topic after the script.

See: docs/commentary/record_convert_package.md#patrol-points
"""

import os

from ..base.text_reader import parse_record_block
from .scripts_falloutnv import has_code

#: The key every exported patrol point carries (its XPRD idle time).
PATROL_KEY = 'Patrol.IdleTime'


def is_patrol_point(rec: dict) -> bool:
    """Whether a reference is a FO3/FNV patrol point."""
    return PATROL_KEY in rec


def has_patrol_script(rec: dict) -> bool:
    """Whether a patrol point's embedded script does anything."""
    return has_code(rec.get('Patrol.Script') or '')


def patrol_scan_source(rec: dict, formid_to_edid: dict) -> str:
    """A patrol point's script and `Say <topic>`, for the call-site scans."""
    topic = formid_to_edid.get((rec.get('Patrol.Topic') or '').upper(), '')
    return (rec.get('Patrol.Script') or '') + (f'\nSay {topic}\n' if topic else '')


def load_patrol_points(export_dir: str) -> list:
    """The REFR records carrying patrol data, without parsing every other REFR."""
    path = os.path.join(export_dir, 'REFR.txt')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8', errors='replace') as f:
        chunks = f.read().split('---RECORD_BEGIN---')
    return [parse_record_block(c.splitlines()) for c in chunks if f'\n{PATROL_KEY}=' in c]
