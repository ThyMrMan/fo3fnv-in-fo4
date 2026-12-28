// F3NV: xNVSE's SetEventHandler for events no single reference sends (docs/fork/nvse_script_language.md#engine-events),
// and the reference a menu is about (JIP LN GetMenuTargetRef).
//
// Fallout4.exe 1.11.240. The game's own event sources (their getters below), read by one sink each: a Papyrus remote
// event needs a reference to listen to, xNVSE's handlers do not. A sink does nothing while nobody listens to its event.
// Listeners live until the game closes, as xNVSE's do; a match starts TES4Polyfill.EngineEvent, which calls the
// listening script. A sale is an item moving from the player to the vendor's chest while the barter menu is open.
// JIP LN's two crosshair events have no source in the game: input.cpp's pass asks for them each frame. Its fast
// travel event comes from wait_travel.cpp's hook, and JohnnyGuitar's actor value events from HookStatChange below.
#include "condition.h"
#include "papyrus_call.h"

#include "f4se/GameData.h"
#include "f4se/GameForms.h"
#include "f4se/GameEvents.h"
#include "f4se/GameHandle.h"
#include "f4se/GameMenus.h"
#include "f4se/GameRTTI.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const UInt32 PLAYER = 0x14, CAPS = 0xF;
// ContainerMenuBase's containerRef; BarterMenu's vendorChestRef and vendorActor.
const size_t CONTAINER_REF = 0x428, VENDOR_CHEST = 0x470, VENDOR_ACTOR = 0x474;
const SInt32 FNV_CONTAINER = 1008, FNV_BARTER = 1053;

enum Kind { kCombat, kDeath, kHit, kLoad, kMagic, kSell, kCrosshairOn, kCrosshairOff, kFastTravel, kKinds };
const char *KINDS[kKinds] = {"onstartcombat", "ondeath", "onhit", "onload", "onmagiceffecthit", "onsell",
                              "oncrosshairon", "oncrosshairoff", "onfasttravel"};

struct CombatEvent {
    TESObjectREFR *actor, *target;
    UInt32 state;  // 1 in combat
};

struct DeathEvent {
    TESObjectREFR *dying, *killer;
    bool dead;  // false as it starts to die
};

struct HitEvent {
    UInt8 hitData[0xE0];
    TESObjectREFR *target, *cause;  // E0
};

struct LoadedEvent {
    UInt32 ref;
    bool loaded;
};

struct MagicEvent {
    TESObjectREFR *target, *caster;
    UInt32 effect;
};

struct ContainerEvent {
    UInt32 from, to, item;
    SInt32 count;
};

struct Listener {
    UInt32 host;
    std::string script, func;
    UInt32 filters[2];  // 0 for none
    SInt32 type;        // the FNV type code the first form must have (OnCrosshairOn:27); 0 for any

    bool operator==(const Listener &other) const {
        return host == other.host && script == other.script && func == other.func && filters[0] == other.filters[0] &&
               filters[1] == other.filters[1] && type == other.type;
    }
};

std::mutex g_listen;
std::vector<Listener> g_listeners[kKinds];
std::atomic<bool> g_heard[kKinds];
std::unordered_map<UInt32, SInt32> g_sold;  // item -> how many the last sale moved
UInt32 g_vendor = 0;                        // the last sale's vendor

// The event `name` names, without the type code after its colon.
int KindOf(const char *name) {
    const char *colon = name ? strchr(name, ':') : nullptr;
    size_t length = colon ? size_t(colon - name) : name ? strlen(name) : 0;
    for (int kind = 0; length && kind < kKinds; ++kind) {
        if (strlen(KINDS[kind]) == length && !_strnicmp(name, KINDS[kind], length)) return kind;
    }
    return -1;
}

SInt32 TypeOf(const char *name) {
    const char *colon = strchr(name, ':');
    return colon ? atoi(colon + 1) : 0;
}

// ---- Filters ----

bool InList(const BGSListForm *list, const TESForm *form) {
    for (UInt32 i = 0; i < list->forms.count; ++i) {
        if (list->forms.entries[i] == form) return true;
    }
    for (UInt32 i = 0; list->tempForms && i < list->tempForms->count; ++i) {
        if (list->tempForms->entries[i] == form->formID) return true;
    }
    return false;
}

