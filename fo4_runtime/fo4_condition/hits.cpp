// F3NV: the hits FNV's challenges and companion barks count (docs/fork/fo4_pipeline.md#hit-events).
//
// Fallout4.exe 1.11.240. Two of the game's event dispatchers, joined through its own AddSink wrappers: TESHitEvent
// (0x52CF20 -> dispatcher 0x533FA0), sent by the actor's hit processing (0xCD2E3A -> 0x52D0B0) with the resisted
// HitData and before the limb takes its damage, and TESLimbCrippleEvent (0x52F150 -> 0x531FF0), sent as a limb's
// condition crosses 0 or comes back (0xCCB597, 0x9924DA). A cripple inside a hit's processing is that hit's.
//
// Papyrus takes what came since its last call (F3NV_Hits.Take), added up by kind, victim, weapon and limb: the
// player's hits on living actors that are not followers (queue 0: FNV's challenge kinds, and V.A.T.S. hits), and the followers' own
// (queue 1: FNV's WeaponIneffective, KnockedBack and Crippled lines). A knockdown is a hit whose victim is down
// (GetKnockedState's field, 0x59F2C1) when they are taken.
#include "condition.h"

#include "f4se/GameHandle.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PapyrusStruct.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <map>
#include <mutex>
#include <vector>

