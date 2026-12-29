// F3NV: JIP LN's key, control and gamepad button handlers, its main loop callbacks, and xNVSE's reads of the keyboard
// (docs/fork/nvse_script_language.md#input).
//
// Fallout4.exe 1.11.240, F4SE 0.7.9. F4SE runs a permanent task in the game's own loop. Each pass reads the raw state of
// every key a script listens to, as JIP does: FO4's input events do not all reach a listener while a menu is open.
// Scripts name keys by DirectInput scan code; Windows and FO4's control map use virtual keys. The mouse wheel has no state
// to read, so it comes from FO4's events (key 0x800 up, 0x900 down, as in its control map).
// What the game itself hears of a key goes through QueueButton, where a script can keep a key from it or press one.
// Listeners live until the game closes, as JIP's do, except a callback with flag 8, which a load ends.
#include "condition.h"
#include "papyrus_call.h"

#include "f4se/GameInput.h"
#include "f4se/GameMenus.h"
#include "f4se/GameReferences.h"
#include "f4se/GameThreads.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"
#include "f4se_common/BranchTrampoline.h"

#include <xinput.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <map>
#include <mutex>
#include <string>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const UInt32 MOUSE = 0x100, WHEEL_UP = 0x108, WHEEL_DOWN = 0x109, KEYS = 0x10A;  // xNVSE's key codes
const UInt32 UNBOUND = 0xFF, FO4_WHEEL_UP = 0x800, FO4_WHEEL_DOWN = 0x900, PAD_LT = 0x9, PAD_RT = 0xA;
const SInt32 EVERY_CODE = -1;

enum Kind { kKeyDown, kKeyUp, kControlDown, kControlUp, kButtonDown, kButtonUp, kTriggerDown, kTriggerUp, kKinds };
const char *KINDS[kKinds] = {"onkeydown", "onkeyup", "oncontroldown", "oncontrolup", "onbuttondown", "onbuttonup",
                             "ontriggerdown", "ontriggerup"};

// FNV's controls in its own order: FO4's control, and the virtual key of one FO4 does not bind (FNV's default key).
struct Control {
    const char *name;
    UInt32 key;
};
const Control CONTROLS[] = {
    {"Forward"}, {"Back"}, {"StrafeLeft"}, {"StrafeRight"}, {"PrimaryAttack"}, {"Activate"}, {"SecondaryAttack"},
    {"ReadyWeapon"}, {"Sneak"}, {"Run"}, {"ToggleAlwaysRun"}, {"AutoMove"}, {"Jump"}, {"TogglePOV"}, {"Pipboy"},
    {"Wait"}, {"VATS"}, {"Quickkey1"}, {"Quickkey2"}, {"Quickkey3"}, {"Quickkey4"}, {"Quickkey5"}, {"Quickkey6"},
    {"Quickkey7"}, {"Quickkey8"}, {"Quicksave"}, {"Quickload"}, {"", 'Z'},
};
const SInt32 WAIT = 15;
const SInt32 CONTROL_COUNT = SInt32(sizeof(CONTROLS) / sizeof(CONTROLS[0]));

struct Handler {
    SInt32 code;
    UInt32 host;
    std::string script, func;  // `func` alone is the handler: its name has the source function's
};

// A main loop callback. `left` counts down only in its modes; `busy` until the script says it is done.
struct Loop {
    UInt32 host, ref;
    std::string script, func;
    float interval, left;
    UInt32 modes;
    bool busy;
    SInt32 id;
};

enum { kGameMode = 1, kMenuMode = 2, kUntilLoad = 8 };
const float FRAME = 1.0f / 60.0f, MIN_INTERVAL = 0.1f, LONGEST_PASS = 0.25f;  // seconds

std::mutex g_inputLock;
std::vector<Handler> g_handlers[kKinds];
std::vector<Loop> g_loops;
SInt32 g_lastLoop = 0;
std::map<SInt32, bool> g_held[3];  // keys, controls, triggers: their state last pass
UInt32 g_buttons = 0;
std::atomic<int> g_wheelTurns[2];
std::atomic<bool> g_wheelNow[2];

