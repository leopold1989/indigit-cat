#pragma once
#include "vehicle_backend.hpp"
#include <filesystem>
#include <span>
#include <string_view>
namespace vehicle_adapter::detail {
constexpr std::size_t maxPublicSteps = 1000000;
// Assumed finite software scenario boundary, SI m; not a measured road domain.
constexpr double flatPatchLengthM = 400;
constexpr double flatPatchWidthM = 80;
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
void validateUnitQuaternion(const std::array<double, 4>& quaternion);
double roadWheelAngleBodyRad(const Vector3& axleBody);
struct TireReportDiagnostic {
    double supportWorldZN;
    Vector3 tireMomentAboutRefWorldNm;
};
TireReportDiagnostic diagnoseTireReport(const Vector3& forceWorldN, const Vector3& pointWorldM,
                                        const Vector3& momentAtPointWorldNm, const Vector3& refWorldM);
void validateWheelPoint(const Vector3& pointWorldM);
void validateCandidate(const Snapshot& value, double previousTimeS, double targetTimeS);
} // namespace vehicle_adapter::detail
