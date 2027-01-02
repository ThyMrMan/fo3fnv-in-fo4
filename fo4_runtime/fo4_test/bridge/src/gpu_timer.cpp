// The graphics card's own time per frame. See: docs/fork/fo4_story_tests.md#fps
#include "gpu_timer.h"

namespace telemetry
{
    bool GpuTimer::Create(::ID3D11Device* device)
    {
        if (context_ || failed_ || !device)
            return context_ != nullptr;
        const ::D3D11_QUERY_DESC stamp{ ::D3D11_QUERY_TIMESTAMP, 0 };
        const ::D3D11_QUERY_DESC disjoint{ ::D3D11_QUERY_TIMESTAMP_DISJOINT, 0 };
        for (auto& slot : slots_) {
            if (FAILED(device->CreateQuery(&disjoint, &slot.disjoint)) ||
                FAILED(device->CreateQuery(&stamp, &slot.start)) || FAILED(device->CreateQuery(&stamp, &slot.end))) {
                failed_ = true;
                return false;
            }
        }
        device->GetImmediateContext(&context_);
        return context_ != nullptr;
    }

    void GpuTimer::EndFrame()
    {
        if (!open_)
            return;
        auto& slot = slots_[next_];
        context_->End(slot.end);
        context_->End(slot.disjoint);
        slot.pending = true;
        next_ = (next_ + 1) % kSlots;
        open_ = false;
    }

    float GpuTimer::Collect()
    {
        auto& slot = slots_[oldest_];
        if (!slot.pending)
            return 0.0f;
        ::D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
        UINT64 start = 0;
        UINT64 end = 0;
        constexpr UINT kAsk = ::D3D11_ASYNC_GETDATA_DONOTFLUSH;
        if (context_->GetData(slot.disjoint, &clock, sizeof(clock), kAsk) != S_OK ||
            context_->GetData(slot.start, &start, sizeof(start), kAsk) != S_OK ||
            context_->GetData(slot.end, &end, sizeof(end), kAsk) != S_OK)
            return 0.0f;
        slot.pending = false;
        oldest_ = (oldest_ + 1) % kSlots;
        if (clock.Disjoint || clock.Frequency == 0 || end <= start)
            return 0.0f;
        return static_cast<float>(static_cast<double>(end - start) * 1000.0 / static_cast<double>(clock.Frequency));
    }

    float GpuTimer::BeginFrame(::ID3D11Device* device)
    {
        if (!Create(device))
            return 0.0f;
        const float done = Collect();
        auto& slot = slots_[next_];
        if (!slot.pending) {
            context_->Begin(slot.disjoint);
            context_->End(slot.start);
            open_ = true;
        }
        return done;
    }
}