// A key or mouse button in FO4's codes: InputEvent's device, and its virtual key or mouse code.
struct Button {
    UInt32 device, code;
    bool operator<(const Button &other) const {
        return device != other.device ? device < other.device : code < other.code;
    }
};

enum { kOffForPlayer = 1, kOffForScripts = 2, kOff = 3 };  // DisableKey's masks

// What scripts did to a key. `down`: the game last heard it pressed; `pressed`: by us, for `seconds` so far.
struct GameKey {
    UInt8 off = 0;
    bool hold = false, tap = false, pressed = false, down = false;
    float seconds = 0.0f;
};

std::mutex g_gameLock;
std::map<Button, GameKey> g_gameKeys;
UInt8 g_controlsOff[CONTROL_COUNT] = {};

// BSInputEventQueue::AddButtonEvent and its two callers: every key, mouse button, wheel turn and gamepad button.
using AddButtonFn = void (*)(void *queue, UInt32 device, SInt32 deviceId, UInt32 code, float value, float held);
RelocAddr<AddButtonFn> AddButton(0x01673C00);
RelocAddr<uintptr_t> ADD_BUTTON_CALLS[] = {{0x016760DF}, {0x01676205}};

// ---- Key state ----

// The virtual key of DirectInput scan code `code`; 0 for none. The keypad's digits are told from the arrow keys.
UInt32 VirtualKey(UInt32 code) {
    static const UInt8 KEYPAD[] = {VK_NUMPAD7, VK_NUMPAD8, VK_NUMPAD9, VK_SUBTRACT, VK_NUMPAD4, VK_NUMPAD5, VK_NUMPAD6,
                                   VK_ADD, VK_NUMPAD1, VK_NUMPAD2, VK_NUMPAD3, VK_NUMPAD0, VK_DECIMAL};
    if (code >= 0x47 && code < 0x47 + sizeof(KEYPAD)) return KEYPAD[code - 0x47];
    if (code == 0x45) return VK_NUMLOCK;
    if (code == 0xC5) return VK_PAUSE;
    if (code == 0xB7) return VK_SNAPSHOT;
    return MapVirtualKeyA(code & 0x80 ? 0xE000 | (code & 0x7F) : code, MAPVK_VSC_TO_VK_EX);
}

// The DirectInput scan code of virtual key `key`; -1 for none.
SInt32 ScanCode(UInt32 key) {
    for (UInt32 code = 1; code < MOUSE; ++code) {
        if (VirtualKey(code) == key) return SInt32(code);
    }
    return -1;
}

bool HeldKey(UInt32 key) {
    static HWND window = nullptr;
    HWND front = GetForegroundWindow();
    if (front != window) {
        DWORD process = 0;
        GetWindowThreadProcessId(front, &process);
        if (process != GetCurrentProcessId()) return false;
        window = front;
    }
    return key && (GetAsyncKeyState(int(key)) & 0x8000);
}

// Key `code`, as scripts name it, in FO4's codes; UNBOUND for none.
Button ButtonOf(SInt32 code) {
    if (code <= 0 || code >= SInt32(KEYS)) return {InputEvent::kDeviceType_Keyboard, UNBOUND};
    if (code == SInt32(WHEEL_UP)) return {InputEvent::kDeviceType_Mouse, FO4_WHEEL_UP};
    if (code == SInt32(WHEEL_DOWN)) return {InputEvent::kDeviceType_Mouse, FO4_WHEEL_DOWN};
    if (code >= SInt32(MOUSE)) return {InputEvent::kDeviceType_Mouse, UInt32(code) - MOUSE};
    UInt32 key = VirtualKey(code);
    return {InputEvent::kDeviceType_Keyboard, key ? key : UNBOUND};
}

// Whether the player holds `button` down, or turned the wheel that way since the last pass.
bool PlayerHolds(const Button &button) {
    static const UInt8 BUTTONS[] = {VK_LBUTTON, VK_RBUTTON, VK_MBUTTON, VK_XBUTTON1, VK_XBUTTON2};
    if (button.code == UNBOUND) return false;
    if (button.device != InputEvent::kDeviceType_Mouse) return HeldKey(button.code);
    if (button.code == FO4_WHEEL_UP) return g_wheelNow[0];
    if (button.code == FO4_WHEEL_DOWN) return g_wheelNow[1];
    return button.code < sizeof(BUTTONS) && HeldKey(BUTTONS[button.code]);
}

