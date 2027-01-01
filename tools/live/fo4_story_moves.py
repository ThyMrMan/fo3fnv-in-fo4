"""What a story case does in the world as a player would: name source records, walk to one, use one.

A case names a source record as `{<plugin>:<object id>}` (the plugin the record comes from, e.g.
`{Fallout3.esm:047803}`); the step gets the running game's FormID in its place, looked up by the test DLL
wherever the plugin loads (a light plugin's id through its ledger). `walk` has the engine path the player to a
reference over the navmesh, then turns the player toward it and holds W until it arrives, so triggers fire as they
do for a player; `activate` is the player's own activation.

See: docs/fork/fo4_opening_progression_plan.md#verbs
"""
import itertools
import math
import re
import time
from pathlib import Path

from fo4_import.base.ledger import ID, ONE_TO_ONE, Ledger, ledger_path
from fo4_import.base.source_ids import is_light
from fo4_import.fixture_lights import SITE as LAMP_LIGHT_SITE
from fo4_import.spike.cell import MADE_SITE
from fo4_import.spike.consumables import SITES as CONSUMABLE_SITES
from fo4_import.spike.equipment import SITES
from fo4_import.spike.npcs import ACHR_KEY, NPC_KEY
from fo4_import.spike.scol import PART_SITE
from fo4_import.spike.weapon_mods import MOD_SITE as GUN_MOD_SITE
from tools.live import fo4_test_instance as T
from tools.live import game_input, hidden_launch
from tools.live.game_bridge import Bridge, BridgeError

#: `{<plugin>:<object id>}`: a source record by its plugin and object id (hex); `/<slot>`: the object mod of a gun's slot.
SOURCE_REF = re.compile(r'\{([^{}:]+\.es[mpl]):([0-9A-Fa-f]{1,8})(?:/(\d))?\}', re.I)
#: The load index a DLC's own records have in its source file (its one master, the game, is 00).
DLC_INDEX = 0x01000000
#: Seconds a `walk` may take when the case names none.
WALK_SECONDS = 60
#: How near (units, gap()) counts as arrived when the case names no radius.
ARRIVE_UNITS = 32
#: Height (units) above or below a reference's bounds gap() ignores: steps and ramps, not the floor below.
STOREY = 128
#: Seconds W is held per stride before the heading is set again.
STRIDE_SECONDS = 0.3
#: Primitive types (BGSPrimitive) measured as an ellipse around the center: sphere, ellipsoid.
ROUND = (2, 5)
#: Seconds between position checks while the engine paths the player.
PATH_POLL_SECONDS = 1.0
#: Checks without getting 5 units nearer before the engine's path counts as done.
PATH_STILL = 4
#: Strides without getting 5 units nearer before the walk counts as stuck.
STALL_STRIDES = 8
#: A stuck walk's tries before it fails: strafes and back-out around furniture/people, path again, navmesh snap, path.
UNSTICK = ('a', 'd', 's', 'path', 'stand', 'path')
#: Seconds a stuck walk waits before pathing again (a talk that just closed holds the player while its NPC finishes).
PATH_RETRY_SECONDS = 5.0
#: How near (units, gap()) a stuck walk may end when the target's activate prompt shows there: the player's reach.
REACH_UNITS = 150
#: Seconds each sidestep holds its strafe key.
SIDESTEP_SECONDS = 0.8
#: Seconds after drawing the weapon and between shots (FO3's BB gun took every other click 1.5 s apart).
SHOT_GAP = 3.0
#: `shoot`: the farthest it shoots from (a bottle is about a degree wide at 900), and the shots it allows a hit.
SHOOT_FROM, MOST_SHOTS, CLOSEST_SHOT = 300, 6, 96
#: The hits `dead` allows a target before it must have died.
HITS_TO_DEATH = 8
#: Seconds right mouse is held before firing (aiming) and after clicking (0.533 s charge-up clips).
SIGHTS_SECONDS, SIGHTS_HOLD_AFTER = 0.8, 0.7
#: A number from a console query reply (`GetActorValue: Health >> 15.00`, `GetDead >> 1.00`).
CONSOLE_NUM = re.compile(r'>>\s*(-?\d+(?:\.\d+)?)')
#: `swing`: how near the player swings a melee weapon from (units from the target's bounds).
SWING_FROM = 48
#: Shares of the target's height each attack aims at, in turn: the middle, then higher and lower, inside its bounds.
RISES = (0.5, 0.7, 0.3, 0.85, 0.15)
#: Seconds an attack waits for a message box to go (a one-button box is taken up) before it attacks regardless.
BOX_WAIT_SECONDS = 15
#: The player's eye above its position, as a share of its bounds' height.
EYE = 0.9
#: Shares of a reference's bounds `activate` aims at on each axis, middle first: a desk's middle is air (sight).
SPOTS = (0.5, 0.2, 0.8)
#: Vanilla hudmenu.swf: whether the activate prompt shows (HUDCrosshair keeps its state private) and its name.
HUD_PATHS = ('CenterGroup_mc.RolloverWidget_mc.visible', 'CenterGroup_mc.RolloverWidget_mc.RolloverName_tf.text')
#: hud()'s state over something the player can activate (the prompt shows), and over anything else.
ACTIVATE, NO_PROMPT = 'Activate', 'None'
#: sight()'s reading when every prompt it found names something else than the wanted target: no E goes there.
OTHERS = NO_PROMPT + ', only of others:'
#: Console line moving the player onto the nearest navmesh (ObjectReference.MoveToNearestNavmeshLocation).
STAND = 'player.cf "ObjectReference.MoveToNearestNavmeshLocation"'
#: Sides step_clear() tries, front and back first: (axis of the bounds, which end), and units past that edge.
SIDES, CLEAR_UNITS = ((1, 0), (1, 1), (0, 0), (0, 1)), 64
#: Seconds the HUD is given to follow a new aim before it is read.
HUD_SECONDS = 0.2
#: Seconds activate() waits for FaderMenu (post-load/coc fade-in holding blockPlayerInput) to clear before E.
FADER_WAIT_SECONDS = 15.0
#: The current scale in the console's `GetScale` answer: `( REF * BASE = CURRENT ) ( 0.40 * 1.00 = 0.40 )`.
SCALE = re.compile(r'=\s*([0-9.]+)\s*\)\s*$')


