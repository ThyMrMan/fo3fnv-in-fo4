// F3NV: ShowOff's OnPreActivate, handlers that run before an activation and can stop it
// (docs/fork/nvse_script_language.md#before-activation, issue #711).
//
// Fallout4.exe 1.11.240. Every activation, by a key, a script, a package or an activate parent, is one call of
// 0x5144B0(activated, by whom, object, count, default processing only, from a script, looping). ShowOff asks its
// handlers inside that call; Papyrus cannot answer there. So the function's entry goes to Activate below: when a
// handler wants the activation it answers false, as a blocked reference does, and asks the handlers in turn, highest
// priority first (TES4Polyfill.ActivationEvent, then ActivationAnswered). When none stopped it, F4SE's task makes the
// same call on the game's thread, past the hook. A default-processing-only activation is the script's own, made once
// its OnActivate decided, and is asked about no second time.
#include "condition.h"
#include "papyrus_call.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/GameRTTI.h"
#include "f4se/GameThreads.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"
#include "f4se_common/BranchTrampoline.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const UInt8 ENTRY[] = {0x48, 0x89, 0x5C, 0x24, 0x08};  // mov [rsp+8], rbx
const ULONGLONG PRESSED_AGAIN = 1000;  // ms in which the same activation again is the same key press

using ActivateFn = bool (*)(TESObjectREFR *ref, TESObjectREFR *by, TESForm *object, SInt32 count, bool defaultOnly,
                            bool fromScript, bool looping);
RelocAddr<uintptr_t> ACTIVATE_REF(0x5144B0);
ActivateFn g_activate = nullptr;  // the game's own, past the hook
F4SETaskInterface *g_activateTasks = nullptr;

struct Handler {
    UInt32 host;
    std::string script, func;
    UInt32 filters[2];  // the activated and by whom; 0 for any
    SInt32 going;       // 1 only while nothing stopped it, 0 only once something did, -1 either way
    SInt32 priority;
};

// An activation whose handlers are being asked.
struct Held {
    UInt32 ref, by, object;
    SInt32 count;
    bool fromScript, looping, stopped;
    ULONGLONG began;
    std::vector<Handler> rest;  // the handlers still to ask, the next one last
};

std::mutex g_activationLock;
std::vector<Handler> g_handlers;
std::unordered_map<SInt32, Held> g_held;
std::atomic<bool> g_asks{false};
SInt32 g_lastHeld = 0;

TESObjectREFR *RefOf(UInt32 id) {
    TESForm *form = id ? LookupFormByID(id) : nullptr;
    return form ? DYNAMIC_CAST(form, TESForm, TESObjectREFR) : nullptr;
}

// The activation nothing stopped, on the game's thread.
class GoOnTask : public ITaskDelegate {
public:
    explicit GoOnTask(const Held &held) : held_(held) {}

    void Run() override {
        TESObjectREFR *ref = RefOf(held_.ref);
        TESForm *object = held_.object ? LookupFormByID(held_.object) : nullptr;
        if (ref) g_activate(ref, RefOf(held_.by), object, held_.count, false, held_.fromScript, held_.looping);
    }

private:
    Held held_;
};

// Ask the next handler of activation `id`, whose last one answered `stops`; the activation goes on after the last.
void AskNext(SInt32 id, bool stops) {
    for (;;) {
        Handler next;
        Held held;
        {
            std::lock_guard<std::mutex> hold(g_activationLock);
            auto found = g_held.find(id);
            if (found == g_held.end()) return;
            found->second.stopped |= stops;
            held = found->second;
            if (held.rest.empty()) {
                g_held.erase(found);
            } else {
                next = held.rest.back();
                found->second.rest.pop_back();
            }
        }
        if (held.rest.empty()) {
            if (!held.stopped) g_activateTasks->AddTask(new GoOnTask(held));
            return;
        }
        stops = false;
        TESForm *host = LookupFormByID(next.host), *ref = RefOf(held.ref), *by = RefOf(held.by);
        SInt32 going = held.stopped ? 0 : 1;
        if (!host || !ref || (next.going >= 0 && next.going != going)) continue;
        CallPolyfill("ActivationEvent", host, BSFixedString(next.script.c_str()), BSFixedString(next.func.c_str()), ref, by,
                     going, id);
        return;
    }
}