// Whether the game takes `button` as down: held by the player and not switched off, or pressed by a script.
bool GameHolds(const Button &button) {
    bool held = PlayerHolds(button);
    std::lock_guard<std::mutex> hold(g_gameLock);
    auto found = g_gameKeys.find(button);
    if (found == g_gameKeys.end()) return held;
    return found->second.pressed || (held && !(found->second.off & kOffForPlayer));
}

bool KeyDown(SInt32 code) {
    return PlayerHolds(ButtonOf(code));
}

// The gamepad's buttons, XInput's bits, FNV's too; `triggers` its two triggers.
UInt32 PadButtons(bool triggers[2]) {
    using GetStateFn = DWORD(WINAPI *)(DWORD, XINPUT_STATE *);
    static const auto getState = [] {
        HMODULE found = nullptr;
        for (const char *name : {"xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"}) {
            if (!found) found = LoadLibraryA(name);
        }
        return found ? reinterpret_cast<GetStateFn>(GetProcAddress(found, "XInputGetState")) : nullptr;
    }();
    triggers[0] = triggers[1] = false;
    InputDeviceManager *devices = *g_inputDeviceMgr;
    if (!getState || !devices || !devices->IsGamepadEnabled()) return 0;
    for (DWORD pad = 0; pad < XUSER_MAX_COUNT; ++pad) {
        XINPUT_STATE state = {};
        if (getState(pad, &state) != ERROR_SUCCESS) continue;
        triggers[0] = state.Gamepad.bLeftTrigger > XINPUT_GAMEPAD_TRIGGER_THRESHOLD;
        triggers[1] = state.Gamepad.bRightTrigger > XINPUT_GAMEPAD_TRIGGER_THRESHOLD;
        return state.Gamepad.wButtons;
    }
    return 0;
}

// What FO4 binds FNV's `control` to on `device`, in FO4's codes; UNBOUND for nothing.
UInt32 Bound(SInt32 control, UInt32 device) {
    InputManager *map = *g_inputMgr;
    if (control < 0 || control >= CONTROL_COUNT || !map || !map->context[InputManager::kContext_Gameplay]) return UNBOUND;
    if (control == WAIT && device == InputEvent::kDeviceType_Keyboard) return MappedWaitKey();
    const Control &wanted = CONTROLS[control];
    UInt32 key = *wanted.name ? map->GetMappedKey(BSFixedString(wanted.name), device, InputManager::kContext_Gameplay)
                              : UNBOUND;
    return key == UNBOUND && wanted.key && device == InputEvent::kDeviceType_Keyboard ? wanted.key : key;
}

// FO4's mouse binding `key` as a script's key code; -1 for none.
SInt32 MouseCode(UInt32 key) {
    if (key == FO4_WHEEL_UP) return WHEEL_UP;
    if (key == FO4_WHEEL_DOWN) return WHEEL_DOWN;
    return key < WHEEL_UP - MOUSE ? SInt32(MOUSE + key) : -1;
}

// The key and the mouse button FO4 binds FNV's `control` to; UNBOUND for none.
std::array<Button, 2> ButtonsOf(SInt32 control) {
    const UInt32 key = InputEvent::kDeviceType_Keyboard, mouse = InputEvent::kDeviceType_Mouse;
    return {Button{mouse, Bound(control, mouse)}, Button{key, Bound(control, key)}};
}

// Whether FNV's `control` is down as `holds` (PlayerHolds, GameHolds) sees its key and mouse button.
bool ControlDown(SInt32 control, bool (*holds)(const Button &)) {
    for (const Button &bound : ButtonsOf(control)) {
        if (holds(bound)) return true;
    }
    UInt32 button = Bound(control, InputEvent::kDeviceType_Gamepad);
    if (button == UNBOUND) return false;
    bool triggers[2];
    UInt32 buttons = PadButtons(triggers);
    return button == PAD_LT ? triggers[0] : button == PAD_RT ? triggers[1] : (buttons & button) != 0;
}

// ---- What the game hears ----

