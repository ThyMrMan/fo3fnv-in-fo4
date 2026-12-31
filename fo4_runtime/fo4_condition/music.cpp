// A fight plays the battle music of the place around it (docs/fork/fo4_pipeline.md#battle-music).
//
// Fallout4.exe 1.11.240 has one combat music type, its ninth default object, which the combat manager reads (0x828FA0)
// to start (0xED2210, 0xED34E0), stop and clear it. The converter lists each battle type, the only types of priority 8,
// before the place types it plays over. A start puts the battle type of the place playing into that default object, so
// the stop finds the same one. A save made in a fight starts it as it loads (0xED4390), before any place's music is
// there: that start is left to the manager's next look.
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se_common/BranchTrampoline.h"

#include <cfloat>
#include <unordered_map>

namespace condition {

namespace {

// A music type's part the manager holds, and its priority byte there; the combat manager's time the music started.
const size_t PLAYED_PART = 0x20, PRIORITY = 0x0C, STARTED = 0x40;
const UInt8 BATTLE_PRIORITY = 8;
const UInt8 MANAGER_ARG[] = {0x48, 0x8B, 0xCF};  // mov rcx, rdi

// The music manager's lock and the types under way, a heap by priority.
struct MusicStack {
    SimpleLock lock;
    tArray<void *> types;
};

RelocPtr<MusicStack> PLAYING(0x3DD9A00);
RelocPtr<TESForm *> COMBAT_MUSIC(0x30E7940);
RelocAddr<TESForm *(*)()> CombatMusic(0x828FA0);
RelocAddr<uintptr_t> COMBAT_STARTS[] = {0xED240A, 0xED357C};
RelocAddr<uintptr_t> LOADED_START(0xED471F);

TESForm *g_usual = nullptr;
std::unordered_map<void *, TESForm *> g_battles;  // a place type's played part, its battle type

void *PlayedPart(TESForm *music) {
    return reinterpret_cast<UInt8 *>(music) + PLAYED_PART;
}

// The battle type of the place music playing over the others; null without one listed.
TESForm *BattleHere() {
    TESForm *battle = nullptr;
    int best = 256;
    SimpleLocker locked(&PLAYING->lock);
    for (UInt32 i = 0; i < PLAYING->types.count; ++i) {
        void *type = PLAYING->types.entries[i];
        auto found = g_battles.find(type);
        if (found == g_battles.end() || HitField<UInt8>(type, PRIORITY) >= best) continue;
        best = HitField<UInt8>(type, PRIORITY), battle = found->second;
    }
    return battle;
}

TESForm *StartedMusic() {
    if (g_battles.empty()) return CombatMusic();
    TESForm *battle = BattleHere();
    *COMBAT_MUSIC = battle ? battle : g_usual;
    _MESSAGE("a fight starts music %08X%s", (*COMBAT_MUSIC)->formID, battle ? "" : ", the place listing none");
    return *COMBAT_MUSIC;
}

TESForm *LoadedMusic(void *manager) {
    if (g_battles.empty()) return CombatMusic();
    HitField<float>(manager, STARTED) = -FLT_MAX;
    return nullptr;
}

}  // namespace

void ReadBattleMusic() {
    g_usual = CombatMusic();
    if (!g_usual || !*g_dataHandler) return;
    tArray<BGSListForm *> &lists = (*g_dataHandler)->arrFLST;
    for (UInt32 i = 0; i < lists.count; ++i) {
        TESForm *battle = nullptr;
        tArray<TESForm *> &forms = lists.entries[i]->forms;
        for (UInt32 n = 0; n < forms.count; ++n) {
            TESForm *form = forms.entries[n];
            if (!form || form->formType != kFormType_MUSC) break;
            if (HitField<UInt8>(PlayedPart(form), PRIORITY) == BATTLE_PRIORITY) battle = form;
            else if (!battle || !ConvertedPlugin(lists.entries[i])) break;
            else g_battles[PlayedPart(form)] = battle;
        }
    }
    _MESSAGE("battle music listed for %zu place music types", g_battles.size());
}

bool HookBattleMusic() {
    uintptr_t getter = CombatMusic.GetUIntPtr(), loaded = LOADED_START.GetUIntPtr();
    bool found = CallsTarget(loaded, getter);
    for (auto &site : COMBAT_STARTS) found = found && CallsTarget(site.GetUIntPtr(), getter);
    uintptr_t stub = found ? LoadStub(MANAGER_ARG, sizeof(MANAGER_ARG), uintptr_t(LoadedMusic)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(loaded, stub);
    for (auto &site : COMBAT_STARTS)
        hooked = hooked && g_branchTrampoline.Write5Call(site.GetUIntPtr(), uintptr_t(StartedMusic));
    _MESSAGE("battle music by place %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
