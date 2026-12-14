// FO3/FNV's lockpicking, hacking and pickpocketing on Fallout 4 (docs/reference/fallout_lock_hack_pickpocket.md#ours).
//
// Fallout4.exe 1.11.240 runs the same three minigames, but reads its own actor values and four lock tiers. Each call
// where a number of theirs comes from is redirected; for a lock, terminal or person of a converted plugin the source's
// rule answers, else the game's own function. All off until F3NV_Locks.SetRules, which lasts this session only.
// - The lock menu's setup (0x106BFD0): the sweet spot and the partly turning zone beside it by the source's five lock
//   levels (its iSweetSpotLength* and iConcentricLength*, menu units over half a turn), and the pin's seconds
//   (1, in FNV + 0.01 x Lockpick). Its success (0x106C3B0) pays the source's XP by level.
// - The hacking screen: how many words by Science past the terminal's requirement, how long by its five levels, and
//   the source's XP. A lockout is counted on the terminal's lock, as FO3 keeps it (0x5B4530): for good, one more try
//   with Computer Whiz (which our perks map to FO4's Mod Terminal Lockout Time, set to 0).
// - The pickpocket chance, rolled and shown, takes both actors' Sneak; its settings are the source's game settings.
// - Karma: the owner of a lock picked unseen, of a terminal as its hack starts (FO3 only), and each person picked are
//   noted for F3NV_Theft.Wronged.
#include "condition.h"

#include "f4se/GameHandle.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <cstring>
#include <vector>

