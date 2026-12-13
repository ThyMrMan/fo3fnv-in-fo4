"""FO3/FNV's kill XP, level cap and level-up timing on Fallout 4.

- Kill XP: the hidden skill gates perk (the player's) sets FO4's Mod Kill Experience to the source game's reward
  for the victim's level, its tier by iXPLevelKillNPC* (a person, ActorTypeNPC) or iXPLevelKillCreature*, the
  reward iXPRewardKillNPC* or iXPRewardKillOpponent* (kill_tiers).
- Level cap: Mod Exp is 0 from FNV_LevelCap up. F3NV_NewGame sets FNV_LevelCap on every load to the constant
  FNV_MaxCharacterLevel (iMaxCharacterLevel; a DLC setting it overrides the global) plus CAP_RAISES' amount per
  installed plugin.
- Level-up: the Story Manager's IncreaseLevel starts F3NV_LevelUpEvent, which opens our level-up menu.

See: docs/reference/fallout_leveling.md#what-we-convert
"""

import struct

from fo4_import.base.source import plugin_name
from fo4_import.base.support_records import pack_event_quest, pack_global, pack_story_node
from fo4_import.base.vmad import object_scripts
from fo4_import.pipeline.export_index import own_records, setting
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.level_health import LEVEL_CAP
from fo4_import.spike.perks import ENTRY_POINT, FLOAT_PARAM, SET_VALUE, pack_effect
from fo4_import.spike.standings import NPC_KEYWORD, last_child

#: FO4 entry points Mod Kill Experience (tabs: owner, victim) and Mod Exp (owner and two more), as vanilla's perks.
KILL_XP, KILL_TABS, MOD_EXP, EXP_TABS = 82, 2, 22, 3
#: The kill entries' condition tab: the victim.
VICTIM_TAB = 1
#: The cap entry's priority: after every other Mod Exp entry, so nothing raises the 0 again.
CAP_PRIORITY = 100
#: CTDA comparisons ==, >, >= and <=.
EQUAL, ABOVE, AT_LEAST, AT_MOST = 0x00, 0x40, 0x60, 0xA0
#: The five kill tiers, as the settings name them, lowest first (FalloutNV.exe 0x6705b0 reads them in this order).
TIERS = ('VeryEasy', 'Easy', 'Average', 'Hard', 'VeryHard')
#: (HasKeyword ActorTypeNPC, level settings, reward settings): a person, then a creature.
KINDS = ((1, 'iXPLevelKillNPC', 'iXPRewardKillNPC'), (0, 'iXPLevelKillCreature', 'iXPRewardKillOpponent'))
#: Source plugin -> (plugins each raising the cap, by how much): FalloutNV.exe GetDLCIndex 0x46feb0 names its DLCs.
CAP_RAISES = {'FalloutNV.esm': (('DeadMoney.esm', 'HonestHearts.esm', 'OldWorldBlues.esm', 'LonesomeRoad.esm'), 5)}
#: Fallout4.esm's Story Manager event node IncreaseLevel (event LEVL).
INCREASE_LEVEL, LEVEL_EVENT = 0x16556F, b'LEVL'
#: The event quest's script; GLOB record flag Constant (its value is the plugin's, never saved).
EVENT_SCRIPT, CONSTANT = 'F3NV_LevelUpEvent', 0x40
#: FormID keys of the records made here.
KEYS = {'max': 'GLOB FNV_MaxCharacterLevel', 'cap': 'GLOB FNV_LevelCap', 'event': 'QUST FNV_LevelUpEvent',
        'node': 'SMQN FNV_LevelUpEventNode'}


def kill_tiers(settings: dict) -> list:
    """[(person 1 or creature 0, level above, level at most or None, reward)]: FindPairValue's first tier whose
    level setting the victim's level does not pass, else the last; a tier no level reaches is left out.
    See: docs/reference/fallout_leveling.md#where-xp-comes-from
    """
    out = []
    for person, levels, rewards in KINDS:
        tops = [int(settings[f'{levels}{tier}']) for tier in TIERS]
        for i, tier in enumerate(TIERS):
            above = max(tops[:i], default=None)
            top = tops[i] if i < len(TIERS) - 1 else None
            if above is None or top is None or top > above:
                out.append((person, above, top, float(settings[f'{rewards}{tier}'])))
    return out


