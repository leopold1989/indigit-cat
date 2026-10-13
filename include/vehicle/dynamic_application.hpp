#pragma once

#include "vehicle/extended.hpp"

// Shared std-only application API. No production CLI/Qt/CSV/manifest contract.
namespace vehicle::app {
enum class MemoryRecordingStatus { Complete,
                                   Failed,
                                   Incomplete };
struct DynamicMemoryRun {
    RunStatus execution;
    MemoryRecordingStatus recording;
    ExtendedSnapshot lastAccepted;
    std::vector<ExtendedSnapshot> samples; // t=0 plus every recorded public commit
    std::string diagnostic;
};
// Construction freezes/validates all inputs. Capacity is explicit: a full
// recorder fails, never skips a sample or pretends an accepted step rolled back.
DynamicMemoryRun runDynamicToMemory(DynamicFuelConfig config, std::size_t sampleCapacity);
} // namespace vehicle::app
