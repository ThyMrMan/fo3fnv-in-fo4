// F3NV: Compact indexed FOSE/xNVSE/JIP LN natives for Math/Char/String, Weapon/Armor traits,
// LeveledList inspection/mutation, and Form/Ref flags & IDs (docs/fork/nvse_script_language.md).
// Uses only F4SE 0.7.9 verified structs and standard C++17 (zero game exe offsets).
#include "condition.h"

#include "f4se/GameFormComponents.h"
#include "f4se/GameHandle.h"
#include "f4se/GameRTTI.h"
#include "f4se/GameTypes.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <regex>
#include <string>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const double PI = 3.14159265358979323846;

TESForm *BaseOf(TESForm *form) {
    if (!form) return nullptr;
    if (auto *ref = DYNAMIC_CAST(form, TESForm, TESObjectREFR)) {
        if (ref->baseForm) return ref->baseForm;
    }
    return form;
}

TESLeveledList *AsLeveledList(TESForm *form) {
    if (!form) return nullptr;
    if (form->formType == kFormType_LVLI) return &static_cast<TESLevItem *>(form)->leveledList;
    if (form->formType == kFormType_LVLN)
        return reinterpret_cast<TESLeveledList *>(reinterpret_cast<UInt8 *>(form) + 0x68);
    return nullptr;
}

// ---- Math, trig, char-class and extended string natives ----

// op: 0 atan2, 1 datan2, 2 sinh, 3 cosh, 4 tanh, 5 dsinh, 6 dcosh, 7 dtanh, 8 log10.
float MathOp(StaticFunctionTag *, SInt32 op, float a, float b) {
    switch (op) {
        case 0: return static_cast<float>(std::atan2(a, b));
        case 1: return static_cast<float>(std::atan2(a, b) * (180.0 / PI));
        case 2: return static_cast<float>(std::sinh(a));
        case 3: return static_cast<float>(std::cosh(a));
        case 4: return static_cast<float>(std::tanh(a));
        case 5: return static_cast<float>(std::sinh(a * (PI / 180.0)));
        case 6: return static_cast<float>(std::cosh(a * (PI / 180.0)));
        case 7: return static_cast<float>(std::tanh(a * (PI / 180.0)));
        case 8: return a > 0.0f ? static_cast<float>(std::log10(a)) : 0.0f;
        default: return 0.0f;
    }
}

// op: 0 digit, 1 letter, 2 printable, 3 punctuation, 4 uppercase.
bool CharTest(StaticFunctionTag *, SInt32 op, SInt32 code) {
    if (code < 0 || code > 255) return false;
    unsigned char ch = static_cast<unsigned char>(code);
    switch (op) {
        case 0: return std::isdigit(ch) != 0;
        case 1: return std::isalpha(ch) != 0;
        case 2: return std::isprint(ch) != 0;
        case 3: return std::ispunct(ch) != 0;
        case 4: return std::isupper(ch) != 0;
        default: return false;
    }
}

BSFixedString AsciiToChar(StaticFunctionTag *, SInt32 code) {
    if (code <= 0 || code > 255) return BSFixedString("");
    char buf[2] = {static_cast<char>(code), '\0'};
    return BSFixedString(buf);
}

SInt32 CharToAscii(StaticFunctionTag *, BSFixedString text) {
    const char *s = text.c_str();
    return (s && *s) ? static_cast<SInt32>(static_cast<unsigned char>(s[0])) : 0;
}

BSFixedString NumToHex(StaticFunctionTag *, SInt32 val, SInt32 width) {
    if (width < 0) width = 0;
    if (width > 8) width = 8;
    char buf[16] = {};
    if (width > 0)
        std::snprintf(buf, sizeof(buf), "%0*X", width, static_cast<UInt32>(val));
    else
        std::snprintf(buf, sizeof(buf), "%X", static_cast<UInt32>(val));
    return BSFixedString(buf);
}

