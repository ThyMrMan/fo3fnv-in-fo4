"""The story cases' world steps without a game: source records filled in, walking, activating."""
import math
from types import SimpleNamespace

import pytest

from fo4_import.base.ledger import ID, Ledger, ledger_path
from fo4_import.spike.cell import MADE_SITE
from fo4_import.spike.npcs import ACHR_KEY, NPC_KEY
from tools.live import fo4_story_cases as C
from tools.live import fo4_story_moves as M
from tools.live import hidden_launch
from tools.live.game_bridge import BridgeError


class World:
    """A bridge for a flat room: the player at `me`, refs at fixed spots; holding W moves the player one stride
    the way it faces, unless a wall at y = `wall` stops it."""

    def __init__(self, refs: dict, wall: float = math.inf):
        """`refs`: {FormID hex: (x, y)}; the player starts at 0, 0 facing north."""
        self.me, self.angle, self.refs, self.wall, self.lines, self.track = [0.0, 0.0], 0.0, refs, wall, [], []
        self.crosshair, self.menus, self.prompt = lambda: True, lambda: [], lambda: 'Desk'

    def status(self) -> dict:
        """The open menus, as `menus` gives them now."""
        return {'menus': self.menus()}

    def request(self, cmd: str, text: str = '', command: str = '') -> dict:
        """`form`, `where`, `invoke` (the HUD: whether `crosshair` shows the prompt, its name `prompt`) and `console`
        as the test DLL answers them."""
        if cmd == 'invoke':
            return {'result': self.crosshair() if text.endswith('visible') else self.prompt()}
        if cmd == 'form':
            plugin, oid = text.split()
            return {'form': '%02X%06X' % (0x0B, int(oid, 16)), 'type': 'REFR'}
        if cmd == 'where':
            x, y = self.me if not text else self.refs[text]
            return {'x': x, 'y': y, 'z': 0.0, 'angle': self.angle, 'loaded': True, 'cell': '00000001'}
        self.lines.append(command)
        if command.startswith('player.setangle z'):
            self.angle = float(command.split()[-1])
        return {'output': ''}

    def stride(self, scan: int, seconds: float) -> None:
        """W moves 20 units the way the player faces, S back; up to the wall."""
        rad, step = math.radians(self.angle), -20 if scan == hidden_launch.SCANCODES['s'] else 20
        self.me = [self.me[0] + step * math.sin(rad), min(self.me[1] + step * math.cos(rad), self.wall)]
        self.track.append(tuple(self.me))


@pytest.fixture
def no_console(monkeypatch):
    """T.send answers from the fake console; the path polls without waiting."""
    monkeypatch.setattr(M.T, 'send', lambda bridge, line: bridge.request('console', command=line)['output'])
    monkeypatch.setattr(M, 'PATH_POLL_SECONDS', 0)
    monkeypatch.setattr(M, 'PATH_RETRY_SECONDS', 0)
    monkeypatch.setattr(M, 'HUD_SECONDS', 0)


def test_source_records_become_the_running_games_formids(tmp_path):
    """`{Plugin.esm:id}` is looked up once per record through the bridge's `form`."""
    asked = []

    class Bridge:
        """Answers `form` and counts the asks."""

        def request(self, cmd, text=''):
            """The plugin at index 0x0B."""
            asked.append(text)
            return {'form': '0B' + text.split()[1].zfill(6)}

    refs = M.Refs(Bridge(), tmp_path)
    assert refs.fill('walk {Fallout3.esm:02EA54} 64; {Fallout3.esm:2ea54}') == 'walk 0B02EA54 64; 0B02EA54'
    assert asked == ['Fallout3.esm 2EA54']


def test_converted_gear_is_found_at_its_types_ledger_site(tmp_path):
    """ArmorVault101Security (01CBDD) is built under a made id kept at FNV ARMO, Ammo10mm (004241) at FNV AMMO; a
    kept record stays itself."""
    (tmp_path / 'Fallout3.esm').write_bytes(b'TES4' + bytes(20))
    ledger = Ledger(None)
    ledger.put(ID, 'FNV ARMO', 0x1CBDD, 0xE4608B)
    ledger.put(ID, 'FNV AMMO', 0x4241, 0xA51C02)
    assert M.local_id(tmp_path / 'Fallout3.esm', ledger, 0x1CBDD) == 0xE4608B
    assert M.local_id(tmp_path / 'Fallout3.esm', ledger, 0x4241) == 0xA51C02
    assert M.local_id(tmp_path / 'Fallout3.esm', ledger, 0x47803) == 0x47803