class CaseFailed(Exception):
    """A step that did not hold; the message says which and why."""


def local_id(plugin: Path, ledger: Ledger, oid: int) -> int:
    """`plugin`'s own object id for source record `oid`: a placed actor's, an NPC's, converted gear's or a chem's or
    ammo's (SITES) from the ledger (its id is made, not kept; keyed by the whole source id, so a DLC's starts 01,
    tried too for a case that leaves it off), a static collection's first part, the light added to a lamp, a light
    plugin's, else itself.
    See: docs/fork/fo4_story_tests.md#dlc-made-ids
    """
    sites, low = [*SITES.values(), *CONSUMABLE_SITES.values()], oid & 0xFFFFFF
    made = [fid for whole in (oid, DLC_INDEX | low) for fid in
            (ledger.get(ID, MADE_SITE, ACHR_KEY.format(f'{whole:08X}')),
             ledger.get(ID, MADE_SITE, NPC_KEY.format(whole)), ledger.get(ID, PART_SITE, (f'{whole:08X}', 0)),
             ledger.get(ID, LAMP_LIGHT_SITE, f'{whole:08X}'),
             *(ledger.get(ID, s, whole) for s in sites))]
    found = next((fid for fid in made if fid is not None), None)
    if found is not None:
        return found
    if not plugin.is_file() or not is_light(plugin):
        return low
    kept = ledger.get(ID, ONE_TO_ONE, f'{low:06X}')
    if kept is None:
        raise CaseFailed(f'{plugin.name} is light and its ledger has no id for {low:06X}')
    return kept


def gun_mod_id(plugin: Path, ledger: Ledger, gun: int, slot: int) -> int:
    """`plugin`'s own object id for the object mod made of FNV weapon `gun`'s mod slot `slot` (0 to 2)."""
    found = ledger.get(ID, GUN_MOD_SITE, f'{gun:08X} {slot}')
    if found is None:
        raise CaseFailed(f'{plugin.name} has no mod for slot {slot} of gun {gun:08X}')
    return found


