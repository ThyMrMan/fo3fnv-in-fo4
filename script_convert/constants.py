"""Constant lookup tables for TES4→Papyrus script conversion."""

import hashlib
import re

from asset_convert.game_paths import current_namespace
from script_convert.constants_falloutnv import FALLOUT_ACTOR_VALUE_MAP, FALLOUT_ATTRIBUTES

# ===========================================================================
# Constants
# ===========================================================================

#: TES4 player-base script rides a QUST alias. See: docs/commentary/script_convert.md#player-base-script-needs-quest-alias
PLAYER_ALIAS_EXTENDS = 'ReferenceAlias'

#: The object's last activator, recorded by OnActivate. See: docs/commentary/script_convert.md#last-activator
LAST_ACTIVATOR_VAR = 'TES4_LastActivator'

#: An OBSE user function's result, set by SetFunctionValue. See: docs/commentary/script_convert.md#set-function-value
UDF_RESULT_VAR = 'TES4_Result'

#: A user function's calling reference, its implicit `Self`. See: docs/commentary/script_convert.md#udf-calling-reference
UDF_CALLER_PARAM = 'akCallingRef'
#: Commands that ask what kind of thing a reference is, or that no actor answers: the script expects more than actors.
KIND_TESTS = frozenset({
    'gettype', 'getobjecttype', 'isactor', 'getisitem', 'isloaddoor', 'getteleportdoor', 'getlinkeddoor', 'getopenstate',
    'getlocked', 'getlocklevel'})

#: TES4 misc-stat index (xEdit wbMiscStatEnum) -> Skyrim QueryStat name; '' = Skyrim tracks none.
TES4_MISC_STAT_NAMES = (
    'Days Jailed', 'Days Passed', 'Skill Increases', 'Training Sessions',
    'Largest Bounty', 'Creatures Killed', 'People Killed', 'Locations Discovered',
    'Locks Picked', '', 'Souls Trapped', 'Ingredients Eaten',
    'Potions Mixed', '', 'Horses Owned', 'Houses Owned',
    'Stores Invested In', 'Books Read', 'Skill Books Read', '',
    'Hours Slept', 'Hours Waiting', 'Days as a Vampire', '',
    'Necks Bitten', '', 'Diseases Contracted', 'Nirnroots Found',
    'Items Stolen', 'Items Pickpocketed', 'Trespasses', 'Assaults',
    'Murders', 'Horses Stolen',
)

#: FO3/FNV misc stats Fallout 4 tracks under the same name, and under another; it tracks no others.
FALLOUT4_SAME_STATS = (
    'Quests Completed', 'Locations Discovered', 'People Killed', 'Creatures Killed', 'Locks Picked', 'Computers Hacked',
    'Stimpaks Taken', 'Rad-X Taken', 'RadAway Taken', 'Chems Taken', 'Times Addicted', 'Mines Disarmed',
    'Speech Successes', 'Pockets Picked', 'Pants Exploded', 'Sandman Kills', 'Paralyzing Punches', 'Robots Disabled',
    'Corpses Eaten', 'Mysterious Stranger Visits')
FALLOUT4_STAT_NAMES = {'"bobbleheads found"': '"Bobbleheads Collected"',
                       **{f'"{name.lower()}"': f'"{name}"' for name in FALLOUT4_SAME_STATS}}

#: Misc stats Oblivion content writes; its engine keeps the rest. See: docs/commentary/script_convert.md#pc-misc-stat-names
TES4_SCRIPT_OWNED_MISC_STATS = frozenset({14, 15, 16, 19, 27})

from script_convert.reserved_names import papyrus_reserved


# Oblivion type -> Papyrus type mapping
TYPE_MAP = {
    'short': 'Int',
    'long':  'Int',
    'int':   'Int',
    'float': 'Float',
    'ref':   'ObjectReference',
    'reference': 'ObjectReference',
    # OBSE types.  Without these the variable got NO declaration at all and
    # every use was an undefined identifier (HMSfromFloat24h builds its return
    # value in a `string_var sTime`).  Papyrus String is the direct equivalent;
    # array_var has none, so it falls back to a String the script can at least
    # declare and assign.
    'string_var': 'String',
    'array_var':  'String',
}

#: TES4's attributes, which Skyrim lacks; converted scripts read and write them through TES4Polyfill.
TES4_ATTRIBUTES = frozenset({
    'strength', 'intelligence', 'willpower', 'agility',
    'speed', 'endurance', 'personality', 'luck',
})

#: The attribute a no-rules actor reads, above every TES4 threshold: the player's Speed walk baseline.
ATTRIBUTE_STUB_VALUE = '100.0'

#: Papyrus AV native -> the TES4Polyfill function that reads or writes an attribute instead.
ATTRIBUTE_POLYFILL = {
    'GetActorValue': 'GetTES4ActorValue', 'GetBaseActorValue': 'GetTES4ActorValue',
    'SetActorValue': 'SetTES4ActorValue', 'ForceActorValue': 'SetTES4ActorValue',
    'ModActorValue': 'ModTES4ActorValue',
}

#: Fallout 4 has S.P.E.C.I.A.L. as actor values: a base and a permanent read have their own TES4Polyfill function.
FALLOUT4_STAT_READS = {
    'getbaseactorvalue': 'BaseStat', 'getbaseav': 'BaseStat',
    'getpermanentactorvalue': 'PermanentStat', 'getpermav': 'PermanentStat',
}

ACTOR_VALUE_MAP = {
    'armorer':      'Smithing',
    'athletics':    'Stamina',
    'blade':        'OneHanded',
    'block':        'Block',
    # Blunt is Oblivion's mace/warhammer skill and covers BOTH one- and
    # two-handed blunt weapons; Skyrim splits them. OneHanded matches Blade so
    # a script comparing the two reads one consistent scale, and it is what
    # skyrim_overrides.TES4_SKILL_TO_TES5_INDEX already uses on the record side.
    'blunt':        'OneHanded',
    'handtohand':   'UnarmedDamage',
    'heavyarmor':   'HeavyArmor',
    'alchemy':      'Alchemy',
    'alteration':   'Alteration',
    'conjuration':  'Conjuration',
    'destruction':  'Destruction',
    'illusion':     'Illusion',
    'mysticism':    'Alteration',
    'restoration':  'Restoration',
    # Acrobatics and Athletics have no Skyrim skill at all. Stamina is the
    # athletic-capacity value the engine actually tracks, and matches the
    # 0-100 scale a TES4 skill threshold expects far better than SpeedMult
    # (which sits at ~100 for everyone and made every gate pass).
    'acrobatics':   'Stamina',
    'lightarmor':   'LightArmor',
    'marksman':     'Marksman',
    'mercantile':   'Speechcraft',
    'security':     'Lockpicking',
    'sneak':        'Sneak',
    'speechcraft':  'Speechcraft',
    'health':       'Health',
    'magicka':      'Magicka',
    'fatigue':      'Stamina',
    'encumbrance':  'CarryWeight',
    'invisibility': 'Invisibility',
    'chameleon':    'Invisibility',
    'nighteye':     'NightEye',
    'waterbreathing': 'WaterBreathing',
    'waterwalking': 'WaterWalking',
    'paralysis':    'Paralysis',
    'detectlife':   'DetectLifeRange',
    'blindness':    'Blindness',
    # Skyrim has NO silence actor value — the engine's AV name table (verified
    # against SkyrimSE.exe) runs ...Blindness, WeaponSpeedMult... with nothing
    # between, and 'MuteModifier' (what this used to emit) is not a name the
    # engine knows, so every read returned 0 and every write was rejected.
    # Silence is a spell-supplied condition in Skyrim, not a trackable value;
    # omitting it leaves the AV name unmapped, which is the honest outcome.
    'resistfire':   'FireResist',
    'resistfrost':  'FrostResist',
    'resistshock':  'ElectricResist',
    'resistmagic':  'MagicResist',
    'resistdisease':'DiseaseResist',
    'resistpoison': 'PoisonResist',
    'resistnormalweapons': 'DamageResist',
    'aggression':   'Aggression',
    'confidence':   'Confidence',
    # Energy is an AI trait in BOTH games (TES4 AV 35, TES5 AV 2), not a pool.
    # Mapping it to Magicka aliased an AI personality value onto the actor's
    # spell resource, so a scripted energy change silently drained or refilled
    # magicka instead.
    'energy':       'Energy',
    'responsibility': 'Morality',
}

