#include "aeromap_test_helpers.hpp"
#include "lateral_endpoint_oracle.hpp"
#include <array>
#include <iostream>
#include <limits>
#include <numbers>

namespace {
using namespace vehicle;
using namespace aerotest;

// Independent oracle: no production relative-wind/lookup/bodyWrench helpers.
void analyticSample(const ExtendedConfig& c, double vx, double vy, double heading,
                    const MappedAeroSample& result) {
    const double ux = vx - c.base.windMps * std::cos(heading);
    const double uy = vy + c.base.windMps * std::sin(heading) - c.crossWindMps;
    const double speed = std::sqrt(ux * ux + uy * uy);
    const double p = 101325 * std::pow(1 - 2.25577e-5 * c.altitudeM, 5.25588);
    const double rho = p / (287.05 * c.ambientTemperatureK);
    const auto& map = c.mappedAero->map;
    const auto coeff = map.coefficients.front();
    const double qa = 0.5 * rho * speed * speed * map.referenceAreaM2;
    const double fx = qa * coeff.cx, fy = qa * coeff.cy;
    const double arm = map.momentReferencePointBodyM[0] * fy - map.momentReferencePointBodyM[1] * fx;
    require(std::abs(arm) >= 1, "A1 reference transfer >=1 Nm");
    near(result.relativeX, ux);
    near(result.relativeY, uy);
    near(result.speedMps, speed);
    near(result.betaRad, std::atan2(uy, ux));
    require(result.betaDefined, "nonzero air beta defined");
    near(result.wrench.forceN[0], fx);
    near(result.wrench.forceN[1], fy);
    near(result.wrench.momentAtCgNm[2], qa * map.referenceLengthM * coeff.cmz + arm);
    require(result.wrench.forceN[2] == 0 && result.wrench.momentAtCgNm[0] == 0 &&
                result.wrench.momentAtCgNm[1] == 0,
            "strict unsupported zeros");
}

void a1() {
    for (double cx : {-0.3, 0.3}) {
        auto c = config();
        c.base.windMps = 5;
        c.crossWindMps = -2;
        for (auto& coeff : c.mappedAero->map.coefficients)
            coeff.cx = cx;
        validateMappedAero(*c.mappedAero);
        const auto initial = ExtendedExperiment(c).snapshot();
        analyticSample(c, 20, 0, 0, initial.mappedAero);
        const auto s = evaluateMappedAero(*c.mappedAero, 20, {3, 0.4}, 5, -2, initial.airDensityKgM3);
        analyticSample(c, 20, 3, 0.4, s);
        require(std::signbit(s.wrench.forceN[0]) == std::signbit(cx), "no drag sign wrapper");
    }
}
void a2() {
    auto c = config();
    c.mappedAero->policy = aero::LookupPolicy::Scientific; // domain test, not claimed measured data
    const auto rho = ExtendedExperiment(c).snapshot().airDensityKgM3;
    auto m = *c.mappedAero;
    m.map.validity.speedMps = {10, 30};
    rejects<std::domain_error>([&] { evaluateMappedAero(m, 40, {}, 0, 0, rho); });
    m.map.validity.betaRad = {-0.1, 0.1};
    rejects<std::domain_error>([&] { evaluateMappedAero(m, 20, {5, 0}, 0, 0, rho); });
    m.rideHeightM = 0.3;
    rejects<std::domain_error>([&] { evaluateMappedAero(m, 20, {}, 0, 0, rho); });
    rejects<std::invalid_argument>([&] { validateMappedAero(m); });
    m = *c.mappedAero;
    m.map.validity.pitchRad = {0.1, 0.2};
    rejects<std::domain_error>([&] { aero::lookup(m.map, {20, 0, 0.15, 0, 0}, aero::LookupPolicy::Scientific); });
    rejects<std::invalid_argument>([&] { validateMappedAero(m); });
    m.map.validity.pitchRad = {0, 0};
    m.map.validity.rollRad = {0.1, 0.2};
    rejects<std::domain_error>([&] { aero::lookup(m.map, {20, 0, 0.15, 0, 0}, aero::LookupPolicy::Scientific); });
    rejects<std::invalid_argument>([&] { validateMappedAero(m); });
    m = *c.mappedAero;
    m.policy = aero::LookupPolicy::Exploratory;
    m.map.validity.speedMps = {10, 15};
    m.map.validity.betaRad = {-0.01, 0.01};
    m.rideHeightM = 0.3;
    const auto clamped = evaluateMappedAero(m, 20, {5, 0}, 0, 0, rho);
    require(clamped.warnings == (aero::SpeedClamped | aero::BetaClamped | aero::RideHeightClamped),
            "explicit all-axis exploratory warnings");
}
void a3() {
    auto c = config();
    c.base.dragAreaM2 = 20;
    c.roofDragAreaM2 = 10;
    c.crossWindDragAreaM2 = 20;
    c.crossWindMps = 10;
    auto noMap = c;
    noMap.mappedAero.reset();
    ExtendedExperiment old(noMap), mapped(c);
    const auto legacy = old.snapshot();
    const auto first = mapped.snapshot();
    const double proxyX = -0.5 * legacy.airDensityKgM3 * 30 * 400;
    const double proxyY = 0.5 * legacy.airDensityKgM3 * 20 * 100;
    require(std::abs(proxyX) >= 100 && proxyY >= 100, "A3 large proxy fixture");
    near(legacy.motion.aeroForceN, proxyX);
    analyticSample(c, 20, 0, 0, first.mappedAero);
    near(first.motion.aeroForceN, first.mappedAero.wrench.forceN[0]);
    near(first.motion.normalForceN, c.base.massKg * 9.80665);
    near(first.motion.gravityForceN, -c.base.massKg * 9.80665);
    require(first.axles[0].longitudinalForceN == 0 && first.axles[1].longitudinalForceN == 0,
            "map Fx is not a contact tire force");
    auto baseline = c;
    baseline.base.dragAreaM2 = 0;
    baseline.roofDragAreaM2 = 0;
    baseline.crossWindDragAreaM2 = 0;
    ExtendedExperiment equivalent(baseline);
    old.step();
    mapped.step();
    equivalent.step();
    const auto actual = mapped.snapshot();
    require(snapshotBytes(c, actual) == snapshotBytes(c, equivalent.snapshot()), "replaced proxies have no influence");
    auto params = noMap.lateralAssumed;
    params.massKg = noMap.base.massKg;
    const auto expected = lateral::advance(params, {}, old.snapshot().motion.speedMps, noMap.steerAngleRad,
                                           noMap.base.stepS, {proxyY, 0});
    near(old.snapshot().lateralVelocityMps, expected.lateralVelocityMps);
    near(old.snapshot().yawRateRadS, expected.yawRateRadS);
}
void a4() {
    app::RunRequest desktopDefault;
    require(!desktopDefault.extended.mappedAero && !desktopDefault.aeromap, "default shared desktop request no map");
    for (auto model : {false, true}) {
        const auto request = app::parseOptions(model ? app::Options{{"--model", "extended"}} : app::Options{});
        const auto manifest = app::describe(request, "test");
        require(!request.extended.mappedAero && !manifest.aeromap, "no implicit map");
        require(manifest.manifestSchema == "vehicle-experiment-manifest-1", "old manifest schema");
        if (model) {
            require(manifest.csvSchema == "longitudinal-slip-thermal-8" &&
                        manifest.modelVersion == "assumed-fixed-split-slip-thermal-v0.8",
                    "old version");
            auto c = request.extended;
            c.base.initialSpeedMps = 20;
            c.base.windMps = 3;
            const auto s = ExtendedExperiment(c).snapshot();
            near(s.motion.aeroForceN, -0.5 * s.airDensityKgM3 * c.base.dragAreaM2 * 17 * 17);
            require(s.relativeAirSpeedMps == 17, "old relative air is signed vx-wind");
        }
    }
}

template <class Error>
void atomicFailure(ExtendedConfig c) {
    ExtendedExperiment e(c);
    e.start();
    const auto before = e.snapshot();
    const auto bytes = snapshotBytes(c, before);
    rejects<Error>([&] { e.step(); });
    require(e.snapshot().motion.status == RunStatus::Failed, "explicit Failed status");
    require(snapshotBytes(c, e.snapshot()) == bytes, "failure retains ALL recorded values, warnings, energy, shift, counter and position");
    rejects<std::logic_error>([&] { e.step(); });
    e.reset();
    require(e.snapshot().motion.status == RunStatus::Ready && e.snapshot().internalSubsteps == 0, "reset after failed step");
}
void a5() {
    auto c = config();
    const auto original = c.mappedAero->map;
    const auto rho = ExtendedExperiment(c).snapshot().airDensityKgM3;
    const auto once = evaluateMappedAero(*c.mappedAero, 20, {1, 0.2}, 1, 2, rho);
    for (int i = 0; i < 50; ++i) {
        const auto twice = evaluateMappedAero(*c.mappedAero, 20, {1, 0.2}, 1, 2, rho);
        near(twice.wrench.forceN[0], once.wrench.forceN[0], 0);
        near(twice.wrench.momentAtCgNm[2], once.wrench.momentAtCgNm[2], 0);
    }
    require(c.mappedAero->map.fileHashFnv1a64 == original.fileHashFnv1a64, "hash immutable");
    for (std::size_t i = 0; i < original.coefficients.size(); ++i) {
        const auto a = original.coefficients[i], b = c.mappedAero->map.coefficients[i];
        require(a.cx == b.cx && a.cy == b.cy && a.cz == b.cz && a.cmx == b.cmx && a.cmy == b.cmy && a.cmz == b.cmz, "grid immutable");
    }
    // Scientific failure inside a DP5 stage: positive signed Fx leaves max speed.
    for (auto& n : c.mappedAero->map.coefficients)
        n.cx = 0.3;
    c.mappedAero->policy = aero::LookupPolicy::Scientific;
    c.mappedAero->map.validity.speedMps.hi = 20;
    atomicFailure<std::domain_error>(c);
    // Hold stages and endpoint have beta=0; publication has positive vy.
    c = config();
    c.mappedAero->policy = aero::LookupPolicy::Scientific;
    c.mappedAero->map.validity.betaRad = {-0.01, 1e-8};
    atomicFailure<std::domain_error>(c);
    // A pure force at CG cannot be used as the wheel-lift trigger: task 3
    // removes that fictitious arm. Preserve this former failure as a positive.
    c = config();
    for (auto& n : c.mappedAero->map.coefficients) {
        n.cy = 1000;
        n.cmz = 0;
    }
    c.mappedAero->map.momentReferencePointBodyM = {0, 0, 0};
    ExtendedExperiment cgSide(c);
    cgSide.start();
    cgSide.step();
    require(cgSide.snapshot().motion.status == RunStatus::Running, "pure CG side force no fictitious lift");
    // Actual contact tire forces now trigger lift after RK4/publication; the
    // original complete snapshot/ledger atomicity oracle remains unchanged.
    c = config();
    c.steerAngleRad = .8;
    c.frontTrackM = c.rearTrackM = .5;
    atomicFailure<std::runtime_error>(c);
    // By-value freeze: mutating the caller map cannot affect solver ownership.
    c = config();
    ExtendedExperiment frozen(c);
    for (auto& n : c.mappedAero->map.coefficients)
        n.cx = 1;
    analyticSample(frozen.config(), 20, 0, 0, frozen.snapshot().mappedAero);
    // Failure at a boundary where an upshift would otherwise be committed.
    c = config();
    c.base.initialSpeedMps = 20;
    c.base.durationS = 1;
    c.steerAngleRad = 0.001;
    ExtendedExperiment reference(c);
    reference.advance(800);
    const auto before = reference.snapshot();
    reference.step();
    const auto after = reference.snapshot();
    require(after.gear != before.gear, "fixture actually schedules shift at .8s");
    const double betaLimit = 0.5 * (before.mappedAero.betaRad + after.mappedAero.betaRad);
    c.mappedAero->policy = aero::LookupPolicy::Scientific;
    if (after.mappedAero.betaRad > before.mappedAero.betaRad)
        c.mappedAero->map.validity.betaRad.hi = betaLimit;
    else
        c.mappedAero->map.validity.betaRad.lo = betaLimit;
    ExtendedExperiment failing(c);
    failing.advance(800);
    const auto saved = snapshotBytes(c, failing.snapshot());
    rejects<std::domain_error>([&] { failing.step(); });
    require(failing.snapshot().motion.status == RunStatus::Failed &&
                snapshotBytes(c, failing.snapshot()) == saved,
            "shift/dwell boundary candidate remains atomic");
}
void a9() {
    auto c = config();
    c.base.initialSpeedMps = 0;
    c.base.windMps = 0;
    c.crossWindMps = 0;
    c.mappedAero->map.validity.speedMps = {10, 100};
    c.mappedAero->map.validity.betaRad = {0.1, 0.2};
    c.mappedAero->policy = aero::LookupPolicy::Scientific;
    const auto s = ExtendedExperiment(c).snapshot();
    require(!s.mappedAero.betaDefined && s.mappedAero.betaRad == 0 && s.mappedAero.speedMps == 0 &&
                s.mappedAero.warnings == 0,
            "zero air skips atan2 and lookup despite speed/beta out of bounds");
    for (const auto& a : {s.mappedAero.wrench.forceN, s.mappedAero.wrench.momentAtCgNm})
        for (double v : a)
            require(v == 0, "exact zero wrench");
    require(s.motion.gravityForceN < 0 && s.axles[0].normalForceN > 0, "independent gravity/contact remain");
    // Zero at nonzero ground speed; large proxies cannot leak.
    c = config();
    c.base.windMps = 20;
    c.base.dragAreaM2 = 20;
    const auto zero = ExtendedExperiment(c).snapshot();
    require(zero.motion.aeroForceN == 0 && !zero.mappedAero.betaDefined, "tailwind exact zero");
    c.mappedAero->map.coefficients[0].cz = 1;
    rejects<std::invalid_argument>([&] { ExtendedExperiment bad(c); });
    rejects<std::invalid_argument>([&] { app::parseOptions({{"--model", "extended"}, {"--aeromap", "missing-zero-map"}, {"--aero-policy", "exploratory"}, {"--ride-height-m", "nan"}, {"--initial-speed", "0"}}); });
}
void a10() {
    auto c = config();
    const auto original = *c.mappedAero;
    for (auto member : {&aero::Coefficients::cz, &aero::Coefficients::cmx, &aero::Coefficients::cmy}) {
        *c.mappedAero = original;
        c.mappedAero->map.validity.speedMps.hi = 50; // offending node is outside validity
        c.mappedAero->map.coefficients.back().*member = std::numeric_limits<double>::denorm_min();
        const auto error = rejects<std::invalid_argument>([&] { ExtendedExperiment bad(c); });
        require(error.find("node 7") != std::string::npos && error.find("reference point") != std::string::npos, "node/component diagnostic");
    }
    for (auto member : {&aero::Coefficients::cx, &aero::Coefficients::cy}) {
        *c.mappedAero = original;
        for (auto& n : c.mappedAero->map.coefficients)
            n = {};
        c.mappedAero->map.coefficients.back().*member = std::numeric_limits<double>::denorm_min();
        c.mappedAero->map.momentReferencePointBodyM[2] = std::numeric_limits<double>::denorm_min();
        require(rejects<std::invalid_argument>([&] { ExtendedExperiment bad(c); }).find("induced") != std::string::npos,
                "factor check rejects even underflow product");
    }
    for (bool roll : {false, true}) {
        *c.mappedAero = original;
        (roll ? c.mappedAero->map.validity.rollRad : c.mappedAero->map.validity.pitchRad) = {-0.1, 0.1};
        rejects<std::invalid_argument>([&] { ExtendedExperiment bad(c); });
    }
    const auto six = aero::importAeroMap(VEHICLE_SIX_MAP); // remains generally importable
    aero::validate(six);
    c.mappedAero = MappedAeroConfig{six, aero::LookupPolicy::Exploratory, 0.12};
    require(rejects<std::invalid_argument>([&] { ExtendedExperiment bad(c); }).find("Cz") != std::string::npos, "original six-component fixture rejected by consumer");
}
void appliedVsSampled() {
    for (double sign : {1., -1.}) {
        std::array<std::array<double, 7>, 3> result{};
        for (std::size_t level = 0; level < 3; ++level) {
            auto c = config();
            c.base.powertrain = Powertrain::Electric;
            c.frontDriveTorqueFraction = 0;
            c.base.throttle = c.base.rollingCoefficient = 0;
            c.accessoryPowerW = 0;
            c.base.stepS = .004 / std::pow(2., level); // s, frozen three-grid sequence
            c.base.durationS = .04;                    // s, common endpoint
            c.base.windMps = 3;
            c.crossWindMps = sign * 2;
            c.steerAngleRad = sign * .01;
            auto& map = c.mappedAero->map;
            map.momentReferencePointBodyM = {0, 0, 0}; // CG input, no second arm
            for (std::size_t k = 0; k < map.coefficients.size(); ++k) {
                const double beta = map.betaAxisRad[(k / map.rideHeightAxisM.size()) % map.betaAxisRad.size()];
                map.coefficients[k] = {0, sign * .1 + .3 * beta, 0, 0, 0, sign * .01 + .02 * beta};
            }
            ExtendedExperiment e(c);
            require(!e.snapshot().mappedAeroStep.intervalDefined && e.snapshot().lateralAccelerationMps2 == 0,
                    "t0 not an endpoint interval");
            endpoint_test::Pair state{};
            double heading = 0, maxGap = 0;
            const double m = c.base.massKg + c.payloadKg, normal = m * 9.80665;
            const auto sample = [&](double vy, double psi) -> endpoint_test::Pair {
                const double ux = 20 - 3 * std::cos(psi), uy = vy + 3 * std::sin(psi) - sign * 2;
                const double beta = std::atan2(uy, ux);
                const double qa = .5 * e.snapshot().airDensityKgM3 * (ux * ux + uy * uy) * 2;
                return {qa * (sign * .1 + .3 * beta), qa * 3 * (sign * .01 + .02 * beta)};
            };
            while (e.snapshot().motion.status != RunStatus::Completed) {
                const double begin = e.snapshot().motion.timeS;
                const auto applied = sample(state[0], heading);
                e.step();
                const auto s = e.snapshot();
                const double dt = s.motion.timeS - begin;
                state = endpoint_test::matrixStep(c, state, 20, dt, applied[0], applied[1]);
                heading += state[1] * dt;
                const auto published = sample(state[0], heading);
                near(s.lateralVelocityMps, state[0], 1e-10, 1);
                near(s.yawRateRadS, state[1], 1e-10, 1);
                near(s.headingRad, heading, 1e-10, 1);
                near(s.mappedAeroStep.appliedY, applied[0], 1e-10, normal);
                near(s.mappedAeroStep.appliedMz, applied[1], 1e-10, normal * c.wheelbaseM);
                near(s.mappedAero.wrench.forceN[1], published[0], 1e-10, normal);
                near(s.mappedAero.wrench.momentAtCgNm[2], published[1], 1e-10, normal * c.wheelbaseM);
                const double contact = endpoint_test::contactY(c, 20, state);
                maxGap = std::max(maxGap, std::abs(published[0] - applied[0]));
                if (begin == 0)
                    std::cout << "applied=" << applied[0] << " sampled=" << published[0]
                              << " ay=" << s.lateralAccelerationMps2 << " oracle=" << (contact + applied[0]) / m << '\n';
                near(s.lateralAccelerationMps2, (contact + applied[0]) / m, 1e-10, 9.80665);
                double roll = 0;
                for (std::size_t a = 0; a < 2; ++a) {
                    const auto& axle = s.axles[a];
                    const double track = a == 0 ? c.frontTrackM : c.rearTrackM;
                    const double share = a == 0 ? c.frontRollStiffnessFraction : 1 - c.frontRollStiffnessFraction;
                    const double moment = (axle.rightNormalForceN - axle.leftNormalForceN) * track / 2;
                    near(axle.leftNormalForceN + axle.rightNormalForceN, axle.normalForceN, 1e-10, normal);
                    near(moment, share * c.cgHeightM * contact, 1e-10, normal * c.wheelbaseM);
                    require(axle.leftNormalForceN > 0 && axle.rightNormalForceN > 0, "positive mapped contact");
                    roll += moment;
                }
                near(roll, c.cgHeightM * contact, 1e-10, normal * c.wheelbaseM);
            }
            require(maxGap > 1e-6, "beta/heading-varying sampled force actually differs from applied input");
            std::cout << "applied/sample sign=" << sign << " step=" << c.base.stepS << " max_force_gap_N=" << maxGap << '\n';
            const auto s = e.snapshot();
            result[level] = {s.lateralVelocityMps, s.yawRateRadS, s.lateralAccelerationMps2,
                             s.axles[0].leftNormalForceN, s.axles[0].rightNormalForceN,
                             s.axles[1].leftNormalForceN, s.axles[1].rightNormalForceN};
        }
        const double normal = config().base.massKg * 9.80665;
        const std::array<double, 7> scales{1, 1, 9.80665, normal, normal, normal, normal};
        for (std::size_t j = 0; j < scales.size(); ++j) {
            near(result[1][j], result[2][j], .01, scales[j]);
            std::cout << "mapped endpoint refinement quantity=" << j << " coarse_difference=" << result[1][j] - result[0][j]
                      << " fine_difference=" << result[2][j] - result[1][j] << " (no formal order claim)\n";
        }
    }
}

void convergence() {
    std::array<std::array<double, 7>, 3> result{};
    for (int level = 0; level < 3; ++level) {
        auto c = config();
        c.base.stepS = 0.004 / std::pow(2, level);
        c.base.durationS = 0.2;
        c.base.powertrain = Powertrain::Electric;
        c.frontDriveTorqueFraction = 0;
        c.steerAngleRad = 0.002;
        c.crossWindMps = 1;
        ExtendedExperiment e(c);
        while (e.snapshot().motion.status != RunStatus::Completed)
            e.step();
        const auto s = e.snapshot();
        result[level] = {s.motion.speedMps, s.lateralVelocityMps, s.yawRateRadS, s.headingRad,
                         s.worldXPositionM, s.lateralPositionM, s.aeroWorkJ};
    }
    constexpr std::array<double, 7> scales{1, 1, 1, 1, 1, 1, 1}; // SI 1 m/s, rad/s, rad, m, J, frozen before execution
    for (std::size_t i = 0; i < 7; ++i) {
        const auto coarse = result[1][i] - result[0][i], fine = result[2][i] - result[1][i];
        near(result[1][i], result[2][i], 0.01, scales[i]);
        std::cout << "split quantity " << i << " last_difference=" << std::abs(fine) / std::max(std::abs(result[2][i]), scales[i]);
        if (coarse * fine < 0 || std::abs(fine) > std::abs(coarse) * 1.2 + 1e-8)
            std::cout << " UNVALIDATED non-monotone split refinement; no formal order";
        std::cout << '\n';
    }
    // High coefficient slope: only bounded finite success OR explicit failed state.
    auto c = config();
    for (std::size_t i = 4; i < 8; ++i)
        c.mappedAero->map.coefficients[i].cx = -100;
    ExtendedExperiment stress(c);
    try {
        stress.step();
        require(std::isfinite(stress.snapshot().motion.speedMps), "finite stress success");
    } catch (const std::runtime_error&) {
        require(stress.snapshot().motion.status == RunStatus::Failed, "bounded stress failure");
    }
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 2, "case required");
        const std::string name = argv[1];
        if (name == "a1_analytic")
            a1();
        else if (name == "a2_domain")
            a2();
        else if (name == "a3_ownership")
            a3();
        else if (name == "a4_default_preservation")
            a4();
        else if (name == "a5_atomicity")
            a5();
        else if (name == "a9_zero_air")
            a9();
        else if (name == "a10_unsupported")
            a10();
        else if (name == "split_convergence")
            convergence();
        else if (name == "applied_vs_sampled")
            appliedVsSampled();
        else
            throw std::invalid_argument("unknown case " + name);
        std::cout << name << " passed (UNVALIDATED vehicle)\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