namespace condition {

namespace {

const char *LOCKS_SCRIPT = "F3NV_Locks", *THEFT_SCRIPT = "F3NV_Theft";

using SweetSpotFn = float (*)(float skill, int tier, UInt32 broken, float perk);
using PartialFn = float (*)(float skill, int tier);
using PinFn = float (*)(float skill, int tier, float mult);
using PickXPFn = float (*)(int tier);
using CrimeFn = bool (*)(void *menu);
using WordsFn = int (*)(float skill);
using HackXPFn = float (*)(int kind, int tier, float base);
using LockoutFn = void (*)(TESObjectREFR *player, const UInt32 *terminal);
using LockedOutFn = bool (*)(TESObjectREFR *player, const UInt32 *terminal);
using ChanceFn = int (*)(float skill, float targetSkill, UInt32 value, float weight, TESObjectREFR *thief,
                         TESObjectREFR *target, void *item, bool plant);
using LockFn = UInt8 *(*)(TESObjectREFR *);
using LevelFn = int (*)(UInt8 *lock, TESObjectREFR *);
using ChangedFn = void (*)(TESObjectREFR *);
using PerkFn = void (*)(UInt32, TESObjectREFR *, float *);
RelocAddr<SweetSpotFn> SweetSpot(0x6CEFC0);
RelocAddr<PartialFn> Partial(0x6CF050);
RelocAddr<PinFn> PinSeconds(0x6CF0C0);
RelocAddr<PickXPFn> PickXP(0x6CEA60);
RelocAddr<CrimeFn> PickCrime(0x106D870);
RelocAddr<WordsFn> WordCount(0x6CE970);
RelocAddr<HackXPFn> HackXP(0x6CED10);
RelocAddr<LockoutFn> Lockout(0xD77CD0);
RelocAddr<LockedOutFn> LockedOut(0xD77D80);
RelocAddr<ChanceFn> PickpocketChance(0x6C9630);
RelocAddr<LockFn> LockOf(0x5634A0);
RelocAddr<LevelFn> LockLevel(0x2A3610);
RelocAddr<ChangedFn> LockChanged(0x4F3EF0);
RelocAddr<PerkFn> ApplyPerk(0x618860);
RelocAddr<uintptr_t> WORD_LENGTH(0x6CE9F0);
RelocAddr<uintptr_t> SWEET_CALL(0x106C069), PARTIAL_CALL(0x106C080), PIN_CALL(0x106C140), PICK_XP_CALL(0x106C3DE),
    CRIME_CALL(0x106C428), WORDS_CALL(0xB10E51), HACK_XP_CALL(0xB125A6), LOCKOUT_CALL(0xB12741),
    LOCKED_OUT_CALL(0x4427BF), ROLL_CALL(0xD7212C), SHOWN_CALL(0x103EADE);
// The lock the menu works on, and the terminal being hacked.
RelocPtr<TESObjectREFR *> g_picking(0x33130A8), g_hacking(0x328FC68);
// WORD_LENGTH's whole code: min(12, 4 + 2 x level + odd).
const UInt8 LENGTH_CODE[] = {0x0F, 0xB6, 0xC2, 0x8D, 0x04, 0x48, 0xB9, 0x0C, 0x00, 0x00, 0x00, 0x83,
                             0xC0, 0x04, 0x3B, 0xC1, 0x0F, 0x47, 0xC1, 0xC3};

// A lock's count of times it was broken, or its terminal locked the player out (saved with the reference).
const size_t BREAKS_AT = 0x14;
const int LEVELS = 5, LEVEL_STEP = 25;
// The source's iSweetSpotLength* by level and iConcentricLength*, in menu units; half a turn spans its lock menu's
// width, a 16:9 screen's 1706.67 less four 15-unit margins.
const float SWEET_UNITS[LEVELS] = {400.0f, 200.0f, 100.0f, 50.0f, 25.0f}, PARTIAL_UNITS = 200.0f;
const float DEGREES_PER_UNIT = 180.0f / (1280.0f * 4.0f / 3.0f - 60.0f);
// The source's iHackingMinWords and iHackingMaxWords, and the longest word.
const int MIN_WORDS = 5, MAX_WORDS = 20, MAX_LENGTH = 12;
// FO4's entry point Mod Terminal Lockout Time, and the bytes of the lock menu PickCrime may touch.
const UInt32 LOCKOUT_TIME = 127;
const size_t MENU_BYTES = 0x200, MOST_WRONGED = 64;

struct Rules {
    bool on = false, hackKarma = false;
    ActorValueInfo *lockpick = nullptr, *science = nullptr, *sneak = nullptr;
    float pinBonus = 0.0f, pickXP[LEVELS] = {}, hackXP[LEVELS] = {};
} g_rules;

std::mutex g_wrongedLock;
// The form IDs Wronged has yet to hand over: owners, and people picked.
std::vector<UInt32> g_wronged;

float Value(TESObjectREFR *ref, ActorValueInfo *av) {
    return ref && av ? ref->actorValueOwner.GetValue(av) : 0.0f;
}

void NoteWronged(const TESForm *form) {
    if (!form) return;
    std::lock_guard<std::mutex> hold(g_wrongedLock);
    if (g_wronged.size() < MOST_WRONGED) g_wronged.push_back(form->formID);
}

// The lock of `ref` while the source's rules hold for it (a converted reference, or one made of a converted base);
// else null.
UInt8 *OurLock(TESObjectREFR *ref) {
    if (!g_rules.on || !ref || !(ConvertedPlugin(ref) || ConvertedPlugin(ref->baseForm))) return nullptr;
    return LockOf(ref);
}

// The source's difficulty of the lock, 0 (Very Easy) to 4 (Very Hard).
int Difficulty(UInt8 *lock, TESObjectREFR *ref) {
    int level = (LockLevel(lock, ref) + LEVEL_STEP - 1) / LEVEL_STEP;
    return level < 0 ? 0 : level < LEVELS ? level : LEVELS - 1;
}

// ---- Lockpicking ----

float SweetSpotOf(float skill, int tier, UInt32 broken, float perk) {
    UInt8 *lock = OurLock(*g_picking);
    if (!lock) return SweetSpot(skill, tier, broken, perk);
    return SWEET_UNITS[Difficulty(lock, *g_picking)] * DEGREES_PER_UNIT * perk;
}

float PartialOf(float skill, int tier) {
    return OurLock(*g_picking) ? PARTIAL_UNITS * DEGREES_PER_UNIT : Partial(skill, tier);
}

float PinSecondsOf(float skill, int tier, float mult) {
    if (!OurLock(*g_picking)) return PinSeconds(skill, tier, mult);
    return (1.0f + g_rules.pinBonus * Value(*g_player, g_rules.lockpick)) * mult;
}

float PickXPOf(int tier) {
    UInt8 *lock = OurLock(*g_picking);
    return lock ? g_rules.pickXP[Difficulty(lock, *g_picking)] : PickXP(tier);
}

// The crime of a lock picked, whether anyone saw it; unseen, its owner is noted.
bool PickCrimeOf(void *menu) {
    bool seen = PickCrime(menu);
    if (!seen && OurLock(*g_picking)) NoteWronged(WorldOwner(*g_picking));
    return seen;
}

// ---- Hacking ----

// The words on the screen: the most at the terminal's requirement, the least at Science 100, half way for a Very Hard
// one. It is asked as a hack starts, which in FO3 is when an owner is wronged.
int WordCountOf(float skill) {
    TESObjectREFR *terminal = *g_hacking;
    UInt8 *lock = OurLock(terminal);
    if (!lock) return WordCount(skill);
    if (g_rules.hackKarma) NoteWronged(WorldOwner(terminal));
    float needed = float(Difficulty(lock, terminal) * LEVEL_STEP), span = 100.0f - needed;
    float past = span > 0.0f ? (Value(*g_player, g_rules.science) - needed) / span : 0.5f;
    past = past < 0.0f ? 0.0f : past > 1.0f ? 1.0f : past;
    return MIN_WORDS + int((MAX_WORDS - MIN_WORDS) * (1.0f - past) + 0.5f);
}

UInt32 WordLength(int tier, UInt8 odd) {
    UInt8 *lock = OurLock(*g_hacking);
    UInt32 length = 4 + 2 * (lock ? Difficulty(lock, *g_hacking) : tier) + odd;
    return length < MAX_LENGTH ? length : MAX_LENGTH;
}

float HackXPOf(int kind, int tier, float base) {
    UInt8 *lock = OurLock(*g_hacking);
    return lock ? g_rules.hackXP[Difficulty(lock, *g_hacking)] : HackXP(kind, tier, base);
}

// The terminal locks the player out: counted on its lock.
void LockoutOf(TESObjectREFR *player, const UInt32 *terminal) {
    UInt8 *lock = OurLock(*g_hacking);
    if (!lock) return Lockout(player, terminal);
    ++*reinterpret_cast<UInt32 *>(lock + BREAKS_AT);
    LockChanged(*g_hacking);
}

bool LockedOutOf(TESObjectREFR *player, const UInt32 *terminal) {
    NiPointer<TESObjectREFR> ref;
    LookupREFRByHandle(*terminal, ref);
    UInt8 *lock = OurLock(ref);
    if (!lock) return LockedOut(player, terminal);
    UInt32 lockouts = *reinterpret_cast<UInt32 *>(lock + BREAKS_AT);
    if (lockouts != 1) return lockouts > 1;
    float time = 1.0f;
    ApplyPerk(LOCKOUT_TIME, player, &time);
    return time > 0.0f;
}

// ---- Pickpocketing ----

int ChanceOf(float skill, float targetSkill, UInt32 value, float weight, TESObjectREFR *thief, TESObjectREFR *target,
             void *item, bool plant) {
    if (g_rules.on && ConvertedActor(static_cast<Actor *>(target)))
        skill = Value(thief, g_rules.sneak), targetSkill = Value(target, g_rules.sneak);
    return PickpocketChance(skill, targetSkill, value, weight, thief, target, item, plant);
}

// The chance as the pocket is picked: the person is noted, caught or not.
int RollOf(float skill, float targetSkill, UInt32 value, float weight, TESObjectREFR *thief, TESObjectREFR *target,
           void *item, bool plant) {
    if (g_rules.on && thief == *g_player && ConvertedActor(static_cast<Actor *>(target))) NoteWronged(target);
    return ChanceOf(skill, targetSkill, value, weight, thief, target, item, plant);
}

// ---- Papyrus ----

void ReadLevels(VMArray<float> &from, float (&to)[LEVELS]) {
    for (UInt32 i = 0; i < from.Length() && i < LEVELS; ++i) from.Get(&to[i], i);
}

void SetRules(StaticFunctionTag *, ActorValueInfo *lockpick, ActorValueInfo *science, ActorValueInfo *sneak,
              float pinBonus, bool hackKarma, VMArray<float> pickXP, VMArray<float> hackXP) {
    g_rules.lockpick = lockpick, g_rules.science = science, g_rules.sneak = sneak;
    g_rules.pinBonus = pinBonus, g_rules.hackKarma = hackKarma;
    ReadLevels(pickXP, g_rules.pickXP);
    ReadLevels(hackXP, g_rules.hackXP);
    g_rules.on = lockpick && science && sneak;
    _MESSAGE("lock, hacking and pickpocket rules: FO3/FNV's, pin 1 s + %.3f x Lockpick", pinBonus);
}

// The crime of forcing `ref`'s lock, as the lock menu's success finds it; whether anyone saw it.
bool Caught(StaticFunctionTag *, TESObjectREFR *ref) {
    if (!ref) return false;
    alignas(16) UInt8 menu[MENU_BYTES] = {};
    TESObjectREFR *before = *g_picking;
    *g_picking = ref;
    bool seen = PickCrimeOf(menu);
    *g_picking = before;
    return seen;
}

void Break(StaticFunctionTag *, TESObjectREFR *ref) {
    UInt8 *lock = ref ? LockOf(ref) : nullptr;
    if (!lock) return;
    ++*reinterpret_cast<UInt32 *>(lock + BREAKS_AT);
    LockChanged(ref);
}

TESForm *Wronged(StaticFunctionTag *) {
    std::lock_guard<std::mutex> hold(g_wrongedLock);
    while (!g_wronged.empty()) {
        TESForm *form = LookupFormByID(g_wronged.back());
        g_wronged.pop_back();
        if (form) return form;
    }
    return nullptr;
}

// One call to redirect: its site, the function it calls and ours.
struct Redirect {
    uintptr_t site, target, hook;
};

}  // namespace

bool HookLocks() {
    const Redirect calls[] = {
        {SWEET_CALL.GetUIntPtr(), SweetSpot.GetUIntPtr(), uintptr_t(SweetSpotOf)},
        {PARTIAL_CALL.GetUIntPtr(), Partial.GetUIntPtr(), uintptr_t(PartialOf)},
        {PIN_CALL.GetUIntPtr(), PinSeconds.GetUIntPtr(), uintptr_t(PinSecondsOf)},
        {PICK_XP_CALL.GetUIntPtr(), PickXP.GetUIntPtr(), uintptr_t(PickXPOf)},
        {CRIME_CALL.GetUIntPtr(), PickCrime.GetUIntPtr(), uintptr_t(PickCrimeOf)},
        {WORDS_CALL.GetUIntPtr(), WordCount.GetUIntPtr(), uintptr_t(WordCountOf)},
        {HACK_XP_CALL.GetUIntPtr(), HackXP.GetUIntPtr(), uintptr_t(HackXPOf)},
        {LOCKOUT_CALL.GetUIntPtr(), Lockout.GetUIntPtr(), uintptr_t(LockoutOf)},
        {LOCKED_OUT_CALL.GetUIntPtr(), LockedOut.GetUIntPtr(), uintptr_t(LockedOutOf)},
        {ROLL_CALL.GetUIntPtr(), PickpocketChance.GetUIntPtr(), uintptr_t(RollOf)},
        {SHOWN_CALL.GetUIntPtr(), PickpocketChance.GetUIntPtr(), uintptr_t(ChanceOf)},
    };
    auto *length = reinterpret_cast<const void *>(WORD_LENGTH.GetUIntPtr());
    bool found = !std::memcmp(length, LENGTH_CODE, sizeof(LENGTH_CODE));
    for (const Redirect &call : calls) found = found && CallsTarget(call.site, call.target);
    bool hooked = found && g_branchTrampoline.Write5Branch(WORD_LENGTH.GetUIntPtr(), uintptr_t(WordLength));
    for (const Redirect &call : calls) hooked = hooked && g_branchTrampoline.Write5Call(call.site, call.hook);
    _MESSAGE("lock, hacking and pickpocket rules: %s",
             hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");
    return hooked;
}

void RegisterLocks(VirtualMachine *vm) {
    vm->RegisterFunction(
        new NativeFunction7<StaticFunctionTag, void, ActorValueInfo *, ActorValueInfo *, ActorValueInfo *, float, bool,
                            VMArray<float>, VMArray<float>>("SetRules", LOCKS_SCRIPT, SetRules, vm));
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, bool, TESObjectREFR *>("Caught", LOCKS_SCRIPT, Caught, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, TESObjectREFR *>("Break", LOCKS_SCRIPT, Break, vm));
    vm->RegisterFunction(new NativeFunction0<StaticFunctionTag, TESForm *>("Wronged", THEFT_SCRIPT, Wronged, vm));
}

}  // namespace condition
