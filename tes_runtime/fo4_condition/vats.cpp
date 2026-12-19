// FO3/FNV's V.A.T.S. cap, cloak term, and targetable destructible objects on Fallout 4
// (docs/reference/fallout_vats.md#vats-ours; row D16 of docs/fork/fo4_found_differences.md; issue #96).
//
// Hit chance: FNV's GetHitChance (0x646F70, combatformulas.cpp:2093-2107) multiplies a cloaked target's chance by
// fVATSStealthMult unless the player's perk entry 0x45 (Enhanced Sensors) is set, then caps it at fVATSMaxChance;
// its perk entry 8 comes after the cap (vatsmenu.cpp:5574). FO4's hit chance (0x6CC7D0) has neither. Its gun path
// applies Mod VATS Hit Chance (0x7B, our entry 8) at 0x6CCAC8 with the target in rbp; its melee path applies no
// chance perk. Its one caller (0xB18B9C) adds the part's perk bonus and clamps to 1. The 0x7B call goes through a stub
// passing rbp, so the cloak and cap come before that perk; the caller's call gives a melee chance the same. A cloak
// is the target's Invisibility (FO4 builds Chameleon and Invisibility on it alike); Enhanced Sensors raises our
// VatsSeesCloaked on the player. Off until F3NV_Combat.SetVatsRules; it lasts this session only.
//
// Targetable objects (#96): Fallout 4 keeps DEST.Flags bit 0 (VATS Targetable), per-ref XOR override bit 26
// (0x312F10), IsVATSTargetable (0x509D90), and VATSMenu's whole non-Actor pipeline (0xB16380, 0xB22ED0, 0xB1C120,
// 0xB1C620, 0x6CC7D0), but 0xB154F0 / 0xB15DC0 / 0xB164B0 only sweep ProcessLists actors and Projectile::Manager.
// Hooking the mine sweep calls (0xB15615, 0xB15E72, 0xB16732) sweeps loaded cells (TES::Singleton 0x32DD158) for
// living, non-Actor destructible refs passing IsVATSTargetable and IsValidVATSTarget; F3NV_Combat.SetVATSTarget
// exposes 0x312F10 to converted trap scripts.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/GameTypes.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <atomic>

