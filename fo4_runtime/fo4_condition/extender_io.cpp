// F3NV: INI section/key inspection, Data\ directory listing, lightweight JSON Pointer reader,
// and custom mod-to-mod event registry (docs/fork/nvse_script_language.md).
// Uses only Win32 APIs, C++17 std::filesystem, and F4SE PapyrusVM (zero game exe offsets).
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se/GameObjects.h"
#include "f4se/GameRTTI.h"
#include "f4se/GameSettings.h"
#include "f4se/GameTypes.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <windows.h>

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

namespace fs = std::filesystem;

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const char *INI_MISSING = "\x01__F3NV_MISSING__";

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

bool SafeRelative(const char *raw, fs::path &out) {
    if (!raw || !*raw) return false;
    std::string s(raw);
    for (char &c : s) {
        if (c == '/') c = '\\';
    }
    size_t start = 0;
    while (start < s.size() && s[start] == '\\') ++start;
    s = s.substr(start);
    if (s.size() >= 5 && Lower(s.substr(0, 5).c_str()) == "data\\") s = s.substr(5);
    if (s.empty() || (s.size() >= 2 && s[1] == ':')) return false;
    fs::path rel(s);
    for (const auto &part : rel) {
        if (part == "..") return false;
    }
    out = std::move(rel);
    return true;
}

bool IniPath(const char *file, const char *plugin, fs::path &out) {
    const char *src = (file && *file) ? file : plugin;
    fs::path rel;
    if (!SafeRelative(src, rel)) return false;
    std::string s = rel.string();
    size_t slash = s.find_last_of('\\');
    size_t dot = s.find_last_of('.');
    if (dot != std::string::npos && (slash == std::string::npos || dot > slash))
        s.replace(dot, std::string::npos, ".ini");
    else
        s += ".ini";
    fs::path data = GameData();
    if (data.empty()) return false;
    out = data / "Config" / s;
    return true;
}

bool SplitSetting(const char *setting, std::string &section, std::string &key) {
    if (!setting || !*setting) return false;
    std::string s(setting);
    size_t pos = s.find_first_of(":/\\");
    if (pos == std::string::npos || pos == 0 || pos + 1 >= s.size()) return false;
    section = s.substr(0, pos);
    key = s.substr(pos + 1);
    return true;
}

bool McmIniPath(const fs::path &configPath, fs::path &out) {
    fs::path data = GameData();
    if (data.empty() || !configPath.has_filename()) return false;
    out = data / "MCM" / "Settings" / configPath.filename();
    return true;
}

bool ReadOneIni(const fs::path &path, const std::string &section, const std::string &key, std::string &out) {
    if (path.empty() || GetFileAttributesA(path.string().c_str()) == INVALID_FILE_ATTRIBUTES) return false;
    char buf[4096] = {};
    GetPrivateProfileStringA(section.c_str(), key.c_str(), INI_MISSING, buf, sizeof(buf), path.string().c_str());
    if (std::strcmp(buf, INI_MISSING) == 0) return false;
    out.assign(buf);
    return true;
}

// ---- INI section & key natives ----

VMArray<BSFixedString> GetINISectionNames(StaticFunctionTag *, BSFixedString file, BSFixedString plugin) {
    VMArray<BSFixedString> out;
    fs::path path, mcm;
    if (!IniPath(file.c_str(), plugin.c_str(), path)) return out;
    McmIniPath(path, mcm);
    std::vector<std::string> seen;
    for (const fs::path &src : {path, mcm}) {
        if (src.empty() || GetFileAttributesA(src.string().c_str()) == INVALID_FILE_ATTRIBUTES) continue;
        std::vector<char> buf(65536, 0);
        DWORD n = GetPrivateProfileSectionNamesA(buf.data(), static_cast<DWORD>(buf.size()), src.string().c_str());
        for (const char *p = buf.data(); p < buf.data() + n && *p; p += std::strlen(p) + 1) {
            std::string low = Lower(p);
            if (std::find(seen.begin(), seen.end(), low) != seen.end()) continue;
            seen.push_back(std::move(low));
            BSFixedString name(p);
            out.Push(&name);
        }
    }
    return out;
}

