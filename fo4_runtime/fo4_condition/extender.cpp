// F3NV: FOSE/xNVSE/JIP LN runtime natives in F3NV.dll (docs/fork/nvse_script_language.md):
// per-script GetGameRestarted / GetGameLoaded tracking, Data\ FileExists, and Data\Config\ INI read/write.
// Uses only F4SE messaging, the Papyrus VM and Win32 APIs (no game exe offsets).
#include "condition.h"

#include "f4se/GameAPI.h"
#include "f4se/GameData.h"
#include "f4se/GameExtraData.h"
#include "f4se/GameFormComponents.h"
#include "f4se/GameRTTI.h"
#include "f4se/GameTypes.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"

#include <windows.h>

#include <cctype>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <mutex>
#include <string>
#include <unordered_set>

namespace fs = std::filesystem;

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";

std::mutex g_extLock;
std::unordered_set<std::string> g_restartedSeen;
std::unordered_set<std::string> g_loadedSeen;
std::unordered_set<std::string> g_newGameSeen;
std::unordered_set<std::string> g_startedNow;     // scripts that did their start-up work since the game was launched
std::unordered_set<std::string> g_startedInSave;  // and those that did it in the playthrough being played (co-save)
bool g_isNewGame = true;  // F4SE tells of the main menu's New and of loads, not of a game a coc starts
const char *INI_MISSING = "\x01__F3NV_MISSING__";

static_assert(sizeof(TESLeveledList) == 0x30, "TESLeveledList size mismatch");
static_assert(sizeof(TESLeveledList::Entry) == 0x18, "TESLeveledList::Entry size mismatch");
static_assert(offsetof(TESLevItem, leveledList) == 0x68, "TESLevItem::leveledList offset mismatch");
static_assert(sizeof(TESContainer) == 0x18, "TESContainer size mismatch");

std::string Lower(const char *s) {
    std::string out;
    if (!s) return out;
    out.reserve(std::strlen(s));
    for (; *s; ++s) out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(*s))));
    return out;
}

fs::path GameData() {
    char path[MAX_PATH];
    DWORD len = GetModuleFileNameA(nullptr, path, MAX_PATH);
    if (!len || len >= MAX_PATH) return {};
    return fs::path(path).parent_path() / "Data";
}

// Normalize a relative Data\ path: '/' -> '\', strip leading slashes, reject '..' components.
bool SafeRelative(const char *raw, fs::path &out) {
    if (!raw || !*raw) return false;
    std::string s(raw);
    for (char &c : s) {
        if (c == '/') c = '\\';
    }
    size_t start = 0;
    while (start < s.size() && s[start] == '\\') ++start;
    s = s.substr(start);
    if (s.empty() || (s.size() >= 2 && s[1] == ':')) return false;
    fs::path rel(s);
    for (const auto &part : rel) {
        if (part == "..") return false;
    }
    out = std::move(rel);
    return true;
}

// Remember that script `key` did its start-up work, under g_extLock.
void NoteStarted(const std::string &key) {
    g_startedNow.insert(key);
    g_startedInSave.insert(key);
}

// xNVSE GetGameRestarted (Commands_Game.cpp): true once per process launch for each calling script, and again in a save
// the start-up work was never done in (OnExtenderGameLoaded).
bool GameRestarted(StaticFunctionTag *, BSFixedString script) {
    std::string key = Lower(script.c_str());
    if (key.empty()) return false;
    std::lock_guard<std::mutex> hold(g_extLock);
    NoteStarted(key);
    return g_restartedSeen.insert(std::move(key)).second;
}

// xNVSE GetGameLoaded (Commands_Game.cpp): true once after each save load or new game for each calling script.
bool GameLoaded(StaticFunctionTag *, BSFixedString script) {
    std::string key = Lower(script.c_str());
    if (key.empty()) return false;
    std::lock_guard<std::mutex> hold(g_extLock);
    NoteStarted(key);
    return g_loadedSeen.insert(std::move(key)).second;
}

// xNVSE NewGame event gate: true once per handler in a game no save was loaded into.
bool NewGame(StaticFunctionTag *, BSFixedString handler) {
    std::string key = Lower(handler.c_str());
    if (key.empty()) return false;
    std::lock_guard<std::mutex> hold(g_extLock);
    return g_isNewGame && g_newGameSeen.insert(std::move(key)).second;
}