class Refs:
    """Source records in step text (`{Plugin.esm:id}`) as the running game's FormIDs, each looked up once."""

    def __init__(self, bridge: Bridge, data: Path):
        """Looks up through `bridge`; the plugins' ledgers from `data`, each read once."""
        self.bridge, self.data, self.known, self.ledgers = bridge, Path(data), {}, {}

    def ledger(self, plugin: Path) -> Ledger:
        """`plugin`'s build ledger (empty when it has none), read once."""
        if plugin not in self.ledgers:
            self.ledgers[plugin] = Ledger(ledger_path(plugin) if plugin.is_file() else None)
        return self.ledgers[plugin]

    def fill(self, text: str) -> str:
        """`text` with each source record replaced by its FormID (hex)."""
        return SOURCE_REF.sub(lambda m: self.runtime(m.group(1), int(m.group(2), 16), m.group(3)), text)

    def runtime(self, plugin: str, oid: int, slot: 'str | None' = None) -> str:
        """The running game's FormID of `plugin`'s source record `oid`, or of the object mod of that gun's `slot`."""
        key = (plugin.lower(), oid, slot)
        if key not in self.known:
            try:
                path = self.data / plugin
                own = (local_id(path, self.ledger(path), oid) if slot is None else
                       gun_mod_id(path, self.ledger(path), oid, int(slot)))
                found = self.bridge.request('form', text=f'{plugin} {own:X}')
            except BridgeError as err:
                raise CaseFailed(str(err)) from err
            self.known[key] = found['form']
        return self.known[key]


def where(bridge: Bridge, ref: str = '') -> dict:
    """Reference `ref`'s (the player's when '') position, heading, 3D and cell, from the test DLL."""
    try:
        return bridge.request('where', text=ref)
    except BridgeError as err:
        raise CaseFailed(str(err)) from err


def fader_clear(bridge: Bridge) -> None:
    """Waits up to FADER_WAIT_SECONDS while FaderMenu holds blockPlayerInput (post-load/coc fade-in)."""
    if not hasattr(bridge, 'status'):
        return
    end = time.time() + FADER_WAIT_SECONDS
    while 'FaderMenu' in bridge.status().get('menus', ()) and time.time() < end:
        time.sleep(HUD_SECONDS)


def activate(bridge: Bridge, rest: str, front, hold=lambda: False) -> str:
    """`<ref> [name]`: the player looks at it until the HUD shows the activate prompt, with its `name` when given
    (sight; with none, from the nearest navmesh: stand, then beside it: step_clear), and presses E in the game window.
    No E when only OTHERS show, or once `hold()` holds after the aim (a menu E would answer). The hud() read.
    See: docs/fork/fo4_story_tests.md#greeted-while-aiming
    See: docs/fork/fo4_story_tests.md#named-prompt
    """
    target, _, name = rest.strip().partition(' ')
    seen = sight(bridge, target, name)
    if seen.startswith(NO_PROMPT):
        seen = stand(bridge, target, seen, name)
    if seen.startswith(NO_PROMPT):
        seen = step_clear(bridge, target, seen, name)
    if seen.startswith(OTHERS):
        print('    no E at %s (%s): crosshair %s' % (target, name, seen), flush=True)
        return seen
    if hold():
        print('    no E at %s: a menu opened while aiming' % target, flush=True)
        return seen
    fader_clear(bridge)
    front()
    hidden_launch.tap_key(hidden_launch.SCANCODES['e'], tick=getattr(bridge, 'status', None))
    print('    E at %s (crosshair: %s) %s' % (target, seen, time.strftime('%H:%M:%S')), flush=True)
    return seen


def hud(bridge: Bridge) -> 'tuple[bool, str]':
    """(read, text): ACTIVATE while the activate prompt shows, and its name (HUD_PATHS), else why it can't be read."""
    try:
        shown, name = (bridge.request('invoke', text='HUDMenu ' + path).get('result') for path in HUD_PATHS)
    except BridgeError as err:
        return False, 'HUD unreadable: %s' % err
    return True, '%s %r' % (ACTIVATE if shown is True else NO_PROMPT, name)