#: Primary stats Skyrim lacks, TES4's and FO3/FNV's: a read passes any threshold, a write drops.
PRIMARY_STATS = TES4_ATTRIBUTES | FALLOUT_ATTRIBUTES

#: Actor-value command argument -> Skyrim's name; FO3/FNV's renames apply to this argument only.
AV_ARGUMENT_NAMES = {**ACTOR_VALUE_MAP, **FALLOUT_ACTOR_VALUE_MAP}


# TES4 global variables that exist in Skyrim — these need GlobalVariable property access
KNOWN_GLOBALS = {
    'gamehour', 'gamedayspassed', 'gameday', 'gamemonth', 'gameyear',
    'timescale',
}

# Crime bounties used to reconstruct TES4's three per-faction crime booleans
# (GetPCFactionMurder / Attack / Steal) from Skyrim's crime-gold split, which is
# the only part of the system Papyrus can reach.  These are the vanilla CRVA
# amounts: every one of Skyrim.esm's 14 real crime factions uses exactly
# murder=1000, assault=40, and the steal multiplier applies to item value.  The
# importer writes the same numbers into every converted crime faction's CRVA
# (tes5_import/record_types/actors.py), so the two sides must stay in step.
TES4_MURDER_BOUNTY = 1000
TES4_ASSAULT_BOUNTY = 40
TES4_STEAL_BOUNTY = 100


# PAPYRUS function names that return Bool.  Checked against the EMITTED text,
# because a TES4 command whose own name is in no table can still convert into a
# bool call -- `GetDisabled` becomes `TES4Polyfill.GetDisabled(...)` and
# `HasMagicEffect` keeps its name, and both need `== 1` collapsed or Papyrus
# rejects the Bool-vs-Int comparison.
PAPYRUS_BOOL_FUNCTIONS = {
    'isdisabled', 'isenabled', 'isdead', 'isincombat', 'issneaking',
    'isweaponout', 'isswimming', 'isghost', 'isininterior', 'isessential',
    'isguard', 'iskiller', 'isactionref', 'ischildof', 'isindialoguewithplayer',
    'isrunning', 'isinfaction', 'isarrested', 'isbleedingout',
    'isunconscious', 'iscommanded', 'isplayerteammate', 'ishostile',
    'issprinting', 'isonmount', 'isalerted', 'isequipped', 'ismounted',
    'istrespassing', 'isavrecoverydisabled', 'isfurnitureinuse',
    'isflightblocked', 'isinterior', 'islocked',
    'isactor', 'isactorsaioff', 'isplayable', 'isplayable2',
    'getdead', 'getdisabled', 'getlocked', 'getghost', 'getisalerted',
    'getincombat', 'getnobleedoutrecovery', 'getisplayablerace',
    'getcurrentweatherpercent', 'getiscurrentpackage',
    'hasspell', 'hasmagiceffect', 'hasperk', 'haseffectkeyword',
    'haskeyword', 'hasnode', 'haslostoref', 'hasreftype',
    'wornhaskeyword', 'pathtoreference',
    'isdetectedby', 'haslos', 'cansee', 'isridingmount', 'isanimplaying', 'issoundplaying',
    'getdetected', 'ishostiletoactor', 'isweapondrawn', 'ischild', 'isweaponranged', 'actorhaseffect',
    'isalarmed', 'iscompleted', 'isobjectivecompleted', 'ismodloaded',
    'isobjectivedisplayed', 'isobjectivefailed',
}


#: How a call that asks F3NV.dll for a record by name starts (names.cpp).
NAMED_CALL = 'F3NV_Extender.FormNamed('

#: Papyrus types a TES4 form-vs-number comparison can leave behind.  The TES4
#: condition function returned a form and has no Papyrus equivalent, so the
#: literal it is compared against is meaningless.
MISMATCH_TYPES = frozenset({'Package', 'Topic', 'MiscObject', 'Quest'})

#: Base-object types: comparing a REFERENCE to one of these means "is this
#: reference an instance of that object", which in Papyrus is GetBaseObject().
BASE_FORM_TYPES = frozenset({'MiscObject', 'Ingredient', 'Potion', 'Weapon',
                             'Armor', 'Book', 'Key'})

#: Event parameters that carry an ObjectReference.  Nothing DECLARES these, so
#: a type lookup finds nothing and every reference rule would skip them.
EVENT_REF_PARAMS = frozenset({'akactionref', 'akactor', 'aktarget',
                              'aksource', 'akspeaker', 'akcaster'})

#: Papyrus calls returning a non-ObjectReference form; assigned `ref` variables take this type.
_FORM_RETURNING = {
    'getbaseobject': 'Form',
    'getbaseform': 'Form',
    'getformfrommod': 'Form',
    'editoridtoformid': 'Form', 'getrefvariable': 'Form',
    'buildref': 'Form',
    'stringtoref': 'Form',
    'getobjecteffect': 'Form',
    'getsolditeminvref': 'Form',
    'getinventoryobject': 'Form',
    'getntheffectbase': 'Form',
    'getweaponammo': 'Form',
    'getweaponprojectile': 'Form',
    'getprojectilerefweapon': 'Form',
    'listremoventhform': 'Form',
    'listremoventh': 'Form',
    'getnthlevitem': 'Form',
    'llistgetnthform': 'Form',
    'listgetnthform': 'Form',
    'auxiliaryvariablegetref': 'Form',
    'auxvargetref': 'Form',
    'refmaparraygetref': 'Form',
    'refmapgetref': 'Form',
    'refmaparraygetfirst': 'Form',
    'refmapfirst': 'Form',
    'refmaparraygetnext': 'Form',
    'refmapnext': 'Form',
    'getparentworldspace': 'WorldSpace',
    'gpw': 'WorldSpace',
    'getequippedweapon': 'Weapon',
    'getequippedshield': 'Armor',
    'getworncoveringitem': 'Armor',
    'getactorowner': 'ActorBase',
    'getfactionowner': 'Faction',
    'getparentcell': 'Cell',
    'getrace': 'Race',
}