namespace condition {

namespace {

const char *HITS_SCRIPT = "F3NV_Hits";
DECLARE_STRUCT(Hit, "F3NV_Hits")

// F3NV_Hits' kinds: the player's (the challenge events F3NV_Challenges names), then the followers'.
enum Kind {
    kDamage = 6, kHit, kCritical, kKnockdown, kCripple, kIneffective, kKnockedBack, kFollowerCrippled, kVATS,
    kDismember = 16, kDisintegrate = 17
};
enum Queue { kPlayer, kFollowers, kQueues };

using AddSinkFn = void (*)(void *sink);
using BodyPartsFn = void *(*)(Actor *);
using PartFn = void *(*)(void *bodyParts, SInt32 part);
using DismemberRollFn = void (*)(Actor *, void *, void *, void *, UInt8, UInt8 *, UInt8 *);
using RefOwnerFn = TESForm *(*)(TESObjectREFR *);
using FindByBaseFn = UInt32 *(*)(void *, UInt32 *, TESForm *);
using HostileFn = bool (*)(Actor *, Actor *, char);
using HandleAssaultFn = void (*)(Actor *, Actor *, bool);
RelocAddr<AddSinkFn> AddHitSink(0x52CF20), AddLimbSink(0x52F150);
RelocAddr<BodyPartsFn> BodyPartsOf(0xC59190);
RelocAddr<PartFn> PartOf(0x617B40);
RelocAddr<DismemberRollFn> DismemberRoll(0xCB5350);
RelocAddr<RefOwnerFn> RefOwner(0x561E20);
RelocAddr<FindByBaseFn> FindActorByBase(0xDADD90);
RelocAddr<HostileFn> Hostile(0xC7B260);
RelocAddr<HandleAssaultFn> HandleAssault(0xC6DAB0);
RelocPtr<void *> g_processLists(0x30E71C0);
RelocAddr<uintptr_t> DISMEMBER_CALLS[] = {0xC891C3, 0xC89281, 0xC8952B, 0xC89677};
// The body part's condition actor value (0x9924D3); the actor's IsDead slot (0xCD2E9D), its state
// field and the knock state in it (0x59F2C1), and criticalStage (+0x378: 1..4 disintegrate/goo).
const size_t PART_VALUE = 0x100, IS_DEAD_SLOT = 0x600 / sizeof(void *), ACTOR_STATE = 0x130, CRITICAL_STAGE = 0x378;
const UInt32 KNOCK_STATE = 0x1E00000, BLOCKED = 0x1, CRITICAL = 0x8, PREDICTED = 0x6000;
// Milliseconds a hit waits to be seen as a knockdown, a limb may follow its hit, a floored damage its hit.
const UInt64 KNOCK_MS = 1500, LIMB_MS = 100, FLOOR_MS = 1000;
const size_t MOST = 128;

struct TESHitEvent {
    UInt8 data[0xE0];  // HitData
    UInt64 refs[2];    // E0
    void *material;    // F0
    UInt32 source, projectile;  // F8
    bool usesHitData;  // 100
};

struct TESLimbCrippleEvent {
    Actor *actor;
    ActorValueInfo *limb;
    bool crippled, flag;
};

struct Entry {
    UInt32 kind, victim, weapon;
    ActorValueInfo *limb;
    SInt32 amount;
};

struct Down {
    Entry hit;
    UInt64 time;
    Queue queue;
};

struct Last {
    UInt32 victim = 0, weapon = 0;
    bool player = false;
    UInt64 time = 0;
};

std::mutex g_hits;
std::vector<Entry> g_queues[kQueues];
std::vector<Down> g_down;
std::vector<Down> g_disint;
std::map<std::pair<UInt32, UInt32>, UInt64> g_floored;  // (follower, target) -> when its damage met the floor
thread_local Last t_last;

Actor *AsActor(TESObjectREFR *ref) {
    return ref && ref->formType == Actor::kTypeID ? static_cast<Actor *>(ref) : nullptr;
}

bool Dead(Actor *actor) {
    using IsDeadFn = bool (*)(Actor *, bool);
    return (*reinterpret_cast<IsDeadFn **>(actor))[IS_DEAD_SLOT](actor, false);
}

bool Knocked(Actor *actor) {
    return *reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(actor) + ACTOR_STATE) & KNOCK_STATE;
}

SInt32 CriticalStage(Actor *actor) {
    return *reinterpret_cast<SInt32 *>(reinterpret_cast<UInt8 *>(actor) + CRITICAL_STAGE);
}

// The condition actor value of body part `part` of `actor`; null for none.
ActorValueInfo *LimbValue(Actor *actor, SInt32 part) {
    void *parts = part >= 0 ? BodyPartsOf(actor) : nullptr;
    void *found = parts ? PartOf(parts, part) : nullptr;
    return found ? *reinterpret_cast<ActorValueInfo **>(static_cast<UInt8 *>(found) + PART_VALUE) : nullptr;
}

// Add `entry` to `queue`, to the like entry there when one is. Under g_hits.
void Push(Queue queue, const Entry &entry) {
    auto &all = g_queues[queue];
    for (Entry &had : all)
        if (had.kind == entry.kind && had.victim == entry.victim && had.weapon == entry.weapon && had.limb == entry.limb) {
            had.amount += entry.amount;
            return;
        }
    if (all.size() < MOST) all.push_back(entry);
}

// Wait for `entry`'s victim to go down, unless it already is. Under g_hits.
void Await(Queue queue, Entry entry, Kind kind, Actor *victim, UInt64 now) {
    if (Knocked(victim) || g_down.size() >= MOST) return;
    entry.kind = kind, entry.amount = 1;
    for (Down &had : g_down)
        if (had.hit.victim == entry.victim && had.queue == queue) {
            had.hit = entry, had.time = now;
            return;
        }
    g_down.push_back({entry, now, queue});
}

// Whether the damage of `attacker` on `victim` met the floor just now; asked once a hit. Under g_hits.
bool TakeFloored(UInt32 attacker, UInt32 victim, UInt64 now) {
    auto found = g_floored.find({attacker, victim});
    if (found == g_floored.end()) return false;
    bool recent = now - found->second < FLOOR_MS;
    g_floored.erase(found);
    return recent;
}

// Wait for `entry`'s victim to disintegrate/goo, unless already past stage 0. Under g_hits.
void AwaitDisint(Entry entry, Actor *victim, UInt64 now) {
    if (CriticalStage(victim) > 0 || g_disint.size() >= MOST) return;
    entry.kind = kDisintegrate, entry.limb = nullptr, entry.amount = 1;
    for (Down &had : g_disint)
        if (had.hit.victim == entry.victim) {
            had.hit = entry, had.time = now;
            return;
        }
    g_disint.push_back({entry, now, kPlayer});
}

// The player's hit of `damage` on `victim`, by a V.A.T.S. command or not.
void PlayerHit(const Entry &base, float damage, UInt32 flags, bool vats, Actor *victim, UInt64 now) {
    Entry entry = base;
    entry.kind = kDamage, entry.amount = std::max<SInt32>(1, static_cast<SInt32>(damage));
    Push(kPlayer, entry);
    entry.amount = 1;
    entry.kind = kHit;
    Push(kPlayer, entry);
    entry.kind = kCritical;
    if (flags & CRITICAL) Push(kPlayer, entry);
    entry.kind = kVATS;
    if (vats) Push(kPlayer, entry);
    Await(kPlayer, base, kKnockdown, victim, now);
    AwaitDisint(base, victim, now);
}

// Alert a converted creature's live NPC owner (XOWN) when the player hurts or kills it (issue #7).
void AlertCreatureOwner(Actor *victim, Actor *attacker) {
    if (!victim || !attacker || attacker != *g_player || victim == *g_player || Teammate(victim)) return;
    if (!ConvertedActor(victim) || !*g_processLists) return;
    TESForm *owner = RefOwner(victim);
    if (!owner || owner->formType != kFormType_NPC_) return;
    UInt32 handle = 0;
    FindActorByBase(*g_processLists, &handle, owner);
    NiPointer<TESObjectREFR> ownerRef;
    if (handle) LookupREFRByHandle(handle, ownerRef);
    Actor *ownerActor = AsActor(ownerRef.get());
    if (!ownerActor || ownerActor == victim || ownerActor == attacker || Dead(ownerActor) || Teammate(ownerActor))
        return;
    if (!Hostile(ownerActor, attacker, 0)) HandleAssault(ownerActor, attacker, false);
}

void OnHit(void *hit) {
    UInt32 flags = HitField<UInt32>(hit, HIT_FLAGS);
    NiPointer<TESObjectREFR> heldVictim, heldAttacker;
    Actor *victim = AsActor(HitRef(hit, HIT_TARGET, heldVictim));
    Actor *attacker = AsActor(HitRef(hit, HIT_AGGRESSOR, heldAttacker));
    float damage = HitField<float>(hit, HIT_HEALTH);
    t_last = Last();
    if (!(flags & PREDICTED)) AlertCreatureOwner(victim, attacker);
    if (!victim || (flags & PREDICTED) || Dead(victim)) return;
    if (victim == *g_player) {
        if (flags & BLOCKED) NotePlayerBlockHit();
        return;
    }
    TESObjectWEAP *weapon = HitWeapon(hit);
    UInt64 now = GetTickCount64();
    bool mine = attacker && attacker == *g_player, follower = Teammate(victim);
    Entry base{0, victim->formID, weapon ? weapon->formID : 0, LimbValue(victim, HitField<SInt32>(hit, HIT_LIMB)), 1};
    t_last.victim = base.victim, t_last.weapon = base.weapon, t_last.player = mine && !follower, t_last.time = now;
    std::lock_guard<std::mutex> hold(g_hits);
    if (mine && !follower && damage > 0.0f) PlayerHit(base, damage, flags, HitField<void *>(hit, HIT_VATS), victim, now);
    if (follower) Await(kFollowers, {0, base.victim, 0, nullptr, 1}, kKnockedBack, victim, now);
    if (attacker && Teammate(attacker) && TakeFloored(attacker->formID, base.victim, now))
        Push(kFollowers, {kIneffective, attacker->formID, 0, nullptr, 1});
}

void OnCripple(const TESLimbCrippleEvent &event) {
    if (!event.crippled || !event.actor || event.actor->formType != Actor::kTypeID || event.actor == *g_player) return;
    UInt32 victim = event.actor->formID;
    std::lock_guard<std::mutex> hold(g_hits);
    if (Teammate(event.actor)) {
        Push(kFollowers, {kFollowerCrippled, victim, 0, nullptr, 1});
    } else if (t_last.player && t_last.victim == victim && GetTickCount64() - t_last.time < LIMB_MS) {
        Push(kPlayer, {kCripple, victim, t_last.weapon, event.limb, 1});
    }
}

class HitSink : public BSTEventSink<TESHitEvent> {
public:
    EventResult ReceiveEvent(TESHitEvent *event, void *) override {
        if (event && event->usesHitData) OnHit(event->data);
        return kEvent_Continue;
    }
} g_hitSink;

class LimbSink : public BSTEventSink<TESLimbCrippleEvent> {
public:
    EventResult ReceiveEvent(TESLimbCrippleEvent *event, void *) override {
        if (event) OnCripple(*event);
        return kEvent_Continue;
    }
} g_limbSink;

void OnDismemberRoll(Actor *actor, void *part, void *hitData, void *weaponInst, UInt8 bloodyMess,
                     UInt8 *outSever, UInt8 *outExplode) {
    DismemberRoll(actor, part, hitData, weaponInst, bloodyMess, outSever, outExplode);
    if (!actor || actor == *g_player || !outSever || !outExplode || (!*outSever && !*outExplode)) return;
    if (!t_last.player || t_last.victim != actor->formID || GetTickCount64() - t_last.time >= LIMB_MS) return;
    std::lock_guard<std::mutex> hold(g_hits);
    Push(kPlayer, {kDismember, actor->formID, t_last.weapon, nullptr, 1});
}

// Hits whose victim has gone down or disintegrated move to their queue; expired ones are dropped. Under g_hits.
void TakeDown(UInt64 now) {
    std::vector<Down> left;
    for (const Down &down : g_down) {
        auto *form = LookupFormByID(down.hit.victim);
        auto *victim = form && form->formType == Actor::kTypeID ? static_cast<Actor *>(form) : nullptr;
        if (victim && !Dead(victim) && Knocked(victim)) Push(down.queue, down.hit);
        else if (victim && now - down.time < KNOCK_MS) left.push_back(down);
    }
    g_down.swap(left);
    std::vector<Down> leftDisint;
    for (const Down &watch : g_disint) {
        auto *form = LookupFormByID(watch.hit.victim);
        auto *victim = form && form->formType == Actor::kTypeID ? static_cast<Actor *>(form) : nullptr;
        if (victim && CriticalStage(victim) > 0) Push(kPlayer, watch.hit);
        else if (victim && now - watch.time < KNOCK_MS) leftDisint.push_back(watch);
    }
    g_disint.swap(leftDisint);
}

// Papyrus: what came for `queue` (0 the player's hits, 1 the followers') since its last call.
VMArray<Hit> Take(StaticFunctionTag *, UInt32 queue) {
    VMArray<Hit> out;
    if (queue >= kQueues) return out;
    std::vector<Entry> taken;
    {
        std::lock_guard<std::mutex> hold(g_hits);
        TakeDown(GetTickCount64());
        taken.swap(g_queues[queue]);
    }
    for (const Entry &entry : taken) {
        auto *form = LookupFormByID(entry.victim);
        if (!form || form->formType != Actor::kTypeID) continue;
        Hit hit;
        hit.Set("kind", entry.kind);
        hit.Set("victim", static_cast<TESObjectREFR *>(static_cast<Actor *>(form)));
        hit.Set("weaponUsed", entry.weapon ? LookupFormByID(entry.weapon) : nullptr);
        hit.Set("limb", entry.limb);
        hit.Set("amount", entry.amount);
        out.Push(&hit);
    }
    return out;
}

}  // namespace

