"""FNV's companion wheel on Fallout 4: activating a teammate opens our own wheel menu in place of a talk.

FNV's engine opens the wheel and, for each toggle, plays the follower topic
whose result sets the companion's own script variables. Here:

- the follower topics (TOPICS) become Custom topics of their quests, said
  as the wheel closes (wheel_topics, read by say_topics);
- each plugin writes a wheel table, a start-game quest running
  F3NV_CompanionWheelTable: its wheel topics by slot, and its converted
  companion scripts with the follower variables each declares;
- the New Vegas game plugin writes the wheel quest (F3NV_CompanionWheel,
  with a player alias registering the menu on each load), the tables' list
  and the movie. Fallout 3 has no wheel: its plugins write none of this.

See: docs/fork/fo4_pipeline.md#companion-wheel
"""

from pathlib import Path

from fo4_import.base.exe_settings import default_text
from fo4_import.base.support_records import pack_script_quest
from fo4_import.base.vmad import quest_fragments
from fo4_import.companion_wheel import movie
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.pipeline.export_index import export_records, own_records, source_game
from fo4_import.spike import records as R
from fo4_import.spike.script import declared_properties

#: derive_formid site of the wheel's records: the wheel quest ('menu'), its list ('tables'), each plugin's table.
SITE = 'FNV companion wheel'
QUEST, SCRIPT, PLAYER_SCRIPT, TABLE_SCRIPT = ('FNV_CompanionWheel', 'F3NV_CompanionWheel', 'F3NV_CompanionWheelPlayer',
                                              'F3NV_CompanionWheelTable')
#: The player reference (the wheel quest's alias); FNV's Stimpak (ALCH); Fallout4.esm's XMarker.
PLAYER, STIMPAK, MARKER = 0x14, 0x15169, 0x3B
#: FNV's follower topics in F3NV_CompanionWheel's Say* slot order: each toggle's on topic, then its off topic.
TOPICS = ('FollowersTacticsCombatAggressive', 'FollowersTacticsCombatPassive', 'FollowersWait', 'FollowersLetsGo',
          'FollowersTacticsDistanceLong', 'FollowersTacticsDistanceDefault', 'FollowersTacticsCombatRanged',
          'FollowersTacticsCombatMelee')
#: The companion script variables the toggles show, in F3NV_CompanionWheel's toggle (Declared bit) order.
VARIABLES = ('FollowerSwitchAggressive', 'Waiting', 'IsFollowingLong', 'CombatStyleRanged')
#: The wheel's words in F3NV_CompanionWheel.Texts' order: (FNV setting, FalloutNV.exe's default).
TEXTS = (('sCWheelTitle', 'Companion Commands'), ('sCWheelBeAggressive', 'Be Aggressive'),
         ('sCWheelBePassive', 'Be Passive'), ('sCWheelUseStimpak', 'Use Stimpak'), ('sCWheelWaitHere', 'Wait Here'),
         ('sCWheelFollowMe', 'Follow Me'), ('sCWheelOpenInventory', 'Open Inventory'), ('sCWheelTalkTo', 'Talk To'),
         ('sCWheelKeepDistance', 'Keep Distance'), ('sCWheelStayClose', 'Stay Close'), ('sCWheelBackUp', 'Back Up'),
         ('sCWheelUseRanged', 'Use Ranged'), ('sCWheelUseMelee', 'Use Melee'), ('sAccept', 'Accept'),
         ('sExit', 'Exit'))
#: The body parts' condition actor values Use Stimpak restores (FNV's 25 to 31).
LIMBS = ('PerceptionCondition', 'EnduranceCondition', 'LeftAttackCondition', 'RightAttackCondition',
         'LeftMobilityCondition', 'RightMobilityCondition', 'BrainCondition')


def settings(export_dir) -> dict:
    """{GMST EditorID, lower case: value} of the export and its masters."""
    return {(r.get('EditorID') or '').lower(): r.get('DATA.Value', '') for r in export_records(export_dir, 'GMST')}


def has_wheel(export_dir) -> bool:
    """Whether the export's game has the wheel: New Vegas does, Fallout 3 not."""
    return source_game(export_dir) == 'fnv'


def texts(export_dir) -> list:
    """TEXTS: the game's setting (any case), else FalloutNV.exe's, else ours."""
    found = settings(export_dir)
    return [found.get(name.lower()) or default_text(name) or text for name, text in TEXTS]


def wheel_topics(export_dir, dials: dict) -> set:
    """FormIDs of `dials` ({FormID: DIAL}) that are TOPICS, when has_wheel."""
    names = {name.lower() for name in TOPICS}
    picked = {fid for fid, d in dials.items() if (d.get('EditorID') or '').lower() in names}
    return picked if picked and has_wheel(export_dir) else set()


