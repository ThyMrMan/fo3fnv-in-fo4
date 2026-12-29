// F3NV: JIP LN's MessageBoxExAlt, a message box whose title, text and buttons a script writes as it runs, and the text
// of a message built the same way (docs/fork/nvse_script_language.md#message-box-buttons, issue #711).
//
// Papyrus shows a Message record's buttons, or a text with none. Fallout4.exe 1.11.240 queues every message box with
// 0x1078F50(manager, title, text, callback, warning type, button texts, modal, once, cancel button), which copies the
// texts; Message.Show passes warning type 0x1A. The callback is counted (+0x08) and deleted through its first virtual;
// its second gets the button pressed, from 0.
#include "condition.h"
#include "papyrus_call.h"

#include "f4se/GameForms.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const SInt32 SCRIPT_BOX = 0x1A;

// The game's BSString and its scrap array of them, as 0x107A9A0 reads them.
struct ButtonText {
    const char *text;
    UInt16 length, size;
    UInt32 pad;
};

struct ButtonTexts {
    void *allocator;
    ButtonText *entries;
    UInt32 capacity, pad14, count, pad1C;
};

// The game's IMessageBoxCallback: starts the script's handler.
class ButtonCallback {
public:
    ButtonCallback(UInt32 host, const char *script, const char *func) : host_(host), script_(script), func_(func) {}
    virtual ~ButtonCallback() {}
    virtual void Pressed(UInt8 button) {
        TESForm *host = LookupFormByID(host_);
        if (host) CallPolyfill("InputEvent", host, BSFixedString(script_.c_str()), BSFixedString(func_.c_str()), SInt32(button));
    }

private:
    volatile UInt32 references_ = 0;  // 08
    UInt32 host_;
    std::string script_, func_;
};

using QueueBoxFn = void (*)(void *manager, const char *title, const char *text, ButtonCallback *callback, SInt32 warning,
                            const ButtonTexts *buttons, bool modal, bool once, SInt32 cancelButton);
RelocAddr<QueueBoxFn> QueueBox(0x1078F50);
RelocPtr<void *> MessageManager(0x30E8B00);

// JIP LN's text: `^title^text|button|button`, title and buttons as wanted; OK without a button.
void ButtonBox(StaticFunctionTag *, BSFixedString asText, TESForm *host, BSFixedString script, BSFixedString func) {
    if (!asText.c_str() || !host || !script.c_str() || !func.c_str() || !*MessageManager) return;
    std::vector<std::string> parts{""};
    for (const char *at = asText.c_str(); *at; ++at) {
        if (*at != '|') parts.back() += *at;
        else parts.emplace_back();
    }
    std::string text = parts.front(), title;
    size_t end = text.size() > 1 && text[0] == '^' ? text.find('^', 1) : std::string::npos;
    if (end != std::string::npos) title = text.substr(1, end - 1), text = text.substr(end + 1);
    std::vector<ButtonText> buttons;
    for (size_t i = 1; i < parts.size(); ++i) {
        UInt16 length = UInt16(parts[i].size());
        if (length) buttons.push_back({parts[i].c_str(), length, UInt16(length + 1), 0});
    }
    if (buttons.empty()) buttons.push_back({"OK", 2, 3, 0});
    ButtonTexts texts{nullptr, buttons.data(), UInt32(buttons.size()), 0, UInt32(buttons.size()), 0};
    QueueBox(*MessageManager, title.c_str(), text.c_str(), new ButtonCallback(host->formID, script.c_str(), func.c_str()),
             SCRIPT_BOX, &texts, true, false, -1);
}

// `value` printed by specifier `spec` (`%g`, `%.0f`); as it is for one that takes a text.
std::string Printed(std::string spec, const char *value) {
    char *end = nullptr;
    double number = std::strtod(value, &end);
    if (end == value || !std::strchr("diuxXfFgG", spec.back()) || spec.size() > 12) return value;
    char made[400];
    if (std::strchr("diuxX", spec.back())) {
        spec.insert(spec.size() - 1, "ll");
        std::snprintf(made, sizeof(made), spec.c_str(), static_cast<long long>(number));
    } else {
        std::snprintf(made, sizeof(made), spec.c_str(), number);
    }
    return made;
}

// xNVSE's text of a message whose format only the running script knows: message_format.py's rules, `count` values.
BSFixedString FormatText(StaticFunctionTag *, BSFixedString format, SInt32 count, BSFixedString a, BSFixedString b,
                         BSFixedString c, BSFixedString d) {
    const char *values[] = {a.c_str(), b.c_str(), c.c_str(), d.c_str()};
    std::string made;
    int used = 0;
    for (const char *at = format.c_str() ? format.c_str() : ""; *at;) {
        const char *end = at + 1;
        if (*at == '%' && *end != '%') {
            end += std::strspn(end, "-+ #0");
            end += std::strspn(end, "0123456789");
            if (*end == '.') ++end, end += std::strspn(end, "0123456789");
        }
        bool plain = *at != '%' || !(*end == '%' || isalpha(static_cast<UInt8>(*end)));
        if (plain) {
            made += *at++;
            continue;
        }
        std::string spec(at, end + 1);
        at = end + 1;
        if (spec == "%%") made += '%';
        else if (spec == "%r" || spec == "%R") made += '\n';
        else if (spec == "%q" || spec == "%Q") made += '"';
        else if (spec == "%e" || spec == "%E") continue;
        else if (used < count && used < 4) made += Printed(spec, values[used] ? values[used] : ""), ++used;
        else made += spec;
    }
    return BSFixedString(made.c_str());
}

}  // namespace

void RegisterMessageBox(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction4<StaticFunctionTag, void, BSFixedString, TESForm *, BSFixedString, BSFixedString>(
        "ButtonBox", EXTENDER_SCRIPT, ButtonBox, vm));
    vm->RegisterFunction(new NativeFunction6<StaticFunctionTag, BSFixedString, BSFixedString, SInt32, BSFixedString,
                                             BSFixedString, BSFixedString, BSFixedString>(
        "FormatText", EXTENDER_SCRIPT, FormatText, vm));
    AnyThread(vm, {"FormatText"});
}

}  // namespace condition
