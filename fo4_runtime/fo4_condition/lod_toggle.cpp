// F3NV: load-order-independent object-LOD ToggleRefID resolution with native Opposite-of-Parent support (issue #111).
//
// Fallout4.exe 1.11.240. Both object-LOD ToggleRefID readers — 0x7C32A0 (live refresh when a 0x100 marker flips) and
// 0x7C3A30 (when a .bto finishes loading) — look up NiIntegerExtraData("ToggleRefID") verbatim through
// TESForm::GetFormByID (0x311B80) without remapping the high mod-index byte, and check only two fields on the returned
// TESForm*: formType (+0x1A == kFormType_REFR) and flags (+0x10, bit 11 kFlag_IsDisabled -> SetAppCulled).
//
// lod_bake stamps synthetic 0x7Fxxxxxx ToggleRefIDs into LODGen's EnableParent column and writes loose
// Data\LODSettings\F3NV_lod_toggles.json mapping each synthetic ID to {plugin, id, opposite}. On GameLoaded we resolve
// each entry against the live load order (full ESM/ESP and light ESL), set flag 0x100 (LOD Respects Enable State) on
// every resolved parent so Enable()/Disable() refreshes loaded .bto tiles live, and redirect both 0x311B80 calls
// (0x7C3339 and 0x7C3C70) so synthetic IDs return a culled/shown dummy TESForm reflecting (disabled ^ opposite).
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se_common/BranchTrampoline.h"

#include <windows.h>

#include <atomic>
#include <cctype>
#include <cstddef>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <unordered_map>

namespace fs = std::filesystem;

