// F3NVTest: lightweight Papyrus script-cost & VM queue telemetry (issue #116, Part 1c).
//
// - Attaches an in-memory BSScript::IProfilePolicy to VirtualMachine::profilePolicy (when null) to aggregate per
//   (script, function) call count, total microseconds, and max microseconds in RAM without disk I/O per call.
// - Samples VM queue sizes (allRunningStacks, waitingLatentReturns, frozenStacksCount, overflowSuspendArray1/2,
//   uiWaitingFunctionMessages, overstressed) on the main thread every ~500 ms and captures active script names when
//   allRunningStacks spikes (>= 16).
// - Measures main-thread dispatch latency every ~100 ms (median, p95, p99, max, count > 50 ms).
// - Flushes a compact JSON summary to My Games/Fallout4/F4SE/F3NVTest_telemetry.json every 10 s and on demand via
//   the `telemetry` pipe command.
#include "telemetry.h"

#include "gpu_timer.h"

#include <dxgi1_5.h>
#include <psapi.h>
#include <shlobj.h>
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>

namespace telemetry
{
    namespace
    {
        constexpr std::size_t kMaxOpenFrames = 4096;
        constexpr std::size_t kMaxLatencySamples = 20000;
        constexpr std::size_t kMaxRunFrames = 200000;
        constexpr std::size_t kMaxSegFrames = 60000;
        constexpr std::uint32_t kStackSpikeThreshold = 16;
        constexpr std::size_t kTopLimit = 30;
        constexpr std::size_t kSwapChainPresentSlot = 8;

        using PresentFn = HRESULT(STDMETHODCALLTYPE*)(void* self, UINT syncInterval, UINT flags);

        struct FuncStats
        {
            std::uint64_t calls = 0;
            std::uint64_t totalUs = 0;
            std::uint64_t maxUs = 0;
        };

        struct PairHash
        {
            std::size_t operator()(const std::pair<const char*, const char*>& p) const noexcept
            {
                const auto a = reinterpret_cast<std::uintptr_t>(p.first);
                const auto b = reinterpret_cast<std::uintptr_t>(p.second);
                return std::hash<std::uintptr_t>{}(a) ^ (std::hash<std::uintptr_t>{}(b) * 0x9e3779b97f4a7c15ULL);
            }
        };

        struct OpenFrame
        {
            std::int64_t startQpc = 0;
        };

        struct QueueSummary
        {
            std::uint64_t samples = 0;
            std::uint64_t runningSum = 0;
            std::uint32_t runningPeak = 0;
            std::uint64_t latentSum = 0;
            std::uint32_t latentPeak = 0;
            std::uint32_t frozenPeak = 0;
            std::uint32_t overflowPeak = 0;
            std::uint32_t waitingMsgsPeak = 0;
            std::uint64_t overstressedSamples = 0;
            std::unordered_map<std::string, std::uint64_t> spikeScripts;
        };

        std::int64_t QpcNow() noexcept
        {
            LARGE_INTEGER li{};
            QueryPerformanceCounter(&li);
            return li.QuadPart;
        }

        double QpcFreq() noexcept
        {
            static const double freq = []() {
                LARGE_INTEGER li{};
                QueryPerformanceFrequency(&li);
                return li.QuadPart > 0 ? static_cast<double>(li.QuadPart) : 1.0;
            }();
            return freq;
        }

        std::uint64_t QpcToUs(std::int64_t delta) noexcept
        {
            if (delta <= 0)
                return 0;
            return static_cast<std::uint64_t>((static_cast<double>(delta) * 1000000.0) / QpcFreq());
        }

        double QpcToMs(std::int64_t delta) noexcept
        {
            if (delta <= 0)
                return 0.0;
            return (static_cast<double>(delta) * 1000.0) / QpcFreq();
        }

        std::uint64_t FrameKey(std::uint32_t stackID, std::uint32_t frameNumber) noexcept
        {
            return (static_cast<std::uint64_t>(stackID) << 32) | static_cast<std::uint64_t>(frameNumber);
        }

        std::filesystem::path OutputPath()
        {
            wchar_t docs[MAX_PATH] = {};
            if (SUCCEEDED(SHGetFolderPathW(nullptr, CSIDL_MYDOCUMENTS, nullptr, SHGFP_TYPE_CURRENT, docs))) {
                std::filesystem::path dir = std::filesystem::path(docs) / L"My Games" / L"Fallout4" / L"F4SE";
                std::error_code ec;
                std::filesystem::create_directories(dir, ec);
                return dir / L"F3NVTest_telemetry.json";
            }
            return std::filesystem::path(L"F3NVTest_telemetry.json");
        }