// Whether `list` names magic effect `form` by its family keyword: every FO4 copy of one FNV effect carries it
// (docs/fork/nvse_script_language.md#engine-events).
bool HasListedKeyword(const BGSListForm *list, const TESForm *form) {
    if (form->formType != kFormType_MGEF) return false;
    const auto &words = static_cast<const EffectSetting *>(form)->keywordForm;
    for (UInt32 i = 0; words.keywords && i < words.numKeywords; ++i) {
        if (words.keywords[i] && InList(list, words.keywords[i])) return true;
    }
    return false;
}

// xNVSE's test: the filter is the event's form, that reference's base, or a list with either.
bool Passes(UInt32 filterId, TESForm *form) {
    if (!filterId) return true;
    TESForm *filter = LookupFormByID(filterId);
    if (!filter || !form) return false;
    auto *ref = DYNAMIC_CAST(form, TESForm, TESObjectREFR);
    TESForm *base = ref ? ref->baseForm : nullptr;
    if (filter == form || filter == base) return true;
    auto *list = DYNAMIC_CAST(filter, TESForm, BGSListForm);
    return list && (InList(list, form) || (base && InList(list, base)) || HasListedKeyword(list, form));
}

// ---- Calling the listeners ----

void Call(const Listener &listener, TESForm *first, TESForm *second) {
    TESForm *host = LookupFormByID(listener.host);
    if (!host) return;
    CallPolyfill("EngineEvent", host, BSFixedString(listener.script.c_str()), BSFixedString(listener.func.c_str()),
                 first, second);
}

void Send(Kind kind, TESForm *first, TESForm *second) {
    std::vector<Listener> matched;
    SInt32 type = kind == kCrosshairOn || kind == kCrosshairOff ? FnvFormType(first) : 0;
    {
        std::lock_guard<std::mutex> hold(g_listen);
        for (const Listener &listener : g_listeners[kind]) {
            if (listener.type && listener.type != type) continue;
            if (Passes(listener.filters[0], first) && Passes(listener.filters[1], second)) matched.push_back(listener);
        }
    }
    for (const Listener &listener : matched) Call(listener, first, second);
}

// ---- Actor values ----

using StatChangedFn = void (*)(ActorValueInfo *, Actor *, float, float, Actor *);
// Tells an actor value's own callback of a change (value, actor, old, by how much, who did it), and its one call: every
// setter and modifier of an actor's value goes through there (0xCC9E80), as FNV's go through the call JohnnyGuitar hooks.
RelocAddr<StatChangedFn> TellStatChanged(0x6FDDE0);
RelocAddr<uintptr_t> STAT_CHANGED_CALL(0xCC9FCB);

enum { kExact = 1, kClamped = 2 };  // JohnnyGuitar's flags: no rounding down, the value the actor really has now

struct StatListener {
    UInt32 host, value;
    std::string script, func;
    SInt32 code, flags;  // the FNV actor value code the handler is given
    UInt32 who;          // the player, a filter for everyone else, or 0 for everyone else
};

std::vector<StatListener> g_statListeners;
std::atomic<bool> g_statsHeard;

// JohnnyGuitar's rules: a change shows once the value rounded down differs, the player to the player's handlers only.
void NoteStat(ActorValueInfo *value, Actor *actor, float before, float after) {
    float was = std::floor(before), now = std::floor(after);
    if (was == now) return;
    bool player = actor->formID == PLAYER;
    std::vector<StatListener> matched;
    {
        std::lock_guard<std::mutex> hold(g_listen);
        for (const StatListener &listener : g_statListeners) {
            if (listener.value != value->formID || (listener.who == PLAYER) != player) continue;
            if (player || Passes(listener.who, actor)) matched.push_back(listener);
        }
    }
    for (const StatListener &listener : matched) {
        bool exact = (listener.flags & kExact) != 0;
        float to = after;
        if (listener.flags & kClamped) {
            to = actor->actorValueOwner.GetValue(value);
            if (std::floor(to) == was) continue;
        }
        TESForm *host = LookupFormByID(listener.host), *who = player ? nullptr : actor;
        if (!host) continue;
        CallPolyfill("StatEvent", host, BSFixedString(listener.script.c_str()), BSFixedString(listener.func.c_str()), who,
                     listener.code, exact ? before : was, exact ? to : std::floor(to));
    }
}

void OnStatChanged(ActorValueInfo *value, Actor *actor, float before, float change, Actor *source) {
    TellStatChanged(value, actor, before, change, source);
    if (g_statsHeard && value && actor) NoteStat(value, actor, before, before + change);
}

// ---- The menus ----

