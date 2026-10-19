#pragma once
#include "vehicle_backend.hpp"
#include <csignal>
namespace vehicle_adapter::test {
enum class Fault { None,
                   Advance,
                   Sample,
                   FourthWheel,
                   NonFinite,
                   Time,
                   Quaternion,
                   MissingTire };
inline Fault fault = Fault::None;
inline bool rebuildFailure = false;
inline std::size_t modelCreations = 0;
inline std::size_t advances = 0;
inline volatile std::sig_atomic_t* interruptDuringStep = nullptr;
inline DriverRequest actualInputs;
void clearFixture();
} // namespace vehicle_adapter::test