// Hold the activation if a handler wants it; false when none does.
bool Hold(TESObjectREFR *ref, TESObjectREFR *by, TESForm *object, SInt32 count, bool fromScript, bool looping) {
    Held held{ref->formID, by ? by->formID : 0, object ? object->formID : 0, count, fromScript, looping, false,
              GetTickCount64()};
    SInt32 id;
    {
        std::lock_guard<std::mutex> hold(g_activationLock);
        for (const Handler &handler : g_handlers) {
            if (PassesFilter(handler.filters[0], ref) && PassesFilter(handler.filters[1], by)) held.rest.push_back(handler);
        }
        if (held.rest.empty()) return false;
        for (const auto &other : g_held) {
            const Held &was = other.second;
            if (was.ref == held.ref && was.by == held.by && held.began - was.began < PRESSED_AGAIN) return true;
        }
        std::reverse(held.rest.begin(), held.rest.end());
        std::stable_sort(held.rest.begin(), held.rest.end(),
                         [](const Handler &a, const Handler &b) { return a.priority < b.priority; });
        id = ++g_lastHeld;
        g_held[id] = held;
    }
    AskNext(id, false);
    return true;
}

bool Activate(TESObjectREFR *ref, TESObjectREFR *by, TESForm *object, SInt32 count, bool defaultOnly, bool fromScript,
              bool looping) {
    if (g_asks && ref && !defaultOnly && Hold(ref, by, object, count, fromScript, looping)) return false;
    return g_activate(ref, by, object, count, defaultOnly, fromScript, looping);
}

// Whether `handler` is the one `asked` for; a filter left out of a stop is any.
bool IsAsked(const Handler &handler, const Handler &asked, bool stop) {
    for (int i = 0; i < 2; ++i) {
        if (handler.filters[i] != asked.filters[i] && !(stop && !asked.filters[i])) return false;
    }
    return !_stricmp(handler.func.c_str(), asked.func.c_str()) &&
           (handler.going == asked.going || (stop && asked.going < 0));
}

// Start (`on`) or stop asking `func` of `host`'s `script` before `by` activates `ref`, each a reference, a base, a
// list or none.
bool ListenForActivation(StaticFunctionTag *, TESForm *host, BSFixedString script, BSFixedString func, bool on, TESForm *ref,
                         TESForm *by, SInt32 going, SInt32 priority) {
    if (!func.c_str() || (on && (!host || !script.c_str()))) return false;
    Handler asked{host ? host->formID : 0, script.c_str() ? script.c_str() : "", func.c_str(),
                  {ref ? ref->formID : 0, by ? by->formID : 0}, going, priority};
    std::lock_guard<std::mutex> hold(g_activationLock);
    auto same = [&](const Handler &handler) { return IsAsked(handler, asked, !on); };
    auto found = std::find_if(g_handlers.begin(), g_handlers.end(), same);
    bool known = found != g_handlers.end();
    if (!on) {
        g_handlers.erase(std::remove_if(g_handlers.begin(), g_handlers.end(), same), g_handlers.end());
    } else if (known) {
        *found = asked;
    } else {
        g_handlers.push_back(asked);
    }
    g_asks = !g_handlers.empty();
    return on || known;
}

// A handler of activation `id` is done; `stops` when it stopped the activation.
void ActivationAnswered(StaticFunctionTag *, SInt32 id, bool stops) {
    AskNext(id, stops);
}

}  // namespace

bool HookActivation(void *taskInterface) {
    g_activateTasks = static_cast<F4SETaskInterface *>(taskInterface);
    uintptr_t entry = ACTIVATE_REF.GetUIntPtr();
    bool found = g_activateTasks && !std::memcmp(reinterpret_cast<const void *>(entry), ENTRY, sizeof(ENTRY));
    uintptr_t stub = found ? LoadStub(ENTRY, sizeof(ENTRY), entry + sizeof(ENTRY)) : 0;
    g_activate = reinterpret_cast<ActivateFn>(stub);
    bool hooked = stub && g_branchTrampoline.Write5Branch(entry, uintptr_t(Activate));
    _MESSAGE("handlers before an activation %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (entry not found)");
    return hooked;
}

void ResetActivations() {
    std::lock_guard<std::mutex> hold(g_activationLock);
    g_held.clear();
}

void RegisterActivation(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction8<StaticFunctionTag, bool, TESForm *, BSFixedString, BSFixedString, bool,
                                             TESForm *, TESForm *, SInt32, SInt32>(
        "ListenForActivation", EXTENDER_SCRIPT, ListenForActivation, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, SInt32, bool>(
        "ActivationAnswered", EXTENDER_SCRIPT, ActivationAnswered, vm));
    AnyThread(vm, {"ListenForActivation", "ActivationAnswered"});
}

}  // namespace condition