float ToNumber(StaticFunctionTag *, BSFixedString text, bool hex) {
    const char *s = text.c_str();
    if (!s || !*s) return 0.0f;
    if (hex) return static_cast<float>(std::strtoul(s, nullptr, 16));
    return static_cast<float>(std::strtod(s, nullptr));
}

BSFixedString StrErase(StaticFunctionTag *, BSFixedString text, SInt32 start, SInt32 len) {
    std::string s = text.c_str() ? text.c_str() : "";
    if (start < 0) start = 0;
    size_t pos = static_cast<size_t>(start);
    if (pos >= s.size()) return BSFixedString(s.c_str());
    if (len < 0)
        s.erase(pos);
    else
        s.erase(pos, static_cast<size_t>(len));
    return BSFixedString(s.c_str());
}

SInt32 StrGetChar(StaticFunctionTag *, BSFixedString text, SInt32 pos) {
    const char *s = text.c_str();
    if (!s || pos < 0) return -1;
    size_t n = std::strlen(s);
    return static_cast<size_t>(pos) < n ? static_cast<SInt32>(static_cast<unsigned char>(s[pos])) : -1;
}

BSFixedString StrTrim(StaticFunctionTag *, BSFixedString text) {
    const char *s = text.c_str();
    if (!s) return BSFixedString("");
    size_t n = std::strlen(s), a = 0, b = n;
    while (a < b && std::isspace(static_cast<unsigned char>(s[a]))) ++a;
    while (b > a && std::isspace(static_cast<unsigned char>(s[b - 1]))) --b;
    return BSFixedString(std::string(s + a, b - a).c_str());
}

VMArray<BSFixedString> StrSplit(StaticFunctionTag *, BSFixedString text, BSFixedString delim) {
    VMArray<BSFixedString> out;
    std::string s = text.c_str() ? text.c_str() : "";
    std::string d = delim.c_str() ? delim.c_str() : "";
    if (s.empty()) return out;
    if (d.empty()) {
        BSFixedString part(s.c_str());
        out.Push(&part);
        return out;
    }
    size_t pos = 0, hit = 0;
    while ((hit = s.find_first_of(d, pos)) != std::string::npos) {
        if (hit > pos) {
            BSFixedString part(s.substr(pos, hit - pos).c_str());
            out.Push(&part);
        }
        pos = hit + 1;
    }
    if (pos < s.size()) {
        BSFixedString part(s.substr(pos).c_str());
        out.Push(&part);
    }
    return out;
}

// op: 0 match ("1"/""), 1 search (matched substring or ""), 2 replace.
BSFixedString StrRegex(StaticFunctionTag *, SInt32 op, BSFixedString text, BSFixedString pattern,
                       BSFixedString replacement) {
    std::string s = text.c_str() ? text.c_str() : "";
    std::string pat = pattern.c_str() ? pattern.c_str() : "";
    if (pat.empty()) return op == 2 ? text : BSFixedString("");
    try {
        std::regex rx(pat, std::regex_constants::ECMAScript | std::regex_constants::icase);
        if (op == 0) return BSFixedString(std::regex_match(s, rx) ? "1" : "");
        if (op == 1) {
            std::smatch m;
            return BSFixedString(std::regex_search(s, m, rx) ? m[0].str().c_str() : "");
        }
        if (op == 2) {
            std::string rep = replacement.c_str() ? replacement.c_str() : "";
            return BSFixedString(std::regex_replace(s, rx, rep).c_str());
        }
    } catch (const std::regex_error &) {
    }
    return op == 2 ? text : BSFixedString("");
}

// ---- TESObjectWEAP & TESObjectARMO indexed traits (F4SE 0.7.9 GameObjects.h) ----

// The keyword the build gives a converted weapon for its FNV type, by type (type_tests.py ANIM_TYPES).
const char *FNV_WEAPON_TYPES[] = {
    "FNV_WeaponAnimHandToHand", "FNV_WeaponAnimMelee1Hand", "FNV_WeaponAnimMelee2Hand",
    "FNV_WeaponAnimPistolBallistic", "FNV_WeaponAnimPistolEnergy", "FNV_WeaponAnimRifleBallistic",
    "FNV_WeaponAnimRifleAutomatic", "FNV_WeaponAnimRifleEnergy", "FNV_WeaponAnimHandle", "FNV_WeaponAnimLauncher",
    "FNV_WeaponAnimGrenadeThrow", "FNV_WeaponAnimLandMine", "FNV_WeaponAnimMineDrop", "FNV_WeaponAnimThrown"};

