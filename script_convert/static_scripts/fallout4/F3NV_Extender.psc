ScriptName F3NV_Extender Native Hidden
{FOSE, xNVSE and JIP LN runtime natives backed by F3NV.dll (extender.cpp): per-script GetGameRestarted and GetGameLoaded flags, Data\ FileExists, and Data\Config\ INI read/write. See docs/fork/nvse_script_language.md}

Bool Function GameRestarted(String asScript) Global Native
{xNVSE/FOSE GetGameRestarted: True the first time asScript calls it after Fallout4.exe starts, False thereafter.}

Bool Function GameLoaded(String asScript) Global Native
{xNVSE/FOSE GetGameLoaded: True the first time asScript calls it after a save load or new game, False thereafter.}

Bool Function FileExists(String asPath, Bool abDirectory = False) Global Native
{JIP LN FileExists: True when Data\<asPath> exists as a file (or directory when abDirectory is True).}

Float Function GetINIFloat(String asSetting, String asFile = "", String asPlugin = "") Global Native
{JIP LN GetINIFloat: reads "Section:Key" from Data\Config\<asFile or asPlugin>.ini; 0.0 when absent.}

String Function GetINIString(String asSetting, String asFile = "", String asPlugin = "") Global Native
{JIP LN GetINIString: reads "Section:Key" from Data\Config\<asFile or asPlugin>.ini; "" when absent.}

Bool Function SetINIFloat(String asSetting, Float afValue, String asFile = "", String asPlugin = "") Global Native
{JIP LN SetINIFloat: writes afValue to "Section:Key" in Data\Config\<asFile or asPlugin>.ini.}

Bool Function SetINIString(String asSetting, String asValue, String asFile = "", String asPlugin = "") Global Native
{JIP LN SetINIString: writes asValue to "Section:Key" in Data\Config\<asFile or asPlugin>.ini.}

Int Function HexToInt(String asHex) Global Native
{Parses a hex FormID string ("0055BB" or "0x0055BB") to its 24-bit local FormID for Game.GetFormFromFile; 0 if invalid.}

; ---- JIP LN AuxiliaryVariable (auxvar.cpp) ----

Int Function AuxVarSize(Form akOwner, String asVar, String asPlugin = "") Global Native
{Number of elements stored in auxiliary variable asVar on akOwner (None = player).}

Int Function AuxVarType(Form akOwner, String asVar, Int aiIndex = 0, String asPlugin = "") Global Native
{Value type at aiIndex of asVar on akOwner: 0 none, 1 float, 2 form, 4 string.}

Float Function AuxVarGetFlt(Form akOwner, String asVar, Int aiIndex = 0, String asPlugin = "") Global Native
{Reads a float at aiIndex of auxiliary variable asVar on akOwner; 0.0 when absent or wrong type.}

Form Function AuxVarGetRef(Form akOwner, String asVar, Int aiIndex = 0, String asPlugin = "") Global Native
{Reads a form at aiIndex of auxiliary variable asVar on akOwner; None when absent or wrong type.}

String Function AuxVarGetStr(Form akOwner, String asVar, Int aiIndex = 0, String asPlugin = "") Global Native
{Reads a string at aiIndex of auxiliary variable asVar on akOwner; "" when absent or wrong type.}

Bool Function AuxVarSetFlt(Form akOwner, String asVar, Float afValue, Int aiIndex = 0, String asPlugin = "") Global Native
{Writes afValue at aiIndex (-1 appends) of auxiliary variable asVar on akOwner.}

Bool Function AuxVarSetRef(Form akOwner, String asVar, Form akValue, Int aiIndex = 0, String asPlugin = "") Global Native
{Writes akValue at aiIndex (-1 appends) of auxiliary variable asVar on akOwner.}

Bool Function AuxVarSetStr(Form akOwner, String asVar, String asValue, Int aiIndex = 0, String asPlugin = "") Global Native
{Writes asValue at aiIndex (-1 appends) of auxiliary variable asVar on akOwner.}

Int Function AuxVarErase(Form akOwner, String asVar, Int aiIndex = -1, String asPlugin = "") Global Native
{Erases element aiIndex (or whole variable when aiIndex < 0) of asVar on akOwner; remaining size or -1.}

Function AuxVarEraseAll(Form akOwner, Int aiType = 0, String asPlugin = "") Global Native
{Erases all auxiliary variables on akOwner for scope aiType (bit 0 temp, >1 public).}

; ---- JIP LN RefMap (auxvar.cpp) ----

Int Function RefMapSize(String asVar, String asPlugin = "") Global Native
{Number of entries stored in RefMap asVar.}

Int Function RefMapGetType(String asVar, Form akForm = None, String asPlugin = "") Global Native
{Value type for akForm (None = player) in RefMap asVar: 0 none, 1 float, 2 form, 4 string.}

Float Function RefMapGetFlt(String asVar, Form akForm = None, String asPlugin = "") Global Native
{Reads float value for akForm in RefMap asVar; 0.0 when absent.}

