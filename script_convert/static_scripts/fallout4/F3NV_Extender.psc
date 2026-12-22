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