def declared_bits(text: str) -> int:
    """The VARIABLES converted script `text` declares, one bit each in their order."""
    names = {prop.lower() for _, prop in declared_properties(text)}
    return sum(1 << i for i, name in enumerate(VARIABLES) if name.lower() in names)


class CompanionWheel:
    """FNV's companion wheel written through a cell builder: `saw` hears the topics made, `build` writes the rest."""

    def __init__(self, builder, export_dir: Path):
        """The wheel quest's FormID: None without a wheel (or a master's)."""
        self.builder, self.export_dir, self.slots = builder, Path(export_dir), []
        self.names = {name.lower(): slot for slot, name in enumerate(TOPICS)}
        self.quest = self._form('menu') if has_wheel(export_dir) else None

    def _form(self, key: str) -> 'int | None':
        """`key`'s FormID: the game plugin's own, else its master's (None: none)."""
        writer = self.builder.writer
        return writer.from_master(SITE, key) if self.builder.built else writer.derive_formid(SITE, key)

    def saw(self, topics: dict, dials: dict) -> None:
        """Keep the wheel topics of a quest's `topics` ({FNV DIAL: FO4 topic}, named in `dials`) by slot."""
        for dial, fid in topics.items():
            slot = self.names.get((dials.get(dial, {}).get('EditorID') or '').lower())
            if slot is not None:
                self.slots.append((slot, fid))

    def build(self) -> None:
        """Write the plugin's wheel table and, for the game plugin, the wheel quest, its list and the movie.
        See: docs/fork/fo4_pipeline.md#companion-wheel
        """
        if self.quest is None:
            return
        listed = self._form('tables')
        scripts = self._scripts()
        tables = [self._table(listed, scripts)] if self.slots or scripts else []
        if not self.builder.built:
            self._menu(listed, tables)

    def _scripts(self) -> list:
        """[(converted script, declared_bits)] of the plugin's own scripts declaring any of VARIABLES."""
        out, scripts = [], self.builder.scripts
        for rec in own_records(self.export_dir, 'SCPT'):
            name = scripts.name(int(rec['FormID'], 16))
            bits = declared_bits((scripts.dir / f'{name}.psc').read_text(encoding='utf-8')) if name else 0
            if bits:
                out.append((name, bits))
        return out

    def _table(self, listed: int, scripts: list) -> int:
        """The start-game quest holding the plugin's wheel topics and companion `scripts`, which joins `listed`."""
        stem, writer = Path(self.builder.plugin_file).stem, self.builder.writer
        fid = writer.derive_formid(SITE, 'table')
        values = {'Slots': ('ints', [slot for slot, _ in self.slots]),
                  'TopicIds': ('ints', [topic & 0xFFFFFF for _, topic in self.slots]),
                  'TopicFiles': ('strings', [self.builder.plugin_file] * len(self.slots)),
                  'Scripts': ('strings', [name for name, _ in scripts]),
                  'Declared': ('ints', [bits for _, bits in scripts])}
        vmad = quest_fragments('', [], scripts=[(TABLE_SCRIPT, {'Tables': listed}, values)])
        writer.add_record('QUST', pack_script_quest(fid, f'FNV_CompanionWheelTable_{stem}', vmad))
        self.builder.counts['companion wheel topics'] += len(self.slots)
        self.builder.counts['companion wheel scripts'] += len(scripts)
        return fid

    def _menu(self, listed: int, tables: list) -> None:
        """The wheel quest (SCRIPT, its player alias PLAYER_SCRIPT), the list of the game's `tables` and the movie."""
        writer, helper = self.builder.writer, self.builder.scripts.helper_index
        writer.add_record('FLST', R.pack_flst(listed, 'FNV_CompanionWheelTables', tables))
        found = {'Tables': listed, 'Stimpak': self.builder.items.item(STIMPAK), 'Marker': MARKER,
                 'Health': actor_value_form('Health', helper), 'CarryWeight': actor_value_form('CarryWeight', helper)}
        values = {'Texts': ('strings', texts(self.export_dir)),
                  'Limbs': ('objects', [actor_value_form(name, helper) for name in LIMBS])}
        objects = {prop: fid for prop, fid in found.items() if fid is not None}
        vmad = quest_fragments('', [], aliases=[(0, self.quest, [(PLAYER_SCRIPT, {}, {})])],
                               scripts=[(SCRIPT, objects, values)])
        writer.add_record('QUST', R.pack_qust(self.quest, QUEST, '', 0, [], 'Player', PLAYER, vmad))
        used = self.builder.scripts.used
        used += [s for s in (SCRIPT, PLAYER_SCRIPT, TABLE_SCRIPT) if s not in used]
        installed = movie.install(self.builder.data_dir)
        self.builder.counts['companion wheel movie installed'] = installed
        self.builder.counts['companion wheel movie missing (no Flex SDK)'] = 1 - installed
