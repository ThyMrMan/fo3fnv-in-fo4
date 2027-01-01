"""FO3/FNV script blocks, commands and actor values Oblivion never emits.

`BLOCK_MAP.get(...)` returning None makes `assemble` drop the block body
entirely, so a block type absent from the table is silent data loss. FO3/FNV
author eight Oblivion does not; five have a real Papyrus event, verified
against `references/SkyrimCKWiki_210522/skyrim/<Event>_-_ObjectReference.html`.

See: docs/commentary/script_convert.md#fo3fnv-script-blocks
See: docs/commentary/script_convert.md#fallout-actor-value-names
"""

_END = 'EndEvent'

#: FO3/FNV block type -> (Papyrus event header, terminator).
FALLOUT_BLOCK_MAP = {
    'onopen':   ('Event OnOpen(ObjectReference akActionRef)', _END),
    'onclose':  ('Event OnClose(ObjectReference akActionRef)', _END),
    'ongrab':   ('Event OnGrab()', _END),
    'onrelease': ('Event OnRelease()', _END),
    'ondestructionstagechange': (
        'Event OnDestructionStageChanged(int aiOldStage, int aiCurrentStage)',
        _END),
    'oncombatend': (
        'Event OnCombatStateChanged(Actor akTarget, int aeCombatState)', _END),
}

#: FO3/FNV blocks merged into OnCombatStateChanged, with their state guard.
FALLOUT_COMBAT_STATE_GUARDS = {'oncombatend': 'aeCombatState == 0'}

#: FO3/FNV block filters: block type -> (event parameter, Papyrus type).
FALLOUT_BLOCK_FILTER_PARAM = {
    'onopen':  ('akActionRef', 'ObjectReference'),
    'onclose': ('akActionRef', 'ObjectReference'),
}


#: FO3/FNV names only commands_falloutnv handles, so the parser reads them AS commands.
FALLOUT_HANDLED_COMMANDS = frozenset({
    'setobjectivedisplayed', 'setobjectivecompleted', 'setobjectivefailed',
    'getangleex', 'getposex', 'setquestdelay', 'setonnoteaddedeventhandler', 'setonqueststageeventhandler',
    'auxiliaryvariablegetsize', 'auxvarsize', 'auxiliaryvariablegettype', 'auxvartype',
    'auxiliaryvariablegetfloat', 'auxvargetflt', 'auxiliaryvariablegetref', 'auxvargetref',
    'auxiliaryvariablegetstring', 'auxvargetstr', 'auxiliaryvariablesetfloat', 'auxvarsetflt',
    'auxiliaryvariablesetref', 'auxvarsetref', 'auxiliaryvariablesetstring', 'auxvarsetstr',
    'auxiliaryvariableerase', 'auxvarerase', 'auxiliaryvariableeraseall', 'auxvareraseall',
    'refmaparraygetsize', 'refmapsize', 'refmaparraygettype', 'refmapgettype',
    'refmaparraygetfloat', 'refmapgetflt', 'refmaparraygetref', 'refmapgetref',
    'refmaparraygetstring', 'refmapgetstr', 'refmaparraysetfloat', 'refmapsetflt',
    'refmaparraysetref', 'refmapsetref', 'refmaparraysetstring', 'refmapsetstr',
    'refmaparrayerase', 'refmaperase', 'refmaparraydestroy', 'refmapdestroy',
    'refmaparraygetfirst', 'refmapfirst', 'refmaparraygetnext', 'refmapnext',
    'getminof', 'getmaxof', 'getnumericgamesetting', 'lnsetname', 'lngetname', 'getweight', 'setweight',
    'setonmenuopeneventhandler', 'setonmenucloseeventhandler', 'assignkeyword',
    'getvaluealt', 'messageexalt', 'sv_find', 'sv_count', 'sv_replace', 'sv_insert',
    'sv_substring', 'sv_slice', 'sv_setslice', 'sv_compare', 'getinifloat_cached', 'getinistring_cached',
    'getinifloatordefault', 'getinifloatordefault_cached',
    'getinistringordefault', 'getinistringordefault_cached', 'getinifloatorcreate_cached',
    'getinistringorcreate_cached', 'setinivalue_cached', 'setiniinteger_cached', 'savecachedinifile', 'reloadinicache',
    'basegetitemcount', 'baseadditem', 'baseremoveitem',
    'getselfmodindex', 'setweaponreach', 'setarmorar', 'getobjecteffect',
    'setobjecteffect', 'setlockedout', 'removeallpackages',
    'printdebug', 'debugprint', 'getweaponreach', 'getweaponminrange', 'getweaponmaxrange',
    'getweapontype', 'getweaponfirerate', 'getweaponanimmult', 'getweaponanimattackmult', 'getweaponanimreloadtime',
    'getweaponactionpoints', 'getweaponcritchance', 'getweaponfiredelaymin', 'getweaponfiredelaymax',
    'getweaponsemiautofiredelay', 'getweaponcliprounds', 'getweaponnumprojectiles', 'getweaponflags1',
    'getweaponisautomatic', 'getweaponhasscope', 'getweaponrumbleleftmotor', 'getweaponrumblerightmotor',
    'getweaponrumbleduration', 'getweaponrumblewavelength', 'setweaponminrange', 'setweaponmaxrange',
    'setweaponfirerate', 'setweaponanimmult', 'setweaponanimattackmult', 'setweaponactionpoints',
    'setweaponcritchance', 'setweaponsemiautofiredelay', 'setweaponcliprounds', 'setweaponnumprojectiles',
    'setweaponflags1', 'setweaponisautomatic', 'setweaponrumbleleftmotor', 'setweaponrumblerightmotor',
    'setweaponrumbleduration', 'setweaponrumblewavelength', 'getweaponammo', 'setweaponammo',
    'getprojectilerefweapon', 'getprojectilerefsource', 'getweaponprojectile', 'setweaponprojectile', 'getarmorar', 'getarmordt', 'setarmordt',
    'getarmoreffectivedr', 'getarmoreffectivedt', 'getequipmentbipedmask', 'setequipmentbipedmask',
    'getarmorclass', 'setarmorclass', 'gethealth', 'sethealth', 'getflagslow', 'getflagshigh',
    'setflagslow', 'setflagshigh', 'setformflag', 'setpersistent', 'getformidstring', 'getformidstring2',
    'getsourcemodindex', 'sv_erase', 'sv_getchar', 'sv_trim', 'sv_regexsearch', 'sv_regexreplace',
    'geteditorid', 'getvariable', 'setvariable',
    'tonumber', 'sv_tonumeric', 'sv_set', 'sv_split', 'setformdescription', 'setobjectivetext',
    'setcellflag',
})