        bool IsFocusFunction(const char* script, const char* func) noexcept
        {
            if (!func)
                return false;
            if (_stricmp(func, "OnTimer") == 0 || _stricmp(func, "SafeGameModeGate") == 0 ||
                _stricmp(func, "PlayerTalks") == 0 || _stricmp(func, "PlayerIsInDialogue") == 0 ||
                _stricmp(func, "LineBegan") == 0 || _stricmp(func, "LineEnded") == 0) {
                return true;
            }
            if (_strnicmp(func, "Trace", 5) == 0)
                return true;
            return script && _stricmp(script, "TES4Polyfill") == 0 && _stricmp(func, "SafeGameModeGate") == 0;
        }

        class ScriptProfiler final : public RE::BSScript::IProfilePolicy
        {
        public:
            void StackFramePushQueued(std::uint32_t, std::uint32_t,
                                      const RE::BSTSmartPointer<RE::BSScript::Internal::IFuncCallQuery>&) override
            {
            }

            void StackFramePushed(std::uint32_t a_stackID, std::uint32_t a_frameNumber, const RE::BSScript::Variable&,
                                  const RE::BSFixedString&, const RE::BSFixedString&, const RE::BSFixedString&) override
            {
                const std::int64_t now = QpcNow();
                std::lock_guard lock(m_lock);
                if (m_open.size() >= kMaxOpenFrames)
                    m_open.clear();
                m_open[FrameKey(a_stackID, a_frameNumber)] = OpenFrame{ now };
            }

            void StackFramePopQueued(std::uint32_t, std::uint32_t, const RE::BSScript::Variable&,
                                     const RE::BSFixedString&, const RE::BSFixedString&,
                                     const RE::BSFixedString&) override
            {
            }

            void StackFramePopped(std::uint32_t a_stackID, std::uint32_t a_frameNumber, const RE::BSScript::Variable&,
                                  const RE::BSFixedString& a_scriptName, const RE::BSFixedString&,
                                  const RE::BSFixedString& a_functionName) override
            {
                const std::int64_t now = QpcNow();
                const char* script = a_scriptName.c_str() ? a_scriptName.c_str() : "";
                const char* func = a_functionName.c_str() ? a_functionName.c_str() : "";
                std::lock_guard lock(m_lock);
                std::uint64_t us = 0;
                if (const auto it = m_open.find(FrameKey(a_stackID, a_frameNumber)); it != m_open.end()) {
                    us = QpcToUs(now - it->second.startQpc);
                    m_open.erase(it);
                }
                auto& entry = m_stats[{ script, func }];
                ++entry.calls;
                entry.totalUs += us;
                if (us > entry.maxUs)
                    entry.maxUs = us;
            }

            void ClearOpenFrames()
            {
                std::lock_guard lock(m_lock);
                m_open.clear();
            }

            struct Row
            {
                std::string script;
                std::string func;
                FuncStats stats;
            };

            std::vector<Row> TakeRows(bool reset, std::uint64_t& totalCalls, std::uint64_t& totalUs)
            {
                std::lock_guard lock(m_lock);
                std::vector<Row> rows;
                rows.reserve(m_stats.size());
                totalCalls = 0;
                totalUs = 0;
                for (const auto& [key, st] : m_stats) {
                    totalCalls += st.calls;
                    totalUs += st.totalUs;
                    rows.push_back(Row{ key.first ? key.first : "", key.second ? key.second : "", st });
                }
                if (reset) {
                    m_stats.clear();
                    m_open.clear();
                }
                return rows;
            }

        private:
            std::mutex m_lock;
            std::unordered_map<std::uint64_t, OpenFrame> m_open;
            std::unordered_map<std::pair<const char*, const char*>, FuncStats, PairHash> m_stats;
        };

        ScriptProfiler g_profiler;
        std::atomic<bool> g_started{ false };
        std::atomic<bool> g_attached{ false };
        std::atomic<bool> g_taskPending{ false };
        std::int64_t g_startQpc = 0;

        std::mutex g_sampleLock;
        QueueSummary g_queues;
        std::vector<double> g_latenciesMs;
        std::uint64_t g_over50Ms = 0;
        double g_maxLatencyMs = 0.0;