// In place of AddButton: an event the game is about to hear. One of a key switched off for the player is left out,
// after a release if the game heard its press; one of a key we press is left out.
void QueueButton(void *queue, UInt32 device, SInt32 deviceId, UInt32 code, float value, float held) {
    if (device == InputEvent::kDeviceType_Mouse && value != 0.0f) {
        if (code == FO4_WHEEL_UP) ++g_wheelTurns[0];
        if (code == FO4_WHEEL_DOWN) ++g_wheelTurns[1];
    }
    if (device <= InputEvent::kDeviceType_Mouse) {
        std::lock_guard<std::mutex> hold(g_gameLock);
        GameKey &key = g_gameKeys[{device, code}];
        if (key.pressed) return;
        if (key.off & kOffForPlayer) {
            if (!key.down) return;
            value = 0.0f;
        }
        key.down = value != 0.0f;
    }
    AddButton(queue, device, deviceId, code, value, held);
}

// Press, keep down and let go the keys scripts tap and hold; `passed` seconds after the last time.
void PressKeys(float passed) {
    struct Event {
        Button button;
        float value, held;
    };
    std::vector<Event> events;
    {
        std::lock_guard<std::mutex> hold(g_gameLock);
        for (auto &entry : g_gameKeys) {
            GameKey &key = entry.second;
            bool wanted = (key.hold || key.tap) && !(key.off & kOffForScripts);
            key.tap = false;
            if (!wanted && !key.pressed) continue;
            key.seconds = key.pressed || key.down ? key.seconds + passed : 0.0f;
            key.pressed = key.down = wanted;
            events.push_back({entry.first, wanted ? 1.0f : 0.0f, key.seconds});
            if (!wanted) key.seconds = 0.0f;
        }
    }
    InputDeviceManager *devices = *g_inputDeviceMgr;
    if (!devices || !*g_inputEventTable) return;
    for (const Event &event : events) {
        BSInputDevice *device = devices->keyboardDevice;
        if (event.button.device == InputEvent::kDeviceType_Mouse) device = devices->mouseDevice;
        if (!device) continue;
        AddButton(*g_inputEventTable, event.button.device, SInt32(device->unk008 >> 32), event.button.code, event.value,
                  event.held);
    }
}

// Switch `button` off, or on again, for the player, for scripts' presses or, with no `mask`, for both.
void SwitchKey(const Button &button, bool off, SInt32 mask) {
    if (button.code == UNBOUND) return;
    UInt8 bits = mask ? UInt8(mask & kOff) : UInt8(kOff);
    std::lock_guard<std::mutex> hold(g_gameLock);
    UInt8 &now = g_gameKeys[button].off;
    now = off ? now | bits : now & ~bits;
}

// ---- Each pass ----

struct Heard {
    Handler handler;
    SInt32 code;
};

// Add to `out` the handlers of the keys (`kind` kKeyDown), controls or triggers that changed since the last pass.
template <class IsDown>
void Changes(int kind, IsDown isDown, std::vector<Heard> &out) {
    auto &held = g_held[kind == kKeyDown ? 0 : kind == kControlDown ? 1 : 2];
    std::map<SInt32, bool> now;
    for (int up = 0; up < 2; ++up) {
        for (const Handler &handler : g_handlers[kind + up]) {
            auto seen = now.find(handler.code);
            if (seen == now.end()) seen = now.emplace(handler.code, isDown(handler.code)).first;
            auto before = held.find(handler.code);
            bool was = before != held.end() && before->second;
            if (seen->second != was && seen->second == !up) out.push_back({handler, handler.code});
        }
    }
    held.swap(now);
}

void ButtonChanges(std::vector<Heard> &out) {
    if (g_handlers[kButtonDown].empty() && g_handlers[kButtonUp].empty()) return;
    bool triggers[2];
    UInt32 now = PadButtons(triggers), changed = now ^ g_buttons;
    for (int up = 0; up < 2; ++up) {
        UInt32 bits = changed & (up ? g_buttons : now);
        for (const Handler &handler : g_handlers[kButtonDown + up]) {
            if (bits & UInt32(handler.code)) out.push_back({handler, SInt32(bits & UInt32(handler.code))});
        }
    }
    g_buttons = now;
}

