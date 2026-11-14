#include "prototype_joint_internal.hpp"
#include <algorithm>
#include <cmath>

namespace vehicle::app::joint {
namespace {
constexpr std::array<double, 7> c{0, 1. / 5, 3. / 10, 4. / 5, 8. / 9, 1, 1};
constexpr std::array<std::array<double, 7>, 7> a{{{}, {1. / 5}, {3. / 40, 9. / 40}, {44. / 45, -56. / 15, 32. / 9}, {19372. / 6561, -25360. / 2187, 64448. / 6561, -212. / 729}, {9017. / 3168, -355. / 33, 46732. / 5247, 49. / 176, -5103. / 18656}, {35. / 384, 0, 500. / 1113, 125. / 192, -2187. / 6784, 11. / 84}}};
constexpr auto b5 = a[6];
constexpr std::array<double, 7> b4{5179. / 57600, 0, 7571. / 16695, 393. / 640, -92097. / 339200, 187. / 2100, 1. / 40};
std::array<int, 4> brakeSide(const PrototypeSnapshot::Data& s) {
    std::array<int, 4> side{};
    for (std::size_t i = 0; i < 4; ++i)
        side[i] = s.mechanical.y[24 + i] > 0 ? 1 : s.mechanical.y[24 + i] < 0 ? -1
                                                                              : 0;
    return side;
}
void brakeDomain(const PrototypeSnapshot::Data& state, const Stage& stage, const Evaluation& evaluation) {
    for (std::size_t i = 0; i < 4; ++i)
        if (stage.mechanical.inputs.brake[i].value > 0 &&
            (evaluation.brakeSide[i] == 0 || evaluation.brakeSide[i] * state.mechanical.y[24 + i] <= 0))
            throw f::FullError(f::ErrorCode::EventUnresolved, "joint.brake", "public session does not admit stop-boundary continuation", evaluation.context, static_cast<component::WheelId>(i));
}
} // namespace
std::shared_ptr<const PrototypeSnapshot> advance(const System& system, const PrototypeSnapshot& accepted, double target) {
    PrototypeSnapshot::Data state;
    state.acceptedSteps = accepted.acceptedSteps();
    state.mechanical = accepted.mechanical();
    state.electrical = accepted.electrical();
    state.thermal = accepted.thermal();
    state.hasElectrical = accepted.hasElectrical();
    state.hasThermal = accepted.hasThermal();
    state.jointIntegrated = true;
    state.thermalBoundaryHeatJ = accepted.thermalBoundaryHeatJ();
    const auto& settings = *system.definition.mechanical.solver;
    const std::string request = "public-step-" + std::to_string(accepted.acceptedSteps() + 1);
    Evaluation evaluation{{state.mechanical.configurationSha256, request, {}, "public-left", state.mechanical.timeS}, brakeSide(state)};
    unsigned acceptedInternal = 0, rejected = 0, consecutive = 0;
    std::vector<PrototypeStepTrace> trace;
    try {
        if (!std::isfinite(target) || !(target > accepted.timeS()) || target > system.definition.endTimeS)
            throw f::FullError(f::ErrorCode::InvalidTargetTime, "joint.target", "target outside frozen run", evaluation.context);
        const auto trialBytes = sizeof(std::array<Stage, 7>) + sizeof(Vector) * 3;
        const auto traceBytes = *settings.maxTrials * (sizeof(PrototypeStepTrace) + 128);
        if (trialBytes > *settings.trialLimitBytes || trialBytes + traceBytes + system.mechanical.evaluationScratchBytes() > *settings.scratchLimitBytes)
            throw f::FullError(f::ErrorCode::ResourceFailure, "joint.scratch", "joint trial/trace exceed frozen memory budget", evaluation.context);
        trace.reserve(*settings.maxTrials);
        auto stages = std::make_unique<std::array<Stage, 7>>();
        double h = *settings.initialInternalStepS;
        while (state.mechanical.timeS < target) {
            if (trace.size() >= *settings.maxTrials)
                throw f::FullError(f::ErrorCode::StepExhausted, "solver.maxTrials", "joint public request budget", evaluation.context);
            trace.emplace_back();
            auto& attempt = trace.back();
            attempt.trialId = request + "/trial" + std::to_string(trace.size());
            attempt.startTimeS = attempt.timeS = state.mechanical.timeS;
            evaluation.brakeSide = brakeSide(state);
            evaluation.context.trialId = attempt.trialId;
            evaluation.context.stageId = attempt.trialId + "/0";
            evaluation.context.timeS = state.mechanical.timeS;
            evaluation.context.progress = f::StepProgress{acceptedInternal, rejected, static_cast<unsigned>(trace.size())};
            (*stages)[0] = evaluate(system, state, evaluation);
            system.mechanical.checkAccepted(state.mechanical, (*stages)[0].mechanical, evaluation.context);
            brakeDomain(state, (*stages)[0], evaluation);
            attempt.stageTimesS[0] = state.mechanical.timeS;
            attempt.completedStages = 1;
            attempt.ratePerS = (*stages)[0].ratePerS;
            const double boundary = system.mechanical.nextTimeBoundary(state.mechanical.timeS, target);
            h = std::min({h, *settings.maxInternalStepS, boundary - state.mechanical.timeS,
                          *settings.safetyFactor * .2 / (*settings.resolutionDivisor * attempt.ratePerS)});
            if (!(h > 0) || !(state.mechanical.timeS + h > state.mechanical.timeS))
                throw f::FullError(f::ErrorCode::StepExhausted, "joint.time", "no representable progress", evaluation.context);
            attempt.stepS = h;
            attempt.timeS = state.mechanical.timeS + h;
            evaluation.context.progress->stepS = h;
            const auto y = pack(state);
            Vector next = y;
            double rateUpper = h;
            for (std::size_t i = 1; i < 7; ++i) {
                Vector ys = y;
                for (std::size_t j = 0; j < y.size(); ++j) {
                    double delta = 0;
                    for (std::size_t k = 0; k < i; ++k)
                        delta += a[i][k] * (*stages)[k].rhs[j];
                    ys[j] += h * delta;
                }
                const double time = i >= 5 ? attempt.timeS : state.mechanical.timeS + c[i] * h;
                const auto candidate = unpack(state, ys, time);
                if (i == 6)
                    next = ys; // The fifth-order endpoint is exactly the evaluated c7 state.
                evaluation.context.stageId = attempt.trialId + "/" + std::to_string(i);
                evaluation.context.timeS = time;
                attempt.stageTimesS[i] = time;
                (*stages)[i] = evaluate(system, candidate, evaluation);
                ++attempt.completedStages;
                brakeDomain(candidate, (*stages)[i], evaluation);
                attempt.ratePerS = std::max(attempt.ratePerS, (*stages)[i].ratePerS);
                rateUpper = .2 / (*settings.resolutionDivisor * attempt.ratePerS);
                if (h > rateUpper)
                    break;
            }
            if (h > rateUpper) {
                attempt.reason = PrototypeTrialReason::RateLimit;
                ++rejected;
                ++consecutive;
                h = std::min(h * .9, rateUpper);
            } else {
                for (std::size_t j = 0; j < y.size(); ++j) {
                    double embedded = 0;
                    for (std::size_t k = 0; k < 7; ++k) {
                        embedded += (b5[k] - b4[k]) * (*stages)[k].rhs[j];
                    }
                    const double error = std::abs(h * embedded) / errorScale(system, j, y[j], next[j]);
                    if (!std::isfinite(next[j]) || !std::isfinite(error))
                        throw f::FullError(f::ErrorCode::NonFiniteEvaluation, "joint.embedded", "nonfinite candidate/error", evaluation.context);
                    auto& norm = j < 38 ? attempt.mechanicalErrorNorm : attempt.auxiliaryErrorNorm;
                    norm = std::max(norm, error);
                }
                attempt.errorNorm = std::max(attempt.mechanicalErrorNorm, attempt.auxiliaryErrorNorm);
                if (attempt.errorNorm > 1) {
                    attempt.reason = PrototypeTrialReason::EmbeddedError;
                    ++rejected;
                    ++consecutive;
                    h *= std::clamp(*settings.safetyFactor * std::pow(attempt.errorNorm, -.2), *settings.minimumFactor, 1.);
                } else {
                    auto candidate = unpack(state, next, attempt.timeS);
                    system.mechanical.checkAccepted(candidate.mechanical, (*stages)[6].mechanical, evaluation.context);
                    state = std::move(candidate);
                    attempt.reason = PrototypeTrialReason::Accepted;
                    ++acceptedInternal;
                    consecutive = 0;
                    h *= attempt.errorNorm == 0 ? *settings.maximumFactor : std::clamp(*settings.safetyFactor * std::pow(attempt.errorNorm, -.2), *settings.minimumFactor, *settings.maximumFactor);
                }
            }
            if (consecutive > *settings.maxConsecutiveRejected)
                throw f::FullError(f::ErrorCode::StepExhausted, "solver.maxConsecutiveRejected", "joint numerical rejection budget", evaluation.context);
        }
        ++state.acceptedSteps;
        state.solverTrace = std::move(trace);
        return std::make_shared<const PrototypeSnapshot>(std::move(state));
    } catch (const std::exception& error) {
        auto failure = std::make_shared<PrototypeJointFailure>();
        failure->stageId = evaluation.context.stageId;
        failure->timeS = evaluation.context.timeS.value_or(state.mechanical.timeS);
        failure->acceptedInternalSteps = acceptedInternal;
        failure->privatePrefix = std::make_shared<const PrototypeSnapshot>(std::move(state));
        failure->trace = std::move(trace);
        if (const auto* mechanical = dynamic_cast<const f::FullError*>(&error)) {
            failure->code = f::errorCodeName(mechanical->code());
            failure->path = mechanical->fieldPath();
        } else if (const auto* electrical = dynamic_cast<const p::ElectricalError*>(&error)) {
            failure->code = p::electricalErrorName(electrical->code());
            failure->path = electrical->path();
        } else if (const auto* thermal = dynamic_cast<const p::ThermalError*>(&error)) {
            failure->code = p::thermalErrorName(thermal->code());
            failure->path = thermal->path();
        } else {
            failure->code = "ResourceFailure";
            failure->path = "joint.advance";
        }
        throw Failure(error.what(), std::move(failure));
    }
}
} // namespace vehicle::app::joint