// xNVSE GetWeaponType: FNV's type of `weapon`. One of Fallout 4's own has no such keyword, so its animation type
// (weapData +0x137) gives the nearest: 1-4 one-handed, 5-6 two-handed, 10 grenade, 11 mine, else a gun by its keywords.
int FnvWeaponType(const TESObjectWEAP *weapon) {
    int type = 0;
    for (const char *keyword : FNV_WEAPON_TYPES) {
        if (WeaponCarries(weapon, keyword)) return type;
        ++type;
    }
    UInt8 anim = weapon->weapData.unk137;
    if (anim == 0) return 0;
    if (anim <= 6) return anim <= 4 ? 1 : 2;
    if (anim == 10 || anim == 11) return anim;
    if (WeaponCarries(weapon, "WeaponTypePistol")) return 3;
    if (WeaponCarries(weapon, "WeaponTypeHeavyGun")) return 8;
    return weapon->weapData.flags & TESObjectWEAP::InstanceData::kFlag_Automatic ? 6 : 5;
}

// Weapon float traits:
// 0 reach, 1 minRange, 2 maxRange, 3 speed, 4 reloadSpeed, 5 actionCost, 6 critDamageMult,
// 7 attackDelay, 8 weight, 9 baseDamage, 10 ammoCapacity, 11 value, 12 numProjectiles,
// 13 flags, 14 isAutomatic, 15 hasScope, 16 rumbleLeft, 17 rumbleRight, 18 rumbleDuration, 19 rumblePeriod,
// 20 FNV's weapon type.
float GetWeaponFloat(StaticFunctionTag *, TESForm *form, SInt32 trait) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_WEAP) return 0.0f;
    auto &d = static_cast<TESObjectWEAP *>(base)->weapData;
    switch (trait) {
        case 0: return d.reach;
        case 1: return d.minRange;
        case 2: return d.maxRange;
        case 3: return d.speed;
        case 4: return d.reloadSpeed;
        case 5: return d.actionCost;
        case 6: return d.critDamageMult;
        case 7: return d.attackDelay;
        case 8: return d.weight;
        case 9: return static_cast<float>(d.baseDamage);
        case 10: return static_cast<float>(d.ammoCapacity);
        case 11: return static_cast<float>(d.value);
        case 12: return d.firingData ? static_cast<float>(d.firingData->numProjectiles) : 1.0f;
        case 13: return static_cast<float>(d.flags);
        case 14: return (d.flags & TESObjectWEAP::InstanceData::kFlag_Automatic) ? 1.0f : 0.0f;
        case 15: return (d.flags & TESObjectWEAP::InstanceData::kFlag_HasScope) ? 1.0f : 0.0f;
        case 16: return d.firingData ? d.firingData->leftMotorStrength : 0.0f;
        case 17: return d.firingData ? d.firingData->rightMotorStrength : 0.0f;
        case 18: return d.firingData ? d.firingData->duration : 0.0f;
        case 19: return d.firingData ? static_cast<float>(d.firingData->period) : 0.0f;
        case 20: return static_cast<float>(FnvWeaponType(static_cast<TESObjectWEAP *>(base)));
        default: return 0.0f;
    }
}