bool TriggerDown(SInt32 right) {
    bool triggers[2];
    PadButtons(triggers);
    return triggers[right & 1];
}

// The callbacks whose turn it is after `passed` seconds in `mode`; one whose reference is gone ends.
std::vector<Loop> DueLoops(float passed, UInt32 mode) {
    std::vector<Loop> due;
    g_loops.erase(std::remove_if(g_loops.begin(), g_loops.end(), [](const Loop &loop) {
        return !LookupFormByID(loop.ref);
    }), g_loops.end());
    for (Loop &loop : g_loops) {
        if (!(loop.modes & mode)) continue;
        loop.left -= passed;
        if (loop.left > 0.0f || loop.busy) continue;
        loop.left = loop.interval;
        loop.busy = true;
        due.push_back(loop);
    }
    return due;
}

bool Listening() {
    if (!g_loops.empty()) return true;
    return std::any_of(std::begin(g_handlers), std::end(g_handlers), [](const auto &list) { return !list.empty(); });
}

bool Loading() {
    static BSFixedString menus[] = {"LoadingMenu", "MainMenu"};
    UI *ui = *g_ui;
    return !ui || ui->IsMenuOpen(menus[0]) || ui->IsMenuOpen(menus[1]);
}

void Pass() {
    using Clock = std::chrono::steady_clock;
    static Clock::time_point last = Clock::now();
    Clock::time_point time = Clock::now();
    float passed = std::min(std::chrono::duration<float>(time - last).count(), LONGEST_PASS);
    last = time;
    NoteCrosshair(Loading());
    for (int way = 0; way < 2; ++way) g_wheelNow[way] = g_wheelTurns[way].exchange(0) > 0;
    if (!Loading()) PressKeys(passed);
    std::vector<Heard> heard;
    std::vector<Loop> due;
    {
        std::lock_guard<std::mutex> hold(g_inputLock);
        if (!Listening() || Loading()) return;
        bool menu = AnyMenuOpen();
        Changes(kKeyDown, KeyDown, heard);
        ButtonChanges(heard);
        Changes(kTriggerDown, TriggerDown, heard);
        if (!menu) Changes(kControlDown, [](SInt32 control) { return ControlDown(control, PlayerHolds); }, heard);
        due = DueLoops(passed, menu ? kMenuMode : kGameMode);
    }
    for (const Heard &one : heard) {
        if (TESForm *host = LookupFormByID(one.handler.host)) {
            CallPolyfill("InputEvent", host, BSFixedString(one.handler.script.c_str()),
                         BSFixedString(one.handler.func.c_str()), one.code);
        }
    }
    for (const Loop &loop : due) {
        TESForm *host = LookupFormByID(loop.host), *ref = LookupFormByID(loop.ref);
        CallPolyfill("LoopEvent", host, BSFixedString(loop.script.c_str()), BSFixedString(loop.func.c_str()), ref,
                     loop.id);
    }
}

class PassTask : public ITaskDelegate {
public:
    void Run() override { Pass(); }
};

// ---- Natives ----

int KindOf(const char *name) {
    for (int kind = 0; name && kind < kKinds; ++kind) {
        if (!_stricmp(name, KINDS[kind])) return kind;
    }
    return -1;
}

// Whether JIP takes `code` for `kind`: a key, one of its 28 controls, a gamepad button mask, or a trigger (1 right).
bool ValidCode(int kind, SInt32 code) {
    if (kind >= kTriggerDown) return code == 0 || code == 1;
    if (kind >= kButtonDown) return code > 0 && code <= 0xFFFF;
    return kind >= kControlDown ? code >= 0 && code < CONTROL_COUNT : code > 0 && code < SInt32(KEYS);
}

// Start (`on`) or stop `func` hearing `code`; a stop with no code stops every one.
bool ListenForInput(StaticFunctionTag *, BSFixedString event, TESForm *host, BSFixedString script, BSFixedString func,
                    bool on, SInt32 code) {
    int kind = KindOf(event.c_str());
    if (kind < 0 || !func.c_str() || (on && (!host || !script.c_str() || !ValidCode(kind, code)))) return false;
    std::lock_guard<std::mutex> hold(g_inputLock);
    auto &list = g_handlers[kind];
    size_t before = list.size();
    list.erase(std::remove_if(list.begin(), list.end(), [&](const Handler &handler) {
        return !_stricmp(handler.func.c_str(), func.c_str()) && (code == EVERY_CODE || handler.code == code);
    }), list.end());
    if (on) list.push_back({code, host->formID, script.c_str(), func.c_str()});
    return on || list.size() != before;
}

