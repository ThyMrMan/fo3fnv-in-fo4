"""The casino's records in a build: the bank quest, a data quest per FNV casino, Caravan's decks, the menu's art.

FNV's casino (CSNO) becomes a start-game quest running F3NV_CasinoData with
the casino's rules as properties and its earnings and level as script state,
plus a level global dialogue conditions read (GetCasinoWinningStage); an
opponent's Caravan deck (CDCK) becomes a FormList of its cards' MISCs; the
player's owned cards and deck are two empty FormLists the bank fills, as
FNV's two lists on the player. The bank quest (F3NV_Casino) belongs to the
first plugin that writes it; a DLC over it adds its own casinos and decks.
FO3 has no CSNO or CDCK, so nothing is made.

See: docs/fork/fo4_casino_plan.md#records-built
"""

import struct
from pathlib import Path

from fo4_import.base.install import source_walk
from fo4_import.base.support_records import pack_global, pack_script_quest
from fo4_import.base.vmad import quest_fragments
from fo4_import.casino import movie, scene
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.nif.convert_static import fo4_texture, texture_source
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike import records as R
from fo4_import.spike.challenges import counting_quest
from fo4_import.spike.say_topics import CASINO_KEY
from fo4_import.spike.statics import copy_texture
from record_convert.base.plugin_reader import subrecords

#: derive_formid site of the casino's records (key: EditorID).
SITE = 'FNV casino'
QUEST, SCRIPT, PLAYER_SCRIPT, DATA_SCRIPT = 'FNV_Casino', 'F3NV_Casino', 'F3NV_CasinoPlayer', 'F3NV_CasinoData'
#: The property converted scripts reach the bank quest through (command_rows_fallout4).
PROPERTY = 'TES4Casino'
#: The player's Caravan cards: owned (FNV's PlayerCharacter+0x614) and the active deck (+0x618).
OWNED, DECK = 'F3NV_CaravanOwned', 'F3NV_CaravanDeck'
#: Every Caravan card and every Caravan money item, as FormLists (the menu's card table follows CARDS).
CARDS, MONEY = 'F3NV_CaravanCardList', 'F3NV_CaravanMoneyList'
#: Cards per CardTable string and per deck chunk the menu sends (bits 0-29 of an int).
CARD_CHUNK = 30
PLAYER = 0x14
#: CSNO DATA: reshuffle share, blackjack payout, 7 reel stops, decks, max winnings, chip, winnings quest, flags.
CSNO_DATA = struct.Struct('<ff7IIIIII')
STAYS_ON_SOFT_17 = 0x1
#: FalloutNV.exe's texts (GOG exe, engine_extract --settings), by the bank's property; a GMST overrides.
TEXTS = {
    'BannedText': ('sGamblingBannedText', 'You have been banned from gambling at this casino.'),
    'BrokeText': ('sGamblingBrokeText', 'You must purchase chips before you can play this game.'),
    'MinWinText': ('sGamblingMinWinText', 'You have not won enough at this casino to play this game.'),
    'CardCountText': ('sCardCountText', 'You must have at least 30 cards to play Caravan.'),
    'TimeLeftText': ('sAntiCheatTimeRemainingText', 'Time Remaining: '),
}
#: Per game (1 blackjack, 2 roulette, 3 slots): its anti-cheat text.
ANTI_CHEAT = (('sBlackjackAntiCheatText',
               'The dealer is taking a minute to swap out the decks as an anti-cheating measure.'),
              ('sRouletteAntiCheatText',
               'The croupier is taking a minute to check the wheel for bias as an anti-cheating measure.'),
              ('sSlotAntiCheatText',
               'This machine appears to be taking a minute to reset itself as an anti-cheating measure.'))
