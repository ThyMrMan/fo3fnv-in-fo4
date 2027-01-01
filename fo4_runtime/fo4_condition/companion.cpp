// New Vegas companions' engine rules (docs/reference/fallout_followers.md#companion-rules, issue #52).
//
// Fallout4.exe 1.11.240 against FalloutNV.exe. FO3 has none of these rules, so all apply only to companions from
// New Vegas plugins.
// - Hidden: FNV's detection score (0x8A0D10) is -100 for a teammate while the player sneaks and neither is in combat.
//   FO4's pass over a detector and a target (0xDF21E0) calls its score (0xC98900) at 0xDF2486 only when detection is
//   allowed, on a result already set to "not detected". The call is redirected: for a hidden companion it is left out.
// - Stronger: FNV multiplies a teammate's weapon damage (0x644CE0), DR and DT (0x9B5A30) by 1 + 0.05 x the player's
//   Charisma; damage.cpp applies it.
// - Aggressive: FNV's GetShouldAttackActor (0x8B06D0) reads script variable FollowerSwitchAggressive on the companion:
//   0 stays passive (attacks only enemies fighting the player or companion, FO4's hardcoded teammate rule in 0xC7B260);
//   non-zero attacks enemies hostile to the player. Hooking 0xC7B3EA (IsInCombatWith(target, leader) inside 0xC7B260,
//   passing rsi = companion in r8 via LoadStub) checks the companion's attached Papyrus property FollowerSwitchAggressive
//   (cached 250 ms) and falls back to ShouldAttack(target, player, 0) when aggressive.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/PapyrusValue.h"
#include "f4se/PapyrusVM.h"
#include "f4se_common/BranchTrampoline.h"
#include "f4se_common/SafeWrite.h"

#include <algorithm>
#include <cstring>
#include <mutex>
#include <unordered_map>
#include <windows.h>

