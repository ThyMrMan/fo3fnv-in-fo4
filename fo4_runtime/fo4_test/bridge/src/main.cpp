// F3NVTest -- the test instance's control channel. Test-only, never shipped.
//
// A named pipe (F3NV_TEST_PIPE, default \\.\pipe\f3nv_test) speaking the same
// JSON-line protocol as tools/live/game_bridge.py's Bridge client:
//   {"id":1,"cmd":"console","args":{"command":"coc QASmoke","ref":"00000014"}}
//   -> {"id":1,"ok":true,"result":{"output":"..."}}
// Every game call runs on the main thread through F4SE's task queue.
// See: docs/fork/fo4_story_tests.md#instance

#include "json.h"
#include "telemetry.h"

#include <windows.h>

#include <atomic>
#include <cstdlib>
#include <format>
#include <future>
#include <iterator>
#include <sstream>
#include <memory>
#include <mutex>
#include <thread>
#include <unordered_map>

using JValue = tesruntime::Json;

namespace
{
    constexpr DWORD kMainThreadWaitMs = 20000;
    // Saves loaded since launch (F4SE's kPostLoadGame): `load` waits for it to rise, as a load in the same
    // cell may pass without a loading menu the status polls catch.
    std::atomic<int> g_loads{ 0 };

    std::string PipeName()
    {
        char buf[256] = {};
        const DWORD n = GetEnvironmentVariableA("F3NV_TEST_PIPE", buf, sizeof(buf));
        return n && n < sizeof(buf) ? std::string(buf) : std::string(R"(\\.\pipe\f3nv_test)");
    }

    // Runs `fn` on the main thread, or on the UI thread when `ui` (anything touching a menu's
    // Flash: Scaleform's heap is the UI thread's, and main-thread calls corrupted it), and returns
    // what it returned, or null when it did not finish in time. `fn` owns everything it touches: a
    // late task (a `coc` holds the main thread through the load) must not write to this stack.
    std::optional<JValue> OnMain(std::function<JValue()> fn, bool ui = false)
    {
        auto done = std::make_shared<std::promise<JValue>>();
        auto future = done->get_future();
        auto task = [fn = std::move(fn), done]() { done->set_value(fn()); };
        if (ui)
            F4SE::GetTaskInterface()->AddUITask(std::move(task));
        else
            F4SE::GetTaskInterface()->AddTask(std::move(task));
        if (future.wait_for(std::chrono::milliseconds(kMainThreadWaitMs)) != std::future_status::ready)
            return std::nullopt;
        return future.get();
    }

    std::string Hex(std::uint32_t id)
    {
        char buf[16];
        std::snprintf(buf, sizeof(buf), "%08X", id);
        return buf;
    }

    // The `ref` argument's FormID (a number, or hex text), or 0.
    std::uint32_t RefArg(const JValue& args)
    {
        const JValue& ref = args["ref"];
        if (ref.isString())
            return static_cast<std::uint32_t>(std::strtoul(ref.asString().c_str(), nullptr, 16));
        return ref.isNumber() ? ref.asU32() : 0;
    }

    // Compiles and runs one console line as the console does; the text it printed.
    // Command handlers print only in console mode, a thread-local flag the
    // console menu sets around each line, so this sets it too. The log drops
    // new text once it holds 0xFFFE characters, so it is emptied first.
    std::string RunConsole(const std::string& command, RE::TESObjectREFR* ref)
    {
        auto* log = RE::ConsoleLog::GetSingleton();
        if (log)
            log->buffer.Set("", 0);
        auto* factory = RE::ConcreteFormFactory<RE::Script>::GetFormFactory();
        auto* script = factory ? factory->Create() : nullptr;
        if (!script)
            return "ERROR no Script form factory";
        script->SetText(command);
        auto* tls = RE::TLS::GetSingleton();
        const bool wasConsole = tls->consoleMode;
        tls->consoleMode = true;
        RE::ScriptCompiler compiler;
        script->CompileAndRun(&compiler, RE::COMPILER_NAME::kSystemWindow, ref);
        tls->consoleMode = wasConsole;
        delete script;
        return log && log->buffer.c_str() ? std::string(log->buffer.c_str()) : std::string();
    }

    // MessageBoxMenu::currentMessage on 1.11 (CommonLibF4's header has the older 0xE8).
    constexpr std::uintptr_t kCurrentMessage = 0xF0;

    // A button label as the case names it: no leading `$` (the translation key's mark).
    std::string Plain(const char* label)
    {
        return std::string(label && *label == '$' ? label + 1 : label ? label : "");
    }

    // A Flash number (int, uint or number) as an int; `fallback` when it is not one.
    int AsInt(const Scaleform::GFx::Value& value, int fallback)
    {
        return value.IsInt()      ? value.GetInt()
               : value.IsUInt()   ? static_cast<int>(value.GetUInt())
               : value.IsNumber() ? static_cast<int>(value.GetNumber())
                                  : fallback;
    }

    // Whether a message box label is blank: the engine blanks (" ") a button whose
    // conditions fail, and the movie's list leaves it out.
    bool Blank(const std::string& label)
    {
        return label.find_first_not_of(" \t") == std::string::npos;
    }

    // Selects the open message box's button labeled `text` (any case) in its movie's button
    // list; the caller presses Enter, as a player does. Calling the code-side press directly
    // left the movie mid-press, and it dismissed the next box at once.
    // Its shown labels (blank ones left out, as the list holds only those) and the list's
    // selection read back, or an "error".
    JValue SelectButton(const std::string& text)
    {
        JValue out = JValue::Object();
        auto* ui = RE::UI::GetSingleton();
        auto menu = ui ? ui->GetMenu("MessageBoxMenu") : nullptr;
        auto* message = menu ? *reinterpret_cast<RE::MessageBoxData**>(
                                   reinterpret_cast<std::uintptr_t>(menu.get()) + kCurrentMessage)
                             : nullptr;
        if (!message) {
            out.set("error", JValue(std::string("E_NOMENU no message box open")));
            return out;
        }
        out.set("body", JValue(Plain(message->bodyText.c_str())));
        JValue labels = JValue::Array();
        int pick = -1, shown = 0;
        for (std::uint32_t i = 0; i < message->buttonText.size(); ++i) {
            const std::string label = Plain(message->buttonText[i].c_str());
            if (Blank(label))
                continue;
            labels.push(JValue(label));
            if (pick < 0 && _stricmp(label.c_str(), text.c_str()) == 0)
                pick = shown;
            ++shown;
        }
        out.set("buttons", labels);
        if (pick < 0) {
            out.set("error", JValue("E_NOBUTTON no button " + text + " in " + labels.dump()));
            return out;
        }
        Scaleform::GFx::Value list;
        if (!menu->menuObj.GetMember("List_mc", &list) || !list.IsObject()) {
            out.set("error", JValue(std::string("E_FLASH the message box movie has no List_mc")));
            return out;
        }
        list.SetMember("selectedIndex", Scaleform::GFx::Value(static_cast<std::int32_t>(pick)));
        Scaleform::GFx::Value selected;
        list.GetMember("selectedIndex", &selected);
        out.set("wanted", JValue(pick));
        out.set("selected", JValue(AsInt(selected, -1)));
        return out;
    }