#: The slot screen's texts in SlotsScreen.as's order: (FNV setting, FalloutNV.exe's default).
SLOT_TEXTS = (('sSpinText', 'Spin'), ('sBetMax', 'Bet Max'), ('sChipCountText', 'Chips: '),
              ('sCurrentBetText', 'Current Bet: '), ('sCasinoEarningsText', 'Earnings: '),
              ('sPayoutListText', 'Payout List'), ('sExit', 'Exit'), ('sYouWin', 'You win'), ('sYouLose', 'You lose'),
              ('sLuckyWinText', 'You feel lucky. You win'), ('sUnluckyLoseText', 'You feel unlucky. You lose'),
              ('sCasinoChipText', 'chip'), ('sPluralPlain', 's'))
#: The roulette screen's texts in RouletteScreen.as's order (RouletteMenu's buttons, spot names and results).
ROULETTE_TEXTS = (('sPlaceBetText', 'Place Bet'), ('sRemoveBetText', 'Remove Bet'), ('sFinsihBetText', 'Finish Bet'),
                  ('sIncreaseBetText', 'Increase Bet'), ('sDecreaseBetText', 'Decrease Bet'), ('sExit', 'Exit'),
                  ('sChipCountText', 'Chips: '), ('sCurrentBetText', 'Current Bet: '), ('sTotalBetText', 'Total Bet: '),
                  ('sCasinoEarningsText', 'Earnings: '), ('sBetText', 'Bet'), ('sPayoutText', 'Payout'),
                  ('sYouWin', 'You win'), ('sLuckyWinText', 'You feel lucky. You win'), ('sYouLose', 'You lose'),
                  ('sYouBreakEvenText', 'You break even'), ('sCasinoChipText', 'chip'), ('sPlural', '(s)'),
                  ('sFirstDozenText', 'First Dozen'), ('sSecondDozenText', '2nd Dozen'),
                  ('sThirdDozenText', '3rd Dozen'), ('sEvenText', 'Even'), ('sRedText', 'Red'),
                  ('sBlacktext', 'Black'), ('sOddtext', 'Odd'), ('sTwoToOneText', '2 to 1'))
#: The blackjack screen's texts in BlackjackScreen.as's order (BlackjackMenu's buttons, labels and results).
BLACKJACK_TEXTS = (('sDealText', 'Deal'), ('sIncreaseBetText', 'Increase Bet'), ('sDecreaseBetText', 'Decrease Bet'),
                   ('sBetMax', 'Bet Max'), ('sExit', 'Exit'), ('sHitText', 'Hit'), ('sDoubleDownText', 'Double Down'),
                   ('sSplitText', 'Split'), ('sSwitchHandsText', 'Switch Hands'), ('sSurrenderText', 'Surrender'),
                   ('sStayText', 'Stay'), ('sChipCountText', 'Chips: '), ('sCurrentBetText', 'Current Bet: '),
                   ('sCasinoEarningsText', 'Earnings: '), ('sYouWin', 'You win'),
                   ('sLuckyWinText', 'You feel lucky. You win'), ('sYouLose', 'You lose'),
                   ('sUnluckyLoseText', 'You feel unlucky. You lose'), ('sYouBreakEvenText', 'You break even'),
                   ('sCasinoChipText', 'chip'), ('sPlural', '(s)'))