#: Papyrus return type, keyed by PAPYRUS name so aliases resolve via FUNCTION_MAP.
RETURN_TYPES = dict(
    [(n, 'Bool') for n in PAPYRUS_BOOL_FUNCTIONS]

    #: Float reads, under both authored and emitted elapsed-time spellings.
    + [(n, 'Float') for n in (
        'getactorvalue', 'getbaseactorvalue', 'getsecondspassed',
        'clamp', 'getglobaltimemultiplier',
        'getdistance', 'getdistance3d', 'getdistance2d', 'getgamedayspassed', 'getheadingangle', 'getscale', 'getlevel',
        'getwalkspeed', 'getcurrenttime', 'randomfloat', 'getheight',
        'getwidth', 'getlength', 'getvalue', 'getvaluepercentage',
        'scripteffectelapsedseconds', 'tes4_secondspassed',
        'getcurrentrealtime', 'getvariable', 'getwaterimmersionperc', 'getinifloat', 'getnvseversionfull',
        'auxiliaryvariablegetfloat', 'auxvargetflt', 'refmaparraygetfloat', 'refmapgetflt',
        'getminof', 'getmaxof', 'getweight', 'getinvweight', 'getnumericgamesetting',
        'getpluginversion', 'getitemrefcurrenthealth',
        'getinifloat_cached', 'getinifloatordefault', 'getinifloatordefault_cached', 'getinifloatorcreate_cached',
        'fmod', 'dsin', 'dcos', 'dtan', 'dasin', 'dacos', 'datan', 'atan2', 'datan2',
        'sinh', 'cosh', 'tanh', 'dsinh', 'dcosh', 'dtanh', 'log10', 'tonumber', 'sv_tonumeric',
        'getweaponreach', 'getweaponminrange', 'getweaponmaxrange', 'getweaponfirerate',
        'getweaponanimmult', 'getweaponanimattackmult', 'getweaponanimreloadtime',
        'getweaponactionpoints', 'getweaponcritchance', 'getweaponfiredelaymin',
        'getweaponfiredelaymax', 'getweaponsemiautofiredelay', 'getweaponcliprounds',
        'getweaponnumprojectiles', 'getweaponflags1', 'getweaponisautomatic',
        'getweaponhasscope', 'getweaponrumbleleftmotor', 'getweaponrumblerightmotor',
        'getweaponrumbleduration', 'getweaponrumblewavelength', 'getweapontype')]
    + [('get%s%s' % (kind, axis), 'Float')
       for kind in ('position', 'angle') for axis in 'xyz']

    #: Math.psc natives we emit; every one but Ceiling/Floor returns a float.
    + [(n, 'Float') for n in (
        'abs', 'acos', 'asin', 'atan', 'cos', 'pow', 'sin', 'sqrt', 'tan')]

    #: Whole-number reads, plus TES4 names converting to a fixed expression.
    + [(n, 'Int') for n in (
        'getvalueint', 'getcrimegold', 'getitemcount', 'getgoldamount',
        'getlocklevel', 'getdayofweek', 'getdayoftheweek', 'getrandompercent',
        'getrandpercent', 'getpcfame', 'getpcinfamy', 'getinfame',
        'ceiling', 'floor', 'listaddform', 'listgetcount', 'isrefinlist',
        'auxiliaryvariablegetsize', 'auxvarsize', 'auxiliaryvariablegettype', 'auxvartype',
        'auxiliaryvariableerase', 'auxvarerase', 'refmaparraygetsize', 'refmapsize',
        'refmaparraygettype', 'refmapgettype', 'refmaparrayerase', 'refmaperase',
        'setbit', 'clearbit', 'getbit', 'getvaluealt', 'sv_length', 'sv_find',
        'sv_count', 'sv_compare', 'leveledlistremoveform', 'llistremoveform',
        'leveledlistreplaceform', 'llistreplaceform', 'basegetitemcount',
        'baseremoveitem', 'getfactioncombatreaction', 'getcauseofdeath',
        'getmodindex', 'getselfmodindex', 'getmessageflags', 'getrandominrange',
        'logicaland', 'logicalor', 'logicalxor', 'logicalnot', 'leftshift', 'rightshift',
        'chartoascii', 'sv_getchar', 'getarmorar', 'getarmordt', 'getarmoreffectivedr',
        'getarmoreffectivedt', 'getequipmentbipedmask', 'getarmorclass', 'gethealth',
        'listgetformindex', 'listgetsavebakedobjectcount', 'getnumlevitems', 'llistgetcount',
        'llistgetsavebakedcount', 'getnthlevitemlevel', 'llistgetnthlevel',
        'getnthlevitemcount', 'llistgetnthcount', 'getlevitemindexbyform', 'llistgetformindex',
        'getlevitemindexbylevel', 'llistgetlevelindex', 'getchancenone', 'llistgetflags',
        'getflagslow', 'getflagshigh', 'getsourcemodindex', 'gettype', 'getrefcount',
        'getoptionalpatch', 'getnumitems', 'getpcdetectionstate',
        'getitemvalue', 'getcalculateditemvalue')]

    #: String reads.
    + [(n, 'String') for n in (
        'geteditorid', 'getinistring', 'auxiliaryvariablegetstring', 'auxvargetstr',
        'refmaparraygetstring', 'refmapgetstr', 'getname', 'lngetname', 'getformdescription',
        'getstringgamesetting', 'sv_substring', 'sv_slice', 'sv_setslice', 'sv_tolower', 'tolower',
        'sv_toupper', 'toupper', 'sv_percentify', 'getinistring_cached',
        'getinistringordefault', 'getinistringordefault_cached', 'getinistringorcreate_cached',
        'asciitochar', 'numtohex', 'numtohex_old', 'tostring', 'sv_trim',
        'sv_regexsearch', 'sv_regexreplace', 'getformidstring', 'getformidstring2')]

    #: Reference-valued names; the `ak*` event parameters need a downcast.
    + [(n, 'ObjectReference') for n in (
        'getlinkedref', 'getmenutargetref', 'placeatme', 'getparentref', 'placeactoratme', 'getcontainer',
        'getcrosshairref', 'getcrosshairreference', 'getcustommapmarker', 'objectunderreticle', 'getprojectilerefsource',
        'getteleportdoor', 'getlinkeddoor', 'geteditorlocation', 'getiteminslot', 'akactionref', 'aknewcontainer',
        'akoldcontainer', 'akcastref', 'akaggressor', 'akcaster')]
    + [(n, 'Actor') for n in (
        'gettargetactor', 'getcasteractor', 'getactorreference',
        'game.getplayer', 'getplayer', 'getcombattarget', 'getkiller',
        'getlastridden', 'findrandomactorfromref')]

    + list(_FORM_RETURNING.items())
)

#: Commands where TES4 passes the axis as the FIRST ARGUMENT but Papyrus spells
#: it in the NAME: `GetPos Z` is `GetPositionZ()`.  Maps the TES4 spelling to
#: the Papyrus STEM, which the axis letter is appended to -- FUNCTION_MAP has
#: no row for these (they are handled by a dedicated branch that builds the
#: name), so typing them needs the stem stated here.
AXIS_COMMANDS = {
    'getpos': 'getposition',
    'getposition': 'getposition',
    'getstartingpos': 'getposition',
    'getangle': 'getangle',
    'getstartingangle': 'getangle',
}


#: See: docs/commentary/script_convert.md#reads-skyrim-cannot-answer
_FORM_TYPE_TESTS = {
    'isdoor', 'isactivator', 'iscontainer', 'isbook', 'isingredient',
    'islight', 'ismisc', 'iskey', 'isclothing', 'isarmor', 'isweapon',
    'ispotion',
}