class Leveling:
    """The kill XP and level cap records of one build."""

    def __init__(self, builder, settings: dict):
        """FormIDs fixed up front; `settings` the source game's (fnv_settings)."""
        self.builder, self.settings = builder, settings
        self.ids = {name: builder.new_id(key, key=key) for name, key in KEYS.items()}

    def effects(self, first: int) -> bytes:
        """The skill gates perk's entries for kill XP and the cap, their entry ids from `first`."""
        npc, out = self.builder.keywords[NPC_KEYWORD], b''
        for n, (person, above, top, reward) in enumerate(kill_tiers(self.settings), first):
            ctda = R.pack_ctda(EQUAL, float(person), C.FO4.index('HasKeyword'), npc)
            ctda += R.pack_ctda(ABOVE, float(above), C.FO4.index('GetLevel')) if above is not None else b''
            ctda += R.pack_ctda(AT_MOST, float(top), C.FO4.index('GetLevel')) if top is not None else b''
            out += pack_effect(ENTRY_POINT, bytes([KILL_XP, SET_VALUE, KILL_TABS]), {VICTIM_TAB: ctda}, _value(n, reward))
        cap = struct.unpack('<f', struct.pack('<I', self.ids['cap']))[0]
        ctda = R.pack_ctda(AT_LEAST | C.USE_GLOBAL, cap, C.FO4.index('GetLevel'))
        n = first + len(kill_tiers(self.settings))
        return out + pack_effect(ENTRY_POINT, bytes([MOD_EXP, SET_VALUE, EXP_TABS]), {0: ctda}, _value(n, 0.0),
                                 CAP_PRIORITY)

    def write(self, rules: int) -> None:
        """Write the cap globals and the level-up event quest handing IncreaseLevel to rules quest `rules`. A DLC
        overrides the master's FNV_MaxCharacterLevel only when it sets iMaxCharacterLevel itself, as its GMST would:
        the global then counts as a record it holds (builder.held), which master_overrides keeps.
        See: docs/reference/fallout_leveling.md#cap
        """
        export_dir, writer = self.builder.export_dir, self.builder.writer
        cap = setting(export_dir, *LEVEL_CAP)
        own = self.ids['max'] >> 24 == writer.own_index
        if own or any(r.get('EditorID') == LEVEL_CAP[0] for r in own_records(export_dir, 'GMST')):
            writer.add_record('GLOB', pack_global(self.ids['max'], 'FNV_MaxCharacterLevel', 'l', cap, CONSTANT))
            self.builder.held.add(self.ids['max'])
        writer.add_record('GLOB', pack_global(self.ids['cap'], 'FNV_LevelCap', 'l', cap))
        writer.add_record('QUST', pack_event_quest(self.ids['event'], 'FNV_LevelUpEvent', LEVEL_EVENT,
                                                   object_scripts([(EVENT_SCRIPT, {'Rules': rules}, {})])))
        writer.add_record('SMQN', pack_story_node(self.ids['node'], 'FNV_LevelUpEventNode', INCREASE_LEVEL,
                                                  last_child(self.builder.fo4, INCREASE_LEVEL), (self.ids['event'],)))
        self.builder.scripts.used.append(EVENT_SCRIPT)

    def properties(self) -> tuple:
        """({property: FormID}, {property: (kind, value)}) F3NV_NewGame sets the cap from."""
        plugins, raise_by = CAP_RAISES.get(plugin_name(self.builder.export_dir), ((), 0))
        return ({'MaxCharacterLevel': self.ids['max'], 'LevelCap': self.ids['cap']},
                {'CapRaisePlugins': ('strings', list(plugins)), 'CapRaise': ('int', raise_by)})


def _value(entry: int, value: float) -> list:
    """An entry's parameters: entry id `entry`, the float `value`."""
    return [(b'EPFT', bytes([FLOAT_PARAM])), (b'EPFB', struct.pack('<H', entry)), (b'EPFD', struct.pack('<f', value))]
