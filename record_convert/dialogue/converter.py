"""Which kind a source dialogue topic is, and which topics never reach the player."""

from .say_topics import SAY_TOPIC_DISPOSITIONS
from ..base.text_reader import get_formid, get_int, get_str


DIAL_TYPE_CONVERSATION = 1
DIAL_TYPE_COMBAT = 2
DIAL_TYPE_PERSUASION = 3
DIAL_TYPE_DETECTION = 4
DIAL_TYPE_SERVICE = 5
DIAL_TYPE_MISC = 6


# ===========================================================================
# QUST conversion
# ===========================================================================


""" TES4 CTDA function indices used when resolving quest-target stage gates. """


# ===========================================================================
# DIAL topic classification (Type -> Category/Subtype/SNAM, bark detection)
# ===========================================================================

#: Reserved EditorID -> (subtype, SNAM, category). See: docs/commentary/record_convert_dialogue.md#snam-decides-the-subtype
_EDID_SUBTYPE = {
    'GREETING':       (73, b'HELO', 7),
    'HELLO':          (73, b'HELO', 7),
    'GOODBYE':        (72, b'GBYE', 7),
    'IDLE':           (88, b'IDLE', 7),
    'Idle':           (88, b'IDLE', 7),
    'IdleChatter':    (88, b'IDLE', 7),
    'Attack':         (20, b'ATCK', 3),
    'PowerAttack':    (21, b'POAT', 3),
    'Hit':            (23, b'HIT_', 3),
    'Block':          (29, b'BLOC', 3),
    'Bash':           (22, b'BASH', 3),
    'Flee':           (24, b'FLEE', 3),
    'Bleedout':       (25, b'BLED', 3),
    'Yield':          (24, b'FLEE', 3),   # nearest combat de-escalation bark
    'Steal':          (32, b'STEA', 3),
    'Assault':        (36, b'ASSA', 3),
    'Murder':         (37, b'MURD', 3),
    'Trespass':       (43, b'TRES', 3),
    'NoticeCorpse':   (70, b'NOTI', 7),
    'Corpse':         (70, b'NOTI', 7),
    'TimeToGo':       (71, b'TITG', 7),
    'ObserveCombat':  (69, b'OBCO', 7),
    # Detection (category 5)
    'NoticedSomething': (51, b'NOTA', 5),
    'Noticed':        (51, b'NOTA', 5),
    'Seen':           (51, b'NOTA', 5),
    'Lost':           (57, b'LOTN', 5),
    'Unseen':         (57, b'LOTN', 5),
    # Oblivion NPC-to-NPC conversation system topics — never player-selectable
    'AnswerStatus':   (88, b'IDLE', 7),
    'TRANSITION':     (88, b'IDLE', 7),
}

# NOTE on NPC-addressed HELLO lines: an Oblivion HELLO INFO whose
# `GetIsID(<npc>)[Target]` names another NPC is the opening line of an
# engine-scheduled NPC-to-NPC conversation, which Skyrim cannot run (HELO is
# only ever evaluated against the player, and ACAC — tried 2026-08-07 — is the
# "ActorCollidewithActor" bump bark, not a conversation channel).  The
# quest-advancing chains are restored by npc_conversations.py: their heads are
# reparented onto synthesized hidden topics and replayed by a generated driver
# quest.  Heads left behind here stay in HELO, where their target condition
# can never pass — dead weight, equivalent to the deliberate NPC-to-NPC drop.

# Subtypes that are barks (situational, not player-selectable, no DLBR/no BNAM).
_BARK_SUBTYPES = frozenset(
    sub for (sub, _snam, _cat) in _EDID_SUBTYPE.values() if sub != 0
)

# DIAL topics to skip entirely (mechanics with no Skyrim equivalent, or test data)
_SKIP_TYPES = frozenset({DIAL_TYPE_PERSUASION, DIAL_TYPE_SERVICE})
_SKIP_EDIDS = frozenset({
    'CreatureResponses', 'SECreatureResponses', 'TamrielGateResponses', 'ANY',
    # InfoRefusal (DATA.Type 6 Misc, not a Type-3 persuasion topic so not caught
    # by _SKIP_TYPES) is the persuasion/disposition refusal line ("That's
    # privileged information. I'm sorry."). Skyrim has no persuasion mechanic to
    # trigger it, and it is conditionless under the always-running Generic quest,
    # so as an IDLE bark it fired as EVERY NPC's walk-past line. No equivalent.
    'InfoRefusal',
    # Oblivion's EMOTION-RESPONSE channels. These are not topics the player ever
    # picks: Oblivion's engine selects one after a player line to voice the
    # NPC's reaction to it (an angry reply gets AngerReceive, a question gets
    # QuestionGeneral, and so on). Skyrim has no such channel -- its engine
    # picks a response only through a topic the player selected, so there is
    # nothing to route these to. Converted, they became reachable TOPICS: the
    # emulator showed Varel Morvayn with 11 of them ("SadGeneral",
    # "FearGeneral", "AngerReceive", ...) hanging off his greeting, which is
    # both wrong and player-visible nonsense.
    #
    # Deliberately listed by name rather than by their contiguous FormID block
    # 0002410E..0002411C: CharGenEmperor (00024119) sits inside that range and
    # is a real main-quest conversation that must still convert.
    #
    # Rumors (INFOGENERAL) is NOT here on purpose -- it is the one Oblivion
    # conversation channel Skyrim does have (subtype 2 RUMO, special-cased by
    # the engine at 0x595454), so it converts as a normal topic.
    'SadGeneral', 'QuestionGeneral', 'FearGeneral', 'AngerReceive',
    'HappyReceive', 'SurpriseReceive', 'FollowupNegative', 'FollowupPositive',
    'AnswerNegative', 'AnswerPositive', 'AnswerStatus', 'NeutralReceive',
    'Question',
})

