"""FO3/FNV package scripts written as a Skyrim package's fragment script.

Which sections exist is `record_convert.packages.scripts_falloutnv`, the contract
the importer's VMAD reads too; this writes the `PF_` script those name, and
hands the importer the properties it declares. On Fallout 4 a section also runs
the actor scripts' package blocks that name the package (`package_events`).

See: docs/commentary/script_convert.md#package-fragments
"""

from script_convert.constants import script_prefix
from script_convert.converter import ScriptConverter
from script_convert.given_packages import given_end
from script_convert.machine_calls import begin_idle
from script_convert.package_events import chat_arrival, day_done, end_idle, walk_up
from script_convert.record_names import record_script
from script_convert.say_to_done import fragment_calls, held_says
from script_convert.scro_refs import add_scro_ref, resolve_scro_aliases, scro_list
from script_convert.symbols import property_declarations
from script_convert.target import is_fallout4
from script_convert.trace_points import items, package
from record_convert.packages.scripts_falloutnv import chat_topic, folds_change, package_sections, section_source


def package_fragment_name(formid: str) -> str:
    """The PF_ script name of the package with source FormID `formid`."""
    return record_script(script_prefix('_PF__'), formid)


def _walk_up(rec: dict, section: str, conv, sections: list) -> list:
    """An FO4 OnBegin's walk_up lines (running the OnEnd of `sections`), then an OnEnd's day_done lines, their
    properties declared."""
    end = next((f'Fragment_{i}' for i, (name, _flag) in enumerate(sections) if name == 'OnEnd'), None)
    props, lines = walk_up(rec, end) if section == 'OnBegin' and is_fallout4() else ({}, [])
    day_props, day_lines = day_done(rec, section)
    conv.sc.property_refs.update({**props, **day_props})
    return lines + day_lines


def _chat(rec: dict, section: str, conv, xref) -> list:
    """An NPC chat's chat_arrival lines for `section` (opening an OnEnd, closing an OnBegin), properties declared."""
    topic = chat_topic(rec, xref.formid_to_edid) if xref else ''
    props, lines = chat_arrival(rec, section, topic)
    conv.sc.property_refs.update(props)
    return lines


def _body(conv, source: str, section: str) -> list:
    """`source`'s converted lines. An FO4 OnBegin that resets its own actor only evaluates it: a reset would start
    this package over, and with it these lines, for ever.

    See: docs/fork/fo4_pipeline.md#reset-ai
    """
    lines = conv.convert_fragment(source, 'TopicInfo')
    if section != 'OnBegin' or not is_fallout4():
        return lines
    own = '((akSpeakerRef as Actor))'
    return [line.replace(f'TES4Polyfill.ResetAI{own}', f'TES4Polyfill.EvaluatePackage{own}') for line in lines]


def _convert_package(rec: dict, xref, hooks: dict) -> tuple:
    """(converter, fragment function lines) for one package's sections; `hooks` {section: [(script, function)]}.

    Each body converts as a TopicInfo fragment, whose implicit subject is
    `akSpeakerRef`; here that is the actor running the package.
    """
    conv = ScriptConverter(xref)
    bodies, sections = [], package_sections(rec, hooks)
    for i, (section, _flag) in enumerate(sections):
        source = section_source(rec, section, xref.formid_to_edid)
        refs = scro_list(rec, f'{section}.')
        if section == 'OnEnd' and folds_change(rec):
            refs += scro_list(rec, 'OnChange.')
        for fid in refs:
            add_scro_ref(conv, fid, xref)
        conv.set_scro_aliases(resolve_scro_aliases(source, refs, xref))
        guard = _end_guard(section, i)
        bodies += [f'Function Fragment_{i}(Actor akActor)', *guard[:-1], '  ObjectReference akSpeakerRef = akActor']
        chat = _chat(rec, section, conv, xref)
        opening, closing = ([], chat) if section == 'OnBegin' else (chat, [])
        bodies += opening + _body(conv, source, section) + fragment_calls(hooks.get(section, ()), 'akActor')
        bodies += closing + _walk_up(rec, section, conv, sections) + guard[-1:]
        props, done = given_end(rec, section)
        conv.sc.property_refs.update(props)
        bodies += begin_idle(rec, section) + end_idle(rec, section) + done + ['EndFunction', '']
    return conv, bodies


def package_psc(rec: dict, xref, hooks=None) -> str:
    """The Papyrus of one package's fragment script, one Fragment_N per section (`hooks` as _convert_package)."""
    hooks = hooks or {}
    conv, bodies = _convert_package(rec, xref, hooks)
    head = [f'ScriptName {package_fragment_name(rec["FormID"])} extends Package Hidden', '']
    props = property_declarations(dict(conv.sc.property_refs), set())
    bodies = held_says(items(package(bodies, package_fragment_name(rec['FormID']))))
    return '\n'.join(head + props + _end_arrays(rec, hooks) + [''] + bodies + conv.get_fragment_helpers())


def _end_call(i: int) -> str:
    """TES4Polyfill.PackageEndRepeats on fragment `i`'s actor arrays."""
    return f'TES4Polyfill.PackageEndRepeats(Self, akActor, TES4Ended_{i}, TES4EndedAt_{i})'


def _end_guard(section: str, i: int) -> list:
    """Fragment `i`'s FO4 end guard lines, then its closing restamp; [] for a begin or another target."""
    if section not in ('OnEnd', 'OnChange') or not is_fallout4():
        return []
    return [f'  If !TES4Ended_{i}', f'    TES4Ended_{i} = new Actor[1]', f'    TES4EndedAt_{i} = new Float[1]',
            '  EndIf', f'  If {_end_call(i)}', '    Return', '  EndIf', f'  {_end_call(i)}']


def _end_arrays(rec: dict, hooks: dict) -> list:
    """The script variables of the package's guarded fragments."""
    return [line for i, (section, _flag) in enumerate(package_sections(rec, hooks)) if _end_guard(section, i)
            for line in (f'Actor[] TES4Ended_{i}', f'Float[] TES4EndedAt_{i}')]
