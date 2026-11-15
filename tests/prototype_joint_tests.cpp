#include "prototype_session_fixture.hpp"
#include "vehicle/prototype_recording.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

namespace prototype_session_test {
namespace app = vehicle::app;
namespace f = vehicle::component_suspension;
namespace {
void close(double actual, double expected, double absolute = 1e-10) {
    require(std::isfinite(actual) && std::abs(actual - expected) <= absolute,
            "joint conservation mismatch: " + std::to_string(actual) + " vs " + std::to_string(expected));
}
void failedStep(app::PrototypeInteractiveSession& session) {
    try {
        session.step();
    } catch (const app::PrototypeSessionError& e) {
        require(e.code() == app::PrototypeSessionErrorCode::SolverFailure, "expected solver failure");
        return;
    }
    throw std::runtime_error("physical joint request unexpectedly succeeded");
}
void rejectsSnapshot(std::string bytes) {
    try {
        (void)app::PrototypeSnapshot::fromCanonicalBytes(bytes);
    } catch (const std::invalid_argument&) {
        return;
    }
    throw std::runtime_error("malformed snapshot was accepted");
}
std::string replaceField(std::string bytes, const std::string& key, const std::string& value) {
    const auto start = bytes.find(std::to_string(key.size()) + ":" + key);
    require(start != std::string::npos, "test field missing");
    const auto sizeStart = start + std::to_string(key.size()).size() + 1 + key.size();
    const auto colon = bytes.find(':', sizeStart);
    const auto size = std::stoul(bytes.substr(sizeStart, colon - sizeStart));
    bytes.replace(sizeStart, colon + 1 + size - sizeStart, std::to_string(value.size()) + ":" + value);
    return bytes;
}
} // namespace

void jointQuadrature() {
    auto d = definition();
    d.stepS = d.endTimeS = .004;
    d.battery->openCircuitVoltageV.y = {110, 130};
    d.battery->resistanceOhm = {.05, .1, .1, .2};
    app::PrototypeInteractiveSession session(app::preparePrototype(d), 2);
    session.step();
    const auto& s = *session.state().snapshot;
    const auto& e = s.electrical();
    const auto& heat = s.thermal().portHeatJ;
    // Independent port identities for this fixture: Pdc=nu*T+190, Pwheel=.9*nu*T.
    close(e.dcNetJ, s.workJ()[0] / .9 + 190 * d.endTimeS);
    close(heat.at("transmission"), s.workJ()[0] / 9);
    close(heat.at("powertrain-source"), 190 * d.endTimeS);
    close(heat.at("battery-ohmic"), e.ohmicLossJ);
    close(e.chargeOutC, 10000 * (.5 - e.soc), 1e-10);
    const double dz = e.soc - .5;
    const double storedDelta = 10000 * (120 * dz + (20 / .6) * dz * dz / 2);
    close(storedDelta + e.dcNetJ + e.ohmicLossJ, 0, 1e-9);
    const double received = heat.at("powertrain-source") + heat.at("transmission") + heat.at("battery-ohmic");
    close(1000 * (s.thermal().temperatureK - 300) + s.thermalBoundaryHeatJ(), received, 1e-9);
    double time = 0;
    for (const auto& trial : s.solverTrace()) {
        require(trial.startTimeS == time && trial.timeS == time + trial.stepS, "trace does not follow actual private steps");
        if (trial.reason == app::PrototypeTrialReason::Accepted) {
            require(trial.completedStages == 7 && trial.stageTimesS[6] == trial.timeS && trial.errorNorm <= 1,
                    "acceptance omitted the joint endpoint/error check");
            time = trial.timeS;
        }
    }
    require(time == d.endTimeS, "trace does not reach the public endpoint");
    auto changed = d;
    changed.jointSolver.socAbsoluteTolerance *= .5;
    require(app::preparePrototype(changed).identity().canonicalSha256 != session.identity().canonicalSha256,
            "SOC budget missing from frozen identity");
}

void jointAuxiliaryRejection() {
    auto d = definition();
    d.stepS = d.endTimeS = .0001;
    d.mechanical.solver->initialInternalStepS = d.mechanical.solver->maxInternalStepS = .00005;
    d.thermal->heatCapacityJPerK = .01;
    d.thermalInitial.temperatureK = 310;
    d.jointSolver.relativeTolerance = 1e-16;
    d.jointSolver.temperatureAbsoluteToleranceK = 1e-13;
    app::PrototypeInteractiveSession session(app::preparePrototype(d), 2);
    session.step();
    const auto snapshot = session.state().snapshot;
    const auto& trace = snapshot->solverTrace();
    const auto largest = std::max_element(trace.begin(), trace.end(), [](const auto& left, const auto& right) {
        return left.auxiliaryErrorNorm < right.auxiliaryErrorNorm;
    });
    require(largest != trace.end(), "joint run omitted its trial history");
    std::cout << "aux-fixture h=" << largest->stepS << " rate=" << largest->ratePerS
              << " mechanical=" << largest->mechanicalErrorNorm << " auxiliary=" << largest->auxiliaryErrorNorm << '\n';
    const auto rejection = std::find_if(trace.begin(), trace.end(), [](const auto& t) {
        return t.reason == app::PrototypeTrialReason::EmbeddedError && t.auxiliaryErrorNorm > 1 && t.mechanicalErrorNorm <= 1;
    });
    require(rejection != trace.end(), "auxiliary embedded error never controlled a rejection");
    const auto accepted = std::find_if(rejection + 1, trace.end(), [](const auto& t) { return t.reason == app::PrototypeTrialReason::Accepted; });
    require(accepted != trace.end() && accepted->startTimeS == rejection->startTimeS && accepted->stepS < rejection->stepS,
            "rejected auxiliary trial leaked its state or failed to refine");
    std::cout << "aux-reject t=" << rejection->startTimeS << " h=" << rejection->stepS
              << " mechanical=" << rejection->mechanicalErrorNorm << " auxiliary=" << rejection->auxiliaryErrorNorm << '\n';
    // Same reset must reproduce the accepted trajectory, including the numerical rejection history.
    const auto journal = session.journal().bytes();
    session.reset();
    session.step();
    require(session.state().snapshot->canonicalBytes() == snapshot->canonicalBytes() && session.journal().bytes() == journal,
            "rejection left adaptive state across reset");
}

void jointLateMechanicalRollback() {
    auto d = definition();
    d.stepS = .004;
    d.endTimeS = .008;
    d.mechanical.solver->initialInternalStepS = d.mechanical.solver->maxInternalStepS = .00025;
    d.mechanical.domain->q[5]->hi = .00105;
    app::PrototypeInteractiveSession session(app::preparePrototype(d), 3);
    session.step();
    const auto before = session.state();
    const auto journal = session.journal().bytes();
    failedStep(session);
    const auto after = session.state();
    const auto& failure = after.jointFailure;
    require(failure && failure->code == "AngleDomain" && failure->path == "q[5]", "wrong physical late mechanical failure");
    require(failure->acceptedInternalSteps > 0 && failure->timeS > failure->privatePrefix->timeS() &&
                failure->privatePrefix->timeS() > before.snapshot->timeS() && !failure->stageId.empty(),
            "failure did not follow an accepted private prefix");
    require(failure->privatePrefix->electrical().soc != before.snapshot->electrical().soc &&
                failure->privatePrefix->electrical().chargeOutC != before.snapshot->electrical().chargeOutC,
            "private SOC/charge never advanced before mechanical failure");
    require(after.snapshot == before.snapshot && after.lastRecorded == before.lastRecorded &&
                after.snapshot->mechanical() == before.snapshot->mechanical() &&
                after.snapshot->electrical() == before.snapshot->electrical() && after.snapshot->thermal() == before.snapshot->thermal() &&
                after.recordedSamples == before.recordedSamples && after.epoch == before.epoch &&
                after.snapshot->canonicalBytes() == before.snapshot->canonicalBytes() && session.journal().bytes() == journal &&
                !after.recordingComplete && !session.journal().sealed(),
            "late failure leaked public state/journal/anchor");
    std::cout << "mechanical-failure stage=" << failure->stageId << " time=" << failure->timeS
              << " private-time=" << failure->privatePrefix->timeS() << " private-accepted=" << failure->acceptedInternalSteps << '\n';
    session.reset();
    session.step();
    require(session.journal().bytes() == journal && !session.state().jointFailure, "reset resumed a failed private prefix");
    d.mechanical.domain->q[5]->hi = .08;
    app::PrototypeInteractiveSession recovered(app::preparePrototype(d), 3), clean(app::preparePrototype(d), 3);
    finish(recovered);
    finish(clean);
    require(recovered.state().snapshot->canonicalBytes() == clean.state().snapshot->canonicalBytes() &&
                recovered.journal().bytes() == clean.journal().bytes(),
            "clean reruns after domain restoration differ");
}

void jointStageLimits() {
    for (unsigned kind = 0; kind < 3; ++kind) {
        auto d = definition();
        const char* code = kind == 0 ? "CurrentDomain" : kind == 1 ? "PowerDomain"
                                                                   : "NoRealCurrentRoot";
        if (kind == 0)
            d.battery->dischargeCurrentA.hi = 9;
        else if (kind == 1)
            d.thermal->heatTransferCoefficientWPerK = 1;
        else
            d.battery->resistanceOhm = {10, 10, 10, 10};
        app::PrototypeInteractiveSession session(app::preparePrototype(d), 4);
        const auto before = session.state().snapshot;
        const auto journal = session.journal().bytes();
        failedStep(session);
        require(session.state().jointFailure && session.state().jointFailure->code == code &&
                    session.state().jointFailure->acceptedInternalSteps == 0 && session.state().snapshot == before &&
                    session.journal().bytes() == journal,
                "joint stage bypassed a configured physical power/current limit");
    }
}

void jointSnapshotCompatibility() {
    for (bool coupled : {false, true}) {
        auto d = definition();
        if (!coupled) {
            d.battery.reset();
            d.thermal.reset();
        }
        app::PrototypeInteractiveSession session(app::preparePrototype(d), 4);
        session.step();
        const auto& snapshot = *session.state().snapshot;
        const auto& bytes = snapshot.canonicalBytes();
        const auto replay = app::PrototypeSnapshot::fromCanonicalBytes(bytes);
        require(replay->canonicalBytes() == bytes && replay->sha256() == snapshot.sha256() &&
                    replay->solverTrace() == snapshot.solverTrace(),
                "archival bytes/hash/trace did not round-trip");
        require(bytes.starts_with(coupled ? "prototype-snapshot-2" : "prototype-snapshot-1"), "wrong archival schema");
        if (coupled) {
            require(replay->mechanical() == snapshot.mechanical(), "joint archival anchor/state was lost");
            rejectsSnapshot(replaceField(bytes, "trace.count", "4097"));
            rejectsSnapshot(replaceField(bytes, "trace.0.reason", "17"));
            rejectsSnapshot(replaceField(bytes, "trace.0.stages", "8"));
            rejectsSnapshot(replaceField(bytes, "trace.0.h", "-1"));
            rejectsSnapshot(replaceField(bytes, "trace.0.t1", "0"));
            rejectsSnapshot(bytes + "11:trace.count1:0");
        } else {
            vehicle::prototype::PrototypeDynamics mechanical(d.mechanical);
            const auto expected = mechanical.advance(mechanical.initialize(d.initial), {"public-step-1", d.stepS});
            require(snapshot.mechanical() == expected.finalState && session.identity().integrator == f::integratorContract &&
                        snapshot.solverTrace().empty(),
                    "mechanical-only solver/identity changed");
        }
    }
}
} // namespace prototype_session_test