bool SetWeaponFloat(StaticFunctionTag *, TESForm *form, SInt32 trait, float val) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_WEAP) return false;
    auto &d = static_cast<TESObjectWEAP *>(base)->weapData;
    switch (trait) {
        case 0: d.reach = val; return true;
        case 1: d.minRange = val; return true;
        case 2: d.maxRange = val; return true;
        case 3: d.speed = val; return true;
        case 4: d.reloadSpeed = val; return true;
        case 5: d.actionCost = val; return true;
        case 6: d.critDamageMult = val; return true;
        case 7: d.attackDelay = val; return true;
        case 8: d.weight = val; return true;
        case 9: d.baseDamage = val < 0 ? 0 : static_cast<UInt16>(val); return true;
        case 10: d.ammoCapacity = val < 0 ? 0 : static_cast<UInt16>(val); return true;
        case 11: d.value = val < 0 ? 0u : static_cast<UInt32>(val); return true;
        case 12:
            if (!d.firingData) return false;
            d.firingData->numProjectiles = val < 0 ? 0u : static_cast<UInt32>(val);
            return true;
        case 13: d.flags = static_cast<UInt32>(val); return true;
        case 14:
            if (val != 0.0f)
                d.flags |= TESObjectWEAP::InstanceData::kFlag_Automatic;
            else
                d.flags &= ~TESObjectWEAP::InstanceData::kFlag_Automatic;
            return true;
        case 16: if (!d.firingData) return false; d.firingData->leftMotorStrength = val; return true;
        case 17: if (!d.firingData) return false; d.firingData->rightMotorStrength = val; return true;
        case 18: if (!d.firingData) return false; d.firingData->duration = val; return true;
        case 19: if (!d.firingData) return false; d.firingData->period = val < 0 ? 0u : static_cast<UInt32>(val); return true;
        default: return false;
    }
}

// JIP LN GetProjectileRefSource (trait 0: the shooter) and GetProjectileRefWeapon (1) of a projectile in the world.
// Fallout4.exe 1.11.240: a projectile's hit (0xE37220) copies the hit's weapon from +0x238; +0x1A8 is the shooter's
// handle, as the mine disarm reads it (mine_xp.cpp).
TESForm *ProjectileForm(StaticFunctionTag *, TESForm *form, SInt32 trait) {
    if (!form || form->formType < kFormType_PMIS || form->formType > kFormType_PBAR) return nullptr;
    auto *at = reinterpret_cast<UInt8 *>(form);
    if (trait == 1) return *reinterpret_cast<TESForm **>(at + 0x238);
    UInt32 handle = *reinterpret_cast<UInt32 *>(at + 0x1A8);
    NiPointer<TESObjectREFR> shooter;
    if (trait == 0 && handle) LookupREFRByHandle(handle, shooter);
    return shooter.get();
}

// Weapon form traits: 0 ammo, 1 projectile.
TESForm *GetWeaponForm(StaticFunctionTag *, TESForm *form, SInt32 trait) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_WEAP) return nullptr;
    auto &d = static_cast<TESObjectWEAP *>(base)->weapData;
    if (trait == 0) return reinterpret_cast<TESForm *>(d.ammo);
    if (trait == 1) return d.firingData ? reinterpret_cast<TESForm *>(d.firingData->projectileOverride) : nullptr;
    return nullptr;
}

bool SetWeaponForm(StaticFunctionTag *, TESForm *form, SInt32 trait, TESForm *val) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_WEAP) return false;
    auto &d = static_cast<TESObjectWEAP *>(base)->weapData;
    if (trait == 0) {
        if (val && val->formType != kFormType_AMMO) return false;
        d.ammo = reinterpret_cast<TESAmmo *>(val);
        return true;
    }
    if (trait == 1) {
        if (!d.firingData || (val && val->formType != kFormType_PROJ)) return false;
        d.firingData->projectileOverride = reinterpret_cast<BGSProjectile *>(val);
        return true;
    }
    return false;
}

// Armor int traits: 0 armorRating, 1 bipedMask, 2 weightClass (armorClass), 3 health, 4 value.
SInt32 GetArmorInt(StaticFunctionTag *, TESForm *form, SInt32 trait) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_ARMO) return 0;
    auto *armo = static_cast<TESObjectARMO *>(base);
    switch (trait) {
        case 0: return static_cast<SInt32>(armo->instanceData.armorRating);
        case 1: return static_cast<SInt32>(armo->bipedObject.GetSlotMask());
        case 2: return static_cast<SInt32>(armo->bipedObject.data.weightClass);
        case 3: return static_cast<SInt32>(armo->instanceData.health);
        case 4: return static_cast<SInt32>(armo->instanceData.value);
        default: return 0;
    }
}