    // UIMessageQueue::AddMessage on 1.11 (CommonLibF4 lists the ID for next-gen only).
    constexpr std::uint64_t kAddMessage = 2284929;

    // Each menu's Done: the code function its Done button calls (its Flash's BGSCodeObj.<name>()).
    std::optional<std::string> DoneFunction(const std::string& name)
    {
        if (name == "LooksMenu")
            return "ConfirmAndCloseMenu";
        if (name == "SPECIALMenu")
            return "tryCloseMenu";
        return std::nullopt;
    }

    // Why the open menu's Done button is greyed out, as its Flash greys it (SPECIALMenu: points
    // left to spend, or no name); "" when it is not.
    std::string DoneBlocked(const RE::IMenu& menu)
    {
        Scaleform::GFx::Value left, list, entries, first, text;
        if (menu.menuObj.GetMember("pointsRemaining", &left) && AsInt(left, 0) != 0)
            return std::to_string(AsInt(left, 0)) + " SPECIAL points left to spend";
        const bool named = !menu.menuObj.GetMember("List_mc", &list) || !list.GetMember("entryList", &entries) ||
                           !entries.GetElement(0, &first) || !first.GetMember("text", &text) || !text.IsString() ||
                           std::string(text.GetString()).find_first_not_of(' ') != std::string::npos;
        return named ? "" : "no name";
    }

    // Runs the open menu `name`'s code function `function` by name, as its Flash does
    // (BGSCodeObj.<function>()): {"result": its answer when boolean}; an "error" when the menu is
    // not open or has no such function.
    JValue CallMenu(const std::string& name, const std::string& function)
    {
        JValue out = JValue::Object();
        auto* ui = RE::UI::GetSingleton();
        auto menu = ui ? ui->GetMenu(RE::BSFixedString(name)) : nullptr;
        if (!menu) {
            out.set("error", JValue("E_NOMENU " + name + " is not open"));
            return out;
        }
        Scaleform::GFx::Value code, answer;
        if (!menu->menuObj.GetMember("BGSCodeObj", &code) || !code.IsObject() ||
            !code.Invoke(function.c_str(), &answer)) {
            out.set("error", JValue("E_NOFUNC " + name + " has no code function " + function));
            return out;
        }
        if (answer.IsBoolean())
            out.set("result", JValue(answer.GetBoolean()));
        return out;
    }

    // A case's word as a Flash argument: an int when it is one, else a string (kept alive by `word`).
    Scaleform::GFx::Value FlashArg(const std::string& word)
    {
        char* end = nullptr;
        const long n = std::strtol(word.c_str(), &end, 10);
        return !word.empty() && *end == '\0' ? Scaleform::GFx::Value(static_cast<std::int32_t>(n))
                                             : Scaleform::GFx::Value(word.c_str());
    }

    // A Flash value as JSON: a boolean, number or string, and arrays and plain objects `depth` levels down
    // (a menu's option list); null for anything else.
    JValue FromFlash(const Scaleform::GFx::Value& value, int depth = 2)
    {
        if (value.IsBoolean())
            return JValue(value.GetBoolean());
        if (value.IsString())
            return JValue(std::string(value.GetString()));
        if (value.IsNumber())
            return JValue(value.GetNumber());
        if (value.IsInt() || value.IsUInt())
            return JValue(AsInt(value, 0));
        if (depth > 0 && value.IsArray()) {
            JValue items = JValue::Array();
            Scaleform::GFx::Value item;
            for (std::uint32_t i = 0; i < value.GetArraySize(); ++i)
                items.push(value.GetElement(i, &item) ? FromFlash(item, depth - 1) : JValue());
            return items;
        }
        if (depth > 0 && value.IsObject() && !value.IsDisplayObject()) {
            JValue fields = JValue::Object();
            value.VisitMembers([&](const char* name, const Scaleform::GFx::Value& member) {
                fields.set(name, FromFlash(member, depth - 1));
            });
            return fields;
        }
        return JValue();
    }

    // One step of an `invoke` path from `owner`: its member `part`, or, for a number, its display
    // child of that name, else at that index (a list's rows are text fields named "0", "1"...).
    bool Step(Scaleform::GFx::Value& owner, const std::string& part, Scaleform::GFx::Value& next)
    {
        if (part.find_first_not_of("0123456789") != std::string::npos)
            return owner.GetMember(part, &next) && next.IsObject();
        const Scaleform::GFx::Value name(part.c_str()), at(static_cast<std::int32_t>(std::stoi(part)));
        return (owner.Invoke("getChildByName", &next, &name, 1) && next.IsObject()) ||
               (owner.Invoke("getChildAt", &next, &at, 1) && next.IsObject());
    }

