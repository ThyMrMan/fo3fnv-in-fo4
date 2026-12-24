// SourceRecorder, New Vegas only: game events from xNVSE's event manager, and
// each line spoken, begun and ended, from the engine's result-script seam.
//
// Events: NVSEEventManagerInterface::SetNativeEventHandler (references\xNVSE
// PluginAPI.h); a native handler gets the event's arguments as an array, the
// reference first. The names are xNVSE's (EventManager.cpp, EVENT_INFO).
//
// Lines: TESTopicInfo::RunResultScript (0x61F170) runs for every info spoken,
// with 0 when it begins and 1 when it ends. Its call at 0x61F18B runs with the
// speaker known non-null. Only that call is detoured, and to whatever it calls
// now, so plugins that detour the same call (TTW's set) chain with it; a site
// that is no longer a call is reported, not broken.
//
// See: docs/fork/fo4_source_recording_plan.md#gaps

#include "recorder.h"

#include <windows.h>

#include <array>
#include <cstring>
#include <map>
#include <utility>

namespace rec {
namespace {

// ---------------------------------------------------------------------------
// Game events
// ---------------------------------------------------------------------------

using NativeHandler = void (*)(void* thisObj, void* parameters);

// The leading members of NVSEEventManagerInterface.
struct EventManager {
    void* registerEvent;
    void* dispatchEvent;
    void* dispatchEventAlt;
    bool (*SetNativeEventHandler)(const char* name, NativeHandler handler);
};

struct GameEvent {
    const char* name;  // xNVSE's event name
    int args;          // form arguments to write: the reference, then the other form
};

// Who did what to whom: activation and triggers, fights, packages, loading, items, doors, enabling.
// xNVSE 6.4.2 has no oncellattach/oncelldetach; the `cell` and `loaded` lines cover them.
constexpr GameEvent kEvents[] = {
    {"onactivate", 2},     {"ontriggerenter", 2}, {"ontriggerleave", 2}, {"onhit", 2},
    {"ondeath", 2},        {"onmurder", 2},       {"onstartcombat", 2},  {"oncombatend", 2},
    {"onpackagestart", 2}, {"onpackagedone", 2},  {"onpackagechange", 2}, {"onload", 2},
    {"saytodone", 2},      {"onadd", 2},          {"ondrop", 2},         {"onopen", 2},
    {"onclose", 2},        {"onenable", 1},       {"ondisable", 1},
};
constexpr std::size_t kEventCount = sizeof kEvents / sizeof kEvents[0];

// The form ID of argument `index` in xNVSE's argument array, or 0.
std::uint32_t Arg(void* parameters, int index) {
    std::uintptr_t form = 0;
    auto at = reinterpret_cast<std::uintptr_t>(parameters) + index * sizeof(void*);
    return parameters && ReadBytes(at, &form, sizeof form) ? IdOf(form) : 0;
}

// Hits each reference has taken this run (the `onhit` events), by runtime ID.
std::map<std::uint32_t, int> g_hits;

template <std::size_t N>
void Handle(void*, void* parameters) {
    const GameEvent& event = kEvents[N];
    const std::uint32_t ref = Arg(parameters, 0);
    if (std::strcmp(event.name, "onhit") == 0) ++g_hits[ref];
    Emit("ev|%s|%08X|%08X", event.name, ref, event.args > 1 ? Arg(parameters, 1) : 0);
}

template <std::size_t... I>
constexpr std::array<NativeHandler, sizeof...(I)> Handlers(std::index_sequence<I...>) {
    return {&Handle<I>...};
}

constexpr auto kHandlers = Handlers(std::make_index_sequence<kEventCount>{});

// ---------------------------------------------------------------------------
// Lines
// ---------------------------------------------------------------------------

// The call (E8 rel32) in RunResultScript after `mov eax,[ebp+8]; push eax; mov ecx,[ebp-0Ch]`, vanilla 0x61EB60.
constexpr std::uintptr_t kLineSite = 0x61F18B;
constexpr unsigned char kCall = 0xE8;
std::uintptr_t g_lineCall = 0;  // what the call ran before the detour

// The line, with who called RunResult and who called that (RunResult's frame `ebp`: [ebp+4], then [[ebp]+4]).
extern "C" void __cdecl OnLine(std::uintptr_t info, std::uint32_t onEnd, std::uintptr_t speaker, std::uintptr_t frame) {
    std::uintptr_t caller = 0, outer = 0, above = 0;
    ReadBytes(frame + 4, &caller, sizeof caller);
    if (ReadBytes(frame, &above, sizeof above)) ReadBytes(above + 4, &outer, sizeof outer);
    Emit("line|%08X|%08X|%s|%08X,%08X", IdOf(speaker), IdOf(info), onEnd ? "end" : "begin", caller, outer);
    CaseHeard(IdOf(info), onEnd != 0);
}

// Writes the line, then goes on to the call's own target with its argument, `ecx` and return address unchanged.
__declspec(naked) void LineStub() {
    __asm {
        pushad
        pushfd
        push ebp
        push dword ptr [ebp + 0x0C]
        push dword ptr [ebp + 0x08]
        push dword ptr [ebp - 0x0C]
        call OnLine
        add esp, 16
        popfd
        popad
        jmp dword ptr [g_lineCall]
    }
}

}  // namespace

int HitsOn(std::uint32_t ref) {
    const auto found = g_hits.find(ref);
    return found == g_hits.end() ? 0 : found->second;
}

void ListenToEvents(void* eventManager) {
    auto manager = static_cast<EventManager*>(eventManager);
    if (!manager || !manager->SetNativeEventHandler) {
        Emit("fault|no xNVSE event manager");
        return;
    }
    for (std::size_t i = 0; i < kEventCount; ++i)
        if (!manager->SetNativeEventHandler(kEvents[i].name, kHandlers[i])) Emit("fault|event %s", kEvents[i].name);
}

void HookLines() {
    auto site = reinterpret_cast<unsigned char*>(kLineSite);
    unsigned char now[5] = {};
    DWORD old = 0;
    if (!ReadBytes(kLineSite, now, sizeof now) || now[0] != kCall) {
        Emit("fault|line call taken (%02X)", now[0]);
        return;
    }
    std::int32_t rel = 0;
    std::memcpy(&rel, now + 1, sizeof rel);
    g_lineCall = kLineSite + sizeof now + rel;
    if (!VirtualProtect(site, sizeof now, PAGE_EXECUTE_READWRITE, &old)) return;
    rel = static_cast<std::int32_t>(reinterpret_cast<std::uintptr_t>(&LineStub) - (kLineSite + sizeof now));
    std::memcpy(site + 1, &rel, sizeof rel);
    VirtualProtect(site, sizeof now, old, &old);
    FlushInstructionCache(GetCurrentProcess(), site, sizeof now);
}

}  // namespace rec