def test_a_placed_actor_is_found_through_the_build_ledger(tmp_path):
    """An actor reference's FormID is made, so the ledger's id is asked for, not the source's."""
    (tmp_path / 'Fallout3.esm').write_bytes(b'TES4' + bytes(20))
    ledger = Ledger(ledger_path(tmp_path / 'Fallout3.esm'))
    ledger.put(ID, MADE_SITE, ACHR_KEY.format('000309A8'), 0x2BF4F0)
    ledger.save()

    class Bridge:
        """Echoes the asked id at index 0x0B."""

        def request(self, cmd, text=''):
            """The plugin at index 0x0B."""
            return {'form': '0B' + text.split()[1].zfill(6)}

    assert M.Refs(Bridge(), tmp_path).fill('{Fallout3.esm:0309A8} {Fallout3.esm:02EA54}') == '0B2BF4F0 0B02EA54'


def test_an_npcs_base_record_is_found_through_the_ledger(tmp_path):
    """An NPC's own record has a made id too: GSTrudy (104C6C), which `setessential` takes."""
    (tmp_path / 'FalloutNV.esm').write_bytes(b'TES4' + bytes(20))
    ledger = Ledger(None)
    ledger.put(ID, MADE_SITE, NPC_KEY.format(0x104C6C), 0x7A1234)
    assert M.local_id(tmp_path / 'FalloutNV.esm', ledger, 0x104C6C) == 0x7A1234


def test_a_dlcs_made_ids_are_kept_under_its_own_index(tmp_path):
    """Point Lookout's Desmond (010035B3) is found by his whole id or without its 01; a kept record stays itself."""
    ledger = Ledger(None)
    ledger.put(ID, MADE_SITE, ACHR_KEY.format('010035B3'), 0x67AE7A)
    ledger.put(ID, 'FNV WEAP', 0x01009280, 0xA51C02)
    found = [M.local_id(tmp_path / 'PointLookout.esm', ledger, oid) for oid in (0x010035B3, 0x35B3, 0x01009280, 0x0101205F)]
    assert found == [0x67AE7A, 0x67AE7A, 0xA51C02, 0x1205F]


def test_a_static_collection_is_found_as_its_first_part(tmp_path):
    """A placed SCOL built as its parts, on made ids, is found as the first one; one placed whole keeps its own."""
    ledger = Ledger(None)
    for index, fid in enumerate((0x6A1111, 0x6A2222)):
        ledger.put(ID, 'FNV SCOL part', ('0100A7FA', index), fid)
    assert M.local_id(tmp_path / 'AutumnLeaves.esp', ledger, 0x0100A7FA) == 0x6A1111
    (tmp_path / 'AutumnLeaves.esp').write_bytes(b'TES4' + bytes(20))
    assert M.local_id(tmp_path / 'AutumnLeaves.esp', ledger, 0x0100A7FB) == 0xA7FB


def test_a_lamp_names_the_light_added_to_it(tmp_path):
    """In a Fixture Lights plugin, whose ledger keys each light by its lamp; a DLC's lamp without its 01 too."""
    ledger = Ledger(None)
    ledger.put(ID, 'FNV fixture light', '0014BD39', 0x918)
    ledger.put(ID, 'FNV fixture light', '01002B4C', 0x5FB)
    plugin = tmp_path / 'FalloutNV - Fixture Lights.esl'
    assert [M.local_id(plugin, ledger, oid) for oid in (0x14BD39, 0x2B4C)] == [0x918, 0x5FB]


def test_a_guns_mod_slot_names_its_object_mod(tmp_path):
    """`{plugin:gun/slot}` is the object mod made of that slot, kept in the ledger; a slot with none fails the step."""
    (tmp_path / 'Guns.esm').write_bytes(b'TES4' + bytes(20))
    ledger = Ledger(ledger_path(tmp_path / 'Guns.esm'))
    ledger.put(ID, 'FNV weapon mod', '01004BAC 0', 0x5A0001)
    ledger.save()

    class Bridge:
        """Echoes the asked id at index 0x0B."""

        def request(self, cmd, text=''):
            """The plugin at index 0x0B."""
            return {'form': '0B' + text.split()[1].zfill(6)}

    refs = M.Refs(Bridge(), tmp_path)
    assert refs.fill('{Guns.esm:01004BAC/0} {Guns.esm:01004BAC}') == '0B5A0001 0B004BAC'
    with pytest.raises(M.CaseFailed, match='no mod for slot 1'):
        refs.fill('{Guns.esm:01004BAC/1}')


def test_a_record_the_game_lacks_fails_the_step(tmp_path):
    """E_NOFORM from the DLL is a case failure."""

    class Bridge:
        """Knows no form."""

        def request(self, cmd, text=''):
            """Always E_NOFORM."""
            raise BridgeError('no form', 'E_NOFORM')

    with pytest.raises(M.CaseFailed):
        M.Refs(Bridge(), tmp_path).fill('{Fallout3.esm:1}')


def test_walk_faces_the_target_and_strides_until_there(monkeypatch, no_console):
    """The heading points at the target (FO4: 0 is north, clockwise); the walk ends within the radius."""
    world = World({'0B000001': (300.0, 400.0)})
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001', lambda: None)
    assert math.dist(world.me, (300.0, 400.0)) <= M.ARRIVE_UNITS
    assert world.lines[3] == 'player.setangle z 36.9'