Form Function RefMapGetRef(String asVar, Form akForm = None, String asPlugin = "") Global Native
{Reads form value for akForm in RefMap asVar; None when absent.}

String Function RefMapGetStr(String asVar, Form akForm = None, String asPlugin = "") Global Native
{Reads string value for akForm in RefMap asVar; "" when absent.}

Bool Function RefMapSetFlt(String asVar, Float afValue, Form akForm = None, String asPlugin = "") Global Native
{Stores float afValue under akForm in RefMap asVar.}

Bool Function RefMapSetRef(String asVar, Form akValue, Form akForm = None, String asPlugin = "") Global Native
{Stores form akValue under akForm in RefMap asVar.}

Bool Function RefMapSetStr(String asVar, String asValue, Form akForm = None, String asPlugin = "") Global Native
{Stores string asValue under akForm in RefMap asVar.}

Int Function RefMapErase(String asVar, Form akForm = None, String asPlugin = "") Global Native
{Removes akForm from RefMap asVar; 1 if removed, 0 otherwise.}

Function RefMapDestroy(String asVar, String asPlugin = "") Global Native
{Destroys RefMap asVar and clears its iterator.}

Form Function RefMapFirst(String asVar, String asPlugin = "") Global Native
{Starts iterating RefMap asVar and returns its first key form, or None if empty.}

Form Function RefMapNext(String asVar, String asPlugin = "") Global Native
{Returns the next key form in RefMap asVar, or None at the end.}

; ---- xNVSE string operations & plugin version (extender.cpp) ----

Int Function StrLength(String asText) Global Native
{xNVSE sv_Length: character length of asText.}

Int Function StrFind(String asText, String asSub, Int aiStart = 0, Int aiLen = -1, Bool abCase = False) Global Native
{xNVSE sv_Find: 0-based index of asSub inside asText[aiStart..aiStart+aiLen), or -1 if absent.}

Int Function StrCount(String asText, String asSub, Int aiStart = 0, Int aiLen = -1, Bool abCase = False) Global Native
{xNVSE sv_Count: number of non-overlapping occurrences of asSub in asText[aiStart..aiStart+aiLen).}

String Function StrReplace(String asText, String asPair, Int aiStart = 0, Int aiLen = -1, Bool abCase = False) Global Native
{xNVSE sv_Replace: splits asPair on '|' ("old|new") and returns asText with occurrences replaced.}

String Function StrInsert(String asText, String asSub, Int aiPos = 0) Global Native
{xNVSE sv_Insert: inserts asSub into asText at 0-based index aiPos.}

String Function StrSub(String asText, Int aiStart, Int aiLen = -1) Global Native
{xNVSE sv_SubString: substring of asText starting at aiStart of length aiLen (-1 to end).}

Int Function StrCompare(String asA, String asB, Bool abCase = False) Global Native
{xNVSE sv_Compare: returns -1, 0 or 1 comparing asA and asB.}

String Function StrLower(String asText) Global Native
{xNVSE sv_ToLower: ASCII lowercase copy of asText.}

String Function StrUpper(String asText) Global Native
{xNVSE sv_ToUpper: ASCII uppercase copy of asText.}

String Function StrPercentify(String asText) Global Native
{xNVSE sv_Percentify: doubles every '%' in asText.}

Float Function PluginVersion(String asPlugin) Global Native
{xNVSE GetPluginVersion: returns emulated version for supported FOSE/NVSE plugins, else 0.0.}

; ---- JIP LN string keywords (auxvar.cpp) ----

Function AssignKeyword(Form akForm, String asKeyword) Global Native
{JIP LN AssignKeyword: tags akForm with string keyword asKeyword.}

Bool Function HasKeyword(Form akForm, String asKeyword) Global Native
{JIP LN HasKeyword: True if akForm (or its base object) carries string keyword asKeyword.}

Form[] Function GetKeywordForms(String asKeyword) Global Native
{JIP LN GetKeywordForms: all live forms currently tagged with string keyword asKeyword.}

; ---- NewGame gate, INI defaults, leveled lists, base containers and faction reactions (extender.cpp) ----

Bool Function NewGame(String asScript) Global Native
{True once per script after F4SE kMessage_NewGame (cleared on save load); powers SetEventHandler "NewGame".}

Float Function GetINIFloatOrDefault(String asSetting, String asFile = "", String asPlugin = "", Float afDefault = 0.0) Global Native
{JIP LN GetINIFloatOrDefault(_Cached): reads float from Data\Config\<file or plugin>.ini, or afDefault when absent.}

String Function GetINIStringOrDefault(String asSetting, String asFile = "", String asPlugin = "", String asDefault = "") Global Native
{JIP LN GetINIStringOrDefault(_Cached): reads string from Data\Config\<file or plugin>.ini, or asDefault when absent.}

Int Function LeveledListRemoveForm(Form akList, Form akItem) Global Native
{JIP LN LeveledListRemoveForm: removes all entries matching akItem from leveled list akList; count removed.}

Int Function LeveledListReplaceForm(Form akList, Form akOld, Form akNew) Global Native
{JIP LN LeveledListReplaceForm: replaces entries matching akOld with akNew in leveled list akList; count replaced.}