        // Per-frame Present timing state (issue #110).
        std::atomic<bool> g_presentHooked{ false };
        PresentFn g_origPresent = nullptr;
        std::int64_t g_lastPresentQpc = 0;
        std::int32_t g_displayWidth = 0;
        std::int32_t g_displayHeight = 0;
        std::uint32_t g_presentInterval = 0;
        bool g_displayVsync = false;

        std::mutex g_frameLock;
        std::vector<float> g_runFramesMs;
        bool g_segActive = false;
        std::string g_segLabel;
        std::int64_t g_segStartQpc = 0;
        std::vector<float> g_segFramesMs;
        std::vector<float> g_segWorkMs;  // each frame without its time inside Present, where it waits for the screen
        std::vector<float> g_segGpuMs;
        std::vector<JValue> g_completedSegments;
        GpuTimer g_gpuTimer;
        std::atomic<std::uint32_t> g_syncPassed{ 0xFF };  // what the game last gave Present, and the swap chain's make
        ::DXGI_SWAP_CHAIN_DESC g_swapChain{};

        bool IsReadablePtr(const void* ptr, std::size_t bytes) noexcept
        {
            if (!ptr)
                return false;
            MEMORY_BASIC_INFORMATION mbi{};
            if (VirtualQuery(ptr, &mbi, sizeof(mbi)) == 0)
                return false;
            if (mbi.State != MEM_COMMIT)
                return false;
            const DWORD p = mbi.Protect & 0xFF;
            const bool readable = p == PAGE_READONLY || p == PAGE_READWRITE || p == PAGE_WRITECOPY ||
                                  p == PAGE_EXECUTE_READ || p == PAGE_EXECUTE_READWRITE ||
                                  p == PAGE_EXECUTE_WRITECOPY;
            if (!readable)
                return false;
            const auto base = reinterpret_cast<std::uintptr_t>(mbi.BaseAddress);
            const auto addr = reinterpret_cast<std::uintptr_t>(ptr);
            return (addr - base) + bytes <= mbi.RegionSize;
        }

        // Times a frame. With iPresentInterval 0 it also presents without waiting for the screen: the game still passes 1.
        // See: docs/fork/fo4_story_tests.md#fps
        HRESULT STDMETHODCALLTYPE HookedPresent(void* self, UINT syncInterval, UINT flags)
        {
            const bool free = g_presentHooked.load(std::memory_order_acquire) && g_presentInterval == 0;
            if (free && g_swapChain.Windowed && (g_swapChain.Flags & ::DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING))
                flags |= DXGI_PRESENT_ALLOW_TEARING;
            g_gpuTimer.EndFrame();
            const std::int64_t asked = QpcNow();
            const HRESULT hr = g_origPresent(self, free ? 0 : syncInterval, flags);
            const std::int64_t now = QpcNow();
            auto* rd = RE::BSGraphics::GetRendererData();
            const float gpuMs = g_gpuTimer.BeginFrame(rd ? reinterpret_cast<::ID3D11Device*>(rd->device) : nullptr);
            g_syncPassed.store(syncInterval, std::memory_order_relaxed);
            const std::int64_t prev = g_lastPresentQpc;
            g_lastPresentQpc = now;
            if (prev != 0) {
                const double dtMs = QpcToMs(now - prev);
                if (dtMs > 0.05 && dtMs < 10000.0) {
                    const float sample = static_cast<float>(dtMs);
                    std::lock_guard lock(g_frameLock);
                    if (g_runFramesMs.size() < kMaxRunFrames)
                        g_runFramesMs.push_back(sample);
                    if (g_segActive && g_segFramesMs.size() < kMaxSegFrames) {
                        g_segFramesMs.push_back(sample);
                        g_segWorkMs.push_back(static_cast<float>(QpcToMs(asked - prev)));
                        if (gpuMs > 0.0f)
                            g_segGpuMs.push_back(gpuMs);
                    }
                }
            }
            return hr;
        }

