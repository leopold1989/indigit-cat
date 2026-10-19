#include "vehicle_backend_internal.hpp"
#include <exception>
#include <stdexcept>

namespace vehicle_adapter {
namespace {
std::string currentException() {
    try {
        throw;
    } catch (const std::exception& error) {
        return error.what();
    } catch (...) {
        return "non-standard backend exception";
    }
}
} // namespace
ChronoVehicleBackend::ChronoVehicleBackend() : impl_(std::make_unique<Impl>()) {}
ChronoVehicleBackend::~ChronoVehicleBackend() = default;

void ChronoVehicleBackend::Impl::rebuild(bool resetting) {
    auto previous = accepted;
    ++runId;
    accepted.reset();
    initial.reset();
    diagnostic.reset();
    state = BackendState::Failed;
    try {
        rebuildModel();
        auto candidate = readKinematics();
        detail::validateKinematics(candidate);
        initial = candidate;
        state = BackendState::Ready;
    } catch (...) {
        diagnostic = Diagnostic{resetting ? "reset" : "initialize", runId, 0, 0, 0,
                                currentException(), resetting ? previous : std::nullopt};
        throw;
    }
}
void ChronoVehicleBackend::initialize(const RunConfig& config) {
    auto& imp = *impl_;
    if (imp.state != BackendState::Created)
        throw std::logic_error("initialize requires Created");
    auto plan = detail::validateConfig(config);
    imp.config = config;
    imp.plan = plan;
    imp.rebuild(false);
}
Snapshot ChronoVehicleBackend::step() {
    auto& imp = *impl_;
    if (imp.state != BackendState::Ready)
        throw std::logic_error("step requires Ready; reset after failure/cancel");
    if (stepCount() >= imp.plan.steps)
        throw std::logic_error("planned public step budget exhausted");
    const double previousTime = timeS();
    double target = previousTime;
    std::string phase = "target_time";
    try {
        target = detail::checkedTargetTime(previousTime, imp.config->stepS);
        const auto inputs = detail::evaluateInputs(imp.config->schedule, previousTime);
        phase = "advance";
        imp.advanceModel(inputs, previousTime, imp.config->stepS);
        phase = "sample";
        auto candidate = imp.readModelSnapshot();
        candidate.runId = imp.runId;
        candidate.acceptedStep = stepCount() + 1;
        candidate.inputEvalTimeS = previousTime;
        candidate.inputs = inputs;
        candidate.forceKinematicsTimeS = previousTime;
        candidate.forceReportTimeS = candidate.timeS;
        phase = "validate_candidate";
        detail::validateCandidate(candidate, previousTime, target);
        if (imp.accepted) {
            candidate.duBodyDtMps2 = (candidate.kinematics.velocityBodyMps[0] -
                                      imp.accepted->kinematics.velocityBodyMps[0]) /
                                     (candidate.timeS - previousTime);
        } else {
            candidate.duBodyDtMps2.reset();
        }
        detail::validateCandidate(candidate, previousTime, target);
        imp.accepted = candidate;
        return candidate;
    } catch (...) {
        imp.state = BackendState::Failed;
        imp.diagnostic = Diagnostic{phase, imp.runId, stepCount() + 1, previousTime, target,
                                    currentException(), std::nullopt};
        throw;
    }
}
void ChronoVehicleBackend::cancel() {
    auto& imp = *impl_;
    if (imp.state == BackendState::Failed || imp.state == BackendState::Cancelled)
        return;
    imp.diagnostic = Diagnostic{"cancel_boundary", imp.runId, stepCount(), timeS(), timeS(),
                                "cancelled at serial public boundary", std::nullopt};
    imp.state = BackendState::Cancelled;
}
void ChronoVehicleBackend::reset() {
    if (!impl_->config)
        throw std::logic_error("reset requires frozen configuration");
    impl_->rebuild(true);
}
BackendState ChronoVehicleBackend::state() const {
    return impl_->state;
}
std::optional<Kinematics> ChronoVehicleBackend::initialState() const {
    return impl_->initial;
}
std::optional<Snapshot> ChronoVehicleBackend::lastAccepted() const {
    return impl_->accepted;
}
double ChronoVehicleBackend::timeS() const {
    return impl_->accepted ? impl_->accepted->timeS : 0;
}
std::size_t ChronoVehicleBackend::stepCount() const {
    return impl_->accepted ? impl_->accepted->acceptedStep : 0;
}
std::optional<Diagnostic> ChronoVehicleBackend::diagnostic() const {
    return impl_->diagnostic;
}
ModelMetadata ChronoVehicleBackend::metadata() const {
    if (!impl_->initial)
        throw std::logic_error("model metadata unavailable");
    return impl_->modelMetadata;
}
} // namespace vehicle_adapter
