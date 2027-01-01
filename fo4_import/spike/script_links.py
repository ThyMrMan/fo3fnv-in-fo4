"""The links a dependent plugin's changed master scripts add, held by the scripts themselves.

A source with masters may change a master's SCPT (YUP's follower quest script). Its conversion wins in game under the
master's name, on every record attaching it: the master's, and any other mod's copy, all filled for the master's
version. FO3/FNV keep a script's references in the script; Fallout 4 keeps them on the record. So a link only the
dependent's version has is looked up by the script (lookup: its id and file), and one it dropped stays declared, as
the records still fill it. No record is written for the script, so whichever mod's record wins, it works. A quest no
master holds (a courier pack's, defined in FalloutNV.esm's id range) is looked up by its editor name.

See: docs/fork/fo4_plugin_layout.md#changed-scripts
"""

import re
from pathlib import Path

from fo4_import.pipeline.export_index import Layered, export_records
from fo4_import.spike.script import prefix
from script_convert.constants import papyrus_script_name, source_name
from script_convert.topic_lookup import FILE, ID, TopicForm, topic_property

#: A property a record fills: (its line, its name).
_FILLED = re.compile(r'^(\w+\s+Property\s+(\w+)\s+Auto\s+Const)\s*$', re.I | re.M)
#: The name of a lookup() property.
_LOOKUP = re.compile(r'^\w+\s+Property\s+(\w+)\s+Hidden\n.*\n\s*Return '
                     r'(?:Game\.GetFormFromFile\(0x|F3NV_Extender\.QuestNamed\()', re.I | re.M)
#: A Quest property a record fills: its name.
_QUEST = re.compile(r'^Quest\s+Property\s+(\w+)\s+Auto\s+Const\s*$', re.I | re.M)


def lookup(kind: str, name: str, oid: 'int | None', file: str) -> str:
    """Property `name`: form `oid` of plugin `file`; `oid` None: quest `file`."""
    found = f'F3NV_Extender.QuestNamed("{file}")' if oid is None else f'Game.GetFormFromFile(0x{oid:06X}, "{file}")'
    return '\n'.join([f'{kind} Property {name} Hidden', f'  {kind} Function Get()', f'    Return {found} as {kind}',
                      '  EndFunction', 'EndProperty'])


def looked_up(text: str) -> set:
    """The lower-case names of `text`'s lookup() properties."""
    return {name.lower() for name in _LOOKUP.findall(text)}


def _filled(text: str) -> dict:
    """{lower-case name: (line, name)} of the properties a record fills."""
    return {name.lower(): (line, name) for line, name in _FILLED.findall(text)}


def differing(mine: str, theirs: str) -> tuple:
    """(names of the filled properties script text `mine` declares and the master's `theirs` does not, the
    declarations of those only `theirs` has); a topic goes by its own name, not its id's and file's."""
    ours, masters = _filled(mine), _filled(theirs)
    new = [name for low, (_, name) in ours.items() if low not in masters and not name.endswith(FILE)]
    kept = [masters[low][0] for low in sorted(masters.keys() - ours.keys())]
    return {name.removesuffix(ID) for name in new}, kept


def linked(text: str, links: dict) -> str:
    """Converted script `text` with `links`: {'held': {property: lookup()'s [object id, file]}, 'kept':
    [declaration]}; a kept one whose name the script uses otherwise is left out."""
    for name, at in links['held'].items():
        text = text.replace(topic_property(name), lookup('Topic', name, *at))
        text = re.sub(rf'^(\w+)[ \t]+Property[ \t]+{name}[ \t]+Auto[ \t]+Const[ \t]*$',
                      lambda m, own=(name, *at): lookup(m[1], *own), text, flags=re.I | re.M)
    words = {word.lower() for word in re.findall(r'\w+', text)}
    kept = [line for line in links['kept'] if line.split()[2].lower() not in words]
    return '\n'.join([text.rstrip('\n'), '', *kept, '']) if kept else text


def relink(scripts_dir: Path, links: dict) -> None:
    """Give the freshly converted scripts in `scripts_dir` their `links` ({script: linked()'s})."""
    for script, found in links.items():
        path = Path(scripts_dir) / f'{script}.psc'
        if path.exists():
            path.write_text(linked(path.read_text(encoding='utf-8'), found), encoding='utf-8')


class ScriptLinks:
    """The master scripts one build's plugin changes (`changed`), and the links those add."""

    def __init__(self, builder, export_dir: Path, scripts_dir):
        """The changed scripts among those in `scripts_dir`: Layered (own, then masters') in a dependent build,
        else none."""
        self.builder, self.compared, self.forms = builder, {}, {}
        self.folders = [Path(f) for f in scripts_dir.folders] if isinstance(scripts_dir, Layered) else []
        names = (papyrus_script_name(rec.get('EditorID', ''), prefix()) for rec in
                 (export_records(export_dir, 'SCPT') if self.folders else ())
                 if not builder.ids.is_own(int(rec['FormID'], 16)))
        self.changed = sorted({name for name in names if (self.folders[0] / f'{name}.psc').exists()})

    def differing(self, script: str) -> tuple:
        """_against_master() of a changed `script`; (set(), []) for another."""
        if script not in self.compared:
            self.compared[script] = self._against_master(script) if script in self.changed else (set(), [])
        return self.compared[script]

    def _against_master(self, script: str) -> tuple:
        """differing() of the plugin's own `script` and its last master's, if any."""
        theirs = next((p for f in reversed(self.folders[1:]) if (p := f / f'{script}.psc').exists()), None)
        mine = (self.folders[0] / f'{script}.psc').read_text(encoding='utf-8')
        return differing(mine, theirs.read_text(encoding='utf-8') if theirs else '')

    def line_adds(self, script: str) -> set:
        """The filled properties only the plugin's own copy of a line's `script` has."""
        own = self.folders and (self.folders[0] / f'{script}.psc').exists()
        return self._against_master(script)[0] if own else set()

    def find(self) -> None:
        """Find each new link's form (`forms`) not found yet: once before the records are made, as a talk's scene or
        an item is made for its asking, then again by write()."""
        for script in self.changed:
            known = self.forms.setdefault(script, {})
            left = self.differing(script)[0] - known.keys()
            found = self.builder.scripts.properties(script, left) if left else {}
            known.update({name: form for name, form in found.items() if form})

    def write(self) -> dict:
        """Write each changed script with its links into the plugin's folder and add it to the compile; {script: its
        links} for relink()."""
        self.find()
        scripts, counts, out = self.builder.scripts, self.builder.counts, {}
        for script in self.changed:
            new, kept = self.differing(script)
            held = {name: [form & 0xFFFFFF, form.file if isinstance(form, TopicForm) else scripts.owner_file(form)]
                    for name, form in sorted(self.forms[script].items())}
            text = (self.folders[0] / f'{script}.psc').read_text(encoding='utf-8')
            named = {name: [None, f'FNV_{source_name(name)}'] for name in _QUEST.findall(text)
                     if name in new and name not in held}
            held.update(named)
            counts['quests changed master scripts look up by name'] += len(named)
            out[script] = {'held': held, 'kept': kept}
            scripts.used += [script] if script not in scripts.used else []
            counts['links changed master scripts look up'] += len(held)
            counts['links changed master scripts add, not found'] += len(new) - len(held)
        counts['master scripts the plugin changes'] = len(self.changed)
        if out:
            relink(self.folders[0], out)
        return out
