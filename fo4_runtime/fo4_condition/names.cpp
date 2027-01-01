// F3NV: the EditorIDs of converted records, which Fallout 4 forgets once a plugin is loaded: JohnnyGuitar's
// EditorIDToFormID and GetEditorID (docs/fork/nvse_script_language.md#name-tables).
//
// A converted plugin's own file holds them (plugin_names.h), under the FormIDs the build gave. Placed references are
// built without one, so a build writes Data\F4SE\Plugins\F3NV\Names\<plugin>.txt for them
// (fo4_import/spike/name_tables.py): "<object id, 6 hex digits> <EditorID>" lines. A plugin is read when first asked.
#include "condition.h"
#include "plugin_names.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se/GameRTTI.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <windows.h>

#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

namespace fs = std::filesystem;

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const char *FOLDER = "Data\\F4SE\\Plugins\\F3NV\\Names";
// The master every converted plugin with source records has.
const char *HELPER = "FalloutHelpers.esl";
const size_t ID_DIGITS = 6;

std::mutex g_lock;
std::unordered_map<std::string, PluginNames> g_tables;

fs::path GameFolder() {
    char exe[MAX_PATH];
    DWORD len = GetModuleFileNameA(nullptr, exe, MAX_PATH);
    return !len || len >= MAX_PATH ? fs::path() : fs::path(exe).parent_path();
}

// The records of `plugin`: those its file names, then the references its table does. An older build's table also has
// other records, by ids that may have changed since, and some with a plugin's name after a tab: the file's names win.
// Read the first time; the caller holds g_lock.
const PluginNames &TableOf(const std::string &plugin) {
    auto found = g_tables.try_emplace(Lower(plugin));
    PluginNames &table = found.first->second;
    if (!found.second) return table;
    ULONGLONG start = GetTickCount64();
    table = ReadPluginNames((GameFolder() / "Data" / plugin).string(), HELPER);
    std::ifstream in(GameFolder() / FOLDER / (plugin + ".txt"));
    std::string line;
    std::getline(in, line);
    while (std::getline(in, line)) {
        if (line.size() < ID_DIGITS + 2 || line.find('\t') != std::string::npos) continue;
        UInt32 id = static_cast<UInt32>(std::strtoul(line.substr(0, ID_DIGITS).c_str(), nullptr, 16));
        std::string name = line.substr(ID_DIGITS + 1);
        if (!table.ids.count(Lower(name)) && !table.names.count(id)) table.Add(id, name);
    }
    if (!table.ids.empty())
        _MESSAGE("names: %s, %zu records, %llu ms", plugin.c_str(), table.ids.size(), GetTickCount64() - start);
    return table;
}

std::vector<const ModInfo *> LoadedPlugins() {
    std::vector<const ModInfo *> out;
    if (!g_dataHandler || !*g_dataHandler) return out;
    ModList &mods = (*g_dataHandler)->modList;
    for (tArray<ModInfo *> *list : {&mods.loadedMods, &mods.lightMods})
        for (UInt32 i = 0; i < list->count; ++i)
            if ((*list)[i]) out.push_back((*list)[i]);
    return out;
}

const ModInfo *Named(const std::vector<const ModInfo *> &loaded, const std::string &name) {
    for (const ModInfo *plugin : loaded)
        if (!_stricmp(plugin->name, name.c_str())) return plugin;
    return nullptr;
}

// The record `name` (lower case) of `plugin`. The caller holds g_lock.
TESForm *FormIn(const ModInfo *plugin, const std::string &name) {
    const PluginNames &table = TableOf(plugin->name);
    auto found = table.ids.find(name);
    return found == table.ids.end() ? nullptr : LookupFormByID(plugin->GetFormID(found->second));
}