    // `invoke` text "<menu> <path>[()] [args...]": on the open menu's movie object, calls the public
    // Flash method at the dotted `path` (with "()" or int/string args), as its own buttons do;
    // "<path>=<value>" sets that member; a bare path reads it. {"result": the answer or value}; an
    // "error" when the menu is not open or the path does not resolve.
    JValue InvokeMenu(const std::string& text)
    {
        JValue out = JValue::Object();
        std::istringstream in(text);
        std::string name, path;
        in >> name >> path;
        const std::vector<std::string> words{ std::istream_iterator<std::string>(in), {} };
        auto* ui = RE::UI::GetSingleton();
        auto menu = ui && !name.empty() ? ui->GetMenu(RE::BSFixedString(name)) : nullptr;
        if (!menu) {
            out.set("error", JValue("E_NOMENU " + name + " is not open"));
            return out;
        }
        const auto eq = path.find('=');
        const std::string value = eq == std::string::npos ? "" : path.substr(eq + 1);
        std::string target = path.substr(0, eq);
        const bool parens = target.size() > 2 && target.compare(target.size() - 2, 2, "()") == 0;
        if (parens)
            target.resize(target.size() - 2);
        const char* mode = eq != std::string::npos ? "set " : parens || !words.empty() ? "call " : "read ";
        Scaleform::GFx::Value owner = menu->menuObj, answer;
        std::istringstream parts(target);
        std::string member;
        for (std::string part; std::getline(parts, part, '.'); member = part) {
            Scaleform::GFx::Value next;
            if (!member.empty() && !Step(owner, member, next)) {
                out.set("error", JValue("E_NOPATH " + name + " has no object " + member + " in " + target));
                return out;
            }
            if (!member.empty())
                owner = next;
        }
        std::vector<Scaleform::GFx::Value> args;
        for (const auto& word : words)
            args.push_back(FlashArg(word));
        const bool ok = *mode == 's'   ? owner.SetMember(member, FlashArg(value)) && owner.GetMember(member, &answer)
                        : *mode == 'c' ? owner.Invoke(member.c_str(), &answer, args.data(), args.size())
                                       : owner.GetMember(member, &answer);
        if (!ok) {
            out.set("error", JValue("E_NOPATH " + name + " could not " + mode + target));
            return out;
        }
        out.set("result", FromFlash(answer));
        return out;
    }

    // `call` text "<menu> <function>": CallMenu.
    JValue CallMenuText(const std::string& text)
    {
        const auto space = text.rfind(' ');
        if (space == std::string::npos) {
            JValue out = JValue::Object();
            out.set("error", JValue("E_ARGS call needs \"<menu> <function>\", got \"" + text + "\""));
            return out;
        }
        return CallMenu(text.substr(0, space), text.substr(space + 1));
    }

    // Closes the open menu `name` as its Done does: its own Done function ("done": its name),
    // which answers false while the menu is busy (LooksMenu loading the edited actor's face:
    // "E_BUSY"); E_DISABLED while its Done button is greyed out; a menu without one gets a hide
    // message. An "error" when not open.
    JValue CloseMenu(const std::string& name)
    {
        JValue out = JValue::Object();
        auto* ui = RE::UI::GetSingleton();
        auto menu = ui ? ui->GetMenu(RE::BSFixedString(name)) : nullptr;
        if (!menu) {
            out.set("error", JValue("E_NOMENU " + name + " is not open"));
            return out;
        }
        if (const auto done = DoneFunction(name)) {
            const auto blocked = DoneBlocked(*menu);
            auto called = blocked.empty() ? CallMenu(name, *done) : JValue::Object();
            if (!blocked.empty())
                out.set("error", JValue("E_DISABLED " + name + "'s Done is greyed out: " + blocked));
            else if (called.has("error"))
                out.set("error", called["error"]);
            else if (called.has("result") && !called["result"].asBool())
                out.set("error", JValue("E_BUSY " + name + "'s Done put up nothing (busy)"));
            else
                out.set("done", JValue(*done));
            return out;
        }
        static REL::Relocation<void (*)(RE::UIMessageQueue*, const RE::BSFixedString&, RE::UI_MESSAGE_TYPE)>
            add{ REL::ID(kAddMessage) };
        add(RE::UIMessageQueue::GetSingleton(), RE::BSFixedString(name), RE::UI_MESSAGE_TYPE::kHide);
        out.set("closed", JValue(name));
        return out;
    }

    JValue OpenMenus()
    {
        JValue menus = JValue::Array();
        auto* ui = RE::UI::GetSingleton();
        if (!ui)
            return menus;
        for (const auto& menu : ui->menuStack) {
            if (menu)
                menus.push(JValue(std::string(menu->menuName.c_str())));
        }
        return menus;
    }

    // `form` text "<plugin> <object id hex>": the record's runtime FormID wherever the plugin
    // loads (a light plugin's id is its own 0x000-0xFFF), and its form type; E_NOFORM when absent.
    JValue FormOf(const std::string& text)
    {
        JValue out = JValue::Object();
        const auto space = text.rfind(' ');
        auto* data = RE::TESDataHandler::GetSingleton();
        auto* form = space == std::string::npos || !data
                         ? nullptr
                         : data->LookupForm(static_cast<std::uint32_t>(std::stoul(text.substr(space + 1), nullptr, 16)),
                                            text.substr(0, space));
        if (!form) {
            out.set("error", JValue("E_NOFORM no form " + text));
            return out;
        }
        out.set("form", JValue(Hex(form->GetFormID())));
        out.set("type", JValue(std::string(form->GetFormTypeString())));
        return out;
    }

    // ---- `condition`: a condition function's value, for the ones the console cannot run.
    // Some condition functions have no console handler (SCRIPT_FUNCTION::executeFunction null in
    // 1.11.240: IsPlayerRadioOn, GetPlayerRadioFrequency, IsPlayerListening), so the console prints
    // nothing for them. Their conditionFunction is what a CTDA runs: the subject in the params'
    // actionRef, the first parameter in the 2nd argument register and the second in the 3rd, each
    // as its 32 raw bits (a float's bits, an int) or a form pointer (read at 0x14059cbc0 GetStageDone,
    // 0x1405addd0 IsPlayerListening). See: docs/fork/fo4_story_tests.md#cases

    // The form a whole word of hex digits or else an EditorID names, or null. Half a word is no FormID:
    // "FNV_Quest" read as 0xF is a bottle cap, and a condition function handed that for a quest crashes.
    RE::TESForm* FormNamed(const std::string& word)
    {
        char* end = nullptr;
        const auto id = static_cast<std::uint32_t>(std::strtoul(word.c_str(), &end, 16));
        return end != word.c_str() && !*end ? RE::TESForm::GetFormByID(id) : RE::TESForm::GetFormByEditorID(word);
    }