def test_walk_has_the_engine_path_the_player_first(monkeypatch, no_console):
    """AI-driven, PathToReference to the ref, then the player's control back, before any stride."""
    world = World({'0B000001': (0.0, 400.0)})
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001', lambda: None)
    assert world.lines[:3] == ['cgf "Game.SetPlayerAIDriven" 1', 'player.cf "Actor.PathToReference" 0B000001 1.0',
                               'cgf "Game.SetPlayerAIDriven" 0']


def test_a_greet_reaching_the_player_mid_walk_ends_it(monkeypatch, no_console):
    """Butch greets from 150 while the walk aims for 100: once the dialogue menu is up the walk stops, no failure."""
    world = World({'0B000001': (0.0, 400.0)}, wall=250.0)
    world.menus = lambda: ['HUDMenu', 'DialogueMenu'] if world.me[1] >= 240 else ['HUDMenu']
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001 100', lambda: None)
    assert 240 <= world.me[1] < 300


def test_an_all_digit_formid_is_the_walks_target_not_its_seconds(monkeypatch, no_console):
    """`walk 08047803 64`: the FormID, then the radius."""
    world = World({'08047803': (0.0, 100.0)})
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '08047803 64', lambda: None)
    assert world.me[1] >= 100.0 - 64


def test_walk_fails_when_blocked(monkeypatch, no_console):
    """A wall short of the target stops the walk with where it got stuck."""
    world = World({'0B000001': (0.0, 400.0)}, wall=100.0)
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    with pytest.raises(M.CaseFailed, match='stuck 300 units'):
        M.walk(world, '0B000001 16', lambda: None)


def test_a_stuck_walk_within_reach_of_the_prompt_ends_there(monkeypatch, no_console):
    """Mrs. Palmer behind a booth table: stuck 100 units off, her prompt shows, so the walk ends without failing."""
    world = World({'0B000001': (0.0, 400.0)}, wall=300.0)
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001 64', lambda: None)
    assert world.me[1] == 300.0


def test_a_stuck_walk_in_reach_with_no_prompt_still_fails(monkeypatch, no_console):
    """Within reach, but aiming at the target shows no prompt: the walk fails as before."""
    world = World({'0B000001': (0.0, 400.0)}, wall=300.0)
    world.crosshair = lambda: False
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    with pytest.raises(M.CaseFailed, match='stuck 100 units'):
        M.walk(world, '0B000001 64', lambda: None)


class Crowd(World):
    """A room with someone standing at x -30..30 just short of y 100; A and D strafe 40 units left or right."""

    def stride(self, scan: int, seconds: float) -> None:
        """W moves 20 north unless the stander is in the way; A and D move sideways (facing north)."""
        side = {hidden_launch.SCANCODES['a']: -40, hidden_launch.SCANCODES['d']: 40}.get(scan)
        if side is not None:
            self.me = [self.me[0] + side, self.me[1]]
        elif abs(self.me[0]) >= 30 or self.me[1] + 20 < 80:
            self.me = [self.me[0], self.me[1] + 20]


def test_a_stuck_walk_sidesteps_around_someone_in_the_way(monkeypatch, no_console):
    """The Overseer between the player and Mrs. Palmer: stuck behind him, the player strafes left and walks on."""
    world = Crowd({'0B000001': (0.0, 200.0)})
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001 64', lambda: None)
    assert world.me[0] == -40 and world.me[1] >= 200 - 64 - 40


class Held(World):
    """A player held in place (a talk just closed) until the engine is asked to path it a second time."""

    def __init__(self, refs: dict):
        """Held from the start; `paths` counts PathToReference lines."""
        super().__init__(refs)
        self.paths = 0

    def request(self, cmd: str, text: str = '', command: str = '') -> dict:
        """As World, counting the paths asked for."""
        self.paths += 'PathToReference' in command
        return super().request(cmd, text, command)

    def stride(self, scan: int, seconds: float) -> None:
        """No key moves the player until the second path."""
        if self.paths >= 2:
            super().stride(scan, seconds)


def test_a_held_player_is_pathed_again_before_the_walk_fails(monkeypatch, no_console):
    """After Beatrice's poem the player stood still; the sidesteps do nothing, the second path frees it."""
    world = Held({'0B000001': (0.0, 200.0)})
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001 64', lambda: None)
    assert world.paths == 2 and world.me[1] >= 200 - 64 - 20


@pytest.mark.parametrize('angle, me, expected', [
    (0.0, (10.0, 20.0), 0.0),
    (0.0, (100.0, 0.0), 30.0),
    (0.0, (0.0, -100.0), 65.0),
    (90.0, (0.0, -100.0), 30.0),
    (90.0, (-100.0, 0.0), 65.0),
])
def test_gap_is_to_the_box_turned_by_the_heading(angle, me, expected):
    """A 140 x 70 box; turned 90 degrees, its long side runs north-south."""
    there = {'x': 0.0, 'y': 0.0, 'angle': angle, 'min': [-70.0, -35.0, 0.0], 'max': [70.0, 35.0, 0.0]}
    assert M.gap({'x': me[0], 'y': me[1]}, there) == pytest.approx(expected)


