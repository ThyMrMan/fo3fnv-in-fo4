// A 3D scene behind one of our Flash menus: FNV's casino tables (docs/fork/fo4_casino_plan.md#phase-3d).
//
// Built as Fallout4.exe 1.11.240's LockpickingMenu builds its lock (Init3DElements, 0x106B790): models loaded through
// BSModelDB, hung under one node, handed to an Interface3D renderer with point lights, their sequences played by hand
// because the game is paused. That renderer's camera stands at the origin looking along +Y, so the root node carries
// the inverse of the scene's own camera.
//
// The movie's natives (gfx.cpp) only note what they ask: they may run on the UI's thread. A permanent F4SE task does
// it on the main thread, which Main::Update runs every frame, paused or not (0xC339D0).
#include "condition.h"

#include "f4se/GameMenus.h"
#include "f4se/GameThreads.h"
#include "f4se/NiNodes.h"
#include "f4se/NiObjects.h"
#include "f4se/PluginAPI.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <deque>
#include <map>
#include <sstream>

namespace condition {

namespace {

using Clock = std::chrono::steady_clock;

// ---- The engine's calls ----

struct LoadArgs {
    UInt32 fade = 0, level = 0;
    UInt8 flags = 0x3D;  // what LockpickingMenu passes
};

// NiUpdateData: the time controllers move to, and whether they move (bit 0).
struct UpdateData {
    float time;
    void *camera;
    UInt32 flags, renderObjects, fadeDepth;
};
const UInt32 MOVE_CONTROLLERS = 1;

// BSModelDB::Demand: the model at `path` (under Meshes) into `entry`, held for us; 0 when loaded.
using DemandFn = UInt32 (*)(const char *path, void **entry, const LoadArgs *args);
RelocAddr<DemandFn> DemandModel(0x17B4240);
// What LockpickingMenu calls once its models are loaded.
RelocAddr<void (*)()> AfterLoading(0xC14240);
// Letting a model go: whether ours was the last use, and the database's queue of entries to free (at +0x100).
RelocAddr<bool (*)(void *entry)> LastUse(0x16A7560);
RelocAddr<void (*)(void *queue, void *entry)> FreeModel(0x26E850);
RelocPtr<UInt8 *> g_modelDatabase(0x30E8718);
const size_t ENTRY_ROOT = 0x20, FREE_QUEUE = 0x100;

RelocAddr<void (*)(NiAVObject *node, UpdateData *data)> UpdateNode(0x16C8570);
RelocAddr<void *(*)(NiAVObject *node, void *rtti)> GetController(0x16BDB00);
RelocAddr<uintptr_t> CONTROLLER_MANAGER(0x3449C68);
RelocAddr<void (*)(NiAVObject *node)> StartAnimations(0x16CB020);
RelocAddr<void *(*)(void *manager, const BSFixedString *name)> FindSequence(0x306700);
using ActivateFn = bool (*)(void *sequence, char priority, bool startOver, float weight, float easeIn, void *timeSync,
                            bool transition);
RelocAddr<ActivateFn> Activate(0x1735BB0);
// NiControllerManager's active sequences; NiControllerSequence's Deactivate slot, cycle type (2: clamp) and key times.
const size_t ACTIVE = 0x60, ACTIVE_COUNT = 0x6C, DEACTIVATE = 0x140, CYCLE = 0x40, FIRST_KEY = 0x48, LAST_KEY = 0x4C;
const UInt32 CLAMP = 2;

// Interface3D::Renderer, at LockpickingMenu's depth (kStandard, as F4SE's menus) and background (kStatic).
using CreateFn = void *(*)(const BSFixedString *name, UInt32 depth, float fov, bool alwaysRender);
RelocAddr<CreateFn> CreateRenderer(0xA3A3E0);
RelocAddr<void (*)(void *renderer)> ReleaseRenderer(0xA3A5B0);
RelocAddr<void (*)(void *renderer, bool unhide)> EnableRenderer(0xA3A6A0);
RelocAddr<void (*)(void *renderer)> DisableRenderer(0xA3A6F0);
RelocAddr<void (*)(void *renderer, UInt32 mode)> SetBackground(0xA3A980);
RelocAddr<void (*)(void *renderer, NiAVObject *root)> SetScreenAttached(0xA3A990);
RelocAddr<void (*)(void *renderer, const NiPoint3 *at, const NiColor *color, float radius, float dimmer)> AddPointLight(
    0xA3AA50);
const UInt32 DEPTH = 6, STATIC_BACKGROUND = 1;
const char *RENDERER_NAME = "F3NV_Scene";

// ---- What the movie asks, and what is shown ----

struct Light {
    NiPoint3 at;
    NiColor color;
    float radius, dimmer;
};

struct Scene {
    std::string menu;
    float fov = 0.0f;  // vertical, degrees
    NiTransform view;
    std::vector<Light> lights;
    std::vector<std::pair<std::string, std::string>> models;  // name, path
    std::vector<std::string> hidden;
};

struct Asked {
    bool open = false;
    Scene scene;
    std::vector<std::pair<std::string, std::string>> plays;  // model, sequence
};

std::mutex g_sceneLock;
Asked g_asked;
std::atomic<bool> g_asking{false};
std::atomic<SInt32> g_state{kSceneClosed};

struct Model {
    void *entry = nullptr, *manager = nullptr, *sequence = nullptr;
    std::deque<std::string> plays;
    Clock::time_point began;
};

// The main thread's own: what is on screen now.
struct Shown {
    std::string menu;
    void *renderer = nullptr;
    NiNode *root = nullptr;
    std::map<std::string, Model> models;
} g_shown;

// ---- The scene text (docs/fork/fo4_casino_plan.md#scene-text) ----

// `text` as a scene, its lights `brightness` times as bright; false without a camera and a model, or for a line cut
// short or unknown.
bool ReadScene(const std::string &text, float brightness, Scene *scene) {
    std::istringstream lines(text);
    std::string line, key;
    bool seen = false;
    scene->view.scale = 1.0f;
    while (std::getline(lines, line)) {
        std::istringstream in(line);
        if (!(in >> key)) continue;
        if (key == "fov") {
            in >> scene->fov;
        } else if (key == "view") {
            for (int row = 0; row < 3; ++row) {
                for (int i = 0; i < 3; ++i) in >> scene->view.rot.data[row][i];
                scene->view.rot.data[row][3] = 0.0f;
            }
            in >> scene->view.pos.x >> scene->view.pos.y >> scene->view.pos.z;
            seen = true;
        } else if (key == "light") {
            Light light;
            in >> light.at.x >> light.at.y >> light.at.z >> light.color.r >> light.color.g >> light.color.b;
            in >> light.radius >> light.dimmer;
            light.dimmer *= brightness;
            scene->lights.push_back(light);
        } else if (key == "model" || key == "hide") {
            std::string name, rest;
            if (key == "model") in >> name;
            std::getline(in >> std::ws, rest);
            if (key == "model") scene->models.push_back({name, rest});
            else scene->hidden.push_back(rest);
            if (rest.empty()) return false;
            continue;
        } else {
            return false;
        }
        if (in.fail()) return false;
    }
    return seen && scene->fov > 0.0f && !scene->models.empty();
}

// Where the view puts point `at`: the game keeps a transform's axes as its matrix's rows (0x344820).
NiPoint3 Placed(const NiTransform &view, const NiPoint3 &at) {
    const auto &axes = view.rot.data;
    return NiPoint3(at.x * axes[0][0] + at.y * axes[1][0] + at.z * axes[2][0] + view.pos.x,
                    at.x * axes[0][1] + at.y * axes[1][1] + at.z * axes[2][1] + view.pos.y,
                    at.x * axes[0][2] + at.y * axes[1][2] + at.z * axes[2][2] + view.pos.z);
}

// ---- Sequences ----

NiNode *RootOf(const Model &model) {
    return HitField<NiNode *>(model.entry, ENTRY_ROOT);
}

void MoveTo(NiAVObject *node, float time, UInt32 flags) {
    UpdateData data = {time, nullptr, flags, 0, 0};
    UpdateNode(node, &data);
}

void Deactivate(void *sequence) {
    using Fn = bool (*)(void *sequence, float easeOut, bool transition);
    HitField<Fn>(HitField<void *>(sequence, 0), DEACTIVATE)(sequence, 0.0f, false);
}

// Find `model`'s controller manager and stop what it plays, as LockpickingMenu readies its models.
void Ready(Model &model) {
    MoveTo(RootOf(model), 0.0f, 0);
    model.manager = GetController(RootOf(model), reinterpret_cast<void *>(CONTROLLER_MANAGER.GetUIntPtr()));
    if (!model.manager) return;
    for (UInt32 i = 0; i < HitField<UInt32>(model.manager, ACTIVE_COUNT); ++i)
        Deactivate(HitField<void **>(model.manager, ACTIVE)[i]);
    StartAnimations(RootOf(model));
}

// Start `model`'s next asked sequence at its first key.
void StartNext(Model &model) {
    std::string name = model.plays.front();
    model.plays.pop_front();
    BSFixedString text(name.c_str());
    void *sequence = model.manager ? FindSequence(model.manager, &text) : nullptr;
    if (sequence) HitField<UInt32>(sequence, CYCLE) = CLAMP;
    bool started = sequence && Activate(sequence, 0, true, 1.0f, 0.0f, nullptr, false);
    _MESSAGE("scene: sequence %s %s", name.c_str(), started ? "started" : sequence ? "refused" : "not found");
    if (!started) return;
    model.sequence = sequence;
    model.began = Clock::now();
    MoveTo(RootOf(model), HitField<float>(sequence, FIRST_KEY), MOVE_CONTROLLERS);
}

// Move `model` along its sequence by the clock, the next one starting once its last key has shown.
void Step(Model &model) {
    if (!model.sequence) {
        if (!model.plays.empty()) StartNext(model);
        return;
    }
    float passed = std::chrono::duration<float>(Clock::now() - model.began).count();
    float last = HitField<float>(model.sequence, LAST_KEY);
    float time = std::min(HitField<float>(model.sequence, FIRST_KEY) + passed, last);
    MoveTo(RootOf(model), time, MOVE_CONTROLLERS);
    if (time < last) return;
    Deactivate(model.sequence);
    model.sequence = nullptr;
}

// ---- Opening and closing, on the main thread ----

// Take the scene down: our node, the renderer, then the models, in LockpickingMenu's order (0x106B050, 0x106BD20).
void Close() {
    if (g_shown.root) g_shown.root->DecRef();
    if (g_shown.renderer) {
        DisableRenderer(g_shown.renderer);
        ReleaseRenderer(g_shown.renderer);
        _MESSAGE("scene: closed");
    }
    for (auto &model : g_shown.models) {
        void *entry = model.second.entry;
        if (entry && LastUse(entry)) FreeModel(*g_modelDatabase + FREE_QUEUE, entry);
    }
    g_shown = Shown();
    g_state = kSceneClosed;
}

bool LoadModels(const Scene &scene) {
    const LoadArgs args;
    for (const auto &wanted : scene.models) {
        Model &model = g_shown.models[wanted.first];
        if (DemandModel(wanted.second.c_str(), &model.entry, &args) || !model.entry || !RootOf(model)) {
            _MESSAGE("scene: %s is missing (%s)", wanted.first.c_str(), wanted.second.c_str());
            return false;
        }
    }
    AfterLoading();
    return true;
}

void Hide(const std::string &node) {
    BSFixedString name(node.c_str());
    NiAVObject *found = g_shown.root->GetObjectByName(&name);
    if (found) found->SetAppCulled(true);
    else _MESSAGE("scene: no node %s to hide", node.c_str());
}

bool Open(const Scene &scene) {
    g_shown.menu = scene.menu;
    if (!LoadModels(scene)) return false;
    g_shown.root = NiNode::Create(0);
    g_shown.root->IncRef();
    g_shown.root->m_localTransform = scene.view;
    for (auto &model : g_shown.models) {
        Ready(model.second);
        g_shown.root->AttachChild(RootOf(model.second), true);
    }
    for (const std::string &node : scene.hidden) Hide(node);
    MoveTo(g_shown.root, 0.0f, 0);
    BSFixedString name(RENDERER_NAME);
    g_shown.renderer = CreateRenderer(&name, DEPTH, scene.fov, false);
    if (!g_shown.renderer) return false;
    EnableRenderer(g_shown.renderer, false);
    SetBackground(g_shown.renderer, STATIC_BACKGROUND);
    SetScreenAttached(g_shown.renderer, g_shown.root);
    for (const Light &light : scene.lights) {
        NiPoint3 at = Placed(scene.view, light.at);
        AddPointLight(g_shown.renderer, &at, &light.color, light.radius, light.dimmer);
    }
    _MESSAGE("scene: shown behind %s, %u models, %u lights, fov %.1f", scene.menu.c_str(), UInt32(scene.models.size()),
             UInt32(scene.lights.size()), scene.fov);
    return true;
}

bool MenuGone() {
    BSFixedString menu(g_shown.menu.c_str());
    return !*g_ui || !(*g_ui)->IsMenuOpen(menu);
}

// Do what the movie asked since the last frame, and move the sequences; the scene goes with its menu.
void Pass() {
    bool shown = !g_shown.menu.empty();
    if (!shown && !g_asking) return;
    Asked asked;
    {
        std::lock_guard<std::mutex> hold(g_sceneLock);
        std::swap(asked, g_asked);
        g_asking = false;
    }
    if (shown && (asked.open || MenuGone())) Close();
    if (asked.open && !Open(asked.scene)) {
        Close();
        g_state = kSceneFailed;
    } else if (asked.open) {
        g_state = kSceneShown;
    }
    for (const auto &play : asked.plays) {
        auto model = g_shown.models.find(play.first);
        if (model != g_shown.models.end()) model->second.plays.push_back(play.second);
    }
    for (auto &model : g_shown.models) Step(model.second);
}

class SceneTask : public ITaskDelegate {
public:
    void Run() override { Pass(); }
};

}  // namespace

// ---- The natives' side (gfx.cpp), on any thread ----

void OpenScene(const char *menu, const char *text, float brightness) {
    Asked asked;
    asked.open = true;
    asked.scene.menu = menu;
    bool read = ReadScene(text, brightness, &asked.scene);
    g_state = read ? kSceneClosed : kSceneFailed;
    if (!read) {
        _MESSAGE("scene: text not understood");
        return;
    }
    std::lock_guard<std::mutex> hold(g_sceneLock);
    g_asked = asked;
    g_asking = true;
}

void PlayInScene(const char *model, const char *sequence) {
    std::lock_guard<std::mutex> hold(g_sceneLock);
    g_asked.plays.push_back({model, sequence});
    g_asking = true;
}

SInt32 SceneState() {
    return g_state;
}

void RunScenes(void *taskInterface) {
    static SceneTask task;
    auto *tasks = static_cast<F4SETaskInterface *>(taskInterface);
    bool runs = tasks && tasks->interfaceVersion >= 2;
    if (runs) tasks->AddTaskPermanent(&task);
    _MESSAGE("3D scenes %s", runs ? "ready" : "off (no permanent tasks)");
}

}  // namespace condition