# Canonical names for known TES4 globals
_GLOBAL_CANONICAL = {
    'gamehour': 'GameHour', 'gamedayspassed': 'GameDaysPassed',
    'gameday': 'GameDay', 'gamemonth': 'GameMonth', 'gameyear': 'GameYear',
    'timescale': 'TimeScale',
}


_RECORD_TYPE_PAPYRUS = {
    # NPC_/CREA are BASE records (TESNPC), so 'Actor' is technically wrong —
    # the VM type-checks VMAD object properties and an Actor-typed property
    # bound to a base form silently reads None in-game. But TES4 scripts use
    # NPC base EditorIDs in reference contexts pervasively (comparisons,
    # assignments), and a blanket ActorBase typing breaks ~1000 script
    # compilations. Instead, handlers whose TES4 argument is base-semantics
    # (SetEssential) override the individual property to ActorBase; a full fix
    # needs base-aware comparison/assignment emission (GetBaseObject()).
    'QUST': 'Quest', 'NPC_': 'Actor', 'CREA': 'Actor',
    'FACT': 'Faction', 'GLOB': 'GlobalVariable',
    'SPEL': 'Spell', 'ENCH': 'Enchantment', 'MGEF': 'MagicEffect', 'PERK': 'Perk',
    'CELL': 'Cell', 'WRLD': 'WorldSpace', 'PACK': 'Package',
    'SOUN': 'Sound', 'SNDR': 'Sound', 'DIAL': 'Topic', 'RACE': 'Race',
    'MESG': 'Message', 'MSTT': 'Static',
    'FLST': 'FormList', 'KYWD': 'Keyword', 'RCCT': 'Keyword', 'LVLI': 'LeveledItem',
    'LVLN': 'LeveledActor', 'LVSP': 'LeveledSpell',
    'WEAP': 'Weapon', 'ARMO': 'Armor', 'BOOK': 'Book',
    'ALCH': 'Potion', 'INGR': 'Ingredient', 'LIGH': 'Light',
    'MISC': 'MiscObject', 'KEYM': 'Key', 'AMMO': 'Ammo', 'NOTE': 'Book', 'REPU': 'FormList',
    'CHIP': 'MiscObject', 'CMNY': 'MiscObject', 'CCRD': 'MiscObject', 'IMOD': 'MiscObject',
    # TES4-only item types, typed by what the IMPORTER writes them as (measured
    # over Morrowind_ob: 565 CLOT -> ARMO, 22 APPA -> MISC).  Leaving them
    # unmapped fell through to the 'ObjectReference' default, which is not a
    # base-object type -- a property bound to the converted ARMO then failed
    # with "cannot be bound because (...) is not the right type" and read None,
    # so `player.removeitem <ring>` silently did nothing.
    'CLOT': 'Armor', 'APPA': 'MiscObject', 'SLGM': 'SoulGem',
    # LVLC is Oblivion's leveled CREATURE list; the importer writes it as a
    # Skyrim LVLN (measured: 682 in Oblivion.esm). SGST (sigil stone) becomes a
    # SCRL (150). Both are base objects, so leaving them on the
    # 'ObjectReference' default made their properties fail to bind
    # (SE12GnarlSpawnerNewSCRIPT's PlaceAtMe spawners among them).
    'LVLC': 'LeveledActor', 'SGST': 'Scroll',
    'ACTI': 'Activator', 'DOOR': 'ObjectReference',
    'CONT': 'ObjectReference', 'STAT': 'ObjectReference',
    'FURN': 'ObjectReference', 'FLOR': 'ObjectReference',
    'EFSH': 'EffectShader', 'WTHR': 'Weather', 'IMAD': 'ImageSpaceModifier',
    'CSTY': 'Form', 'CLAS': 'Form',
    'EYES': 'ObjectReference', 'HAIR': 'ObjectReference',
    'TREE': 'ObjectReference', 'GRAS': 'ObjectReference',
    'ACHR': 'Actor', 'ACRE': 'Actor',
    'REFR': 'ObjectReference',
}


# ===========================================================================
# Utility functions (used by both converter.py and pipeline.py)
# ===========================================================================

def sanitize_name(name: str) -> str:
    """Sanitize a script name for use as a filename."""
    return re.sub(r'[^\w]', '_', name)


# Papyrus caps a ScriptName at 38 characters; the compiler rejects anything
# longer outright ("...is too long, please shorten it to 38 characters or
# less"), so the script never produces a .pex and the object it is attached to
# silently does nothing in-game.  81 Oblivion script EditorIDs overflow once the
# TES4_ prefix is added.
PAPYRUS_MAX_SCRIPT_NAME = 38


def music_type_editor_id(plugin: str, category: str) -> str:
    """EditorID of the MUSC a TES4 music category converts to.

    MUST match tes5_import.record_types.music.musc_editor_id exactly: the
    importer writes the record under this name and the script converter
    declares a Papyrus property under it, so the two disagreeing means every
    StreamMusic call binds to nothing.
    """
    stem = ''.join(c for c in plugin if c.isalnum())
    return 'MUS%s%s' % (stem, category.capitalize())


def music_cue_editor_id(plugin: str, source_rel: str) -> str:
    """EditorID of the per-cue MUSC built for one `Special/` track.

    A script names a specific FILE (`StreamMusic "data/music/special/x.mp3"`),
    so each Special track gets its own addressable MUSC.  Mirrors the
    'MUSC_TRACK' branch of tes5_import.record_types.music.build_music_records.
    """
    stem = ''.join(c for c in plugin if c.isalnum())
    tail = source_rel.rsplit('/', 1)[-1].rsplit('.', 1)[0]
    tail = ''.join(c if c.isalnum() else '_' for c in tail)
    return 'MUSCue%s_%s' % (stem, tail)


def script_prefix(suffix: str = '_') -> str:
    """The generated-script name prefix for the ACTIVE game."""
    return current_namespace().upper() + suffix


def is_player(name: str) -> bool:
    """Whether TES4 name `name` is the player reference (emitted Game.GetPlayer())."""
    return (name or '').lower() in ('player', 'playerref')


def is_generated_script_type(ptype: str) -> bool:
    """Whether `ptype` names a script class this pipeline generated.

    See: docs/commentary/script_convert.md#generated-script-types
    """
    return bool(ptype) and ptype.startswith(script_prefix())


def generated_script_stem(ptype: str) -> str:
    """`ptype` with the generated-script prefix removed.

    See: docs/commentary/script_convert.md#generated-script-types
    """
    return ptype[len(script_prefix()):] if is_generated_script_type(ptype) \
        else ptype


def papyrus_script_name(edid: str, prefix: str = None) -> str:
    """Return the Papyrus ScriptName for a TES4 script EditorID.

    MUST be the single source of truth: the same name is written as the .psc
    ScriptName, the .psc filename, and the ScriptName inside the VMAD that binds
    the script to its record.  If those three ever disagree the binding breaks,
    so every producer calls this rather than formatting the name itself.

    Over-long names are truncated and given a short hash of the FULL original,
    which keeps them unique (several Oblivion scripts differ only in a suffix
    past the cut, e.g. TrigZoneCloseCurrentOblivionRdCitadel0{1..5}SCRIPT).
    """
    name = (prefix or script_prefix()) + sanitize_name(edid)
    if len(name) <= PAPYRUS_MAX_SCRIPT_NAME:
        return name
    digest = hashlib.md5(name.encode('utf-8')).hexdigest()[:4].upper()
    # keep the head (it carries the recognisable quest/area prefix) + _<hash>
    keep = PAPYRUS_MAX_SCRIPT_NAME - len(digest) - 1
    return f'{name[:keep]}_{digest}'


