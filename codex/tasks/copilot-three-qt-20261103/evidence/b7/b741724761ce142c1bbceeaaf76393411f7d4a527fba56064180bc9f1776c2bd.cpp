#include "vehicle/workbench_session.hpp"
#include <algorithm>
#include <cmath>
#include <deque>
#include <limits>
#include <type_traits>

namespace vehicle::app {
WorkbenchError::WorkbenchError(WorkbenchErrorCode code, const std::string& message)
    : std::runtime_error(message), code_(code) {}
WorkbenchErrorCode WorkbenchError::code() const noexcept {
    return code_;
}
namespace {
using Backend = std::variant<Experiment, ExtendedExperiment>;
[[noreturn]] void reject(WorkbenchErrorCode code, const std::string& text) {
    throw WorkbenchError(code, text);
}
WorkbenchStatus status(RunStatus s) {
    switch (s) {
    case RunStatus::Ready:
        return WorkbenchStatus::Ready;
    case RunStatus::Running:
        return WorkbenchStatus::Running;
    case RunStatus::Paused:
        return WorkbenchStatus::Paused;
    case RunStatus::Completed:
        return WorkbenchStatus::Completed;
    case RunStatus::Failed:
        return WorkbenchStatus::Failed;
    }
    reject(WorkbenchErrorCode::ExecutionFailed, "unknown native lifecycle status");
}
void supported(const RunRequest& r, bool paired) {
    if (r.stopAfterSteps)
        reject(WorkbenchErrorCode::UnsupportedCombination, "session does not accept stopAfterSteps; use public commands");
    for (const auto& [key, value] : r.frozenOptions)
        if (key == "--model" && value != (r.extendedModel ? "extended" : "legacy"))
            reject(WorkbenchErrorCode::UnsupportedCombination, "model selection disagrees with typed request; dynamic requires typed import");
    if (paired && (r.aeromap || r.extended.mappedAero || r.extended.steerAngleRad != 0 || r.extended.crossWindMps != 0))
        reject(WorkbenchErrorCode::UnsupportedCombination, "paired supports legacy/extended without steering, crosswind or mapped aero");
    if (r.extendedModel && r.extended.base.roadGrade != 0 &&
        (r.extended.steerAngleRad != 0 || r.extended.crossWindMps != 0 || r.aeromap || r.extended.mappedAero))
        reject(WorkbenchErrorCode::UnsupportedCombination, "nonzero grade does not support steering, crosswind or mapped aero");
}
Backend backend(const RunRequest& r) {
    if (r.extendedModel)
        return ExtendedExperiment(r.extended);
    return Experiment(r.config);
}
// Native projection of accepted coordinates. No rendering or force application.
void spatial(WorkbenchSideSnapshot& out) {
    const auto& s = out.motion;
    const bool planar = out.extended && s.roadGrade == 0;
    const double yaw = planar ? out.extended->headingRad : 0;
    const double pitch = s.roadAngleRad;
    const double cy = std::cos(yaw / 2), sy = std::sin(yaw / 2);
    const double cp = std::cos(pitch / 2), sp = std::sin(pitch / 2);
    auto& p = out.spatial;
    p.positionM = {planar ? out.extended->worldXPositionM : s.worldXPositionM,
                   planar ? out.extended->lateralPositionM : 0, s.worldZPositionM};
    p.quaternionWxyz = {cy * cp, sy * sp, -cy * sp, sy * cp};
    const std::array<double, 3> tangent{std::cos(pitch) * std::cos(yaw),
                                        std::cos(pitch) * std::sin(yaw), std::sin(pitch)};
    const auto longitudinal = [&](const char* name, double value) {
        p.forces.push_back({name, p.positionM, {value * tangent[0], value * tangent[1], value * tangent[2]}});
    };
    p.forces.push_back({"gravityWorldZForceN", p.positionM, {0, 0, s.gravityForceN}});
    longitudinal("gravityAlongRoadForceN", s.gravityAlongRoadForceN);
    longitudinal("aeroLongitudinalForceN", s.aeroForceN);
}
void explain(WorkbenchSideSnapshot& out) {
    const auto& s = out.motion;
    const char* longitudinalFrame = out.extended && s.roadGrade == 0 ? "body +X (longitudinal reduction)" : "road tangent +t";
    const auto add = [&](std::string name, std::optional<double> value, std::string unit,
                         std::string frame, std::optional<std::string> point,
                         std::string meaning, std::string unavailable = {}) {
        out.quantities.push_back({std::move(name), value, std::move(unit), std::move(frame), point,
                                  point ? "" : "spatial application/reference point not resolved by this reduction",
                                  std::move(meaning), std::move(unavailable)});
    };
    const auto scalar = [&](const char* name, double value, const char* unit, const char* meaning) {
        add(name, value, unit, "scalar", "not applicable", meaning);
    };
    const auto unavailable = [&](const char* name, const char* unit, const char* reason) {
        add(name, std::nullopt, unit, "unavailable", std::nullopt, "unavailable", reason);
    };
    add("gravityWorldZForceN", s.gravityForceN, "N", "world Z", "lumped CG", "single gravity load; not an additional force to apply");
    add("gravityAlongRoadForceN", s.gravityAlongRoadForceN, "N", "road tangent +t", "lumped CG", "projection of the same gravity load; never apply twice");
    add("normalForceN", s.normalForceN, "N", "road normal +n", std::nullopt, "aggregate support; spatial contacts unresolved");
    add("aeroLongitudinalForceN", s.aeroForceN, "N", longitudinalFrame, "lumped CG", "longitudinal endpoint aero load; no full 3D wrench");
    add("domainReactionN", s.domainReactionN, "N", longitudinalFrame, std::nullopt, "forward-only domain reaction; zero actual work, not parking brake");
    scalar("kineticEnergyJ", s.kineticEnergyJ, "J", "translational kinetic energy");
    scalar("potentialEnergyJ", s.potentialEnergyJ, "J", "gravity potential change from initial CG height");
    scalar("shaftSpeedRadS", s.shaftSpeedRadS, "rad/s", "actual kinematic shaft speed; not teaching RPM or idle floor");
    scalar("shaftSpeedRpm", s.shaftSpeedRadS * 60 / (2 * std::acos(-1.)), "rpm", "unit conversion of accepted native shaft speed; not idle floor");
    unavailable("aeroForceZ", "N", "vertical aerodynamic force is not consumed by this model");
    unavailable("aeroMomentX", "N*m", "roll aerodynamic moment is not consumed by this model");
    unavailable("aeroMomentY", "N*m", "pitch aerodynamic moment is not consumed by this model");
    unavailable("chemicalEnergyResidualJ", "J", "fuel chemical energy closure is not modeled");
    if (!out.extended) {
        add("driveForceN", s.driveForceN, "N", "road tangent +t", std::nullopt, "aggregate contact port; spatial contact unresolved");
        add("brakeForceN", s.brakeForceN, "N", "road tangent +t", std::nullopt, "aggregate contact port; signed braking force");
        add("rollingForceN", s.rollingForceN, "N", "road tangent +t", std::nullopt, "aggregate rolling resistance; no wheel-slip model");
        scalar("sourcePowerW", s.mechanicalPowerW, "W", "legacy T*omega = driveForce*speed only");
        scalar("workJ", s.workJ, "J", "accepted drive work plus positive aero work");
        scalar("dissipatedEnergyJ", s.dissipatedEnergyJ, "J", "brake, rolling and negative aero work");
        scalar("mechanicalEnergyResidualJ", s.energyResidualJ, "J", "K-K0+potential-work+dissipation; no rotational kinetic energy");
        unavailable("fuelConsumedKg", "kg", "legacy has no fuel inventory model");
        unavailable("fuelRateKgS", "kg/s", "legacy has no fuel-rate model");
        unavailable("engineTemperatureK", "K", "legacy has no thermal model");
        unavailable("frontContactForceN", "N", "legacy has no resolved axle tire-slip forces");
        unavailable("rearContactForceN", "N", "legacy has no resolved axle tire-slip forces");
        unavailable("aeroMomentZ", "N*m", "legacy has no yaw dynamics");
        return;
    }
    const auto& e = *out.extended;
    add("driveTorqueOverRadiusN", s.driveForceN, "N", "longitudinal equivalent", std::nullopt, "torque/R equivalent, NOT a contact force");
    add("brakeTorqueOverRadiusN", s.brakeForceN, "N", "longitudinal equivalent", std::nullopt, "torque/R equivalent, NOT a contact force");
    add("rollingTorqueOverRadiusN", s.rollingForceN, "N", "longitudinal equivalent", std::nullopt, "torque/R equivalent, NOT a contact force");
    for (std::size_t i = 0; i < 2; ++i) {
        const auto& axle = e.axles[i];
        const std::string side = i ? "rear" : "front";
        add(side + "ContactForceN", axle.longitudinalForceN, "N", longitudinalFrame, std::nullopt, "actual aggregate axle tire-slip force; spatial contact unresolved");
        add(side + "NormalForceN", axle.normalForceN, "N", "road normal +n", std::nullopt, "quasi-static axle support; no 3D contact solver");
        add(side + "TireTemperatureK", axle.tireTemperatureK, "K", "scalar", "not applicable", "aggregate axle tire temperature");
    }
    scalar("sourcePowerW", e.sourcePowerW, "W", "sum of axle drive torque times actual axle angular speed; not fuel/battery power");
    scalar("wheelKineticEnergyJ", e.wheelKineticEnergyJ, "J", "both axle-group rotational kinetic energies");
    scalar("sourceWorkJ", e.sourceWorkJ, "J", "accepted delivered drive work");
    scalar("slipEnergyJ", e.slipEnergyJ, "J", "accepted slip dissipation");
    scalar("brakeEnergyJ", e.brakeEnergyJ, "J", "accepted braking dissipation");
    scalar("rollingEnergyJ", e.rollingEnergyJ, "J", "accepted rolling dissipation");
    scalar("engineBrakeEnergyJ", e.engineBrakeEnergyJ, "J", "accepted passive engine drag dissipation");
    scalar("aeroWorkJ", e.aeroWorkJ, "J", "signed accepted longitudinal aero work");
    scalar("mechanicalEnergyResidualJ", e.mechanicalEnergyResidualJ, "J", "native budget includes translational and wheel kinetic energy, potential and accepted work/losses");
    scalar("tireHeatInputJ", e.tireHeatInputJ, "J", "accepted tire heat input");
    scalar("tireCoolingJ", e.tireCoolingJ, "J", "accepted tire cooling");
    scalar("thermalEnergyResidualJ", e.thermalEnergyResidualJ, "J", "native supported thermal budget, not chemical closure");
    if (e.engineThermalAndBoostSupported && out.powertrain == Powertrain::Combustion) {
        scalar("engineTemperatureK", e.engineTemperatureK, "K", "assumed external engine thermal state, not fuel chemistry");
        scalar("engineHeatInputJ", e.engineHeatInputJ, "J", "accepted assumed external heat");
        scalar("engineCoolingJ", e.engineCoolingJ, "J", "accepted engine cooling");
        scalar("boostFraction", e.boostFraction, "1", "assumed boost state");
    } else {
        const char* reason = out.powertrain == Powertrain::Electric ? "electric model has no combustion engine thermal/boost state" : "dynamic uses fixed map temperature; no evolving engine thermal/boost state";
        unavailable("engineTemperatureK", "K", reason);
        unavailable("engineHeatInputJ", "J", reason);
        unavailable("engineCoolingJ", "J", reason);
        unavailable("boostFraction", "1", reason);
    }
    if (e.gearIndexApplicable)
        scalar("gearIndex", e.gear, "1", "assumed demo gear index");
    else
        unavailable("gearIndex", "1", "dynamic uses a frozen gear label, not demo gear index");
    if (out.mappedAeroSelected) {
        add("aeroEndpointMomentZ", e.mappedAero.wrench.momentAtCgNm[2], "N*m", "body +Z", "CG", "mapped instantaneous endpoint yaw moment; distinct from held interval input");
        add("aeroAppliedIntervalMomentZ", e.mappedAeroStep.appliedMz, "N*m", "body +Z", "CG", "actual held RK4 interval yaw input; no six-component consumer");
    } else
        unavailable("aeroMomentZ", "N*m", "no mapped aerodynamic yaw moment selected");
    if (const auto* f = std::get_if<std::shared_ptr<const DynamicFuelAvailable>>(&e.fuel)) {
        scalar("fuelConsumedKg", (*f)->consumedFuelKg, "kg", "accepted public-step fuel inventory delta");
        scalar("fuelRemainingKg", (*f)->remainingFuelKg, "kg", "accepted inventory, fixed vehicle mass");
        scalar("accessoryEnergyJ", (*f)->accessoryEnergyJ, "J", "accepted dynamic accessory work");
        scalar("transmissionLossJ", (*f)->transmissionLossJ, "J", "accepted dynamic transmission dissipation");
        scalar("shaftWorkJ", (*f)->shaftWorkJ, "J", "accepted dynamic shaft work");
        scalar("engineWorkJ", (*f)->engineWorkJ, "J", "accepted dynamic engine work");
        scalar("rearNetWorkJ", (*f)->rearNetWorkJ, "J", "accepted dynamic net rear-port work");
        if (const auto* rate = std::get_if<fuel::AvailableFuel>(&(*f)->endpoint.fuel))
            scalar("fuelRateKgS", rate->fuelRateKgS, "kg/s", "native endpoint fuel rate, identity in modelVersion");
        else
            unavailable("fuelRateKgS", "kg/s", "native endpoint fuel rate unavailable; inspect native fuel diagnostic");
    } else {
        unavailable("fuelConsumedKg", "kg", "no dynamic fuel inventory selected");
        unavailable("fuelRateKgS", "kg/s", "no dynamic fuel-rate model selected");
    }
}
void sample(const std::vector<Backend>& solvers, WorkbenchSnapshot& f) {
    f.sides.clear();
    for (std::size_t i = 0; i < solvers.size(); ++i) {
        WorkbenchSideSnapshot side;
        side.id = i ? "B" : "A";
        std::visit([&](const auto& solver) {
            const auto s = solver.snapshot();
            if constexpr (std::is_same_v<std::decay_t<decltype(s)>, Snapshot>) {
                side.motion = s;
                side.powertrain = solver.config().powertrain;
            } else {
                side.motion = s.motion;
                side.extended = s;
                if (f.model == WorkbenchModel::Dynamic)
                    side.acceptedRecording = s;
                side.powertrain = f.model == WorkbenchModel::Dynamic ? Powertrain::Combustion : solver.config().base.powertrain;
                side.mappedAeroSelected = f.model != WorkbenchModel::Dynamic && solver.config().mappedAero.has_value();
            }
        },
                   solvers[i]);
        spatial(side);
        explain(side);
        f.sides.push_back(std::move(side));
    }
    f.status = status(f.sides.front().motion.status);
}
} // namespace

struct WorkbenchSession::Impl {
    const std::size_t capacity;
    std::vector<Backend> solvers;
    std::shared_ptr<const WorkbenchSnapshot> current = std::make_shared<const WorkbenchSnapshot>();
    std::deque<std::shared_ptr<const WorkbenchSnapshot>> records;
    explicit Impl(std::size_t n) : capacity(n) {
        if (!n)
            reject(WorkbenchErrorCode::InvalidInput, "journal capacity must be positive");
    }
    void sequence(std::uint64_t n) const {
        if (n <= current->lastCommandSequence)
            reject(WorkbenchErrorCode::StaleSequence, "command sequence must strictly increase across resets/prepares");
    }
};
WorkbenchSession::WorkbenchSession(std::size_t n) : impl_(std::make_unique<Impl>(n)) {}
WorkbenchSession::~WorkbenchSession() = default;
void WorkbenchSession::prepare(std::uint64_t seq, WorkbenchRequest request) {
    auto& p = *impl_;
    p.sequence(seq);
    if (p.current->status == WorkbenchStatus::Running)
        reject(WorkbenchErrorCode::InvalidTransition, "prepare requires a non-running public boundary");
    if (request.units != "SI")
        reject(WorkbenchErrorCode::InvalidUnits, "session requires explicit SI units");
    if (p.current->generation == std::numeric_limits<std::uint64_t>::max())
        reject(WorkbenchErrorCode::InvalidInput, "session generation exhausted");
    auto f = std::make_shared<WorkbenchSnapshot>();
    f->generation = p.current->generation + 1;
    f->lastCommandSequence = seq;
    std::vector<Backend> candidates;
    try {
        std::visit([&](const auto& r) {
            using T = std::decay_t<decltype(r)>;
            if constexpr (std::is_same_v<T, DynamicWorkbenchInput>) {
                if (!std::isfinite(r.roadGrade))
                    reject(WorkbenchErrorCode::InvalidInput, "dynamic import grade must be finite");
                if (r.roadGrade != 0)
                    reject(WorkbenchErrorCode::UnsupportedCombination, "dynamic supports flat road only");
                auto prepared = prepareDynamic(r.configuration);
                const auto& identity = dynamicContract(prepared.configuration());
                f->model = WorkbenchModel::Dynamic;
                f->modelVersion = identity.version;
                f->integrator = identity.integrator;
                f->dynamicIdentity = prepared.identity();
                candidates.emplace_back(ExtendedExperiment(prepared.configuration()));
            } else {
                const RunRequest& common = [&]() -> const RunRequest& {
                    if constexpr (std::is_same_v<T, PairRequest>)
                        return r.common;
                    else
                        return r;
                }();
                supported(common, std::is_same_v<T, PairRequest>);
                const auto description = describe(common, "workbench-component");
                f->model = common.extendedModel ? WorkbenchModel::Extended : WorkbenchModel::Legacy;
                f->modelVersion = description.modelVersion;
                f->integrator = description.integrator;
                if constexpr (std::is_same_v<T, PairRequest>) {
                    const auto inputs = preparePairRequests(r);
                    for (const auto& input : inputs)
                        candidates.push_back(backend(input));
                } else
                    candidates.push_back(backend(r));
            }
        },
                   request.input);
        sample(candidates, *f);
    } catch (const WorkbenchError&) {
        throw;
    } catch (const std::exception& e) {
        reject(WorkbenchErrorCode::InvalidInput, e.what());
    }
    std::deque<std::shared_ptr<const WorkbenchSnapshot>> initial{f};
    p.solvers.swap(candidates);
    p.records.swap(initial);
    p.current = std::move(f);
}
void WorkbenchSession::command(std::uint64_t seq, WorkbenchCommand command,
                               std::uint64_t generation, std::uint64_t step) {
    auto& p = *impl_;
    p.sequence(seq);
    if (generation != p.current->generation)
        reject(WorkbenchErrorCode::StaleGeneration, "stale session generation");
    if (step != p.current->acceptedStep)
        reject(WorkbenchErrorCode::StaleStep, "stale public accepted-step sequence");
    const auto state = p.current->status;
    bool advances = false, resets = false;
    switch (command) {
    case WorkbenchCommand::Start:
        if (state != WorkbenchStatus::Ready)
            reject(WorkbenchErrorCode::InvalidTransition, "start requires Ready");
        break;
    case WorkbenchCommand::Resume:
        if (state != WorkbenchStatus::Paused)
            reject(WorkbenchErrorCode::InvalidTransition, "resume requires Paused");
        break;
    case WorkbenchCommand::Pause:
        if (state != WorkbenchStatus::Running)
            reject(WorkbenchErrorCode::InvalidTransition, "pause requires Running");
        break;
    case WorkbenchCommand::SingleStep:
        if (state != WorkbenchStatus::Ready && state != WorkbenchStatus::Paused)
            reject(WorkbenchErrorCode::InvalidTransition, "single-step requires Ready or Paused");
        advances = true;
        break;
    case WorkbenchCommand::Advance:
        if (state != WorkbenchStatus::Running)
            reject(WorkbenchErrorCode::InvalidTransition, "advance requires Running; paused clock cannot advance");
        advances = true;
        break;
    case WorkbenchCommand::Reset:
        if (state == WorkbenchStatus::Unprepared || state == WorkbenchStatus::Running)
            reject(WorkbenchErrorCode::InvalidTransition, "reset requires a prepared non-running boundary");
        if (generation == std::numeric_limits<std::uint64_t>::max())
            reject(WorkbenchErrorCode::InvalidInput, "session generation exhausted");
        resets = true;
        break;
    case WorkbenchCommand::Cancel:
        if (state != WorkbenchStatus::Ready && state != WorkbenchStatus::Paused && state != WorkbenchStatus::Running)
            reject(WorkbenchErrorCode::InvalidTransition, "cancel requires an active prepared session");
        break;
    default:
        reject(WorkbenchErrorCode::InvalidInput, "unknown session command");
    }
    if (advances && p.records.size() == p.capacity)
        reject(WorkbenchErrorCode::CapacityExceeded, "retained journal full; persist and explicitly release a prefix before advancing");
    auto f = std::make_shared<WorkbenchSnapshot>(*p.current);
    f->lastCommandSequence = seq;
    try {
        // Native state is value-owned. Copying a dynamic backend shares only
        // immutable configuration/fuel snapshots; bridge evaluations are pure.
        // Publish neither side, fuel, heat nor journal until all work succeeds.
        auto candidates = p.solvers;
        for (auto& candidate : candidates)
            std::visit([&](auto& solver) {
                switch (command) {
                case WorkbenchCommand::Start:
                case WorkbenchCommand::Resume:
                    solver.start();
                    break;
                case WorkbenchCommand::Pause:
                    solver.pause();
                    break;
                case WorkbenchCommand::SingleStep:
                    if (f->model == WorkbenchModel::Dynamic)
                        solver.start();
                    solver.step();
                    break;
                case WorkbenchCommand::Advance:
                    solver.step();
                    break;
                case WorkbenchCommand::Reset:
                    solver.reset();
                    break;
                case WorkbenchCommand::Cancel:
                    if (state == WorkbenchStatus::Running)
                        solver.pause();
                    break;
                }
            },
                       candidate);
        sample(candidates, *f);
        if (command == WorkbenchCommand::SingleStep && f->model == WorkbenchModel::Dynamic) {
            // Both capture and control pause remain inside the cloned public
            // transaction. A rejected step publishes neither this result nor
            // a fuel/heat/journal change, matching the existing failure path.
            const auto accepted = f->sides.front().extended;
            for (auto& candidate : candidates)
                std::visit([](auto& solver) { solver.pause(); }, candidate);
            sample(candidates, *f);
            f->sides.front().acceptedRecording = accepted;
        }
        if (command == WorkbenchCommand::Cancel)
            f->status = WorkbenchStatus::Cancelled;
        if (advances)
            ++f->acceptedStep;
        if (resets) {
            ++f->generation;
            f->acceptedStep = 0;
            f->diagnostic.clear();
        }
        if (resets) {
            std::deque<std::shared_ptr<const WorkbenchSnapshot>> initial{f};
            p.records.swap(initial);
        } else if (advances)
            p.records.push_back(f);
        p.solvers.swap(candidates);
        p.current = std::move(f);
    } catch (const std::exception& e) {
        // The live backend and accepted journal are untouched. Failure is a
        // control-state publication, never an accepted physical sample.
        auto failed = std::make_shared<WorkbenchSnapshot>(*p.current);
        failed->status = WorkbenchStatus::Failed;
        failed->lastCommandSequence = seq;
        failed->diagnostic = e.what();
        p.current = std::move(failed);
        reject(WorkbenchErrorCode::ExecutionFailed, e.what());
    }
}
std::shared_ptr<const WorkbenchSnapshot> WorkbenchSession::snapshot() const noexcept {
    return impl_->current;
}
std::size_t WorkbenchSession::retainedSamples() const noexcept {
    return impl_->records.size();
}
std::vector<std::shared_ptr<const WorkbenchSnapshot>> WorkbenchSession::journal(std::uint64_t first, std::size_t maximum) const {
    const auto& p = *impl_;
    if (maximum > p.capacity)
        reject(WorkbenchErrorCode::InvalidInput, "journal page exceeds explicit capacity");
    const auto earliest = p.records.empty() ? p.current->acceptedStep + 1 : p.records.front()->acceptedStep;
    if (first < earliest)
        reject(WorkbenchErrorCode::StaleStep, "requested journal prefix has been released");
    std::vector<std::shared_ptr<const WorkbenchSnapshot>> out;
    out.reserve(std::min(maximum, p.records.size()));
    for (const auto& f : p.records)
        if (f->acceptedStep >= first && out.size() < maximum)
            out.push_back(f);
    return out;
}
void WorkbenchSession::releaseJournalPrefix(std::uint64_t generation, std::uint64_t through) {
    auto& p = *impl_;
    if (generation != p.current->generation)
        reject(WorkbenchErrorCode::StaleGeneration, "cannot release another generation");
    if (p.records.empty() || through < p.records.front()->acceptedStep || through > p.records.back()->acceptedStep)
        reject(WorkbenchErrorCode::StaleStep, "release must name an actually retained accepted prefix");
    while (!p.records.empty() && p.records.front()->acceptedStep <= through)
        p.records.pop_front();
}
} // namespace vehicle::app
