// FO3/FNV's XP for disarming a mine (docs/reference/fallout_explosives.md#disarm-xp).
//
// FNV (0x9C43E0) and FO3 (0x852DB0) pay iMineDisarmExperience and count the mine when the player disarms one that
// would have gone off for them: its countdown runs, or its trigger test passes. Their own mine, and one of a faction
// that likes them, pays nothing. Fallout4.exe 1.11.240 has the same setting without a reader, and its disarm
// (0xE471F0: the mine, who disarms, whether silently) counts every mine. Its one call (0xE3241D) is redirected: for a
// converted mine the player's disarm pays by the source's rule, and one that does not pay is not counted either (the
// disarm uses the actor for the count alone). The test comes first, since the disarm clears the mine's owner.
//
// Also New Vegas's detonator (docs/fork/fo4_thrown_weapons.md#timers, issue #965). C-4 is built as a mine whose trigger
// distance is never met; DetonatePlaced sets the countdown of those an actor placed to 0, which the projectile's next
// update (0xE50A40) turns into the explosion. And FO3's DisableAllMines (docs/reference/fallout_explosives.md#disarm-all):
// DisarmMines.
#include "condition.h"

#include "f4se/GameHandle.h"
#include "f4se/GameReferences.h"
#include "f4se/GameSettings.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <cfloat>
#include <vector>

namespace condition {

namespace {

using DisarmFn = bool (*)(TESObjectREFR *mine, TESObjectREFR *by, bool silent);
using TriggerFn = bool (*)(TESObjectREFR *mine, TESObjectREFR *victim, TESObjectREFR *shooter, TESForm *owner);
using OwnerFn = TESForm *(*)(TESObjectREFR *);
using RewardFn = void (*)(PlayerCharacter *, float xp, bool direct, TESObjectREFR *target, TESObjectREFR *weapon);
RelocAddr<DisarmFn> Disarm(0xE471F0);
RelocAddr<TriggerFn> Triggers(0xE48440);
RelocAddr<OwnerFn> OwnerOf(0x561E80);
RelocAddr<RewardFn> RewardXP(0xCA71B0);
RelocAddr<uintptr_t> DISARM_CALL(0xE3241D);
// A projectile's shooter (a handle) and its countdown in seconds, FLT_MAX until something triggers it.
const size_t SHOOTER_AT = 0x1A8, COUNTDOWN_AT = 0x230;
const char *XP_SETTING = "iMineDisarmExperience";
const char *EXTENDER_SCRIPT = "F3NV_Extender";
// A projectile base's trigger distance, and the one the build gives a charge a detonator sets off
// (projectile_copies.REMOTE_NEAR).
const size_t NEAR_AT = 0xE0;
const float REMOTE_NEAR = 0.01f;

// Who laid `mine`, or null.
NiPointer<TESObjectREFR> ShooterOf(TESObjectREFR *mine) {
    UInt32 handle = *reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(mine) + SHOOTER_AT);
    NiPointer<TESObjectREFR> shooter;
    LookupREFRByHandle(handle, shooter);
    return shooter;
}

// Whether `mine` is a converted charge that waits for its detonator.
bool IsRemote(TESObjectREFR *mine) {
    if (!mine->baseForm || mine->baseForm->formType != kFormType_PROJ || !ConvertedPlugin(mine->baseForm)) return false;
    return *reinterpret_cast<float *>(reinterpret_cast<UInt8 *>(mine->baseForm) + NEAR_AT) == REMOTE_NEAR;
}

void DetonatePlaced(StaticFunctionTag *, Actor *by) {
    if (!by) return;
    EachProjectile([&](TESObjectREFR *mine) {
        if (!IsRemote(mine) || ShooterOf(mine).get() != by) return;
        *reinterpret_cast<float *>(reinterpret_cast<UInt8 *>(mine) + COUNTDOWN_AT) = 0.0f;
    });
}

// Whether `mine` would have gone off for the player: its countdown runs, or the trigger test the engine makes
// (0xE51300) passes, the shooter its owner when an actor laid it, else the reference's owner.
bool Live(TESObjectREFR *mine) {
    if (*reinterpret_cast<float *>(reinterpret_cast<UInt8 *>(mine) + COUNTDOWN_AT) != FLT_MAX) return true;
    NiPointer<TESObjectREFR> shooter = ShooterOf(mine);
    TESObjectREFR *actor = shooter && shooter->formType == kFormType_ACHR ? shooter.get() : nullptr;
    return Triggers(mine, *g_player, actor, actor ? nullptr : OwnerOf(mine));
}

// The disarm, with the source's count and XP for a converted mine the player disarms.
bool DisarmMine(TESObjectREFR *mine, TESObjectREFR *by, bool silent) {
    if (by != *g_player || !ConvertedPlugin(mine->baseForm)) return Disarm(mine, by, silent);
    bool pays = !silent && Live(mine);
    bool done = Disarm(mine, pays ? by : nullptr, silent);
    Setting *xp = done && pays ? GetGameSetting(XP_SETTING) : nullptr;
    if (xp && xp->data.s32 > 0) RewardXP(*g_player, float(xp->data.s32), false, nullptr, nullptr);
    return done;
}

// Disarm every mine laid, without a sound, XP or a count; the engine's disarm refuses anything else.
void DisarmMines(StaticFunctionTag *) {
    std::vector<NiPointer<TESObjectREFR>> laid;
    EachProjectile([&](TESObjectREFR *mine) { laid.emplace_back(mine); });
    for (auto &mine : laid) {
        if (mine->baseForm && mine->baseForm->formType == kFormType_PROJ) Disarm(mine.get(), nullptr, true);
    }
}

}  // namespace

bool HookMineXP() {
    uintptr_t site = DISARM_CALL.GetUIntPtr();
    bool found = CallsTarget(site, Disarm.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(DisarmMine));
    _MESSAGE("mine disarm XP: %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

void RegisterMines(VirtualMachine *vm) {
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, void, Actor *>("DetonatePlaced", EXTENDER_SCRIPT, DetonatePlaced, vm));
    vm->RegisterFunction(new NativeFunction0<StaticFunctionTag, void>("DisarmMines", EXTENDER_SCRIPT, DisarmMines, vm));
}

}  // namespace condition
