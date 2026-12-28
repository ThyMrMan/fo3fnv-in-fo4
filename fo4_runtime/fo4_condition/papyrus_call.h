// Starting a script from the DLL: TES4Polyfill's Global functions, which call a listener's own (events.cpp, input.cpp).
#pragma once

#include "f4se/GameForms.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusEvents.h"
#include "f4se/PapyrusVM.h"

namespace condition {

// Start TES4Polyfill.<func>(args...) on its own thread.
template <class... Args>
void CallPolyfill(const char *func, Args... args) {
    if (!*g_gameVM) return;
    VMArray<VMVariable> list;
    auto push = [&list](auto value) {
        VMVariable var;
        var.Set(&value);
        list.Push(&var);
    };
    (push(args), ...);
    VirtualMachine *vm = (*g_gameVM)->m_virtualMachine;
    VMValue packed;
    PackValue(&packed, &list, vm);
    BSFixedString script("TES4Polyfill"), name(func);
    CallGlobalFunctionNoWait_Internal(vm, 0, 0, &script, &name, &packed);
}

}  // namespace condition