namespace condition {

namespace {

const char *COMBAT_SCRIPT = "F3NV_Combat";

using ChanceFn = float (*)(TESObjectREFR *, void *, void *, float);
using PerkFn = void (*)(UInt32, TESObjectREFR *, float *);
using IsTargetableFn = bool (*)(TESObjectREFR *);
using GetHandleFn = UInt32 *(*)(TESObjectREFR *, UInt32 *);
using ValidTargetFn = bool (*)(const UInt32 *, bool);
using AddTargetFn = void (*)(void *, TESObjectREFR *);
using SetOverrideFn = void (*)(TESObjectREFR *, bool);
using GetDestructFn = UInt8 *(*)(TESForm *);
using HasMineFn = bool (*)(void *, UInt8 ***);
using AddMineFn = UInt64 (*)(void *, void *);

RelocAddr<ChanceFn> HitChance(0x6CC7D0);
RelocAddr<PerkFn> ApplyPerk(0x618860);
RelocAddr<uintptr_t> CHANCE_CALL(0xB18B9C);
RelocAddr<uintptr_t> PERK_CALL(0x6CCAC8);

RelocPtr<UInt8 *> g_tes(0x32DD158);
RelocPtr<float> fVATSMaxEngageDistance(0x2F22630);
RelocAddr<IsTargetableFn> IsVatsTargetable(0x509D90);
RelocAddr<GetHandleFn> GetRefHandle(0x5194C0);
RelocAddr<ValidTargetFn> IsValidVatsTarget(0xB16380);
RelocAddr<AddTargetFn> AddVatsTarget(0xB22ED0);
RelocAddr<SetOverrideFn> SetVatsOverride(0x312F10);
RelocAddr<GetDestructFn> GetDestructible(0x2FE110);
RelocAddr<HasMineFn> HasMineTarget(0xB21650);
RelocAddr<AddMineFn> AddMineTargets(0xB21250);
RelocAddr<uintptr_t> HAS_MINE_HOLD_CALL(0xB15615);
RelocAddr<uintptr_t> HAS_MINE_TAP_CALL(0xB15E72);
RelocAddr<uintptr_t> ADD_MINE_CALL(0xB16732);

// Ref flag bits: 26 = VATS Target Override (0x312F10), 24 = Destructible (0x509D90), 23 = Destroyed, 11 = Disabled, 5 = Deleted.
const UInt32 FLAG_VATS_OVERRIDE = 0x04000000;
const UInt32 FLAG_DESTRUCTIBLE = 0x01000000;
const UInt32 FLAG_SKIP = 0x00800820;

struct AddMineCtx {
    UInt8 *requireVisible;
    void *addCtx;
};

// The perk stub's load: `mov r9, rbp`, the hit chance's target as PerkChance's fourth argument.
const UInt8 TARGET_LOAD[] = {0x49, 0x89, 0xE9};

// SetVatsRules' cap (below 0 while FO4's rule applies), cloak multiplier and actor values.
std::atomic<float> g_cap{-1.0f}, g_stealth{1.0f};
std::atomic<ActorValueInfo *> g_cloak{nullptr}, g_sees{nullptr};
// Whether this thread's hit chance call passed PerkChance (its gun path), which applied the rule already.
thread_local bool g_ruled = false;

float Value(TESObjectREFR *ref, ActorValueInfo *av) {
    return ref && av ? ref->actorValueOwner.GetValue(av) : 0.0f;
}

// `chance` against `target` by FNV's rule: times the cloak multiplier while the target is cloaked and the player
// does not see cloaks, then capped; as is until SetVatsRules.
float Ruled(float chance, TESObjectREFR *target) {
    float cap = g_cap.load();
    if (cap < 0.0f) return chance;
    bool cloaked = target && target->formType == kFormType_ACHR && Value(target, g_cloak.load()) > 0.0f;
    if (cloaked && Value(*g_player, g_sees.load()) <= 0.0f) chance *= g_stealth.load();
    return chance < cap ? chance : cap;
}

// The gun path's Mod VATS Hit Chance: FNV's rule on `chance` first.
void PerkChance(UInt32 entry, TESObjectREFR *player, float *chance, TESObjectREFR *target) {
    *chance = Ruled(*chance, target);
    g_ruled = true;
    ApplyPerk(entry, player, chance);
}

// FO4's hit chance of a V.A.T.S. part; FNV's rule on a chance its gun path did not rule (melee).
float Chance(TESObjectREFR *target, void *instance, void *part, float visible) {
    g_ruled = false;
    float chance = HitChance(target, instance, part, visible);
    return g_ruled ? chance : Ruled(chance, target);
}

void SetVatsRules(StaticFunctionTag *, float maxChance, float stealthMult, ActorValueInfo *cloak, ActorValueInfo *sees) {
    g_stealth.store(stealthMult);
    g_cloak.store(cloak);
    g_sees.store(sees);
    g_cap.store(maxChance < 0.0f ? 0.0f : maxChance);
    _MESSAGE("V.A.T.S. rule: FO3/FNV's, cap %.2f, cloak x %.2f", maxChance, stealthMult);
}

// Visit every loaded, attached cell's references passing the fast destructible prefilter; stop when `fn` returns true.
template <class Fn>
void VisitVatsObjects(Fn &&fn) {
    UInt8 *tes = *g_tes;
    auto *player = *g_player;
    if (!tes || !player) return;
    float maxDist = *fVATSMaxEngageDistance;
    float maxSq = maxDist * maxDist;
    auto scanCell = [&](TESObjectCELL *cell) -> bool {
        if (!cell) return false;
        if (*reinterpret_cast<UInt8 *>(reinterpret_cast<UInt8 *>(cell) + 0x44) != 8) return false;
        auto *lock = reinterpret_cast<SimpleLock *>(reinterpret_cast<UInt8 *>(cell) + 0xC0);
        SimpleLocker guard(lock);
        for (UInt32 i = 0; i < cell->objectList.count; ++i) {
            TESObjectREFR *ref = nullptr;
            if (!cell->objectList.GetNthItem(i, ref) || !ref) continue;
            if (ref->flags & FLAG_SKIP) continue;
            bool destructible = (ref->flags & FLAG_DESTRUCTIBLE) != 0;
            if (!destructible && !(ref->flags & FLAG_VATS_OVERRIDE)) continue;
            if (ref->formType == kFormType_ACHR) continue;
            float dx = ref->pos.x - player->pos.x;
            float dy = ref->pos.y - player->pos.y;
            float dz = ref->pos.z - player->pos.z;
            if (dx * dx + dy * dy + dz * dz > maxSq) continue;
            if (destructible && !IsVatsTargetable(ref)) continue;
            if (fn(ref)) return true;
        }
        return false;
    };
    auto *interior = *reinterpret_cast<TESObjectCELL **>(tes + 0x58);
    if (interior) {
        scanCell(interior);
        return;
    }
    UInt8 *grid = *reinterpret_cast<UInt8 **>(tes + 0x18);
    if (!grid) return;
    UInt32 dim = *reinterpret_cast<UInt32 *>(grid + 0x10);
    auto **cells = *reinterpret_cast<TESObjectCELL ***>(grid + 0x18);
    if (!cells || !dim || dim > 32) return;
    for (UInt32 i = 0; i < dim * dim; ++i) {
        if (scanCell(cells[i])) return;
    }
}

bool HasMineOrObjectTarget(void *list, UInt8 ***ctx) {
    bool keepGoing = HasMineTarget(list, ctx);
    if (!ctx || !*ctx || !**ctx || ***ctx) return keepGoing;
    VisitVatsObjects([&](TESObjectREFR *ref) -> bool {
        UInt32 handle = 0;
        GetRefHandle(ref, &handle);
        if (!IsValidVatsTarget(&handle, true)) return false;
        ***ctx = 1;
        return true;
    });
    return ***ctx == 0;
}

UInt64 AddMineAndObjectTargets(void *list, void *rawCtx) {
    UInt64 ret = AddMineTargets(list, rawCtx);
    auto **outer = static_cast<AddMineCtx **>(rawCtx);
    if (!outer || !*outer || !(*outer)->requireVisible || !(*outer)->addCtx) return ret;
    bool requireVisible = *(*outer)->requireVisible != 0;
    void *addCtx = (*outer)->addCtx;
    VisitVatsObjects([&](TESObjectREFR *ref) -> bool {
        UInt32 handle = 0;
        GetRefHandle(ref, &handle);
        if (IsValidVatsTarget(&handle, requireVisible)) AddVatsTarget(addCtx, ref);
        return false;
    });
    return ret;
}

void SetVATSTarget(StaticFunctionTag *, TESObjectREFR *ref, bool on) {
    if (!ref) return;
    UInt8 *dest = ref->baseForm ? GetDestructible(ref->baseForm) : nullptr;
    UInt8 *data = dest ? *reinterpret_cast<UInt8 **>(dest + 8) : nullptr;
    bool baseOn = (ref->flags & FLAG_DESTRUCTIBLE) && data && (data[5] & 1) != 0;
    SetVatsOverride(ref, baseOn != on);
}

}  // namespace

bool HookVats() {
    bool found = CallsTarget(CHANCE_CALL.GetUIntPtr(), HitChance.GetUIntPtr()) &&
                 CallsTarget(PERK_CALL.GetUIntPtr(), ApplyPerk.GetUIntPtr());
    uintptr_t stub = found ? LoadStub(TARGET_LOAD, sizeof(TARGET_LOAD), uintptr_t(PerkChance)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(PERK_CALL.GetUIntPtr(), stub) &&
                  g_branchTrampoline.Write5Call(CHANCE_CALL.GetUIntPtr(), uintptr_t(Chance));
    _MESSAGE("V.A.T.S. rule %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");

    bool objFound = CallsTarget(HAS_MINE_HOLD_CALL.GetUIntPtr(), HasMineTarget.GetUIntPtr()) &&
                    CallsTarget(HAS_MINE_TAP_CALL.GetUIntPtr(), HasMineTarget.GetUIntPtr()) &&
                    CallsTarget(ADD_MINE_CALL.GetUIntPtr(), AddMineTargets.GetUIntPtr());
    bool objHooked = objFound &&
                     g_branchTrampoline.Write5Call(HAS_MINE_HOLD_CALL.GetUIntPtr(), uintptr_t(HasMineOrObjectTarget)) &&
                     g_branchTrampoline.Write5Call(HAS_MINE_TAP_CALL.GetUIntPtr(), uintptr_t(HasMineOrObjectTarget)) &&
                     g_branchTrampoline.Write5Call(ADD_MINE_CALL.GetUIntPtr(), uintptr_t(AddMineAndObjectTargets));
    _MESSAGE("V.A.T.S. targetable objects %s",
             objHooked ? "hooked" : objFound ? "not hooked" : "not hooked (calls not found)");
    return hooked && objHooked;
}

void RegisterVats(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction4<StaticFunctionTag, void, float, float, ActorValueInfo *, ActorValueInfo *>(
        "SetVatsRules", COMBAT_SCRIPT, SetVatsRules, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, TESObjectREFR *, bool>(
        "SetVATSTarget", COMBAT_SCRIPT, SetVATSTarget, vm));
}

}  // namespace condition