def test_gap_to_a_sphere_is_radial():
    """A sphere of radius 69: its box's corner is outside it."""
    there = {'x': 0.0, 'y': 0.0, 'angle': 0.0, 'primitive': 2, 'min': [-69.0] * 3, 'max': [69.0] * 3}
    assert M.gap({'x': 60.0, 'y': 60.0}, there) == pytest.approx(math.hypot(60, 60) - 69)
    assert M.gap({'x': 10.0, 'y': 0.0}, there) == 0


def test_a_walk_into_a_trigger_ends_at_its_box(monkeypatch, no_console):
    """The player only has to get inside the trigger's box, not to its center."""
    world = World({'0B000001': (0.0, 400.0)}, wall=345.0)
    world.request = lambda cmd, text='', command='', inner=world.request: (
        {**inner(cmd, text, command), 'primitive': 1, 'min': [-70.0, -70.0, -70.0], 'max': [70.0, 70.0, 70.0]}
        if cmd == 'where' and text else inner(cmd, text, command))
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001', lambda: None)
    assert 400.0 - 70.0 <= world.me[1] <= 345.0


def test_a_walk_into_a_trigger_the_player_stands_in_steps_out_and_back(monkeypatch, no_console):
    """Entering is what fires: the player backs out past ARRIVE_UNITS, then walks in again."""
    world = World({'0B000001': (0.0, 30.0)})
    world.request = lambda cmd, text='', command='', inner=world.request: (
        {**inner(cmd, text, command), 'primitive': 1, 'min': [-100.0, -40.0, -9.0], 'max': [100.0, 40.0, 9.0]}
        if cmd == 'where' and text else inner(cmd, text, command))
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001', lambda: None)
    assert min(y for _, y in world.track) < 30.0 - 40.0 - M.ARRIVE_UNITS and world.me[1] >= 30.0 - 40.0


def test_a_walk_held_at_a_triggers_edge_has_arrived(monkeypatch, no_console):
    """Someone standing in the trigger stops the player at its edge: within ARRIVE_UNITS that is arrival."""
    world = World({'0B000001': (0.0, 400.0)}, wall=320.0)
    world.request = lambda cmd, text='', command='', inner=world.request: (
        {**inner(cmd, text, command), 'primitive': 2, 'min': [-69.0] * 3, 'max': [69.0] * 3}
        if cmd == 'where' and text else inner(cmd, text, command))
    monkeypatch.setattr(hidden_launch, 'tap_key', world.stride)
    M.walk(world, '0B000001', lambda: None)
    assert world.me[1] == 320.0


def test_turn_faces_one_ref_to_another_or_to_the_player(no_console):
    """The first ref turns toward the second; `player` is the player."""
    world = World({'0B104C6D': (100.0, 0.0), '0B096BCE': (100.0, 50.0)})
    M.turn(world, '0B104C6D player')
    M.turn(world, '0B104C6D 0B096BCE')
    assert world.lines == ['0B104C6D.setangle z 270.0', '0B104C6D.setangle z 0.0']


def test_activate_looks_at_the_ref_and_presses_e(monkeypatch, no_console):
    """The player faces the ref and presses E, as a player would; no console activation."""
    world = World({'0B047803': (100.0, 0.0)})
    pressed = []
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: pressed.append(scan))
    M.activate(world, '0B047803', lambda: None)
    assert pressed == [hidden_launch.SCANCODES['e']]
    assert 'player.setangle z 90.0' in world.lines
    assert not any('.activate' in line for line in world.lines)


def test_activate_presses_no_e_into_a_menu_opened_while_aiming(monkeypatch, no_console):
    """Harkness force-greets while the player aims at him (FO3 MQ03, 2026-12-09): E would answer his menu's first
    row, so none is pressed.
    See: docs/fork/fo4_story_tests.md#greeted-while-aiming
    """
    world = World({'0B047803': (100.0, 0.0)})
    pressed = []
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: pressed.append(scan))
    M.activate(world, '0B047803', lambda: None, lambda: True)
    assert pressed == [] and 'player.setangle z 90.0' in world.lines


def test_activate_waits_for_fader_menu_before_pressing_e(monkeypatch, no_console):
    """FaderMenu holds PlayerControls::blockPlayerInput after coc/load; activate() waits for it to clear before E."""
    world = World({'0B047803': (100.0, 0.0)})
    states = [{'menus': ['HUDMenu', 'FaderMenu']}, {'menus': ['HUDMenu']}]
    world.status = lambda: states.pop(0) if len(states) > 1 else states[0]
    pressed = []
    monkeypatch.setattr(M.time, 'sleep', lambda _: None)
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: pressed.append((scan, list(states))))
    M.activate(world, '0B047803', lambda: None)
    assert pressed == [(hidden_launch.SCANCODES['e'], [{'menus': ['HUDMenu']}])]