// JIP LN SetGameMainLoopCallback: run `func` on `ref` (the player for none) every `frames` frames in `modes`.
void SetMainLoop(StaticFunctionTag *, TESForm *host, BSFixedString script, BSFixedString func, bool on, SInt32 frames,
                 SInt32 modes, TESObjectREFR *ref) {
    PlayerCharacter *player = *g_player;
    if (!func.c_str() || !player) return;
    UInt32 owner = ref ? ref->formID : player->formID;
    std::lock_guard<std::mutex> hold(g_inputLock);
    auto found = std::find_if(g_loops.begin(), g_loops.end(), [&](const Loop &loop) {
        return loop.ref == owner && !_stricmp(loop.func.c_str(), func.c_str());
    });
    if (!on) {
        if (found != g_loops.end()) g_loops.erase(found);
        return;
    }
    if (!host || !script.c_str()) return;
    float interval = std::max(float(std::max<SInt32>(frames, 1)) * FRAME, MIN_INTERVAL);
    if (found == g_loops.end()) {
        g_loops.push_back({0, owner, "", func.c_str(), interval, interval, 0, false, ++g_lastLoop});
        found = g_loops.end() - 1;
    }
    found->host = host->formID;
    found->script = script.c_str();
    found->interval = interval;
    found->modes = UInt32(modes);
}

// Papyrus: the script of callback `id` returned, so its next turn may start.
void LoopDone(StaticFunctionTag *, SInt32 id) {
    std::lock_guard<std::mutex> hold(g_inputLock);
    for (Loop &loop : g_loops) {
        if (loop.id == id) loop.busy = false;
    }
}

bool KeyPressed(StaticFunctionTag *, SInt32 code) {
    return GameHolds(ButtonOf(code));
}

bool ControlPressed(StaticFunctionTag *, SInt32 control) {
    return ControlDown(control, GameHolds);
}

// xNVSE DisableKey (`off`) and EnableKey.
void SwitchOffKey(StaticFunctionTag *, SInt32 code, bool off, SInt32 mask) {
    SwitchKey(ButtonOf(code), off, mask);
}

// xNVSE DisableControl (`off`) and EnableControl: what `control` is bound to now.
void SwitchOffControl(StaticFunctionTag *, SInt32 control, bool off, SInt32 mask) {
    if (control < 0 || control >= CONTROL_COUNT) return;
    for (const Button &button : ButtonsOf(control)) SwitchKey(button, off, mask);
    UInt8 bits = mask ? UInt8(mask & kOff) : UInt8(kOff);
    std::lock_guard<std::mutex> hold(g_gameLock);
    g_controlsOff[control] = off ? g_controlsOff[control] | bits : g_controlsOff[control] & ~bits;
}

bool KeyOff(StaticFunctionTag *, SInt32 code) {
    std::lock_guard<std::mutex> hold(g_gameLock);
    auto found = g_gameKeys.find(ButtonOf(code));
    return found != g_gameKeys.end() && found->second.off;
}

bool ControlOff(StaticFunctionTag *, SInt32 control) {
    std::lock_guard<std::mutex> hold(g_gameLock);
    return control >= 0 && control < CONTROL_COUNT && g_controlsOff[control];
}

void HoldKey(StaticFunctionTag *, SInt32 code, bool down) {
    Button button = ButtonOf(code);
    if (button.code == UNBOUND) return;
    std::lock_guard<std::mutex> hold(g_gameLock);
    g_gameKeys[button].hold = down;
}

// Press `button` for one frame; a key that is already down stays so. Whether there is one.
bool Tap(const Button &button) {
    if (button.code == UNBOUND) return false;
    std::lock_guard<std::mutex> hold(g_gameLock);
    GameKey &key = g_gameKeys[button];
    key.tap = !key.down;
    return true;
}

