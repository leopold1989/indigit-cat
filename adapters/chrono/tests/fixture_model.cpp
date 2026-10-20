#include "fixture_model.hpp"
#include "vehicle_backend_internal.hpp"
#include <limits>
#include <cmath>
#include <stdexcept>
namespace vehicle_adapter {
namespace test {
void clearFixture() {
    fault = Fault::None;
    rebuildFailure = false;
    modelCreations = 0;
    advances = 0;
    interruptDuringStep = nullptr;
    actualInputs = {};
    refPositionWorldM = {3, 4, 0.6};
    bodyQuaternion = {1, 0, 0, 0};
    zeroVelocity = false;
    faultAfterSteps = 0;
    for (std::size_t i = 0; i < reports.size(); ++i)
        reports[i] = {{0, 0, 101.0 * static_cast<double>(i + 1)}, {1, 2, 0}, {3, 4, 5}};
}
} // namespace test
struct ChronoVehicleBackend::Impl::Model {
    double time = 0;
    std::size_t steps = 0;
};
ChronoVehicleBackend::Impl::Impl() = default;
ChronoVehicleBackend::Impl::~Impl() = default;
void ChronoVehicleBackend::Impl::rebuildModel() {
    model.reset();
    ++test::modelCreations;
    if (test::rebuildFailure)
        throw std::runtime_error("fixture rebuild failure");
    model = std::make_unique<Model>();
    modelMetadata = {"SDK_FREE_FIXTURE", "SYNTHETIC_CONTRACT_FIXTURE_NOT_CHRONO", "not_used", "synthetic_no_external_data", {}, "fixture", "fixture", 0, 0};
}
Kinematics ChronoVehicleBackend::Impl::readKinematics() const {
    Kinematics value;
    value.positionWorldM = test::refPositionWorldM;
    value.quaternionBw = test::bodyQuaternion;
    const auto& q = value.quaternionBw;
    value.yawRad = std::atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] * q[2] + q[3] * q[3]));
    if (model->steps && !test::zeroVelocity) {
        value.velocityBodyMps = {3 + 0.004 * static_cast<double>(model->steps - 1), 0, 0};
        value.velocityWorldMps = value.velocityBodyMps;
        value.speedNormMps = value.velocityBodyMps[0];
    }
    return value;
}
void ChronoVehicleBackend::Impl::advanceModel(const DriverRequest& inputs, double, double stepS) {
    ++test::advances;
    test::actualInputs = inputs;
    if (test::fault == test::Fault::Advance)
        throw std::runtime_error("fixture advance failure");
    model->time += stepS;
    ++model->steps;
    if (test::interruptDuringStep)
        *test::interruptDuringStep = 1;
}
Snapshot ChronoVehicleBackend::Impl::readModelSnapshot() const {
    using test::Fault;
    const auto fault = model->steps > test::faultAfterSteps ? test::fault : Fault::None;
    if (fault == Fault::Sample)
        throw std::runtime_error("fixture sample failure");
    Snapshot value;
    value.timeS = model->time;
    value.kinematics = readKinematics();
    for (std::size_t i = 0; i < 4; ++i) {
        if (i == 3 && (fault == Fault::FourthWheel || fault == Fault::MissingTire))
            throw std::runtime_error("fixture fourth wheel unavailable");
        auto report = test::reports[i];
        if (i == 3 && fault == Fault::NonFinite)
            report.momentWorldNm[2] = std::numeric_limits<double>::quiet_NaN();
        if (i == 3 && fault == Fault::ReportOverflow) {
            report.pointWorldM = {0, std::numeric_limits<double>::max(), 0};
            report.forceWorldN = {0, 0, 2};
        }
        const auto reportDiagnostic = detail::diagnoseTireReport(report.forceWorldN, report.pointWorldM, report.momentWorldNm, value.kinematics.positionWorldM);
        value.wheels[i] = {static_cast<double>(i + 1), reportDiagnostic.supportWorldZN, reportDiagnostic.tireMomentAboutRefWorldNm};
    }
    for (std::size_t i = 0; i < 2; ++i) {
        std::array<double, 4> wheelQuaternion{1, 0, 0, 0};
        if (i == 1 && fault == Fault::FrontQuaternion)
            wheelQuaternion[0] = 2;
        detail::validateUnitQuaternion(wheelQuaternion);
        const double angleRad = i == 0 ? 0.2 : -0.3;
        Vector3 axleBody{-std::sin(angleRad), std::cos(angleRad), 0};
        if (i == 1 && fault == Fault::FrontProjection)
            axleBody = {0, 0, 1};
        value.frontWheelAngleBodyRad[i] = detail::roadWheelAngleBodyRad(axleBody);
    }
    if (fault == Fault::CandidateAngle)
        value.frontWheelAngleBodyRad[1] = std::numeric_limits<double>::quiet_NaN();
    if (fault == Fault::CandidateMoment)
        value.wheels[3].tireMomentAboutRefWorldNm[2] = std::numeric_limits<double>::infinity();
    if (fault == Fault::Time)
        value.timeS = 0;
    if (fault == Fault::Quaternion)
        value.kinematics.quaternionBw[0] = 2;
    return value;
}
} // namespace vehicle_adapter
