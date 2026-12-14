"""FO3/FNV perk Activate choices as a Fallout 4 perk's fragment script.

FNV's Activate entry point (27) adds a choice to activating a reference and
runs the effect's result script on it. Fallout 4's Activate (14) runs
`Fragment_Entry_NN(akTargetRef, akActor)` of the perk's fragment script, as
vanilla's `PRKF_Cannibal_0004B259`. Effect i of the FNV perk is
`Fragment_Entry_<i>`; each converts as a TopicInfo fragment whose implicit
subject is the activated reference (`akSpeakerRef`, as terminal items).

See: docs/fork/fo4_perks.md#activate
"""

from record_convert.record_types.world_falloutnv import export_is_fallout
from script_convert import target
from script_convert.constants import script_prefix
from script_convert.context_setup import load_records
from script_convert.converter import ScriptConverter
from script_convert.record_names import record_script
from script_convert.symbols import property_declarations
from script_convert.trace_points import items

#: FNV's Activate entry point.
ACTIVATE = 27


def perk_script_name(formid: str) -> str:
    """The PK_ fragment script name of the perk with source FormID `formid`."""
    return record_script(script_prefix('_PK__'), formid)


def fragment_name(effect: int) -> str:
    """The fragment function of FNV perk effect index `effect`."""
    return f'Fragment_Entry_{effect:02d}'


def activate_effects(rec: dict) -> list:
    """Indexes of `rec`'s Activate effects that run a result script."""
    count = int(rec.get('EffectCount', 0) or 0)
    return [i for i in range(count) if int(rec.get(f'Effect[{i}].EntryPoint', -1)) == ACTIVATE
            and (rec.get(f'Effect[{i}].ScriptText') or '').strip()]


def perk_work(export_dir: str) -> list:
    """An FO3/FNV export's PERKs with activate scripts, on Fallout 4; else []."""
    if not (target.is_fallout4() and export_is_fallout(export_dir)):
        return []
    return [r for r in load_records(export_dir, ('PERK',))['PERK'] if activate_effects(r)]


def perk_fragments_psc(rec: dict, xref) -> str:
    """The Papyrus of one PERK's fragment script (extends Perk), one fragment per activate_effects() effect."""
    conv, bodies = ScriptConverter(xref), []
    for i in activate_effects(rec):
        body = ['  ObjectReference akSpeakerRef = akTargetRef'] + conv.convert_fragment(rec[f'Effect[{i}].ScriptText'],
                                                                                          'TopicInfo')
        bodies += [f'Function {fragment_name(i)}(ObjectReference akTargetRef, Actor akActor)', *items(body),
                   'EndFunction', '']
    head = [f'ScriptName {perk_script_name(rec["FormID"])} extends Perk Hidden', '']
    props = property_declarations(dict(conv.sc.property_refs), set())
    return '\n'.join(head + props + [''] + bodies + conv.get_cell_family_helpers())
