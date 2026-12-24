// F3NVTest: always-on Papyrus script-cost, VM queue health, and main-thread latency telemetry (issue #116, Part 1c).
// Test-only, never shipped. Writes F4SE/F3NVTest_telemetry.json periodically and on pipe command `telemetry`.
#pragma once

#include "json.h"

#include <string>

namespace telemetry
{
    using JValue = tesruntime::Json;

    // Starts the background sampler thread (idempotent). Call once from InitPlugin.
    void Start();

    // Attaches the in-memory BSScript::IProfilePolicy to the Papyrus VM once available (safe to call on
    // kGameDataReady / kPostLoadGame / any main-thread task). Clears stale open-frame timers on save load.
    void OnGameEvent(bool resetOpenFrames);

    // Must run on the main thread: takes a fresh VM queue sample, writes F3NVTest_telemetry.json, and returns the
    // compact summary JSON. When `reset` is true, resets counters after snapshotting.
    JValue Snapshot(bool reset);

    // Must run on the main thread: handles `fps start <label>`, `fps stop`, or `fps status` using the Present hook.
    JValue FpsCommand(const std::string& text);
}