void ReadSectionPairs(const char *section, const char *file, const char *plugin, std::vector<std::string> &keys,
                      std::vector<std::string> &vals) {
    fs::path path, mcm;
    if (!section || !*section || !IniPath(file, plugin, path)) return;
    McmIniPath(path, mcm);
    std::unordered_map<std::string, size_t> index;
    for (const fs::path &src : {path, mcm}) {
        if (src.empty() || GetFileAttributesA(src.string().c_str()) == INVALID_FILE_ATTRIBUTES) continue;
        std::vector<char> buf(65536, 0);
        DWORD n = GetPrivateProfileSectionA(section, buf.data(), static_cast<DWORD>(buf.size()), src.string().c_str());
        for (const char *p = buf.data(); p < buf.data() + n && *p; p += std::strlen(p) + 1) {
            const char *eq = std::strchr(p, '=');
            if (!eq || eq == p) continue;
            std::string k(p, eq - p), v(eq + 1);
            std::string low = Lower(k.c_str());
            auto it = index.find(low);
            if (it != index.end()) {
                vals[it->second] = std::move(v);
            } else {
                index[low] = keys.size();
                keys.push_back(std::move(k));
                vals.push_back(std::move(v));
            }
        }
    }
}

VMArray<BSFixedString> GetINISectionKeys(StaticFunctionTag *, BSFixedString section, BSFixedString file,
                                         BSFixedString plugin) {
    VMArray<BSFixedString> out;
    std::vector<std::string> keys, vals;
    ReadSectionPairs(section.c_str(), file.c_str(), plugin.c_str(), keys, vals);
    for (const auto &k : keys) {
        BSFixedString s(k.c_str());
        out.Push(&s);
    }
    return out;
}

VMArray<BSFixedString> GetINISectionVals(StaticFunctionTag *, BSFixedString section, BSFixedString file,
                                         BSFixedString plugin) {
    VMArray<BSFixedString> out;
    std::vector<std::string> keys, vals;
    ReadSectionPairs(section.c_str(), file.c_str(), plugin.c_str(), keys, vals);
    for (const auto &v : vals) {
        BSFixedString s(v.c_str());
        out.Push(&s);
    }
    return out;
}

bool HasINISetting(StaticFunctionTag *, BSFixedString setting, BSFixedString file, BSFixedString plugin) {
    std::string val;
    return ReadIniMerged(setting.c_str(), file.c_str(), plugin.c_str(), val);
}

bool RemoveINIKey(StaticFunctionTag *, BSFixedString setting, BSFixedString file, BSFixedString plugin) {
    fs::path path;
    std::string section, key;
    if (!IniPath(file.c_str(), plugin.c_str(), path) || !SplitSetting(setting.c_str(), section, key)) return false;
    return WritePrivateProfileStringA(section.c_str(), key.c_str(), nullptr, path.string().c_str()) != 0;
}

bool RemoveINISection(StaticFunctionTag *, BSFixedString section, BSFixedString file, BSFixedString plugin) {
    fs::path path;
    const char *sec = section.c_str();
    if (!sec || !*sec || !IniPath(file.c_str(), plugin.c_str(), path)) return false;
    return WritePrivateProfileStringA(sec, nullptr, nullptr, path.string().c_str()) != 0;
}

// ---- Data\ directory listing (GetFilesInFolder / GetFoldersInFolder) ----

bool WildcardMatch(const char *pat, const char *str) {
    if (!pat || !*pat) return true;
    while (*pat) {
        if (*pat == '*') {
            while (*pat == '*') ++pat;
            if (!*pat) return true;
            for (; *str; ++str) {
                if (WildcardMatch(pat, str)) return true;
            }
            return false;
        }
        if (!*str) return false;
        if (*pat != '?' && std::tolower(static_cast<unsigned char>(*pat)) !=
                               std::tolower(static_cast<unsigned char>(*str)))
            return false;
        ++pat;
        ++str;
    }
    return *str == '\0';
}

VMArray<BSFixedString> ListDirectory(StaticFunctionTag *, BSFixedString relDir, BSFixedString pattern, bool folders) {
    VMArray<BSFixedString> out;
    fs::path rel, data = GameData();
    if (data.empty()) return out;
    fs::path target = data;
    if (relDir.c_str() && *relDir.c_str()) {
        if (!SafeRelative(relDir.c_str(), rel)) return out;
        target /= rel;
    }
    std::error_code ec;
    if (!fs::is_directory(target, ec)) return out;
    std::vector<std::string> names;
    const char *pat = (pattern.c_str() && *pattern.c_str()) ? pattern.c_str() : "*";
    for (const auto &entry : fs::directory_iterator(target, ec)) {
        bool isDir = entry.is_directory(ec);
        if (folders != isDir) continue;
        std::string name = entry.path().filename().string();
        if (WildcardMatch(pat, name.c_str())) names.push_back(std::move(name));
    }
    std::sort(names.begin(), names.end());
    for (const auto &name : names) {
        BSFixedString s(name.c_str());
        out.Push(&s);
    }
    return out;
}

// ---- Minimal JSON Pointer reader (ReadFromJSON) ----

