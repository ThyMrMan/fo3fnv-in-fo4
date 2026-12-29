// F3NV: FO3/FNV deep-water holstering and NPC drowning on Fallout 4 (issue #36).
//
// Fallout4.exe 1.11.240. Inside Actor::UpdateSwimming (0xC648A0):
// 1. Entering deep-water swimming calls SetSwimming(actor, 1) (0xCA5F90 at 0xC6591E). FO3/FNV holsters drawn weapons
//    when entering deep water; calling DrawWeaponMagicHands(false) (vtable +0x648) restores that for the player and
//    converted actors.
// 2. Submerged breath ticks call GetBreath(aiProcess) (0xD00E20 at 0xC65362, Actor* in r15). When breath - dt < 0,
//    FO4 branches past drowning damage for any actor other than *g_player (0xC65379). Redirecting 0xC65362 with a
//    stub passing r15 applies FO4's own drowning rate (0x6CE860((int)baseHealth) * dt -> 0xC63400) to submerged
//    converted NPCs at 0 breath.
//
// WaterImmersion is JIP LN's GetWaterImmersionPerc: FNV's 0x885560, the height of the water over the actor's feet by
// the actor's height. 0x518BA0 gives the water surface an actor is under (far below everything without one), and
// vtable +0x340 an actor's height.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";

using SetSwimmingFn = UInt8 (*)(Actor *, bool);
using GetBreathFn = float (*)(void *);
using AVSingletonFn = void *(*)();
using DrownRateFn = float (*)(SInt32);
using DamageHealthFn = void (*)(Actor *, float, UInt8);
using IsDeadFn = bool (*)(Actor *, bool);
using DrawWeaponFn = void (*)(Actor *, bool);
using WaterHeightFn = float (*)(TESObjectREFR *);
using ActorHeightFn = float (*)(const Actor *);

RelocAddr<SetSwimmingFn> SetSwimming(0xCA5F90);
RelocAddr<GetBreathFn> GetBreath(0xD00E20);
RelocAddr<AVSingletonFn> GetAVSingleton(0x263440);
RelocAddr<DrownRateFn> DrownRate(0x6CE860);
RelocAddr<DamageHealthFn> DamageHealth(0xC63400);
RelocAddr<WaterHeightFn> WaterHeight(0x518BA0);
RelocPtr<float> g_frameDelta(0x339F430);
RelocAddr<uintptr_t> SWIM_START_CALLS[] = {0xC656F2, 0xC6591E};
RelocAddr<uintptr_t> BREATH_TICK_CALL(0xC65362);

// Stub load at 0xC65362: `mov rdx, r15` passes Actor* alongside aiProcess (rcx).
const UInt8 BREATH_ACTOR[] = {0x4C, 0x89, 0xFA};
const size_t ACTOR_STATE2 = 0x134, IS_DEAD_SLOT = 0x600 / sizeof(void *), DRAW_WEAPON_SLOT = 0x648 / sizeof(void *),
             AV_HEALTH_AT = 0xD8, HEIGHT_SLOT = 0x340 / sizeof(void *);

bool IsDead(Actor *actor) {
    return (*reinterpret_cast<IsDeadFn **>(actor))[IS_DEAD_SLOT](actor, false);
}

UInt8 OnSwimStart(Actor *actor, bool swimming) {
    UInt8 changed = SetSwimming(actor, swimming);
    if (!swimming || !actor) return changed;
    bool ours = actor == *g_player ? HasConvertedPlugin() : ConvertedActor(actor) != nullptr;
    if (!ours) return changed;
    UInt32 weaponState = WeaponState(actor);
    if (weaponState == 2 || weaponState == 3) {
        DrawWeapon(actor, false);
    }
    return changed;
}

float OnBreathTick(void *aiProcess, Actor *actor) {
    float breath = GetBreath(aiProcess);
    float dt = *g_frameDelta;
    if (actor && actor != *g_player && dt > 0.0f && breath - dt < 0.0f && !IsDead(actor) && ConvertedActor(actor)) {
        void *avs = GetAVSingleton();
        auto *healthAV = avs ? *reinterpret_cast<ActorValueInfo **>(static_cast<UInt8 *>(avs) + AV_HEALTH_AT) : nullptr;
        float baseHp = healthAV ? actor->actorValueOwner.GetBase(healthAV) : 0.0f;
        if (baseHp > 0.0f) {
            DamageHealth(actor, DrownRate(static_cast<SInt32>(baseHp)) * dt, 0);
        }
    }
    return breath;
}

float WaterImmersion(StaticFunctionTag *, TESObjectREFR *ref) {
    if (!ref || ref->formType != kFormType_ACHR || !ref->parentCell || !ref->unkF0) return 0.0f;
    float depth = WaterHeight(ref) - ref->pos.z;
    float height = depth > 0.0f ? (*reinterpret_cast<ActorHeightFn **>(ref))[HEIGHT_SLOT](static_cast<Actor *>(ref)) : 0.0f;
    if (height <= 0.0f) return 0.0f;
    return depth < height ? depth / height : 1.0f;
}

}  // namespace

void RegisterWater(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, float, TESObjectREFR *>(
        "WaterImmersion", EXTENDER_SCRIPT, WaterImmersion, vm));
}

void DrawWeapon(Actor *actor, bool drawn) {
    (*reinterpret_cast<DrawWeaponFn **>(actor))[DRAW_WEAPON_SLOT](actor, drawn);
}

UInt32 WeaponState(const Actor *actor) {
    return (*reinterpret_cast<const UInt32 *>(reinterpret_cast<const UInt8 *>(actor) + ACTOR_STATE2) >> 1) & 7;
}

bool HookWater() {
    bool swimHooked = true;
    for (auto &call : SWIM_START_CALLS) {
        uintptr_t site = call.GetUIntPtr();
        bool ok = CallsTarget(site, SetSwimming.GetUIntPtr()) &&
                  g_branchTrampoline.Write5Call(site, uintptr_t(OnSwimStart));
        swimHooked = swimHooked && ok;
    }
    uintptr_t breathSite = BREATH_TICK_CALL.GetUIntPtr();
    bool breathFound = CallsTarget(breathSite, GetBreath.GetUIntPtr());
    uintptr_t stub = breathFound ? LoadStub(BREATH_ACTOR, sizeof(BREATH_ACTOR), uintptr_t(OnBreathTick)) : 0;
    bool breathHooked = stub && g_branchTrampoline.Write5Call(breathSite, stub);
    _MESSAGE("deep-water holster %s, NPC drowning %s", swimHooked ? "hooked" : "not hooked",
             breathHooked ? "hooked" : "not hooked");
    return swimHooked && breathHooked;
}

}  // namespace condition