bool SetArmorInt(StaticFunctionTag *, TESForm *form, SInt32 trait, SInt32 val) {
    TESForm *base = BaseOf(form);
    if (!base || base->formType != kFormType_ARMO) return false;
    auto *armo = static_cast<TESObjectARMO *>(base);
    switch (trait) {
        case 0:
            armo->instanceData.armorRating = static_cast<UInt16>(val < 0 ? 0 : (val > 65535 ? 65535 : val));
            return true;
        case 1: armo->bipedObject.SetSlotMask(static_cast<UInt32>(val)); return true;
        case 2: armo->bipedObject.data.weightClass = static_cast<UInt32>(val < 0 ? 0 : val); return true;
        case 3: armo->instanceData.health = static_cast<UInt32>(val < 0 ? 0 : val); return true;
        case 4: armo->instanceData.value = static_cast<UInt32>(val < 0 ? 0 : val); return true;
        default: return false;
    }
}

// ---- LeveledList inspection & mutation (TESLeveledList, verified sizeof 0x30) ----

TESLeveledList::Entry *LeveledListEntryAt(TESLeveledList *ll, SInt32 index) {
    if (!ll || index < 0) return nullptr;
    UInt32 idx = static_cast<UInt32>(index);
    if (idx < ll->length) return ll->entries ? &ll->entries[idx] : nullptr;
    idx -= ll->length;
    if (idx < ll->scriptAdded) return ll->scriptAddedEntries ? ll->scriptAddedEntries[idx] : nullptr;
    return nullptr;
}

bool LeveledListClear(StaticFunctionTag *, TESForm *listForm) {
    TESLeveledList *ll = AsLeveledList(listForm);
    if (!ll) return false;
    ll->length = 0;
    ll->scriptAdded = 0;
    return true;
}

SInt32 LeveledListCount(StaticFunctionTag *, TESForm *listForm) {
    TESLeveledList *ll = AsLeveledList(listForm);
    return ll ? static_cast<SInt32>(ll->length) + static_cast<SInt32>(ll->scriptAdded) : 0;
}

TESForm *LeveledListGetNthForm(StaticFunctionTag *, TESForm *listForm, SInt32 index) {
    TESLeveledList::Entry *e = LeveledListEntryAt(AsLeveledList(listForm), index);
    return e ? e->form : nullptr;
}

bool LeveledListSetNthForm(StaticFunctionTag *, TESForm *listForm, SInt32 index, TESForm *val) {
    TESLeveledList::Entry *e = LeveledListEntryAt(AsLeveledList(listForm), index);
    if (!e || !val) return false;
    e->form = val;
    return true;
}

// field: 0 level, 1 count.
SInt32 LeveledListNthInt(StaticFunctionTag *, TESForm *listForm, SInt32 index, SInt32 field, bool write, SInt32 val) {
    TESLeveledList::Entry *e = LeveledListEntryAt(AsLeveledList(listForm), index);
    if (!e) return 0;
    UInt16 &slot = (field == 0) ? e->level : e->count;
    if (write) slot = static_cast<UInt16>(val < 0 ? 0 : (val > 65535 ? 65535 : val));
    return static_cast<SInt32>(slot);
}

bool LeveledListRemoveNth(StaticFunctionTag *, TESForm *listForm, SInt32 index) {
    TESLeveledList *ll = AsLeveledList(listForm);
    if (!ll || index < 0) return false;
    UInt32 idx = static_cast<UInt32>(index);
    if (idx < ll->length && ll->entries) {
        for (UInt32 i = idx + 1; i < ll->length; ++i) ll->entries[i - 1] = ll->entries[i];
        --ll->length;
        return true;
    }
    idx -= ll->length;
    if (idx < ll->scriptAdded && ll->scriptAddedEntries) {
        for (UInt32 i = idx + 1; i < ll->scriptAdded; ++i) ll->scriptAddedEntries[i - 1] = ll->scriptAddedEntries[i];
        --ll->scriptAdded;
        return true;
    }
    return false;
}