// JIP LN FileExists (ln_fn_utility.h): whether Data\<path> exists as a file (or directory when `directory`).
bool FileExists(StaticFunctionTag *, BSFixedString path, bool directory) {
    fs::path rel, data = GameData();
    if (data.empty() || !SafeRelative(path.c_str(), rel)) return false;
    std::string full = (data / rel).string();
    DWORD attrs = GetFileAttributesA(full.c_str());
    if (attrs == INVALID_FILE_ATTRIBUTES) return false;
    bool isDir = (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0;
    return directory ? isDir : !isDir;
}

// JIP LN GetINIFloat (ln_fn_utility.h): read a number from MCM overlay or Data\Config\<file>.ini; 0 when absent.
float GetINIFloat(StaticFunctionTag *, BSFixedString setting, BSFixedString file, BSFixedString plugin) {
    std::string raw;
    float v = 0.0f;
    return ReadIniMerged(setting.c_str(), file.c_str(), plugin.c_str(), raw) && ParseIniFloat(raw, v) ? v : 0.0f;
}

// JIP LN GetINIString (ln_fn_utility.h): read a string from MCM overlay or Data\Config\<file>.ini; "" when absent.
BSFixedString GetINIString(StaticFunctionTag *, BSFixedString setting, BSFixedString file, BSFixedString plugin) {
    std::string raw;
    return ReadIniMerged(setting.c_str(), file.c_str(), plugin.c_str(), raw) ? BSFixedString(raw.c_str())
                                                                              : BSFixedString("");
}

// JIP LN SetINIFloat (ln_fn_utility.h): write a number into Data\Config\<file>.ini (syncing MCM overlay if set).
bool SetINIFloat(StaticFunctionTag *, BSFixedString setting, float value, BSFixedString file, BSFixedString plugin) {
    char buf[64];
    std::snprintf(buf, sizeof(buf), "%.6g", static_cast<double>(value));
    return WriteIniSynced(setting.c_str(), buf, file.c_str(), plugin.c_str());
}

// JIP LN SetINIString (ln_fn_utility.h): write a string into Data\Config\<file>.ini (syncing MCM overlay if set).
bool SetINIString(StaticFunctionTag *, BSFixedString setting, BSFixedString value, BSFixedString file,
                  BSFixedString plugin) {
    return WriteIniSynced(setting.c_str(), value.c_str(), file.c_str(), plugin.c_str());
}

// Parse a hex FormID string ("0055BB", "0x0055BB", "010055BB") into its 24-bit local ID; 0 when invalid.
SInt32 HexToInt(StaticFunctionTag *, BSFixedString hex) {
    const char *s = hex.c_str();
    if (!s || !*s) return 0;
    char *end = nullptr;
    unsigned long v = std::strtoul(s, &end, 16);
    return end != s ? static_cast<SInt32>(v & 0xFFFFFFu) : 0;
}

// ---- xNVSE string operations (Commands_String.cpp) and GetPluginVersion ----

std::string Upper(const char *s) {
    std::string out;
    if (!s) return out;
    out.reserve(std::strlen(s));
    for (; *s; ++s) out.push_back(static_cast<char>(std::toupper(static_cast<unsigned char>(*s))));
    return out;
}

void SliceRange(size_t total, SInt32 start, SInt32 len, size_t &begin, size_t &end) {
    begin = (start < 0) ? 0 : (static_cast<size_t>(start) > total ? total : static_cast<size_t>(start));
    end = (len < 0 || begin + static_cast<size_t>(len) > total) ? total : begin + static_cast<size_t>(len);
}

SInt32 StrLength(StaticFunctionTag *, BSFixedString text) {
    const char *s = text.c_str();
    return s ? static_cast<SInt32>(std::strlen(s)) : 0;
}

SInt32 StrFind(StaticFunctionTag *, BSFixedString text, BSFixedString sub, SInt32 start, SInt32 len, bool caseSens) {
    std::string hay = text.c_str() ? text.c_str() : "";
    std::string ndl = sub.c_str() ? sub.c_str() : "";
    if (ndl.empty()) return -1;
    size_t begin = 0, end = 0;
    SliceRange(hay.size(), start, len, begin, end);
    std::string view = caseSens ? hay.substr(begin, end - begin) : Lower(hay.substr(begin, end - begin).c_str());
    std::string pat = caseSens ? ndl : Lower(ndl.c_str());
    size_t pos = view.find(pat);
    return pos == std::string::npos ? -1 : static_cast<SInt32>(begin + pos);
}

SInt32 StrCount(StaticFunctionTag *, BSFixedString text, BSFixedString sub, SInt32 start, SInt32 len, bool caseSens) {
    std::string hay = text.c_str() ? text.c_str() : "";
    std::string ndl = sub.c_str() ? sub.c_str() : "";
    if (ndl.empty()) return 0;
    size_t begin = 0, end = 0;
    SliceRange(hay.size(), start, len, begin, end);
    std::string view = caseSens ? hay.substr(begin, end - begin) : Lower(hay.substr(begin, end - begin).c_str());
    std::string pat = caseSens ? ndl : Lower(ndl.c_str());
    SInt32 count = 0;
    for (size_t pos = 0; (pos = view.find(pat, pos)) != std::string::npos; pos += pat.size()) ++count;
    return count;
}

BSFixedString StrReplace(StaticFunctionTag *, BSFixedString text, BSFixedString pair, SInt32 start, SInt32 len,
                         bool caseSens) {
    std::string hay = text.c_str() ? text.c_str() : "";
    std::string spec = pair.c_str() ? pair.c_str() : "";
    size_t bar = spec.find('|');
    if (bar == std::string::npos || bar == 0) return text;
    std::string oldStr = spec.substr(0, bar), newStr = spec.substr(bar + 1);
    size_t begin = 0, end = 0;
    SliceRange(hay.size(), start, len, begin, end);
    std::string slice = hay.substr(begin, end - begin);
    std::string cmp = caseSens ? slice : Lower(slice.c_str());
    std::string pat = caseSens ? oldStr : Lower(oldStr.c_str());
    std::string out = hay.substr(0, begin);
    size_t pos = 0, hit = 0;
    while ((hit = cmp.find(pat, pos)) != std::string::npos) {
        out.append(slice, pos, hit - pos);
        out.append(newStr);
        pos = hit + pat.size();
    }
    out.append(slice, pos, std::string::npos);
    out.append(hay, end, std::string::npos);
    return BSFixedString(out.c_str());
}

BSFixedString StrInsert(StaticFunctionTag *, BSFixedString text, BSFixedString sub, SInt32 pos) {
    std::string s = text.c_str() ? text.c_str() : "";
    std::string ins = sub.c_str() ? sub.c_str() : "";
    size_t at = (pos < 0) ? 0 : (static_cast<size_t>(pos) > s.size() ? s.size() : static_cast<size_t>(pos));
    s.insert(at, ins);
    return BSFixedString(s.c_str());
}

BSFixedString StrSub(StaticFunctionTag *, BSFixedString text, SInt32 start, SInt32 len) {
    std::string s = text.c_str() ? text.c_str() : "";
    size_t begin = 0, end = 0;
    SliceRange(s.size(), start, len, begin, end);
    return BSFixedString(s.substr(begin, end - begin).c_str());
}

SInt32 StrCompare(StaticFunctionTag *, BSFixedString a, BSFixedString b, bool caseSens) {
    std::string sa = a.c_str() ? a.c_str() : "";
    std::string sb = b.c_str() ? b.c_str() : "";
    if (!caseSens) {
        sa = Lower(sa.c_str());
        sb = Lower(sb.c_str());
    }
    int c = sa.compare(sb);
    return c < 0 ? -1 : (c > 0 ? 1 : 0);
}

BSFixedString StrLower(StaticFunctionTag *, BSFixedString text) {
    return BSFixedString(Lower(text.c_str()).c_str());
}

BSFixedString StrUpper(StaticFunctionTag *, BSFixedString text) {
    return BSFixedString(Upper(text.c_str()).c_str());
}

BSFixedString StrPercentify(StaticFunctionTag *, BSFixedString text) {
    const char *s = text.c_str();
    if (!s || !*s) return BSFixedString("");
    std::string out;
    out.reserve(std::strlen(s) + 8);
    for (; *s; ++s) {
        out.push_back(*s);
        if (*s == '%') out.push_back('%');
    }
    return BSFixedString(out.c_str());
}

float PluginVersion(StaticFunctionTag *, BSFixedString plugin) {
    std::string low = Lower(plugin.c_str());
    if (low == "jip ln nvse" || low == "jip") return 57.30f;
    if (low == "johnnyguitarnvse" || low == "johnnyguitar") return 520.0f;
    if (low == "showoffnvse" || low == "showoff") return 1.80f;
    if (low == "nvse" || low == "xnvse") return 6.49f;
    if (low == "fose") return 1.32f;
    return 0.0f;
}

// JIP LN GetINIFloatOrDefault(_Cached): returns `fallback` when the INI file, section or key is absent.
float GetINIFloatOrDefault(StaticFunctionTag *, BSFixedString setting, BSFixedString file, BSFixedString plugin,
                           float fallback) {
    std::string raw;
    float v = 0.0f;
    return ReadIniMerged(setting.c_str(), file.c_str(), plugin.c_str(), raw) && ParseIniFloat(raw, v) ? v : fallback;
}

// JIP LN GetINIStringOrDefault(_Cached): returns `fallback` when the INI file, section or key is absent.
BSFixedString GetINIStringOrDefault(StaticFunctionTag *, BSFixedString setting, BSFixedString file,
                                    BSFixedString plugin, BSFixedString fallback) {
    std::string raw;
    return ReadIniMerged(setting.c_str(), file.c_str(), plugin.c_str(), raw) ? BSFixedString(raw.c_str()) : fallback;
}

// ---- JIP LN leveled list, base container and faction reaction natives (zero exe offsets) ----

TESLeveledList *AsLeveledList(TESForm *form) {
    if (!form) return nullptr;
    if (form->formType == kFormType_LVLI) return &static_cast<TESLevItem *>(form)->leveledList;
    if (form->formType == kFormType_LVLN)
        return reinterpret_cast<TESLeveledList *>(reinterpret_cast<UInt8 *>(form) + 0x68);
    return nullptr;
}

SInt32 LeveledListRemoveForm(StaticFunctionTag *, TESForm *listForm, TESForm *item) {
    TESLeveledList *ll = AsLeveledList(listForm);
    if (!ll || !item) return 0;
    SInt32 removed = 0;
    if (ll->entries && ll->length > 0) {
        UInt8 write = 0;
        for (UInt8 i = 0; i < ll->length; ++i) {
            if (ll->entries[i].form == item) {
                ++removed;
            } else {
                if (write != i) ll->entries[write] = ll->entries[i];
                ++write;
            }
        }
        ll->length = write;
    }
    if (ll->scriptAddedEntries && ll->scriptAdded > 0) {
        UInt8 write = 0;
        for (UInt8 i = 0; i < ll->scriptAdded; ++i) {
            auto *e = ll->scriptAddedEntries[i];
            if (e && e->form == item) {
                ++removed;
            } else {
                if (write != i) ll->scriptAddedEntries[write] = e;
                ++write;
            }
        }
        ll->scriptAdded = write;
    }
    return removed;
}

SInt32 LeveledListReplaceForm(StaticFunctionTag *, TESForm *listForm, TESForm *oldForm, TESForm *newForm) {
    TESLeveledList *ll = AsLeveledList(listForm);
    if (!ll || !oldForm || !newForm) return 0;
    SInt32 replaced = 0;
    if (ll->entries) {
        for (UInt8 i = 0; i < ll->length; ++i) {
            if (ll->entries[i].form == oldForm) {
                ll->entries[i].form = newForm;
                ++replaced;
            }
        }
    }
    if (ll->scriptAddedEntries) {
        for (UInt8 i = 0; i < ll->scriptAdded; ++i) {
            auto *e = ll->scriptAddedEntries[i];
            if (e && e->form == oldForm) {
                e->form = newForm;
                ++replaced;
            }
        }
    }
    return replaced;
}

bool LeveledListHasFormRec(TESForm *listForm, TESForm *item, bool deep, std::unordered_set<UInt32> &seen) {
    TESLeveledList *ll = AsLeveledList(listForm);
    if (!ll || !item || !seen.insert(listForm->formID).second) return false;
    if (ll->entries) {
        for (UInt8 i = 0; i < ll->length; ++i) {
            TESForm *f = ll->entries[i].form;
            if (f == item || (deep && f && LeveledListHasFormRec(f, item, true, seen))) return true;
        }
    }
    if (ll->scriptAddedEntries) {
        for (UInt8 i = 0; i < ll->scriptAdded; ++i) {
            auto *e = ll->scriptAddedEntries[i];
            TESForm *f = e ? e->form : nullptr;
            if (f == item || (deep && f && LeveledListHasFormRec(f, item, true, seen))) return true;
        }
    }
    return false;
}

bool LeveledListHasForm(StaticFunctionTag *, TESForm *listForm, TESForm *item, bool deep) {
    std::unordered_set<UInt32> seen;
    return LeveledListHasFormRec(listForm, item, deep, seen);
}

TESContainer *AsContainer(TESForm *form) {
    if (!form) return nullptr;
    if (form->formType == kFormType_NPC_) return &static_cast<TESActorBase *>(form)->container;
    if (form->formType == kFormType_CONT) return &static_cast<TESObjectCONT *>(form)->container;
    if (auto *ref = DYNAMIC_CAST(form, TESForm, TESObjectREFR)) {
        if (ref->baseForm && ref->baseForm != form) return AsContainer(ref->baseForm);
    }
    return nullptr;
}

SInt32 BaseGetItemCount(StaticFunctionTag *, TESForm *owner, TESForm *item) {
    TESContainer *cont = AsContainer(owner);
    if (!cont || !item || !cont->entries) return 0;
    SInt32 total = 0;
    for (UInt32 i = 0; i < cont->numEntries; ++i) {
        auto *e = cont->entries[i];
        if (e && e->form == item) total += static_cast<SInt32>(e->count);
    }
    return total;
}

bool BaseAddItem(StaticFunctionTag *, TESForm *owner, TESForm *item, SInt32 count) {
    TESContainer *cont = AsContainer(owner);
    if (!cont || !item || count <= 0) return false;
    if (cont->entries) {
        for (UInt32 i = 0; i < cont->numEntries; ++i) {
            auto *e = cont->entries[i];
            if (e && e->form == item) {
                e->count += static_cast<UInt32>(count);
                return true;
            }
        }
    }
    auto *entry = static_cast<TESContainer::Entry *>(Heap_Allocate(sizeof(TESContainer::Entry)));
    if (!entry) return false;
    entry->count = static_cast<UInt32>(count);
    entry->pad04 = 0;
    entry->form = item;
    entry->data = nullptr;
    UInt32 nextCount = cont->numEntries + 1;
    auto **nextArr = static_cast<TESContainer::Entry **>(Heap_Allocate(sizeof(TESContainer::Entry *) * nextCount));
    if (!nextArr) {
        Heap_Free(entry);
        return false;
    }
    if (cont->entries && cont->numEntries) {
        std::memcpy(nextArr, cont->entries, sizeof(TESContainer::Entry *) * cont->numEntries);
    }
    nextArr[cont->numEntries] = entry;
    auto **oldArr = cont->entries;
    cont->entries = nextArr;
    cont->numEntries = nextCount;
    if (oldArr) Heap_Free(oldArr);
    return true;
}

SInt32 BaseRemoveItem(StaticFunctionTag *, TESForm *owner, TESForm *item, SInt32 count) {
    TESContainer *cont = AsContainer(owner);
    if (!cont || !item || !cont->entries || count == 0) return 0;
    bool removeAll = count < 0;
    SInt32 left = count, removed = 0;
    UInt32 write = 0;
    for (UInt32 i = 0; i < cont->numEntries; ++i) {
        auto *e = cont->entries[i];
        if (e && e->form == item && (removeAll || left > 0)) {
            SInt32 have = static_cast<SInt32>(e->count);
            if (removeAll || have <= left) {
                removed += have;
                if (!removeAll) left -= have;
                continue;
            }
            e->count = static_cast<UInt32>(have - left);
            removed += left;
            left = 0;
        }
        if (write != i) cont->entries[write] = e;
        ++write;
    }
    cont->numEntries = write;
    return removed;
}

// TESFaction inherits TESReactionForm at +0x30 (reactionList BSSimpleList<GROUP_REACTION*> at +0x38).
struct GroupReaction {
    TESForm *form;
    SInt32 reaction;
    SInt32 fightReaction;  // 0 Neutral, 1 Enemy, 2 Ally, 3 Friend
};
struct ReactionNode {
    GroupReaction *data;
    ReactionNode *next;
};

SInt32 GetFactionCombatReaction(StaticFunctionTag *, TESForm *fac1, TESForm *fac2) {
    if (!fac1 || !fac2 || fac1->formType != kFormType_FACT || fac2->formType != kFormType_FACT) return 0;
    auto *node = reinterpret_cast<const ReactionNode *>(reinterpret_cast<const UInt8 *>(fac1) + 0x38);
    for (int guard = 0; node && guard < 2048; node = node->next, ++guard) {
        if (node->data && node->data->form == fac2) return node->data->fightReaction;
    }
    return 0;
}

// ---- Slice 5: FOSE/xNVSE/JIP mod index, BuildRef, BGSMessage, WEAP/ARMO, enchantments, keys & math ----

SInt32 GetModIndex(StaticFunctionTag *, BSFixedString modName) {
    const char *s = modName.c_str();
    if (!s || !*s || !g_dataHandler || !*g_dataHandler) return 255;
    return static_cast<SInt32>((*g_dataHandler)->GetModIndex(s));
}

// The quest with editor name `name` (any case) in any loaded plugin, or None: a mod's script may name a quest that
// none of the mod's masters holds (docs/fork/fo4_plugin_layout.md#injected-quests).
TESForm *QuestNamed(StaticFunctionTag *, BSFixedString name) {
    if (!g_dataHandler || !*g_dataHandler || !name.c_str() || !name.c_str()[0]) return nullptr;
    auto &quests = (*g_dataHandler)->arrQUST;
    for (UInt32 i = 0; i < quests.count; ++i) {
        TESForm *quest = nullptr;
        if (!quests.GetNthItem(i, quest) || !quest) continue;
        const char *id = quest->GetEditorID();
        if (id && _stricmp(id, name.c_str()) == 0) return quest;
    }
    return nullptr;
}

TESForm *BuildRef(StaticFunctionTag *, SInt32 modIndex, SInt32 localId) {
    if (modIndex < 0 || modIndex >= 255) return nullptr;
    UInt32 fullId = (static_cast<UInt32>(modIndex & 0xFF) << 24) | (static_cast<UInt32>(localId) & 0x00FFFFFFu);
    return LookupFormByID(fullId);
}

// BGSMessage layout (CommonLibF4 BGSMessage.h, sizeof 0x80): flags at +0x78, displayTime at +0x7C.
SInt32 GetMessageFlags(StaticFunctionTag *, TESForm *msg) {
    if (!msg || msg->formType != kFormType_MESG) return 0;
    return static_cast<SInt32>(*reinterpret_cast<const UInt32 *>(reinterpret_cast<const UInt8 *>(msg) + 0x78));
}

bool SetMessageFlags(StaticFunctionTag *, TESForm *msg, SInt32 flags) {
    if (!msg || msg->formType != kFormType_MESG) return false;
    *reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(msg) + 0x78) = static_cast<UInt32>(flags);
    return true;
}