    // A reference named "player" or by FormID hex, or null.
    RE::TESObjectREFR* RefNamed(const std::string& name)
    {
        if (_stricmp(name.c_str(), "player") == 0)
            return RE::PlayerCharacter::GetSingleton();
        auto* form = FormNamed(name);
        return form ? form->As<RE::TESObjectREFR>() : nullptr;
    }

    // Parameter `word` as the condition function takes one of type `type`: int, float bits, or a form.
    void* ConditionParam(const std::string& word, RE::SCRIPT_PARAM_TYPE type)
    {
        if (type == RE::SCRIPT_PARAM_TYPE::kInt)
            return reinterpret_cast<void*>(static_cast<std::uintptr_t>(std::strtol(word.c_str(), nullptr, 10)));
        if (type == RE::SCRIPT_PARAM_TYPE::kFloat) {
            const float value = std::strtof(word.c_str(), nullptr);
            std::uint32_t bits = 0;
            std::memcpy(&bits, &value, sizeof(bits));
            return reinterpret_cast<void*>(static_cast<std::uintptr_t>(bits));
        }
        if (_stricmp(word.c_str(), "player") == 0)
            return RE::PlayerCharacter::GetSingleton();
        auto* form = FormNamed(word);
        return type == RE::SCRIPT_PARAM_TYPE::kQuest && form ? form->As<RE::TESQuest>() : form;
    }

    // `condition` text "[<subject>.]<Function> [<param> [<param>]]" (subject "player" or FormID hex; a form
    // parameter by FormID hex): {"value"}, the function's value as a condition reads it; E_NOFUNC when no
    // condition function has that name, E_NOFORM when the subject or a form parameter is missing.
    JValue Condition(const std::string& text)
    {
        JValue out = JValue::Object();
        std::istringstream words(text);
        std::string head, word;
        words >> head;
        const auto dot = head.find('.');
        const std::string name = dot == std::string::npos ? head : head.substr(dot + 1);
        RE::TESObjectREFR* subject = dot == std::string::npos ? nullptr : RefNamed(head.substr(0, dot));
        if (dot != std::string::npos && !subject) {
            out.set("error", JValue("E_NOFORM no reference " + head.substr(0, dot)));
            return out;
        }
        const auto* function = RE::SCRIPT_FUNCTION::LocateScriptCommand(name);
        if (!function || !function->conditionFunction) {
            out.set("error", JValue("E_NOFUNC no condition function " + name));
            return out;
        }
        void* params[2] = { nullptr, nullptr };
        for (std::uint16_t i = 0; i < 2 && i < function->paramCount && words >> word; ++i) {
            params[i] = ConditionParam(word, function->parameters[i].paramType.get());
            if (!params[i] && function->parameters[i].paramType.get() != RE::SCRIPT_PARAM_TYPE::kInt) {
                out.set("error", JValue("E_NOFORM no form " + word));
                return out;
            }
        }
        RE::ConditionCheckParams data;
        data.actionRef = subject;
        float value = 0.0F;
        function->conditionFunction(data, params[0], params[1], value);
        out.set("value", JValue(static_cast<double>(value)));
        return out;
    }

    // [x, y, z] as a JSON array.
    JValue Point(const RE::NiPoint3& p)
    {
        JValue out = JValue::Array();
        for (const float v : { p.x, p.y, p.z }) {
            out.push(JValue(static_cast<double>(v)));
        }
        return out;
    }

    // A trigger's box or shape: ExtraPrimitive (BSExtraData, then its BGSPrimitive*), or null.
    const RE::BGSPrimitive* PrimitiveOf(const RE::TESObjectREFR* ref)
    {
        const auto* extra = ref->extraList ? ref->extraList->GetByType(RE::EXTRA_DATA_TYPE::kPrimitive) : nullptr;
        return extra ? *reinterpret_cast<RE::BGSPrimitive* const*>(reinterpret_cast<const std::byte*>(extra) +
                                                                   sizeof(RE::BSExtraData))
                     : nullptr;
    }

    // `where` text "<FormID hex>", or "" for the player: the reference's position, its heading
    // (z angle, degrees), its bounds (min, max: unrotated, around its position; a trigger's box radii,
    // else the object's own bounds),
    // whether its 3D is loaded, and its cell; E_NOFORM when not a reference.
    JValue Where(const std::string& text)
    {
        JValue out = JValue::Object();
        RE::TESObjectREFR* ref = text.empty() ? RE::PlayerCharacter::GetSingleton() : nullptr;
        if (!text.empty()) {
            auto* form = RE::TESForm::GetFormByID(static_cast<std::uint32_t>(std::stoul(text, nullptr, 16)));
            ref = form ? form->As<RE::TESObjectREFR>() : nullptr;
        }
        if (!ref) {
            out.set("error", JValue("E_NOFORM no reference " + text));
            return out;
        }
        const auto pos = ref->GetPosition();
        out.set("x", JValue(static_cast<double>(pos.x)));
        out.set("y", JValue(static_cast<double>(pos.y)));
        out.set("z", JValue(static_cast<double>(pos.z)));
        out.set("angle", JValue(static_cast<double>(ref->data.angle.z) * 57.29577951308232));
        const auto* primitive = PrimitiveOf(ref);
        const RE::NiPoint3 radii = primitive ? primitive->radii : RE::NiPoint3{};
        out.set("primitive", JValue(primitive ? static_cast<double>(primitive->type.underlying()) : 0.0));
        out.set("min", Point(primitive ? RE::NiPoint3{ -radii.x, -radii.y, -radii.z } : ref->GetBoundMin()));
        out.set("max", Point(primitive ? radii : ref->GetBoundMax()));
        auto* root = ref->Get3D();
        out.set("loaded", JValue(root != nullptr));
        // Live 3D skeleton bone positions (Fallout 4 human + generic names, world.translate): a sitting,
        // sleeping or unconscious actor's standing OBND misses its horizontal body on a bed (D93 / #85).
        if (auto* actor = ref->As<RE::Actor>(); actor && root) {
            JValue aim = JValue::Array();
            bool hasAim = false;
            for (const char* bone : { "HEAD", "Chest", "SPINE2", "Pelvis", "COM", "NPC Head [Head]" }) {
                if (auto* node = root->GetObjectByName(bone)) {
                    aim.push(Point(node->world.translate));
                    hasAim = true;
                }
            }
            if (hasAim)
                out.set("aim", std::move(aim));
        }
        auto* cell = ref->GetParentCell();
        out.set("cell", JValue(cell ? Hex(cell->GetFormID()) : std::string()));
        return out;
    }