        void HookPresentLocked()
        {
            if (g_presentHooked.load(std::memory_order_acquire))
                return;
            auto* rd = RE::BSGraphics::GetRendererData();
            if (!rd || !rd->initialized)
                return;
            const auto& win = rd->renderWindow[0];
            if (!win.hwnd || !win.swapChain || win.windowWidth < 320 || win.windowWidth > 16384 ||
                win.windowHeight < 200 || win.windowHeight > 16384) {
                return;
            }
            void* swapChain = win.swapChain;
            if (!IsReadablePtr(swapChain, sizeof(void*)))
                return;
            void** vtable = *reinterpret_cast<void***>(swapChain);
            if (!IsReadablePtr(vtable, (kSwapChainPresentSlot + 1) * sizeof(void*)))
                return;
            void* target = vtable[kSwapChainPresentSlot];
            if (!target || target == reinterpret_cast<void*>(&HookedPresent))
                return;
            DWORD oldProt = 0;
            if (!VirtualProtect(&vtable[kSwapChainPresentSlot], sizeof(void*), PAGE_READWRITE, &oldProt))
                return;
            g_origPresent = reinterpret_cast<PresentFn>(target);
            vtable[kSwapChainPresentSlot] = reinterpret_cast<void*>(&HookedPresent);
            VirtualProtect(&vtable[kSwapChainPresentSlot], sizeof(void*), oldProt, &oldProt);
            g_displayWidth = win.windowWidth;
            g_displayHeight = win.windowHeight;
            g_displayVsync = rd->vsync;
            g_presentInterval = rd->presentInterval;
            reinterpret_cast<::IDXGISwapChain*>(swapChain)->GetDesc(&g_swapChain);
            g_presentHooked.store(true, std::memory_order_release);
            REX::INFO("telemetry: hooked IDXGISwapChain::Present ({}x{}, vsync={}, presentInterval={})",
                      g_displayWidth, g_displayHeight, g_displayVsync, g_presentInterval);
        }

        // Adds the game's memory in MB: its own RAM, and its video memory with what Windows lets it use (the budget).
        void SetMemory(JValue& obj)
        {
            PROCESS_MEMORY_COUNTERS_EX ram{};
            if (GetProcessMemoryInfo(GetCurrentProcess(), reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&ram), sizeof(ram)))
                obj.set("ram_mb", JValue(static_cast<double>(ram.PrivateUsage >> 20)));
            auto* rd = RE::BSGraphics::GetRendererData();
            auto* device = rd ? reinterpret_cast<::IUnknown*>(rd->device) : nullptr;
            ::IDXGIDevice* dxgi = nullptr;
            ::IDXGIAdapter* adapter = nullptr;
            ::IDXGIAdapter3* memory = nullptr;
            if (device && SUCCEEDED(device->QueryInterface(__uuidof(::IDXGIDevice), reinterpret_cast<void**>(&dxgi))) &&
                SUCCEEDED(dxgi->GetAdapter(&adapter)) &&
                SUCCEEDED(adapter->QueryInterface(__uuidof(::IDXGIAdapter3), reinterpret_cast<void**>(&memory)))) {
                ::DXGI_QUERY_VIDEO_MEMORY_INFO info{};
                if (SUCCEEDED(memory->QueryVideoMemoryInfo(0, ::DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &info))) {
                    obj.set("vram_mb", JValue(static_cast<double>(info.CurrentUsage >> 20)));
                    obj.set("vram_budget_mb", JValue(static_cast<double>(info.Budget >> 20)));
                }
            }
            for (::IUnknown* held : { static_cast<::IUnknown*>(memory), static_cast<::IUnknown*>(adapter),
                                      static_cast<::IUnknown*>(dxgi) })
                if (held)
                    held->Release();
        }