#: The Caravan screens' texts in CaravanScreen.as's order: FNV's settings, or its menu XML's strings ('').
CARAVAN_TEXTS = (('sPlayCaravanText', 'Play Caravan'), ('sTotalFundsText', 'Total Funds: '),
                 ('sCurrentAnteText', 'Current Ante: '), ('', 'Your Current Ante: '), ('sAntePotText', 'Ante Pot: '),
                 ('sAutoMatchText', 'Auto-Match'), ('sRaiseText', 'Raise'), ('sAccept', 'Accept'), ('sExit', 'Exit'),
                 ('sCaravanDeckText', 'Caravan Deck'), ('sAllCardsText', 'All Cards'),
                 ('sCardsInDeckText', 'Cards in Deck: '), ('sTotalCardsText', 'Total Cards: '), ('', 'Add'),
                 ('', 'Remove'), ('', 'Randomize'), ('sPlaceCardText', 'Place Card'),
                 ('sDiscardCardText', 'Discard Card'), ('', 'Discard Caravan'), ('sForfeitGameText', 'Forfeit Game'),
                 ('sQuitCaravanText', 'If you quit now, you will forfeit the money wagered. Are you sure you wish '
                                      'to forfeit this match?'),
                 ('sYes', 'Yes'), ('sNo', 'No'), ('sCaravanYouWinText', 'You win!'),
                 ('sCaravanYouLoseText', 'You Lose!'), ('sCaravanWinningsText', 'Winnings to Date: '),
                 ('sCaravanLossesText', 'Losses to Date: '), ('sCaravanWinLossText', 'Win/Loss Totals: '),
                 ('sCaravanBiggestAnteText', 'Biggest Ante Pot Won: '),
                 ('sCaravanPressAnyKeyText', 'Press Any Button to Continue'), ('sSelectCardText', 'Select Card'))
#: Lucky Horseshoes' screen texts in HorseshoesScreen.as's order (FNV's settings, else the dialogue's words).
HORSESHOES_TEXTS = (('', 'Lucky Horseshoes'), ('', 'Draw'), ('', 'Hold'), ('', 'Play Again'), ('sExit', 'Exit'),
                    ('sYouWin', 'You win'), ('sYouLose', 'You lose'), ('', 'Lucky Horseshoes!'), ('', 'You'))
#: FNV's Lucky Horseshoes win reward (INFO 00142831's result script), by the bank's property: FNV EditorID.
HORSESHOES_REWARDS = {'HorseshoesStar': 'NVStarBottleCap', 'HorseshoesCards': 'RandomCaravanBaseCards',
                      'HorseshoesCaps': 'CapsChange100'}
#: Card face suits in FNV's load order (hearts, clubs, diamonds, spades).
SUITS = 'hcds'
#: FNV's anti-cheat wait after a load (iAntiCheatDuration, seconds).
ANTI_CHEAT_SECONDS = ('iAntiCheatDuration', 60)
#: Phase 0's test image: a card face the spike screen mounts (FNV path; staged under Textures/fnv).
SPIKE_TEXTURE = 'textures\\terminals\\nv_playingcards\\deckt\\cardt_c01.dds'
#: The level-up image spike's images beside it (staged by level_up_icons): DXT3, DXT5, and DXT3 with a space.
SPIKE_LEVEL_UP = ('textures\\interface\\icons\\stats\\skills_barter.dds',
                  'textures\\interface\\icons\\pipboyimages\\perks\\perk_action_girl.dds',
                  'textures\\interface\\icons\\pipboyimages\\perks\\perk_action boy.dds')


def _text(subs: list, tag: bytes) -> list:
    """Every `tag` subrecord's zero-terminated text."""
    return [data.rstrip(b'\0').decode('cp1252') for got, data in subs if got == tag]


def casino_fields(subs: list) -> dict:
    """An FNV CSNO's subrecords as its rules, chip and quest (FNV FormIDs), and art: slot symbols (ICON, wild
    last) and deck backs (ICO2)."""
    data = CSNO_DATA.unpack(dict(subs)[b'DATA'][:CSNO_DATA.size])
    return {'name': (_text(subs, b'FULL') or [''])[0], 'share': data[0], 'payout': data[1], 'stops': list(data[2:9]),
            'decks': data[9], 'max': data[10], 'chip': data[11], 'quest': data[12],
            'soft17_stays': bool(data[13] & STAYS_ON_SOFT_17), 'symbols': _text(subs, b'ICON'),
            'backs': _text(subs, b'ICO2')}