    // The save list entry named `name` (no `.fos`, any case), or null.
    RE::BGSSaveLoadFileEntry* SaveEntry(RE::BGSSaveLoadManager* mgr, const std::string& name)
    {
        for (auto* entry : mgr->saveGameList) {
            std::string file = entry && entry->fileName ? entry->fileName : "";
            if (const auto dot = file.rfind('.'); dot != std::string::npos && _stricmp(file.c_str() + dot, ".fos") == 0)
                file.resize(dot);
            if (_stricmp(file.c_str(), name.c_str()) == 0)
                return entry;
        }
        return nullptr;
    }

    // Queues the load of save `name` as the Load menu does: the manager loads its queued entry from the
    // main loop, outside this task. The console's `load` loads at once, inside the F4SE task, and hung
    // there ("Reverting game..." and nothing after). See: docs/fork/fo4_test_layers_plan.md#s3
    JValue QueueLoad(const std::string& name)
    {
        JValue out = JValue::Object();
        auto* mgr = RE::BGSSaveLoadManager::GetSingleton();
        if (!mgr) {
            out.set("error", JValue(std::string("E_NOSAVE no save/load manager")));
            return out;
        }
        if (!mgr->isSaveListBuilt)
            mgr->BuildSaveGameList(mgr->currentPlayerID);
        auto* entry = SaveEntry(mgr, name);
        if (!entry) {
            std::string seen;
            for (auto* other : mgr->saveGameList)
                seen += std::string(seen.empty() ? "" : ", ") + (other && other->fileName ? other->fileName : "?");
            out.set("error", JValue("E_NOSAVE no save " + name + " among " + std::to_string(mgr->saveGameList.size()) +
                                    " (player " + std::to_string(mgr->currentPlayerID) + "): " + seen));
            return out;
        }
        mgr->queuedEntryToLoad = entry;
        mgr->QueueSaveLoadTask(RE::BGSSaveLoadManager::QUEUED_TASK::kLoadGame);
        out.set("queued", JValue(std::string(entry->fileName)));
        return out;
    }

    // ---- `staggers`: the staggers an actor took, seen at its own animation graph events.
    // Every event an actor's graph raises reaches the actor's BSTEventSink<BSAnimationGraphEvent>
    // (TESObjectREFR +0x38): slot 1 of Actor's and PlayerCharacter's sub-vtable there is Actor's
    // ProcessEvent (1.11.240 0x140cab9a0), which runs the Papyrus handler, then the process's
    // anim-event handlers. A stagger holds ActorState::staggered (actor +0x134 bit 9, what the
    // IsStaggered condition reads, 0x1405aad30) until the graph's staggerStop, so its rise at one
    // of the actor's events is one stagger. See: docs/fork/fo4_story_tests.md#cases
    using GraphSink = RE::BSTEventSink<RE::BSAnimationGraphEvent>;
    using GraphProcessEvent = RE::BSEventNotifyControl(GraphSink*, const RE::BSAnimationGraphEvent&,
                                                       RE::BSTEventSource<RE::BSAnimationGraphEvent>*);

    struct Watched
    {
        std::uint32_t events = 0;
        std::uint32_t staggers = 0;
        bool staggered = false;
    };

    std::mutex g_staggerLock;
    std::unordered_map<std::uintptr_t, GraphProcessEvent*> g_graphOriginal;  // by patched vtable
    std::unordered_map<std::uint32_t, Watched> g_watched;                    // by actor FormID

    // Counts a rise of `actor`'s staggered flag into its entry (caller holds the lock).
    void NoteStagger(const RE::Actor& actor, Watched& seen)
    {
        const bool now = actor.staggered != 0;
        seen.staggers += now && !seen.staggered;
        seen.staggered = now;
    }

    RE::BSEventNotifyControl GraphEventHook(GraphSink* a_sink, const RE::BSAnimationGraphEvent& a_event,
                                            RE::BSTEventSource<RE::BSAnimationGraphEvent>* a_source)
    {
        GraphProcessEvent* original = nullptr;
        {
            std::lock_guard lock(g_staggerLock);
            original = g_graphOriginal.at(*reinterpret_cast<std::uintptr_t*>(a_sink));
            const auto* actor = static_cast<RE::TESObjectREFR*>(a_sink)->As<RE::Actor>();
            const auto found = actor ? g_watched.find(actor->GetFormID()) : g_watched.end();
            if (found != g_watched.end()) {
                ++found->second.events;
                NoteStagger(*actor, found->second);
            }
        }
        return original(a_sink, a_event, a_source);
    }

    // Swaps slot 1 (ProcessEvent) of `actor`'s graph-event sink vtable for GraphEventHook, once per vtable.
    void HookGraphEvents(RE::Actor& actor)
    {
        const auto vtable = *reinterpret_cast<std::uintptr_t*>(static_cast<GraphSink*>(&actor));
        if (g_graphOriginal.contains(vtable))
            return;
        REL::Relocation<std::uintptr_t> table{ vtable };
        g_graphOriginal[vtable] = reinterpret_cast<GraphProcessEvent*>(table.write_vfunc(1, &GraphEventHook));
    }

    // `staggers` text "<FormID hex>", or "" for the player: {"staggers", "events"} since the last ask about that
    // actor (its graph events, and the staggers seen at them), and "staggered" now. The first ask starts the
    // count at 0; E_NOFORM when not an actor.
    JValue Staggers(const std::string& text)
    {
        JValue out = JValue::Object();
        auto* form = text.empty() ? RE::PlayerCharacter::GetSingleton()
                                  : RE::TESForm::GetFormByID(static_cast<std::uint32_t>(std::stoul(text, nullptr, 16)));
        auto* actor = form ? form->As<RE::Actor>() : nullptr;
        if (!actor) {
            out.set("error", JValue("E_NOFORM no actor " + text));
            return out;
        }
        std::lock_guard lock(g_staggerLock);
        HookGraphEvents(*actor);
        const bool known = g_watched.contains(actor->GetFormID());
        Watched& seen = g_watched[actor->GetFormID()];
        if (known)
            NoteStagger(*actor, seen);
        else
            seen.staggered = actor->staggered != 0;
        out.set("staggers", JValue(static_cast<double>(seen.staggers)));
        out.set("events", JValue(static_cast<double>(seen.events)));
        out.set("staggered", JValue(seen.staggered));
        seen.staggers = seen.events = 0;
        return out;
    }