def names(name: str, seen: str) -> bool:
    """Whether the prompt `seen` holds `name` (any when ''), not a thing of theirs.
    See: docs/fork/fo4_story_tests.md#named-prompt
    """
    name, seen = name.lower(), seen.lower()
    return name in seen and not (name and name + "'s " in seen)


def sight(bridge: Bridge, target: str, name: str = '') -> str:
    """Aims at any 3D bone `aim` points first (a sleeper's head/torso), then points inside `target`'s bounds (SPOTS
    each axis, the middle first) until the HUD shows the activate prompt holding `name` (any when ''); the last
    hud() reading, or OTHERS and the last other's prompt. Unreadable HUD keeps the first aim; no prompt aims middle.
    See: docs/fork/fo4_story_tests.md#stand-on-navmesh
    See: docs/fork/fo4_story_tests.md#named-prompt
    """
    me, there = where(bridge), where(bridge, target)
    seen = others = ''
    spots = [{'x': p[0], 'y': p[1], 'z': p[2]} for p in there.get('aim', ())] + [
        inside(there, s) for s in sorted(itertools.product(SPOTS, repeat=3), key=lambda s: sum(abs(v - 0.5) for v in s))]
    for point in spots:
        look(bridge, me, point)
        time.sleep(HUD_SECONDS)
        read, seen = hud(bridge)
        shown = seen.startswith(ACTIVATE)
        if not read or shown and names(name, seen):
            return seen
        others = '%s %s' % (OTHERS, seen) if shown else others
    look(bridge, me, spots[0])
    return others or seen


def stand(bridge: Bridge, target: str, seen: str, name: str = '') -> str:
    """With no prompt from where the case put the player (moveto onto or behind a wall intercom), the player moves to
    the nearest navmesh (STAND), where a player stands, and looks again for `name` (sight) if that moved them.
    See: docs/fork/fo4_story_tests.md#stand-on-navmesh
    """
    before = where(bridge)
    T.send(bridge, STAND)
    time.sleep(HUD_SECONDS)
    after = where(bridge)
    moved = math.dist(*((p['x'], p['y'], p.get('z', 0.0)) for p in (before, after)))
    if moved < 1:
        return seen
    print('    no prompt: stood on the navmesh %.0f units away, at (%.0f, %.0f, %.0f)' % (
        moved, after['x'], after['y'], after.get('z', 0.0)), flush=True)
    return sight(bridge, target, name)


def step_clear(bridge: Bridge, target: str, seen: str, name: str = '') -> str:
    """With no prompt and the player inside `target`'s bounds (moveto puts one on a door's own spot, the camera in
    it), the player is put CLEAR_UNITS past each of its SIDES in turn, on the navmesh there, until sight() finds the
    prompt; the last hud() reading.
    See: docs/fork/fo4_story_tests.md#step-clear
    """
    there = where(bridge, target)
    if 'min' not in there or gap(where(bridge), there) > 0:
        return seen
    for axis, end in SIDES:
        share, size = [0.5, 0.5, 0.0], max(there['max'][axis] - there['min'][axis], 1.0)
        share[axis] = end + (1 if end else -1) * CLEAR_UNITS / size
        spot = inside(there, tuple(share))
        for line in ['player.setpos %s %.1f' % (letter, spot[letter]) for letter in 'xyz'] + [STAND]:
            T.send(bridge, line)
        time.sleep(HUD_SECONDS)
        seen = sight(bridge, target, name)
        print('    no prompt from inside: stood beside it at (%.0f, %.0f, %.0f): %s' % (
            spot['x'], spot['y'], spot['z'], seen), flush=True)
        if seen.startswith(ACTIVATE):
            break
    return seen