def deck_cards(subs: list) -> list:
    """An FNV CDCK's card FormIDs (CARD), in order (its DATA count is unreliable)."""
    return [struct.unpack('<I', data)[0] for got, data in subs if got == b'CARD']


def card_textures(subs: list) -> list:
    """An FNV CCRD's face and back textures (TX00, TX01)."""
    return _text(subs, b'TX00') + _text(subs, b'TX01')


def face_textures(back: str) -> list:
    """A deck's 52 card faces from its back's path, as FNV loads them.
    See: docs/fork/fo4_casino_plan.md#blackjack-built
    """
    stem = back[:back.rfind('_') + 1]
    return [f'{stem}{suit}{(rank + 1) % 13 + 1:02d}.dds' for suit in SUITS for rank in range(13)]


def card_entry(subs: list) -> str:
    """A CCRD as "suit,value,face,back" (INTV, INTV, TX00, TX01)."""
    suit, value = (struct.unpack('<I', data)[0] for got, data in subs if got == b'INTV')
    face, back = (fo4_path(t) for t in card_textures(subs))
    return f'{suit},{value},{face},{back}'


def card_table(entries: list) -> list:
    """The entries joined by "|", CARD_CHUNK to a string."""
    return ['|'.join(entries[i:i + CARD_CHUNK]) for i in range(0, len(entries), CARD_CHUNK)]


def fo4_path(fnv_texture: str) -> str:
    """An FNV texture as the menu names it: its path under Textures, slashed."""
    return fo4_texture(fnv_texture).replace('\\', '/')


def texts(export_dir: Path) -> dict:
    """The bank's text and number properties: TEXTS, the anti-cheat texts and wait, the slot and roulette screens'
    texts; FalloutNV.esm's GMST over the engine's default."""
    gmst = {r.get('EditorID'): r.get('DATA.Value') for r in export_records(export_dir, 'GMST')}
    values = {prop: ('string', gmst.get(name) or default) for prop, (name, default) in TEXTS.items()}
    for prop, table in (('AntiCheatTexts', ANTI_CHEAT), ('SlotTexts', SLOT_TEXTS), ('RouletteTexts', ROULETTE_TEXTS),
                        ('BlackjackTexts', BLACKJACK_TEXTS), ('CaravanTexts', CARAVAN_TEXTS),
                        ('HorseshoesTexts', HORSESHOES_TEXTS)):
        values[prop] = ('strings', [gmst.get(name) or default for name, default in table])
    values['AntiCheatSeconds'] = ('float', float(gmst.get(ANTI_CHEAT_SECONDS[0]) or ANTI_CHEAT_SECONDS[1]))
    return values