// JohnnyGuitar EditorIDToFormID: the record named `name` of `asking`, then of its masters, last master first, then of
// the first loaded plugin with one. FO3 and FNV share names, so a script's own game comes before the other.
TESForm *Find(const std::string &name, const std::string &asking) {
    if (name.empty()) return nullptr;
    std::string low = Lower(name);
    std::vector<const ModInfo *> loaded = LoadedPlugins();
    std::lock_guard<std::mutex> hold(g_lock);
    std::vector<std::string> first;
    if (!asking.empty()) {
        const PluginNames &own = TableOf(asking);
        first.push_back(asking);
        first.insert(first.end(), own.masters.rbegin(), own.masters.rend());
    }
    for (const std::string &want : first)
        if (const ModInfo *plugin = Named(loaded, want))
            if (TESForm *form = FormIn(plugin, low)) return form;
    for (const ModInfo *plugin : loaded)
        if (TESForm *form = FormIn(plugin, low)) return form;
    return nullptr;
}

TESForm *FormNamed(StaticFunctionTag *, BSFixedString name, BSFixedString asking) {
    return FormByName(name.c_str(), asking.c_str());
}

// EditorIDToFormID and GetFormFromMod of a record the converter found: the one named `name` of `plugin` alone, which
// may have another FormID than in its own game.
TESForm *FormNamedIn(StaticFunctionTag *, BSFixedString name, BSFixedString plugin) {
    std::string low = Lower(name.c_str() ? name.c_str() : "");
    const ModInfo *from = Named(LoadedPlugins(), plugin.c_str() ? plugin.c_str() : "");
    std::lock_guard<std::mutex> hold(g_lock);
    return from && !low.empty() ? FormIn(from, low) : nullptr;
}

// The name of `form` in its own plugin, else the one the game itself keeps (quests, keywords, globals...).
std::string NameOf(TESForm *form) {
    const ModInfo *owner = nullptr;
    for (const ModInfo *plugin : LoadedPlugins())
        if (plugin->IsFormInMod(form->formID)) owner = plugin;
    if (owner) {
        std::lock_guard<std::mutex> hold(g_lock);
        const PluginNames &table = TableOf(owner->name);
        auto found = table.names.find(form->formID & (owner->IsLight() ? 0xFFF : 0xFFFFFF));
        if (found != table.names.end()) return found->second;
    }
    const char *kept = form->GetEditorID();
    return kept ? kept : "";
}

// JohnnyGuitar GetEditorID: a form's EditorID, or its base's for a reference without one; "" when neither is known.
BSFixedString EditorIDOf(StaticFunctionTag *, TESForm *form) {
    if (!form) return "";
    std::string name = NameOf(form);
    auto *ref = name.empty() ? DYNAMIC_CAST(form, TESForm, TESObjectREFR) : nullptr;
    if (ref && ref->baseForm) name = NameOf(ref->baseForm);
    return name.c_str();
}

}  // namespace

TESForm *FormByName(const char *name, const char *asking) {
    return Find(name ? name : "", asking ? asking : "");
}

TESForm *BaseOf(TESForm *form) {
    if (!form) return nullptr;
    if (auto *ref = DYNAMIC_CAST(form, TESForm, TESObjectREFR)) {
        if (ref->baseForm) return ref->baseForm;
    }
    return form;
}

const char *KeywordNamed(const BGSKeywordForm *list, const char *name, bool start) {
    size_t size = std::strlen(name) + !start;
    for (UInt32 i = 0; list && list->keywords && i < list->numKeywords; ++i) {
        const char *edid = list->keywords[i] ? list->keywords[i]->keyword.c_str() : nullptr;
        if (edid && std::strncmp(edid, name, size) == 0) return edid;
    }
    return nullptr;
}

TESForm *HelperForm(UInt32 id, UInt8 formType) {
    const ModInfo *helpers = Named(LoadedPlugins(), HELPER);
    TESForm *form = helpers ? LookupFormByID(helpers->GetFormID(id)) : nullptr;
    return form && form->formType == formType ? form : nullptr;
}

void RegisterNames(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, BSFixedString, BSFixedString>(
        "FormNamed", EXTENDER_SCRIPT, FormNamed, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, BSFixedString, BSFixedString>(
        "FormNamedIn", EXTENDER_SCRIPT, FormNamedIn, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, TESForm *>(
        "EditorIDOf", EXTENDER_SCRIPT, EditorIDOf, vm));
    AnyThread(vm, {"FormNamed", "FormNamedIn", "EditorIDOf"});
}

}  // namespace condition
