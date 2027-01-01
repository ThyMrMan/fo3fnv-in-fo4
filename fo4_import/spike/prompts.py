"""New Vegas's activation prompts (XATO) as Fallout 4's: an activator's or a person's ATTX, a door's open and close
texts. Read from the source plugins: the export drops them.

See: docs/fork/fo4_pipeline.md#activation-prompts
"""

import functools

from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.placement import prompts
from fo4_import.spike.records import with_sub
from record_convert.base.plugin_reader import first_sub, subrecords, zstr
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: FormID site of a door's or activator's copy with a reference's own prompt, keyed by its EditorID and the prompt.
PROMPT_SITE = 'base with a prompt'
#: {copied record type: its prompt subrecords}: an activator's before its FNAM, a door's last.
TEXTS = {'ACTI': ('ATTX',), 'DOOR': ('ONAM', 'CNAM')}
#: A record header's bytes.
HEADER = 24


@functools.cache
def base_prompts() -> dict:
    """{FNV activator FormID: its prompt}."""
    found = ((rec.form_id, first_sub(rec.body, b'XATO')) for rec, _ in source_walk(b'ACTI'))
    return {fid: text for fid, data in found if data and (text := zstr(data))}


@functools.cache
def _by_base() -> dict:
    """{FNV base FormID: the prompt of a reference placing it}."""
    return dict(prompts().values())


def actor_prompt(fnv: int):
    """The record edit giving FNV person or creature `fnv` its reference's prompt."""
    text = _by_base().get(fnv)
    return with_sub(b'ATTX', f'{text}\0'.encode('cp1252') if text else b'', ())


def prompted(sig: str, record: bytes, fid: int, text: str) -> bytes:
    """Packed `sig` record `record` on `fid` with the prompt `text`, its EditorID ending in the FormID."""
    subs, tags = b'', TEXTS[sig]
    texts = b''.join(pack_string_subrecord(tag, text) for tag in tags)
    for tag, data in subrecords(record[HEADER:]):
        name = tag.decode('latin1')
        if name == 'EDID':
            data = data.rstrip(b'\0') + f'Prompt{fid & 0xFFFFFF:06X}\0'.encode()
        if name == 'FNAM' and sig == 'ACTI':
            subs += texts
        subs += pack_subrecord(name, data) if name not in tags else b''
    return pack_fo4_record(sig, fid, 0, subs + (texts if sig == 'DOOR' else b''))


class Prompts:
    """Copies of the doors and activators placed with a prompt of their reference's own."""

    def __init__(self, builder):
        """No record seen, no copy made."""
        self.builder, self.records, self.made = builder, {}, {}

    def add(self, fnv: int, sig: str, fid: int, record: bytes) -> None:
        """Note FNV base `fnv`'s `record` on `fid`, if a reference may ask a copy."""
        if sig in TEXTS and fnv in _by_base():
            self.records[fid] = sig, record

    def base_of(self, ref: dict, base: int) -> int:
        """The base `ref` places: `base`'s copy with the prompt of its own, else `base`."""
        fnv, text = prompts().get(int(ref['FormID'], 16), (0, ''))
        if not text or base not in self.records or text == base_prompts().get(fnv):
            return base
        if (base, text) not in self.made:
            sig, record = self.records[base]
            edid = zstr(first_sub(record[HEADER:], b'EDID'))
            fid = self.made[base, text] = self.builder.writer.derive_formid(PROMPT_SITE, f'{edid} {text}')
            self.builder.writer.add_record(sig, prompted(sig, record, fid, text))
            self.builder.counts[f'{sig} copies with a prompt'] += 1
        return self.made[base, text]