class Casino:
    """The build's casino: `quest` is the bank quest's FormID, None without casino or Caravan records."""

    def __init__(self, builder, export_dir: Path):
        """Read the source's CSNO, CDCK and CCRD; derive every FormID the casino writes."""
        self.builder, self.export_dir = builder, export_dir
        self.records = {sig: [(rec.form_id, subrecords(rec.body)) for rec, _ in source_walk(sig)]
                        for sig in (b'CSNO', b'CDCK', b'CCRD', b'CMNY')}
        self.edids = {fid: (_text(subs, b'EDID') or [f'{fid:08X}'])[0]
                      for sig in (b'CSNO', b'CDCK') for fid, subs in self.records[sig]}
        self.quests = self._forms(b'CSNO', '')
        self.levels = self._forms(b'CSNO', 'Level')
        self.decks = self._forms(b'CDCK', '')
        self.quest = self._form(not builder.built, QUEST) if self.quests or self.decks else None

    def _form(self, owned: bool, key: str) -> 'int | None':
        """`key`'s FormID: derived if `owned`, else the master's (None: no master's)."""
        writer = self.builder.writer
        return writer.derive_formid(SITE, key) if owned else writer.from_master(SITE, key)

    def _forms(self, sig: bytes, suffix: str) -> dict:
        """{source FormID: form} of `sig` records' EditorID + `suffix` (_form).
        See: docs/fork/fo4_casino_plan.md#records-built
        """
        own = self.builder.ids.is_own
        found = {fid: self._form(own(fid), self.edids[fid] + suffix) for fid, _ in self.records[sig]}
        return {fid: form for fid, form in found.items() if form is not None}

    def named(self) -> dict:
        """{property: form} for converted scripts: PROPERTY the bank quest, each casino's and deck's FNV EditorID
        its data quest or FormList; {} without a casino."""
        if self.quest is None:
            return {}
        forms = {**self.quests, **self.decks}
        return {PROPERTY: self.quest, **{self.edids[fid]: form for fid, form in forms.items()}}

    def form_map(self) -> dict:
        """FNV casinos and decks to their forms; (CASINO_KEY, casino) to its level."""
        return {**self.quests, **self.decks, **{(CASINO_KEY, fid): glob for fid, glob in self.levels.items()}}

    def mine(self, fid: 'int | None') -> bool:
        """Whether FormID `fid` is this plugin's to write (no master already has it)."""
        return fid is not None and fid >> 24 == self.builder.writer.own_index

    def write(self, data_dir: Path) -> None:
        """Write the bank quest, the casinos' data quests and globals, the decks, and stage the art and movie."""
        if self.quest is None:
            return
        for fid, subs in self.records[b'CSNO']:
            if self.mine(self.quests.get(fid)):
                self._casino(fid, casino_fields(subs))
        for fid, subs in self.records[b'CDCK']:
            if self.mine(self.decks.get(fid)):
                self._deck(fid, deck_cards(subs))
        self.builder.scripts.used += [DATA_SCRIPT] if DATA_SCRIPT not in self.builder.scripts.used else []
        self.builder.counts['casino textures staged'] = self._textures(data_dir)
        if self.mine(self.quest):
            self._bank(data_dir)

    def _casino(self, fid: int, fields: dict) -> None:
        """Casino `fid`'s data quest running DATA_SCRIPT, and its level global (both its own plugin's)."""
        quest, level, edid = self.quests[fid], self.levels[fid], self.edids[fid]
        chip, winnings = self.builder.items.item(fields['chip']), self.builder.forms.get(fields['quest'])
        objects = {k: v for k, v in (('Chip', chip), ('WinningsQuest', winnings), ('LevelGlobal', level)) if v}
        values = {'CasinoName': ('string', fields['name']), 'Decks': ('int', fields['decks']),
                  'ReshuffleShare': ('float', fields['share']), 'Payout': ('float', fields['payout']),
                  'DealerStaysOnSoft17': ('bool', fields['soft17_stays']), 'ReelStops': ('ints', fields['stops']),
                  'MaxWinnings': ('int', fields['max']), 'Symbols': ('strings', [fo4_path(t) for t in fields['symbols']]),
                  'CardBacks': ('strings', [fo4_path(t) for t in fields['backs']])}
        self.builder.writer.add_record('GLOB', pack_global(level, f'FNV_{edid}Level'))
        vmad = quest_fragments('', [], scripts=[(DATA_SCRIPT, objects, values)])
        self.builder.writer.add_record('QUST', pack_script_quest(quest, f'FNV_{edid}', vmad))
        self.builder.counts['casino data quests'] += 1
        self.builder.counts['casino without its chip or winnings quest'] += len(objects) < 3

    def _deck(self, fid: int, cards: list) -> None:
        """Deck `fid` as a FormList of its cards' MISCs (its own plugin's)."""
        made = [self.builder.items.item(card) for card in cards]
        self.builder.writer.add_record('FLST', R.pack_flst(self.decks[fid], f'FNV_{self.edids[fid]}',
                                                           [m for m in made if m]))
        self.builder.counts['Caravan decks'] += 1
        self.builder.counts['Caravan deck cards left out'] += made.count(None)

    def _bank(self, data_dir: Path) -> None:
        """The bank quest: F3NV_Casino with the texts, the player's two card lists and Lucky Horseshoes' rewards, its
        player alias; the spike's card face, the menu movie and our menus' translation files."""
        writer, own = self.builder.writer, self.builder.writer.derive_formid
        lists = {'Owned': own(SITE, OWNED), 'Deck': own(SITE, DECK)}
        for name, fid in zip((OWNED, DECK), lists.values()):
            writer.add_record('FLST', R.pack_flst(fid, name, []))
        cards = self._caravan_lists(lists)
        rewards = {prop: self.builder.items.by_name(edid) for prop, edid in HORSESHOES_REWARDS.items()}
        lists.update({prop: form for prop, form in rewards.items() if form}, Challenges=counting_quest(writer))
        table = scene.scene_text(self.export_dir, scene.TEST_MODELS, scene.TEST_HIDDEN, data_dir)
        self.builder.counts['casino test scene'] = int(bool(table))
        values ={**texts(self.export_dir), 'SpikeImages': ('strings', [fo4_path(t) for t in (SPIKE_TEXTURE, *SPIKE_LEVEL_UP)]),
                  'CardTable': ('strings', card_table(cards)), 'TestScene': ('string', table)}
        vmad = quest_fragments('', [], aliases=[(0, self.quest, [(PLAYER_SCRIPT, {}, {})])],
                               scripts=[(SCRIPT, lists, values)])
        writer.add_record('QUST', R.pack_qust(self.quest, QUEST, '', 0, [], 'Player', PLAYER, vmad))
        self.builder.scripts.used += [s for s in (SCRIPT, PLAYER_SCRIPT) if s not in self.builder.scripts.used]
        installed = movie.install(data_dir)
        self.builder.counts['casino menu movie installed'] = installed
        self.builder.counts['casino menu movie missing (no Flex SDK)'] = 1 - installed

    def _caravan_lists(self, objects: dict) -> list:
        """The FormLists of every Caravan card (by source FormID) and money item, and the Barter actor value, into
        `objects`; the card table's entries in the card list's order."""
        made = [(self.builder.items.item(fid), subs) for fid, subs in sorted(self.records[b'CCRD'])]
        money = [self.builder.items.item(fid) for fid, _ in sorted(self.records[b'CMNY'])]
        for key, name, forms in (('CaravanCards', CARDS, [f for f, _ in made if f]),
                                 ('CaravanMoney', MONEY, [f for f in money if f])):
            objects[key] = self.builder.writer.derive_formid(SITE, name)
            self.builder.writer.add_record('FLST', R.pack_flst(objects[key], name, forms))
        barter = actor_value_form('Barter', self.builder.perks.helper_index)
        objects.update({'Barter': barter} if barter else {})
        self.builder.counts['Caravan cards'] = sum(1 for f, _ in made if f)
        return [card_entry(subs) for f, subs in made if f]

    def _textures(self, data_dir: Path) -> int:
        """Stage every texture the casinos and cards name (slot symbols, deck backs and their blackjack faces,
        Caravan card faces), and the spike's; how many the export has (one missing is counted)."""
        backs = [t for _, subs in self.records[b'CSNO'] for t in _text(subs, b'ICO2')]
        named = [t for _, subs in self.records[b'CSNO'] for t in _text(subs, b'ICON')] + backs
        named += [face for back in set(backs) for face in face_textures(back)]
        paths = {SPIKE_TEXTURE} | {texture_source(t) for t in named}
        paths |= {texture_source(t) for _, subs in self.records[b'CCRD'] for t in card_textures(subs)}
        found = [p for p in sorted(paths) if export_file(self.export_dir, p.replace('\\', '/')).is_file()]
        for path in found:
            copy_texture(self.export_dir, data_dir, path)
        self.builder.counts['casino texture missing from the export'] = len(paths) - len(found)
        return len(found)