def gap(me: dict, there: dict) -> float:
    """Distance from `me` to reference `there`'s bounds, turned by its heading (0 inside): level to a box, or a
    round primitive's ellipse (ROUND), a reference without bounds a point; height beyond STOREY counts too."""
    turn = math.radians(there['angle'])
    dx, dy = me['x'] - there['x'], me['y'] - there['y']
    local = (dx * math.cos(turn) - dy * math.sin(turn), dx * math.sin(turn) + dy * math.cos(turn))
    low, high = there.get('min', (0, 0, 0)), there.get('max', (0, 0, 0))
    dz = me.get('z', 0.0) - there.get('z', 0.0)
    rise = max(max(low[2] - dz, 0, dz - high[2]) - STOREY, 0) if len(low) > 2 else 0
    if there.get('primitive') in ROUND and min(high[:2]) > 0:
        return math.hypot(max(math.hypot(local[0] / high[0], local[1] / high[1]) - 1, 0) * min(high[:2]), rise)
    return math.hypot(*(max(low[i] - local[i], 0, local[i] - high[i]) for i in (0, 1)), rise)


def path(bridge: Bridge, target: str, near: float, deadline: float) -> None:
    """The engine walks the player, AI-driven, toward `target` (PathToReference: the navmesh, doors on the way)
    until within `near` of it or still for PATH_STILL polls (a detour round to stairs leads away first); then the
    player has control again."""
    lines = ['cgf "Game.SetPlayerAIDriven" 1', f'player.cf "Actor.PathToReference" {target} 1.0']
    me = where(bridge)
    begun = best = gap(me, where(bridge, target))
    still, track = 0, [me]
    try:
        print('    path: %s' % ' | '.join(repr(T.send(bridge, line).strip()) for line in lines), flush=True)
        while time.time() < deadline and still < PATH_STILL and best > near:
            time.sleep(PATH_POLL_SECONDS)
            last, me = me, where(bridge)
            best = min(best, gap(me, where(bridge, target)))
            moved = math.dist(*((p['x'], p['y'], p.get('z', 0.0)) for p in (last, me)))
            still, track = 0 if moved > 5 else still + 1, track + [me]
    finally:
        T.send(bridge, 'cgf "Game.SetPlayerAIDriven" 0')
        steps = ' '.join('(%.0f, %.0f, %.0f)' % (p['x'], p['y'], p.get('z', 0.0)) for p in track[::5] + track[-1:])
        print('    path: %.0f units from %s, then %.0f; by %s' % (begun, target, best, steps), flush=True)


def face(bridge: Bridge, me: dict, there: dict, who: str = 'player') -> None:
    """Turns `who`, standing at `me`, toward `there` (FO4 heading: 0 north, clockwise)."""
    heading = math.degrees(math.atan2(there['x'] - me['x'], there['y'] - me['y'])) % 360
    T.send(bridge, '%s.setangle z %.1f' % (who, heading))


def turn(bridge: Bridge, rest: str) -> None:
    """`<ref> <ref|player>`: turns the first toward the second, so a detection check asks about sight.
    See: docs/fork/fo4_story_tests.md#turn
    """
    who, target = rest.split()
    me, there = where(bridge, who), where(bridge, '' if target.lower() == 'player' else target)
    face(bridge, me, there, who)
    print('    %s turned to %s, %.0f units away' % (
        who, target, math.hypot(there['x'] - me['x'], there['y'] - me['y'])), flush=True)


def step_out(bridge: Bridge, target: str) -> None:
    """A player standing in trigger `target` backs out of it (S, facing it) until ARRIVE_UNITS clear, so walking in
    fires OnTriggerEnter as it does for a player coming in; a player outside it stays put."""
    me, there = where(bridge), where(bridge, target)
    strides = STALL_STRIDES if gap(me, there) == 0 else 0
    while strides and gap(me, there) <= ARRIVE_UNITS:
        face(bridge, me, there)
        hidden_launch.tap_key(hidden_launch.SCANCODES['s'], STRIDE_SECONDS)
        me, there, strides = where(bridge), where(bridge, target), strides - 1


