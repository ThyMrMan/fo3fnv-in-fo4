// F3NV: FO3/FNV Damage Threshold and Damage Resistance on Fallout 4 (docs/fork/fo4_pipeline.md#damage-threshold).
//
// Hook approach after Zoltanite's "Modular Damage Threshold System - F4SE" (Nexus Fallout 4 mod 109168; credit
// Zoltanite as its creator; docs/fork/research/fo4_damage_threshold_reference.md). The code is ours, from our own
// disassembly of Fallout4.exe 1.11.240.
//
// FO4 scales a hit by its resistance curve (0x6CB2E0: actor value, damage, resistance -> the share that gets
// through). It is called for physical damage at 0xE38C3D (the resistance after the attacker's Mod Target Damage
// Resistance perks; the HitData in r13) and per damage type at 0xE3AF4A (the HitData at [rbx+0x10]). Both calls go
// to a stub that adds the HitData and jumps to FalloutDamage, which for physical and energy damage returns FNV's
// share instead (FalloutNV.exe 0x9B5A30): damage x (1 - DR), DR capped, minus DT, never below the floor. FO4's
// DamageResist carries FNV's DT (armor, abilities, ammo piercing as perks); FNV's DR is the helper plugin's actor
// value. Other damage types keep FO4's curve. Off until F3NV_Damage.SetRules names the actor values.
//
// Every resistance call has the hit, so its weapon is known whoever resists it (a projectile, a swing, an explosion:
// 0xE375B0 copies the explosion's weapon): a target's bonus DT against one weapon skill (Stonewall, Hit the Deck;
// F3NV_Damage.SetBonuses) counts when the weapon carries that skill's keyword. A bonus against some attackers
// (docs/fork/fo4_pipeline.md#dt-attacker) is a perk entry of the target's, AGAINST_ATTACKER.
//
// A projectile's hit (0xE37220) scales its damage up by the shot's projectile count, resists it, then divides it
// again, so one DT would be shared by a shotgun's pellets. FNV takes DT off each pellet (only a split-beam mod shares
// it), so while that hit resists its damage the DT counts once per pellet.
//
// FNV's armor step (docs/fork/fo4_pipeline.md#after-threshold; F3NV_Damage.SetArmorStep, FNV only): FNV multiplies a
// hit by its round's damage effect and the attacker's damage perks after DT, FO4 before it (the ammo mod's
// AttackDamage, Mod Weapon Attack Damage at 0xE39EFC). So physical DT is multiplied by that factor, which the
// attacker's Mod Ricochet Damage entries carry (the converter copies them there; FO4 reads that entry only for a
// ricochet, which needs a Mod Ricochet Chance perk), and the floor divided by it: (damage - DT) x m, at least the
// floor x the hit before m. A block adds FNV's DT (fBlockSkillBase + fBlockSkillMult x the blocker's skill) when the
// target blocks with the hit in its cone, as FO4's own block test after the resistance call in 0xE38A00.
//
// A New Vegas companion's damage, DR and DT grow with the player's Charisma (companion.cpp's CompanionBonus): the damage
// before DR and DT (FalloutNV.exe 0x644CE0), the DR before its cap, the DT before a block's.
#include "condition.h"

#include "f4se/GameExtraData.h"
#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <cstring>
#include <mutex>
#include <vector>