// The reference whose handle the open menu `name` has at `offset`; null while it is closed.
TESObjectREFR *MenuRef(const char *name, size_t offset) {
    BSFixedString menuName(name);
    IMenu *menu = *g_ui ? (*g_ui)->GetMenu(menuName) : nullptr;
    if (!menu) return nullptr;
    NiPointer<TESObjectREFR> ref;
    LookupREFRByHandle(*reinterpret_cast<const UInt32 *>(reinterpret_cast<const UInt8 *>(menu) + offset), ref);
    return ref;
}

void NoteSale(const ContainerEvent &event) {
    if (event.from != PLAYER || event.item == CAPS || event.count <= 0) return;
    TESObjectREFR *vendor = MenuRef("BarterMenu", VENDOR_ACTOR), *chest = MenuRef("BarterMenu", VENDOR_CHEST);
    if (!(vendor && event.to == vendor->formID) && !(chest && event.to == chest->formID)) return;
    {
        std::lock_guard<std::mutex> hold(g_listen);
        g_sold[event.item] = event.count;
        g_vendor = vendor ? vendor->formID : chest->formID;
    }
    Send(kSell, LookupFormByID(event.item), LookupFormByID(PLAYER));
}

// ---- The game's events ----

void Heard(const CombatEvent &event) {
    if (event.state == 1) Send(kCombat, event.actor, event.target);
}

void Heard(const DeathEvent &event) {
    if (event.dead) Send(kDeath, event.dying, event.killer);
}

void Heard(const HitEvent &event) {
    Send(kHit, event.target, event.cause);
}

void Heard(const LoadedEvent &event) {
    if (event.loaded) Send(kLoad, LookupFormByID(event.ref), nullptr);
}

void Heard(const MagicEvent &event) {
    Send(kMagic, event.target, LookupFormByID(event.effect));
}

void Heard(const ContainerEvent &event) {
    NoteSale(event);
}

template <class Event, Kind kind>
class Sink : public BSTEventSink<Event> {
public:
    EventResult ReceiveEvent(Event *event, void *) override {
        if (event && g_heard[kind]) Heard(*event);
        return kEvent_Continue;
    }
};

// Join the event source the function at `getter` returns.
template <class Event, Kind kind>
void Join(uintptr_t getter) {
    static Sink<Event, kind> sink;
    RelocAddr<BSTEventDispatcher<Event> *(*)()> source(getter);
    if (!source()->AddEventSink(&sink)) _MESSAGE("no %s events", KINDS[kind]);
}

// ---- Natives ----

Listener Made(const BSFixedString &event, TESForm *host, const BSFixedString &script, const BSFixedString &func,
              TESForm *first, TESForm *second) {
    return {host->formID, script.c_str(), func.c_str(), {first ? first->formID : 0, second ? second->formID : 0},
            TypeOf(event.c_str())};
}

bool ListenForEvent(StaticFunctionTag *, BSFixedString event, TESForm *host, BSFixedString script, BSFixedString func,
                    TESForm *first, TESForm *second) {
    int kind = KindOf(event.c_str());
    if (kind < 0 || !host || !script.c_str() || !func.c_str()) return false;
    Listener made = Made(event, host, script, func, first, second);
    std::lock_guard<std::mutex> hold(g_listen);
    auto &list = g_listeners[kind];
    if (std::find(list.begin(), list.end(), made) == list.end()) list.push_back(made);
    g_heard[kind] = true;
    return true;
}

// Stop what ListenForEvent started; a filter left out stops every filter's.
bool StopListening(StaticFunctionTag *, BSFixedString event, TESForm *host, BSFixedString script, BSFixedString func,
                   TESForm *first, TESForm *second) {
    int kind = KindOf(event.c_str());
    if (kind < 0 || !host || !script.c_str() || !func.c_str()) return false;
    Listener asked = Made(event, host, script, func, first, second);
    std::lock_guard<std::mutex> hold(g_listen);
    auto &list = g_listeners[kind];
    size_t before = list.size();
    list.erase(std::remove_if(list.begin(), list.end(), [&asked](Listener listener) {
        for (int i = 0; i < 2; ++i) {
            if (!asked.filters[i]) listener.filters[i] = 0;
        }
        return listener == asked;
    }), list.end());
    g_heard[kind] = !list.empty();
    return list.size() != before;
}

