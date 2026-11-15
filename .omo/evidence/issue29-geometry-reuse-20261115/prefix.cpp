// Bounded equivalence/performance probe: original fixtures, selected baseline/candidate library.
#ifdef COUNT_ALLOCATIONS
#include "alloc_counter.hpp"
#endif
#define main original_test_main
#include PROBE_SOURCE
#undef main
#include <charconv>
#include <chrono>
#include <ctime>
#include <fstream>
#include <bit>
#include <cstdint>
#include <sstream>
#include "vehicle/common/sha256.hpp"
#ifndef PROTOTYPE_PROBE
using namespace full_test;
#endif

std::string stageHash(const f::FullStage& stage) {
    std::ostringstream bits;
    bits << std::hex;
    auto add = [&](double value) { bits << std::bit_cast<std::uint64_t>(value) << ','; };
    auto values = [&](const auto& values) { for (double value : values) add(value); };
    values(stage.rhs); values(stage.massMatrix); values(stage.christoffel);
    values(stage.potentialGradient); values(stage.nonconservativeForce); values(stage.acceleration);
    values(stage.steerTorqueNm); values(stage.springForceN); values(stage.normalLoadN);
    values(stage.spinRelativeRadS); values(stage.omegaAbsoluteRadS); values(stage.mechanicalJacobian);
    values(stage.stagePortTimeDerivative); values(stage.ledgerPowerW);
    for (double value : {stage.kineticEnergyJ, stage.gravityEnergyJ, stage.springEnergyJ,
         stage.radialEnergyJ, stage.potentialEnergyJ, stage.energyJ, stage.powerResidualW,
         stage.energyResidualJ, stage.scaledConditionNumber, stage.solveResidual, stage.RfastPerS,
         stage.massReconstructionResidualJ, stage.forceResidualN, stage.angularMomentumResidualNm}) add(value);
    return vehicle::common::sha256(bits.str());
}

int main(int argc, char** argv) {
    if (argc < 3 || argc > 4) return 2;
    unsigned divisor{};
    const std::string number(argv[1]), scenario(argv[2]);
    auto parsed = std::from_chars(number.data(), number.data() + number.size(), divisor);
    if (parsed.ec != std::errc{} || parsed.ptr != number.data() + number.size() ||
        (divisor != 1 && divisor != 2 && divisor != 4) || (scenario != "mode" && scenario != "drive")) return 2;
    const bool mode = scenario == "mode";
#ifdef PROTOTYPE_PROBE
    auto d = definition(false, mode ? 0 : 2000);
    if (!mode) {
        for (auto& wheel : d.program->wheels) wheel.driveTorqueNm = pulse(80, 2);
        bindProgram(d);
    }
#else
    auto d = definition(mode ? 0 : 2000);
    tight(d);
    if (!mode) {
        for (auto& wheel : d.program->wheels) wheel.driveTorqueNm = pulse(80, 2, 4);
        bindProgram(d);
    }
#endif
    d.solver->resolutionDivisor = divisor;
    d.solver->initialInternalStepS = d.solver->maxInternalStepS = .004 / divisor;
#ifdef PROTOTYPE_PROBE
    const p::PrototypeDynamics model(d);
    auto state = model.initialize(initial(model, mode ? 0 : 3.2, mode ? .005 : 0));
#else
    const f::SevenVerticalVehicle model(d);
    auto init = initial(model, !mode, mode ? .005 : 0);
    if (!mode) for (std::size_t w = 0; w < 4; ++w) setInitial(init.v[10 + w], (1 + 1. / 9) * 3.2 / .32);
    auto state = model.initialize(init);
#endif
    std::ofstream trace;
    if (argc == 4) {
        trace.open(argv[3]);
        if (!trace) return 3;
        trace << std::setprecision(17) << "time_s,h_s,error_norm\n";
    }
    auto stage = model.evaluate(state, "prefix-initial");
    std::cout << std::setprecision(17) << "identity config=" << model.configurationSha256()
              << " initial=" << state.initialStateSha256 << " divisor=" << divisor << " scenario=" << scenario
              << " prefix_only=true duration_s=0.2 Rfast0=" << stage.RfastPerS
              << " rate_cap0=" << .9 * .2 / (divisor * stage.RfastPerS) << " max_h_requested=" << .004 / divisor << std::endl;
    const auto start = std::chrono::steady_clock::now();
    const auto cpu = std::clock();
#ifdef COUNT_ALLOCATIONS
    allocation_probe::enabled.store(true, std::memory_order_relaxed);
#endif
    unsigned accepted{}, rejected{};
    double minH = 1, maxH = 0, maxError = 0;
    for (unsigned sample = 0; sample <= 10; ++sample) {
        std::cout << "row," << state.timeS;
        for (double value : state.y) std::cout << ',' << value;
        for (double value : stage.normalLoadN) std::cout << ',' << value;
        std::cout << ',' << accepted << ',' << rejected << '\n';
        std::cout << "stage_sha256=" << stageHash(stage) << '\n';
        if (sample == 10) break;
        const auto result = model.advance(state, {"diagnostic-prefix", .02 * (sample + 1)});
        if (result.outcome != f::Outcome::TargetReached) return 4;
        for (const auto& step : result.acceptedSteps) {
            maxError = std::max(maxError, step.errorNorm);
            if (argc == 4) trace << step.timeS << ',' << step.stepS << ',' << step.errorNorm << '\n';
        }
        if (sample == 0) std::cout << "first_step=" << result.acceptedSteps.front().stepS << '\n';
        accepted += result.acceptedInternalSteps;
        rejected += result.rejectedTrials;
        minH = std::min(minH, result.minInternalStepS);
        maxH = std::max(maxH, result.maxInternalStepS);
        state = result.finalState;
#ifdef PROTOTYPE_PROBE
        stage = model.evaluate(state, "diagnostic-sample");
#else
        stage = result.endpointStage;
#endif
    }
    if (argc == 4) { trace.flush(); if (!trace) return 3; }
#ifdef COUNT_ALLOCATIONS
    allocation_probe::enabled.store(false, std::memory_order_relaxed);
    std::cout << "allocations calls=" << allocation_probe::calls.load() << " bytes=" << allocation_probe::bytes.load() << " scalar_operator_new_only=true\n";
#endif
    std::cout << "summary accepted=" << accepted << " rejected=" << rejected << " min_h=" << minH
              << " max_h=" << maxH << " max_error_norm=" << maxError
              << " wall_s=" << std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count()
              << " cpu_s=" << double(std::clock() - cpu) / CLOCKS_PER_SEC << " prefix_only=true" << std::endl;
}