SInt32 LeveledListFind(StaticFunctionTag *, TESForm *listForm, TESForm *item, SInt32 level) {
    TESLeveledList *ll = AsLeveledList(listForm);
    if (!ll) return -1;
    SInt32 total = static_cast<SInt32>(ll->length) + static_cast<SInt32>(ll->scriptAdded);
    for (SInt32 i = 0; i < total; ++i) {
        TESLeveledList::Entry *e = LeveledListEntryAt(ll, i);
        if (!e) continue;
        if (item && e->form == item) return i;
        if (!item && level >= 0 && static_cast<SInt32>(e->level) == level) return i;
    }
    return -1;
}

// field: 0 chanceNone (unk2A), 1 flags.
SInt32 LeveledListTrait(StaticFunctionTag *, TESForm *listForm, SInt32 field, bool write, SInt32 val) {
    TESLeveledList *ll = AsLeveledList(listForm);
    if (!ll) return 0;
    UInt8 &slot = (field == 0) ? ll->unk2A : ll->flags;
    if (write) slot = static_cast<UInt8>(val & 0xFF);
    return static_cast<SInt32>(slot);
}

// ---- Form ID, source mod index and record flags ----

BSFixedString FormIDString(StaticFunctionTag *, TESForm *form) {
    if (!form) return BSFixedString("00000000");
    char buf[16] = {};
    std::snprintf(buf, sizeof(buf), "%08X", form->formID);
    return BSFixedString(buf);
}

TESForm *StringToForm(StaticFunctionTag *, BSFixedString hex) {
    const char *s = hex.c_str();
    if (!s || !*s) return nullptr;
    char *end = nullptr;
    unsigned long id = std::strtoul(s, &end, 16);
    return (end != s && id != 0) ? LookupFormByID(static_cast<UInt32>(id)) : nullptr;
}

SInt32 SourceModIndex(StaticFunctionTag *, TESForm *form) {
    return form ? static_cast<SInt32>((form->formID >> 24) & 0xFFu) : 255;
}

// op: 0 getLow16, 1 getHigh16, 2 setLow16, 3 setHigh16, 4 getFull, 5 setFull, 6 getBit, 7 setBit, 8 clearBit.
SInt32 FormFlags(StaticFunctionTag *, TESForm *form, SInt32 op, SInt32 val) {
    if (!form) return 0;
    switch (op) {
        case 0: return static_cast<SInt32>(form->flags & 0xFFFFu);
        case 1: return static_cast<SInt32>((form->flags >> 16) & 0xFFFFu);
        case 2: form->flags = (form->flags & 0xFFFF0000u) | (static_cast<UInt32>(val) & 0xFFFFu); return 1;
        case 3: form->flags = (form->flags & 0x0000FFFFu) | ((static_cast<UInt32>(val) & 0xFFFFu) << 16); return 1;
        case 4: return static_cast<SInt32>(form->flags);
        case 5: form->flags = static_cast<UInt32>(val); return 1;
        case 6: return (form->flags & static_cast<UInt32>(val)) ? 1 : 0;
        case 7: form->flags |= static_cast<UInt32>(val); return 1;
        case 8: form->flags &= ~static_cast<UInt32>(val); return 1;
        default: return 0;
    }
}

}  // namespace