        JValue BuildFrameStats(const std::vector<float>& rawMs, double wallElapsedS)
        {
            JValue obj = JValue::Object();
            obj.set("frames", JValue(static_cast<double>(rawMs.size())));
            if (rawMs.empty()) {
                obj.set("elapsed_s", JValue(wallElapsedS));
                obj.set("avg_fps", JValue(0.0));
                obj.set("low_1pct_fps", JValue(0.0));
                return obj;
            }
            double sumMs = 0.0;
            std::uint64_t over33 = 0;
            std::uint64_t over50 = 0;
            std::uint64_t over100 = 0;
            for (float v : rawMs) {
                sumMs += static_cast<double>(v);
                if (v > 33.333f)
                    ++over33;
                if (v > 50.0f)
                    ++over50;
                if (v > 100.0f)
                    ++over100;
            }
            std::vector<float> sorted = rawMs;
            std::sort(sorted.begin(), sorted.end());
            auto pct = [&](double p) -> double {
                const std::size_t idx =
                    (std::min)(sorted.size() - 1, static_cast<std::size_t>(p * static_cast<double>(sorted.size() - 1)));
                return static_cast<double>(sorted[idx]);
            };
            const std::size_t tailCount = (std::max)(std::size_t{ 1 }, sorted.size() / 100);
            double tailSum = 0.0;
            for (std::size_t i = sorted.size() - tailCount; i < sorted.size(); ++i)
                tailSum += static_cast<double>(sorted[i]);
            const double low1PctMs = tailSum / static_cast<double>(tailCount);
            const double frameSec = sumMs / 1000.0;
            obj.set("elapsed_s", JValue(wallElapsedS > 0.0 ? wallElapsedS : frameSec));
            obj.set("avg_fps", JValue(frameSec > 0.0 ? static_cast<double>(rawMs.size()) / frameSec : 0.0));
            obj.set("low_1pct_fps", JValue(low1PctMs > 0.0 ? 1000.0 / low1PctMs : 0.0));
            obj.set("avg_ms", JValue(sumMs / static_cast<double>(rawMs.size())));
            obj.set("median_ms", JValue(pct(0.50)));
            obj.set("p95_ms", JValue(pct(0.95)));
            obj.set("p99_ms", JValue(pct(0.99)));
            obj.set("min_ms", JValue(static_cast<double>(sorted.front())));
            obj.set("max_ms", JValue(static_cast<double>(sorted.back())));
            obj.set("over_33ms", JValue(static_cast<double>(over33)));
            obj.set("over_50ms", JValue(static_cast<double>(over50)));
            obj.set("over_100ms", JValue(static_cast<double>(over100)));
            return obj;
        }

        // Adds the mean and the middle of `samples` as `<name>_avg_ms` and `<name>_median_ms`; nothing when there are none.
        void SetTimes(JValue& obj, const std::string& name, std::vector<float> samples)
        {
            if (samples.empty())
                return;
            double sum = 0.0;
            for (float v : samples)
                sum += static_cast<double>(v);
            const auto middle = samples.begin() + static_cast<std::ptrdiff_t>(samples.size() / 2);
            std::nth_element(samples.begin(), middle, samples.end());
            obj.set(name + "_avg_ms", JValue(sum / static_cast<double>(samples.size())));
            obj.set(name + "_median_ms", JValue(static_cast<double>(*middle)));
        }

        void AttachProfilerLocked()
        {
            if (g_attached.load(std::memory_order_acquire))
                return;
            auto* vm = RE::BSScript::Internal::VirtualMachine::GetSingleton();
            if (!vm || !vm->initialized)
                return;
            if (vm->profilePolicy == nullptr) {
                vm->profilePolicy = &g_profiler;
                g_attached.store(true, std::memory_order_release);
                REX::INFO("telemetry: attached in-memory BSScript::IProfilePolicy");
            } else {
                g_attached.store(true, std::memory_order_release);
                REX::INFO("telemetry: VM already has a profilePolicy ({:p}), leaving intact",
                          static_cast<void*>(vm->profilePolicy));
            }
        }

        void SampleVMQueues()
        {
            AttachProfilerLocked();
            HookPresentLocked();
            auto* vm = RE::BSScript::Internal::VirtualMachine::GetSingleton();
            if (!vm || !vm->initialized)
                return;

            std::uint32_t running = 0;
            std::uint32_t latent = 0;
            std::vector<std::string> spikeNames;
            {
                RE::BSAutoLock lock(vm->runningStacksLock);
                running = vm->allRunningStacks.size();
                latent = vm->waitingLatentReturns.size();
                if (running >= kStackSpikeThreshold) {
                    std::size_t seen = 0;
                    for (const auto& [id, stack] : vm->allRunningStacks) {
                        if (++seen > 64)
                            break;
                        if (stack && stack->top && stack->top->owningObjectType) {
                            const char* nm = stack->top->owningObjectType->name.c_str();
                            if (nm && *nm)
                                spikeNames.emplace_back(nm);
                        }
                    }
                }
            }

            std::uint32_t overflow = 0;
            {
                RE::BSAutoLock lock(vm->suspendQueueLock);
                overflow = vm->overflowSuspendArray1.size() + vm->overflowSuspendArray2.size();
            }

            const std::uint32_t frozen = vm->frozenStacksCount;
            const std::uint32_t waitingMsgs = vm->uiWaitingFunctionMessages;
            const bool overstressed = vm->overstressed;

            std::lock_guard lock(g_sampleLock);
            ++g_queues.samples;
            g_queues.runningSum += running;
            g_queues.latentSum += latent;
            if (running > g_queues.runningPeak)
                g_queues.runningPeak = running;
            if (latent > g_queues.latentPeak)
                g_queues.latentPeak = latent;
            if (frozen > g_queues.frozenPeak)
                g_queues.frozenPeak = frozen;
            if (overflow > g_queues.overflowPeak)
                g_queues.overflowPeak = overflow;
            if (waitingMsgs > g_queues.waitingMsgsPeak)
                g_queues.waitingMsgsPeak = waitingMsgs;
            if (overstressed)
                ++g_queues.overstressedSamples;
            for (const auto& nm : spikeNames)
                ++g_queues.spikeScripts[nm];
        }