def walk(bridge: Bridge, rest: str, front, boxes=lambda: False) -> None:
    """`[seconds] <ref> [radius]`: the engine paths the player to the ref (path), then it faces the ref and holds
    W, stride by stride, until within radius of its bounds (default: inside a trigger's primitive, or at its edge
    held by whoever stands in it, else ARRIVE_UNITS); stuck, it tries UNSTICK, ends if in_reach, else fails. A
    message box waits a stride; a dialogue menu (a greet came first) ends it.
    See: docs/fork/fo4_story_tests.md#walk-ends-in-dialogue
    See: docs/fork/fo4_story_tests.md#walk-ends-in-reach
    """
    words = rest.split()
    seconds = float(words.pop(0)) if len(words[0]) < 8 and words[0].replace('.', '', 1).isdigit() else WALK_SECONDS
    target, radius = words[0], float(words[1]) if len(words) > 1 else None
    deadline, best, stalled, tries = time.time() + seconds, math.inf, 0, list(UNSTICK)
    near = radius if radius is not None else 0 if where(bridge, target).get('primitive') else ARRIVE_UNITS
    front()
    if near == 0:
        step_out(bridge, target)
    path(bridge, target, near, deadline)
    while True:
        me, there = where(bridge), where(bridge, target)
        distance = gap(me, there)
        if distance <= near or 'DialogueMenu' in bridge.status()['menus']:
            return
        if time.time() >= deadline:
            raise CaseFailed('still %.0f units from %s after %g s' % (distance, target, seconds))
        if boxes():
            time.sleep(STRIDE_SECONDS)
            continue
        best, stalled = (distance, 0) if distance < best - 5 else (best, stalled + 1)
        if stalled >= STALL_STRIDES and there.get('primitive') and distance <= ARRIVE_UNITS:
            return
        if stalled >= STALL_STRIDES and unstick(bridge, target, (near, deadline), (me, there), tries):
            best, stalled = math.inf, 0
            continue
        if stalled >= STALL_STRIDES and in_reach(bridge, target, distance):
            return
        if stalled >= STALL_STRIDES:
            raise CaseFailed('stuck %.0f units from %s (bounds %s to %s) at %.0f, %.0f' % (
                distance, target, there.get('min'), there.get('max'), me['x'], me['y']))
        face(bridge, me, there)
        hidden_launch.tap_key(hidden_launch.SCANCODES['w'], STRIDE_SECONDS)


def in_reach(bridge: Bridge, target: str, distance: float) -> bool:
    """Whether the player, `distance` from `target` and stuck, is within REACH_UNITS and aiming inside its bounds
    shows an activate prompt (sight): a seated NPC behind a table can be talked to from there.
    See: docs/fork/fo4_story_tests.md#walk-ends-in-reach
    """
    if distance > REACH_UNITS:
        return False
    seen = sight(bridge, target)
    if not seen.startswith(ACTIVATE):
        return False
    print('    walk: stuck %.0f units from %s, within reach (crosshair: %s)' % (distance, target, seen), flush=True)
    return True


def unstick(bridge: Bridge, target: str, goal: tuple, spot: tuple, tries: list) -> bool:
    """The next of a stuck walk's `tries` (UNSTICK): a sidestep or back-out from `spot` (me, there) while facing the
    target, snapping onto the nearest navmesh (STAND), or the engine's path to `goal` (near, deadline) again; False
    when none is left."""
    if not tries:
        return False
    way = tries.pop(0)
    if way == 'path':
        time.sleep(PATH_RETRY_SECONDS)
        path(bridge, target, *goal)
        return True
    if way == 'stand':
        T.send(bridge, STAND)
        time.sleep(HUD_SECONDS)
        return True
    face(bridge, *spot)
    hidden_launch.tap_key(hidden_launch.SCANCODES[way], SIDESTEP_SECONDS)
    return True


def inside(there: dict, share: tuple = (0.5, 0.5, 0.5)) -> dict:
    """The point `share` (x, y, z, each 0 to 1) of the way across reference `there`'s bounds, in the world: turned by
    its heading, as gap() turns the other way (default the middle); its position when it has no bounds."""
    low, high = there.get('min', (0, 0, 0)), there.get('max', (0, 0, 0))
    at = [low[i] + (high[i] - low[i]) * share[i] for i in range(3)]
    turn = math.radians(there['angle'])
    return {'x': there['x'] + at[0] * math.cos(turn) + at[1] * math.sin(turn),
            'y': there['y'] - at[0] * math.sin(turn) + at[1] * math.cos(turn), 'z': there['z'] + at[2]}