struct JsonVal {
    enum Kind { Null, Bool, Number, String, Array, Object } kind = Null;
    double num = 0.0;
    std::string str;
    std::vector<JsonVal> arr;
    std::unordered_map<std::string, JsonVal> obj;
};

struct JsonParser {
    const std::string &s;
    size_t i = 0;

    void Skip() {
        while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i;
    }

    bool ParseString(std::string &out) {
        Skip();
        if (i >= s.size() || s[i] != '"') return false;
        ++i;
        out.clear();
        while (i < s.size() && s[i] != '"') {
            if (s[i] == '\\' && i + 1 < s.size()) {
                char c = s[++i];
                if (c == 'n') out.push_back('\n');
                else if (c == 't') out.push_back('\t');
                else if (c == 'r') out.push_back('\r');
                else out.push_back(c);
                ++i;
            } else {
                out.push_back(s[i++]);
            }
        }
        if (i >= s.size()) return false;
        ++i;
        return true;
    }

    bool Parse(JsonVal &v, int depth = 0) {
        if (depth > 32) return false;
        Skip();
        if (i >= s.size()) return false;
        char c = s[i];
        if (c == '"') {
            v.kind = JsonVal::String;
            return ParseString(v.str);
        }
        if (c == '[') {
            v.kind = JsonVal::Array;
            ++i;
            Skip();
            if (i < s.size() && s[i] == ']') { ++i; return true; }
            while (i < s.size()) {
                JsonVal item;
                if (!Parse(item, depth + 1)) return false;
                v.arr.push_back(std::move(item));
                Skip();
                if (i < s.size() && s[i] == ',') { ++i; continue; }
                if (i < s.size() && s[i] == ']') { ++i; return true; }
                return false;
            }
            return false;
        }
        if (c == '{') {
            v.kind = JsonVal::Object;
            ++i;
            Skip();
            if (i < s.size() && s[i] == '}') { ++i; return true; }
            while (i < s.size()) {
                std::string k;
                if (!ParseString(k)) return false;
                Skip();
                if (i >= s.size() || s[i] != ':') return false;
                ++i;
                JsonVal val;
                if (!Parse(val, depth + 1)) return false;
                v.obj[std::move(k)] = std::move(val);
                Skip();
                if (i < s.size() && s[i] == ',') { ++i; continue; }
                if (i < s.size() && s[i] == '}') { ++i; return true; }
                return false;
            }
            return false;
        }
        if (s.compare(i, 4, "true") == 0) { v.kind = JsonVal::Bool; v.num = 1.0; v.str = "true"; i += 4; return true; }
        if (s.compare(i, 5, "false") == 0) { v.kind = JsonVal::Bool; v.num = 0.0; v.str = "false"; i += 5; return true; }
        if (s.compare(i, 4, "null") == 0) { v.kind = JsonVal::Null; i += 4; return true; }
        char *end = nullptr;
        double num = std::strtod(s.c_str() + i, &end);
        if (end == s.c_str() + i) return false;
        v.kind = JsonVal::Number;
        v.num = num;
        v.str.assign(s.c_str() + i, end - (s.c_str() + i));
        i = static_cast<size_t>(end - s.c_str());
        return true;
    }
};

const JsonVal *ResolvePointer(const JsonVal &root, const char *pointer) {
    if (!pointer || !*pointer) return &root;
    const JsonVal *cur = &root;
    std::string p(pointer);
    size_t pos = (p[0] == '/') ? 1 : 0;
    while (pos <= p.size()) {
        size_t next = p.find('/', pos);
        std::string tok = (next == std::string::npos) ? p.substr(pos) : p.substr(pos, next - pos);
        if (tok.empty()) {
            if (next == std::string::npos) break;
            pos = next + 1;
            continue;
        }
        if (cur->kind == JsonVal::Object) {
            auto it = cur->obj.find(tok);
            if (it == cur->obj.end()) return nullptr;
            cur = &it->second;
        } else if (cur->kind == JsonVal::Array) {
            char *end = nullptr;
            unsigned long idx = std::strtoul(tok.c_str(), &end, 10);
            if (end == tok.c_str() || idx >= cur->arr.size()) return nullptr;
            cur = &cur->arr[idx];
        } else {
            return nullptr;
        }
        if (next == std::string::npos) break;
        pos = next + 1;
    }
    return cur;
}

bool LoadJson(const char *relPath, JsonVal &out) {
    fs::path rel, data = GameData();
    if (data.empty() || !SafeRelative(relPath, rel)) return false;
    std::ifstream fh(data / rel, std::ios::binary);
    if (!fh) return false;
    std::ostringstream ss;
    ss << fh.rdbuf();
    std::string text = ss.str();
    JsonParser parser{text};
    return parser.Parse(out);
}