def test_activate_looks_across_the_bounds_until_the_prompt_shows(monkeypatch, no_console):
    """CG03's school desk: its bounds' middle is the air between top and seat, so the crosshair shows no prompt
    there; the player looks further into the bounds until it does, then presses E once."""
    world = World({'0B02B793': (100.0, 0.0)})
    world.request = lambda cmd, text='', command='', inner=world.request: (
        {**inner(cmd, text, command), 'min': [-26.0, -21.0, -34.0], 'max': [26.0, 75.0, 32.0]}
        if cmd == 'where' and text else inner(cmd, text, command))
    world.crosshair = lambda: sum('setangle x' in line for line in world.lines) >= 3
    pressed = []
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: pressed.append(scan))
    M.activate(world, '0B02B793', lambda: None)
    assert pressed == [hidden_launch.SCANCODES['e']]
    assert sum('setangle x' in line for line in world.lines) == 3


def test_activate_keeps_the_middle_when_the_hud_cannot_be_read(monkeypatch, no_console):
    """No HUD answer: the player looks at the middle once, as before, and presses E."""
    world = World({'0B000001': (100.0, 0.0)})
    inner = world.request

    def request(cmd, text='', command=''):
        """The HUD path is missing."""
        if cmd == 'invoke':
            raise BridgeError('HUDMenu has no object CenterGroup_mc', 'E_NOPATH')
        return inner(cmd, text, command)

    world.request = request
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: None)
    M.activate(world, '0B000001', lambda: None)
    assert sum('setangle x' in line for line in world.lines) == 1


def test_no_prompt_anywhere_presses_e_at_the_middle_not_the_last_corner(monkeypatch, no_console):
    """No spot shows the prompt and the player is on the navmesh already: the last aim is the middle's again, and
    the player is not moved."""
    world = World({'0B000001': (100.0, 0.0)})
    world.crosshair = lambda: False
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: None)
    M.activate(world, '0B000001', lambda: None)
    aims = [line for line in world.lines if 'setangle x' in line]
    assert len(aims) == 28 and aims[-1] == aims[0] and world.me == [0.0, 0.0]


def test_no_prompt_stands_on_the_navmesh_and_looks_again(monkeypatch, no_console):
    """MQ05's intercom: moveto leaves the player on top of it; the prompt shows once the player is on the navmesh
    below, so E goes from there."""
    world = World({'0B08536F': (100.0, 0.0)})
    inner = world.request

    def request(cmd, text='', command=''):
        """The navmesh move puts the player 50 units south of the intercom."""
        if command == M.STAND:
            world.me = [100.0, -50.0]
        return inner(cmd, text, command)

    world.request = request
    world.crosshair = lambda: M.STAND in world.lines
    pressed = []
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: pressed.append(scan))
    M.activate(world, '0B08536F', lambda: None)
    assert world.lines.count(M.STAND) == 1 and pressed == [hidden_launch.SCANCODES['e']]
    assert world.angle == 0.0


@pytest.mark.parametrize('inside', [True, False])
def test_a_player_inside_a_door_steps_out_of_each_side_until_the_prompt_shows(monkeypatch, no_console, inside):
    """Ashur's door: moveto leaves the player on its own spot. One side shows nothing, the other the prompt; a player
    beside the door already is not moved.
    See: docs/fork/fo4_story_tests.md#step-clear
    """
    world = World({'0C007E01': (0.0, 0.0 if inside else 100.0)})
    world.request = lambda cmd, text='', command='', inner=world.request: (
        {**inner(cmd, text, command), 'min': [-64.0, -8.0, 0.0], 'max': [64.0, 8.0, 128.0]}
        if cmd == 'where' and text else inner(cmd, text, command))
    world.crosshair = lambda: 'player.setpos y 72.0' in world.lines
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: None)
    seen = M.activate(world, '0C007E01', lambda: None)
    moves = [line for line in world.lines if 'setpos y' in line]
    assert moves == (['player.setpos y -72.0', 'player.setpos y 72.0'] if inside else [])
    assert seen.startswith(M.ACTIVATE) is inside


def test_the_middle_of_a_box_is_turned_by_its_heading():
    """CG01's playpen gate: hinged at its origin, 64 units long, turned east."""
    gate = {'x': 0.0, 'y': 0.0, 'z': 0.0, 'angle': 90.0, 'min': [-2.0, -2.0, 2.0], 'max': [2.0, 64.0, 51.0]}
    there = M.inside(gate)
    assert (there['x'], there['y'], there['z']) == pytest.approx((31.0, 0.0, 26.5))