    // ---- `trespass`: the player's trespass bit and Fallout 4's own rule behind it, read as the engine reads them.
    // IsTrespassing (0x1405a0180) reads Actor::boolFlags bit 12 (+0x43C). The player's tracker (0x140c82460) sets
    // it from the rule 0x1404c52e0(parentCell +0xB8, actor), passing the global at 0x1432DD370 for the actor when
    // niFlags (+0x2D0) bit 26 is set. Every helper the rule calls is called here by its Address Library ID, the
    // rule's branches are re-read in its order (1.11.240 disassembly), and the rule itself is called to compare.
    // Read-only. See: docs/fork/fo4_story_tests.md#trespass
    constexpr std::uint64_t kTrespassRule = 2200183;    // 0x4C52E0 (cell, actor): nonzero when trespassing
    constexpr std::uint64_t kCellOwner = 2200236;       // 0x4C9280 TESObjectCELL::GetOwner: cell's, else zone's
    constexpr std::uint64_t kExtraOwner = 2190213;      // 0x27FD40 an ExtraDataList's ExtraOwnership (0x21) owner
    constexpr std::uint64_t kExtraRank = 2190220;       // 0x27FF30 an ExtraDataList's ExtraRank (0x23), -1 none
    constexpr std::uint64_t kRefOwner = 2202616;        // 0x561E20 TESObjectREFR::GetOwner (NPC_, else FACT)
    constexpr std::uint64_t kFactionRank = 2192898;     // 0x30AA70 rank in a TESActorBaseData's factions, -2 none
    constexpr std::uint64_t kFriendRank = 2233160;      // 0xD74760 player's friend rank in a Can Be Owner faction
    constexpr std::uint64_t kRelationship = 2206776;    // 0x632A20 relationship rank between two NPC_s
    constexpr std::uint64_t kRulePlayer = 2698073;      // 0x32DD370 PlayerCharacter* the rule reads
    constexpr std::uint32_t kTrespassBit = 1u << 12;    // Actor::BOOL_FLAGS::kIsTresspassing
    constexpr std::uint32_t kSwapBit = 1u << 26;        // niFlags bit the tracker swaps the actor on
    constexpr std::uint16_t kCellPublic = 0x20;         // CELL DATA Public Area
    constexpr std::uint16_t kCellHandChanged = 0x40;    // CELL DATA Hand Changed

    template <class F>
    F* EngineFn(std::uint64_t id)
    {
        return reinterpret_cast<F*>(REL::ID(id).address());
    }

    // Everything the rule reads for one (cell, actor), each through the engine's own helper.
    struct TrespassRead
    {
        RE::PlayerCharacter* rulePlayer = nullptr;
        RE::TESObjectCELL* cell = nullptr;
        RE::Actor* subject = nullptr;
        RE::TESForm* owner = nullptr;      // GetOwner(cell)
        RE::TESForm* cellOwner = nullptr;  // the cell's own ExtraOwnership: owner came from the cell when set
        RE::TESForm* refOwner = nullptr;   // the subject's own ExtraOwnership
        RE::TESForm* ranked = nullptr;     // whose factions the rank is read from: refOwner when an NPC_, else base
        std::int32_t needRank = -1;        // raw ExtraRank; the rule uses 0 for -1
        std::int32_t rank = -2;
        std::int32_t friendRank = 0;
        std::int32_t relationship = 0;
    };

    bool IsType(const RE::TESForm* form, RE::ENUM_FORM_ID type)
    {
        return form && form->GetFormType() == type;
    }

    // The reads of TrespassRead for the player, as the tracker passes it.
    TrespassRead ReadTrespass(RE::PlayerCharacter* player)
    {
        TrespassRead in;
        in.rulePlayer = *reinterpret_cast<RE::PlayerCharacter**>(REL::ID(kRulePlayer).address());
        in.cell = player->GetParentCell();
        const auto niFlags = *reinterpret_cast<const std::uint32_t*>(reinterpret_cast<std::uintptr_t>(player) + 0x2D0);
        in.subject = (niFlags & kSwapBit) ? in.rulePlayer : player;
        auto* extra = in.cell->extraList.get();
        in.owner = EngineFn<RE::TESForm*(RE::TESObjectCELL*)>(kCellOwner)(in.cell);
        in.cellOwner = EngineFn<RE::TESForm*(RE::ExtraDataList*)>(kExtraOwner)(extra);
        in.needRank = EngineFn<std::int32_t(RE::ExtraDataList*)>(kExtraRank)(extra);
        auto* base = in.subject ? in.subject->GetObjectReference() : nullptr;
        in.refOwner = in.subject ? EngineFn<RE::TESForm*(RE::TESObjectREFR*)>(kRefOwner)(in.subject) : nullptr;
        in.ranked = IsType(in.refOwner, RE::ENUM_FORM_ID::kNPC_) ? in.refOwner : base;
        auto* rulePlayerBase = in.rulePlayer ? in.rulePlayer->GetObjectReference() : nullptr;
        if (IsType(in.owner, RE::ENUM_FORM_ID::kFACT) && IsType(in.ranked, RE::ENUM_FORM_ID::kNPC_)) {
            auto* faction = static_cast<RE::TESFaction*>(in.owner);
            auto* data = static_cast<RE::TESActorBaseData*>(static_cast<RE::TESNPC*>(in.ranked));
            in.rank = EngineFn<std::int8_t(RE::TESActorBaseData*, RE::TESFaction*, bool)>(kFactionRank)(
                data, faction, in.ranked->GetFormID() == 7);
            if (in.rulePlayer)
                in.friendRank = EngineFn<std::int32_t(RE::PlayerCharacter*, RE::TESFaction*)>(kFriendRank)(
                    in.rulePlayer, faction);
        }
        if (IsType(in.owner, RE::ENUM_FORM_ID::kNPC_) && IsType(rulePlayerBase, RE::ENUM_FORM_ID::kNPC_))
            in.relationship = EngineFn<std::int32_t(RE::TESNPC*, RE::TESNPC*)>(kRelationship)(
                static_cast<RE::TESNPC*>(rulePlayerBase), static_cast<RE::TESNPC*>(in.owner));
        return in;
    }