def scale(bridge: Bridge) -> float:
    """The player's current scale (SCALE); 1 when the console gives none."""
    found = SCALE.search(T.send(bridge, 'player.getscale'))
    return float(found.group(1)) if found else 1.0


def look(bridge: Bridge, me: dict, there: dict) -> 'tuple[float, float]':
    """Turns the player `me` (heading, then pitch: FO4's angle x, down positive) from its eye (its bounds' height at
    its scale: a baby's is low) toward point `there`; (eye height, pitch set)."""
    eye = me['z'] + EYE * me.get('max', (0, 0, 0))[2] * scale(bridge)
    level = math.hypot(there['x'] - me['x'], there['y'] - me['y'])
    face(bridge, me, there)
    pitch = -math.degrees(math.atan2(there['z'] - eye, level))
    T.send(bridge, 'player.setangle x %.1f' % pitch)
    return eye, pitch


def aim(bridge: Bridge, target: str, spot: tuple = (0.5, 0.5, 0.5)) -> str:
    """Looks at `spot` of `target`'s bounds (its share of them on each axis); what it aimed from and at."""
    me, there = where(bridge), inside(where(bridge, target), spot)
    eye, pitch = look(bridge, me, there)
    return 'eye (%.0f, %.0f, %.0f) to (%.0f, %.0f, %.0f), pitch %.1f' % (
        me['x'], me['y'], eye, there['x'], there['y'], there['z'], pitch)


def approach(bridge: Bridge, target: str, near: float, front, boxes=lambda: False) -> bool:
    """Walks within `near` of `target`; False (noted) when the way is blocked, so the shot goes from here."""
    try:
        walk(bridge, '%s %d' % (target, near), front, boxes)
    except CaseFailed as err:
        print('    shooting from here: %s' % err, flush=True)
        return False
    return True


def sighted_shot() -> None:
    """One shot down the sights, as a player aims: right mouse held SIGHTS_SECONDS, then a left click, held
    SIGHTS_HOLD_AFTER for charge-up clips (weaponFire at 0.533 s), then let go.
    See: docs/fork/fo4_found_differences.md#d84
    """
    game_input.mouse_button('right', True)
    try:
        time.sleep(SIGHTS_SECONDS)
        game_input.send_mouse('left', hold_ms=100)
        time.sleep(SIGHTS_HOLD_AFTER)
    finally:
        game_input.mouse_button('right', False)


def hold(front, name: str, down: bool, held: set) -> None:
    """`down <name>` and `up <name>`: a key, `mouse_left` or `mouse_right` pressed and kept, or let go; `held` keeps
    what is down.
    See: docs/fork/fo4_story_tests.md#cases
    """
    name = name.strip().lower()
    button = name.removeprefix('mouse_')
    if button == name and name not in hidden_launch.SCANCODES or button != name and button not in game_input.MOUSE_BUTTONS:
        raise CaseFailed('no key or mouse button %r' % name)
    if down:
        front()
    if button == name:
        hidden_launch.key(hidden_launch.SCANCODES[name], down)
    else:
        game_input.mouse_button(button, down)
    (held.add if down else held.discard)(name)


def swung() -> None:
    """A plain attack click (right mouse blocks; attacking blocked bashes)."""
    game_input.send_mouse('left', hold_ms=100)


def shoot(bridge: Bridge, rest: str, front, hits_on, boxes=lambda: False) -> None:
    """`[hits|dead] <ref> [weapon] [from <units>] [at <x>,<y>,<z>]`: down the sights.
    See: docs/fork/fo4_story_tests.md#goodsprings
    """
    attack(bridge, rest, (front, hits_on, boxes), (SHOOT_FROM, CLOSEST_SHOT, sighted_shot))


def swing(bridge: Bridge, rest: str, front, hits_on, boxes=lambda: False) -> None:
    """`[hits|dead] <ref> [weapon]`: attack, swung, from SWING_FROM.
    See: docs/fork/fo4_story_tests.md#cases
    """
    attack(bridge, rest, (front, hits_on, boxes), (SWING_FROM, SWING_FROM, swung))


