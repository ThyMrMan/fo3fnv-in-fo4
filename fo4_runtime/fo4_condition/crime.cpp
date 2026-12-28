// FO3/FNV player-crime rules on Fallout 4 (docs/fork/fo4_pipeline.md#player-crimes, issue #7).
//
// Fallout4.exe 1.11.240:
// 1. Only the player assaults: an assault (0xC6DAB0: victim, attacker) is a crime whoever the attacker is in FO4,
//    alarming the victim's crime faction regardless of Assistance. FO3/FNV's attack alarm runs for the player only
//    (FalloutNV.exe 0x8C0460). Redirecting the hostility check at 0xC6DB4F (0xC7B260) treats non-player attackers on
//    converted crime factions as already hostile (no crime).
// 2. Witnessed minor crimes (Steal=0, Pickpocket=1, Trespass=2): FO4's Story Manager ADCR (OnStoryCrimeGold ->
//    F3NV_FalloutCrimeEvent -> F3NV_FalloutStandings.NoteCrime) normally skips first-theft warnings (StealAlarm
//    0xC6C7C0 calls StealWarn 0xC80B60 at 0xC6D2F4 and returns before ReportCrime) and otherwise waits 30 s in
//    Crime::Update (0xDE53C0, DAT_142f0e670) before sending ADCR. Hooking 0xC6D2F4 and ReportCrime's player branch
//    (0xC8F389 / 0xC8F394) dispatches ADCR immediately with gold=0 (no bounty or Skyrim HUD banner) and marks
//    crime+0x68=1 so Crime::Update does not double-send at 30 s.
// 3. Minor Crime weapons (FNV_MinorCrime keyword, WEAP DNAM Flags2 0x10): FO4's Actor::HandleAssault (0xC6DAB0),
//    ReportCrime (0xC8F110), and ProcessLists::UpdateCrimes (0xDB1860 -> 0xDB1B4C) unconditionally add bounty and call
//    TESFaction::SetPlayerEnemy(faction, 1) (0x6474C0) and AlertFaction (0x647F40) before F3NV_FalloutStandings runs.
//    Skipping those calls and clearing crime->faction (+0x60) / crime->gold (+0x58) in AssaultCrimeReact (0xC6E047)
//    keeps the victim's factions non-hostile while ASSU still fires and MinorCrimes records the minor crime.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameHandle.h"
#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <cstring>