    // The owner checks after the subject's own ownership: an NPC_ owner (0x1404c53dd) or a faction (0x1404c5418).
    const char* OwnerBranch(const TrespassRead& in, bool& trespassing)
    {
        auto* rulePlayerBase = in.rulePlayer ? in.rulePlayer->GetObjectReference() : nullptr;
        trespassing = false;
        if (IsType(in.owner, RE::ENUM_FORM_ID::kNPC_)) {
            if (in.owner == in.ranked)
                return "npc_owner_is_subject";
            trespassing = in.ranked != rulePlayerBase || in.relationship <= 0;
            return in.ranked != rulePlayerBase ? "npc_owner_subject_not_player"
                   : trespassing               ? "npc_owner_not_friend"
                                               : "npc_owner_friend";
        }
        trespassing = true;
        if (!IsType(in.owner, RE::ENUM_FORM_ID::kFACT))
            return "owner_not_npc_or_faction";
        trespassing = in.rank < (in.needRank == -1 ? 0 : in.needRank);
        if (!trespassing)
            return "faction_rank_met";
        if (in.ranked != rulePlayerBase)
            return "faction_rank_low_subject_not_player";
        trespassing = in.friendRank <= 0;
        return trespassing ? "faction_no_friend" : "faction_friend";
    }

    // The rule's verdict for `in`, branch by branch in 0x1404c52e0's order: the label of the step that decided.
    const char* TrespassBranch(const TrespassRead& in, bool& trespassing)
    {
        trespassing = false;
        if (in.subject == RE::PlayerCharacter::GetSingleton() && in.rulePlayer && !in.rulePlayer->crimeReporting)
            return "crime_reporting_off";
        if (!in.owner)
            return "no_owner";
        if (in.cell->cellFlags.underlying() & kCellPublic)
            return "public";
        if (in.cell->cellFlags.underlying() & kCellHandChanged)
            return "hand_changed";
        trespassing = true;
        auto* base = in.subject ? in.subject->GetObjectReference() : nullptr;
        if (!IsType(base, RE::ENUM_FORM_ID::kNPC_))
            return "subject_not_npc";
        if (!in.refOwner || IsType(in.refOwner, RE::ENUM_FORM_ID::kNPC_) || in.refOwner != in.owner)
            return OwnerBranch(in, trespassing);
        trespassing = false;
        return "subject_owns_cell";
    }

    std::string FormText(const RE::TESForm* form)
    {
        return form ? Hex(form->GetFormID()) + ":" + form->GetFormTypeString() : std::string("-");
    }

    // The player's friend-map entry for `owner` ("a/b/c/d" friend counts, or "-") and the map's size.
    std::string FriendEntry(RE::PlayerCharacter* player, const RE::TESForm* owner)
    {
        if (!player || !IsType(owner, RE::ENUM_FORM_ID::kFACT))
            return "-";
        const auto& map = player->factionOwnerFriendsMap;
        const auto found = map.find(static_cast<const RE::TESFaction*>(owner));
        if (found == map.end())
            return "-";
        const auto& counts = found->second.friendCounts;
        return std::format("{}/{}/{}/{}", counts[0], counts[1], counts[2], counts[3]);
    }

    // `trespass`: one line (also printed to the console and this DLL's log) and its main values for the player's
    // cell: "cached" (the IsTrespassing bit), "rule" (0x1404c52e0 called), "mine" and "fired" (the re-read and its
    // deciding step). E_NOCELL when the player has no parent cell (the tracker then clears the bit).
    JValue Trespass()
    {
        JValue out = JValue::Object();
        auto* player = RE::PlayerCharacter::GetSingleton();
        if (!player || !player->GetParentCell()) {
            out.set("error", JValue(std::string("E_NOCELL the player has no parent cell")));
            return out;
        }
        const TrespassRead in = ReadTrespass(player);
        bool mine = false;
        const char* fired = TrespassBranch(in, mine);
        const bool rule = EngineFn<std::uint8_t(RE::TESObjectCELL*, RE::Actor*)>(kTrespassRule)(in.cell, in.subject) != 0;
        const bool cached = (player->boolFlags.underlying() & kTrespassBit) != 0;
        auto* faction = IsType(in.owner, RE::ENUM_FORM_ID::kFACT) ? static_cast<RE::TESFaction*>(in.owner) : nullptr;
        const auto* rp = in.rulePlayer;
        const std::string line = std::format(
            "trespass cell={} cell_flags=0x{:04X} owner={} owner_from={} need_rank={} subject={} swapped={} "
            "rule_player_is_player={} crime_reporting={} ref_owner={} ranked={} rank={} faction_flags={} "
            "friend_entry={} friend_map={} friend_rank={} relationship={} cached={} rule={} mine={} fired={}",
            Hex(in.cell->GetFormID()), in.cell->cellFlags.underlying(), FormText(in.owner),
            !in.owner ? "-" : in.cellOwner ? "cell" : "zone", in.needRank, FormText(in.subject),
            int(in.subject != player), int(rp == player), rp ? int(rp->crimeReporting) : -1, FormText(in.refOwner),
            FormText(in.ranked), in.rank, faction ? std::format("0x{:08X}", faction->data.flags) : std::string("-"),
            FriendEntry(in.rulePlayer, in.owner), rp ? rp->factionOwnerFriendsMap.size() : 0, in.friendRank,
            in.relationship, int(cached), int(rule), int(mine), fired);
        REX::INFO("{}", line);
        if (auto* console = RE::ConsoleLog::GetSingleton())
            console->PrintLine("%s", line.c_str());
        out.set("line", JValue(line));
        out.set("cached", JValue(cached));
        out.set("rule", JValue(rule));
        out.set("mine", JValue(mine));
        out.set("fired", JValue(std::string(fired)));
        return out;
    }

    JValue Status()
    {
        JValue out = JValue::Object();
        out.set("menus", OpenMenus());
        auto* player = RE::PlayerCharacter::GetSingleton();
        out.set("player", JValue(player != nullptr));
        auto* cell = player ? player->GetParentCell() : nullptr;
        out.set("cell", JValue(cell ? Hex(cell->GetFormID()) : std::string()));
        out.set("cell_name", JValue(cell ? std::string(cell->GetFormEditorID()) : std::string()));
        out.set("loads", JValue(static_cast<double>(g_loads.load())));
        auto* scene = player ? player->GetCurrentScene() : nullptr;
        out.set("scene", JValue(scene ? Hex(scene->GetFormID()) : std::string()));
        return out;
    }