def test_a_scaled_down_player_aims_from_its_own_eye(no_console, monkeypatch):
    """The baby in CG01 (scale 0.40): its eye is 0.4 of the bounds' height, so a gate at that height is level."""
    world = World({'0B000001': (100.0, 0.0)})
    world.request = lambda cmd, text='', command='', inner=world.request: (
        {**inner(cmd, text, command), 'max': [10.0, 10.0, 100.0]} if cmd == 'where' and not text
        else {**inner(cmd, text, command), 'z': 100.0 * M.EYE * 0.4} if cmd == 'where'
        else {'output': '( REF * BASE = CURRENT ) ( 0.40 * 1.00 = 0.40 )'} if command == 'player.getscale'
        else inner(cmd, text, command))
    M.aim(world, '0B000001')
    assert any(line in world.lines for line in ('player.setangle x -0.0', 'player.setangle x 0.0'))


def test_shoot_aims_down_at_a_lower_target_and_clicks_until_its_hits(no_console, monkeypatch):
    """A target 100 units off and 100 below the eye: heading east, pitch 45 down; each click hits, so two hits
    take two clicks (the weapon word after the ref is ignored), each with the sights held (right down, then up)."""
    world = World({"0B000002": (100.0, 0.0)})
    world.request = lambda cmd, text="", command="", inner=world.request: (
        {**inner(cmd, text, command), "max": [10.0, 10.0, 100.0 / M.EYE]} if cmd == "where" and not text
        else inner(cmd, text, command))
    clicks = []
    monkeypatch.setattr(M.game_input, "send_mouse", lambda button, hold_ms: clicks.append(button))
    monkeypatch.setattr(M.game_input, "mouse_button", lambda button, down: clicks.append((button, down)))
    monkeypatch.setattr(M.time, "sleep", lambda seconds: None)
    M.shoot(world, "2 0B000002 0B000009", lambda: None, lambda ref: clicks.count("left"))
    assert clicks == [("right", True), "left", ("right", False)] * 2
    assert "player.setangle z 90.0" in world.lines and "player.setangle x 45.0" in world.lines