// Start (`on`) or stop `func` hearing `value` change on `who`: the player, a filter for anyone else, or none.
bool ListenForStat(StaticFunctionTag *, TESForm *host, BSFixedString script, BSFixedString func, bool on, TESForm *value,
                   SInt32 code, SInt32 flags, TESForm *who) {
    if (!value || !func.c_str() || (on && (!host || !script.c_str()))) return false;
    UInt32 whoId = who ? who->formID : 0;
    std::lock_guard<std::mutex> hold(g_listen);
    size_t before = g_statListeners.size();
    g_statListeners.erase(std::remove_if(g_statListeners.begin(), g_statListeners.end(), [&](const StatListener &old) {
        return old.value == value->formID && old.who == whoId && !_stricmp(old.func.c_str(), func.c_str());
    }), g_statListeners.end());
    if (on) g_statListeners.push_back({host->formID, value->formID, script.c_str(), func.c_str(), code, flags, whoId});
    g_statsHeard = !g_statListeners.empty();
    return on || g_statListeners.size() != before;
}

// The container or vendor of the open menu with FNV's id `menu`. A sale's handler runs once the menu has closed, so
// the barter menu's answer is then the vendor of the last sale.
TESObjectREFR *MenuReference(StaticFunctionTag *, SInt32 menu) {
    if (menu == FNV_CONTAINER) return MenuRef("ContainerMenu", CONTAINER_REF);
    if (menu != FNV_BARTER) return nullptr;
    if (TESObjectREFR *vendor = MenuRef("BarterMenu", VENDOR_ACTOR)) return vendor;
    std::lock_guard<std::mutex> hold(g_listen);
    return DYNAMIC_CAST(LookupFormByID(g_vendor), TESForm, TESObjectREFR);
}

SInt32 SoldCount(StaticFunctionTag *, TESForm *item) {
    std::lock_guard<std::mutex> hold(g_listen);
    auto found = item ? g_sold.find(item->formID) : g_sold.end();
    return found == g_sold.end() ? 0 : found->second;
}

}  // namespace

void ListenForEngineEvents() {
    Join<CombatEvent, kCombat>(0x530EE0);
    Join<DeathEvent, kDeath>(0x531490);
    Join<HitEvent, kHit>(0x533FA0);
    Join<LoadedEvent, kLoad>(0x5324D0);
    Join<MagicEvent, kMagic>(0x532330);
    Join<ContainerEvent, kSell>(0x5313C0);
}

bool HookStatChange() {
    bool hooked = CallsTarget(STAT_CHANGED_CALL.GetUIntPtr(), TellStatChanged.GetUIntPtr()) &&
                  g_branchTrampoline.Write5Call(STAT_CHANGED_CALL.GetUIntPtr(), uintptr_t(OnStatChanged));
    _MESSAGE("actor value events %s", hooked ? "hooked" : "not hooked");
    return hooked;
}

void NoteCrosshair(bool loading) {
    static UInt32 last = 0;
    if (!g_heard[kCrosshairOn] && !g_heard[kCrosshairOff]) {
        last = 0;
        return;
    }
    NiPointer<TESObjectREFR> ref;
    if (UInt32 handle = CrosshairHandle()) LookupREFRByHandle(handle, ref);
    UInt32 now = ref ? ref->formID : 0, was = last;
    if (now == was) return;
    last = now;
    if (loading) return;
    TESForm *left = was ? LookupFormByID(was) : nullptr;
    if (left) Send(kCrosshairOff, left, nullptr);
    if (ref) Send(kCrosshairOn, ref, nullptr);
}

void NoteFastTravel(TESObjectREFR *landing) {
    if (g_heard[kFastTravel]) Send(kFastTravel, landing, nullptr);
}

void RegisterEngineEvents(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction6<StaticFunctionTag, bool, BSFixedString, TESForm *, BSFixedString,
                                             BSFixedString, TESForm *, TESForm *>(
        "ListenForEvent", EXTENDER_SCRIPT, ListenForEvent, vm));
    vm->RegisterFunction(new NativeFunction6<StaticFunctionTag, bool, BSFixedString, TESForm *, BSFixedString,
                                             BSFixedString, TESForm *, TESForm *>(
        "StopListening", EXTENDER_SCRIPT, StopListening, vm));
    vm->RegisterFunction(new NativeFunction8<StaticFunctionTag, bool, TESForm *, BSFixedString, BSFixedString, bool,
                                             TESForm *, SInt32, SInt32, TESForm *>(
        "ListenForStat", EXTENDER_SCRIPT, ListenForStat, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, TESObjectREFR *, SInt32>(
        "MenuReference", EXTENDER_SCRIPT, MenuReference, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, SInt32, TESForm *>(
        "SoldCount", EXTENDER_SCRIPT, SoldCount, vm));
    AnyThread(vm, {"ListenForEvent", "StopListening", "ListenForStat", "SoldCount"});
}

}  // namespace condition