BSFixedString ReadJSONString(StaticFunctionTag *, BSFixedString relPath, BSFixedString pointer, BSFixedString fallback) {
    JsonVal root;
    if (!LoadJson(relPath.c_str(), root)) return fallback;
    const JsonVal *hit = ResolvePointer(root, pointer.c_str());
    if (!hit || hit->kind == JsonVal::Null || hit->kind == JsonVal::Array || hit->kind == JsonVal::Object)
        return fallback;
    return BSFixedString(hit->str.c_str());
}

float ReadJSONFloat(StaticFunctionTag *, BSFixedString relPath, BSFixedString pointer, float fallback) {
    JsonVal root;
    if (!LoadJson(relPath.c_str(), root)) return fallback;
    const JsonVal *hit = ResolvePointer(root, pointer.c_str());
    if (!hit) return fallback;
    if (hit->kind == JsonVal::Number || hit->kind == JsonVal::Bool) return static_cast<float>(hit->num);
    if (hit->kind == JsonVal::String && !hit->str.empty()) return static_cast<float>(std::strtod(hit->str.c_str(), nullptr));
    return fallback;
}

// ---- Custom mod-to-mod event registry (DispatchEvent / SetEventHandler "<custom>") ----

struct CustomListener {
    UInt32 hostFormID;
    std::string scriptName;
    std::string funcName;
};

std::mutex g_eventLock;
std::unordered_map<std::string, std::vector<CustomListener>> g_customEvents;

bool RegisterCustomEvent(StaticFunctionTag *, BSFixedString eventName, TESForm *host, BSFixedString script,
                         BSFixedString func) {
    std::string key = Lower(eventName.c_str());
    const char *sc = script.c_str(), *fn = func.c_str();
    if (key.empty() || !sc || !*sc || !fn || !*fn) return false;
    UInt32 fid = host ? host->formID : 0u;
    std::lock_guard<std::mutex> hold(g_eventLock);
    auto &vec = g_customEvents[key];
    for (const auto &it : vec) {
        if (it.hostFormID == fid && it.scriptName == sc && it.funcName == fn) return true;
    }
    vec.push_back({fid, sc, fn});
    return true;
}

bool UnregisterCustomEvent(StaticFunctionTag *, BSFixedString eventName, TESForm *host, BSFixedString script,
                           BSFixedString func) {
    std::string key = Lower(eventName.c_str());
    const char *sc = script.c_str(), *fn = func.c_str();
    if (key.empty() || !sc || !*sc || !fn || !*fn) return false;
    UInt32 fid = host ? host->formID : 0u;
    std::lock_guard<std::mutex> hold(g_eventLock);
    auto it = g_customEvents.find(key);
    if (it == g_customEvents.end()) return false;
    auto &vec = it->second;
    size_t before = vec.size();
    vec.erase(std::remove_if(vec.begin(), vec.end(),
                             [&](const CustomListener &l) {
                                 return l.hostFormID == fid && l.scriptName == sc && l.funcName == fn;
                             }),
              vec.end());
    return vec.size() != before;
}

VMArray<TESForm *> GetCustomEventHosts(StaticFunctionTag *, BSFixedString eventName) {
    VMArray<TESForm *> out;
    std::string key = Lower(eventName.c_str());
    std::vector<UInt32> ids;
    {
        std::lock_guard<std::mutex> hold(g_eventLock);
        auto it = g_customEvents.find(key);
        if (it != g_customEvents.end()) {
            for (const auto &l : it->second) ids.push_back(l.hostFormID);
        }
    }
    for (UInt32 fid : ids) {
        TESForm *f = fid ? LookupFormByID(fid) : nullptr;
        out.Push(&f);
    }
    return out;
}

VMArray<BSFixedString> GetCustomEventScripts(StaticFunctionTag *, BSFixedString eventName) {
    VMArray<BSFixedString> out;
    std::string key = Lower(eventName.c_str());
    std::lock_guard<std::mutex> hold(g_eventLock);
    auto it = g_customEvents.find(key);
    if (it != g_customEvents.end()) {
        for (const auto &l : it->second) {
            BSFixedString s(l.scriptName.c_str());
            out.Push(&s);
        }
    }
    return out;
}

VMArray<BSFixedString> GetCustomEventFuncs(StaticFunctionTag *, BSFixedString eventName) {
    VMArray<BSFixedString> out;
    std::string key = Lower(eventName.c_str());
    std::lock_guard<std::mutex> hold(g_eventLock);
    auto it = g_customEvents.find(key);
    if (it != g_customEvents.end()) {
        for (const auto &l : it->second) {
            BSFixedString s(l.funcName.c_str());
            out.Push(&s);
        }
    }
    return out;
}