bool SetMessageDisplayTime(StaticFunctionTag *, TESForm *msg, SInt32 seconds) {
    if (!msg || msg->formType != kFormType_MESG) return false;
    *reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(msg) + 0x7C) =
        seconds < 0 ? 0u : static_cast<UInt32>(seconds);
    return true;
}

TESForm *BaseOf(TESForm *form) {
    if (!form) return nullptr;
    if (auto *ref = DYNAMIC_CAST(form, TESForm, TESObjectREFR)) {
        if (ref->baseForm) return ref->baseForm;
    }
    return form;
}

bool SetWeaponReach(StaticFunctionTag *, TESForm *form, float reach) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_WEAP) return false;
    static_cast<TESObjectWEAP *>(base)->weapData.reach = reach;
    return true;
}

bool SetArmorAR(StaticFunctionTag *, TESForm *form, SInt32 rating) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_ARMO) return false;
    if (rating < 0) rating = 0;
    if (rating > 65535) rating = 65535;
    static_cast<TESObjectARMO *>(base)->instanceData.armorRating = static_cast<UInt16>(rating);
    return true;
}

TESEnchantableForm *AsEnchantable(TESForm *form) {
    TESForm *base = BaseOf(form);
    if (!base) return nullptr;
    if (base->formType == kFormType_WEAP) return &static_cast<TESObjectWEAP *>(base)->enchantable;
    if (base->formType == kFormType_ARMO) return &static_cast<TESObjectARMO *>(base)->enchantable;
    return nullptr;
}

