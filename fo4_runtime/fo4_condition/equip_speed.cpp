// F3NV: FNV's draw and holster speed on Fallout 4's clips, and everyone's reload speed kept up to date (issue #932;
// docs/fork/fo4_combat_feel.md#agility-speeds).
//
// FalloutNV.exe (0x8C1940) plays every actor's draw and holster at 1 + (Agility - 5) x 0.1 times its perks (Quick
// Draw). Fallout4.exe 1.11.240 has no value or entry point for that, and every draw and holster clip of its behavior
// graphs plays at speed 1 with nothing bound to it. So the converter keeps the source's sum in the helper plugin's
// TES4EquipSpeedMult (0 is speed 1), and the clip hook (unarmed_moves.cpp) hands each starting clip here for its speed.
//
// The reload speed is the engine's own: (1 + ReloadSpeedMult) x the weapon's, handed to an actor's graphs when the
// value changes (0xCCA5A0) and when the player equips a weapon (0xCAD0A0), but not when anyone else does. A converted
// actor who draws is handed it again.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/GameThreads.h"
#include "f4se/PluginAPI.h"

#include <algorithm>
#include <cstring>

namespace condition {

namespace {

using ReloadSpeedFn = void (*)(Actor *, TESForm *value, float amount, float change);
RelocAddr<ReloadSpeedFn> SetReloadSpeed(0xCCA5A0);
RelocAddr<uintptr_t> GRAPH_VTABLE(0x262EC68);

// The helper plugin's TES4EquipSpeedMult, and Fallout4.exe's own ReloadSpeedMult.
const UInt32 EQUIP_SPEED = 0x849, RELOAD_SPEED = 0x2D3;
// BShkbAnimationGraph: the hkbCharacter it runs and the reference it belongs to; hkbClipGenerator's playback speed.
const size_t GRAPH_CHARACTER = 0x1C8, GRAPH_HOLDER = 0x380, CLIP_SPEED = 0xB0;
const float SLOWEST = 0.1f;

F4SETaskInterface *g_equipTasks = nullptr;
ActorValueInfo *g_equipSpeed = nullptr, *g_reloadSpeed = nullptr;

// Whether clip file `name` is a draw or a holster: [WPN][Un]Equip[Fast].
bool IsEquipClip(const char *name) {
    auto skip = [&name](const char *word) {
        size_t len = std::strlen(word);
        bool found = !_strnicmp(name, word, len);
        if (found) name += len;
        return found;
    };
    skip("WPN"), skip("Un");
    if (!skip("Equip")) return false;
    skip("Fast");
    return !*name || *name == '.';
}

// The actor whose animation graph runs `character`; null for anything else.
Actor *GraphActor(const UInt8 *character) {
    const UInt8 *graph = character - GRAPH_CHARACTER;
    if (*reinterpret_cast<const uintptr_t *>(graph) != GRAPH_VTABLE.GetUIntPtr()) return nullptr;
    auto *holder = *reinterpret_cast<TESObjectREFR *const *>(graph + GRAPH_HOLDER);
    return holder && holder->formType == kFormType_ACHR ? static_cast<Actor *>(holder) : nullptr;
}

// Hands a converted actor's graphs the reload speed of the weapon it holds, on the game's thread.
class ReloadSpeedTask : public ITaskDelegate {
public:
    explicit ReloadSpeedTask(UInt32 actor) : actor_(actor) {}

    void Run() override {
        TESForm *form = LookupFormByID(actor_);
        if (!form || form->formType != kFormType_ACHR) return;
        auto *actor = static_cast<Actor *>(form);
        if (ConvertedActor(actor)) SetReloadSpeed(actor, g_reloadSpeed, actor->actorValueOwner.GetValue(g_reloadSpeed), 0.0f);
    }

private:
    UInt32 actor_;
};

}  // namespace

const char *FileNameIn(const char *path) {
    const char *name = path;
    for (const char *p = path; *p; ++p) {
        if (*p == '\\' || *p == '/') name = p + 1;
    }
    return name;
}

void SetEquipSpeed(UInt8 *clip, const char *path, const UInt8 *character) {
    if (!g_equipSpeed || !path || !IsEquipClip(FileNameIn(path))) return;
    Actor *actor = GraphActor(character);
    if (!actor) return;
    *reinterpret_cast<float *>(clip + CLIP_SPEED) = std::max(SLOWEST, 1.0f + actor->actorValueOwner.GetValue(g_equipSpeed));
    if (actor != *g_player && g_reloadSpeed && g_equipTasks) g_equipTasks->AddTask(new ReloadSpeedTask(actor->formID));
}

void FindEquipSpeed(void *taskInterface) {
    g_equipTasks = static_cast<F4SETaskInterface *>(taskInterface);
    TESForm *reload = LookupFormByID(RELOAD_SPEED);
    g_reloadSpeed = reload && reload->formType == kFormType_AVIF ? static_cast<ActorValueInfo *>(reload) : nullptr;
    g_equipSpeed = static_cast<ActorValueInfo *>(HelperForm(EQUIP_SPEED, kFormType_AVIF));
    if (!g_equipSpeed) _MESSAGE("draw and holster speed: FalloutHelpers.esl has no value for it");
}

}  // namespace condition