// ---- GMST writer, DataHandler form scans (GLTA), BGSPerk, TESFaction, NPC alignment karma & MagicItem effects ----

bool SetNumericGameSetting(StaticFunctionTag *, BSFixedString name, float val) {
    const char *n = name.c_str();
    if (!n || !*n) return false;
    Setting *s = GetGameSetting(n);
    if (!s && _stricmp(n, "fAVDCarryWeightsBase") == 0) s = GetGameSetting("fAVDCarryWeightBase");
    if (!s) return false;
    switch (s->GetType()) {
    case Setting::kType_Float:
        s->data.f32 = val;
        return true;
    case Setting::kType_Integer:
        s->data.s32 = static_cast<SInt32>(val);
        return true;
    case Setting::kType_Bool:
        s->data.u8 = (val != 0.0f) ? 1 : 0;
        return true;
    default:
        return false;
    }
}

// FNV's record type codes (xNVSE's GameForms.h). Creatures (43) and their lists (44) are Fallout 4 people, so 42 and
// 45 give those too and 43 and 44 give none.
const SInt32 LAST_FNV_TYPE = 0x78;

int FnvToFo4FormType(SInt32 fnvType) {
    switch (fnvType) {
    case 8:  return kFormType_FACT;
    case 12: return kFormType_RACE;
    case 16: return kFormType_MGEF;
    case 19: return kFormType_ENCH;
    case 20: return kFormType_SPEL;
    case 21: return kFormType_ACTI;
    case 22: return kFormType_TACT;
    case 23: return kFormType_TERM;
    case 24: return kFormType_ARMO;
    case 25: return kFormType_BOOK;
    case 27: return kFormType_CONT;
    case 28: return kFormType_DOOR;
    case 29: return kFormType_INGR;
    case 30: return kFormType_LIGH;
    case 31: return kFormType_MISC;
    case 32: return kFormType_STAT;
    case 34: return kFormType_MSTT;
    case 38: return kFormType_FLOR;
    case 39: return kFormType_FURN;
    case 40: return kFormType_WEAP;
    case 41: return kFormType_AMMO;
    case 42: return kFormType_NPC_;
    case 45: return kFormType_LVLN;
    case 46: return kFormType_KEYM;
    case 47: return kFormType_ALCH;
    case 49: return kFormType_NOTE;
    case 51: return kFormType_PROJ;
    case 52: return kFormType_LVLI;
    case 57: return kFormType_CELL;
    case 65: return kFormType_WRLD;
    case 71: return kFormType_QUST;
    case 85: return kFormType_FLST;
    case 86: return kFormType_PERK;
    case 98: return kFormType_MESG;
    default: return -1;
    }
}

// Whether `base` is a creature in FO3/FNV: its race is neither a person's (ActorTypeNPC) nor a super mutant's
// (ActorTypeSuperMutant), as TES4Polyfill.GetIsCreature tests.
bool IsCreature(TESForm *base) {
    TESRace *race = static_cast<TESNPC *>(base)->race.race;
    if (!race) return false;
    const auto &words = race->keywordForm;
    for (UInt32 i = 0; words.keywords && i < words.numKeywords; ++i) {
        if (words.keywords[i] && (words.keywords[i]->formID == 0x13794 || words.keywords[i]->formID == 0x6D7B6))
            return false;
    }
    return true;
}

SInt32 GetFormType(StaticFunctionTag *, TESForm *form) {
    return FnvFormType(form);
}

// The converted plugins' forms of type `fnvType`: the source game has none of Fallout 4's.
std::vector<TESForm *> LoadedTypeForms(SInt32 fnvType) {
    int fo4Type = FnvToFo4FormType(fnvType);
    if (fo4Type < 0 || !g_dataHandler || !*g_dataHandler) return {};
    auto *base = reinterpret_cast<const tArray<TESForm *> *>(&(*g_dataHandler)->arrNONE);
    return ConvertedForms(base[fo4Type]);
}

SInt32 GetLoadedTypeCount(StaticFunctionTag *, SInt32 fnvType) {
    return static_cast<SInt32>(LoadedTypeForms(fnvType).size());
}

VMArray<TESForm *> GetLoadedTypeSlice(StaticFunctionTag *, SInt32 fnvType, SInt32 start, SInt32 maxCount) {
    VMArray<TESForm *> out;
    if (start < 0 || maxCount <= 0) return out;
    std::vector<TESForm *> forms = LoadedTypeForms(fnvType);
    size_t end = (std::min)(forms.size(), static_cast<size_t>(start) + (std::min<SInt32>)(maxCount, 120));
    for (size_t i = static_cast<size_t>(start); i < end; ++i) out.Push(&forms[i]);
    return out;
}

