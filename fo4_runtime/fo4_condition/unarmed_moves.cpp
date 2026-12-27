// F3NV: FNV unarmed special moves on FO4's stock MeleeBehavior.hkx (issue #109; docs/fork/fo4_perks.md#unarmed-moves).
//
// Fallout4.exe 1.11.240. FO4's stock melee behavior graph has only one clip slot per directional power attack in
// third person and one standing power attack in first person, so perk-gated FNV moves (Legion Assault 0x15B8E9,
// Ranger Takedown 0x15B8E8, Khan Trick 0x15B8E7, Scribe Counter 0x15B8EA) cannot swap clips through records alone.
//
// fo4_import/havok/melee_clips.py writes the five FNV special clips into unused MeleeBehavior.hkx slots bound by the
// engine into the H2H subgraph's hkbAnimationBindingSet:
//   Third person: Attack180Behind (Legion Assault), AttackParalyzingPalm (Ranger Takedown),
//                 TeleportationLand (Khan Trick Right), TeleportationLand2 (Khan Trick Left),
//                 TeleportationLand3 (Scribe Counter).
//   First person: AttackOnRecoil (Legion Assault), AttackRipper (Ranger Takedown),
//                 AttackRipperStart (Khan Trick Right), AttackRipperStop (Khan Trick Left),
//                 AttackBlockBash (Scribe Counter).
//
// Hooking hkbClipGenerator::activate (vtable 0x263DD38 slot 7 = 0x263DD70, orig 0x14AE9E0) lets us temporarily swap
// m_animationBindingIndex (+0xBC) to the target slot's engine-bound index when *g_player activates an unarmed attack
// matching one of the four perks (and within 1200 ms of a blocked hit for Scribe Counter), restoring +0xBC before
// returning. No vanilla .hkx behavior graph is edited. Without FalloutNV.esm or its perks (Fallout 3) every clip goes
// straight to the game's own function, as it does with one of Fallout 4's own fist weapons in hand.
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se_common/SafeWrite.h"

#include <atomic>
#include <cstring>