Bool Function LeveledListHasForm(Form akList, Form akItem, Bool abDeep = False) Global Native
{JIP LN LeveledListHasForm(Deep): True if leveled list akList contains akItem (recursing when abDeep is True).}

Int Function BaseGetItemCount(Form akContainer, Form akItem) Global Native
{JIP LN BaseGetItemCount: total count of akItem on base NPC or container akContainer.}

Bool Function BaseAddItem(Form akContainer, Form akItem, Int aiCount = 1) Global Native
{JIP LN BaseAddItem: adds aiCount of akItem to base NPC or container akContainer.}

Int Function BaseRemoveItem(Form akContainer, Form akItem, Int aiCount = -1) Global Native
{JIP LN BaseRemoveItem: removes up to aiCount (all when < 0) of akItem from base NPC or container akContainer.}

Int Function GetFactionCombatReaction(Form akFaction1, Form akFaction2) Global Native
{FNV GetFactionCombatReaction: 0 Neutral, 1 Enemy, 2 Ally, 3 Friend between akFaction1 and akFaction2.}

; ---- FOSE/xNVSE/JIP mod index, BuildRef, messages, weapon/armor traits, enchantments, keys & math ----

Int Function GetModIndex(String asModName) Global Native
{FOSE/xNVSE GetModIndex: load-order index of asModName (0..254), or 255 when not loaded.}

Form Function BuildRef(Int aiModIndex, Int aiFormID) Global Native
{FOSE/xNVSE BuildRef: looks up Form with load-order byte aiModIndex and 24-bit local ID aiFormID.}

Form Function QuestNamed(String asName) Global Native
{The quest with editor name asName (any case) in any loaded plugin; None without one.}

Int Function GetMessageFlags(Form akMessage) Global Native
{JIP LN GetMessageFlags: bit flags of BGSMessage akMessage.}

Bool Function SetMessageFlags(Form akMessage, Int aiFlags) Global Native
{JIP LN SetMessageFlags: sets bit flags of BGSMessage akMessage.}

Bool Function SetMessageDisplayTime(Form akMessage, Int aiSeconds) Global Native
{JIP LN SetMessageDisplayTime: sets notification display time (seconds) of BGSMessage akMessage.}

Bool Function SetWeaponReach(Form akWeapon, Float afReach) Global Native
{xNVSE SetWeaponReach: sets melee reach of weapon akWeapon.}

Bool Function SetArmorAR(Form akArmor, Int aiRating) Global Native
{xNVSE SetArmorAR: sets base armor rating of armor akArmor.}

Form Function GetObjectEffect(Form akForm) Global Native
{FOSE/xNVSE GetObjectEffect: returns the EnchantmentItem on weapon or armor akForm, or None.}

Bool Function SetObjectEffect(Form akForm, Form akEffect = None) Global Native
{JIP LN SetObjectEffect: sets (or clears when None) the EnchantmentItem on weapon or armor akForm.}

Bool Function IsPowerArmor(Form akForm) Global Native
{FOSE/xNVSE IsPowerArmor: True when armor akForm carries the Fallout 4 power armor keyword.}

Float Function Fmod(Float afA, Float afB) Global Native
{xNVSE Fmod: floating-point remainder of afA / afB (0.0 when afB == 0).}

Bool Function SetOpenKey(Form akRef, Form akKey = None) Global Native
{xNVSE SetOpenKey: sets the key required to unlock reference akRef (if it carries ExtraLock).}

; ---- Math, char-class, string regex/split, weapon/armor traits, leveled lists & form flags (extender_traits.cpp) ----

Float Function MathOp(Int aiOp, Float afA, Float afB = 0.0) Global Native
{Indexed math op: 0 atan2, 1 datan2, 2 sinh, 3 cosh, 4 tanh, 5 dsinh, 6 dcosh, 7 dtanh, 8 log10.}

Bool Function CharTest(Int aiOp, Int aiCode) Global Native
{ASCII char test: 0 digit, 1 letter, 2 printable, 3 punctuation, 4 uppercase.}

String Function AsciiToChar(Int aiCode) Global Native
{xNVSE AsciiToChar: 1-character string for ASCII code aiCode, or "".}

Int Function CharToAscii(String asText) Global Native
{xNVSE CharToAscii: ASCII code of the first character of asText, or 0.}

String Function NumToHex(Int aiVal, Int aiWidth = 8) Global Native
{xNVSE NumToHex: uppercase hexadecimal representation of aiVal padded to aiWidth digits.}

Float Function ToNumber(String asText, Bool abHex = False) Global Native
{xNVSE ToNumber / sv_ToNumeric: parses decimal (or hex when abHex) string to Float.}

String Function StrErase(String asText, Int aiStart, Int aiLen = -1) Global Native
{xNVSE sv_Erase: removes aiLen characters (or to end when < 0) starting at aiStart.}

Int Function StrGetChar(String asText, Int aiPos) Global Native
{xNVSE sv_GetChar: ASCII code at 0-based index aiPos, or -1 if out of bounds.}

