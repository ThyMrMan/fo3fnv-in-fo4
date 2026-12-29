// F3NV: the helper global TES4PipBoyLight is 1 while the player's Pip-Boy light is on
// (docs/fork/fo4_pipeline.md#pipboy-light).
//
// FO3/FNV's light is the ability PipBoyLight, which scripts and lines test with IsSpellTarget. Fallout4.exe 1.11.240
// keeps the light in PlayerCharacter +0xC38, null while it is off (IsPipboyLightOn, 0xD769A0).
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/GameThreads.h"
#include "f4se/PluginAPI.h"

namespace condition {

namespace {

const char *HELPER_PLUGIN = "FalloutHelpers.esl";
const UInt32 LIGHT_GLOBAL = 0xA02;
const size_t PLAYER_LIGHT = 0xC38;

TESGlobal *g_light = nullptr;

class LightTask : public ITaskDelegate {
public:
    void Run() override {
        if (g_light && *g_player) g_light->value = HitField<void *>(*g_player, PLAYER_LIGHT) ? 1.0f : 0.0f;
    }
};

}  // namespace

void WatchPipboyLight(void *taskInterface) {
    static LightTask task;
    static bool watching = false;
    DataHandler *data = *g_dataHandler;
    const ModInfo *helpers = data ? data->LookupLoadedLightModByName(HELPER_PLUGIN) : nullptr;
    TESForm *form = helpers ? LookupFormByID(helpers->GetFormID(LIGHT_GLOBAL)) : nullptr;
    g_light = form && form->formType == kFormType_GLOB ? static_cast<TESGlobal *>(form) : nullptr;
    auto *tasks = static_cast<F4SETaskInterface *>(taskInterface);
    if (g_light && !watching && tasks && tasks->interfaceVersion >= 2) {
        tasks->AddTaskPermanent(&task);
        watching = true;
    }
    _MESSAGE("Pip-Boy light %s", g_light && watching ? "watched" : "not watched (no global)");
}

}  // namespace condition