def test_shoot_fails_after_its_most_shots_without_a_hit(no_console, monkeypatch):
    """No traced hit: MOST_SHOTS clicks, walking a third closer after each miss, then the step fails counting them."""
    world = World({"0B000002": (100.0, 0.0)})
    clicks, walks = [], []
    monkeypatch.setattr(M.game_input, "send_mouse", lambda button, hold_ms: clicks.append(button))
    monkeypatch.setattr(M.game_input, "mouse_button", lambda button, down: None)
    monkeypatch.setattr(M.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(M, "walk", lambda bridge, rest, front, boxes: walks.append(rest))
    with pytest.raises(M.CaseFailed, match='0 of 1 hits'):
        M.shoot(world, "0B000002", lambda: None, lambda ref: 0)
    assert len(clicks) == M.MOST_SHOTS
    assert walks == ["0B000002 %d" % near for near in (M.CLOSEST_SHOT,) * 3]


def test_shoot_dead_stops_when_the_target_dies(no_console, monkeypatch):
    """`dead`: three hits of a target that dies at the third take three clicks; one that never dies fails the step."""
    world, clicks, dies = World({"0B000002": (100.0, 0.0)}), [], [3]
    monkeypatch.setattr(M.game_input, "send_mouse", lambda button, hold_ms: clicks.append(button))
    monkeypatch.setattr(M.game_input, "mouse_button", lambda button, down: None)
    monkeypatch.setattr(M.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(M, "_target_state", lambda bridge, target: (None, len(clicks) >= dies[0]))
    M.shoot(world, "dead 0B000002", lambda: None, lambda ref: len(clicks))
    assert len(clicks) == 3
    dies[0] = 10 ** 6
    with pytest.raises(M.CaseFailed):
        M.shoot(world, "dead 0B000002 from 300", lambda: None, lambda ref: len(clicks))


def test_shoot_at_a_spot_aims_there_every_time():
    """`from` and `at` may both trail, in either order; without them neither is set."""
    assert M.stand_off('2 0B000002 at 0.3,0.79,0.9'.split()) == (['2', '0B000002'], None, (0.3, 0.79, 0.9))
    assert M.stand_off('0B000002 from 90 at 0,1,0.5'.split()) == (['0B000002'], 90.0, (0.0, 1.0, 0.5))
    assert M.stand_off('0B000002 at 0,1,0.5 from 90'.split()) == (['0B000002'], 90.0, (0.0, 1.0, 0.5))
    assert M.stand_off(['0B000002']) == (['0B000002'], None, None)


def test_shoot_from_a_range_never_walks_closer(no_console, monkeypatch):
    """`from 4300`: a target 4200 units off is shot from where the player stands, and a miss walks no closer."""
    world = World({"0B000002": (4200.0, 0.0)})
    clicks, walks = [], []
    monkeypatch.setattr(M.game_input, "send_mouse", lambda button, hold_ms: clicks.append(button))
    monkeypatch.setattr(M.game_input, "mouse_button", lambda button, down: None)
    monkeypatch.setattr(M.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(M, "walk", lambda bridge, rest, front, boxes: walks.append(rest))
    M.shoot(world, "0B000002 0B000009 from 4300", lambda: None, lambda ref: max(clicks.count("left") - 1, 0))
    assert len(clicks) == 2 and walks == []


def test_swing_clicks_without_the_sights_from_arms_length(no_console, monkeypatch):
    """A melee swing is a plain left click (right mouse would block, and a click while blocking bashes), from within
    SWING_FROM of the target: a target 100 units off is walked to first."""
    world = World({"0B000002": (100.0, 0.0)})
    clicks, walks = [], []
    monkeypatch.setattr(M.game_input, "send_mouse", lambda button, hold_ms: clicks.append(button))
    monkeypatch.setattr(M.game_input, "mouse_button", lambda button, down: clicks.append((button, down)))
    monkeypatch.setattr(M.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(M, "walk", lambda bridge, rest, front, boxes: walks.append(rest))
    M.swing(world, "2 0B000002", lambda: None, lambda ref: clicks.count("left"))
    assert clicks == ["left", "left"]
    assert walks[0] == "0B000002 %d" % M.SWING_FROM


def test_every_attack_redraws_aims_inside_the_target_and_waits_out_a_box(no_console, monkeypatch):
    """Each of the MOST_SHOTS swings first waits while a message box is up, draws the weapon again (a walk or a
    box can put it away) and aims within the target's height (no pitch past the bounds)."""
    world = World({"0B000002": (40.0, 0.0)})
    world.request = lambda cmd, text="", command="", inner=world.request: (
        {**inner(cmd, text, command), "max": [10.0, 10.0, 100.0 / M.EYE]} if cmd == "where" and not text
        else inner(cmd, text, command))
    clicks, up = [], iter([True, True, False])
    monkeypatch.setattr(M.game_input, "send_mouse", lambda button, hold_ms: clicks.append(button))
    monkeypatch.setattr(M.time, "sleep", lambda seconds: None)
    with pytest.raises(M.CaseFailed):
        M.swing(world, "0B000002", lambda: None, lambda ref: 0, lambda: next(up, False))
    pitches = [float(line.split()[-1]) for line in world.lines if line.startswith("player.setangle x")]
    assert len(clicks) == len(pitches) == M.MOST_SHOTS
    assert world.lines.count('player.cf "Actor.DrawWeapon"') == M.MOST_SHOTS
    assert all(abs(pitch) < 70 for pitch in pitches)


def test_a_named_targets_e_waits_for_its_own_prompt(monkeypatch, no_console):
    """Reilly lies in a bed: the middle shows BED, a spot beside it her name, where E goes; with only the bed's
    prompt anywhere, no E at all.
    See: docs/fork/fo4_story_tests.md#named-prompt
    """
    world, pressed = World({'0B02A9FC': (100.0, 0.0)}), []
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, seconds=0, **_: pressed.append(scan))
    world.prompt = lambda: 'REILLY' if sum('setangle x' in line for line in world.lines) >= 4 else 'BED'
    assert M.activate(world, '0B02A9FC Reilly', lambda: None) == "Activate 'REILLY'"
    assert pressed == [hidden_launch.SCANCODES['e']] and sum('setangle x' in line for line in world.lines) == 4
    world.prompt = lambda: 'BED'
    assert M.activate(world, '0B02A9FC Reilly', lambda: None).startswith(M.OTHERS)
    assert len(pressed) == 1 and M.OTHERS.startswith(M.NO_PROMPT)


@pytest.mark.parametrize(('name', 'seen', 'held'), [
    ('Caesar', "Activate 'CAESAR'", True), ('Caesar', 'Activate "CAESAR\'S THRONE"', False),
    ('', 'Activate "CAESAR\'S THRONE"', True), ('Walter', "Activate 'WALTER PHEBUS'", True),
])
def test_a_persons_things_are_not_the_person(name, seen, held):
    """Caesar's Throne held his name, so nine talks with him pressed E on the throne."""
    assert M.names(name, seen) is held


def test_sight_tries_explicit_aim_points_before_bounds(monkeypatch, no_console):
    """A sleeping NPC's `aim` bone coordinates are aimed at first, finding their prompt when OBND corners miss."""
    world = World({'0B02A9FC': (100.0, 0.0)})
    base = world.request
    world.request = lambda cmd, text='', command='': (
        {**base(cmd, text, command), 'aim': [[100.0, 40.0, 35.0]]} if cmd == 'where' and text == '0B02A9FC'
        else base(cmd, text, command))
    world.prompt = lambda: 'REILLY' if any('setangle z 68.' in line for line in world.lines) else 'BED'
    assert M.sight(world, '0B02A9FC', 'Reilly') == "Activate 'REILLY'"
    assert sum('setangle x' in line for line in world.lines) == 1


def test_bring_to_front_skips_alt_when_already_foreground(monkeypatch):
    """Already foreground: no bare Alt tap (which triggers SC_KEYMENU and eats the next E); unfocused: taps Alt."""
    calls = []

    class FakeU32:
        """Minimal user32 double recording foreground and key calls."""
        fg = 42

        def OpenDesktopW(self, *_):
            return 1

        def CloseDesktop(self, _):
            return 1

        def GetForegroundWindow(self):
            return self.fg

        def keybd_event(self, vk, scan, flags, extra):
            calls.append(('key', vk, flags))

        def SetForegroundWindow(self, hwnd):
            calls.append(('fg', hwnd))

    fake = FakeU32()
    monkeypatch.setattr(hidden_launch, '_U32', fake)
    monkeypatch.setattr(hidden_launch, '_find_window', lambda desk, cls: 42)
    assert hidden_launch.bring_to_front('Default', 'Fallout4') is True
    assert calls == []
    fake.fg = 99
    assert hidden_launch.bring_to_front('Default', 'Fallout4') is True
    assert calls == [('key', hidden_launch.VK_MENU, 0), ('fg', 42),
                     ('key', hidden_launch.VK_MENU, hidden_launch.KEYEVENTF_KEYUP)]


def test_tap_key_stops_after_one_slow_tick(monkeypatch):
    """When the first frame exceeds TAP_HOLD_CAP, tap_key releases immediately instead of holding past 0.20 s."""
    events, clock = [], [0.0]

    class FakeU32:
        """Records key down/up events."""

        def keybd_event(self, vk, scan, flags, extra):
            events.append((scan, flags))

    def slow_tick():
        clock[0] += hidden_launch.TAP_HOLD_CAP + 0.02
        events.append('tick')

    monkeypatch.setattr(hidden_launch, '_U32', FakeU32())
    monkeypatch.setattr(hidden_launch.time, 'monotonic', lambda: clock[0])
    hidden_launch.tap_key(hidden_launch.SCANCODES['e'], tick=slow_tick)
    assert events == ['tick', (hidden_launch.SCANCODES['e'], hidden_launch.KEYEVENTF_SCANCODE),
                      'tick', (hidden_launch.SCANCODES['e'],
                               hidden_launch.KEYEVENTF_SCANCODE | hidden_launch.KEYEVENTF_KEYUP)]


def test_unstick_backs_out_and_snaps_to_nearest_navmesh(monkeypatch, no_console):
    """A pocketed walk tries backing up ('s') and MoveToNearestNavmeshLocation ('stand') before failing."""
    world, keys = World({'0B000001': (0.0, 200.0)}), []
    monkeypatch.setattr(hidden_launch, 'tap_key', lambda scan, secs: keys.append(scan))
    tries = ['s', 'stand']
    spot = (M.where(world), M.where(world, '0B000001'))
    assert M.unstick(world, '0B000001', (32, 9999999999.0), spot, tries) is True
    assert keys == [hidden_launch.SCANCODES['s']]
    assert M.unstick(world, '0B000001', (32, 9999999999.0), spot, tries) is True
    assert M.STAND in world.lines and not tries


def test_attack_counts_health_drop_and_death_without_onhit_trace(no_console, monkeypatch):
    """Actors without an OnHit script never emit TES4TRACE|hit; attack still counts Health drops and kills."""
    world, state = World({'0B000002': (40.0, 0.0)}), {'hp': 200.0, 'dead': 0.0}
    base = world.request

    def respond(cmd, text='', command=''):
        """Answers Health and GetDead queries from mutable `state`."""
        if cmd == 'console' and command == '0B000002.GetAV Health':
            return {'output': 'GetActorValue: Health >> %.2f' % state['hp']}
        if cmd == 'console' and command == '0B000002.GetDead':
            return {'output': 'GetDead >> %.2f' % state['dead']}
        return base(cmd, text, command)

    world.request = respond
    clicks = []

    def strike(button, hold_ms):
        """Records each click and lowers target Health, killing on the second hit."""
        clicks.append(button)
        state['hp'] -= 50.0
        if state['hp'] <= 100.0:
            state['dead'] = 1.0

    monkeypatch.setattr(M.game_input, 'send_mouse', strike)
    monkeypatch.setattr(M.time, 'sleep', lambda seconds: None)
    M.swing(world, '2 0B000002', lambda: None, lambda ref: 0)
    assert clicks == ['left', 'left']


def test_a_held_button_is_let_go_when_the_case_fails(monkeypatch):
    """`down` keeps a key and a button pressed for the next steps; a failing case lets go of both."""
    events = []
    monkeypatch.setattr(hidden_launch, 'key', lambda scan, down: events.append((scan, down)))
    monkeypatch.setattr(M.game_input, 'mouse_button', lambda button, down: events.append((button, down)))
    game = C.Game(None, None, lambda: None, SimpleNamespace(fill=lambda text: text))
    case = C.Case('held', [(1, 'down', 'w'), (2, 'down', 'mouse_left'), (3, 'down', 'nothing')])
    assert "no key or mouse button 'nothing'" in C.run_case(game, case)
    scan = hidden_launch.SCANCODES['w']
    assert events[:2] == [(scan, True), ('left', True)]
    assert sorted(events[2:], key=str) == sorted([(scan, False), ('left', False)], key=str) and not game.held