String Function StrTrim(String asText) Global Native
{xNVSE sv_Trim: strips leading and trailing ASCII whitespace.}

String[] Function StrSplit(String asText, String asDelim) Global Native
{xNVSE sv_Split: splits asText on any delimiter character in asDelim.}

String Function StrRegex(Int aiOp, String asText, String asPattern, String asReplace = "") Global Native
{xNVSE sv_RegexMatch/Search/Replace: 0 match ("1"/""), 1 search, 2 replace.}

Float Function GetWeaponFloat(Form akWeapon, Int aiTrait) Global Native
{Reads an indexed numeric trait from TESObjectWEAP::weapData.}

Bool Function SetWeaponFloat(Form akWeapon, Int aiTrait, Float afValue) Global Native
{Writes an indexed numeric trait on TESObjectWEAP::weapData.}

Form Function GetWeaponForm(Form akWeapon, Int aiTrait) Global Native
{Reads an indexed form trait from TESObjectWEAP::weapData (0 ammo, 1 projectile).}

Form Function ProjectileForm(Form akProjectile, Int aiTrait) Global Native
{Who fired a projectile in the world (0) or the weapon it came from (1); None for anything else.}

Bool Function SetWeaponForm(Form akWeapon, Int aiTrait, Form akValue) Global Native
{Writes an indexed form trait on TESObjectWEAP::weapData (0 ammo, 1 projectile).}

Int Function GetArmorInt(Form akArmor, Int aiTrait) Global Native
{Reads an indexed integer trait from TESObjectARMO (0 AR, 1 bipedMask, 2 armorClass, 3 health, 4 value).}

Bool Function SetArmorInt(Form akArmor, Int aiTrait, Int aiValue) Global Native
{Writes an indexed integer trait on TESObjectARMO (0 AR, 1 bipedMask, 2 armorClass, 3 health, 4 value).}

Bool Function LeveledListClear(Form akList) Global Native
{JIP LN LeveledListClear: empties all base and script-added entries of leveled list akList.}

Int Function LeveledListCount(Form akList) Global Native
{xNVSE GetNumLevItems / JIP LListGetCount: total entry count of leveled list akList.}

Form Function LeveledListGetNthForm(Form akList, Int aiIndex) Global Native
{xNVSE GetNthLevItem / JIP LListGetNthForm: form at 0-based index aiIndex in leveled list akList.}

Bool Function LeveledListSetNthForm(Form akList, Int aiIndex, Form akForm) Global Native
{xNVSE SetNthLevItem / JIP LListSetNthForm: replaces form at aiIndex in leveled list akList.}

Int Function LeveledListNthInt(Form akList, Int aiIndex, Int aiField, Bool abWrite = False, Int aiValue = 0) Global Native
{Reads/writes level (0) or count (1) at aiIndex in leveled list akList.}

Bool Function LeveledListRemoveNth(Form akList, Int aiIndex) Global Native
{JIP LListRemoveNthForm: removes entry at 0-based index aiIndex from leveled list akList.}

Int Function LeveledListFind(Form akList, Form akForm = None, Int aiLevel = -1) Global Native
{Returns 0-based index of first entry matching akForm (or aiLevel when akForm is None), else -1.}

Int Function LeveledListTrait(Form akList, Int aiField, Bool abWrite = False, Int aiValue = 0) Global Native
{Reads/writes chanceNone (0) or flags (1) on leveled list akList.}

String Function FormIDString(Form akForm) Global Native
{xNVSE GetFormIDString: 8-digit uppercase hex FormID of akForm.}

Form Function StringToForm(String asHex) Global Native
{xNVSE StringToRef: looks up Form by full 8-digit hex FormID string.}

Int Function SourceModIndex(Form akForm) Global Native
{xNVSE GetSourceModIndex: load-order byte (0..254) of akForm, or 255 when None.}

Int Function FormFlags(Form akForm, Int aiOp, Int aiValue = 0) Global Native
{Reads/writes TESForm::flags: 0 low16, 1 high16, 2 setLow16, 3 setHigh16, 4 get, 5 set, 6 testBit, 7 setBit, 8 clearBit.}

; ---- INI sections, directory listing, JSON Pointer reader & custom event bus (extender_io.cpp) ----

String[] Function GetINISectionNames(String asFile = "", String asPlugin = "") Global Native
{JIP LN GetINISectionNames: all section headers in Data\Config\<file or plugin>.ini.}

String[] Function GetINISectionKeys(String asSection, String asFile = "", String asPlugin = "") Global Native
{Key names in section asSection of Data\Config\<file or plugin>.ini (paired with GetINISectionVals).}

String[] Function GetINISectionVals(String asSection, String asFile = "", String asPlugin = "") Global Native
{Values in section asSection of Data\Config\<file or plugin>.ini (paired with GetINISectionKeys).}

Bool Function HasINISetting(String asSetting, String asFile = "", String asPlugin = "") Global Native
{JIP LN HasINISetting: True if "Section:Key" exists in Data\Config\<file or plugin>.ini.}