TESForm *GetObjectEffect(StaticFunctionTag *, TESForm *form) {
    TESEnchantableForm *ench = AsEnchantable(form);
    return ench ? reinterpret_cast<TESForm *>(ench->enchantment) : nullptr;
}

bool SetObjectEffect(StaticFunctionTag *, TESForm *form, TESForm *effect) {
    TESEnchantableForm *ench = AsEnchantable(form);
    if (!ench) return false;
    if (effect && effect->formType != kFormType_ENCH) return false;
    ench->enchantment = reinterpret_cast<EnchantmentItem *>(effect);
    return true;
}

bool IsPowerArmor(StaticFunctionTag *, TESForm *form) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_ARMO) return false;
    auto &kwf = static_cast<TESObjectARMO *>(base)->keywordForm;
    if (!kwf.keywords) return false;
    for (UInt32 i = 0; i < kwf.numKeywords; ++i) {
        BGSKeyword *kw = kwf.keywords[i];
        if (!kw) continue;
        if (kw->formID == 0x0004D8A1u) return true;  // Fallout4.esm ArmorTypePower
        const char *name = kw->keyword.c_str();
        if (name && Lower(name).find("powerarmor") != std::string::npos) return true;
    }
    return false;
}

float Fmod(StaticFunctionTag *, float a, float b) {
    return b != 0.0f ? std::fmod(a, b) : 0.0f;
}