#: S.P.E.C.I.A.L. stats TES4_ATTRIBUTES lacks; read and written as TES4's attributes are.
FALLOUT_ATTRIBUTES = frozenset({'perception', 'charisma'})

#: FO3/FNV actor-value name -> Skyrim's, where the value exists under another name.
FALLOUT_ACTOR_VALUE_MAP = {
    'barter': 'Speechcraft',
    'lockpick': 'Lockpicking',
    'repair': 'Smithing',
    'speech': 'Speechcraft',
}

#: FO3/FNV actor-value names Skyrim's table lacks: a read is inert, a write dropped.
FALLOUT_UNMAPPED_ACTOR_VALUES = frozenset({
    'actionpoints', 'bigguns', 'bloodymess', 'damagethreshold',
    'dehydration', 'empresist', 'energyresist', 'energyweapons', 'explosives',
    'guns', 'hunger', 'medicine', 'meleeweapons', 'radiationrads',
    'radresist', 'science', 'sleepdeprevation', 'smallguns', 'survival',
    'turbo', 'unarmed', 'xp',
})

#: FO3/FNV spellings of shared handlers: alias -> the handler's TES4 name.
FALLOUT_COMMAND_ALIASES = {'cios': 'cast', 'castimmediateonself': 'cast',
                           #: The fade is the player's screen; the move is MoveTo. See: docs/fork/script_markers.md#moves
                           'movetomarkerwithfade': 'moveto', 'movetofade': 'moveto',
                           'setsecexp': 'setsecuritronexpression'}

#: FO3/FNV form type code (xNVSE kFormType) of each inventory record type -> its export type, for RemoveAllTypedItems.
ITEM_TYPE_CODES = {24: 'ARMO', 25: 'BOOK', 26: 'CLOT', 29: 'INGR', 30: 'LIGH', 31: 'MISC', 40: 'WEAP', 41: 'AMMO',
                   46: 'KEYM', 47: 'ALCH', 49: 'NOTE', 103: 'IMOD', 108: 'CHIP', 115: 'CCRD'}
#: The record types only ever picked up: ITEM_TYPE_CODES' without LIGH, which is a placed light as often.
CARRIED_TYPES = frozenset(ITEM_TYPE_CODES.values()) - {'LIGH'}
#: Type code -> the FormList property of its items, which the Fallout 4 build writes (spike.items.type_list).
ITEM_TYPE_LISTS = {code: f'TES4ItemType{code}' for code in ITEM_TYPE_CODES}

#: The numbers Message.Show fills into a message's text; a ShowMessage's arguments past them are dropped.
SHOW_NUMBERS = 9

#: The FormList of factions whose player-enemy flag converted scripts set (TES4_FalloutCrime keeps it).
ENEMY_LIST = ('TES4PlayerEnemyFactions', 'FormList')
#: The FormList of every Track Crime faction, which SendAssaultAlarm's assault rule walks.
_TRACKED = ('TES4TrackCrimeFactions', 'FormList')

#: FNV's IsAlwaysHardcore (short name behemoth): the ending's Hardcore reward test.
_ALWAYS_HARDCORE = dict(emit='0', note='{f} - Skyrim has no hardcore mode, nor its reward (read as 0)', flags='zero_arg')