void RegisterExtenderTraits(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, float, SInt32, float, float>(
        "MathOp", EXTENDER_SCRIPT, MathOp, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, SInt32, SInt32>(
        "CharTest", EXTENDER_SCRIPT, CharTest, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, SInt32>(
        "AsciiToChar", EXTENDER_SCRIPT, AsciiToChar, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, BSFixedString>(
        "CharToAscii", EXTENDER_SCRIPT, CharToAscii, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, BSFixedString, SInt32, SInt32>(
        "NumToHex", EXTENDER_SCRIPT, NumToHex, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, float, BSFixedString, bool>(
        "ToNumber", EXTENDER_SCRIPT, ToNumber, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, BSFixedString, BSFixedString, SInt32, SInt32>(
        "StrErase", EXTENDER_SCRIPT, StrErase, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, BSFixedString, SInt32>(
        "StrGetChar", EXTENDER_SCRIPT, StrGetChar, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, BSFixedString>(
        "StrTrim", EXTENDER_SCRIPT, StrTrim, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, VMArray<BSFixedString>, BSFixedString, BSFixedString>(
        "StrSplit", EXTENDER_SCRIPT, StrSplit, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, BSFixedString, SInt32, BSFixedString, BSFixedString, BSFixedString>(
            "StrRegex", EXTENDER_SCRIPT, StrRegex, vm));

    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, float, TESForm *, SInt32>(
        "GetWeaponFloat", EXTENDER_SCRIPT, GetWeaponFloat, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, SInt32, float>(
        "SetWeaponFloat", EXTENDER_SCRIPT, SetWeaponFloat, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, TESForm *, SInt32>(
        "GetWeaponForm", EXTENDER_SCRIPT, GetWeaponForm, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, SInt32, TESForm *>(
        "SetWeaponForm", EXTENDER_SCRIPT, SetWeaponForm, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, TESForm *, SInt32>(
        "ProjectileForm", EXTENDER_SCRIPT, ProjectileForm, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, TESForm *, SInt32>(
        "GetArmorInt", EXTENDER_SCRIPT, GetArmorInt, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, SInt32, SInt32>(
        "SetArmorInt", EXTENDER_SCRIPT, SetArmorInt, vm));

    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "LeveledListClear", EXTENDER_SCRIPT, LeveledListClear, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, TESForm *>(
        "LeveledListCount", EXTENDER_SCRIPT, LeveledListCount, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, TESForm *, SInt32>(
        "LeveledListGetNthForm", EXTENDER_SCRIPT, LeveledListGetNthForm, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, SInt32, TESForm *>(
        "LeveledListSetNthForm", EXTENDER_SCRIPT, LeveledListSetNthForm, vm));
    vm->RegisterFunction(new NativeFunction5<StaticFunctionTag, SInt32, TESForm *, SInt32, SInt32, bool, SInt32>(
        "LeveledListNthInt", EXTENDER_SCRIPT, LeveledListNthInt, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, SInt32>(
        "LeveledListRemoveNth", EXTENDER_SCRIPT, LeveledListRemoveNth, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, TESForm *, TESForm *, SInt32>(
        "LeveledListFind", EXTENDER_SCRIPT, LeveledListFind, vm));
    vm->RegisterFunction(new NativeFunction4<StaticFunctionTag, SInt32, TESForm *, SInt32, bool, SInt32>(
        "LeveledListTrait", EXTENDER_SCRIPT, LeveledListTrait, vm));

    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, BSFixedString, TESForm *>(
        "FormIDString", EXTENDER_SCRIPT, FormIDString, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, TESForm *, BSFixedString>(
        "StringToForm", EXTENDER_SCRIPT, StringToForm, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, TESForm *>(
        "SourceModIndex", EXTENDER_SCRIPT, SourceModIndex, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, TESForm *, SInt32, SInt32>(
        "FormFlags", EXTENDER_SCRIPT, FormFlags, vm));
    AnyThread(vm, {"MathOp", "CharTest", "AsciiToChar", "CharToAscii", "NumToHex", "ToNumber",
                    "StrErase", "StrGetChar", "StrTrim", "StrSplit", "StrRegex",
                    "GetWeaponFloat", "SetWeaponFloat", "GetWeaponForm", "SetWeaponForm", "ProjectileForm", "GetArmorInt", "SetArmorInt",
                    "LeveledListCount", "LeveledListGetNthForm", "LeveledListSetNthForm", "LeveledListNthInt",
                    "LeveledListFind", "LeveledListTrait", "FormIDString", "StringToForm", "SourceModIndex"});
}

}  // namespace condition