// REFR_LOCK layout (CommonLibF4 REFR_LOCK.h, sizeof 0x18): key at +0x08; ExtraLock::lock at +0x18.
bool SetOpenKey(StaticFunctionTag *, TESForm *refForm, TESForm *keyForm) {
    auto *ref = DYNAMIC_CAST(refForm, TESForm, TESObjectREFR);
    if (!ref || !ref->extraDataList) return false;
    if (keyForm && keyForm->formType != kFormType_KEYM) return false;
    BSExtraData *extra = ref->extraDataList->GetByType(kExtraData_Lock);
    if (!extra) return false;
    auto *lock = *reinterpret_cast<UInt8 **>(reinterpret_cast<UInt8 *>(extra) + 0x18);
    if (!lock) return false;
    *reinterpret_cast<TESForm **>(lock + 0x08) = keyForm;
    return true;
}

// DoorTeleportData::linkedDoor, a handle (CommonLibF4 DoorTeleportData.h); ExtraTeleport::teleportData is at +0x18.
TESObjectREFR *TeleportDoor(StaticFunctionTag *, TESObjectREFR *door) {
    BSExtraData *extra = door && door->extraDataList ? door->extraDataList->GetByType(kExtraData_Teleport) : nullptr;
    auto *data = extra ? *reinterpret_cast<UInt8 **>(reinterpret_cast<UInt8 *>(extra) + 0x18) : nullptr;
    UInt32 handle = data ? *reinterpret_cast<UInt32 *>(data + 0x08) : 0;
    NiPointer<TESObjectREFR> linked;
    if (handle) LookupREFRByHandle(handle, linked);
    return linked;
}

