// FO3/FNV's XP for a kill a companion shares (docs/reference/fallout_leveling.md#companion-kills).
//
// Fallout4.exe 1.11.240. Each victim keeps the damage the player did it (its process +0xA0, added at 0xCF2F00, called
// at 0xC6353A); its death (0xCA00C0) pays XP once that is fXPDeathRewardHealthThreshold of its Health, whoever kills
// it. Two things differ from the source games, for converted victims:
// - FNV adds a teammate's damage too (FalloutNV.exe 0x9134C0); FO3 (0x880230) and FO4 the player's only. The call is
//   redirected: a teammate's damage to a New Vegas victim is added as the player's.
// - The reward by the victim's level is our skill gates perk's Mod Kill Experience, which FO4 runs only when the player
//   lands the last blow (0xCA1052). The call before that test (0xCA1049, the difficulty's factor) is redirected: for
//   any other killer it runs the entry itself.
// Both go through a stub that adds the victim (rsi), and the second the killer (rbp-0x10), to the arguments.
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <cstring>

namespace condition {

namespace {

using AddDamageFn = void (*)(void *, Actor *, float);
using DifficultyXPFn = float (*)(UInt32, UInt32, float);
using EntryFn = bool (*)(UInt32 entry, TESObjectREFR *owner, void *victim, float *value);
using InstanceFn = void *(*)(void *out, TESObjectREFR *ref, void *instance);
RelocAddr<AddDamageFn> AddPlayerDamage(0xCF2F00);
RelocAddr<DifficultyXPFn> DifficultyXP(0x6CED10);
RelocAddr<EntryFn> HandleEntry(0x618860);
RelocAddr<InstanceFn> MakeInstance(0x436B50);
RelocAddr<uintptr_t> DAMAGE_CALL(0xC6353A), REWARD_CALL(0xCA1049);
// `mov r9, rsi`; `mov r9, rsi` and `mov rcx, [rbp-0x10]` (over the difficulty call's constant 0).
const UInt8 DAMAGE_LOAD[] = {0x49, 0x89, 0xF1};
const UInt8 REWARD_LOAD[] = {0x49, 0x89, 0xF1, 0x48, 0x8B, 0x4D, 0xF0};
const UInt32 MOD_KILL_XP = 0x52;
// The actor flags SetPlayerTeammate sets, and the teammate one.
const size_t TEAMMATE_FLAGS = 0x2D0;
const UInt32 TEAMMATE = 1u << 26;
const char *NEW_VEGAS = "FalloutNV.esm";

// A reference as the entry points take one: it and its own instance data, held while this lives.
struct RefInstance {
    TESObjectREFR *ref = nullptr;
    TBO_InstanceData *instance = nullptr;

    explicit RefInstance(TESObjectREFR *of) { MakeInstance(this, of, nullptr); }
    RefInstance(const RefInstance &) = delete;
    ~RefInstance() {
        if (instance && !InterlockedDecrement(&instance->refCount)) delete instance;
    }
};
static_assert(sizeof(RefInstance) == 0x10, "the engine fills 16 bytes");

// Whether `plugin` is FalloutNV.esm or has it as a master.
bool NewVegas(ModInfo *plugin) {
    if (!plugin) return false;
    if (!_stricmp(plugin->name, NEW_VEGAS)) return true;
    for (UInt32 i = 0; plugin->refModInfo && i < plugin->numRefMods; ++i)
        if (plugin->refModInfo[i] && !_stricmp(plugin->refModInfo[i]->name, NEW_VEGAS)) return true;
    return false;
}

// `attacker`'s damage to `victim` (its `process`), added to the player's when FNV would.
void AddDamage(void *process, Actor *attacker, float damage, Actor *victim) {
    bool teammate = attacker && (HitField<UInt32>(attacker, TEAMMATE_FLAGS) & TEAMMATE);
    AddPlayerDamage(process, teammate && NewVegas(ConvertedActor(victim)) ? *g_player : attacker, damage);
}

// The XP `raw` at `difficulty` for `victim`, with the player's Mod Kill Experience for a converted one that `killer`,
// not the player, killed.
float KillXP(Actor *killer, UInt32 difficulty, float raw, Actor *victim) {
    float xp = DifficultyXP(0, difficulty, raw);
    if (killer == *g_player || !ConvertedActor(victim)) return xp;
    RefInstance killed(victim);
    HandleEntry(MOD_KILL_XP, *g_player, &killed, &xp);
    return xp;
}

// Redirect the call at `site` through a stub of `load` to `hook`.
template <size_t N>
bool Redirect(uintptr_t site, const UInt8 (&load)[N], uintptr_t hook) {
    uintptr_t stub = LoadStub(load, N, hook);
    return stub && g_branchTrampoline.Write5Call(site, stub);
}

}  // namespace

bool HookKillXP() {
    uintptr_t damage = DAMAGE_CALL.GetUIntPtr(), reward = REWARD_CALL.GetUIntPtr();
    bool found = CallsTarget(damage, AddPlayerDamage.GetUIntPtr()) && CallsTarget(reward, DifficultyXP.GetUIntPtr());
    bool hooked = found && Redirect(damage, DAMAGE_LOAD, uintptr_t(AddDamage)) &&
                  Redirect(reward, REWARD_LOAD, uintptr_t(KillXP));
    _MESSAGE("companions' kill XP: %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");
    return hooked;
}

}  // namespace condition