#: The player's base NPC_ FormID, the same in every Bethesda game (scripts write it as `7`).
PLAYER_BASE_FORMID = '00000007'


def papyrus_quoted(body: str) -> str:
    """TES4 string text `body` as a quoted Papyrus literal, each backslash doubled (TES4 strings have no escapes).
    See: docs/commentary/script_convert.md#string-backslash
    """
    return '"' + body.replace('\\', '\\\\') + '"'


def formid_property_name(fid: str) -> str:
    """The property naming an unnamed placed reference by its FormID.
    See: docs/fork/fo4_pipeline.md#formid-properties
    """
    return f'TES4Form_{fid.upper().zfill(8)}'


def safe_property_name(name: str, fallout4: bool = None) -> str:
    """Return a Papyrus-safe property name, renaming the words reserved for `fallout4` (else this run's target)."""
    # Oblivion's parser accepts quotes around any EditorID and Nehrim's authors
    # use them constantly (173 sites: `SetStage "MQ01Tate" 20`,
    # `GetStage "NQ00Karick"`, `StartQuest "NQ05"`, `AddScriptPackage "..."`).
    # Left in, the `[^\w]` pass below turns each quote into an underscore, so
    # `"MQ01Tate"` became the property `_MQ01Tate_` while the SAME script's
    # unquoted `GetStage MQ01Tate` became `MQ01Tate`.  Only the unquoted
    # spelling matches an EditorID, so only it was bound in the VMAD —
    # `_MQ01Tate_` stayed None and every `_MQ01Tate_.SetStage(...)` threw.
    # MQ01Tate was stranded at stage 15, never reaching the stage 40 that is
    # the only thing that starts MQ01, so MQ00 could never complete either.
    name = name.strip()
    if len(name) > 1 and name[0] == '"' and name[-1] == '"':
        name = name[1:-1]
    safe = re.sub(r'[^\w]', '_', name)
    # A Papyrus identifier may not start with a digit. DELETING the leading
    # digits is lossy and collides: Morroblivion names ~19,000 records with a
    # leading digit, and stripping collapses 337 of them onto a shared name,
    # 155 onto a DIFFERENT record this plugin already owns, and 32 onto a
    # VANILLA SKYRIM record (`0miner` -> the Skyrim CLAS `Miner`,
    # `0banditfaction` -> the Skyrim FACT `BanditFaction`). A property bound by
    # name then resolves to the wrong record entirely, and nothing downstream
    # can tell. Prefix instead: `d` + the digits keeps the name UNIQUE and
    # REVERSIBLE (`0Blades` -> `d0Blades`, `1Necromancy` -> `d1Necromancy`), so
    # two records that differ only in their leading digits stay distinct and
    # neither can shadow an existing EditorID.
    m = re.match(r'^(\d+)(.*)$', safe)
    if m:
        safe = 'd' + m.group(1) + m.group(2)
    if not safe:
        safe = 'var_' + name.replace(' ', '_')
    # PapyrusCompiler mangles a variable `x` to the register `::x_var`, and it
    # reserves the `::temp*` namespace for its OWN scratch registers.  A user
    # variable starting with a lowercase `temp` therefore collides with the
    # compiler's free list ("Attempting to add temporary variable named
    # ::temp_var to free list multiple times") and the script does not compile.
    # Verified against PapyrusCompiler.exe: `temp`, `tempstage`, `template` and
    # `temperature` all fail; `Temp`, `tmp` and `atemp` are fine — the check is
    # case-sensitive and anchored at the start, so capitalising is enough.
    if safe.startswith('temp'):
        safe = 'T' + safe[1:]
    low = safe.lower()
    if low in papyrus_reserved(fallout4):
        # Keep the original casing — `.capitalize()` lowercases the tail and
        # turns DarkBrotherhood into the unreadable myDarkbrotherhood.
        return 'my' + safe[0].upper() + safe[1:]
    return safe


def source_name(prop: str, fallout4: bool = None) -> str:
    """The name safe_property_name made `prop` from: `myMS14` is MS14."""
    return prop[2:] if prop.startswith('my') and prop[2:].lower() in papyrus_reserved(fallout4) else prop


def source_names(prop: str, fallout4: bool = None) -> tuple:
    """The names `prop` may stand for, in order: `d1EX` is d1EX, else 1EX."""
    return (source_name(prop, fallout4), *((prop[1:],) if re.match(r'd\d', prop) else ()))


def mgef_family_keyword_name(effect_edid: str) -> str:
    """EditorID and script property name of the KYWD every copy of one MGEF carries.

    See: docs/commentary/record_convert_magic.md#effect-families
    """
    return 'TES4FX_' + effect_edid.strip().strip('"').lower()


def _canonical_global(name: str) -> str:
    """Return the canonical property name for a known global."""
    return _GLOBAL_CANONICAL.get(name.lower(), name)


def record_type_to_papyrus(rtype: str) -> str:
    """Map a TES4 record type to a Papyrus property type."""
    return _RECORD_TYPE_PAPYRUS.get(rtype, 'ObjectReference')


def is_base_object_type(ptype: str) -> bool:
    """True when `ptype` is a base-object class, not a placed reference."""
    return ptype in _BASE_OBJECT_PAPYRUS


# Record types whose Papyrus class is a BASE OBJECT (Armor, Weapon, Potion,
# ...), not a placed reference.  A VMAD property naming one of these binds to
# the base record itself, and the VM type-checks that binding: an
# `extends ObjectReference` script class is NOT a valid type for it.
#
# TES4 attaches scripts to base items freely (mwCWUItemScript rides every
# Morroblivion clothing record), and the converter preferred that script class
# over the record class so cross-script property reads would work. On a base
# item that preference is wrong and silently fatal -- measured in the game's
# own Papyrus log:
#
#   Property fbmwEngravedRingofHealing on script TES4_TIF__013236A5 ...
#     cannot be bound because (1B001677) is not the right type
#   error: Cannot add None to a container
#     [ (00000014)].Actor.RemoveItem() - "<native>"
#
# The property read None, so `player.removeitem fbmwEngravedRingofHealing 1`
# and Fargoth's matching `additem` both no-oped -- the quest still advanced to
# stage 100 (native errors are non-fatal), so the ring stayed in the player's
# inventory after handing it over.
_BASE_OBJECT_PAPYRUS = frozenset({
    'Armor', 'Weapon', 'Book', 'Potion', 'Ingredient', 'MiscObject', 'Key',
    'Ammo', 'SoulGem', 'Light', 'Activator', 'Flora', 'Furniture',
    'LeveledItem', 'LeveledActor', 'LeveledSpell', 'Scroll',
})


def script_type_may_override(record_ptype: str) -> bool:
    """Whether an attached TES4 script class may stand in for `record_ptype`.

    Reference-semantics types (ObjectReference, Actor, ...) may: the script
    extends one of those, so it binds and additionally exposes the script's own
    variables. Base-object types may NOT -- see _BASE_OBJECT_PAPYRUS.
    """
    return record_ptype not in _BASE_OBJECT_PAPYRUS