    JValue Handle(const std::string& cmd, const JValue& args, std::string& error)
    {
        JValue result = JValue::Object();
        if (cmd == "ping") {
            result.set("pong", JValue(true));
            return result;
        }
        if (cmd != "status" && cmd != "console" && cmd != "button" && cmd != "close" && cmd != "call" &&
            cmd != "invoke" && cmd != "form" && cmd != "where" && cmd != "load" && cmd != "staggers" &&
            cmd != "condition" && cmd != "trespass" && cmd != "telemetry" && cmd != "fps") {
            error = "E_UNKNOWN unknown command " + cmd;
            return result;
        }
        const std::uint32_t ref = RefArg(args);
        const std::string command = args["command"].asString();
        const std::string text = args["text"].asString();
        auto answer = OnMain([cmd, command, text, ref]() {
            if (cmd == "status")
                return Status();
            if (cmd == "button")
                return SelectButton(text);
            if (cmd == "close")
                return CloseMenu(text);
            if (cmd == "call")
                return CallMenuText(text);
            if (cmd == "invoke")
                return InvokeMenu(text);
            if (cmd == "form")
                return FormOf(text);
            if (cmd == "where")
                return Where(text);
            if (cmd == "load")
                return QueueLoad(text);
            if (cmd == "staggers")
                return Staggers(text);
            if (cmd == "condition")
                return Condition(text);
            if (cmd == "trespass")
                return Trespass();
            if (cmd == "telemetry")
                return telemetry::Snapshot(text == "reset");
            if (cmd == "fps")
                return telemetry::FpsCommand(text);
            auto* form = ref ? RE::TESForm::GetFormByID(ref) : nullptr;
            JValue out = JValue::Object();
            out.set("output", JValue(RunConsole(command, form ? form->As<RE::TESObjectREFR>() : nullptr)));
            return out;
        }, cmd == "button" || cmd == "close" || cmd == "call" || cmd == "invoke");
        if (!answer)
            error = "E_LOADING main thread did not run the request in time (still queued)";
        else if ((*answer)["error"].isString())
            error = (*answer)["error"].asString();
        return answer ? *answer : result;
    }

    std::string Respond(const std::string& line)
    {
        std::string parseError;
        const JValue req = JValue::Parse(line, &parseError);
        JValue resp = JValue::Object();
        resp.set("id", req["id"]);
        std::string error = parseError.empty() ? std::string() : "E_PROTOCOL " + parseError;
        JValue result = error.empty() ? Handle(req["cmd"].asString(), req["args"], error) : JValue();
        resp.set("ok", JValue(error.empty()));
        if (error.empty()) {
            resp.set("result", result);
        } else {
            const auto space = error.find(' ');
            resp.set("code", JValue(error.substr(0, space)));
            resp.set("error", JValue(error.substr(space + 1)));
        }
        return resp.dump() + "\n";
    }

    void Serve(HANDLE pipe)
    {
        std::string pending;
        char buf[4096];
        DWORD got = 0;
        while (ReadFile(pipe, buf, sizeof(buf), &got, nullptr) && got) {
            pending.append(buf, got);
            for (auto nl = pending.find('\n'); nl != std::string::npos; nl = pending.find('\n')) {
                const std::string reply = Respond(pending.substr(0, nl));
                pending.erase(0, nl + 1);
                DWORD wrote = 0;
                WriteFile(pipe, reply.data(), static_cast<DWORD>(reply.size()), &wrote, nullptr);
            }
        }
    }

    // Serves each client on its own thread, so a status check can run beside a case run.
    void PipeLoop()
    {
        const std::string name = PipeName();
        REX::INFO("listening on {}", name);
        for (;;) {
            HANDLE pipe = CreateNamedPipeA(name.c_str(), PIPE_ACCESS_DUPLEX,
                                           PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT,
                                           PIPE_UNLIMITED_INSTANCES, 1 << 20, 1 << 20, 0, nullptr);
            if (pipe == INVALID_HANDLE_VALUE) {
                Sleep(1000);
                continue;
            }
            if (!ConnectNamedPipe(pipe, nullptr) && GetLastError() != ERROR_PIPE_CONNECTED) {
                CloseHandle(pipe);
                continue;
            }
            std::thread([pipe]() {
                Serve(pipe);
                DisconnectNamedPipe(pipe);
                CloseHandle(pipe);
            }).detach();
        }
    }

    bool InitPlugin(const F4SE::LoadInterface* a_f4se)
    {
        static std::atomic<bool> started{ false };
        if (started.exchange(true))
            return true;
        F4SE::Init(a_f4se);
        if (auto* messaging = F4SE::GetMessagingInterface())
            messaging->RegisterListener([](F4SE::MessagingInterface::Message* msg) {
                if (!msg)
                    return;
                if (msg->type == F4SE::MessagingInterface::kPostLoadGame) {
                    g_loads.fetch_add(1);
                    telemetry::OnGameEvent(true);
                } else if (msg->type == F4SE::MessagingInterface::kGameDataReady ||
                           msg->type == F4SE::MessagingInterface::kNewGame) {
                    telemetry::OnGameEvent(false);
                }
            });
        telemetry::Start();
        std::thread(PipeLoop).detach();
        return true;
    }
}

F4SE_PLUGIN_QUERY(const F4SE::QueryInterface* a_f4se, F4SE::PluginInfo* a_info)
{
    if (const auto data = F4SE::PluginVersionData::GetSingleton()) {
        a_info->infoVersion = F4SE::PluginInfo::kVersion;
        a_info->name = data->GetPluginName().data();
        a_info->version = data->GetPluginVersion().pack();
    }
    return a_f4se->RuntimeVersion() >= REL::Version(F4SE::RUNTIME_1_10_163);
}

F4SE_PLUGIN_LOAD(const F4SE::LoadInterface* a_f4se)
{
    return InitPlugin(a_f4se);
}

F4SE_PLUGIN_PRELOAD(const F4SE::LoadInterface* a_f4se)
{
    return InitPlugin(a_f4se);
}
