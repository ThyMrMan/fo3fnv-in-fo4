"""Topics a converted Fallout 4 script names, looked up when a line is said instead of bound when the script loads.

Fallout 4 holds a quest's topics only while the quest runs, so a topic property of any other quest binds to None
once a save is loaded. The script declares the topic's id and file, and a property that finds the topic by them.
See: docs/fork/fo4_pipeline.md#topic-lookup
"""

#: Name endings of the two filled properties behind topic property X: its id in its file, and that file's name.
ID, FILE = '__Id', '__File'


class TopicForm(int):
    """A topic's FormID filling a topic property, with `file`, the plugin that owns it."""

    def __new__(cls, fid: int, file: str = ''):
        """`fid`, owned by plugin `file`."""
        self = super().__new__(cls, fid)
        self.file = file
        return self


def topic_property(name: str) -> str:
    """Topic property `name`: its id, its file and the lookup scripts read."""
    return '\n'.join([f'Int Property {name}{ID} Auto Const', f'String Property {name}{FILE} Auto Const',
                      f'Topic Property {name} Hidden', '  Topic Function Get()',
                      f'    Return Game.GetFormFromFile({name}{ID}, {name}{FILE}) as Topic',
                      '  EndFunction', 'EndProperty'])


def split_topics(objects: dict) -> tuple:
    """({property: FormID} of `objects` without its TopicForms, the (kind, value) properties that fill those)."""
    values = {}
    for name, form in objects.items():
        if isinstance(form, TopicForm):
            values.update({name + ID: ('int', form & 0xFFFFFF), name + FILE: ('string', form.file)})
    return {name: form for name, form in objects.items() if not isinstance(form, TopicForm)}, values


def named_topics(values: dict) -> dict:
    """{topic property: (id in its file, file)} filled by a script entry's `values` {property: (kind, value)}."""
    out = {}
    for name, (_, value) in values.items():
        topic = name[:-len(ID)]
        if name.endswith(ID) and topic + FILE in values:
            out[topic] = (value, values[topic + FILE][1])
    return out