def _record_type_to_base_papyrus(rtype: str) -> str:
    """Map a TES4 record type to the Papyrus type of its BASE form.

    `record_type_to_papyrus` answers "what do I call a *reference* to this",
    which is what most TES4 script arguments mean.  Base-object comparisons
    (`GetIsID`) mean the opposite: the operand is the base record itself, so an
    NPC_ is an ActorBase (not an Actor) and a placed reference resolves to the
    base it points at.  Everything else already maps to its base type.
    """
    if rtype in ('NPC_', 'CREA', 'ACHR', 'ACRE'):
        return 'ActorBase'
    if rtype == 'REFR':
        # A REFR's base could be anything; Form compares against them all.
        return 'Form'
    mapped = _RECORD_TYPE_PAPYRUS.get(rtype, '')
    # ObjectReference is this table's fallback for base records with no
    # dedicated Papyrus class (DOOR/CONT/STAT/FLOR/...).  As a *base* operand
    # those are plain Forms, and Form compares against any base type.
    if not mapped or mapped == 'ObjectReference':
        return 'Form'
    return mapped


#: Oblivion animation GROUP -> Skyrim behavior-graph event.
ANIM_GROUP_EVENTS = {
    'forward': 'moveStart', 'backward': 'moveStartBackward',
    'left': 'moveStartStrafeLeft', 'right': 'moveStartStrafeRight',
    'idle': 'IdleForceDefaultState', 'specialidle': 'SpecialIdle',
    'unequip': 'Unequip', 'equip': 'Equip',
    'torchidle': 'IdleForceDefaultState',
    'castself': 'MagicCastSelf', 'casttouch': 'attackStart',
    'casttarget': 'attackStart',
    'jumpstart': 'JumpStandingStart', 'jumpland': 'JumpLand',
    'handstohandsattack': 'attackStart',
}


#: Papyrus types holding a REFERENCE rather than a value.
_REF_TYPES = frozenset({
    'ObjectReference', 'Actor', 'ActorBase', 'Form', 'Cell', 'Quest',
    'Faction', 'Race', 'Package', 'Spell', 'Sound', 'Topic', 'Weapon',
    'Armor', 'Book', 'Potion', 'Ingredient', 'Key', 'MiscObject', 'Light',
    'Container', 'Door', 'Activator', 'Static', 'Furniture', 'Flora',
    'EffectShader', 'WorldSpace', 'Location', 'Keyword', 'FormList',
})


# ===========================================================================
# Shared vocabulary
# ===========================================================================

#: TES4 spellings of "the object this script runs on".
SELF_NAMES = ('self', 'myself', 'getself')

#: Export signatures of a PLACED reference (as opposed to its base record).
PLACED_REF_SIGS = ('ACHR', 'ACRE', 'REFR')

#: The importer's force-greet alias quest, which StartConversation's Quest property names.
FORCE_GREET_QUEST = 'TES4ForceGreets'

#: The importer's FLST of every actor's talking-as list, which SetTalkingActivatorActor's FormList property names.
TALKING_LISTS_PROPERTY = 'TES4TalkingAsLists'

#: The importer's combat-approach alias quest, which StartCombat and StopCombat's Quest property names.
COMBAT_APPROACH_QUEST = 'TES4CombatApproaches'

#: The importer's fall-damage spell, which ResetFallDamageTimer's Spell property names.
FALL_DAMAGE_SPELL = 'TES4NoFallDamage'


# ===========================================================================
# Magic school and service-menu vocabulary
# ===========================================================================

#: TES4 magic school index -> EFSH EditorID for the enchant glow.
SCHOOL_ENCHANT_SHADER = {
    0: 'effectenchantalteration', 1: 'effectenchantconjuration',
    2: 'effectenchantdestruction', 3: 'effectenchantillusion',
    4: 'effectenchantmysticism',  5: 'effectenchantrestoration',
}

#: Fragment line opening each Skyrim service menu, by TES4 service topic kind.
SERVICE_MENU_CALL = {
    'barter': '  (akSpeakerRef as Actor).ShowBarterMenu()',
    'training': '  Game.ShowTrainingMenu(akSpeakerRef as Actor)',
    'horseshoes': '  TES4Casino.OpenHorseshoes(akSpeakerRef)',
}
#: Fallout 4: DIAL EditorID (lower) -> the casino game its line opens, ending the talk (fo4_casino_plan.md).
GAME_TOPICS = {'sshqfestusluckyhorseshoes': 'horseshoes'}
#: The property a service kind's call needs, as {name: type}.
SERVICE_MENU_PROPERTY = {'horseshoes': {'TES4Casino': 'F3NV_Casino'}}


# ===========================================================================
# Compatibility re-exports
# ===========================================================================

#: Moved to resolve.py; re-exported so the docs/ §5 boundary is unchanged.
from script_convert.resolve import (
    resolve_property_formid, digit_stripped_formid,
)
__all__ = ['resolve_property_formid', 'digit_stripped_formid']


#: TES4 block types whose body becomes the OnUpdate poll.
POLL_BLOCKS = ('gamemode', 'scripteffectupdate')

#: `begin MenuMode <id>` -> menu whose close runs it; docs/commentary/script_convert.md#menumode-with-a-menu-id
MENU_ID_NAMES = {
    '1036': 'RaceSex Menu', '1056': 'VATS Menu',
}

#: FO3/FNV `begin MenuMode <id>` -> Fallout 4 menu (GECK MenuMode): 1 the Pip-Boy, 1008 a container, 1012 sleep/wait.
FALLOUT4_MENU_ID_NAMES = {'1': 'PipboyMenu', '1007': 'LoadingMenu', '1008': 'ContainerMenu',
                          '1012': 'SleepWaitMenu', '1027': 'LevelUpMenu', '1053': 'BarterMenu',
                          '1057': 'TerminalMenu'}

#: `begin MenuMode 1012`, the sleep and wait menu; docs/commentary/script_convert.md#menumode-fates
SLEEP_MENU_ID = '1012'

#: `begin MenuMode 1001`, the script's own message box; docs/commentary/script_convert.md#menumode-message-box
MESSAGE_BOX_MENU_ID = '1001'
#: `begin MenuMode 1009`, the dialogue menu: run in the poll's dialogue gate; script_convert.md#menumode-dialogue
DIALOGUE_MENU_ID = '1009'


#: Reference types, WIDEST first: the later one is the more specific.
REF_SPECIFICITY = ('Form', 'ObjectReference', 'Actor')

#: Numeric types, widest first.  Mixed arithmetic takes the widest operand.
NUMERIC_RANK = ('Float', 'Int', 'Bool')

#: Declared parameter type -> the source types it may be cast FROM, only these.
CASTABLE = {
    'Int': ('Float',),
    'Spell': ('Form', 'ObjectReference'),
    'Faction': ('Form', 'ObjectReference'),
    'Perk': ('Form', 'ObjectReference'),
    'Topic': ('Form', 'ObjectReference'),
    'ObjectReference': ('Form',),
    'Actor': ('Form', 'ObjectReference'),
}

#: The types an OBSE user function declares when nothing narrows its `ref`.
UDF_WIDE_TYPES = {'form', 'objectreference'}

#: TES4 spelled inequality `<>`; Papyrus spells it `!=`.
OP_MAP = {'<>': '!='}