        JValue FormatRow(const ScriptProfiler::Row& row)
        {
            JValue obj = JValue::Object();
            obj.set("script", JValue(row.script));
            obj.set("function", JValue(row.func));
            obj.set("calls", JValue(static_cast<double>(row.stats.calls)));
            obj.set("total_us", JValue(static_cast<double>(row.stats.totalUs)));
            obj.set("max_us", JValue(static_cast<double>(row.stats.maxUs)));
            return obj;
        }

        JValue BuildSummary(bool reset)
        {
            std::uint64_t totalCalls = 0;
            std::uint64_t totalUs = 0;
            auto rows = g_profiler.TakeRows(reset, totalCalls, totalUs);

            QueueSummary queues;
            std::vector<double> lat;
            std::uint64_t over50 = 0;
            double maxLat = 0.0;
            const double uptimeS = QpcToMs(QpcNow() - g_startQpc) / 1000.0;
            {
                std::lock_guard lock(g_sampleLock);
                queues = g_queues;
                lat = g_latenciesMs;
                over50 = g_over50Ms;
                maxLat = g_maxLatencyMs;
                if (reset) {
                    g_queues = QueueSummary{};
                    g_latenciesMs.clear();
                    g_over50Ms = 0;
                    g_maxLatencyMs = 0.0;
                    g_startQpc = QpcNow();
                }
            }

            JValue out = JValue::Object();
            out.set("uptime_s", JValue(uptimeS));
            out.set("profiler_attached", JValue(g_attached.load(std::memory_order_acquire)));
            out.set("total_calls", JValue(static_cast<double>(totalCalls)));
            out.set("total_us", JValue(static_cast<double>(totalUs)));

            // Main-thread dispatch latency distribution.
            JValue latObj = JValue::Object();
            latObj.set("samples", JValue(static_cast<double>(lat.size())));
            latObj.set("over_50ms", JValue(static_cast<double>(over50)));
            latObj.set("max_ms", JValue(maxLat));
            if (!lat.empty()) {
                std::sort(lat.begin(), lat.end());
                auto pct = [&](double p) {
                    const std::size_t idx =
                        (std::min)(lat.size() - 1, static_cast<std::size_t>(p * static_cast<double>(lat.size() - 1)));
                    return lat[idx];
                };
                latObj.set("median_ms", JValue(pct(0.50)));
                latObj.set("p95_ms", JValue(pct(0.95)));
                latObj.set("p99_ms", JValue(pct(0.99)));
            }
            out.set("main_thread_ms", std::move(latObj));

            // VM queue health.
            JValue vmObj = JValue::Object();
            vmObj.set("samples", JValue(static_cast<double>(queues.samples)));
            const double denom = queues.samples > 0 ? static_cast<double>(queues.samples) : 1.0;
            vmObj.set("running_avg", JValue(static_cast<double>(queues.runningSum) / denom));
            vmObj.set("running_peak", JValue(static_cast<double>(queues.runningPeak)));
            vmObj.set("latent_avg", JValue(static_cast<double>(queues.latentSum) / denom));
            vmObj.set("latent_peak", JValue(static_cast<double>(queues.latentPeak)));
            vmObj.set("frozen_peak", JValue(static_cast<double>(queues.frozenPeak)));
            vmObj.set("overflow_peak", JValue(static_cast<double>(queues.overflowPeak)));
            vmObj.set("waiting_msgs_peak", JValue(static_cast<double>(queues.waitingMsgsPeak)));
            vmObj.set("overstressed_samples", JValue(static_cast<double>(queues.overstressedSamples)));
            if (!queues.spikeScripts.empty()) {
                std::vector<std::pair<std::string, std::uint64_t>> spikes(queues.spikeScripts.begin(),
                                                                          queues.spikeScripts.end());
                std::sort(spikes.begin(), spikes.end(),
                          [](const auto& a, const auto& b) { return a.second > b.second; });
                JValue spArr = JValue::Array();
                for (std::size_t i = 0; i < spikes.size() && i < 15; ++i) {
                    JValue item = JValue::Object();
                    item.set("script", JValue(spikes[i].first));
                    item.set("hits", JValue(static_cast<double>(spikes[i].second)));
                    spArr.push(std::move(item));
                }
                vmObj.set("spike_scripts", std::move(spArr));
            }
            out.set("vm_queues", std::move(vmObj));

            // Top functions by total_us.
            std::sort(rows.begin(), rows.end(),
                      [](const auto& a, const auto& b) { return a.stats.totalUs > b.stats.totalUs; });
            JValue topUs = JValue::Array();
            for (std::size_t i = 0; i < rows.size() && i < kTopLimit; ++i)
                topUs.push(FormatRow(rows[i]));
            out.set("top_by_time", std::move(topUs));

            // Top functions by call count.
            std::sort(rows.begin(), rows.end(),
                      [](const auto& a, const auto& b) { return a.stats.calls > b.stats.calls; });
            JValue topCalls = JValue::Array();
            for (std::size_t i = 0; i < rows.size() && i < kTopLimit; ++i)
                topCalls.push(FormatRow(rows[i]));
            out.set("top_by_calls", std::move(topCalls));

            // Explicit breakdown of focus functions named in #116 1c.
            JValue focus = JValue::Array();
            std::size_t focusCount = 0;
            for (const auto& row : rows) {
                if (IsFocusFunction(row.script.c_str(), row.func.c_str())) {
                    focus.push(FormatRow(row));
                    if (++focusCount >= 40)
                        break;
                }
            }
            out.set("focus_functions", std::move(focus));

            // Display info and per-frame FPS summary (issue #110).
            JValue dispObj = JValue::Object();
            dispObj.set("present_hooked", JValue(g_presentHooked.load(std::memory_order_acquire)));
            dispObj.set("width", JValue(static_cast<double>(g_displayWidth)));
            dispObj.set("height", JValue(static_cast<double>(g_displayHeight)));
            dispObj.set("vsync", JValue(g_displayVsync));
            dispObj.set("present_interval", JValue(static_cast<double>(g_presentInterval)));
            dispObj.set("sync_passed", JValue(static_cast<double>(g_syncPassed.load(std::memory_order_relaxed))));
            dispObj.set("windowed", JValue(g_swapChain.Windowed != FALSE));
            dispObj.set("swap_effect", JValue(static_cast<double>(g_swapChain.SwapEffect)));
            dispObj.set("swap_flags", JValue(static_cast<double>(g_swapChain.Flags)));
            dispObj.set("buffers", JValue(static_cast<double>(g_swapChain.BufferCount)));
            out.set("display", std::move(dispObj));

            std::vector<float> runFrames;
            std::vector<JValue> segments;
            {
                std::lock_guard lock(g_frameLock);
                runFrames = g_runFramesMs;
                segments = g_completedSegments;
                if (reset) {
                    g_runFramesMs.clear();
                    g_completedSegments.clear();
                }
            }
            out.set("frames", BuildFrameStats(runFrames, 0.0));
            JValue segArr = JValue::Array();
            for (auto& seg : segments)
                segArr.push(std::move(seg));
            out.set("fps_segments", std::move(segArr));
            return out;
        }

