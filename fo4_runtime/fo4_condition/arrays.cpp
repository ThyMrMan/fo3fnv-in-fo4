// F3NV_Arrays: an array inside another, by reference (docs/fork/nvse_script_language.md#nested-arrays, issue #710).
//
// F4SE's Utility.VarToVarArray and VarArrayToVar unpack the array into a C++ vector and allocate a new one, so what a
// script writes into an inner array is lost. A VMValue holding an array shares it when copied (VMValue::Set counts the
// reference), so these pass the value itself.
#include "condition.h"

#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"

// A Var[] as the value that holds it; None is a null array.
struct SharedArray {
    VMValue value;
};

template <>
UInt64 GetTypeID<SharedArray>(VirtualMachine *) {
    return VMValue::kType_VariableArray;
}

template <>
void UnpackValue<SharedArray>(SharedArray *dst, VMValue *src) {
    if (src->type.value == VMValue::kType_VariableArray)
        dst->value = *src;
    else
        dst->value.SetNone();
}

template <>
void PackValue<SharedArray>(VMValue *dst, SharedArray *src, VirtualMachine *) {
    if (src->value.type.value == VMValue::kType_VariableArray) {
        *dst = src->value;
        return;
    }
    dst->SetNone();
    dst->type.value = VMValue::kType_VariableArray;
}

namespace condition {

namespace {

const char *ARRAYS_SCRIPT = "F3NV_Arrays";

// Papyrus: the array `holder` holds, not a copy; None when it holds none.
SharedArray ArrayOf(StaticFunctionTag *, VMVariable holder) {
    SharedArray held;
    UnpackValue(&held, &holder.GetValue());
    return held;
}

// Papyrus: a Var holding `list` itself; None for a null array.
VMVariable VarOf(StaticFunctionTag *, SharedArray list) {
    VMVariable holder;
    if (list.value.type.value == VMValue::kType_VariableArray && list.value.data.arr) holder.Set(&list);
    return holder;
}

}  // namespace

void RegisterArrays(VirtualMachine *vm) {
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, SharedArray, VMVariable>("ArrayOf", ARRAYS_SCRIPT, ArrayOf, vm));
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, VMVariable, SharedArray>("VarOf", ARRAYS_SCRIPT, VarOf, vm));
    for (const char *name : {"ArrayOf", "VarOf"})
        vm->SetFunctionFlags(ARRAYS_SCRIPT, name, IFunction::kFunctionFlag_NoWait);
}

}  // namespace condition
