"""The FO3/FNV opening on Fallout 4: one start-game quest running F3NV_NewGame.

Fallout 4's New Game runs MQ101 stage 0 (its intro movie, then the character
creation at the mirror, which stands in for the source game's). F3NV_NewGame
waits until the player leaves the sink, undoes the opening with vanilla's own
calls, stops Fallout 4's opening quests and sets the source game's first
stage (START): FNV's VCG00 stage 0 moves the player to Doc Mitchell's and
plays FNV's intro. A coc from the main menu skips MQ101 stage 0, so the
source game waits: stage 5 (`setstage FNV_NewGame 5`) runs the opening and
creation by hand, stage 10 starts the source game at once.
Nothing in Fallout4.esm is overridden.

See: docs/fork/fo4_pipeline.md#new-game
"""


from pathlib import Path

from fo4_import.base.bink import intro_movie
from fo4_import.base.source import plugin_name
from fo4_import.base.vmad import quest_fragments
from fo4_import.pipeline.export_index import export_records, own_records
from fo4_import.spike import records as R
from fo4_import.spike.attach import GLOBAL_SITE
from fo4_import.spike.character import SPECIAL
from fo4_import.spike.combat_feel import PlayerRules, attack_speed_base
from fo4_import.spike.hardcore import time_scale
from fo4_import.spike.setting_edits import changed
from script_convert.constants import FALLOUT4_ACTOR_VALUE_IDS
from script_convert.player_health_fallout4 import HEALTH_GAP

#: Source plugin -> (the quest whose stage opens its game, that stage): FO3's CG00 0 places the parents and the birth.
START = {'FalloutNV.esm': ('VCG00', 0), 'Fallout3.esm': ('CG00', 0)}
#: Source plugin -> what ends its opening, as its DLCs test it: a reference then enabled, or a quest stage (opening-hold).
OPENING_END = {'FalloutNV.esm': ('0014DF03', '', 0), 'Fallout3.esm': ('0002248E', 'MQ09', 60)}
#: Fallout4.esm forms the script is given: MQ101, MQ102 (MQ03QuestScript's quest), TimeScale, the mirror imods.
MQ101, MQ102, TIME_SCALE, CAMERA_IMOD, MIRROR_IMOD = 0x1ED86, 0x1CC2A, 0x3A, 0x1A71FC, 0x1E9902
#: Fallout4.esm's AnimArchetypePlayer keyword, the player's movement archetype MQ101 stage 400 restores.
ANIM_PLAYER = 0x6B508
#: Fallout 4's opening quests besides MQ101: SanctuaryHills, Radio, TVStation, PlayerComments, Vault111.
OPENING_QUESTS = (0xC3309, 0xBA4F3, 0xBA4F2, 0xF03D6, 0xD34DC)
#: Fallout 4's PlayerSleepQuest, whose Well Rested the source game's own bed script (PlayerBedSCRIPT) gives instead.
SLEEP_BONUS = 0x1C53CB
SITE, SCRIPT, PLAYER = 'FNV new game quest', 'F3NV_NewGame', 0x14
#: The quest's Player alias (its only one, forced to the player) and its script, which traces player hits on load.
PLAYER_ALIAS, ALIAS_SCRIPT = 0, 'F3NV_NewGamePlayer'
#: The source game's player base record.
PLAYER_BASE = 0x7
#: The stages run by hand after a coc: Fallout 4's opening and character creation (5), the source game at once (10).
OPEN_BY_HAND, START_BY_HAND = 5, 10
#: Their fragment script.
FRAGMENTS = 'F3NV_NewGameStart'