        void WriteSummaryFile(const JValue& summary)
        {
            const auto path = OutputPath();
            const auto tmp = path.wstring() + L".tmp";
            {
                std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
                if (!f)
                    return;
                const std::string body = summary.dump();
                f.write(body.data(), static_cast<std::streamsize>(body.size()));
                f.put('\n');
            }
            MoveFileExW(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING);
        }

        void SamplerLoop()
        {
            std::uint32_t tick = 0;
            for (;;) {
                Sleep(100);
                ++tick;
                if (g_taskPending.exchange(true, std::memory_order_acq_rel))
                    continue;
                const std::int64_t queuedAt = QpcNow();
                const bool sampleVm = (tick % 5) == 0;   // ~500 ms
                const bool flushFile = (tick % 100) == 0; // ~10 s
                auto* tasks = F4SE::GetTaskInterface();
                if (!tasks) {
                    g_taskPending.store(false, std::memory_order_release);
                    continue;
                }
                tasks->AddTask([queuedAt, sampleVm, flushFile]() {
                    const double delayMs = QpcToMs(QpcNow() - queuedAt);
                    {
                        std::lock_guard lock(g_sampleLock);
                        if (g_latenciesMs.size() < kMaxLatencySamples)
                            g_latenciesMs.push_back(delayMs);
                        if (delayMs > 50.0)
                            ++g_over50Ms;
                        if (delayMs > g_maxLatencyMs)
                            g_maxLatencyMs = delayMs;
                    }
                    if (sampleVm)
                        SampleVMQueues();
                    if (flushFile)
                        WriteSummaryFile(BuildSummary(false));
                    g_taskPending.store(false, std::memory_order_release);
                });
            }
        }
    }

    void Start()
    {
        if (g_started.exchange(true))
            return;
        g_startQpc = QpcNow();
        std::thread(SamplerLoop).detach();
    }

    void OnGameEvent(bool resetOpenFrames)
    {
        if (resetOpenFrames)
            g_profiler.ClearOpenFrames();
        AttachProfilerLocked();
        HookPresentLocked();
    }

    JValue Snapshot(bool reset)
    {
        SampleVMQueues();
        JValue summary = BuildSummary(reset);
        WriteSummaryFile(summary);
        return summary;
    }

    JValue FpsCommand(const std::string& text)
    {
        HookPresentLocked();
        std::string verb = text;
        std::string arg;
        if (const auto sp = text.find(' '); sp != std::string::npos) {
            verb = text.substr(0, sp);
            arg = text.substr(sp + 1);
        }
        if (verb == "start") {
            const std::string label = arg.empty() ? "unnamed" : arg;
            {
                std::lock_guard lock(g_frameLock);
                g_segFramesMs.clear();
                g_segWorkMs.clear();
                g_segGpuMs.clear();
                g_segLabel = label;
                g_segStartQpc = QpcNow();
                g_segActive = true;
            }
            JValue out = JValue::Object();
            out.set("status", JValue("recording"));
            out.set("label", JValue(label));
            out.set("hooked", JValue(g_presentHooked.load(std::memory_order_acquire)));
            out.set("width", JValue(static_cast<double>(g_displayWidth)));
            out.set("height", JValue(static_cast<double>(g_displayHeight)));
            out.set("present_interval", JValue(static_cast<double>(g_presentInterval)));
            return out;
        }
        if (verb == "stop") {
            std::string label;
            std::vector<float> frames;
            std::vector<float> work;
            std::vector<float> gpu;
            double wallS = 0.0;
            bool wasActive = false;
            {
                std::lock_guard lock(g_frameLock);
                wasActive = g_segActive;
                g_segActive = false;
                label = g_segLabel;
                frames.swap(g_segFramesMs);
                work.swap(g_segWorkMs);
                gpu.swap(g_segGpuMs);
                if (g_segStartQpc != 0)
                    wallS = QpcToMs(QpcNow() - g_segStartQpc) / 1000.0;
            }
            if (!wasActive) {
                JValue err = JValue::Object();
                err.set("error", JValue("E_FPS no active fps recording"));
                return err;
            }
            JValue stats = BuildFrameStats(frames, wallS);
            SetTimes(stats, "work", std::move(work));
            SetTimes(stats, "gpu", std::move(gpu));
            SetMemory(stats);
            stats.set("label", JValue(label));
            stats.set("width", JValue(static_cast<double>(g_displayWidth)));
            stats.set("height", JValue(static_cast<double>(g_displayHeight)));
            stats.set("present_interval", JValue(static_cast<double>(g_presentInterval)));
            {
                std::lock_guard lock(g_frameLock);
                g_completedSegments.push_back(stats);
            }
            WriteSummaryFile(BuildSummary(false));
            return stats;
        }
        JValue out = JValue::Object();
        out.set("hooked", JValue(g_presentHooked.load(std::memory_order_acquire)));
        out.set("width", JValue(static_cast<double>(g_displayWidth)));
        out.set("height", JValue(static_cast<double>(g_displayHeight)));
        out.set("present_interval", JValue(static_cast<double>(g_presentInterval)));
        {
            std::lock_guard lock(g_frameLock);
            out.set("recording", JValue(g_segActive));
            out.set("label", JValue(g_segLabel));
            out.set("run_frames", JValue(static_cast<double>(g_runFramesMs.size())));
        }
        return out;
    }
}