namespace condition {

namespace {

using LookupFormFn = TESForm *(*)(UInt32);
RelocAddr<LookupFormFn> GetFormByID(0x311B80);
RelocAddr<uintptr_t> REFRESH_LOOKUP_CALL(0x7C3339);
RelocAddr<uintptr_t> LOAD_LOOKUP_CALL(0x7C3C70);

const UInt32 FLAG_LOD_RESPECTS_ENABLE = 0x00000100;

static_assert(offsetof(TESForm, flags) == 0x10, "TESForm::flags offset mismatch");
static_assert(offsetof(TESForm, formType) == 0x1A, "TESForm::formType offset mismatch");

struct ToggleEntry {
    UInt32 runtimeFormId;
    bool opposite;
};

struct alignas(8) DummyRef {
    UInt8 raw[0x20];
};

DummyRef MakeDummy(UInt32 flags) {
    DummyRef d{};
    *reinterpret_cast<UInt32 *>(d.raw + 0x10) = flags;
    d.raw[0x1A] = kFormType_REFR;
    return d;
}

DummyRef g_shownRef = MakeDummy(0);
DummyRef g_culledRef = MakeDummy(TESForm::kFlag_IsDisabled);

std::mutex g_toggleLock;
std::unordered_map<UInt32, ToggleEntry> g_toggles;
std::atomic<bool> g_togglesReady{false};

fs::path ToggleTablePath() {
    char path[MAX_PATH];
    DWORD len = GetModuleFileNameA(nullptr, path, MAX_PATH);
    if (!len || len >= MAX_PATH) return {};
    return fs::path(path).parent_path() / "Data" / "LODSettings" / "F3NV_lod_toggles.json";
}

ModInfo *FindLoadedMod(const std::string &name) {
    if (!*g_dataHandler) return nullptr;
    ModList &mods = (*g_dataHandler)->modList;
    for (UInt32 i = 0; i < mods.loadedMods.count; ++i) {
        if (mods.loadedMods[i] && !_stricmp(mods.loadedMods[i]->name, name.c_str())) return mods.loadedMods[i];
    }
    for (UInt32 i = 0; i < mods.lightMods.count; ++i) {
        if (mods.lightMods[i] && !_stricmp(mods.lightMods[i]->name, name.c_str())) return mods.lightMods[i];
    }
    return nullptr;
}

void SkipSpace(const std::string &s, size_t &i) {
    while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i;
}

bool ParseString(const std::string &s, size_t &i, std::string &out) {
    SkipSpace(s, i);
    if (i >= s.size() || s[i] != '"') return false;
    ++i;
    out.clear();
    while (i < s.size()) {
        char c = s[i++];
        if (c == '"') return true;
        if (c == '\\' && i < s.size()) c = s[i++];
        out.push_back(c);
    }
    return false;
}

bool ParseBool(const std::string &s, size_t &i, bool &out) {
    SkipSpace(s, i);
    if (s.compare(i, 4, "true") == 0) {
        i += 4;
        out = true;
        return true;
    }
    if (s.compare(i, 5, "false") == 0) {
        i += 5;
        out = false;
        return true;
    }
    return false;
}

bool ParseHex32(const std::string &hex, UInt32 &out) {
    if (hex.empty()) return false;
    char *end = nullptr;
    unsigned long val = std::strtoul(hex.c_str(), &end, 16);
    if (!end || *end != '\0') return false;
    out = static_cast<UInt32>(val);
    return true;
}

// Parse one {"plugin": "...", "id": "...", "opposite": true|false} object.
bool ParseEntryObject(const std::string &s, size_t &i, std::string &plugin, UInt32 &localId, bool &opposite) {
    SkipSpace(s, i);
    if (i >= s.size() || s[i] != '{') return false;
    ++i;
    plugin.clear();
    localId = 0;
    opposite = false;
    bool hasPlugin = false, hasId = false;
    while (i < s.size()) {
        SkipSpace(s, i);
        if (i < s.size() && s[i] == '}') {
            ++i;
            return hasPlugin && hasId;
        }
        std::string key;
        if (!ParseString(s, i, key)) return false;
        SkipSpace(s, i);
        if (i >= s.size() || s[i] != ':') return false;
        ++i;
        if (key == "plugin") {
            if (!ParseString(s, i, plugin)) return false;
            hasPlugin = true;
        } else if (key == "id") {
            std::string idHex;
            if (!ParseString(s, i, idHex) || !ParseHex32(idHex, localId)) return false;
            hasId = true;
        } else if (key == "opposite") {
            if (!ParseBool(s, i, opposite)) return false;
        } else {
            return false;
        }
        SkipSpace(s, i);
        if (i < s.size() && s[i] == ',') ++i;
    }
    return false;
}

TESForm *LookupLodToggle(UInt32 id) {
    if (g_togglesReady.load(std::memory_order_acquire)) {
        auto it = g_toggles.find(id);
        if (it != g_toggles.end()) {
            TESForm *real = GetFormByID(it->second.runtimeFormId);
            if (!real || (real->formType != kFormType_REFR && real->formType != kFormType_ACHR)) return nullptr;
            bool disabled = (real->flags & TESForm::kFlag_IsDisabled) != 0;
            bool culled = disabled ^ it->second.opposite;
            return reinterpret_cast<TESForm *>(culled ? &g_culledRef : &g_shownRef);
        }
    }
    return GetFormByID(id);
}

}  // namespace

bool HookLodToggles() {
    uintptr_t target = GetFormByID.GetUIntPtr();
    uintptr_t refreshSite = REFRESH_LOOKUP_CALL.GetUIntPtr();
    uintptr_t loadSite = LOAD_LOOKUP_CALL.GetUIntPtr();
    bool okRefresh = CallsTarget(refreshSite, target);
    bool okLoad = CallsTarget(loadSite, target);
    bool hooked = okRefresh && okLoad &&
                  g_branchTrampoline.Write5Call(refreshSite, uintptr_t(LookupLodToggle)) &&
                  g_branchTrampoline.Write5Call(loadSite, uintptr_t(LookupLodToggle));
    _MESSAGE("object LOD ToggleRefID %s",
             hooked ? "hooked" : (okRefresh && okLoad) ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

void ApplyLodToggleFlags() {
    if (!g_togglesReady.load(std::memory_order_acquire)) return;
    for (const auto &kv : g_toggles) {
        TESForm *real = GetFormByID(kv.second.runtimeFormId);
        if (real && (real->formType == kFormType_REFR || real->formType == kFormType_ACHR)) {
            real->flags |= FLAG_LOD_RESPECTS_ENABLE;
        }
    }
}

void LoadLodToggles() {
    std::lock_guard<std::mutex> hold(g_toggleLock);
    if (g_togglesReady.load(std::memory_order_relaxed)) {
        ApplyLodToggleFlags();
        return;
    }
    fs::path path = ToggleTablePath();
    std::ifstream in(path, std::ios::binary);
    if (!in) return;
    std::string text((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    size_t i = 0;
    SkipSpace(text, i);
    if (i >= text.size() || text[i] != '{') return;
    ++i;
    size_t total = 0, resolved = 0;
    while (i < text.size()) {
        SkipSpace(text, i);
        if (i < text.size() && text[i] == '}') break;
        std::string synthHex;
        if (!ParseString(text, i, synthHex)) break;
        SkipSpace(text, i);
        if (i >= text.size() || text[i] != ':') break;
        ++i;
        std::string plugin;
        UInt32 synthId = 0, localId = 0;
        bool opposite = false;
        if (!ParseEntryObject(text, i, plugin, localId, opposite)) break;
        if (ParseHex32(synthHex, synthId)) {
            ++total;
            if (ModInfo *mod = FindLoadedMod(plugin)) {
                UInt32 fullId = mod->GetFormID(localId);
                if (TESForm *real = GetFormByID(fullId)) {
                    if (real->formType == kFormType_REFR || real->formType == kFormType_ACHR) {
                        real->flags |= FLAG_LOD_RESPECTS_ENABLE;
                        g_toggles[synthId] = {fullId, opposite};
                        ++resolved;
                    }
                }
            }
        }
        SkipSpace(text, i);
        if (i < text.size() && text[i] == ',') ++i;
    }
    if (!g_toggles.empty()) g_togglesReady.store(true, std::memory_order_release);
    _MESSAGE("object LOD toggles loaded: %zu/%zu resolved", resolved, total);
}

}  // namespace condition