def build(builder, export_dir: Path, quests: dict) -> None:
    """Write the new game quest when the source game's opening quest is in `quests` {EditorID: FO4 FormID}."""
    quest, stage = START.get(plugin_name(export_dir), (None, 0))
    if quest not in quests:
        return
    fid = builder.writer.derive_formid(SITE, plugin_name(export_dir))
    props = {'MQ101': MQ101, 'MQ102': MQ102, 'TimeScale': TIME_SCALE, 'StartQuest': quests[quest],
             'CharGenCameraImod': CAMERA_IMOD, 'CharGenMirrorImod': MIRROR_IMOD,
             'AnimArchetypePlayer': ANIM_PLAYER, 'SleepBonus': SLEEP_BONUS, 'SkillGates': builder.perks.gates,
             'CombatRules': builder.combat.fid, **builder.combat.damage_rules[0],
             'CarryWeight': FALLOUT4_ACTOR_VALUE_IDS['CarryWeight'], 'Health': builder.hardcore.health,
             **({'Hardcore': builder.hardcore.on} if builder.hardcore.on else {})}
    end, end_quest, end_stage = OPENING_END[plugin_name(export_dir)]
    props.update({'OpeningEnd': builder.ref_ids[end]} if end in builder.ref_ids else {})
    props.update({'OpeningEndQuest': quests[end_quest]} if end_quest in quests else {})
    rules = PlayerRules(builder, export_dir, builder.combat.settings).write()
    props.update({'PlayerRules': rules} if rules else {})
    props['AttackSpeed'] = attack_speed_base(builder)
    cap_forms, cap_values = builder.leveling.properties()
    props.update(cap_forms)
    movie = intro_movie(export_dir)
    values = {'OpeningQuests': ('objects', list(OPENING_QUESTS)), 'StartStage': ('int', stage),
              'OpeningEndStage': ('int', end_stage), 'SourceTimeScale': ('float', time_scale(export_dir)),
              **({'IntroMovie': ('string', movie)} if movie else {}),
              'Special': ('objects', [FALLOUT4_ACTOR_VALUE_IDS[s] for s in SPECIAL]),
              'Limbs': ('objects', builder.hardcore.limbs),
              'SpecialStart': ('floats', start_special(export_dir)), **builder.combat.damage_rules[1], **cap_values,
              **({'Stations': ('objects', builder.radio.programs)} if builder.radio.programs else {})}
    stages = [OPEN_BY_HAND, START_BY_HAND]
    vmad = quest_fragments(FRAGMENTS, [(s, 0, f'Fragment_Stage_{s:04d}_Item_00') for s in stages],
                           aliases=[(PLAYER_ALIAS, fid, [(ALIAS_SCRIPT, {}, {})])], scripts=[(SCRIPT, props, values)])
    builder.writer.add_record('QUST', R.pack_qust(fid, 'FNV_NewGame', '', 0, stages, 'Player', PLAYER, vmad))
    builder.scripts.used.append(FRAGMENTS)
    builder.counts['QUST (new game)'] += 1


def player_edits(builder, export_dir: Path) -> None:
    """In a build with masters, the player's ability again and the health gap scripts read, held as the plugin's
    edit when its settings or its player record change them.
    See: docs/fork/fo4_plugin_layout.md#mod-settings
    """
    reached = changed(builder, lambda s: PlayerRules(builder, export_dir, s).values())
    if not builder.built or not (reached or any(int(r['FormID'], 16) == PLAYER_BASE
                                                for r in own_records(export_dir, 'NPC_'))):
        return
    rules = PlayerRules(builder, export_dir, builder.combat.settings)
    builder.held.add(rules.write())
    if builder.writer.from_master(GLOBAL_SITE, HEALTH_GAP) is not None:
        builder.held.add(builder.scripts.global_(HEALTH_GAP, 'f', rules.health()))


def start_special(export_dir: Path) -> list:
    """The source game's player record SPECIAL values, in SPECIAL's order."""
    player = next(r for r in export_records(export_dir, 'NPC_') if int(r['FormID'], 16) == PLAYER_BASE)
    return [float(player[f'DATA.{stat}']) for stat in SPECIAL]