def boxes_gone(boxes) -> None:
    """Waits while `boxes()` sees a message box, BOX_WAIT_SECONDS at most."""
    end = time.time() + BOX_WAIT_SECONDS
    while boxes() and time.time() < end:
        time.sleep(STRIDE_SECONDS)


def ready_weapon(bridge: Bridge, front, boxes, settle: bool) -> str:
    """Before an attack: no message box takes the click, the game is in front, the weapon is out (waits SHOT_GAP when
    `settle`: just drawn or walked); the console's IsWeaponOut answer."""
    boxes_gone(boxes)
    front()
    T.send(bridge, 'player.cf "Actor.DrawWeapon"')
    if settle:
        time.sleep(SHOT_GAP)
    return T.send(bridge, 'player.IsWeaponOut').strip()


def stand_off(words: list) -> tuple:
    """(`words` without a trailing `from <units>` and `at <x>,<y>,<z>`, those units or None, those shares or
    None)."""
    said = {'from': None, 'at': None}
    while len(words) > 2 and words[-2] in said:
        said[words[-2]] = tuple(float(v) for v in words[-1].split(','))
        words = words[:-2]
    return words, said['from'] and said['from'][0], said['at']


def _console_num(bridge: Bridge, command: str) -> 'float | None':
    """The number printed by console `command`, or None."""
    found = CONSOLE_NUM.search(T.send(bridge, command))
    return float(found.group(1)) if found else None


def _target_state(bridge: Bridge, target: str) -> tuple:
    """(Health, is_dead) of `target` from console."""
    dead = _console_num(bridge, '%s.GetDead' % target)
    return _console_num(bridge, '%s.GetAV Health' % target), bool(dead and dead >= 1.0)


def _wanted(words: list) -> tuple:
    """(`words` without a leading count or `dead`, the hits, whether until death)."""
    if words[0] == 'dead':
        return words[1:], HITS_TO_DEATH, True
    return (words[1:], int(words[0]), False) if len(words[0]) < 8 and words[0].isdigit() else (words, 1, False)


def attack(bridge: Bridge, rest: str, hooks: tuple, how: tuple) -> None:
    """`[hits|dead] <ref> [weapon] [from <units>] [at <x>,<y>,<z>]`, `hooks` = (front, hits_on, boxes), `how` = (first
    reach, closest reach, one attack): the player walks within reach of the ref (or, blocked, stays), then readies, aims
    and attacks SHOT_GAP s apart until `hits` connect (traced OnHit lines, or target Health drops and death) or, for
    `dead`, the target dies, stepping nearer after misses; fails after MOST_SHOTS per hit."""
    (front, hits_on, boxes), (near, closest, strike) = hooks, how
    words, held, spot = stand_off(rest.split())
    near, closest = (held, held) if held else (near, closest)
    words, hits, to_death = _wanted(words)
    target, start, free, landed = words[0], hits_on(words[0]), True, 0
    prev_hp, prev_dead = _target_state(bridge, target)
    for shot in range(hits * MOST_SHOTS):
        if prev_dead if to_death else max(hits_on(target) - start, landed) >= hits:
            return
        walked = free and gap(where(bridge), where(bridge, target)) > near
        if walked:
            free = approach(bridge, target, near, front, boxes)
        drawn = ready_weapon(bridge, front, boxes, walked or not shot)
        near = max(near * 2 // 3, closest)
        aimed = aim(bridge, target, spot or (0.5, 0.5, RISES[shot % len(RISES)]))
        print('    attack %d (%s): %s' % (shot + 1, drawn, aimed), flush=True)
        strike()
        time.sleep(SHOT_GAP)
        hp, dead = _target_state(bridge, target)
        if (dead and not prev_dead) or (hp is not None and prev_hp is not None and hp < prev_hp - 0.5):
            landed += 1
        prev_hp, prev_dead = hp, dead
    got = max(hits_on(target) - start, landed)
    if not prev_dead if to_death else got < hits:
        raise CaseFailed('%d of %d hits on %s in %d attacks' % (got, hits, target, hits * MOST_SHOTS))