void TapKey(StaticFunctionTag *, SInt32 code) {
    Tap(ButtonOf(code));
}

// xNVSE TapControl: the mouse button `control` is bound to, or else its key. Whether it has either.
bool TapControl(StaticFunctionTag *, SInt32 control) {
    auto buttons = ButtonsOf(control);
    return Tap(buttons[0]) || Tap(buttons[1]);
}

// xNVSE GetControl and GetAltControl: the key, or mouse button from 0, `control` is bound to; -1 for none.
SInt32 ControlKey(StaticFunctionTag *, SInt32 control, bool mouse) {
    UInt32 key = Bound(control, mouse ? InputEvent::kDeviceType_Mouse : InputEvent::kDeviceType_Keyboard);
    if (key == UNBOUND) return -1;
    if (!mouse) return ScanCode(key);
    SInt32 code = MouseCode(key);
    return code < 0 ? -1 : code - SInt32(MOUSE);
}

}  // namespace

void ListenForKeys(void *taskInterface) {
    static PassTask pass;
    auto *tasks = static_cast<F4SETaskInterface *>(taskInterface);
    if (!tasks || tasks->interfaceVersion < 2) {
        _MESSAGE("no key, control or main loop callbacks");
        return;
    }
    tasks->AddTaskPermanent(&pass);
}

bool HookButtons() {
    bool hooked = true;
    for (auto &site : ADD_BUTTON_CALLS) hooked = hooked && CallsTarget(site.GetUIntPtr(), AddButton.GetUIntPtr());
    for (auto &site : ADD_BUTTON_CALLS) {
        hooked = hooked && g_branchTrampoline.Write5Call(site.GetUIntPtr(), uintptr_t(QueueButton));
    }
    _MESSAGE("keys scripts switch off or press: %s", hooked ? "hooked" : "NOT hooked");
    return hooked;
}

void ResetLoops() {
    std::lock_guard<std::mutex> hold(g_inputLock);
    g_loops.erase(std::remove_if(g_loops.begin(), g_loops.end(), [](const Loop &loop) {
        return (loop.modes & kUntilLoad) != 0;
    }), g_loops.end());
    for (Loop &loop : g_loops) loop.busy = false;
}

void RegisterInput(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction6<StaticFunctionTag, bool, BSFixedString, TESForm *, BSFixedString,
                                             BSFixedString, bool, SInt32>(
        "ListenForInput", EXTENDER_SCRIPT, ListenForInput, vm));
    vm->RegisterFunction(new NativeFunction7<StaticFunctionTag, void, TESForm *, BSFixedString, BSFixedString, bool,
                                             SInt32, SInt32, TESObjectREFR *>(
        "SetMainLoop", EXTENDER_SCRIPT, SetMainLoop, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, SInt32>(
        "LoopDone", EXTENDER_SCRIPT, LoopDone, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, SInt32>(
        "KeyPressed", EXTENDER_SCRIPT, KeyPressed, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, SInt32>(
        "ControlPressed", EXTENDER_SCRIPT, ControlPressed, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, SInt32, bool>(
        "ControlKey", EXTENDER_SCRIPT, ControlKey, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, void, SInt32, bool, SInt32>(
        "SwitchOffKey", EXTENDER_SCRIPT, SwitchOffKey, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, void, SInt32, bool, SInt32>(
        "SwitchOffControl", EXTENDER_SCRIPT, SwitchOffControl, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, SInt32>(
        "KeyOff", EXTENDER_SCRIPT, KeyOff, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, SInt32>(
        "ControlOff", EXTENDER_SCRIPT, ControlOff, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, SInt32, bool>(
        "HoldKey", EXTENDER_SCRIPT, HoldKey, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, SInt32>(
        "TapKey", EXTENDER_SCRIPT, TapKey, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, SInt32>(
        "TapControl", EXTENDER_SCRIPT, TapControl, vm));
    AnyThread(vm, {"ListenForInput", "SetMainLoop", "LoopDone", "KeyPressed", "ControlPressed", "ControlKey",
                   "SwitchOffKey", "SwitchOffControl", "KeyOff", "ControlOff", "HoldKey", "TapKey", "TapControl"});
}

}  // namespace condition
