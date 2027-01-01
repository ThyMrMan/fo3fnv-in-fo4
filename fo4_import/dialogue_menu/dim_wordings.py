"""What a player of low Intelligence says for a topic in FNV's menu (DIAL TDUM), as rows of the links file.

See: docs/fork/fo4_dialogue_menu_plan.md#dim-wording
"""

import functools

from fo4_import.base.install import source_walk
from fo4_import.pipeline.export_index import LOW_DEFAULT, LOW_SETTING, own_records, setting
from fo4_import.spike.records import shown
from record_convert.base.plugin_reader import first_sub, zstr

#: Fallout4.esm's Intelligence AVIF.
INTELLIGENCE = 0x2C6


@functools.cache
def dim_wordings() -> dict:
    """{FNV topic (export hex): its dim wording as shown, on one line}, no blanks."""
    found = ((rec.form_id, first_sub(rec.body, b'TDUM')) for rec, _ in source_walk(b'DIAL'))
    texts = {f'{fid:08X}': ' '.join(shown(zstr(data)).split()) for fid, data in found if data}
    return {dial: text for dial, text in texts.items() if text}


def wording_rows(builder, answers: dict) -> list:
    """[(answer topic, AVIF, highest value, text)] of `answers` {answer topic: FNV topic}: the plugin's own answer
    topics, and a master's whose FNV topic the plugin holds."""
    if not answers:
        return []
    texts, most = dim_wordings(), int(setting(builder.export_dir, LOW_SETTING, LOW_DEFAULT))
    held = {rec['FormID'].upper() for rec in own_records(builder.export_dir, 'DIAL')}
    return [(answer, INTELLIGENCE, most, texts[dial]) for answer, dial in answers.items()
            if dial in texts and (answer >> 24 == builder.writer.own_index or dial in held)]