void NoteResisted(void *hit, bool floored) {
    if (!floored || (HitField<UInt32>(hit, HIT_FLAGS) & PREDICTED)) return;
    NiPointer<TESObjectREFR> heldVictim, heldAttacker;
    Actor *attacker = AsActor(HitRef(hit, HIT_AGGRESSOR, heldAttacker));
    Actor *victim = attacker && Teammate(attacker) ? AsActor(HitRef(hit, HIT_TARGET, heldVictim)) : nullptr;
    if (!victim) return;
    std::lock_guard<std::mutex> hold(g_hits);
    if (g_floored.size() > MOST) g_floored.clear();
    g_floored[{attacker->formID, victim->formID}] = GetTickCount64();
}

bool HookDismember() {
    bool all = true;
    for (auto &call : DISMEMBER_CALLS) {
        uintptr_t site = call.GetUIntPtr();
        bool ok = CallsTarget(site, DismemberRoll.GetUIntPtr()) &&
                  g_branchTrampoline.Write5Call(site, uintptr_t(OnDismemberRoll));
        all = all && ok;
    }
    _MESSAGE("dismemberment tracking %s", all ? "hooked" : "not hooked");
    return all;
}

void ListenForHits() {
    AddHitSink(&g_hitSink);
    AddLimbSink(&g_limbSink);
    _MESSAGE("listening for hits and crippled limbs");
}

void RegisterHits(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, VMArray<Hit>, UInt32>("Take", HITS_SCRIPT, Take, vm));
}

}  // namespace condition
