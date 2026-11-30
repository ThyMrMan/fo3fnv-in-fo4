"""Where the game's animation graph leaves the left-hand IK off: the clips only its IK-off states play, those it plays
relaxed (off for a gun under a relaxed-off wrapper graph), and the events in a clip itself.

See: docs/fork/fo4_gun_hold_viewer.md#ik-off
"""

from fo4_import.havok import packfile

#: The weapon graph under Meshes, and the two wrapper graphs (file names, lower case) that turn its IK off.
GRAPH = 'meshes\\actors\\character\\behaviors\\weaponbehavior.hkx'
RELAXED_WRAPPER, ALWAYS_WRAPPER = 'nohandikrelaxedweaponwrappingbehavior.hkx', 'nohandikweaponwrappingbehavior.hkx'
#: The state machine that moves the body (the camera's and the gun's play some of the same clips).
BODY = 'WeaponRootSM'
#: The variable the graph's IK switch is bound to, and the event on entering a state that plays relaxed.
IK_ON, RELAXED_EVENT = 'LeftHandIKOn', 'RelaxedStateEnter'
#: What an IK-off BSAssignVariablesModifier sets to zero.
FRACTION = 'fLeftHandIKTransformOnFraction'
#: Where a clip plays in the graph: IK on, relaxed, IK off.
ON, RELAXED, OFF = 'on', 'relaxed', 'off'
#: A clip's own events, lower case: whether the IK is on after each.
EVENTS = {'lefthandikactivate': True, 'enablelefthandik': True, 'lefthandikdeactivate': False}
#: Object fields that refer to other states without playing them.
LINKS = ('transitions', 'wildcardTransitions', 'triggers', 'variableBindingSet')


# ---------------------------------------------------------------------------
# The graph
# ---------------------------------------------------------------------------

def refs(value):
    """Every object reference in `value`, a packfile field."""
    if isinstance(value, str) and value.startswith('#'):
        yield value
    elif isinstance(value, dict):
        for each in value.values():
            yield from refs(each)
    elif isinstance(value, (list, tuple)):
        for each in value:
            yield from refs(each)


class Graph:
    """A behavior graph's objects, and where each clip of it plays."""

    def __init__(self, raw: bytes):
        """Read a graph file."""
        self.objects = {o['#']: o for o in packfile.read(raw).objects}
        data = next(o['fields'] for o in self.objects.values() if o['class'] == 'hkbBehaviorGraphStringData')
        self.events, self.variables = data['eventNames'], data['variableNames']

    def bound(self, ref: str) -> dict:
        """{member: variable name} of object `ref`'s variable bindings."""
        owner = self.objects[ref]['fields'].get('variableBindingSet')
        each = self.objects[owner]['fields']['bindings'] if owner else []
        return {b['memberPath']: self.variables[b['variableIndex']] for b in each if b['bindingType'] == 0}

    def switches_off(self, ref) -> bool:
        """Whether modifier `ref` turns the IK off while it runs, one only an event starts left out."""
        if ref not in self.objects:
            return False
        kind, fields = self.objects[ref]['class'], self.objects[ref]['fields']
        if kind == 'hkbEventDrivenModifier' and not fields['activeByDefault']:
            return False
        bound = self.bound(ref)
        if kind == 'BSIsActiveModifier':
            return any(v == IK_ON and fields['bInvertActive' + m[len('bIsActive'):]] for m, v in bound.items())
        if kind == 'BSAssignVariablesModifier':
            return any(v == FRACTION and not fields[m.replace('Variable', 'Value')] for m, v in bound.items())
        return any(self.switches_off(r) for k, v in fields.items() if k not in LINKS for r in refs(v))

    def relaxes(self, fields: dict) -> bool:
        """Whether entering a state with `fields` sends RELAXED_EVENT."""
        sent = self.objects.get(fields.get('enterNotifyEvents'))
        return sent is not None and any(self.events[e['id']] == RELAXED_EVENT for e in sent['fields']['events'])

    def places(self) -> dict:
        """{clip name, lower case: {ON, RELAXED, OFF} it plays in}."""
        out, seen = {}, set()
        todo = [(ref, ON) for ref, o in self.objects.items() if o['fields'].get('name') == BODY]
        while todo:
            ref, place = todo.pop()
            if (ref, place) in seen or ref not in self.objects:
                continue
            seen.add((ref, place))
            kind, fields = self.objects[ref]['class'], self.objects[ref]['fields']
            if kind == 'hkbClipGenerator':
                name = fields['animationName'].replace('/', '\\').split('\\')[-1]
                out.setdefault(name[:-len('.hkx')].lower(), set()).add(place)
            elif kind == 'hkbStateMachineStateInfo' and place == ON and self.relaxes(fields):
                place = RELAXED
            elif kind == 'hkbModifierGenerator' and self.switches_off(fields['modifier']):
                place = OFF
            todo += [(r, place) for k, v in fields.items() if k not in LINKS for r in refs(v)]
        return out


# ---------------------------------------------------------------------------
# Clips
# ---------------------------------------------------------------------------

def after_events(anim, time: float, on: bool) -> bool:
    """Whether the IK is on at `time` of `anim`, `on` at its start, by the clip's own events."""
    for note in sorted(anim.annotations, key=lambda a: a.time):
        if note.time <= time + 1e-4:
            on = EVENTS.get(note.text.lower(), on)
    return on


def starts_on(places: set, graph: str, relaxes: bool = True) -> bool:
    """Whether the IK is on as a clip that plays in `places` starts, in a gun's `graph` (its subgraph entry's): its
    relaxed place counts before its others, unless not `relaxes`."""
    wrapper = graph.replace('/', '\\').rsplit('\\', 1)[-1].lower()
    if wrapper == ALWAYS_WRAPPER:
        return False
    if wrapper == RELAXED_WRAPPER and relaxes and RELAXED in places:
        return False
    return places != {OFF}