Bool Function RemoveINIKey(String asSetting, String asFile = "", String asPlugin = "") Global Native
{JIP LN RemoveINIKey: deletes "Section:Key" from Data\Config\<file or plugin>.ini.}

Bool Function RemoveINISection(String asSection, String asFile = "", String asPlugin = "") Global Native
{JIP LN RemoveINISection: deletes section asSection from Data\Config\<file or plugin>.ini.}

String[] Function ListDirectory(String asRelDir, String asPattern = "*", Bool abFolders = False) Global Native
{JIP LN GetFilesInFolder / GetFoldersInFolder: sorted entries under Data\<asRelDir> matching wildcard asPattern.}

String Function ReadJSONString(String asRelPath, String asPointer, String asDefault = "") Global Native
{JohnnyGuitar ReadFromJSON: reads string at JSON Pointer asPointer from Data\<asRelPath>, or asDefault.}

Float Function ReadJSONFloat(String asRelPath, String asPointer, Float afDefault = 0.0) Global Native
{JohnnyGuitar ReadFromJSON: reads numeric value at JSON Pointer asPointer from Data\<asRelPath>, or afDefault.}

Bool Function RegisterCustomEvent(String asEvent, Form akHost, String asScript, String asFunc) Global Native
{Registers a custom event listener (akHost = None for Global function) for DispatchEvent.}

Bool Function UnregisterCustomEvent(String asEvent, Form akHost, String asScript, String asFunc) Global Native
{Removes a previously registered custom event listener.}

Form[] Function GetCustomEventHosts(String asEvent) Global Native
{Host forms registered for custom event asEvent (None entry = Global callback).}

String[] Function GetCustomEventScripts(String asEvent) Global Native
{Script names registered for custom event asEvent.}

String[] Function GetCustomEventFuncs(String asEvent) Global Native
{Function names registered for custom event asEvent.}

; ---- GMST writer, DataHandler form scans (GLTA), Perks, Factions, NPC Karma & MagicItem effects (extender_io.cpp) ----

Bool Function SetNumericGameSetting(String asName, Float afValue) Global Native
{xNVSE SetNumericGameSetting: updates a Float, Int or Bool FO4 game setting by name.}

