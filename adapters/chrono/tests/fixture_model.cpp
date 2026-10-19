#include "fixture_model.hpp"
#include "vehicle_backend_internal.hpp"
#include <limits>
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
    value.positionWorldM = {3, 4, 0.6};
    if (model->steps) {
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
    if (test::fault == Fault::Sample)
        throw std::runtime_error("fixture sample failure");
    Snapshot value;
    value.timeS = model->time;
    value.kinematics = readKinematics();
    for (std::size_t i = 0; i < 4; ++i) {
        if (i == 3 && (test::fault == Fault::FourthWheel || test::fault == Fault::MissingTire))
            throw std::runtime_error("fixture fourth wheel unavailable");
        value.wheels[i] = {static_cast<double>(i + 1), 101.0 * static_cast<double>(i + 1)};
    }
    if (test::fault == Fault::NonFinite)
        value.wheels[3].supportWorldZN = std::numeric_limits<double>::quiet_NaN();
    if (test::fault == Fault::Time)
        value.timeS = 0;
    if (test::fault == Fault::Quaternion)
        value.kinematics.quaternionBw[0] = 2;
    return value;
}
} // namespace vehicle_adapter