bool LoadDoor(StaticFunctionTag *, TESObjectREFR *ref) {
    if (!ref || !ref->extraDataList) return false;
    return ref->extraDataList->GetByType(kExtraData_Teleport) ||
           ref->extraDataList->GetByType(kExtraData_RandomTeleportMarker);
}

// JIP LN SetWeaponOut on `actor`; FO4 Papyrus has DrawWeapon but nothing that puts a weapon away.
void SetWeaponDrawn(StaticFunctionTag *, Actor *actor, bool drawn) {
    if (actor) DrawWeapon(actor, drawn);
}

// Ask again for a draw or holster the game refused (0xC5D5A0 leaves it waiting and never retries); true while it
// still waits. Does nothing once the other was asked for, so a later command is not undone.
bool RetryWeapon(StaticFunctionTag *, Actor *actor) {
    auto waiting = [&] { return actor && (WeaponState(actor) == 1 || WeaponState(actor) == 4); };
    if (waiting()) DrawWeapon(actor, WeaponState(actor) == 1);
    return waiting();
}

}  // namespace

void AnyThread(VirtualMachine *vm, std::initializer_list<const char *> natives) {
    for (const char *name : natives) vm->SetFunctionFlags(EXTENDER_SCRIPT, name, IFunction::kFunctionFlag_NoWait);
}