#: FO3/FNV commands as COMMAND_ROWS specs (Cmd keyword arguments); 'MAP'/'ACTOR' name constants.MAP/ACTOR.
FALLOUT_COMMAND_ROWS = {
    #: The build stands in for xNVSE 6.4.9 (nvse_version.h) and FOSE 1.3.2 (fose_version.h).
    'getnvseversion': dict(emit='6', max_args=0),
    'getnvserevision': dict(emit='4', max_args=0),
    'getnvsebeta': dict(emit='9', max_args=0),
    'getnvseversionfull': dict(emit='6.49', max_args=0),
    'getfoseversion': dict(emit='1', max_args=0),
    'getfoserevision': dict(emit='3', max_args=0),
    'getfosebeta': dict(emit='2', max_args=0),
    #: Command Extender, another FOSE plugin, is not stood in for.
    'getcommandextenderversion': dict(emit='0', max_args=0),
    #: FOSE/xNVSE/JIP commands handled on Fallout 4 (command_rows_fallout4, extender_fallout4); inert off Fallout 4.
    'getgameloaded': dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)', flags='zero_arg'),
    'getinifloat': dict(emit='0', note='{f} {a} - no Papyrus INI access (read as 0)'),
    'getinistring': dict(emit='""', note='{f} {a} - no Papyrus INI access (read as "")'),
    'setinifloat': dict(emit='0', note='{f} {a} - no Papyrus INI access'),
    'setinistring': dict(emit='0', note='{f} {a} - no Papyrus INI access'),
    'isformvalid': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'scriptwait': dict(note='{f} {a} - no Papyrus equivalent'),
    'movetoeditorposition': dict(note='{f} {a} - no Papyrus equivalent', subj='OBJREF'),
    'getdistance3d': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)', subj='OBJREF'),
    'listaddform': dict(emit='-1', note='{f} {a} - no Papyrus equivalent (read as -1)'),
    'listgetcount': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'editoridtoformid': dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)'),
    'listgetnthform': dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)'),
    'isrefinlist': dict(emit='-1', note='{f} {a} - no Papyrus equivalent (read as -1)'),
    'additemalt': dict(note='{f} {a} - no Papyrus equivalent', subj='OBJREF'),
    'equipitemalt': dict(note='{f} {a} - no Papyrus equivalent', subj='ACTOR'),
    'unequipitemalt': dict(note='{f} {a} - no Papyrus equivalent', subj='ACTOR'),
    **dict.fromkeys(('getradiationlevel', 'getradiationlevelalt'),
                    dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)', subj='ACTOR', flags='zero_arg')),
    'setlinkedreference': dict(note='{f} {a} - no Papyrus equivalent', subj='OBJREF'),
    'setlinkedref': dict(note='{f} {a} - no Papyrus equivalent', subj='OBJREF'),
    'setgamehour': dict(note='{f} {a} - no Papyrus equivalent'),
    'setlocationspecificloadscreensonly': dict(note='{f} {a} - no Papyrus equivalent'),
    'setposex': dict(note='{f} {a} - no Papyrus equivalent', subj='OBJREF'),
    'isspelltargetalt': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)', subj='ACTOR'),
    'failquest': dict(note='{f} {a} - no Papyrus equivalent'),
    'getformdescription': dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")'),
    'setbit': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'clearbit': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'getbit': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'listremoveform': dict(note='{f} {a} - no Papyrus equivalent'),
    'getparentworldspace': dict(emit='None', note='{f} - no Papyrus equivalent (read as None)',
                                subj='OBJREF', flags='zero_arg'),
    'gpw': dict(emit='None', note='{f} - no Papyrus equivalent (read as None)', subj='OBJREF', flags='zero_arg'),
    'isreference': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'getselfalt': dict(emit='None', note='{f} - no Papyrus equivalent (read as None)', subj='OBJREF', flags='zero_arg'),
    'haskeyword': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'sv_length': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'sv_tolower': dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")'),
    'tolower': dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")'),
    'sv_toupper': dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")'),
    'toupper': dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")'),
    'sv_percentify': dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")'),
    'getpluginversion': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'togglehardcoretracking': dict(note='{f} {a} - Skyrim has no hardcore mode'),
    'setvaluealt': dict(note='{f} {a} - no Papyrus equivalent'),
    'getbasekarma': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'listreplaceform': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'getitemrefcurrenthealth': dict(emit='100', note='{f} {a} - Skyrim has no item condition (read as 100)',
                                    subj='OBJREF'),
    'leveledlistremoveform': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'llistremoveform': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'leveledlistreplaceform': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'llistreplaceform': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'leveledlisthasform': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'llisthasform': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'leveledlisthasformdeep': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'llisthasformdeep': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'getfactioncombatreaction': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'playidleex': dict(emit='{ref}.PlayIdle({p0})', subj='ACTOR', types={0: 'Idle'}, flags='actor_only'),
    'getcauseofdeath': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)',
                            subj='OBJREF', flags='zero_arg'),
    'buildref': dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)'),
    'getmessageflags': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'setmessageflags': dict(note='{f} {a} - no Papyrus equivalent'),
    'setmessagedisabled': dict(note='{f} {a} - no Papyrus equivalent'),
    'getsolditeminvref': dict(emit='None', note='{f} - no Papyrus equivalent (read as None)'),
    'getrefcount': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)'),
    'getmessagedisabled': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'getmenutargetref': dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)'),
    'objectunderreticle': dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)'),
    'placeatreticle': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'getpipboymode': dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)'),
    'getcustommapmarker': dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)'),
    'isloaddoor': dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)'),
    'getwaterimmersionperc': dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)'),
    **dict.fromkeys(('getteleportdoor', 'getlinkeddoor'),
                    dict(emit='None', note='{f} - no Papyrus equivalent (read as None)')),
    'iscompasshostile': dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)'),
    'isactorinvisibletoplayer': dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)'),
    'getcrosshairwater': dict(emit='None', note='{f} - no Papyrus equivalent (read as None)'),
    'getoptionalpatch': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'setmessagedisplaytime': dict(note='{f} {a} - no Papyrus equivalent'),
    'fmod': dict(emit='0.0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'setopenkey': dict(note='{f} {a} - no Papyrus equivalent', subj='OBJREF'),
    'ispowerarmor': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'addnotens': dict(emit='Game.GetPlayer().AddItem({p0}, 1, True)', types={0: 'Form'}),
    'setweaponout': dict(note='{f} {a} - no Papyrus equivalent', subj='ACTOR'),
    'isowned': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)', subj='OBJREF'),
    'castimmediate': dict(emit='{p0}.Cast({ref}, {a1})', subj='OBJREF', types={0: 'Spell'}, defaults={1: 'None'}),
    'movetocell': dict(note='{f} {a} - no Papyrus equivalent', subj='OBJREF'),
    'getselfmodindex': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)', flags='zero_arg'),
    **{k: dict(emit='0.0', note='{f} {a} - no Papyrus equivalent (read as 0)')
       for k in ('dsin', 'dcos', 'dtan', 'dasin', 'dacos', 'datan', 'atan2', 'datan2',
                 'sinh', 'cosh', 'tanh', 'dsinh', 'dcosh', 'dtanh', 'log10')},
    **{k: dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)')
       for k in ('getrandominrange', 'logicaland', 'logicalor', 'logicalxor', 'logicalnot',
                 'leftshift', 'rightshift', 'isdigit', 'isletter', 'isprintable', 'ispunctuation',
                 'isuppercase', 'chartoascii', 'listgetformindex', 'listreplacenthform', 'listreplacenth',
                 'listgetsavebakedobjectcount', 'getnumlevitems', 'llistgetcount', 'llistgetsavebakedcount',
                 'getnthlevitemlevel', 'llistgetnthlevel', 'getnthlevitemcount', 'llistgetnthcount',
                 'getlevitemindexbyform', 'llistgetformindex', 'getlevitemindexbylevel', 'llistgetlevelindex',
                 'getchancenone', 'llistgetflags', 'sv_regexmatch', 'getformflag')},
    **{k: dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")')
       for k in ('asciitochar', 'numtohex', 'numtohex_old', 'tostring')},
    **{k: dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)')
       for k in ('stringtoref', 'listremoventhform', 'listremoventh', 'getnthlevitem', 'llistgetnthform')},
    **{k: dict(note='{f} {a} - no Papyrus equivalent')
       for k in ('listaddref', 'listaddreference', 'listclear', 'leveledlistaddform', 'llistaddform',
                 'additemtoleveledlist', 'pipboyradio', 'pipboyradiooff', 'setbaseform', 'setvalue',
                 'leveledlistclear', 'llistclear', 'setnthlevitem', 'llistsetnthform',
                 'setnthlevitemlevel', 'llistsetnthlevel', 'setnthlevitemcount', 'llistsetnthcount',
                 'llistremoventhform', 'setchancenone', 'llistsetflags')},
    'getbaseform': dict(emit='{ref}.GetBaseObject()', subj='OBJREF', flags='zero_arg'),
    'getinvweight': dict(emit='{ref}.GetInventoryWeight()', subj='OBJREF', flags='zero_arg'),
    'ispersistent': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)', subj='OBJREF', flags='zero_arg'),
    'isquestitem': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)', subj='OBJREF', flags='zero_arg'),
    **{k: dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)', flags='bare_bool cmp_bool')
       for k in ('hasinisetting', 'hasinisetting_cached', 'removeinikey', 'removeinisection',
                 'dispatchevent', 'dispatcheventalt', 'ar_exists', 'ar_cat', 'ar_insert',
                 'ar_insertrange', 'ar_resize', 'ar_deepequals')},
    'readfromjson': dict(emit='""', note='{f} {a} - no Papyrus equivalent (read as "")'),
    'closefileso': dict(note='{f} {a} - no Papyrus equivalent'),
    **{k: dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)')
       for k in ('ar_count', 'ar_dump', 'ar_dumpf', 'ar_dumpid', 'ar_first', 'ar_last', 'ar_next', 'ar_prev',
                 'ar_getnth', 'ar_keys', 'ar_packed', 'ar_unique', 'ar_sort', 'ar_sortalpha', 'ar_range',
                 'ar_init', 'ar_initialize', 'getinisection', 'getinisectionnames', 'getfilesinfolder', 'getfiles',
                 'getfoldersinfolder', 'getfolders', 'getactorsbyprocessinglevel', 'getrefs', 'getrefsincell',
                 'glta', 'getloadedtypearray', 'getperkflag', 'getperklevel', 'getfactionflags', 'getnumeffects')},
    'getactivemenumode': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)', flags='zero_arg'),
    **{k: dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)')
       for k in ('isincombatwith', 'getdistance2d', 'getgamedayspassed', 'dismemberlimb', 'getquestfailed',
                 'getplayerteammatecount', 'getpcdetectionstate', 'clamp', 'actorhaseffect', 'isweaponranged',
                 'getitemvalue', 'getcalculateditemvalue', 'getinzone', 'iscombattarget', 'getkillingblowlimb',
                 'isincriticalstage', 'isplayeractionactive', 'getlastplayeraction', 'getvatsmode', 'ispleasant',
                 'isinwater')},
    'ispcoverencumbered': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)', flags='zero_arg'),
    'getglobaltimemultiplier': dict(emit='1.0', flags='zero_arg'),
    'getntheffectbase': dict(emit='None', note='{f} {a} - no Papyrus equivalent (read as None)'),
    'getaddeditemrefso': dict(emit='None', note='{f} - no Papyrus equivalent (read as None)', flags='zero_arg'),
    **{k: dict(note='{f} {a} - no Papyrus equivalent')
       for k in ('setonuseaiditemeventhandler', 'setonhiteventhandler', 'setoncrippledlimbeventhandler',
                 'setonfasttraveleventhandler', 'setjohnnyoncompletequesteventhandler', 'ar_foreach',
                 'setonactorvaluechangeeventhandler', 'setjohnnyonactorvaluechangeeventhandler',
                 'setonnpcactorvaluechangeeventhandler', 'setjohnnyonnpcactorvalueeventhandler',
                 'callafter', 'callafter_old', 'callafterseconds_old', 'callwhen_old',
                 'setbasekarma', 'sethardcorestagethreshold', 'setperkflag', 'setperklevel',
                 'setfactionflags', 'removetheffect', 'removentheffect', 'addneweffect',
                 'sendstealingalarm', 'setondyingeventhandler', 'removeformfromformlist', 'removeitemtarget',
                 'stopidle', 'setfullnamealt', 'setactorfullnamealt', 'setonmenuclickeventhandler',
                 'setonkeydowneventhandler', 'setonkeyupeventhandler', 'setoncontroldowneventhandler',
                 'setoncontrolupeventhandler', 'setontriggerdowneventhandler', 'setontriggerupeventhandler',
                 'setgamemainloopcallback', 'sgmlc', 'setpcsleephours')},
    'israining': dict(emit='0', note='{f} - no Papyrus equivalent (read as 0)', flags='zero_arg bare_bool cmp_bool'),
    'getaltcontrol': dict(emit='0', note='{f} {a} - no Papyrus equivalent (read as 0)'),
    'setenemy': dict(emit='{p0}.SetEnemy({p1}, {b2}, {b3})',
                     types={0: 'Faction', 1: 'Faction'}, defaults={2: '0', 3: '0'}),
    'setally': dict(emit='{p0}.SetAlly({p1}, {b2}, {b3})',
                    types={0: 'Faction', 1: 'Faction'}, defaults={2: '0', 3: '0'}),
    'getfactionrelation': dict(emit='{ref}.GetFactionReaction({a0})',
                               subj='ACTOR', flags='actor_only actor_arg'),
    'applyimagespacemodifier': dict(emit='{p0}.Apply({f1})',
                                    types={0: 'ImageSpaceModifier'}, defaults={1: '1.0'}),
    'removeimagespacemodifier': dict(emit='{p0}.Remove()', types={0: 'ImageSpaceModifier'}),
    'imod': dict(emit='{p0}.Apply({f1})', types={0: 'ImageSpaceModifier'}, defaults={1: '1.0'}),
    'rimod': dict(emit='{p0}.Remove()', types={0: 'ImageSpaceModifier'}),
    #: Skyrim items carry no condition, so the health percent drops (Fallout 4: command_rows_fallout4).
    'additemhealthpercent': dict(emit='{ref}.AddItem({p0}, {a1})', subj='OBJREF', defaults={1: '1'}),
    'iskiller': dict(emit='({ref}.GetKiller() == {a0})', subj='ACTOR', defaults={0: 'None'},
                     flags='actor_only cmp_bool'),
    'showwarning': dict(emit='Debug.MessageBox({fmt})'),
    #: ShowMessage <MESG> [var1..var9] [duration]: every number shown, at most Show's nine.
    'showmessage': dict(emit='{p0}.Show({r1})', types={0: 'Message'}, max_args=1 + SHOW_NUMBERS),
    'addtofaction': dict(emit='{ref}.SetFactionRank({p0}, {a1})', subj='ACTOR',
                         types={0: 'Faction'}, defaults={1: '0'},
                         flags='actor_only'),
    'removefromfaction': dict(emit='{ref}.RemoveFromFaction({p0})',
                              subj='ACTOR', types={0: 'Faction'},
                              flags='actor_only'),
    'gethealthpercentage': dict(
        emit='{ref}.GetActorValuePercentage("Health")', subj='ACTOR',
        flags='actor_only zero_arg'),
    'getdestructionstage': dict(emit='{ref}.GetCurrentDestructionStage()',
                                subj='OBJREF', flags='zero_arg'),
    'getcontainerinventorycount': dict(
        emit='0', note='{f} - GetNumItems is SKSE-only, not vanilla (read as 0)',
        flags='zero_arg'),
    'hasbeeneaten': dict(
        emit='0', note='{f} - Skyrim has no cannibalism flag (read as 0)',
        flags='bare_bool cmp_bool zero_arg'),
    #: FNV's abbreviation for GetIgnoreFriendlyHits.
    'gifh': dict(emit='{ref}.IsIgnoringFriendlyHits()', subj='OBJREF',
                 flags='bare_bool cmp_bool zero_arg'),
    'getfurnituremarkerid': dict(
        emit='0', note='{f} - Skyrim has no furniture marker id (read as 0)',
        flags='zero_arg'),
    'gethitlocation': dict(
        emit='0', note='{f} - Skyrim has no hit location (read as 0)',
        flags='zero_arg'),
    'getmapmarkervisible': dict(emit='{ref}.IsMapMarkerVisible()',
                                subj='OBJREF',
                                flags='bare_bool cmp_bool zero_arg'),
    'player.gethealthpercentage': dict(
        emit='Game.GetPlayer().GetActorValuePercentage("Health")',
        flags='zero_arg'),
    'ishardcore': dict(
        emit='0', note='{f} - Skyrim has no hardcore mode (read as 0)',
        flags='zero_arg'),
    #: Hardcore mode exists on Fallout 4 only (command_rows_fallout4, F3NV_Hardcore).
    'isalwayshardcore': _ALWAYS_HARDCORE,
    'behemoth': _ALWAYS_HARDCORE,
    'sethardcore': dict(note='{f} {a} - Skyrim has no hardcore mode'),
    'getinchargen': dict(
        emit='0', note='{f} - SetInCharGen converts to nothing, so never in CharGen (read as 0)',
        flags='zero_arg'),
    'getweaponhealthperc': dict(
        emit='0', note='{f} - Skyrim has no weapon condition (read as 0)',
        flags='zero_arg'),
    'setweaponhealthperc': dict(emit='', note='{f} - Skyrim has no weapon condition'),
    'modweaponhealthperc': dict(emit='', note='{f} - Skyrim has no weapon condition'),
    'showrepairmenu': dict(emit='', note='{f} - Skyrim has no item condition'),
    #: Fallout's per-faction "player is an enemy" crime flag: Skyrim's, kept readable by TES4_FalloutCrime.
    'getactorfactionplayerenemy': dict(
        emit='TES4_FalloutCrime.TES4AnyEnemy({ref}, TES4PlayerEnemyFactions)', subj='ACTOR',
        flags='actor_only zero_arg cmp_bool', self_type=ENEMY_LIST),
    'clearactorsfactionsplayerenemyflag': dict(
        emit='TES4_FalloutCrime.TES4ClearActor({ref}, TES4PlayerEnemyFactions)', subj='ACTOR',
        flags='actor_only zero_arg', self_type=ENEMY_LIST),
    'setpcenemyoffaction': dict(emit='TES4_FalloutCrime.TES4SetEnemy({p0}, {i1} != 0, TES4PlayerEnemyFactions)',
                                types={0: 'Faction'}, self_type=ENEMY_LIST),
    'clearfactionplayerenemyflag': dict(emit='TES4_FalloutCrime.TES4SetEnemy({p0}, False, TES4PlayerEnemyFactions)',
                                        types={0: 'Faction'}, self_type=ENEMY_LIST),
    'getpcenemyoffaction': dict(emit='TES4_FalloutCrime.TES4IsEnemy({p0}, TES4PlayerEnemyFactions)',
                                types={0: 'Faction'}, flags='cmp_bool', self_type=ENEMY_LIST),
    'getanimaction': dict(
        emit='0', note='{f} - Skyrim has no anim-action read (read as 0)',
        flags='zero_arg'),
    'getignorecrime': dict(
        emit='0', note='{f} - Skyrim has no ignore-crime read (read as 0)',
        flags='zero_arg'),
    'ignorecrime': dict(note='{f} {a} - Skyrim keeps no per-actor ignore-crime flag'),
    'isgoredisabled': dict(
        emit='0', note='{f} - Skyrim has no gore toggle (read as 0)',
        flags='zero_arg'),
    'iswin32': dict(
        emit='1', note='{f} - always the Windows build (read as 1)',
        flags='zero_arg'),
    'getxpfornextlevel': dict(
        emit='0', note='{f} - Skyrim has no XP curve read (read as 0)',
        flags='zero_arg'),
    'enablefasttravel': dict(emit='Game.EnableFastTravel({b0})', defaults={0: '1'}),
    'ispc1stperson': dict(emit='0', note='{f} - camera state is not a vanilla native (read as 0)',
                          flags='zero_arg'),
    'isps3': dict(emit='0', note='{f} - platform check (read as 0)', flags='zero_arg'),
    #: Radio broadcast state and the essential flag: Fallout 4's handlers (commands_falloutnv); else inert.
    'getbroadcaststate': dict(emit='0', note='{f} - a station broadcast state (read as 0)', flags='zero_arg'),
    'setbroadcaststate': dict(emit='0', note='{f} - a station broadcast state'),
    'isactorrefessential': dict(emit='0', note='{f} - the essential flag (read as 0)', flags='zero_arg'),
    'setcellimagespace': dict(note='{f} {a} - a cell keeps its image space'),
    'setzonerespawns': dict(note='{f} {a} - a zone keeps its respawn flag'),
    'setmerchantcontainer': dict(note='{f} {a} - a vendor keeps its chest'),
    'setactorrefessential': dict(note='{f} {a} - the essential flag'),
    'resetai': dict(emit='{ref}.EvaluatePackage()', subj='ACTOR',
                    flags='actor_only zero_arg'),
    'hasloaded3d': dict(emit='{ref}.Is3DLoaded()', subj='OBJREF', flags='zero_arg cmp_bool'),
    'getownerlasttarget': dict(emit='None', note='{f} - magic-effect owner target is not exposed (read as None)',
                               flags='zero_arg'),
    'gethasnote': dict(emit='Game.GetPlayer().GetItemCount({p0})', types={0: 'Book'}),
    'restoreav': dict(emit='RestoreActorValue', subj='MAP', flags='actor_only av'),
    'restoreactorvalue': dict(emit='RestoreActorValue', subj='MAP', flags='actor_only av'),
    'damageav': dict(emit='DamageActorValue', subj='MAP', flags='actor_only av'),
    'damageactorvalue': dict(emit='DamageActorValue', subj='MAP', flags='actor_only av'),
    #: The faction argument only picks the victim. See: docs/reference/fallout_crime_and_aggression.md#send-assault-alarm
    'sendassaultalarm': dict(
        emit='TES4_FalloutCrime.TES4AssaultAlarm({ref}, {a0}, {a1}, TES4TrackCrimeFactions, TES4PlayerEnemyFactions)',
        subj='ACTOR', types={1: 'Faction'}, defaults={0: 'None', 1: 'None'}, flags='actor_only actor_arg',
        self_type=(_TRACKED, ENEMY_LIST)),
    'ischild': dict(emit='{ref}.IsChild()', subj='ACTOR', flags='actor_only zero_arg bare_bool cmp_bool'),
    'getislockbroken': dict(emit='{ref}.IsLockBroken()', subj='OBJREF', flags='zero_arg bare_bool cmp_bool'),
    'getplayerteammate': dict(emit='{ref}.IsPlayerTeammate()', subj='ACTOR',
                              flags='actor_only zero_arg cmp_bool'),
    'rewardxp': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterXP", "", {f0})'),
    'setspecialpoints': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "special", {f0})'),
    #: Intense Training's `AddSpecialPoints 1`: points to add to the SPECIAL stats the player picks.
    'addspecialpoints': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "addspecial", {f0})'),
    'showlovetestermenuparams': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "special", {f0})'),
    #: FO3's baby book. Takes no parameter; CG01's `ssbmp 40` writes the 40-point total, the default.
    'showspecialbookmenu': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "special", {f0})',
                                defaults={0: '40'}),
    'ssbmp': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "special", {f0})',
                  defaults={0: '40'}),
    'settagskills': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "tags", {f0})'),
    'addtagskills': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "addtags", {f0})'),
    'showsleepwaitmenu': dict(note='{f} {a} - the menu opens from a bed'),
    'showtraitmenu': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "traits", 0.0)',
                          flags='zero_arg'),
    'showtraitselectmenu': dict(emit='Game.GetPlayer().SendModEvent("TESCharacterMenu", "traits", 0.0)',
                                flags='zero_arg'),
    'getplayername': dict(note="{f} - Skyrim's race menu names the character"),
    'sexchange': dict(note='{f} {a} - Skyrim Papyrus cannot change sex', subj='ACTOR'),
    'agerace': dict(note='{f} {a} - no younger or older race on Skyrim', subj='ACTOR'),
    'swaptexture': dict(note='{f} {a} - Skyrim Papyrus cannot swap a texture'),
    'addnote': dict(emit='Game.GetPlayer().AddItem({p0}, 1, False)', types={0: 'Book'}),
    'removenote': dict(emit='Game.GetPlayer().RemoveItem({p0}, 1, True)', types={0: 'Book'}),
    #: A REPU is a FormList of its globals; see TES4_Reputation.psc.
    'setreputation': dict(emit='TES4_Reputation.Set({p0}, {i1}, {f2})', types={0: 'FormList'}),
    'addreputation': dict(emit='TES4_Reputation.Add({p0}, {i1}, {f2})', types={0: 'FormList'}),
    'removereputation': dict(emit='TES4_Reputation.Remove({p0}, {i1}, {f2})', types={0: 'FormList'}),
    'addreputationexact': dict(emit='TES4_Reputation.AddExact({p0}, {i1}, {f2})', types={0: 'FormList'}),
    'removereputationexact': dict(emit='TES4_Reputation.RemoveExact({p0}, {i1}, {f2})',
                                  types={0: 'FormList'}),
    'getreputation': dict(emit='TES4_Reputation.Points({p0}, {i1})', types={0: 'FormList'}),
    'getreputationpct': dict(emit='TES4_Reputation.Pct({p0}, {i1})', types={0: 'FormList'}),
    'getreputationthreshold': dict(emit='TES4_Reputation.Threshold({p0}, {i1})', types={0: 'FormList'}),
    'rewardkarma': dict(emit='TES4Karma.Mod({f0})', self_type=('TES4Karma', 'GlobalVariable')),
    'isplayerinregion': dict(emit='0', note='{f} {a} - Skyrim has no region query (read as 0)'),
    'islimbgone': dict(emit='0', note='{f} {a} - Skyrim has no dismemberment query (read as 0)'),
    #: Challenges exist on Fallout 4 only (command_rows_fallout4, F3NV_Challenges).
    'unlockchallenge': dict(note='{f} {a} - Skyrim has no challenges'),
    'removerecurringfromchallenge': dict(note='{f} {a} - Skyrim has no challenges'),
    'incrementscriptedchallenge': dict(note='{f} {a} - Skyrim has no challenges'),
    'getchallengecompleted': dict(emit='0', note='{f} {a} - Skyrim has no challenges (read as 0)'),
    'showbartermenu': dict(emit='ShowBarterMenu', subj='MAP', flags='actor_only', max_args=0),
    'addperk': dict(emit='AddPerk', subj='MAP', flags='actor_only', max_args=1),
    'removeperk': dict(emit='RemovePerk', subj='MAP', flags='actor_only', max_args=1),
    'hasperk': dict(emit='HasPerk', subj='MAP', flags='actor_only cmp_bool', max_args=1),
    #: Rendered by commands_falloutnv.quest_native; the rows carry the Bool flags.
    'getobjectivedisplayed': dict(emit='IsObjectiveDisplayed', subj='MAP', bare=True,
                                  flags='bare_bool cmp_bool'),
    'getobjectivecompleted': dict(emit='IsObjectiveCompleted', subj='MAP', bare=True,
                                  flags='bare_bool cmp_bool'),
    'getobjectivefailed': dict(emit='IsObjectiveFailed', subj='MAP', bare=True,
                               flags='bare_bool cmp_bool'),
    #: The native without favors (no command mode), and FNV's companion wheel told. See: docs/fork/script_markers.md#built
    'setplayerteammate': dict(emit='F3NV_CompanionWheel.SetTeammate({ref}, {b0})', subj='ACTOR', defaults={0: '1'},
                              flags='actor_only'),
    'openteammatecontainer': dict(emit='{ref}.OpenInventory(True)', subj='ACTOR', flags='actor_only'),
    'removefromallfactions': dict(emit='{ref}.RemoveFromAllFactions()', subj='ACTOR',
                                  flags='actor_only zero_arg'),
    'sendtrespassalarm': dict(emit='{ref}.SendTrespassAlarm({a0})', subj='ACTOR', types={0: 'Actor'},
                              defaults={0: 'Game.GetPlayer()'}, flags='actor_only'),
    'addformtoformlist': dict(emit='{p0}.AddForm({p1})', types={0: 'FormList', 1: 'Form'}),
    'damageobject': dict(emit='{ref}.DamageObject({f0})', subj='OBJREF', defaults={0: '0.0'}),
    'do': dict(emit='{ref}.DamageObject({f0})', subj='OBJREF', defaults={0: '0.0'}),
    'resetquest': dict(emit='{p0}.Reset()', types={0: 'Quest'}),
    #: The weapon the actor holds is in the list. GetEquippedWeapon is None bare-handed; HasForm(None) is False.
    'isweaponinlist': dict(emit='({p0}.HasForm({ref}.GetEquippedWeapon()) as Int)', subj='ACTOR',
                           types={0: 'FormList'}, flags='actor_only'),
    #: Base plus permanent modifiers: the AV handler reads it as the base value. See: docs/fork/script_markers.md#permanent-av
    'getpermanentactorvalue': dict(emit='GetBaseActorValue', subj='MAP', flags='actor_only av av_read'),
    'getpermav': dict(emit='GetBaseActorValue', subj='MAP', flags='actor_only av av_read'),
    #: Skyrim has no casino: no game opens, no comp is owed (FO4 rows exist). See: docs/fork/script_markers.md#casino
    'getcasinowinningslevel': dict(emit='0'),
    'showblackjackmenuparams': dict(note='{f} {a} - Skyrim has no casino games'),
    'showroulettemenuparams': dict(note='{f} {a} - Skyrim has no casino games'),
    'showslotmachinemenuparams': dict(note='{f} {a} - Skyrim has no casino games'),
    'showcaravanmenu': dict(note='{f} {a} - Skyrim has no Caravan', subj='ACTOR'),
    'addcardtoplayer': dict(note='{f} - Skyrim has no Caravan'),
    'showrecipemenu': dict(note='{f} {a} - Skyrim has no FNV recipes'),
    #: MoveToMarkerWithFade converts to MoveTo, so the fade it waited on never plays. See: docs/fork/script_markers.md#moves
    'isimagespaceactive': dict(emit='0'),
    #: The calling reference's base object is in the list.
    'isinlist': dict(emit='({p0}.HasForm({ref}.GetBaseObject()) as Int)', subj='OBJREF', types={0: 'FormList'}),
    #: Fallout 4 natives only (command_rows_fallout4). See: docs/fork/fo4_plan_script_functions.md#decision-table
    'setcs': dict(note='SetCombatStyle'),
    'isplayergrabbedref': dict(emit='0', note='{f} {a} - Skyrim Papyrus has no grabbed-reference read (read as 0)',
                               flags='bare_bool cmp_bool'),
    'startcannibal': dict(note='{f} {a}'),
    'startmistersandman': dict(note='{f} {a}'),
    'playmusic': dict(note='{f} {a}'),
    'resetinventory': dict(note='{f} {a}'),
    'setrumble': dict(note='{f} {a}'),
    'setcriticalstage': dict(note='{f} {a}', subj='ACTOR'),
    'fireweapon': dict(note='{f} {a}'),
    'systemsave': dict(note='{f}'),
    'forcesave': dict(note='{f}'),
    'cleardestruction': dict(note='{f}'),
    'showbarbermenu': dict(note='{f}'),
    'showplasticsurgeonmenu': dict(note='{f}'),
    'createdetectionevent': dict(note='{f} {a}'),
    'exitgame': dict(note='{f}'),
    'detonateplacedexplosives': dict(note='{f}', flags='actor_only'),
    'disableallmines': dict(note='{f}'),
    'showallmapmarkers': dict(note='{f}'),
    'setminimaluse': dict(note='{f} {a}', subj='OBJREF'),
    'setlastextdooractivated': dict(note='{f} {a}'),
    'setvatstarget': dict(note='{f} {a}', subj='OBJREF'),
}
