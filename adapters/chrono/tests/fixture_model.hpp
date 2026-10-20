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
                   MissingTire,
                   FrontQuaternion,
                   FrontProjection,
                   ReportOverflow,
                   CandidateAngle,
                   CandidateMoment };
struct RawReport {
    Vector3 forceWorldN;
    Vector3 pointWorldM;
    Vector3 momentWorldNm;
};
inline std::array<RawReport, 4> reports;
inline Vector3 refPositionWorldM;
inline std::array<double, 4> bodyQuaternion;
inline bool zeroVelocity = false;
inline std::size_t faultAfterSteps = 0;
inline Fault fault = Fault::None;
inline bool rebuildFailure = false;
inline std::size_t modelCreations = 0;
inline std::size_t advances = 0;
inline volatile std::sig_atomic_t* interruptDuringStep = nullptr;
inline DriverRequest actualInputs;
void clearFixture();
} // namespace vehicle_adapter::test