SInt32 GetPerkTrait(StaticFunctionTag *, TESForm *form, SInt32 trait) {
    if (!form || form->formType != kFormType_PERK) return 0;
    auto *p = static_cast<BGSPerk *>(form);
    switch (trait) {
    case 0: return p->trait;
    case 1: return p->playable;
    case 2: return p->hidden;
    case 3: return p->perkLevel;
    case 4: return p->numRanks;
    default: return 0;
    }
}

bool SetPerkTrait(StaticFunctionTag *, TESForm *form, SInt32 trait, SInt32 val) {
    if (!form || form->formType != kFormType_PERK) return false;
    auto *p = static_cast<BGSPerk *>(form);
    UInt8 b = static_cast<UInt8>((std::max<SInt32>)(0, (std::min<SInt32>)(val, 255)));
    switch (trait) {
    case 0: p->trait = b; return true;
    case 1: p->playable = b; return true;
    case 2: p->hidden = b; return true;
    case 3: p->perkLevel = b; return true;
    case 4: p->numRanks = b; return true;
    default: return false;
    }
}

SInt32 GetFactionFlags(StaticFunctionTag *, TESForm *form) {
    if (!form || form->formType != kFormType_FACT) return 0;
    return static_cast<SInt32>(*reinterpret_cast<const UInt32 *>(reinterpret_cast<uintptr_t>(form) + 0x58));
}

bool SetFactionFlags(StaticFunctionTag *, TESForm *form, SInt32 flags) {
    if (!form || form->formType != kFormType_FACT) return false;
    *reinterpret_cast<UInt32 *>(reinterpret_cast<uintptr_t>(form) + 0x58) = static_cast<UInt32>(flags);
    return true;
}

float SettingOrDefault(const char *name, float fallback) {
    Setting *s = GetGameSetting(name);
    if (!s) return fallback;
    if (s->GetType() == Setting::kType_Float) return s->data.f32;
    if (s->GetType() == Setting::kType_Integer) return static_cast<float>(s->data.s32);
    return fallback;
}

BGSKeyword *FindKeywordByName(const char *editorId) {
    if (!g_dataHandler || !*g_dataHandler) return nullptr;
    auto &kws = (*g_dataHandler)->arrKYWD;
    for (UInt32 i = 0; i < kws.count; ++i) {
        BGSKeyword *kw = nullptr;
        if (kws.GetNthItem(i, kw) && kw && kw->keyword.c_str() && _stricmp(kw->keyword.c_str(), editorId) == 0)
            return kw;
    }
    return nullptr;
}

bool SetBaseKarma(StaticFunctionTag *, TESForm *form, SInt32 karma) {
    if (!form || form->formType != kFormType_NPC_) return false;
    static const char *kAlignNames[4] = {
        "FNV_AlignmentVeryEvil", "FNV_AlignmentEvil", "FNV_AlignmentGood", "FNV_AlignmentVeryGood"
    };
    BGSKeyword *align[4] = {
        FindKeywordByName(kAlignNames[0]), FindKeywordByName(kAlignNames[1]),
        FindKeywordByName(kAlignNames[2]), FindKeywordByName(kAlignNames[3])
    };
    float f = static_cast<float>(karma);
    BGSKeyword *want = nullptr;
    if (f <= SettingOrDefault("fAlignVeryEvilMaxKarma", -750.0f)) want = align[0];
    else if (f <= SettingOrDefault("fAlignEvilMaxKarma", -250.0f)) want = align[1];
    else if (f >= SettingOrDefault("fAlignVeryGoodMinKarma", 750.0f)) want = align[3];
    else if (f >= SettingOrDefault("fAlignGoodMinKarma", 250.0f)) want = align[2];

    auto &kf = static_cast<TESNPC *>(form)->keywords;
    std::vector<BGSKeyword *> kept;
    kept.reserve(kf.numKeywords + 1);
    for (UInt32 i = 0; i < kf.numKeywords; ++i) {
        BGSKeyword *cur = kf.keywords ? kf.keywords[i] : nullptr;
        if (!cur) continue;
        bool isAlign = (cur == align[0] || cur == align[1] || cur == align[2] || cur == align[3]);
        if (!isAlign) kept.push_back(cur);
    }
    if (want) kept.push_back(want);
    BGSKeyword **next = nullptr;
    if (!kept.empty()) {
        next = static_cast<BGSKeyword **>(Heap_Allocate(sizeof(BGSKeyword *) * kept.size()));
        if (!next) return false;
        std::memcpy(next, kept.data(), sizeof(BGSKeyword *) * kept.size());
    }
    if (kf.keywords) Heap_Free(kf.keywords);
    kf.keywords = next;
    kf.numKeywords = static_cast<UInt32>(kept.size());
    return true;
}