#: Operators binding LOOSER than Papyrus `as`, so a cast over one needs parens.
LOOSE_OPS = (' + ', ' - ', ' * ', ' / ', ' % ', ' && ', ' || ',
             ' == ', ' != ', ' < ', ' > ', ' <= ', ' >= ')

#: TES4 fame/infamy read -> (global property, the Papyrus read).
FAME_GLOBALS = {
    'getpcfame': ('TES4Fame', 'TES4Fame.GetValueInt()'),
    'getpcinfamy': ('TES4Infamy', 'TES4Infamy.GetValueInt()'),
    'getinfame': ('TES4Infamy', 'TES4Infamy.GetValueInt()'),
}

#: Skyrim event opener -> Fallout 4's, for events whose signature differs (see `target.event_opener`).
FALLOUT4_EVENTS = {
    'Event OnUpdate()': 'Event OnTimer(int aiTimerID)',
    'Event OnHit(ObjectReference akAggressor, Form akSource, Projectile akProjectile, bool abPowerAttack, '
    'bool abSneakAttack, bool abBashAttack, bool abHitBlocked)':
        'Event OnHit(ObjectReference akTarget, ObjectReference akAggressor, Form akSource, Projectile akProjectile, '
        'bool abPowerAttack, bool abSneakAttack, bool abBashAttack, bool abHitBlocked, string apMaterial)',
    'Event OnMagicEffectApply(ObjectReference akCaster, MagicEffect akEffect)':
        'Event OnMagicEffectApply(ObjectReference akTarget, ObjectReference akCaster, MagicEffect akEffect)',
    'Event OnSleepStart(float afSleepStartTime, float afDesiredSleepEndTime)':
        'Event OnPlayerSleepStart(float afSleepStartTime, float afDesiredSleepEndTime, ObjectReference akBed)',
    'Event OnSleepStop(bool abInterrupted)': 'Event OnPlayerSleepStop(bool abInterrupted, ObjectReference akBed)',
    'Event OnMenuClose(String TES4_MenuName)': 'Event OnMenuOpenCloseEvent(string TES4_MenuName, bool abOpening)',
}
#: Static helpers, or `Script.Function`s, FO3/FNV on Fallout 4 never use. See: docs/fork/fo4_spikes.md#spike-3-helpers
FALLOUT4_UNUSED_HELPERS = frozenset({
    'TES4_DialoguePause', 'TES4_DayClock', 'TES4_BoundItemEffect', 'TES4Polyfill.MirrorPlayerFactionRelation',
    'TES4Polyfill.IsGuard', 'TES4Polyfill.GetDayOfWeek'})
#: The helpers' own Skyrim natives -> Fallout 4's (their update loop).
FALLOUT4_HELPER_NATIVES = {'RegisterForSingleUpdate(': 'StartTimer(', 'UnregisterForUpdate()': 'CancelTimer()'}
#: Skyrim menu name -> Fallout 4's (UI.IsMenuOpen comes from F4SE there).
FALLOUT4_MENU_NAMES = {'Dialogue Menu': 'DialogueMenu', 'Book Menu': 'BookMenu', 'RaceSex Menu': 'LooksMenu', 'VATS Menu': 'VATSMenu'}
#: Actor value name -> its Fallout 4 FormID; FO4 has no Variable01-10. See: docs/fork/fo4_spikes.md#spike-3-helpers
FALLOUT4_ACTOR_VALUE_IDS = {
    'Confidence': 0x2BD, 'Aggression': 0x2BC, 'Morality': 0x2BF, 'Assistance': 0x2C1,
    'Health': 0x2D4, 'SpeedMult': 0x2DA, 'CarryWeight': 0x2DC, 'DamageResist': 0x2E3, 'Rads': 0x2E1,
    'Strength': 0x2C2, 'Perception': 0x2C3, 'Endurance': 0x2C4, 'Charisma': 0x2C5, 'Intelligence': 0x2C6,
    'Agility': 0x2C7, 'Luck': 0x2C8, 'Experience': 0x2C9, 'ActionPoints': 0x2D5, 'HealRate': 0x2D7,
    'UnarmedDamage': 0x2DF, 'WeaponSpeedMult': 0x312, 'FastTravelOverEncumbered': 0x101CB8, 'PoisonResist': 0x2E4, 'FireResist': 0x2E5, 'FrostResist': 0x2E7, 'EnergyResist': 0x2EB,
    'RadResistExposure': 0x2EA,
    'BloodyMess': 0x2ED, 'Invisibility': 0x2F3, 'WaterBreathing': 0x2F6, 'PerceptionCondition': 0x36C, 'EnduranceCondition': 0x36D,
    'LeftAttackCondition': 0x36E, 'RightAttackCondition': 0x36F, 'LeftMobilityCondition': 0x370,
    'RightMobilityCondition': 0x371, 'BrainCondition': 0x372,
}
#: The plugin every converted FO3/FNV plugin masters for the records no source plugin has.
FALLOUT4_HELPER_PLUGIN = 'FalloutHelpers.esl'
#: Cleanroom UI's own plugin and its level-up holder quest's object id (that repo's crui/plugin.py; a save contract).
CLEANROOM_PLUGIN, CLEANROOM_HOLDER = 'CleanroomUI.esl', 0x800
#: The empty plugin whose being enabled turns the session trace on (TES4Polyfill.Tracing); see fo4_pipeline.md#trace.
FALLOUT4_TRACE_PLUGIN = 'F3NV_Trace.esl'
#: Actor values FO4 lacks -> object id in FALLOUT4_HELPER_PLUGIN; ids are a save contract, append only.
FALLOUT4_HELPER_AVS = {
    **{f'Variable{n:02d}': 0x800 + n - 1 for n in range(1, 11)},
    'Barter': 0x810, 'BigGuns': 0x811, 'EnergyWeapons': 0x812, 'Explosives': 0x813, 'Lockpick': 0x814,
    'Medicine': 0x815, 'MeleeWeapons': 0x816, 'Repair': 0x817, 'Science': 0x818, 'Guns': 0x819,
    'SmallGuns': 0x81A, 'Sneak': 0x81B, 'Speech': 0x81C, 'Survival': 0x81D, 'Unarmed': 0x81E,
    'CritChance': 0x81F, 'FalloutDamageResist': 0x820, 'Fatigue': 0x821, 'TalkedToPC': 0x822,
    'Dehydration': 0x823, 'Hunger': 0x824, 'SleepDeprivation': 0x825, 'DialogueDone': 0x826,
    'MajorCrimes': 0x827, 'MinorCrimes': 0x828, 'Disposition': 0x829, 'DispositionMod': 0x82A, 'BarterShift': 0x82B,
    'DTExplosives': 0x840, 'DTMeleeWeapons': 0x841, 'DTUnarmed': 0x842, 'DTGuns': 0x843, 'DTEnergyWeapons': 0x844,
    'SkillPointsBonus': 0x845, 'VatsSeesCloaked': 0x846, 'MeleeDamage': 0x847, 'InventoryWeight': 0x848,
    'EquipSpeedMult': 0x849,
}
#: Helper actor values whose default is not 0: Fatigue, an average FNV NPC's (docs/fork/fo4_pipeline.md#fatigue).
FALLOUT4_HELPER_AV_DEFAULTS = {'Fatigue': 200.0}
#: FO3/FNV actor value -> Fallout 4's of the same meaning; FO4's DamageResist is FNV's DT, FNV's DR the helper's.
FALLOUT4_FALLOUT_AV_RENAMES = {'RadiationRads': 'Rads', 'XP': 'Experience', 'RadResist': 'RadResistExposure',
                               'DamageThreshold': 'DamageResist', 'DamageResist': 'FalloutDamageResist'}