// Scripts register for Papyrus events in their start-up work, and those live in the save. So a save some script never did
// it in counts as the game started anew: every script starts up again, with no temporary value left.
void OnExtenderGameLoaded(bool isNewGame) {
    bool anew = isNewGame;
    {
        std::lock_guard<std::mutex> hold(g_extLock);
        g_isNewGame = isNewGame;
        g_loadedSeen.clear();
        g_newGameSeen.clear();
        if (isNewGame) g_startedInSave.clear();
        for (const std::string &key : g_startedNow) anew = anew || !g_startedInSave.count(key);
        if (anew) g_startedNow.clear(), g_restartedSeen.clear();
    }
    if (anew) ForgetTemporaries();
    _MESSAGE("scripts %s", anew ? "start up anew" : "go on");
}

// ---- Co-save (through auxvar.cpp's callbacks) ----

void RevertStarted() {
    std::lock_guard<std::mutex> hold(g_extLock);
    g_startedInSave.clear();
}

void SaveStarted(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version) {
    std::lock_guard<std::mutex> hold(g_extLock);
    if (g_startedInSave.empty() || !ser->OpenRecord(chunk, version)) return;
    for (const std::string &key : g_startedInSave) ser->WriteRecordData(key.c_str(), UInt32(key.size() + 1));
}

void LoadStarted(const F4SESerializationInterface *ser, UInt32 length) {
    std::string names(length, '\0');
    if (!length || ser->ReadRecordData(&names[0], length) != length) return;
    std::lock_guard<std::mutex> hold(g_extLock);
    for (size_t at = 0; at < names.size(); at += std::strlen(names.c_str() + at) + 1) g_startedInSave.insert(names.c_str() + at);
}