namespace condition {

namespace {

using ActivateFn = void (*)(void *clip, void *ctx);
using GetPerkRankFn = UInt8 (*)(Actor *actor, void *perk);
using CondFn = UInt64 (*)(Actor **actorPtr, void *p1, void *p2, float *out);

RelocAddr<uintptr_t> CLIP_VTABLE(0x263DD38);
RelocAddr<uintptr_t> CLIP_ACTIVATE_SLOT(0x263DD70);
RelocAddr<ActivateFn> ClipActivateOrig(0x14AE9E0);
RelocAddr<GetPerkRankFn> GetPerkRank(0xC923C0);
RelocAddr<CondFn> EvalWeaponAnimType(0x59F4B0);
RelocAddr<CondFn> EvalMovementDir(0x5A7730);

// FNV perk local FormIDs in FalloutNV.esm.
const UInt32 FNV_LEGION_ASSAULT = 0x0015B8E9;
const UInt32 FNV_RANGER_TAKEDOWN = 0x0015B8E8;
const UInt32 FNV_KHAN_TRICK = 0x0015B8E7;
const UInt32 FNV_SCRIBE_COUNTER = 0x0015B8EA;

// The Anims keyword of Fallout 4's own fist weapons; a converted one, and bare hands, trade it for one of ours
// (fo4_import/spike/melee_anims.py).
const char *VANILLA_FISTS = "AnimsUnarmed";

// Window (ms) after a blocked hit in which a standard unarmed attack becomes a Scribe Counter.
const UInt64 COUNTER_WINDOW_MS = 1200;

// Verified offsets in Fallout4.exe 1.11.240 (hkbClipGenerator, BShkbAnimationGraph, AIProcess, BSAnimationGraphManager).
const size_t CLIP_ANIM_NAME = 0x90;
const size_t CLIP_BINDING_INDEX = 0xBC;
const size_t BSGRAPH_HKB_CHAR = 0x1C8;
const size_t HKB_CHAR_SETUP = 0x78;
const size_t HKB_CHAR_BEHAVIOR = 0x80;
const size_t HKB_CHAR_BINDINGS = 0x90;
const size_t HKB_SETUP_BINDINGS = 0x38;
const size_t HKB_BEH_CLONE_MAP = 0x118;
const size_t ACTOR_PROCESS = 0x300;
const size_t PROC_MIDDLE = 0x08;
const size_t MIDDLE_GRAPH_MGR = 0x258;
const size_t MGR_GRAPHS = 0x40;

struct HkPointerMap {
    struct Entry {
        UInt64 key;
        UInt64 val;
    };
    Entry *elem;
    SInt32 numElems;
    SInt32 hashMod;
};

struct UnarmedPerks {
    TESForm *legion = nullptr;
    TESForm *ranger = nullptr;
    TESForm *khan = nullptr;
    TESForm *scribe = nullptr;
};

UnarmedPerks g_perks;
std::atomic<bool> g_ready{false};
std::atomic<UInt64> g_lastBlockHitMs{0};

// Case-insensitive match of `path`'s filename stem (without extension) against `want`.
bool StemIs(const char *path, const char *want) {
    if (!path || !*path) return false;
    const char *base = path;
    for (const char *p = path; *p; ++p) {
        if (*p == '\\' || *p == '/') base = p + 1;
    }
    const char *dot = std::strrchr(base, '.');
    size_t len = dot ? static_cast<size_t>(dot - base) : std::strlen(base);
    return len == std::strlen(want) && _strnicmp(base, want, len) == 0;
}

// 0 when `ch` is the player's 3rd-person hkbCharacter, 1 for 1st-person, -1 otherwise.
int PlayerGraphView(const UInt8 *ch) {
    Actor *player = *g_player;
    if (!player) return -1;
    auto *proc = *reinterpret_cast<UInt8 *const *>(reinterpret_cast<const UInt8 *>(player) + ACTOR_PROCESS);
    if (!proc) return -1;
    auto *mid = *reinterpret_cast<UInt8 *const *>(proc + PROC_MIDDLE);
    if (!mid) return -1;
    auto *mgr = *reinterpret_cast<UInt8 *const *>(mid + MIDDLE_GRAPH_MGR);
    if (!mgr) return -1;
    const UInt8 *arr = mgr + MGR_GRAPHS;
    UInt32 capWord = *reinterpret_cast<const UInt32 *>(arr);
    UInt32 size = *reinterpret_cast<const UInt32 *>(arr + 0x10);
    if (size == 0) return -1;
    auto *const *graphs = (capWord & 0x80000000U)
                              ? reinterpret_cast<const UInt8 *const *>(arr + 0x08)
                              : *reinterpret_cast<const UInt8 *const *const *>(arr + 0x08);
    if (!graphs) return -1;
    if (graphs[0] && graphs[0] + BSGRAPH_HKB_CHAR == ch) return 0;
    if (size > 1 && graphs[1] && graphs[1] + BSGRAPH_HKB_CHAR == ch) return 1;
    return -1;
}

bool IsUnarmed(Actor *player) {
    Actor *ref = player;
    float animType = -1.0f;
    EvalWeaponAnimType(&ref, nullptr, nullptr, &animType);
    return animType == 0.0f;
}

// Whether `player` holds a fist weapon on Fallout 4's own clips, which the special moves' slots then hold.
bool HoldsVanillaFist(Actor *player) {
    auto *data = player->middleProcess ? player->middleProcess->unk08 : nullptr;
    for (UInt32 i = 0; data && i < data->equipData.count; ++i) {
        TESForm *item = data->equipData.entries[i].item;
        if (!item || item->formType != TESObjectWEAP::kTypeID) continue;
        BGSKeywordForm &list = static_cast<TESObjectWEAP *>(item)->keyword;
        for (UInt32 k = 0; list.keywords && k < list.numKeywords; ++k) {
            const char *name = list.keywords[k] ? list.keywords[k]->keyword.c_str() : nullptr;
            if (name && !std::strcmp(name, VANILLA_FISTS)) return true;
        }
    }
    return false;
}

int MovementDir(Actor *player) {
    Actor *ref = player;
    float dir = 0.0f;
    EvalMovementDir(&ref, nullptr, nullptr, &dir);
    return static_cast<int>(dir + 0.5f);
}

bool HasMovePerk(Actor *player, TESForm *perk) {
    return perk && GetPerkRank(player, perk) != 0;
}

// Scan `beh->m_nodeTemplateToCloneMap` for a cloned hkbClipGenerator whose animation stem matches `slotStem`.
SInt16 FindSlotBinding(const UInt8 *beh, const char *slotStem) {
    if (!beh) return -1;
    auto *map = *reinterpret_cast<const HkPointerMap *const *>(beh + HKB_BEH_CLONE_MAP);
    if (!map || !map->elem || map->hashMod <= 0) return -1;
    uintptr_t clipVt = CLIP_VTABLE.GetUIntPtr();
    int slots = map->hashMod + 1;
    for (int i = 0; i < slots; ++i) {
        UInt64 key = map->elem[i].key;
        UInt64 val = map->elem[i].val;
        if (key == ~0ULL || val == 0) continue;
        auto *node = reinterpret_cast<const UInt8 *>(val);
        if (*reinterpret_cast<const uintptr_t *>(node) != clipVt) continue;
        SInt16 idx = *reinterpret_cast<const SInt16 *>(node + CLIP_BINDING_INDEX);
        if (idx < 0) continue;
        const char *name = reinterpret_cast<const char *>(*reinterpret_cast<const UInt64 *>(node + CLIP_ANIM_NAME) & ~1ULL);
        if (StemIs(name, slotStem)) return idx;
    }
    return -1;
}

// Whether `idx` resolves to a loaded hkaAnimationBinding in `ch`'s hkbAnimationBindingSet.
bool BindingReady(const UInt8 *ch, SInt16 idx) {
    if (idx < 0) return false;
    auto *set = *reinterpret_cast<const UInt8 *const *>(ch + HKB_CHAR_BINDINGS);
    if (!set) {
        auto *setup = *reinterpret_cast<const UInt8 *const *>(ch + HKB_CHAR_SETUP);
        set = setup ? *reinterpret_cast<const UInt8 *const *>(setup + HKB_SETUP_BINDINGS) : nullptr;
    }
    if (!set) return false;
    SInt32 count = *reinterpret_cast<const SInt32 *>(set + 0x18);
    if (idx >= count) return false;
    auto *const *bindings = *reinterpret_cast<const UInt8 *const *const *>(set + 0x10);
    if (!bindings || !bindings[idx]) return false;
    return *reinterpret_cast<const UInt64 *>(bindings[idx] + 0x10) != 0;
}

// Pick the special-move slot clip stem for `animName` in `view` (0 third, 1 first); nullptr when unchanged.
const char *ChooseSlot(Actor *player, int view, const char *animName, bool &usedCounter) {
    usedCounter = false;
    bool counterOpen = g_perks.scribe && (GetTickCount64() - g_lastBlockHitMs.load(std::memory_order_relaxed) <= COUNTER_WINDOW_MS);
    if (view == 0) {
        if (StemIs(animName, "AttackForwardPower"))
            return HasMovePerk(player, g_perks.legion) ? "Attack180Behind" : nullptr;
        if (StemIs(animName, "AttackBackwardPowerFromRunning"))
            return HasMovePerk(player, g_perks.ranger) ? "AttackParalyzingPalm" : nullptr;
        if (StemIs(animName, "AttackRightPowerFromRunning"))
            return HasMovePerk(player, g_perks.khan) ? "TeleportationLand" : nullptr;
        if (StemIs(animName, "AttackLeftPowerFromRunning"))
            return HasMovePerk(player, g_perks.khan) ? "TeleportationLand2" : nullptr;
        if (counterOpen && (StemIs(animName, "AttackStandingA") || StemIs(animName, "AttackStandingB")) &&
            HasMovePerk(player, g_perks.scribe)) {
            usedCounter = true;
            return "TeleportationLand3";
        }
        return nullptr;
    }
    if (StemIs(animName, "AttackPowerStanding")) {
        int dir = MovementDir(player);
        if (dir == 1 && HasMovePerk(player, g_perks.legion)) return "AttackOnRecoil";
        if (dir == 3 && HasMovePerk(player, g_perks.ranger)) return "AttackRipper";
        if (dir == 2 && HasMovePerk(player, g_perks.khan)) return "AttackRipperStart";
        if (dir == 4 && HasMovePerk(player, g_perks.khan)) return "AttackRipperStop";
        return nullptr;
    }
    if (counterOpen && (StemIs(animName, "AttackA") || StemIs(animName, "AttackB")) &&
        HasMovePerk(player, g_perks.scribe)) {
        usedCounter = true;
        return "AttackBlockBash";
    }
    return nullptr;
}

void HookedClipActivate(void *clip, void *ctx) {
    if (!g_ready.load(std::memory_order_acquire) || !clip || !ctx) {
        ClipActivateOrig(clip, ctx);
        return;
    }
    auto *ch = *reinterpret_cast<const UInt8 *const *>(ctx);
    if (!ch) {
        ClipActivateOrig(clip, ctx);
        return;
    }
    int view = PlayerGraphView(ch);
    if (view < 0) {
        ClipActivateOrig(clip, ctx);
        return;
    }
    auto *clipBytes = static_cast<UInt8 *>(clip);
    const char *animName = reinterpret_cast<const char *>(*reinterpret_cast<const UInt64 *>(clipBytes + CLIP_ANIM_NAME) & ~1ULL);
    Actor *player = *g_player;
    bool usedCounter = false;
    const char *slotStem = player ? ChooseSlot(player, view, animName, usedCounter) : nullptr;
    if (!slotStem || !IsUnarmed(player) || HoldsVanillaFist(player)) {
        ClipActivateOrig(clip, ctx);
        return;
    }
    auto *beh = reinterpret_cast<const UInt8 *const *>(ctx)[1];
    if (!beh) beh = *reinterpret_cast<const UInt8 *const *>(ch + HKB_CHAR_BEHAVIOR);
    SInt16 targetIdx = FindSlotBinding(beh, slotStem);
    if (!BindingReady(ch, targetIdx)) {
        ClipActivateOrig(clip, ctx);
        return;
    }
    auto *idxPtr = reinterpret_cast<SInt16 *>(clipBytes + CLIP_BINDING_INDEX);
    SInt16 saved = *idxPtr;
    *idxPtr = targetIdx;
    ClipActivateOrig(clip, ctx);
    *idxPtr = saved;
    if (usedCounter) g_lastBlockHitMs.store(0, std::memory_order_relaxed);
}

// Perk `id` of FalloutNV.esm (`fnv`); null for none.
TESForm *Perk(const ModInfo *fnv, UInt32 id) {
    TESForm *form = LookupFormByID(fnv->GetFormID(id));
    return form && form->formType == kFormType_PERK ? form : nullptr;
}

}  // namespace

void NotePlayerBlockHit() {
    g_lastBlockHitMs.store(GetTickCount64(), std::memory_order_relaxed);
}

void ResolveUnarmedMoves() {
    g_ready.store(false, std::memory_order_release);
    g_perks = UnarmedPerks{};
    DataHandler *dh = *g_dataHandler;
    if (!dh) return;
    const ModInfo *fnv = dh->LookupLoadedModByName("FalloutNV.esm");
    if (!fnv || !fnv->IsActive()) return;
    g_perks.legion = Perk(fnv, FNV_LEGION_ASSAULT);
    g_perks.ranger = Perk(fnv, FNV_RANGER_TAKEDOWN);
    g_perks.khan = Perk(fnv, FNV_KHAN_TRICK);
    g_perks.scribe = Perk(fnv, FNV_SCRIBE_COUNTER);
    bool any = g_perks.legion || g_perks.ranger || g_perks.khan || g_perks.scribe;
    g_ready.store(any, std::memory_order_release);
    _MESSAGE("unarmed special moves: %s (legion=%p ranger=%p khan=%p scribe=%p)",
             any ? "active" : "no FNV perks found", g_perks.legion, g_perks.ranger, g_perks.khan, g_perks.scribe);
}

bool HookUnarmedMoves() {
    uintptr_t slot = CLIP_ACTIVATE_SLOT.GetUIntPtr();
    bool found = *reinterpret_cast<uintptr_t *>(slot) == ClipActivateOrig.GetUIntPtr();
    if (found) SafeWrite64(slot, uintptr_t(HookedClipActivate));
    _MESSAGE("unarmed special moves hkbClipGenerator::activate: %s", found ? "hooked" : "not hooked (slot mismatch)");
    return found;
}

}  // namespace condition