#: Skyrim skill names the shared helpers use, and FNV's other need spellings -> the helper actor value they read.
FALLOUT4_HELPER_AV_ALIASES = {'Lockpicking': 'Lockpick', 'Speechcraft': 'Speech', 'Smithing': 'Repair',
                              'SleepDeprevation': 'SleepDeprivation', 'Starvation': 'Hunger'}
#: Helper quest scripts -> object id in FALLOUT4_HELPER_PLUGIN of the start-game quest running each.
FALLOUT4_HELPER_QUESTS = {'F3NV_PlayerControls': 0x900, 'F3NV_CharacterEvents': 0x901, 'F3NV_PackageState': 0x902,
                          'F3NV_State': 0x903, 'F3NV_CombatTrace': 0x904}
#: Globals -> object id in FALLOUT4_HELPER_PLUGIN.
FALLOUT4_HELPER_GLOBALS = {'TES4ControlsDisabled': 0xA00, 'TES4Trace': 0xA01, 'TES4PipBoyLight': 0xA02,
                           'TES4OwnLoadScreensOnly': 0xA03}
#: Message boxes -> (object id in FALLOUT4_HELPER_PLUGIN, title and text, buttons); ids append only (0xB00 retired).
FALLOUT4_HELPER_MESSAGES = {'TES4SpecialPointMessage': (0xB01, 'Intense Training', (
                                'Strength', 'Perception', 'Endurance', 'Charisma', 'Intelligence', 'Agility', 'Luck'))}
#: The converted-creature keyword and FNV's robot frenzy effect -> object id in FALLOUT4_HELPER_PLUGIN.
FALLOUT4_HELPER_CREATURE_KEYWORD, FALLOUT4_HELPER_ROBOT_FRENZY = 0xC00, 0xC01
#: The keyword a scripted Say links its speaker to its target with (TES4Polyfill.SayWhenFree) -> its object id.
FALLOUT4_HELPER_SAY_TARGET_KEYWORD = 0xC02
#: The hidden faction marking an actor TES4Polyfill.RallyAllies brought into a fight on the player -> its object id.
FALLOUT4_HELPER_RALLIED_FACTION = 0xC03
#: The factions a scripted fight on the player puts its attacker and the player in, each the other's Enemy -> ids.
FALLOUT4_HELPER_PLAYER_FOE_FACTION, FALLOUT4_HELPER_PLAYER_SIDE_FACTION = 0xC04, 0xC05
#: The keyword a script UseWeapon links its shooter to its target by (the package shoots its linked ref) -> id.
FALLOUT4_HELPER_USE_WEAPON_TARGET = 0xC06
#: The player's child race (FO3 AgeRace, TES4Polyfill.AgeRace) and the Pip-Boy addon drawing on it -> object ids.
FALLOUT4_HELPER_CHILD_RACE, FALLOUT4_HELPER_CHILD_PIPBOY = 0xD00, 0xD01
#: Helper quest script -> {property: helper message} it is given.
FALLOUT4_HELPER_QUEST_MESSAGES = {'F3NV_CharacterEvents': {'SpecialPoint': 'TES4SpecialPointMessage'}}
#: Prefix of the Scene property `StartConversation Player [topic]` starts on Fallout 4 (topic, else GREETING).
FALLOUT4_TALK_PREFIX = 'TES4Talk_'
#: The Scene property that opens a speaker's GREETING on Fallout 4: `StartConversation Player`, a talker's activation.
FALLOUT4_GREETING_TALK = FALLOUT4_TALK_PREFIX + 'GREETING'
#: Record signature of an FO3/FNV talking activator (intercoms, radios), whose activation by the player opens dialogue.
TALKING_ACTIVATOR = 'TACT'
#: Prefix of the Scene property an NPC-to-NPC `StartConversation <actor> <topic>` starts on Fallout 4.
FALLOUT4_CHAT_PREFIX = 'TES4Chat_'
#: Prefix (then the FO3/FNV package FormID) of the Scene a SayTo Dialogue package to the player starts on Fallout 4.
FALLOUT4_WALK_PREFIX = 'TES4Walk_'
#: Package property of a script UseWeapon: this prefix, then the call's arguments but the target, joined by '__'.
FALLOUT4_USE_WEAPON_PREFIX = 'TES4UseWeapon_'
#: A MagicEffect property of the FO4 effect that the FNV effect of this EditorID (lower case) becomes.
FALLOUT4_EFFECT_PREFIX = 'TES4Effect_'
#: FNV effects (lower case) that run a script but become Fallout 4's own (consumable_effects.EFFECTS).
FALLOUT4_OWN_EFFECTS = frozenset(('psychomagiceffect', 'nukacolaaddcap', 'sunsetsarsparillaaddcap',
                                  'restorealllimbs'))
#: A Form property of the sound marker placing the FNV sound of this EditorID (Fallout 4 `PlaceAtMe <sound>`).
FALLOUT4_SOUND_PREFIX = 'TES4SoundMarker_'
#: Prefix of the MatSwap property a Fallout 4 `SwapTexture` applies (fallout4_swap_property).
FALLOUT4_SWAP_PREFIX = 'TES4Swap_'
#: Prefix of the seat (ObjectReference) the player's Fallout 4 `AddScriptPackage <package>` seats them in.
FALLOUT4_POSE_PREFIX = 'TES4Pose_'
#: Prefix of the host Quest property a Global UDF registers remote events, timers, and custom events on.
FALLOUT4_UDF_HOST_PREFIX = 'TES4Host_'


#: Prefix of the Armor property a Fallout 4 `SetSecuritronExpression` equips (fallout4_screen_property).
FALLOUT4_SCREEN_PREFIX = 'TES4Screen_'


def fallout4_screen_property(face: str, expression: str) -> str:
    """The Armor property `SetSecuritronExpression <ref> <face> <expression>` equips."""
    return FALLOUT4_SCREEN_PREFIX + re.sub(r'\W', '_', f'{face}_{expression}')


def fallout4_swap_property(node: str, texture: str) -> str:
    """The MatSwap property `SwapTexture <ref> "<node>" "<texture>"` applies."""
    return FALLOUT4_SWAP_PREFIX + re.sub(r'\W', '_', f'{node}_{texture.replace("/", chr(92)).rsplit(chr(92), 1)[-1]}')


#: Skyrim actor-value native -> Fallout 4's, which is on ObjectReference and takes an ActorValue form.
FALLOUT4_AV_NATIVES = {
    'GetActorValue': 'GetValue', 'SetActorValue': 'SetValue', 'ForceActorValue': 'SetValue',
    'ModActorValue': 'ModValue', 'RestoreActorValue': 'RestoreValue', 'DamageActorValue': 'DamageValue',
    'GetBaseActorValue': 'GetBaseValue', 'GetActorValuePercentage': 'GetValuePercentage',
}


def typed_already(property_refs: dict, prop: str) -> bool:
    """Does this property already carry a type, under any casing of its name?
    See: docs/commentary/script_convert.md#quest-property-never-downgrades
    """
    low = prop.lower()
    return any(name.lower() == low and ptype
               for name, ptype in property_refs.items())
