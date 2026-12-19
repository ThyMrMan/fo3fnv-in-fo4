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
using InCombatWithFn = bool (*)(Actor *target, Actor *other);
using ShouldAttackFn = UInt8 (*)(Actor *attacker, Actor *target, SInt8 force);

RelocAddr<ScoreFn> DetectionScore(0xC98900);
RelocAddr<ActorTestFn> IsInCombat(0x1107A60), IsSneaking(0x1107B20);
RelocAddr<InCombatWithFn> IsInCombatWith(0xCD0940);
RelocAddr<ShouldAttackFn> ShouldAttack(0xC7B260);
RelocAddr<uintptr_t> SCORE_CALL(0xDF2486);
RelocAddr<uintptr_t> TEAMMATE_COMBAT_CALL(0xC7B3EA);
// Stub load: `mov r8, rsi` (param_1 = companion saved in rsi at 0xC7B286).
const UInt8 COMPANION_ARG[] = {0x49, 0x89, 0xF0};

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
    IObjectHandlePolicy *policy = gameVM ? gameVM->m_objectHandlePolicy : nullptr;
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
                    else if (val.type.value == VMValue::kType_Bool) aggressive = val.data.b;
                    return false;
                }
            }
            return true;
        }
    } visitor;

    BSReadLocker lock(&vm->scriptsLock);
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
    uintptr_t site = TEAMMATE_COMBAT_CALL.GetUIntPtr();
    bool found = CallsTarget(site, IsInCombatWith.GetUIntPtr());
    uintptr_t stub = found ? LoadStub(COMPANION_ARG, sizeof(COMPANION_ARG), uintptr_t(CompanionAggressiveCheck)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(site, stub);
    _MESSAGE("companion aggressive setting: %s",
             hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