Int Function GetLoadedTypeCount(Int aiFnvType) Global Native
{How many forms of FO3/FNV record type code aiFnvType the converted plugins hold; 42 (NPC) and 45 (leveled NPC) count creatures too, so 43 and 44 are 0.
See: docs/fork/nvse_script_language.md#loaded-type}

ObjectReference[] Function RefsInArea(Int aiFnvType, Int aiDepth, Cell akCell, Float afDistance, Float afAngle, Form akBase, ObjectReference akFrom) Global Native
{xNVSE GetRefs and GetRefsInCell: up to 120 references, the nearest when there are more.
See: docs/fork/nvse_script_language.md#get-refs}

Form[] Function GetLoadedTypeSlice(Int aiFnvType, Int aiStart, Int aiCount = 100) Global Native
{Up to 120 of the forms GetLoadedTypeCount counts, from aiStart.}

Int Function GetFormType(Form akForm) Global Native
{xNVSE GetType: the FO3/FNV record type code of akForm, or of a reference's base (40 weapon, 24 armor, 41 ammo, 42 person, 43 creature); 0 when it has none.}

; ---- Events and menus (events.cpp) ----

Bool Function ListenForEvent(String asEvent, Form akHost, String asScript, String asFunc, Form akFirst = None, Form akSecond = None) Global Native
{xNVSE SetEventHandler for an event of any reference: OnStartCombat, OnDeath, OnHit, OnLoad, OnMagicEffectHit, OnSell, OnFastTravel, OnCrosshairOn or OnCrosshairOff (the last two with an FNV type code after a colon, if any). Calls asFunc(Form, Form) of akHost's asScript while the event's forms pass the filters (a form, a base or a FormList).
See: docs/fork/nvse_script_language.md#engine-events}

Bool Function StopListening(String asEvent, Form akHost, String asScript, String asFunc, Form akFirst = None, Form akSecond = None) Global Native
{Ends ListenForEvent; a filter left out ends every filter's.}

Bool Function ListenForStat(Form akHost, String asScript, String asFunc, Bool abOn, Form akValue, Int aiCode, Int aiFlags = 0, Form akWho = None) Global Native
{JohnnyGuitar SetOnActorValueChangeEventHandler: while abOn, calls asFunc(aiCode, old, new) of akHost's asScript when akValue changes on the player (akWho), or asFunc(who, aiCode, old, new) for anyone else akWho passes (None for all). aiFlags 1: no rounding down, 2: the value really held.
See: docs/fork/nvse_script_language.md#actor-value-events}

Bool Function ListenForActivation(Form akHost, String asScript, String asFunc, Bool abOn, Form akRef = None, Form akBy = None, Int aiGoing = -1, Int aiPriority = 1) Global Native
{ShowOff OnPreActivate: while abOn, asks asFunc(ref, by, going) of akHost's asScript before akBy activates akRef (a reference, a base, a FormList or None), the highest aiPriority first; True stops it. aiGoing 1: only while nothing stopped it.
See: docs/fork/nvse_script_language.md#before-activation}

Function ActivationAnswered(Int aiHeld, Bool abStops) Global Native
{TES4Polyfill.ActivationEvent's answer for held activation aiHeld.}

Function ButtonBox(String asText, Form akHost, String asScript, String asFunc) Global Native
{JIP LN MessageBoxExAlt: a message box of "^title^text|button|button" (title and buttons optional); calls asFunc(the button's number, from 0) of akHost's asScript.}

String Function FormatText(String asFormat, Int aiValues = 0, String asA = "", String asB = "", String asC = "", String asD = "") Global Native
{asFormat with xNVSE's specifiers printed, the first aiValues of them from asA to asD; the converter fills a format it knows.
See: docs/fork/nvse_script_language.md#message-text}

ObjectReference Function MenuReference(Int aiMenu) Global Native
{The container (1008) or vendor (1053) of the open menu; once the barter menu has closed, the vendor of the last sale.}

ObjectReference Function CrosshairRef() Global Native
{xNVSE GetCrosshairRef: the reference the crosshair is on, near enough to activate; None for none.
See: docs/fork/nvse_script_language.md#crosshair}

Bool Function CompassHostile(ObjectReference akActor) Global Native
{JohnnyGuitar IsCompassHostile: whether the compass shows akActor as an enemy.
See: docs/fork/nvse_script_language.md#compass}

Bool Function LoadDoor(ObjectReference akRef) Global Native
{xNVSE IsLoadDoor: whether akRef leads to another place.}

ObjectReference Function TeleportDoor(ObjectReference akDoor) Global Native
{JIP LN GetTeleportDoor: the door akDoor leads to; None when it leads nowhere.
See: docs/fork/nvse_script_language.md#load-doors}

ObjectReference Function CustomMapMarker() Global Native
{JohnnyGuitar GetCustomMapMarker: the marker the player set on the map; None for none.}

ObjectReference Function RefInSight(Float afMin, Float afMax) Global Native
{ObjectUnderReticle: the first reference of any kind on the crosshair's line from afMin to afMax units away; None when that is the ground or nothing.}

Float[] Function AimPoint(Float afMax) Global Native
{Where a shot along the crosshair would end: X, Y and Z of the first thing up to afMax units away, else of that far end; empty when no loaded cell holds the spot.
See: docs/fork/nvse_script_language.md#crosshair}

Int Function SoldCount(Form akItem) Global Native
{How many of akItem the player's last sale of it moved, while a script listens for OnSell.}

; ---- Keys, controls and the main loop (input.cpp) ----

Bool Function ListenForInput(String asEvent, Form akHost, String asScript, String asFunc, Bool abOn, Int aiCode) Global Native
{JIP LN's key and control handlers, xNVSE's OnButtonDown and OnButtonUp: asEvent is OnKeyDown, OnKeyUp, OnControlDown, OnControlUp, OnButtonDown, OnButtonUp, OnTriggerDown or OnTriggerUp. Calls asFunc(Int) of akHost's asScript for key, control, button mask or trigger (0 left, 1 right) aiCode; off with -1 ends every code's.
See: docs/fork/nvse_script_language.md#input}

Function SetMainLoop(Form akHost, String asScript, String asFunc, Bool abOn, Int aiFrames, Int aiModes, ObjectReference akRef) Global Native
{JIP LN SetGameMainLoopCallback: calls asFunc(akRef, the player for None) of akHost's asScript every aiFrames frames, counted at 60 a second. aiModes adds 1 for game mode, 2 for menu mode and 8 to end it when a game loads.}

Function LoopDone(Int aiLoop) Global Native
{SetMainLoop's function returned, so its next turn may come.}

Bool Function KeyPressed(Int aiKey) Global Native
{xNVSE IsKeyPressed: whether the game takes the key with DirectInput scan code aiKey, or a mouse button from 256, as down: SwitchOffKey hides it, HoldKey counts.}

Bool Function ControlPressed(Int aiControl) Global Native
{xNVSE IsControlPressed: whether what the player bound to FNV control aiControl is down.}

Int Function ControlKey(Int aiControl, Bool abMouse) Global Native
{xNVSE GetControl, or GetAltControl for abMouse: the key, or mouse button from 0, of FNV control aiControl; -1 for none.}

Function SwitchOffKey(Int aiKey, Bool abOff, Int aiMask) Global Native
{xNVSE DisableKey, or EnableKey with abOff False: the game stops hearing key aiKey until it closes; key handlers still do. aiMask 1 is the player's presses, 2 TapKey's and HoldKey's, 0 or 3 both.
See: docs/fork/nvse_script_language.md#switched-keys}

Function SwitchOffControl(Int aiControl, Bool abOff, Int aiMask) Global Native
{xNVSE DisableControl and EnableControl: SwitchOffKey on the key and mouse button the player bound to FNV control aiControl.}

Bool Function KeyOff(Int aiKey) Global Native
{xNVSE IsKeyDisabled: whether SwitchOffKey or SwitchOffControl has key aiKey off.}

Bool Function ControlOff(Int aiControl) Global Native
{xNVSE IsControlDisabled: whether SwitchOffControl has FNV control aiControl off.}

Function HoldKey(Int aiKey, Bool abDown) Global Native
{xNVSE HoldKey, or ReleaseKey for False: the game takes key aiKey as held down until it is released.}

Function TapKey(Int aiKey) Global Native
{xNVSE TapKey: the game hears key aiKey pressed for one frame.}

Bool Function TapControl(Int aiControl) Global Native
{xNVSE TapControl: TapKey on the mouse button or else the key of FNV control aiControl. Whether it has one.}

; ---- EditorIDs (names.cpp) and water (water.cpp) ----

Form Function FormNamed(String asName, String asPlugin = "") Global Native
{JohnnyGuitar EditorIDToFormID of a name only the running script knows: the record of asPlugin, of its masters, then of any loaded plugin.
See: docs/fork/nvse_script_language.md#name-tables}

Form Function FormNamedIn(String asName, String asPlugin) Global Native
{EditorIDToFormID or GetFormFromMod of a record the converter found: asPlugin's record of that name, whatever its FormID here.}

String Function EditorIDOf(Form akForm) Global Native
{JohnnyGuitar GetEditorID: akForm's EditorID, or its base's for a reference without one; "" when neither is known.}

Float Function WaterImmersion(ObjectReference akActor) Global Native
{JIP LN GetWaterImmersionPerc: how much of akActor's height is under water, 0.0 to 1.0.}

; ---- Sounds a script plays (sounds.cpp; docs/fork/nvse_script_language.md#stop-sound) ----

Function StopSound(Form akSound, ObjectReference akRef = None) Global Native
{JIP LN StopSound: stops akSound where a script plays it, from akRef or from anywhere without one.}

Bool Function IsSoundPlaying(Form akSound, ObjectReference akRef = None) Global Native
{JIP LN IsSoundPlaying: whether akSound, played by a script from akRef or from anywhere, is still playing.}

; ---- Texts (texts.cpp) ----

Bool Function IsQuestItem(Form akItem) Global Native
{xNVSE IsQuestItem: True when the item, or a placed item's base, is a quest item. See docs/fork/fo4_pipeline.md#quest-items}

Bool Function SetQuestItem(Form akItem, Bool abQuest) Global Native
{FO3/FNV SetQuestObject: whether the player is kept from dropping, selling and storing akItem, which then weighs nothing. Kept in the save; False when akItem is not an item.}

Bool Function ReleaseQuestItem(Form akItem) Global Native
{Let the player drop akItem, whose quest already released it in a game saved before SetQuestItem; not an item SetQuestItem was called on. True when released. See docs/fork/fo4_pipeline.md#quest-item-releases}

Form[] Function QuestItems(ObjectReference akHolder) Global Native
{The quest items akHolder has when it is the player; empty for anyone else.}

Bool Function SetFormDescription(Form akForm, String asText) Global Native
{JIP LN SetFormDescription: what the game shows as akForm's description until it closes; False when it has none.
See: docs/fork/nvse_script_language.md#texts}

Function SetMessageDisabled(Form akMessage, Bool abDisabled) Global Native
{JIP LN SetMessageDisabled: whether akMessage, or each message of a FormList, shows nothing until the game closes.}

Bool Function GetMessageDisabled(Form akMessage) Global Native
{Whether SetMessageDisabled has disabled akMessage.}

Bool Function SetObjectiveText(Form akQuest, Int aiIndex, String asText) Global Native
{JIP LN SetObjectiveText: objective aiIndex's text until the game closes; False when akQuest has no such objective.}

Function SetWeaponDrawn(Actor akActor, Bool abDrawn) Global Native
{Asks akActor to draw its weapon, or to put it away, which FO4 Papyrus cannot; the game may refuse (RetryWeapon).}

Bool Function RetryWeapon(Actor akActor) Global Native
{Asks again for a draw or holster the game refused; True while it still waits. Does nothing when none is waiting.}

Int Function GetPerkTrait(Form akPerk, Int aiTrait) Global Native
{Reads BGSPerk byte field: 0 trait, 1 playable, 2 hidden, 3 perkLevel, 4 numRanks.}

Bool Function SetPerkTrait(Form akPerk, Int aiTrait, Int aiValue) Global Native
{Writes BGSPerk byte field: 0 trait, 1 playable, 2 hidden, 3 perkLevel, 4 numRanks.}

Function SetCellImageSpace(Cell akCell, String asImageSpace) Global Native
{Gives akCell the image space of that FO3/FNV name, kept in the save.
See: docs/fork/fo4_pipeline.md#place-commands}

Function SetZoneRespawns(EncounterZone akZone, Bool abRespawns) Global Native
{Whether akZone's cells may reset, kept in the save.
See: docs/fork/fo4_pipeline.md#place-commands}

Function SetCellName(Cell akCell, Form akNamed) Global Native
{Gives akCell the name of akNamed (a message's title), kept in the save.
See: docs/fork/fo4_pipeline.md#place-commands}

Bool Function DispelItem(Actor akActor, Form akItem) Global Native
{Ends akActor's effects from akItem, a chem, enchantment or spell; whether it had any.
See: docs/fork/fo4_pipeline.md#place-commands}

Function Reset3DState(ObjectReference akRef) Global Native
{FO3/FNV Reset3DState: akRef's animations stop, its first one at its start, and the save forgets them.
See: docs/fork/fo4_pipeline.md#place-commands}

Function SetMinimalUse(ObjectReference akDoor, Bool abMinimal) Global Native
{FO3/FNV SetMinimalUse: whether paths avoid the doors of akDoor's base.
See: docs/fork/fo4_pipeline.md#place-commands}

Function SetLastExteriorDoor(ObjectReference akDoor) Global Native
{The player, inside, is at akDoor on the world map. TES4Polyfill.SetLastExteriorDoor waits until they are inside.
See: docs/fork/fo4_pipeline.md#place-commands}

Function ShowSleepWaitMenu(Bool abSleep) Global Native
{Opens the game's sleep or wait menu without a bed or chair, where it may.
See: docs/fork/fo4_pipeline.md#place-commands}

Function PassHours(Int aiHours) Global Native
{The player rests aiHours where they stand: time, AI and effects, then a bed's healing. Game.PassTime always passes 100.
See: docs/fork/script_markers.md#setpcsleephours}

Function SetMerchantChest(Actor akVendor, ObjectReference akChest) Global Native
{Makes akChest the merchant chest of akVendor's vendor faction, kept in the save.
See: docs/fork/fo4_pipeline.md#merchant-chests}

Float[] Function Ask(String asCheck, ObjectReference akRef, Form akForm, Int aiValue) Global Native
{What the game's condition function asCheck answers about akRef, its parameter akForm or else aiValue; empty when it
cannot be asked.
See: docs/fork/fo4_pipeline.md#engine-checks}

Bool Function IdlePlaying(Actor akActor) Global Native
{FO3/FNV IsIdlePlaying: whether an idle runs on akActor, whoever started it. The game's own condition always says no.
See: docs/fork/fo4_pipeline.md#engine-checks}

Function ForceSneak(Actor akActor, Bool abSneak) Global Native
{FO3/FNV SetForceSneak: whether akActor sneaks whatever its package says, until told otherwise.
See: docs/fork/script_markers.md#setforcesneak}

Bool Function SneakForced(Actor akActor) Global Native
{FO3/FNV GetForceSneak: whether akActor was told to sneak (ForceSneak).}

Function DetonatePlaced(Actor akBy) Global Native
{FNV DetonatePlacedExplosives: the charges akBy placed that wait for a detonator (C-4) go off.
See: docs/fork/fo4_thrown_weapons.md#timers}

Function DisarmMines() Global Native
{FO3 DisableAllMines: every mine laid is disarmed, without a sound, XP or a count.
See: docs/reference/fallout_explosives.md#disarm-all}

Bool Function QuestFailed(Form akQuest) Global Native
{GetQuestFailed: whether akQuest was failed, by a stage or by FailQuest.
See: docs/fork/nvse_script_language.md#quest-failed}

Function FailQuest(Form akQuest) Global Native
{JIP LN FailQuest: marks akQuest failed and completed, unless it already is completed.}

Bool Function QuestOver(Form akQuest) Global Native
{Whether a stage set on akQuest leaves it stopped, as in FO3/FNV: stopped, completed and no repeated stages.
See: docs/reference/fallout_quests.md#started-again}

Int Function GetFactionFlags(Form akFaction) Global Native
{JIP LN GetFactionFlags: reads TESFaction::data.flags bitmask.}

Bool Function SetFactionFlags(Form akFaction, Int aiFlags) Global Native
{JIP LN SetFactionFlags: writes TESFaction::data.flags bitmask.}

Bool Function SetBaseKarma(Form akNpc, Int aiKarma) Global Native
{JIP LN SetBaseKarma: updates FNV alignment keywords on akNpc based on aiKarma and fAlign thresholds.}

Int Function GetNumEffects(Form akItem) Global Native
{xNVSE GetNumEffects: number of EffectItems on an AlchemyItem, Spell, Enchantment or Ingredient.}

Form Function GetNthEffectBase(Form akItem, Int aiIndex) Global Native
{xNVSE GetNthEffectBase: EffectSetting (MagicEffect) of the aiIndex-th effect on akItem.}

Bool Function RemoveNthEffect(Form akItem, Int aiIndex) Global Native
{xNVSE RemoveNthEffect: removes the aiIndex-th effect entry from akItem.}

Bool Function AddNewEffect(Form akItem, Form akEffect, Int aiDuration = 0, Float afMagnitude = 0.0) Global Native
{xNVSE AddNewEffect: appends a new EffectItem for MagicEffect akEffect to akItem.}
