// The graphics card's own time per frame, from D3D11 timestamp queries, for frame rates that a screen's sync rounds up.
// See: docs/fork/fo4_story_tests.md#fps
#pragma once

#include <d3d11.h>

#include <array>
#include <cstddef>

namespace telemetry
{
    // Times each frame between two Presents, on the thread that presents. Answers come a few frames later.
    class GpuTimer
    {
    public:
        // Just before Present: closes the frame being timed.
        void EndFrame();

        // Just after Present: opens the next frame, and returns an earlier one's milliseconds, 0 when none is ready.
        float BeginFrame(::ID3D11Device* device);

    private:
        struct Slot
        {
            ::ID3D11Query* disjoint = nullptr;
            ::ID3D11Query* start = nullptr;
            ::ID3D11Query* end = nullptr;
            bool pending = false;
        };

        bool Create(::ID3D11Device* device);
        float Collect();

        static constexpr std::size_t kSlots = 8;
        std::array<Slot, kSlots> slots_{};
        ::ID3D11DeviceContext* context_ = nullptr;
        std::size_t next_ = 0;
        std::size_t oldest_ = 0;
        bool open_ = false;
        bool failed_ = false;
    };
}
