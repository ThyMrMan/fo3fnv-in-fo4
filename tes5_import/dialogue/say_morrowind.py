"""The topics made for Morrowind's scripted `Say` lines, by their marker field.

See: docs/commentary/morrowind_runtime.md#scripted-say
"""

from ..base.text_reader import get_formid

#: The export field marking a DIAL that exists only to carry one `Say` line.
SAY_FIELD = 'MorrowindSay'


def say_topic_fids(by_type: dict) -> list:
    """The raw24 FormID of each topic a Morrowind `Say` line was exported as.

    See: docs/commentary/morrowind_runtime.md#scripted-say
    """
    return [get_formid(rec, 'FormID') & 0xFFFFFF
            for rec in by_type.get('DIAL', []) if rec.get(SAY_FIELD)]