struct F3NVEffectItem {
    float magnitude;
    SInt32 area;
    SInt32 duration;
    UInt32 pad0C;
    TESForm *effectSetting;
    float rawCost;
    UInt32 pad1C;
    void *conditions;
};
static_assert(sizeof(F3NVEffectItem) == 0x28, "EffectItem size must match FO4 layout");

tArray<F3NVEffectItem *> *MagicEffectsOf(TESForm *form) {
    if (!form) return nullptr;
    if (form->formType != kFormType_ALCH && form->formType != kFormType_SPEL &&
        form->formType != kFormType_ENCH && form->formType != kFormType_INGR)
        return nullptr;
    return reinterpret_cast<tArray<F3NVEffectItem *> *>(reinterpret_cast<uintptr_t>(form) + 0x98);
}

SInt32 GetNumEffects(StaticFunctionTag *, TESForm *form) {
    auto *list = MagicEffectsOf(form);
    return list ? static_cast<SInt32>(list->count) : 0;
}

TESForm *GetNthEffectBase(StaticFunctionTag *, TESForm *form, SInt32 index) {
    auto *list = MagicEffectsOf(form);
    if (!list || index < 0 || static_cast<UInt32>(index) >= list->count) return nullptr;
    F3NVEffectItem *item = nullptr;
    return (list->GetNthItem(static_cast<UInt32>(index), item) && item) ? item->effectSetting : nullptr;
}

bool RemoveNthEffect(StaticFunctionTag *, TESForm *form, SInt32 index) {
    auto *list = MagicEffectsOf(form);
    if (!list || index < 0 || static_cast<UInt32>(index) >= list->count) return false;
    return list->Remove(static_cast<UInt32>(index));
}

bool AddNewEffect(StaticFunctionTag *, TESForm *form, TESForm *effect, SInt32 duration, float magnitude) {
    auto *list = MagicEffectsOf(form);
    if (!list || !effect || effect->formType != kFormType_MGEF) return false;
    auto *item = static_cast<F3NVEffectItem *>(Heap_Allocate(sizeof(F3NVEffectItem)));
    if (!item) return false;
    std::memset(item, 0, sizeof(F3NVEffectItem));
    item->magnitude = magnitude;
    item->duration = duration;
    item->effectSetting = effect;
    list->Push(item);
    return true;
}

}  // namespace

bool ReadIniMerged(const char *setting, const char *file, const char *plugin, std::string &out) {
    fs::path path, mcm;
    std::string section, key;
    if (!IniPath(file, plugin, path) || !SplitSetting(setting, section, key)) return false;
    if (McmIniPath(path, mcm) && ReadOneIni(mcm, section, key, out)) return true;
    return ReadOneIni(path, section, key, out);
}

bool ParseIniFloat(const std::string &raw, float &out) {
    if (raw.empty()) return false;
    std::string low = Lower(raw.c_str());
    if (low == "true") {
        out = 1.0f;
        return true;
    }
    if (low == "false") {
        out = 0.0f;
        return true;
    }
    char *end = nullptr;
    double v = std::strtod(raw.c_str(), &end);
    if (end == raw.c_str()) return false;
    out = static_cast<float>(v);
    return true;
}

bool WriteIniSynced(const char *setting, const char *value, const char *file, const char *plugin) {
    fs::path path, mcm;
    std::string section, key, existing;
    if (!IniPath(file, plugin, path) || !SplitSetting(setting, section, key)) return false;
    std::error_code ec;
    fs::create_directories(path.parent_path(), ec);
    const char *text = value ? value : "";
    bool ok = WritePrivateProfileStringA(section.c_str(), key.c_str(), text, path.string().c_str()) != 0;
    if (McmIniPath(path, mcm) && ReadOneIni(mcm, section, key, existing))
        WritePrivateProfileStringA(section.c_str(), key.c_str(), text, mcm.string().c_str());
    return ok;
}

SInt32 FnvFormType(TESForm *form) {
    auto *ref = form ? DYNAMIC_CAST(form, TESForm, TESObjectREFR) : nullptr;
    TESForm *base = ref && ref->baseForm ? ref->baseForm : form;
    if (!base) return 0;
    if (base->formType == kFormType_NPC_ && IsCreature(base)) return 43;
    for (SInt32 type = 1; type <= LAST_FNV_TYPE; ++type) {
        if (FnvToFo4FormType(type) == base->formType) return type;
    }
    return 0;
}

