#pragma once
#include "vehicle_backend.hpp"
#include <filesystem>
#include <span>
#include <string_view>
namespace vehicle_adapter::detail {
constexpr std::size_t maxPublicSteps = 1000000;
struct Plan {
    std::size_t steps;
    double effectiveDurationS;
    double discardedTailS;
};
struct Options {
    RunConfig config;
    std::filesystem::path output = "chrono_check.csv";
    bool help = false;
};
Plan validateConfig(const RunConfig& config);
Options parseOptions(std::span<const std::string_view> arguments);
double checkedTargetTime(double timeS, double stepS);
DriverRequest evaluateInputs(const DriverSchedule& schedule, double timeS);
void validateKinematics(const Kinematics& value);
// All report vectors are world coordinates at the report point (wheel center).
double validateSupport(const Vector3& forceWorldN, const Vector3& pointWorldM,
                       const Vector3& momentWorldNm);
void validateWheelPoint(const Vector3& pointWorldM);
void validateCandidate(const Snapshot& value, double previousTimeS, double targetTimeS);
} // namespace vehicle_adapter::detail