namespace condition {

namespace {

using ScoreFn = void (*)(Actor *detector, Actor *target, void *result);
// Papyrus's own Actor.IsInCombat and Actor.IsSneaking (they read only the actor).
using ActorTestFn = bool (*)(VirtualMachine *, UInt32 stack, Actor *);
using InCombatVFn = bool (*)(Actor *target);
using IsDeadVFn = bool (*)(Actor *target, bool notEssential);
using InCombatWithFn = bool (*)(Actor *target, Actor *other);
using ShouldAttackFn = UInt8 (*)(Actor *attacker, Actor *target, SInt8 force);
using CheckStartCombatFn = UInt8 (*)(Actor *actor, Actor *target);

RelocAddr<ScoreFn> DetectionScore(0xC98900);
RelocAddr<ActorTestFn> IsInCombat(0x1107A60), IsSneaking(0x1107B20);
RelocAddr<InCombatWithFn> IsInCombatWith(0xCD0940);
RelocAddr<ShouldAttackFn> ShouldAttack(0xC7B260);
RelocAddr<CheckStartCombatFn> CheckStartCombat(0xD2C4E0);
RelocAddr<uintptr_t> SCORE_CALL(0xDF2486);
RelocAddr<uintptr_t> START_COMBAT_CALL_1(0xD0CAFD);
RelocAddr<uintptr_t> START_COMBAT_CALL_2(0xD2D7A9);
RelocAddr<uintptr_t> TEAMMATE_INCOMBAT_CALL(0xC7B3C2);  // ff 90 f0 07 00 00: call [rax+0x7F0] (target->IsInCombat)
RelocAddr<uintptr_t> TEAMMATE_COMBAT_CALL(0xC7B3EA);
// Stub loads inside 0xC7B260: rbx = leader (plVar10), rsi = companion (param_1).
const UInt8 LEADER_AND_COMPANION_ARGS[] = {0x48, 0x89, 0xDA, 0x49, 0x89, 0xF0};  // mov rdx, rbx; mov r8, rsi
const UInt8 COMPANION_ARG[] = {0x49, 0x89, 0xF0};
const UInt8 CALL_IS_IN_COMBAT[6] = {0xFF, 0x90, 0xF0, 0x07, 0x00, 0x00};
const size_t IS_IN_COMBAT_SLOT = 0x7F0 / sizeof(void *);
const size_t IS_DEAD_SLOT = 0x600 / sizeof(void *);
const size_t ACTOR_STATE_BITS = 0x130;
const UInt32 LIFE_BLEEDOUT_MASK = 0x1E0000, LIFE_BLEEDOUT = 0x60000;

const UInt32 CHARISMA = 0x2C5;  // Fallout4.esm's actor value
const float CHARISMA_SHARE = 0.05f, MIN_SPECIAL = 1.0f, MAX_SPECIAL = 10.0f;
const ULONGLONG CACHE_MS = 250;

// Layout verified against commonlibf4 BSScript::ObjectTypeInfo (1.11.240).
struct ScriptVarInfo {
    BSFixedString name;
    UInt64 type;
    UInt64 unk10;
};

struct AggroCache {
    bool aggressive;
    ULONGLONG at;
};

std::mutex g_aggroLock;
std::unordered_map<UInt32, AggroCache> g_aggroCache;

UInt32 TypeVarCount(const UInt8 *typeInfo) {
    if (!typeInfo) return 0;
    UInt32 bits = *reinterpret_cast<const UInt32 *>(typeInfo + 0x40);
    return (bits & 3) == 3 ? ((bits >> 8) & 0x3FF) : 0;
}

bool ReadFollowerAggressive(Actor *companion) {
    GameVM *gameVM = *g_gameVM;
    VirtualMachine *vm = gameVM ? gameVM->m_virtualMachine : nullptr;
    IObjectHandlePolicy *policy = vm ? vm->GetHandlePolicy() : nullptr;
    if (!vm || !policy) return false;
    UInt64 handle = policy->Create(Actor::kTypeID, companion);
    if (!handle || handle == policy->GetInvalidHandle()) return false;

    struct Visitor : VirtualMachine::IdentifierItem::IScriptVisitor {
        bool aggressive = false;
        bool Visit(VMIdentifier *obj) override {
            if (!obj || !obj->m_typeInfo) return true;
            const auto *info = reinterpret_cast<const UInt8 *>(obj->m_typeInfo);
            UInt32 bits = *reinterpret_cast<const UInt32 *>(info + 0x40);
            if ((bits & 3) != 3) return true;
            UInt32 userFlags = (bits >> 3) & 0x1F;
            UInt32 ownVars = (bits >> 8) & 0x3FF;
            const auto *data = *reinterpret_cast<const UInt8 *const *>(info + 0x50);
            if (!data || !ownVars) return true;
            UInt32 baseIdx = 0;
            for (const auto *p = *reinterpret_cast<const UInt8 *const *>(info + 0x18); p;
                 p = *reinterpret_cast<const UInt8 *const *>(p + 0x18)) {
                baseIdx += TypeVarCount(p);
            }
            const auto *vars = reinterpret_cast<const ScriptVarInfo *>(data + static_cast<size_t>(userFlags) * 8);
            for (UInt32 i = 0; i < ownVars; ++i) {
                const char *name = vars[i].name.c_str();
                if (!name) continue;
                if (_stricmp(name, "::FollowerSwitchAggressive_var") == 0 ||
                    _stricmp(name, "FollowerSwitchAggressive") == 0) {
                    const VMValue &val = obj->properties[baseIdx + i];
                    if (val.type.value == VMValue::kType_Int) aggressive = (val.data.i != 0);
                    else if (val.type.value == VMValue::kType_Float) aggressive = (val.data.f != 0.0f);
                    else if (val.type.value == VMValue::kType_Bool) aggressive = val.data.b;
                    return false;
                }
            }
            return true;
        }
    } visitor;

    // A spin lock in this engine (0x2DD800), not the reader lock F4SE declares:
    // docs/fork/fo4_condition.md#script-lock.
    SimpleLocker lock(reinterpret_cast<SimpleLock *>(&vm->scriptsLock));
    auto *item = vm->m_attachedScripts.Find(&handle);
    if (item) item->ForEachScript(&visitor);
    return visitor.aggressive;
}

bool IsFollowerAggressive(Actor *companion) {
    ULONGLONG now = GetTickCount64();
    {
        std::lock_guard<std::mutex> hold(g_aggroLock);
        auto it = g_aggroCache.find(companion->formID);
        if (it != g_aggroCache.end() && now - it->second.at < CACHE_MS) return it->second.aggressive;
    }
    bool aggro = ReadFollowerAggressive(companion);
    std::lock_guard<std::mutex> hold(g_aggroLock);
    if (g_aggroCache.size() > 64) g_aggroCache.clear();
    g_aggroCache[companion->formID] = {aggro, now};
    return aggro;
}

UInt8 CheckStartCombatAggressive(Actor *actor, Actor *target) {
    UInt8 result = CheckStartCombat(actor, target);
    if (result || !actor || !target) return result;
    Actor *player = *g_player;
    if (!player || target == player || !Teammate(actor) || Teammate(target) || !NewVegas(actor)) return 0;
    if (!IsFollowerAggressive(actor)) return 0;
    if ((*reinterpret_cast<IsDeadVFn **>(target))[IS_DEAD_SLOT](target, false)) return 0;
    UInt32 bits = *reinterpret_cast<const UInt32 *>(reinterpret_cast<const UInt8 *>(target) + ACTOR_STATE_BITS);
    if ((bits & LIFE_BLEEDOUT_MASK) == LIFE_BLEEDOUT) return 0;
    if (IsInCombatWith(actor, target)) return 0;
    return ShouldAttack(actor, target, -1);
}

bool TargetInCombatOrAggressive(Actor *target, Actor *leader, Actor *companion) {
    if (!target) return false;
    if ((*reinterpret_cast<InCombatVFn **>(target))[IS_IN_COMBAT_SLOT](target)) return true;
    Actor *player = *g_player;
    if (!player || leader != player || !companion || target == player) return false;
    if (!Teammate(companion) || Teammate(target) || !NewVegas(companion)) return false;
    return IsFollowerAggressive(companion);
}

bool CompanionAggressiveCheck(Actor *target, Actor *leader, Actor *companion) {
    if (IsInCombatWith(target, leader)) return true;
    Actor *player = *g_player;
    if (!player || leader != player || !companion || !target || target == player) return false;
    if (!Teammate(companion) || Teammate(target) || !NewVegas(companion)) return false;
    if (!IsFollowerAggressive(companion)) return false;
    thread_local bool inCheck = false;
    if (inCheck) return false;
    inCheck = true;
    bool hostile = ShouldAttack(target, player, 0) != 0;
    inCheck = false;
    return hostile;
}

// Whether FNV hides `target` from everyone now.
bool Hidden(Actor *target) {
    Actor *player = *g_player;
    return Teammate(target) && player && IsSneaking(nullptr, 0, player) && !IsInCombat(nullptr, 0, player) &&
           !IsInCombat(nullptr, 0, target) && NewVegas(target);
}

// FO4's detection score of `target` to `detector` into `result`, left at "not detected" for a hidden companion.
void Score(Actor *detector, Actor *target, void *result) {
    if (!Hidden(target)) DetectionScore(detector, target, result);
}

}  // namespace

float CompanionBonus(TESObjectREFR *ref) {
    auto *actor = ref && ref->formType == Actor::kTypeID ? static_cast<Actor *>(ref) : nullptr;
    if (!Teammate(actor) || !*g_player || !NewVegas(actor)) return 1.0f;
    TESForm *form = LookupFormByID(CHARISMA);
    if (!form || form->formType != ActorValueInfo::kTypeID) return 1.0f;
    float charisma = (*g_player)->actorValueOwner.GetValue(static_cast<ActorValueInfo *>(form));
    return 1.0f + CHARISMA_SHARE * std::min(std::max(charisma, MIN_SPECIAL), MAX_SPECIAL);
}

bool HookCompanionHiding() {
    uintptr_t site = SCORE_CALL.GetUIntPtr();
    bool found = CallsTarget(site, DetectionScore.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(Score));
    _MESSAGE("companions hidden while sneaking: %s",
             hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

bool HookCompanionAggressive() {
    uintptr_t start1 = START_COMBAT_CALL_1.GetUIntPtr();
    uintptr_t start2 = START_COMBAT_CALL_2.GetUIntPtr();
    uintptr_t gateSite = TEAMMATE_INCOMBAT_CALL.GetUIntPtr();
    uintptr_t combatSite = TEAMMATE_COMBAT_CALL.GetUIntPtr();
    bool startFound = CallsTarget(start1, CheckStartCombat.GetUIntPtr()) && CallsTarget(start2, CheckStartCombat.GetUIntPtr());
    bool gateFound = std::memcmp(reinterpret_cast<const void *>(gateSite), CALL_IS_IN_COMBAT, sizeof(CALL_IS_IN_COMBAT)) == 0;
    bool combatFound = CallsTarget(combatSite, IsInCombatWith.GetUIntPtr());
    bool allFound = startFound && gateFound && combatFound;
    uintptr_t gateStub = allFound
                             ? LoadStub(LEADER_AND_COMPANION_ARGS, sizeof(LEADER_AND_COMPANION_ARGS),
                                        uintptr_t(TargetInCombatOrAggressive))
                             : 0;
    uintptr_t combatStub = gateStub ? LoadStub(COMPANION_ARG, sizeof(COMPANION_ARG), uintptr_t(CompanionAggressiveCheck)) : 0;
    bool hooked = combatStub && g_branchTrampoline.Write5Call(start1, uintptr_t(CheckStartCombatAggressive)) &&
                  g_branchTrampoline.Write5Call(start2, uintptr_t(CheckStartCombatAggressive)) &&
                  g_branchTrampoline.Write5Call(gateSite, gateStub) &&
                  g_branchTrampoline.Write5Call(combatSite, combatStub);
    if (hooked) SafeWrite8(gateSite + 5, 0x90);  // NOP trailing byte of 6-byte `call [rax+0x7F0]`.
    _MESSAGE("companion aggressive setting: %s",
             hooked ? "hooked" : allFound ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