#: Engine-fixed raw DIAL FormID -> (service kind, player prompt used as the DIAL FULL).
SERVICE_MENU_TOPICS = {
    0x0000010F: ('barter', 'What have you got for sale?'),
    0x00000113: ('training', 'I would like some training.'),
}


def service_menu_entry(rec: dict) -> tuple:
    """(kind, prompt) for the two Service topics that open a menu, else ('', '').

    See: docs/commentary/record_convert_dialogue.md#service-topics-by-formid
    """
    if get_int(rec, 'DATA.Type') != DIAL_TYPE_SERVICE:
        return ('', '')
    return SERVICE_MENU_TOPICS.get(int(get_str(rec, 'FormID', '0'), 16),
                                   ('', ''))


def service_menu_kind(rec: dict) -> str:
    """'barter' / 'training' for the two convertible Service topics, else ''."""
    return service_menu_entry(rec)[0]


#: Type-1 topics that are NOT NPC-to-NPC chatter, so they survive the drop.
CONV_KEEP_EDIDS = frozenset({
    # Oblivion's one conversation channel Skyrim also has: subtype RUMO, a real
    # player-selectable topic. Converts correctly already.
    'INFOGENERAL',
    # Engine bark channels that happen to carry DIAL Type 1 (see _EDID_SUBTYPE):
    # HELLO is the genuine ambient greeting, GOODBYE a real Skyrim subtype.
    'HELLO', 'GOODBYE',
    # Bark/idle channels routed by _EDID_SUBTYPE rather than by DATA.Type.
    'IdleChatter',
})


def is_npc_to_npc_conversation(rec: dict) -> bool:
    """True for an Oblivion Type-1 topic that is pure NPC-to-NPC chatter.

    The `*NQDResponses` / `*RumorResponses` / interrogation families,
    never player-selectable in Oblivion and dropped here.

    🛑 A script-driven Type-1 topic is NOT dropped: 293 of 535 are
    spoken by a real `Say`/`SayTo`/`StartConversation` call, including
    every CharGen topic.  `_SAY_TOPIC_DISPOSITIONS` is filled before the
    first skip test so this check can see them.

    See: docs/commentary/record_convert_dialogue.md#script-driven-type-1-topics
    """
    if get_int(rec, 'DATA.Type') != DIAL_TYPE_CONVERSATION:
        return False
    if get_str(rec, 'EditorID', '') in CONV_KEEP_EDIDS:
        return False
    if not SAY_TOPIC_DISPOSITIONS:
        # Fail SAFE, never silently. An empty map means the caller reached a
        # skip test before the say-driven scan ran (dialog_unlocks does: its
        # build_unlock_plan runs long before build_dialog_groups), and treating
        # that as "nothing is script-driven" would drop all 293 scripted topics
        # including CharGen. Keep the topic instead — build_dialog_groups makes
        # the real decision later, with the map populated.
        return False
    return (get_formid(rec, 'FormID') & 0xFFFFFF) not in SAY_TOPIC_DISPOSITIONS


def should_skip_dial(rec: dict) -> bool:
    dtype = get_int(rec, 'DATA.Type')
    if dtype in _SKIP_TYPES and not service_menu_kind(rec):
        return True
    edid = get_str(rec, 'EditorID', '')
    if edid in _SKIP_EDIDS:
        return True
    if edid.startswith('Test') or edid.startswith('MarkNTest'):
        return True
    if is_npc_to_npc_conversation(rec):
        return True
    return False


def classify_topic(edid: str, dtype: int):
    """Return (category, subtype, snam_code, is_bark) for a DIAL topic.

    Maps the coarse TES4 Type enum + reserved EditorID onto Skyrim's finer
    Category/Subtype/SNAM, per the skill's dial-info mapping.
    """
    info = _EDID_SUBTYPE.get(edid or '')
    if info:
        subtype, snam, category = info
        return category, subtype, snam, (subtype in _BARK_SUBTYPES)

    # Fall back on the TES4 Type enum (Skyrim subtype/category from real data).
    if dtype == DIAL_TYPE_COMBAT:
        return 3, 20, b'ATCK', True       # Attack (category 3 Combat)
    if dtype == DIAL_TYPE_DETECTION:
        return 5, 51, b'NOTA', True       # Notice Alert (category 5 Detection)
    if dtype == DIAL_TYPE_MISC:
        return 7, 88, b'IDLE', True       # Idle (category 7 Misc)
    # Type 0 Topic, 1 Conversation, 3 Persuasion (if not skipped) -> Custom topic
    return 0, 0, b'CUST', False