void RegisterExtenderIO(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, VMArray<BSFixedString>, BSFixedString, BSFixedString>(
        "GetINISectionNames", EXTENDER_SCRIPT, GetINISectionNames, vm));
    vm->RegisterFunction(
        new NativeFunction3<StaticFunctionTag, VMArray<BSFixedString>, BSFixedString, BSFixedString, BSFixedString>(
            "GetINISectionKeys", EXTENDER_SCRIPT, GetINISectionKeys, vm));
    vm->RegisterFunction(
        new NativeFunction3<StaticFunctionTag, VMArray<BSFixedString>, BSFixedString, BSFixedString, BSFixedString>(
            "GetINISectionVals", EXTENDER_SCRIPT, GetINISectionVals, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, BSFixedString, BSFixedString, BSFixedString>(
        "HasINISetting", EXTENDER_SCRIPT, HasINISetting, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, BSFixedString, BSFixedString, BSFixedString>(
        "RemoveINIKey", EXTENDER_SCRIPT, RemoveINIKey, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, BSFixedString, BSFixedString, BSFixedString>(
        "RemoveINISection", EXTENDER_SCRIPT, RemoveINISection, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, VMArray<BSFixedString>, BSFixedString, BSFixedString,
                                             bool>("ListDirectory", EXTENDER_SCRIPT, ListDirectory, vm));
    vm->RegisterFunction(
        new NativeFunction3<StaticFunctionTag, BSFixedString, BSFixedString, BSFixedString, BSFixedString>(
            "ReadJSONString", EXTENDER_SCRIPT, ReadJSONString, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, float, BSFixedString, BSFixedString, float>(
        "ReadJSONFloat", EXTENDER_SCRIPT, ReadJSONFloat, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, bool, BSFixedString, TESForm *, BSFixedString, BSFixedString>(
            "RegisterCustomEvent", EXTENDER_SCRIPT, RegisterCustomEvent, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, bool, BSFixedString, TESForm *, BSFixedString, BSFixedString>(
            "UnregisterCustomEvent", EXTENDER_SCRIPT, UnregisterCustomEvent, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, VMArray<TESForm *>, BSFixedString>(
        "GetCustomEventHosts", EXTENDER_SCRIPT, GetCustomEventHosts, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, VMArray<BSFixedString>, BSFixedString>(
        "GetCustomEventScripts", EXTENDER_SCRIPT, GetCustomEventScripts, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, VMArray<BSFixedString>, BSFixedString>(
        "GetCustomEventFuncs", EXTENDER_SCRIPT, GetCustomEventFuncs, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, BSFixedString, float>(
        "SetNumericGameSetting", EXTENDER_SCRIPT, SetNumericGameSetting, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, SInt32>(
        "GetLoadedTypeCount", EXTENDER_SCRIPT, GetLoadedTypeCount, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, TESForm *>(
        "GetFormType", EXTENDER_SCRIPT, GetFormType, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, VMArray<TESForm *>, SInt32, SInt32, SInt32>(
        "GetLoadedTypeSlice", EXTENDER_SCRIPT, GetLoadedTypeSlice, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, TESForm *, SInt32>(
        "GetPerkTrait", EXTENDER_SCRIPT, GetPerkTrait, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, SInt32, SInt32>(
        "SetPerkTrait", EXTENDER_SCRIPT, SetPerkTrait, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, TESForm *>(
        "GetFactionFlags", EXTENDER_SCRIPT, GetFactionFlags, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, SInt32>(
        "SetFactionFlags", EXTENDER_SCRIPT, SetFactionFlags, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, SInt32>(
        "SetBaseKarma", EXTENDER_SCRIPT, SetBaseKarma, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, TESForm *>(
        "GetNumEffects", EXTENDER_SCRIPT, GetNumEffects, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, TESForm *, SInt32>(
        "GetNthEffectBase", EXTENDER_SCRIPT, GetNthEffectBase, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, SInt32>(
        "RemoveNthEffect", EXTENDER_SCRIPT, RemoveNthEffect, vm));
    vm->RegisterFunction(new NativeFunction4<StaticFunctionTag, bool, TESForm *, TESForm *, SInt32, float>(
        "AddNewEffect", EXTENDER_SCRIPT, AddNewEffect, vm));
    AnyThread(vm, {"GetINISectionNames", "GetINISectionKeys", "GetINISectionVals", "HasINISetting",
                    "ListDirectory", "ReadJSONString", "ReadJSONFloat", "RegisterCustomEvent", "UnregisterCustomEvent",
                    "GetCustomEventHosts", "GetCustomEventScripts", "GetCustomEventFuncs", "SetNumericGameSetting",
                    "GetLoadedTypeCount", "GetLoadedTypeSlice", "GetFormType", "GetPerkTrait", "SetPerkTrait", "GetFactionFlags", "SetFactionFlags"});
}

}  // namespace condition