void RegisterExtender(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, BSFixedString>(
        "GameRestarted", EXTENDER_SCRIPT, GameRestarted, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, BSFixedString>(
        "GameLoaded", EXTENDER_SCRIPT, GameLoaded, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, BSFixedString, bool>(
        "FileExists", EXTENDER_SCRIPT, FileExists, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, float, BSFixedString, BSFixedString, BSFixedString>(
        "GetINIFloat", EXTENDER_SCRIPT, GetINIFloat, vm));
    vm->RegisterFunction(
        new NativeFunction3<StaticFunctionTag, BSFixedString, BSFixedString, BSFixedString, BSFixedString>(
            "GetINIString", EXTENDER_SCRIPT, GetINIString, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, bool, BSFixedString, float, BSFixedString, BSFixedString>(
            "SetINIFloat", EXTENDER_SCRIPT, SetINIFloat, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, bool, BSFixedString, BSFixedString, BSFixedString, BSFixedString>(
            "SetINIString", EXTENDER_SCRIPT, SetINIString, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, BSFixedString>(
        "HexToInt", EXTENDER_SCRIPT, HexToInt, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, BSFixedString>(
        "StrLength", EXTENDER_SCRIPT, StrLength, vm));
    vm->RegisterFunction(
        new NativeFunction5<StaticFunctionTag, SInt32, BSFixedString, BSFixedString, SInt32, SInt32, bool>(
            "StrFind", EXTENDER_SCRIPT, StrFind, vm));
    vm->RegisterFunction(
        new NativeFunction5<StaticFunctionTag, SInt32, BSFixedString, BSFixedString, SInt32, SInt32, bool>(
            "StrCount", EXTENDER_SCRIPT, StrCount, vm));
    vm->RegisterFunction(
        new NativeFunction5<StaticFunctionTag, BSFixedString, BSFixedString, BSFixedString, SInt32, SInt32, bool>(
            "StrReplace", EXTENDER_SCRIPT, StrReplace, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, BSFixedString, BSFixedString, BSFixedString, SInt32>(
        "StrInsert", EXTENDER_SCRIPT, StrInsert, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, BSFixedString, BSFixedString, SInt32, SInt32>(
        "StrSub", EXTENDER_SCRIPT, StrSub, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, BSFixedString, BSFixedString, bool>(
        "StrCompare", EXTENDER_SCRIPT, StrCompare, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, BSFixedString>(
        "StrLower", EXTENDER_SCRIPT, StrLower, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, BSFixedString>(
        "StrUpper", EXTENDER_SCRIPT, StrUpper, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, BSFixedString>(
        "StrPercentify", EXTENDER_SCRIPT, StrPercentify, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, float, BSFixedString>(
        "PluginVersion", EXTENDER_SCRIPT, PluginVersion, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, BSFixedString>(
        "NewGame", EXTENDER_SCRIPT, NewGame, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, float, BSFixedString, BSFixedString, BSFixedString, float>(
            "GetINIFloatOrDefault", EXTENDER_SCRIPT, GetINIFloatOrDefault, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, BSFixedString, BSFixedString, BSFixedString, BSFixedString,
                            BSFixedString>("GetINIStringOrDefault", EXTENDER_SCRIPT, GetINIStringOrDefault, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, TESForm *, TESForm *>(
        "LeveledListRemoveForm", EXTENDER_SCRIPT, LeveledListRemoveForm, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, TESForm *, TESForm *, TESForm *>(
        "LeveledListReplaceForm", EXTENDER_SCRIPT, LeveledListReplaceForm, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, TESForm *, bool>(
        "LeveledListHasForm", EXTENDER_SCRIPT, LeveledListHasForm, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, TESForm *, TESForm *>(
        "BaseGetItemCount", EXTENDER_SCRIPT, BaseGetItemCount, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, TESForm *, SInt32>(
        "BaseAddItem", EXTENDER_SCRIPT, BaseAddItem, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, TESForm *, TESForm *, SInt32>(
        "BaseRemoveItem", EXTENDER_SCRIPT, BaseRemoveItem, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, TESForm *, TESForm *>(
        "GetFactionCombatReaction", EXTENDER_SCRIPT, GetFactionCombatReaction, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, BSFixedString>(
        "GetModIndex", EXTENDER_SCRIPT, GetModIndex, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, SInt32, SInt32>(
        "BuildRef", EXTENDER_SCRIPT, BuildRef, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, TESForm *, BSFixedString>(
        "QuestNamed", EXTENDER_SCRIPT, QuestNamed, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, TESForm *>(
        "GetMessageFlags", EXTENDER_SCRIPT, GetMessageFlags, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, SInt32>(
        "SetMessageFlags", EXTENDER_SCRIPT, SetMessageFlags, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, SInt32>(
        "SetMessageDisplayTime", EXTENDER_SCRIPT, SetMessageDisplayTime, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, float>(
        "SetWeaponReach", EXTENDER_SCRIPT, SetWeaponReach, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, SInt32>(
        "SetArmorAR", EXTENDER_SCRIPT, SetArmorAR, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, TESForm *, TESForm *>(
        "GetObjectEffect", EXTENDER_SCRIPT, GetObjectEffect, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, TESForm *>(
        "SetObjectEffect", EXTENDER_SCRIPT, SetObjectEffect, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "IsPowerArmor", EXTENDER_SCRIPT, IsPowerArmor, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, float, float, float>(
        "Fmod", EXTENDER_SCRIPT, Fmod, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, TESForm *>(
        "SetOpenKey", EXTENDER_SCRIPT, SetOpenKey, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, TESObjectREFR *, TESObjectREFR *>(
        "TeleportDoor", EXTENDER_SCRIPT, TeleportDoor, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESObjectREFR *>(
        "LoadDoor", EXTENDER_SCRIPT, LoadDoor, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, Actor *, bool>(
        "SetWeaponDrawn", EXTENDER_SCRIPT, SetWeaponDrawn, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, Actor *>(
        "RetryWeapon", EXTENDER_SCRIPT, RetryWeapon, vm));
    AnyThread(vm, {"GameRestarted", "GameLoaded", "NewGame", "FileExists", "HexToInt", "PluginVersion",
                    "GetINIFloat", "GetINIString", "GetINIFloatOrDefault", "GetINIStringOrDefault",
                    "StrLength", "StrFind", "StrCount", "StrReplace", "StrInsert", "StrSub", "StrCompare",
                    "StrLower", "StrUpper", "StrPercentify", "LeveledListHasForm", "GetFactionCombatReaction",
                    "GetModIndex", "BuildRef", "QuestNamed", "GetMessageFlags", "SetMessageFlags", "SetMessageDisplayTime",
                    "SetWeaponReach", "SetArmorAR", "GetObjectEffect", "SetObjectEffect", "IsPowerArmor", "Fmod"});
}

}  // namespace condition
