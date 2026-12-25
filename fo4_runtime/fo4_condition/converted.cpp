// Which converted plugin a form or an actor comes from (condition.h).
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameReferences.h"

#include <cstring>
#include <unordered_set>

namespace condition {

namespace {

// The author every converted plugin's header names (fo4_import/base/writer.py's FO4PluginWriter).
const char *CONVERTER = "fo3fnv-in-fo4";
const char *NEW_VEGAS = "FalloutNV.esm";
const char *FALLOUT3 = "Fallout3.esm";

// Whether any plugin in `mods` has our converter's author (and matches `name` when non-null).
bool HasMod(tArray<ModInfo *> &mods, const char *name) {
    for (UInt32 i = 0; i < mods.count; ++i) {
        const char *author = mods[i] ? mods[i]->author.Get() : nullptr;
        if (!author || std::strcmp(author, CONVERTER) != 0) continue;
        if (!name || !_stricmp(mods[i]->name, name)) return true;
    }
    return false;
}

bool ConvertedModLoaded(const char *name) {
    if (!*g_dataHandler) return false;
    ModList &mods = (*g_dataHandler)->modList;
    return HasMod(mods.loadedMods, name) || HasMod(mods.lightMods, name);
}

// The plugin of `mods` holding `formID`, when the converter wrote it; else null.
ModInfo *Owner(tArray<ModInfo *> &mods, UInt32 formID) {
    for (UInt32 i = 0; i < mods.count; ++i) {
        if (!mods[i]->IsFormInMod(formID)) continue;
        const char *author = mods[i]->author.Get();
        return author && !std::strcmp(author, CONVERTER) ? mods[i] : nullptr;
    }
    return nullptr;
}

using CrimeFactionFn = TESForm *(*)(Actor *);
RelocAddr<CrimeFactionFn> CrimeFactionOf(0xC688C0);

}  // namespace

TESForm *CrimeFaction(Actor *actor) {
    return CrimeFactionOf(actor);
}

ModInfo *ConvertedPlugin(const TESForm *form) {
    if (!form || !*g_dataHandler) return nullptr;
    ModList &mods = (*g_dataHandler)->modList;
    ModInfo *plugin = Owner(mods.loadedMods, form->formID);
    return plugin ? plugin : Owner(mods.lightMods, form->formID);
}

std::vector<TESForm *> ConvertedForms(const tArray<TESForm *> &forms) {
    std::vector<TESForm *> out;
    if (!*g_dataHandler) return out;
    std::unordered_set<UInt32> ours;
    ModList &mods = (*g_dataHandler)->modList;
    for (tArray<ModInfo *> *list : {&mods.loadedMods, &mods.lightMods})
        for (UInt32 i = 0; i < list->count; ++i) {
            const char *author = (*list)[i] ? (*list)[i]->author.Get() : nullptr;
            if (author && !std::strcmp(author, CONVERTER)) ours.insert((*list)[i]->GetPartialIndex());
        }
    for (UInt32 i = 0; i < forms.count; ++i) {
        TESForm *form = forms.entries[i];
        if (!form) continue;
        UInt32 plugin = form->formID >> 24;
        if (ours.count(plugin == 0xFE ? form->formID >> 12 : plugin)) out.push_back(form);
    }
    return out;
}

ModInfo *ConvertedActor(Actor *actor) {
    auto *base = actor ? static_cast<TESNPC *>(actor->baseForm) : nullptr;
    if (ModInfo *plugin = ConvertedPlugin(actor)) return plugin;
    if (!base || base->formType != TESNPC::kTypeID) return nullptr;
    if (ModInfo *plugin = ConvertedPlugin(base)) return plugin;
    if (ModInfo *plugin = ConvertedPlugin(CrimeFaction(actor))) return plugin;
    return ConvertedPlugin(base->race.race);
}

bool NewVegas(Actor *actor) {
    ModInfo *plugin = ConvertedActor(actor);
    if (!plugin) return false;
    if (!_stricmp(plugin->name, NEW_VEGAS)) return true;
    for (UInt32 i = 0; plugin->refModInfo && i < plugin->numRefMods; ++i)
        if (plugin->refModInfo[i] && !_stricmp(plugin->refModInfo[i]->name, NEW_VEGAS)) return true;
    return false;
}

bool Teammate(Actor *actor) {
    return actor && actor != *g_player && (actor->actorFlags & Actor::kFlag_Teammate);
}

bool HasConvertedPlugin() {
    return ConvertedModLoaded(nullptr);
}

bool IsNewVegas() {
    return ConvertedModLoaded(NEW_VEGAS);
}

bool IsFallout3() {
    return ConvertedModLoaded(FALLOUT3) && !IsNewVegas();
}

}  // namespace condition