namespace condition {

namespace {

const char *DAMAGE_SCRIPT = "F3NV_Damage";
using CurveFn = float (*)(ActorValueInfo *, float, float);
RelocAddr<CurveFn> ResistCurve(0x6CB2E0);
// A reference handle's reference.
using HandleFn = NiPointer<TESObjectREFR> *(*)(NiPointer<TESObjectREFR> *out, UInt32 *handle);
RelocAddr<HandleFn> HandleRef(0x21E550);
RelocAddr<uintptr_t> PHYSICAL_CALL(0xE38C3D), TYPED_CALL(0xE3AF4A);
// The stubs' HitData loads: physical `mov r9, r13`; typed `mov r9, [rbx+0x10]`.
const UInt8 PHYSICAL_HIT[] = {0x4D, 0x89, 0xE9};
const UInt8 TYPED_HIT[] = {0x4C, 0x8B, 0x4B, 0x10};
// A hit's typed damage (HitData, its weapon, the damage scale) and its resistances (HitData, a flag); the projectile
// hit's calls to them, made with the damage scaled up to the whole shot.
using TypedFn = void (*)(void *, void *, float);
using ResistFn = void (*)(void *, bool);
RelocAddr<TypedFn> HitTyped(0xE387B0);
RelocAddr<ResistFn> HitResist(0xE38A00);
RelocAddr<uintptr_t> SHOT_TYPED_CALL(0xE373BF), SHOT_RESIST_CALL(0xE37472);
// Explosion limb damage in Actor::DoHitMe (0xCD2CA0, explosion loop at 0xCD3709): FO4 computes
// (dmg / (maxHealth * partPct * 0.01)) * 100 and calls ModifyActorValue (0xCC9B70) without applying
// fCombatPlayerLimbDamageMult (0x2F1AFE8), which 0x6CC660 applies only to single-target hits (issue #16, D12).
using ModifyAVFn = void (*)(Actor *, UInt32, void *, float, Actor *);
RelocAddr<ModifyAVFn> ModifyActorValue(0xCC9B70);
RelocAddr<uintptr_t> EXPLOSION_LIMB_CALL(0xCD3709);
RelocPtr<float> g_playerLimbDamageMult(0x2F1AFE8);
// FO3 weapon-condition crit chance drop (issue #18; Fallout3.exe 0x845580 -> 0x5bf090): scales Mod Crit Chance
// entry point (0xE3A949 -> 0x618860) by (idx + 1) * 0.1 for condition tier idx = tier < 2 ? tier : tier - 1.
RelocAddr<uintptr_t> CRIT_CHANCE_CALL(0xE3A949);

// The pellets of the projectile hit being resisted on this thread; 1 for any other hit.
thread_local float t_pellets = 1.0f;
// Whether the hit being resisted on this thread is a projectile's.
thread_local bool t_shot = false;

// Perk entry points (BGSEntryPoint::HandleEntryPoint): entry, perk owner, then the entry's arguments and its value.
// Mod Ricochet Damage and Mod Weapon Attack Damage both take the weapon (an object instance) and the target.
using EntryFn = bool (*)(UInt32 entry, TESObjectREFR *owner, void *weapon, void *target, float *value);
RelocAddr<EntryFn> HandleEntry(0x618860);
const UInt32 AFTER_THRESHOLD = 0x2D;
// Mod Incoming Battery Damage, which takes the attacker, then its weapon; the game's own is a power armor frame's.
const UInt32 AGAINST_ATTACKER = 0x76;
// 0xE39D20 skips Mod Weapon Attack Damage on a hit with this flag from a weapon of this type (its byte at +0x2CF).
const UInt32 NO_ATTACK_PERKS = 1u << 0x12;
const size_t WEAPON_KIND = 0x2CF;
const UInt8 SKIPPED_KIND = 9;
// An object instance as the entry points take one: the form and its instance data.
struct ObjectInstance {
    TESForm *form;
    void *instance;
};
// FO4's block test: the target blocks (IsBlocking, read when actor flag bit 31 is clear) and the hit's source is in
// its cone (target, source, angle 0: the default, 1, none, false).
using BlockingFn = bool (*)(TESObjectREFR *);
using ConeFn = bool (*)(TESObjectREFR *, TESObjectREFR *, void *, float, void *, bool);
RelocAddr<BlockingFn> IsBlocking(0xCA6820);
RelocAddr<ConeFn> InCone(0xEF2F90);
// HitData: the handle of the hit's source (a projectile; none for a swing).
const size_t HIT_SOURCE = 0x48;
// FNV's weapon animation types: hand to hand, one- and two-hand melee (0x6450C0's melee: these three).
const int HAND_TO_HAND = 0, LAST_MELEE = 2;

struct Rules {
    float minDamage = 0.0f;  // fMinDamMultiplier
    float maxResist = 0.0f;  // fMaxArmorRating / 100
    ActorValueInfo *resist = nullptr;     // FNV's DR (the helper plugin's)
    ActorValueInfo *threshold = nullptr;  // FO4's DamageResist, FNV's DT
    ActorValueInfo *energy = nullptr;     // FO4's EnergyResist
} g_rules;

// A target's bonus DT against hits of weapons carrying a keyword.
struct Bonus {
    BGSKeyword *weapon;
    ActorValueInfo *threshold;
};
std::vector<Bonus> g_bonuses;

// FNV's armor step (SetArmorStep); off until set.
struct Step {
    bool on = false;
    float blockBase = 0.0f, blockMult = 0.0f;  // fBlockSkillBase, fBlockSkillMult
    ActorValueInfo *melee = nullptr, *unarmed = nullptr;
    std::vector<BGSKeyword *> anims;  // FNV's weapon animation type keywords, in FNV's order
} g_step;

float Value(TESObjectREFR *target, ActorValueInfo *av) {
    return target && av ? target->actorValueOwner.GetValue(av) : 0.0f;
}

bool Carries(const TESObjectWEAP *weapon, const BGSKeyword *keyword) {
    auto *list = weapon->weapData.keywords;
    for (UInt32 i = 0; list && i < list->numKeywords; i++)
        if (list->keywords[i] == keyword) return true;
    return false;
}

// The bonus DT of `target` against the weapon of `hit`, by the first skill whose keyword it carries (a creature's Melee
// Weapons attack may carry FO4's unarmed keyword too); 0 without one.
float BonusThreshold(void *hit, TESObjectREFR *target) {
    auto *weapon = HitWeapon(hit);
    if (!weapon) return 0.0f;
    std::lock_guard<std::mutex> hold(g_lock);
    for (const Bonus &bonus : g_bonuses)
        if (Carries(weapon, bonus.weapon)) return Value(target, bonus.threshold);
    return 0.0f;
}

// What the perks of `target` add to its DT against the attacker of `hit`, from 0 as FNV's entry 56 (0x9B5A30); 0
// without an attacker.
float AttackerThreshold(void *hit, TESObjectREFR *target) {
    NiPointer<TESObjectREFR> held;
    TESObjectREFR *attacker = HitRef(hit, HIT_AGGRESSOR, held);
    if (!attacker || !target || target->formType != Actor::kTypeID) return 0.0f;
    ObjectInstance from{attacker, nullptr};
    float bonus = 0.0f;
    HandleEntry(AGAINST_ATTACKER, target, &from, &HitField<UInt8>(hit, HIT_WEAPON), &bonus);
    return bonus;
}

// FNV's animation type of `weapon`: the index of the first of its keywords SetArmorStep named; -1 for none (FO4's
// fists, a creature's attack), which FNV counts as no weapon.
int AnimType(const TESObjectWEAP *weapon) {
    std::lock_guard<std::mutex> hold(g_lock);
    for (size_t i = 0; weapon && i < g_step.anims.size(); i++)
        if (Carries(weapon, g_step.anims[i])) return static_cast<int>(i);
    return -1;
}

// The factor FNV applies after DT that `hit` already carries: the attacker's Mod Ricochet Damage entries as f(1) -
// f(0) (an Add Value adds the same before DT or after), where FO4 applied Mod Weapon Attack Damage; 1 otherwise.
float AfterThreshold(void *hit, TESObjectREFR *target) {
    auto *weapon = HitField<TESForm *>(hit, HIT_WEAPON);
    if (!g_step.on || !weapon) return 1.0f;
    bool skipped = (HitField<UInt32>(hit, HIT_FLAGS) & NO_ATTACK_PERKS) &&
                   reinterpret_cast<const UInt8 *>(weapon)[WEAPON_KIND] == SKIPPED_KIND;
    NiPointer<TESObjectREFR> held;
    TESObjectREFR *attacker = skipped ? nullptr : HitRef(hit, HIT_AGGRESSOR, held);
    if (!attacker || attacker->formType != Actor::kTypeID) return 1.0f;
    ObjectInstance victim{target, nullptr};
    float one = 1.0f, zero = 0.0f;
    HandleEntry(AFTER_THRESHOLD, attacker, &HitField<UInt8>(hit, HIT_WEAPON), &victim, &one);
    HandleEntry(AFTER_THRESHOLD, attacker, &HitField<UInt8>(hit, HIT_WEAPON), &victim, &zero);
    return one - zero > 0.0f ? one - zero : 1.0f;
}

// The weapon `actor` has equipped; null for none.
TESObjectWEAP *Equipped(Actor *actor) {
    auto *process = actor->middleProcess;
    auto *data = process ? process->unk08 : nullptr;
    for (UInt32 i = 0; data && i < data->equipData.count; i++) {
        TESForm *item = data->equipData.entries[i].item;
        if (item && item->formType == TESObjectWEAP::kTypeID) return static_cast<TESObjectWEAP *>(item);
    }
    return nullptr;
}

// Whether `blocker` blocks `hit`: blocking, with the hit's source (its projectile, else the attacker) in its cone.
bool Blocks(Actor *blocker, void *hit) {
    if (static_cast<SInt32>(blocker->actorFlags) < 0 || !IsBlocking(blocker)) return false;
    NiPointer<TESObjectREFR> heldSource, heldAttacker;
    TESObjectREFR *source = HitRef(hit, HIT_SOURCE, heldSource);
    source = source ? source : HitRef(hit, HIT_AGGRESSOR, heldAttacker);
    return source && InCone(blocker, source, nullptr, 1.0f, nullptr, false);
}

// FNV's block DT (0x9B5A30) for the target of `hit`: fBlockSkillBase + fBlockSkillMult x the blocker's base Melee
// Weapons (blocking a weapon with a melee one) or Unarmed (against no weapon, or blocking with a hand-to-hand one),
// else the base alone; 0 when it does not block, or blocks with no weapon a projectile or a weapon not melee.
float BlockThreshold(void *hit, TESObjectREFR *target) {
    Actor *blocker = g_step.on && target && target->formType == Actor::kTypeID ? static_cast<Actor *>(target) : nullptr;
    if (!blocker || !Blocks(blocker, hit)) return 0.0f;
    int hitAnim = AnimType(HitWeapon(hit)), blockAnim = AnimType(Equipped(blocker));
    bool armed = blockAnim >= 0, weapon = hitAnim >= 0;
    if (!armed && ((weapon && hitAnim > LAST_MELEE) || t_shot)) return 0.0f;
    ActorValueInfo *skill = weapon && armed && blockAnim > HAND_TO_HAND && blockAnim <= LAST_MELEE ? g_step.melee
                            : !weapon || blockAnim == HAND_TO_HAND                                 ? g_step.unarmed
                                                                                                   : nullptr;
    return g_step.blockBase + g_step.blockMult * (skill ? blocker->actorValueOwner.GetBase(skill) : 0.0f);
}

// The companion factor on the damage of `hit`: its attacker's, unless it hit itself.
float AttackerBonus(void *hit, TESObjectREFR *target) {
    NiPointer<TESObjectREFR> held;
    TESObjectREFR *attacker = HitRef(hit, HIT_AGGRESSOR, held);
    return attacker == target ? 1.0f : CompanionBonus(attacker);
}

// FO4's resistance curve's place: for physical and energy damage, FNV's share of `damage` that gets through to the
// target of `hit` (above 1 when a companion's bonus outweighs the armor).
float FalloutDamage(ActorValueInfo *av, float damage, float resist, void *hit) {
    bool physical = av && av == g_rules.threshold, energy = av && av == g_rules.energy;
    if (!g_rules.threshold || damage <= 0.0f || !(physical || energy)) return ResistCurve(av, damage, resist);
    NiPointer<TESObjectREFR> held;
    TESObjectREFR *target = HitRef(hit, HIT_TARGET, held);
    float dealt = damage * AttackerBonus(hit, target), taken = CompanionBonus(target);
    float own = Value(target, g_rules.threshold);
    float threshold = (physical ? resist : own) + (taken - 1.0f) * std::max(own, 0.0f) + BonusThreshold(hit, target) +
                      AttackerThreshold(hit, target) + BlockThreshold(hit, target);
    float scale = physical ? AfterThreshold(hit, target) : 1.0f;
    float dr = std::min(std::max(Value(target, g_rules.resist) / 100.0f, 0.0f) * taken, g_rules.maxResist);
    float through = dealt * (1.0f - dr) - std::max(threshold, 0.0f) * t_pellets * scale;
    float floor = dealt * g_rules.minDamage / scale;
    NoteResisted(hit, through < floor);
    return std::min(std::max(through, floor), dealt) / damage;
}

// A firing's projectile count, as the game reads it (one byte); 1 without one.
float Count(const TESObjectWEAP::InstanceData::FiringData *firing) {
    return firing ? std::max<float>(static_cast<UInt8>(firing->numProjectiles), 1.0f) : 1.0f;
}

// The pellets each taking FNV's DT in projectile hit `hit`: its shot's projectile count (the instance's, as the game
// reads it, so an ammo's count counts), or 1 for a gun firing one projectile, whose extra beams are a split beam.
float Pellets(void *hit) {
    auto *weapon = HitWeapon(hit);
    if (!weapon || Count(weapon->weapData.firingData) <= 1.0f) return 1.0f;
    auto *instance = HitField<TESObjectWEAP::InstanceData *>(hit, HIT_INSTANCE);
    return Count(instance && instance->firingData ? instance->firingData : weapon->weapData.firingData);
}

// The projectile hit's typed damage, with its pellets counted.
void ShotTyped(void *hit, void *weapon, float scale) {
    t_pellets = Pellets(hit), t_shot = true;
    HitTyped(hit, weapon, scale);
    t_pellets = 1.0f, t_shot = false;
}

// The projectile hit's resistances, with its pellets counted.
void ShotResist(void *hit, bool flag) {
    t_pellets = Pellets(hit), t_shot = true;
    HitResist(hit, flag);
    t_pellets = 1.0f, t_shot = false;
}

// Scale explosion limb damage on the player by fCombatPlayerLimbDamageMult, matching single-target hits in 0x6CC660.
void ExplosionLimbDamage(Actor *actor, UInt32 modType, void *av, float delta, Actor *attacker) {
    if (actor && actor == *g_player && delta < 0.0f) delta *= *g_playerLimbDamageMult;
    ModifyActorValue(actor, modType, av, delta, attacker);
}

// Condition (0..1) of `weapon`'s equipped stack in `actor`'s inventory; 1 when no ExtraHealth is stored.
float EquippedWeaponHealth(Actor *actor, TESForm *weapon) {
    BGSInventoryList *list = actor ? actor->inventoryList : nullptr;
    if (!list || !weapon) return 1.0f;
    float found = -1.0f;
    list->inventoryLock.LockForRead();
    for (UInt32 i = 0; i < list->items.count; ++i) {
        BGSInventoryItem entry;
        list->items.GetNthItem(i, entry);
        if (entry.form != weapon) continue;
        BGSInventoryItem::Stack *picked = nullptr;
        for (BGSInventoryItem::Stack *s = entry.stack; s; s = s->next) {
            if (!picked) picked = s;
            if (s->flags & BGSInventoryItem::Stack::kFlagEquipped) {
                picked = s;
                break;
            }
        }
        if (picked && picked->extraData) {
            auto *health = static_cast<ExtraHealth *>(picked->extraData->GetByType(kExtraData_Health));
            if (health) found = health->health;
        }
        break;
    }
    list->inventoryLock.UnlockRead();
    return found >= 0.0f ? found : 1.0f;
}

// FO3 weapon-condition crit chance drop at 0xE3A949 (Mod Crit Chance): 0.1 at 0%, 0.5 at 50%, 1.0 at 100%.
bool CritChanceEntry(UInt32 entry, TESObjectREFR *owner, void *weaponInst, void *target, float *chance) {
    bool ok = HandleEntry(entry, owner, weaponInst, target, chance);
    if (IsFallout3() && owner && owner->formType == Actor::kTypeID && weaponInst && chance && *chance > 0.0f) {
        TESForm *weapon = *reinterpret_cast<TESForm **>(weaponInst);
        if (weapon && weapon->formType == TESObjectWEAP::kTypeID) {
            float h = std::max(0.0f, std::min(1.0f, EquippedWeaponHealth(static_cast<Actor *>(owner), weapon)));
            int tier = static_cast<int>(h * 10.0f);
            int idx = tier < 2 ? tier : tier - 1;
            *chance *= static_cast<float>(idx + 1) * 0.1f;
        }
    }
    return ok;
}

// Point the call at `site` to a stub loading the HitData with `load`, when it still calls the resistance curve.
bool Patch(uintptr_t site, const UInt8 *load, size_t size) {
    if (!CallsTarget(site, ResistCurve.GetUIntPtr())) return false;
    uintptr_t stub = LoadStub(load, size, reinterpret_cast<uintptr_t>(&FalloutDamage));
    return stub && g_branchTrampoline.Write5Call(site, stub);
}

// Papyrus: FNV's rules (fMinDamMultiplier, fMaxArmorRating / 100) and the actor values of DR, DT and energy resist.
void SetRules(StaticFunctionTag *, float minDamage, float maxResist, ActorValueInfo *resist, ActorValueInfo *threshold,
              ActorValueInfo *energy) {
    g_rules.minDamage = minDamage, g_rules.maxResist = maxResist;
    g_rules.resist = resist, g_rules.threshold = threshold, g_rules.energy = energy;
    _MESSAGE("damage rules: floor %.2f, DR cap %.2f", minDamage, maxResist);
}

// Papyrus: the weapon skill keywords and, beside each, the actor value of a target's bonus DT against its weapons.
void SetBonuses(StaticFunctionTag *, VMArray<BGSKeyword *> weapons, VMArray<ActorValueInfo *> thresholds) {
    std::lock_guard<std::mutex> hold(g_lock);
    g_bonuses.clear();
    for (UInt32 i = 0; i < weapons.Length() && i < thresholds.Length(); i++) {
        Bonus bonus{};
        weapons.Get(&bonus.weapon, i);
        thresholds.Get(&bonus.threshold, i);
        if (bonus.weapon && bonus.threshold) g_bonuses.push_back(bonus);
    }
    _MESSAGE("damage threshold bonuses: %u weapon skills", static_cast<UInt32>(g_bonuses.size()));
}

// Papyrus: FNV's armor step: the block's settings (fBlockSkillBase, fBlockSkillMult), the Melee Weapons and Unarmed
// skills, and FNV's weapon animation type keywords in FNV's order; turns on the multipliers after DT.
void SetArmorStep(StaticFunctionTag *, float blockBase, float blockMult, ActorValueInfo *melee, ActorValueInfo *unarmed,
                  VMArray<BGSKeyword *> anims) {
    std::lock_guard<std::mutex> hold(g_lock);
    g_step.blockBase = blockBase, g_step.blockMult = blockMult, g_step.melee = melee, g_step.unarmed = unarmed;
    g_step.anims.assign(anims.Length(), nullptr);
    for (UInt32 i = 0; i < anims.Length(); i++) anims.Get(&g_step.anims[i], i);
    g_step.on = true;
    _MESSAGE("armor step: block %.2f + %.2f x skill, %u weapon animation types", blockBase, blockMult,
             static_cast<UInt32>(g_step.anims.size()));
}

}  // namespace

TESObjectWEAP *HitWeapon(void *hit) {
    auto *form = HitField<TESForm *>(hit, HIT_WEAPON);
    return form && form->formType == TESObjectWEAP::kTypeID ? static_cast<TESObjectWEAP *>(form) : nullptr;
}

TESObjectREFR *HitRef(void *hit, size_t handle, NiPointer<TESObjectREFR> &held) {
    HandleRef(&held, &HitField<UInt32>(hit, handle));
    return held;
}

uintptr_t LoadStub(const UInt8 *load, size_t size, uintptr_t hook) {
    auto *code = static_cast<UInt8 *>(g_branchTrampoline.Allocate(size + 12));
    if (!code) return 0;
    std::memcpy(code, load, size);
    code[size] = 0x48, code[size + 1] = 0xB8;  // mov rax, hook
    std::memcpy(code + size + 2, &hook, sizeof(hook));
    code[size + 10] = 0xFF, code[size + 11] = 0xE0;  // jmp rax
    return reinterpret_cast<uintptr_t>(code);
}

bool CallsTarget(uintptr_t site, uintptr_t target) {
    auto *call = reinterpret_cast<const UInt8 *>(site);
    SInt32 rel;
    std::memcpy(&rel, call + 1, sizeof(rel));
    return call[0] == 0xE8 && site + 5 + rel == target;
}

bool HookDamage() {
    bool physical = Patch(PHYSICAL_CALL.GetUIntPtr(), PHYSICAL_HIT, sizeof(PHYSICAL_HIT));
    bool typed = Patch(TYPED_CALL.GetUIntPtr(), TYPED_HIT, sizeof(TYPED_HIT));
    uintptr_t shotTyped = SHOT_TYPED_CALL.GetUIntPtr(), shotResist = SHOT_RESIST_CALL.GetUIntPtr();
    bool pellets = CallsTarget(shotTyped, HitTyped.GetUIntPtr()) && CallsTarget(shotResist, HitResist.GetUIntPtr()) &&
                   g_branchTrampoline.Write5Call(shotTyped, uintptr_t(ShotTyped)) &&
                   g_branchTrampoline.Write5Call(shotResist, uintptr_t(ShotResist));
    uintptr_t explLimb = EXPLOSION_LIMB_CALL.GetUIntPtr();
    bool explosionLimb = CallsTarget(explLimb, ModifyActorValue.GetUIntPtr()) &&
                         g_branchTrampoline.Write5Call(explLimb, uintptr_t(ExplosionLimbDamage));
    uintptr_t critSite = CRIT_CHANCE_CALL.GetUIntPtr();
    bool critCond = CallsTarget(critSite, HandleEntry.GetUIntPtr()) &&
                    g_branchTrampoline.Write5Call(critSite, uintptr_t(CritChanceEntry));
    _MESSAGE("damage threshold: physical %s, typed %s, pellets %s, explosion limb %s, fo3 crit cond %s",
             physical ? "hooked" : "not hooked", typed ? "hooked" : "not hooked", pellets ? "hooked" : "not hooked",
             explosionLimb ? "hooked" : "not hooked", critCond ? "hooked" : "not hooked");
    return physical && typed && pellets && explosionLimb && critCond;
}

void RegisterDamage(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction5<StaticFunctionTag, void, float, float, ActorValueInfo *,
                                             ActorValueInfo *, ActorValueInfo *>(
        "SetRules", DAMAGE_SCRIPT, SetRules, vm));
    vm->RegisterFunction(
        new NativeFunction2<StaticFunctionTag, void, VMArray<BGSKeyword *>, VMArray<ActorValueInfo *>>(
            "SetBonuses", DAMAGE_SCRIPT, SetBonuses, vm));
    vm->RegisterFunction(new NativeFunction5<StaticFunctionTag, void, float, float, ActorValueInfo *, ActorValueInfo *,
                                             VMArray<BGSKeyword *>>("SetArmorStep", DAMAGE_SCRIPT, SetArmorStep, vm));
}

}  // namespace condition
