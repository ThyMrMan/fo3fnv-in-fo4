// Which converted plugin a form or an actor comes from (condition.h).
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameReferences.h"

#include <cstring>

namespace condition {

namespace {

// The author every converted plugin's header names (fo4_import/base/writer.py's FO4PluginWriter).
const char *CONVERTER = "fo3fnv-in-fo4";
const char *NEW_VEGAS = "FalloutNV.esm";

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

}  // namespace condition