namespace condition {

namespace {

using HostileFn = bool (*)(Actor *, Actor *, char);
using StealWarnFn = void (*)(Actor *witness, TESForm *owner);
using ComputeGoldFn = UInt32 (*)(TESObjectREFR *witness, UInt32 crimeType, TESForm *faction, UInt32 value);
using IsViolentFn = bool (*)(void *crime);
using StoryMgrFn = void *(*)();
using MakeAdcrFn = void *(*)(void *buf, TESObjectREFR *victim, TESObjectREFR *criminal, TESForm *faction,
                             UInt32 gold, UInt32 crimeType);
using AddStoryEventFn = UInt32 (*)(void *mgr, UInt32 eventID, const void *eventData);
using SetPlayerEnemyFn = void (*)(TESForm *faction, UInt8 isEnemy, UInt8 unused);
using AlertFactionFn = void (*)(TESForm *faction);
using CrimeReactFn = void (*)(void *proc, Actor *victim, void *crime);

RelocAddr<HostileFn> Hostile(0xC7B260);
RelocAddr<uintptr_t> ASSAULT_HOSTILE_CALL(0xC6DB4F);
RelocAddr<StealWarnFn> StealWarn(0xC80B60);
RelocAddr<uintptr_t> STEAL_WARN_CALL(0xC6D2F4);
RelocAddr<ComputeGoldFn> ComputeGold(0xC8F540);
RelocAddr<uintptr_t> REPORT_GOLD_CALL(0xC8F389);
RelocAddr<IsViolentFn> CrimeIsViolent(0xDE5670);
RelocAddr<uintptr_t> REPORT_VIOLENT_CALL(0xC8F394);
RelocAddr<SetPlayerEnemyFn> SetPlayerEnemy(0x6474C0);
RelocAddr<AlertFactionFn> AlertFaction(0x647F40);
RelocAddr<CrimeReactFn> StartCrimeReaction(0xD01420);
RelocAddr<uintptr_t> ASSAULT_ENEMY_CALL(0xC6DFCE);
RelocAddr<uintptr_t> ASSAULT_ALERT_CALL(0xC6E000);
RelocAddr<uintptr_t> ASSAULT_REACT_CALL(0xC6E047);
RelocAddr<uintptr_t> REPORT_ENEMY_CALL(0xC8F3BE);
RelocAddr<StoryMgrFn> GetStoryEventManager(0x4A43D0);
RelocAddr<MakeAdcrFn> MakeAdcrEvent(0x7F4F40);
RelocAddr<AddStoryEventFn> AddStoryEvent(0x7F8090);
RelocPtr<UInt32> g_crimeGoldEventID(0x2F29B80);

const UInt32 CRIME_STEAL = 0, CRIME_TRESPASS = 2, CRIME_ASSAULT = 3;
const size_t CRIME_TYPE_AT = 0x04, CRIME_VICTIM_AT = 0x08, CRIME_GOLD_AT = 0x58, CRIME_FACTION_AT = 0x60,
             CRIME_REPORTED_AT = 0x68;
const char *MINOR_CRIME_KEYWORD = "FNV_MinorCrime";

thread_local TESObjectREFR *g_reportWitness = nullptr;
thread_local bool g_reportMinorAssault = false;

bool KeywordListHas(const BGSKeywordForm *list, const char *target) {
    for (UInt32 k = 0; list && list->keywords && k < list->numKeywords; ++k) {
        const BGSKeyword *kw = list->keywords[k];
        const char *name = kw ? kw->keyword.c_str() : nullptr;
        if (name && std::strcmp(name, target) == 0) return true;
    }
    return false;
}

bool PlayerHoldingMinorCrimeWeapon() {
    Actor *player = *g_player;
    auto *process = player ? player->middleProcess : nullptr;
    auto *data = process ? process->unk08 : nullptr;
    for (UInt32 i = 0; data && i < data->equipData.count; ++i) {
        TESForm *item = data->equipData.entries[i].item;
        if (!item || item->formType != TESObjectWEAP::kTypeID) continue;
        auto *weap = static_cast<TESObjectWEAP *>(item);
        if (WeaponCarries(weap, MINOR_CRIME_KEYWORD)) return true;
    }
    return false;
}

void AssaultSetEnemy(TESForm *faction, UInt8 isEnemy, UInt8 unused) {
    if (isEnemy && ConvertedPlugin(faction) && PlayerHoldingMinorCrimeWeapon()) return;
    SetPlayerEnemy(faction, isEnemy, unused);
}

void AssaultAlertFaction(TESForm *faction) {
    if (ConvertedPlugin(faction) && PlayerHoldingMinorCrimeWeapon()) return;
    AlertFaction(faction);
}

void AssaultCrimeReact(void *proc, Actor *victim, void *crime) {
    auto *bytes = static_cast<UInt8 *>(crime);
    TESForm *faction = bytes ? *reinterpret_cast<TESForm *const *>(bytes + CRIME_FACTION_AT) : nullptr;
    if (ConvertedPlugin(faction) && PlayerHoldingMinorCrimeWeapon()) {
        *reinterpret_cast<TESForm **>(bytes + CRIME_FACTION_AT) = nullptr;
        *reinterpret_cast<UInt32 *>(bytes + CRIME_GOLD_AT) = 0;
        return;
    }
    StartCrimeReaction(proc, victim, crime);
}

void ReportSetEnemy(TESForm *faction, UInt8 isEnemy, UInt8 unused) {
    bool skip = g_reportMinorAssault;
    g_reportMinorAssault = false;
    if (skip && isEnemy && ConvertedPlugin(faction)) return;
    SetPlayerEnemy(faction, isEnemy, unused);
}

void SendMinorCrime(TESObjectREFR *victim, TESForm *faction, UInt32 crimeType) {
    Actor *player = *g_player;
    UInt32 eventID = *g_crimeGoldEventID;
    if (!player || eventID == 0xFFFFFFFFu) return;
    void *mgr = GetStoryEventManager();
    if (!mgr) return;
    alignas(8) UInt8 buf[32] = {};
    MakeAdcrEvent(buf, victim, player, faction, 0, crimeType);
    AddStoryEvent(mgr, eventID, buf);
}

// The assault's hostility test: true (no crime) too for anyone but the player attacking a converted person.
bool NoCrime(Actor *victim, Actor *attacker, char mode) {
    return Hostile(victim, attacker, mode) || (attacker != *g_player && ConvertedPlugin(CrimeFaction(victim)));
}

void StealWarnReported(Actor *witness, TESForm *owner) {
    StealWarn(witness, owner);
    if (!witness) return;
    TESForm *faction = CrimeFaction(witness);
    if (!faction && owner && owner->formType == kFormType_FACT) faction = owner;
    if (ConvertedActor(witness) || ConvertedPlugin(faction) || ConvertedPlugin(owner)) {
        SendMinorCrime(witness, faction, CRIME_STEAL);
    }
}

UInt32 ReportGoldStash(TESObjectREFR *witness, UInt32 crimeType, TESForm *faction, UInt32 value) {
    g_reportWitness = witness;
    if (crimeType == CRIME_ASSAULT && ConvertedPlugin(faction) && PlayerHoldingMinorCrimeWeapon()) return 0;
    return ComputeGold(witness, crimeType, faction, value);
}

bool ReportViolentMinor(void *crime) {
    TESObjectREFR *witness = g_reportWitness;
    g_reportWitness = nullptr;
    g_reportMinorAssault = false;
    if (crime) {
        auto *bytes = static_cast<UInt8 *>(crime);
        UInt32 type = *reinterpret_cast<const UInt32 *>(bytes + CRIME_TYPE_AT);
        UInt8 &reported = bytes[CRIME_REPORTED_AT];
        TESForm *faction = *reinterpret_cast<TESForm *const *>(bytes + CRIME_FACTION_AT);
        if (type == CRIME_ASSAULT && ConvertedPlugin(faction) && PlayerHoldingMinorCrimeWeapon()) {
            g_reportMinorAssault = true;
        }
        if (type <= CRIME_TRESPASS && !reported) {
            UInt32 victimHandle = *reinterpret_cast<const UInt32 *>(bytes + CRIME_VICTIM_AT);
            NiPointer<TESObjectREFR> victimRef;
            if (victimHandle) LookupREFRByHandle(victimHandle, victimRef);
            TESObjectREFR *actorRef = (victimRef && victimRef->formType == kFormType_ACHR) ? victimRef.get()
                                    : (witness && witness->formType == kFormType_ACHR) ? witness
                                    : victimRef.get();
            Actor *actor = actorRef && actorRef->formType == kFormType_ACHR ? static_cast<Actor *>(actorRef) : nullptr;
            if (ConvertedPlugin(faction) || (actor && ConvertedActor(actor))) {
                reported = 1;
                SendMinorCrime(actorRef, faction, type);
            }
        }
    }
    return CrimeIsViolent(crime);
}

}  // namespace

bool WeaponCarries(const TESObjectWEAP *weapon, const char *keyword) {
    return KeywordListHas(&weapon->keyword, keyword) || KeywordListHas(weapon->weapData.keywords, keyword);
}

bool HookAssault() {
    uintptr_t site = ASSAULT_HOSTILE_CALL.GetUIntPtr();
    bool found = CallsTarget(site, Hostile.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(NoCrime));
    _MESSAGE("only the player assaults: %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    uintptr_t wsite = STEAL_WARN_CALL.GetUIntPtr();
    uintptr_t gsite = REPORT_GOLD_CALL.GetUIntPtr();
    uintptr_t vsite = REPORT_VIOLENT_CALL.GetUIntPtr();
    bool mfound = CallsTarget(wsite, StealWarn.GetUIntPtr()) && CallsTarget(gsite, ComputeGold.GetUIntPtr()) &&
                  CallsTarget(vsite, CrimeIsViolent.GetUIntPtr());
    bool mhooked = mfound && g_branchTrampoline.Write5Call(wsite, uintptr_t(StealWarnReported)) &&
                   g_branchTrampoline.Write5Call(gsite, uintptr_t(ReportGoldStash)) &&
                   g_branchTrampoline.Write5Call(vsite, uintptr_t(ReportViolentMinor));
    _MESSAGE("witnessed minor crimes: %s", mhooked ? "hooked" : mfound ? "not hooked" : "not hooked (calls not found)");
    uintptr_t aesite = ASSAULT_ENEMY_CALL.GetUIntPtr();
    uintptr_t aasite = ASSAULT_ALERT_CALL.GetUIntPtr();
    uintptr_t arsite = ASSAULT_REACT_CALL.GetUIntPtr();
    uintptr_t resite = REPORT_ENEMY_CALL.GetUIntPtr();
    bool wfound = CallsTarget(aesite, SetPlayerEnemy.GetUIntPtr()) &&
                  CallsTarget(aasite, AlertFaction.GetUIntPtr()) &&
                  CallsTarget(arsite, StartCrimeReaction.GetUIntPtr()) &&
                  CallsTarget(resite, SetPlayerEnemy.GetUIntPtr());
    bool whooked = wfound && g_branchTrampoline.Write5Call(aesite, uintptr_t(AssaultSetEnemy)) &&
                   g_branchTrampoline.Write5Call(aasite, uintptr_t(AssaultAlertFaction)) &&
                   g_branchTrampoline.Write5Call(arsite, uintptr_t(AssaultCrimeReact)) &&
                   g_branchTrampoline.Write5Call(resite, uintptr_t(ReportSetEnemy));
    _MESSAGE("minor crime weapon exemption: %s",
             whooked ? "hooked" : wfound ? "not hooked" : "not hooked (calls not found)");
    return hooked && mhooked && whooked;
}

}  // namespace condition
