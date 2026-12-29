// F3NV: the EditorIDs of converted records, which Fallout 4 forgets once a plugin is loaded: JohnnyGuitar's
// EditorIDToFormID and GetEditorID for a name only the running script knows
// (docs/fork/nvse_script_language.md#name-tables).
//
// A build writes Data\F4SE\Plugins\F3NV\Names\<plugin>.txt (fo4_import/spike/name_tables.py): a line of the plugin's
// masters, separated by tabs, then "<object id, 6 hex digits> <EditorID>" lines. A record the plugin adds in a master's
// id range has a tab and that master's name after it. Each file is read once, when first asked.
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se/GameRTTI.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <windows.h>

#include <cctype>
#include <cstdlib>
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
const char *FOLDER = "Data\\F4SE\\Plugins\\F3NV\\Names";
const size_t ID_DIGITS = 6;

// A record: its object id in `owner`, the plugin with the table when empty.
struct Record {
    UInt32 id;
    std::string owner;
};

// One plugin's table: its records by lower-case name, and their names by owner (lower case) and object id.
struct Table {
    std::vector<std::string> masters;
    std::unordered_map<std::string, Record> records;
    std::unordered_map<std::string, std::unordered_map<UInt32, std::string>> names;
};

std::mutex g_lock;
std::unordered_map<std::string, Table> g_tables;

std::string Lower(std::string text) {
    for (char &c : text) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return text;
}

fs::path TablePath(const std::string &plugin) {
    char exe[MAX_PATH];
    DWORD len = GetModuleFileNameA(nullptr, exe, MAX_PATH);
    if (!len || len >= MAX_PATH) return {};
    return fs::path(exe).parent_path() / FOLDER / (plugin + ".txt");
}

// The table of `plugin`, read the first time; empty without a file. The caller holds g_lock.
const Table &TableOf(const std::string &plugin) {
    auto found = g_tables.try_emplace(Lower(plugin));
    Table &table = found.first->second;
    if (!found.second) return table;
    std::ifstream in(TablePath(plugin));
    std::string line;
    if (std::getline(in, line)) {
        std::istringstream masters(line);
        for (std::string name; std::getline(masters, name, '\t');) table.masters.push_back(name);
    }
    while (std::getline(in, line)) {
        if (line.size() < ID_DIGITS + 2) continue;
        UInt32 id = static_cast<UInt32>(std::strtoul(line.substr(0, ID_DIGITS).c_str(), nullptr, 16));
        size_t tab = line.find('\t');
        std::string name = line.substr(ID_DIGITS + 1, tab == std::string::npos ? tab : tab - ID_DIGITS - 1);
        std::string owner = tab == std::string::npos ? "" : line.substr(tab + 1);
        table.names[Lower(owner)].emplace(id, name);
        table.records.emplace(Lower(name), Record{id, owner});
    }
    if (!table.records.empty()) _MESSAGE("names: %s, %zu records", plugin.c_str(), table.records.size());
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

// The record `name` (lower case) in the table of `plugin`. The caller holds g_lock.
TESForm *FormIn(const std::vector<const ModInfo *> &loaded, const ModInfo *plugin, const std::string &name) {
    const Table &table = TableOf(plugin->name);
    auto found = table.records.find(name);
    if (found == table.records.end()) return nullptr;
    const ModInfo *owner = found->second.owner.empty() ? plugin : Named(loaded, found->second.owner);
    return owner ? LookupFormByID(owner->GetFormID(found->second.id)) : nullptr;
}

// The name `plugin`'s table gives object `id` of `owner` ("" for its own). The caller holds g_lock.
const std::string *NameIn(const ModInfo *plugin, const std::string &owner, UInt32 id) {
    const Table &table = TableOf(plugin->name);
    auto names = table.names.find(owner);
    if (names == table.names.end()) return nullptr;
    auto found = names->second.find(id);
    return found == names->second.end() ? nullptr : &found->second;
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
        const Table &own = TableOf(asking);
        first.push_back(asking);
        first.insert(first.end(), own.masters.rbegin(), own.masters.rend());
    }
    for (const std::string &want : first)
        if (const ModInfo *plugin = Named(loaded, want))
            if (TESForm *form = FormIn(loaded, plugin, low)) return form;
    for (const ModInfo *plugin : loaded)
        if (TESForm *form = FormIn(loaded, plugin, low)) return form;
    return nullptr;
}

TESForm *FormNamed(StaticFunctionTag *, BSFixedString name, BSFixedString asking) {
    return Find(name.c_str() ? name.c_str() : "", asking.c_str() ? asking.c_str() : "");
}

// The name of `form` in its plugin's table, else the one the game itself keeps (quests, keywords, globals...), else in
// the table of a plugin that adds it to another's id range.
std::string NameOf(TESForm *form) {
    std::vector<const ModInfo *> loaded = LoadedPlugins();
    const ModInfo *owner = nullptr;
    for (const ModInfo *plugin : loaded)
        if (plugin->IsFormInMod(form->formID)) owner = plugin;
    UInt32 id = form->formID & (owner && owner->IsLight() ? 0xFFF : 0xFFFFFF);
    std::lock_guard<std::mutex> hold(g_lock);
    if (owner)
        if (const std::string *name = NameIn(owner, "", id)) return *name;
    const char *kept = form->GetEditorID();
    if (kept && *kept) return kept;
    for (const ModInfo *plugin : loaded)
        if (const std::string *name = owner ? NameIn(plugin, Lower(owner->name), id) : nullptr) return *name;
    return "";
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

void RegisterNames(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, BSFixedString, BSFixedString>(
        "FormNamed", EXTENDER_SCRIPT, FormNamed, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, TESForm *>(
        "EditorIDOf", EXTENDER_SCRIPT, EditorIDOf, vm));
    AnyThread(vm, {"FormNamed", "EditorIDOf"});
}

}  // namespace condition
