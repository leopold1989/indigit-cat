#include "vehicle/dynamic_application.hpp"
#include "vehicle/extended_csv.hpp"
#include <algorithm>
#include <cmath>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <string_view>

namespace {
using namespace vehicle;
namespace f = vehicle::fuel;
void require(bool ok, const std::string& why) {
    if (!ok)
        throw std::runtime_error(why);
}
void near(double got, double want, const std::string& why, double tol = 1e-10) {
    require(std::isfinite(got) && std::abs(got - want) / std::max(1.0, std::abs(want)) <= tol, why);
}
template <class F>
void throws(F fn, std::string_view reason) {
    try {
        fn();
    } catch (const std::exception& e) {
        require(std::string_view(e.what()).find(reason) != std::string_view::npos,
                "wrong failure: " + std::string(e.what()));
        return;
    }
    throw std::runtime_error("expected failure: " + std::string(reason));
}
f::Metadata src(std::string units) {
    return {f::Provenance::Assumed, "DES-004 independent synthetic fixture", "des004-fixture-v1",
            "des004-synthetic-only", units, units, "2026-10-13", "original mathematical fixture",
            "uncalibrated; mathematical test only", "memory-original"};
}
DynamicFuelConfig fixture(bool back = false) {
    // Every common input, including unused-at-zero geometry/lateral fields,
    // explicit; no ExtendedConfig, factory or EVD candidate values used.
    DynamicChassis chassis{
        {1420, .31, 0, 0, .82, .15, .001, .4, 0, 0},
        321,
        321,
        0,
        250000,
        22000,
        321,
        3.2,
        18000,
        .8,
        2.7,
        0,
        .47,
        1.55,
        1.57,
        .46,
        0,
        0,
        0,
        {1420, 2300, 1.25, 1.45, 57000, 61000},
        src("kg;m;m^2;1;s;K;m;Pa;J/K;kg*m^2;N;m/s;rad;kg*m^2;N/rad")};
    DynamicInitial initial{0, 8, 24, 29, 0, 0, 321, 321, 347, 0, 0, 0, {0, 0}, src("m;m/s;rad/s;rad;K;rad;m;m/s;rad/s")};
    rwd::FixedRwdDefinition trans{
        "des004-fixed", "des004-synthetic-only", "des004-rwd", f::SourcePolicy::Exploratory, {"fixed-positive", src("1")}, {2, src("1")}, {3, src("1")}, {.8, src("1")}, {.75, src("1")}, {rwd::WheelSpeedCapability::ActualWithSlip, src("1")}};
    NetMechanicalMap map{{140, 210}, {0, .8}, {}, {330, 365}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories, src("rad/s;1;N*m;K")};
    for (double w : map.speedAxisRadS)
        for (double u : map.controlAxis)
            map.torqueNm.push_back(back ? -40 : u * (200 + .05 * (w - 174)) - (12 + .01 * (w - 174)));
    f::BsfcMap bsfc{{140, 210}, {40, 100}, {}, {330, 365}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories, src("rad/s;N*m;K;kg/J")};
    for (double w : bsfc.speedAxisRadS)
        for (double t : bsfc.torqueAxisNm)
            bsfc.bsfcKgJ.push_back(1.3e-7 * (1 + .0008 * (w - 174) + .003 * (t - 68)));
    f::FuelModelDefinition fuel{"des004-fuel", "des004-synthetic-only", f::SourcePolicy::Exploratory,
                                f::DeclaredScalar{61, src("rad/s")}, bsfc, std::nullopt, std::nullopt};
    if (back)
        fuel.dfco = f::DfcoRule{{140, 210}, {-10000, 0}, {0, 500}, {330, 365}, true, src("rad/s;W;K;1")};
    return {"des004-dynamic", "des004-synthetic-only", f::SourcePolicy::Exploratory, chassis, initial, trans, map, fuel, {348, f::AccessoryOwnership::ExternalCrankshaftMechanical, src("W")}, {0, .017, src("kg")}, back ? f::Mode::Overrun : f::Mode::FiredCoupled, back ? std::optional<f::DfcoControl>{{true, src("1")}} : std::nullopt, {{6, 12}, {20, 35}, {20, 35}, {300, 350}, {1, 1, 1, 1, 1}, .001, 1e-13, 1e-7, 1e-8, true, src("m/s;rad/s;K;s;kg;J;1")}};
}
const DynamicFuelAvailable& available(const ExtendedSnapshot& s) {
    require(std::holds_alternative<std::shared_ptr<const DynamicFuelAvailable>>(s.fuel), "available typed fuel");
    return *std::get<std::shared_ptr<const DynamicFuelAvailable>>(s.fuel);
}
const f::AvailableFuel& rate(const DynamicFuelAvailable& s) {
    return std::get<f::AvailableFuel>(s.endpoint.fuel);
}

std::vector<double> all(const ExtendedSnapshot& s) {
    const auto& m = s.motion;
    std::vector<double> out{m.timeS, m.positionM, m.speedMps, m.accelerationMps2, m.driveForceN, m.brakeForceN,
                            m.aeroForceN, m.rollingForceN, m.normalForceN, m.gravityForceN, m.shaftSpeedRadS, m.shaftTorqueNm,
                            m.wheelAngleRad, m.mechanicalPowerW, m.kineticEnergyJ, m.workJ, m.dissipatedEnergyJ, m.energyResidualJ,
                            s.sourcePowerW, s.sourceWorkJ, s.slipEnergyJ, s.brakeEnergyJ, s.rollingEnergyJ, s.engineBrakeEnergyJ,
                            s.aeroWorkJ, s.wheelKineticEnergyJ, s.mechanicalEnergyResidualJ, s.tireHeatInputJ, s.tireCoolingJ,
                            s.engineHeatInputJ, s.engineCoolingJ, s.thermalEnergyResidualJ, s.domainReactionN,
                            s.lateralVelocityMps, s.yawRateRadS, s.lateralAccelerationMps2, s.headingRad, s.worldXPositionM, s.lateralPositionM,
                            s.pathRadiusM, s.engineTemperatureK, s.boostFraction, static_cast<double>(s.gear),
                            static_cast<double>(s.shiftPhase), static_cast<double>(s.internalSubsteps),
                            static_cast<double>(s.mappedAero.warnings), static_cast<double>(s.mappedAeroStep.warnings)};
    for (const auto& a : s.axles)
        out.insert(out.end(), {a.wheelSpeedRadS, a.wheelAngleRad, a.longitudinalForceN, a.normalForceN,
                               a.leftNormalForceN, a.rightNormalForceN, a.slipRatio, a.slipVelocityMps, a.slipPowerW, a.tireTemperatureK,
                               a.effectiveFriction, a.driveTorqueNm, a.engineBrakeTorqueNm, a.brakeTorqueNm, a.rollingTorqueNm, a.tireHeatInputW, a.tireCoolingW});
    const auto& q = available(s);
    out.insert(out.end(), {q.remainingFuelKg, q.consumedFuelKg, q.accessoryEnergyJ, q.transmissionLossJ, q.shaftWorkJ,
                           q.engineWorkJ, q.rearNetWorkJ, q.intervalBeginS, q.intervalEndS, static_cast<double>(q.generation),
                           static_cast<double>(q.rejectedTrials), static_cast<double>(q.stageEvaluations), q.minimumInternalStepS});
    return out;
}
void rollback(ExtendedExperiment& e, std::string_view reason) {
    auto before = e.snapshot();
    auto identity = std::get<std::shared_ptr<const DynamicFuelAvailable>>(before.fuel);
    throws([&] { e.step(); }, reason);
    auto after = e.snapshot();
    require(after.motion.status == RunStatus::Failed, "failed lifecycle visible");
    require(all(before) == all(after), "whole public accepted state unchanged");
    require(identity == std::get<std::shared_ptr<const DynamicFuelAvailable>>(after.fuel), "immutable accepted allocation retained");
    throws([&] { e.step(); }, "reset after failure");
}
void initial_oracle() {
    ExtendedExperiment e(fixture());
    const auto s = e.snapshot();
    const auto& q = available(s);
    const auto& p = q.endpoint.mechanical;
    near(s.motion.shaftSpeedRadS, 174, "actual WR coupling");
    near(s.motion.shaftTorqueNm, 66, "net shaft after one accessory");
    near(p.rearTorqueNm, 316.8, "rear actual drive");
    near(p.shaftPowerW, 11484, "Ps");
    near(p.rearPowerW, 9187.2, "Pr");
    near(p.lossPowerW, 2296.8, "loss");
    near(rate(q).enginePowerW, 11832, "Pe");
    near(rate(q).fuelRateKgS, .00153816, "independent BSFC");
    near(s.axles[0].driveTorqueNm, 0, "front transmission zero");
    near(s.axles[0].engineBrakeTorqueNm, 0, "front backdrag zero");
    near(s.axles[0].slipVelocityMps, -.56, "front independent slip");
    near(s.axles[1].slipVelocityMps, .99, "rear independent slip");
    const double nf = 1420 * 9.80665 * .47, nr = 1420 * 9.80665 * .53;
    const double ff = .82 * nf * std::tanh(-1260 / (.82 * nf)), fr = .82 * nr * std::tanh(2227.5 / (.82 * nr));
    near(s.axles[0].normalForceN, nf, "Nf");
    near(s.axles[1].normalForceN, nr, "Nr");
    near(s.axles[0].longitudinalForceN, ff, "tanh front");
    near(s.axles[1].longitudinalForceN, fr, "tanh rear");
    near(s.motion.accelerationMps2, (ff + fr) / 1420, "initial independent derivative");
    near(s.wheelKineticEnergyJ, .5 * 3.2 * (24 * 24 + 29 * 29), "independent WF/WR K0");
    near(s.mechanicalEnergyResidualJ, 0, "actual initial K0");
    require(q.coverage == DynamicCoverage::NotStarted && q.generation == 0, "initial not integrated");
    require(!s.engineThermalAndBoostSupported, "no demo heat or turbo");
    require(!s.gearIndexApplicable, "fixed gear label must not masquerade as demo gear index");
    require(q.endpoint.operatingPoint.source->provenance != f::Provenance::Measured, "derived not measured");
    e.start();
    e.pause();
    require(available(e.snapshot()).consumedFuelKg == 0, "lifecycle does not debit");
    e.step();
    const auto next = e.snapshot();
    const auto& stage = available(next).audit.front();
    // k2 state = initial + h/5*k1: independently check true wheel RHS.
    near(stage.stages[1].rearOmegaRadS, 29 + stage.hS / 5 * (316.8 - .31 * fr) / 3.2, "actual Tr enters wheel ODE");
    near(stage.stages[1].speedMps, 8 + stage.hS / 5 * (ff + fr) / 1420, "actual tire force enters body");
    e.reset();
    require(all(s) == all(e.snapshot()), "reset initializes independent states and ledger");
}
void dynamic_trace() {
    auto run = app::runDynamicToMemory(fixture(), 151);
    require(run.execution == RunStatus::Completed && run.recording == app::MemoryRecordingStatus::Complete &&
                run.samples.size() == 151,
            "D1 .15s actual shared application complete");
    const auto& first = run.samples.front();
    const auto& last = run.samples.back();
    const auto& q = available(last);
    require(q.fixedVehicleMass && !q.chemicalEnergyClosureSupported &&
                q.scientificValidation == f::ScientificValidation::Unvalidated,
            "visible fixed-mass/open-budget/unvalidated snapshot contract");
    require(last.motion.speedMps != first.motion.speedMps && last.axles[1].wheelSpeedRadS != 29 &&
                rate(q).fuelRateKgS != rate(available(first)).fuelRateKgS,
            "not held or snapshot postprocessing");
    near(q.engineWorkJ, q.shaftWorkJ + q.accessoryEnergyJ, "Ee=Es+Ea");
    near(q.shaftWorkJ, q.rearNetWorkJ + q.transmissionLossJ, "Es=Er+Eloss");
    near(q.rearNetWorkJ, last.sourceWorkJ - last.engineBrakeEnergyJ, "Er source minus single backdrag owner");
    near(q.accessoryEnergyJ, 348 * .15, "one accessory quadrature");
    near(q.initialFuelKg - q.remainingFuelKg, q.consumedFuelKg, "stock exact consumption");
    require(std::abs(last.mechanicalEnergyResidualJ) < 1e-6, "declared open mechanical budget only");
    require(q.generation == 150 && q.stageEvaluations >= 7 * last.internalSubsteps, "public generation, real stages");
    std::cout << std::setprecision(17) << "D1 t=.15 v=" << last.motion.speedMps << " WR=" << last.axles[1].wheelSpeedRadS
              << " rate=" << rate(q).fuelRateKgS << " fuel=" << q.consumedFuelKg << " L=" << q.bound.LPerS
              << " ceiling=" << q.bound.maxStepS << " min_h=" << q.minimumInternalStepS
              << " accepted=" << last.internalSubsteps << " rejected=" << q.rejectedTrials << '\n';
    for (double row : q.bound.weightedRowSums)
        std::cout << "L_row " << row << '\n';
}
void stage_quadrature() {
    auto c = fixture();
    c.chassis.base.durationS = .001;
    ExtendedExperiment e(c);
    e.step();
    const auto& q = available(e.snapshot());
    constexpr std::array<double, 7> b5{35. / 384, 0, 500. / 1113, 125. / 192, -2187. / 6784, 11. / 84, 0};
    constexpr std::array<double, 7> b4{5179. / 57600, 0, 7571. / 16695, 393. / 640, -92097. / 339200, 187. / 2100, 1. / 40};
    std::array<double, 6> accepted{};
    for (const auto& a : q.audit) {
        for (std::size_t i = 0; i < 6; ++i) {
            double high = 0, low = 0;
            for (std::size_t j = 0; j < 7; ++j) {
                const auto& z = a.stages[j];
                const double w = 6 * z.rearOmegaRadS;
                const double t = .4 * (200 + .05 * (w - 174)) - (12 + .01 * (w - 174));
                const double independent = 1.3e-7 * (1 + .0008 * (w - 174) + .003 * (t - 68)) * t * w;
                near(z.fuelRateKgS, independent, "independent actual stage fuel mapping");
                high += b5[j] * z.derivatives[i];
                low += b4[j] * z.derivatives[i];
            }
            near(a.fifthIncrement[i], a.hS * high, "independent b5");
            near(a.fourthIncrement[i], a.hS * low, "independent b4");
            if (a.accepted)
                accepted[i] += a.hS * high;
        }
    }
    const std::array<double, 6> ledger{q.consumedFuelKg, q.accessoryEnergyJ, q.transmissionLossJ, q.shaftWorkJ, q.engineWorkJ, q.rearNetWorkJ};
    for (std::size_t i = 0; i < 6; ++i)
        near(ledger[i], accepted[i], "only accepted stage integrals");
    require(q.stageEvaluations == 7 * q.audit.size(), "not held evaluation counter");
}
DynamicFuelConfig tinyFixture(double duration) {
    auto c = fixture();
    c.chassis.base.durationS = duration;
    c.chassis.tireHeatCapacityJPerK = 1000; // J/K; nonzero tiny heat changes stay representable.
    return c;
}
void tiny_terminal() {
    constexpr std::array<long double, 7> b5{35.L / 384, 0, 500.L / 1113, 125.L / 192, -2187.L / 6784, 11.L / 84, 0};
    for (const double duration : {.001 + 5e-13, 5e-13}) {
        const auto c = tinyFixture(duration);
        ExtendedExperiment e(c);
        if (duration > .001)
            e.step();
        const auto before = e.snapshot();
        const auto old = available(before);
        e.step();
        const auto s = e.snapshot();
        const auto& q = available(s);
        require(s.motion.status == RunStatus::Completed && s.motion.timeS == duration &&
                    s.motion.timeS > before.motion.timeS && q.generation == old.generation + 1,
                "one actual tiny public commit at exact requested time");
        require(s.motion.positionM > before.motion.positionM && s.axles[0].wheelAngleRad > before.axles[0].wheelAngleRad &&
                    s.axles[1].wheelAngleRad > before.axles[1].wheelAngleRad,
                "tiny fuel run moves body and both wheels");
        const double tau = duration - before.motion.timeS;
        std::array<long double, 6> integral{};
        long double covered = 0;
        for (const auto& a : q.audit) {
            require(a.hS > 0 && a.beginS >= before.motion.timeS && a.beginS + a.hS <= duration,
                    "real bounded tiny stage interval");
            long double polynomial = 0;
            for (std::size_t j = 0; j < 7; ++j) {
                const auto& z = a.stages[j];
                require(z.timeS >= a.beginS && z.timeS <= a.beginS + a.hS, "stage times inside actual interval");
                const long double w = 6.L * z.rearOmegaRadS;
                const long double torque = 68.L + .01L * (w - 174);
                const long double engine = torque * w, shaft = engine - 348;
                const long double fuel = 1.3e-7L * (1 + .0008L * (w - 174) + .003L * (torque - 68)) * engine;
                const std::array<long double, 6> rates{fuel, 348, .2L * shaft, shaft, engine, .8L * shaft};
                for (std::size_t i = 0; i < 6; ++i) {
                    require(std::abs(z.derivatives[i] - rates[i]) <= 1e-10L * std::abs(rates[i]),
                            "independent synthetic stage port oracle");
                    if (a.accepted)
                        integral[i] += a.hS * b5[j] * rates[i];
                }
                // Rescale local time to [0,1] so quadratic terms exceed roundoff.
                constexpr std::array<long double, 7> nodes{0, 1.L / 5, 3.L / 10, 4.L / 5, 8.L / 9, 1, 1};
                const auto u = nodes[j];
                polynomial += b5[j] * (2 + 3 * u + 5 * u * u);
            }
            require(std::abs(polynomial - (2.L + 1.5L + 5.L / 3)) <= 1e-14L,
                    "quadratic manufactured-rate integral independently exact");
            if (a.accepted)
                covered += a.hS;
        }
        require(std::abs(covered - tau) <= 8 * std::numeric_limits<double>::epsilon() * tau,
                "accepted stage intervals cover complete tiny remainder");
        const std::array<double, 6> left{old.consumedFuelKg, old.accessoryEnergyJ, old.transmissionLossJ,
                                         old.shaftWorkJ, old.engineWorkJ, old.rearNetWorkJ};
        const std::array<double, 6> right{q.consumedFuelKg, q.accessoryEnergyJ, q.transmissionLossJ,
                                          q.shaftWorkJ, q.engineWorkJ, q.rearNetWorkJ};
        for (std::size_t i = 0; i < 6; ++i) {
            const double ulp = std::nextafter(std::abs(left[i]), INFINITY) - std::abs(left[i]);
            require(right[i] > left[i] && std::abs((right[i] - left[i]) - integral[i]) <= 8 * ulp + 1e-10L * std::abs(integral[i]),
                    "accepted-only fuel/work quadrature without whole-run scale masking");
        }
        const double stockUlp = std::nextafter(old.remainingFuelKg, INFINITY) - old.remainingFuelKg;
        require(q.remainingFuelKg < old.remainingFuelKg &&
                    std::abs((old.remainingFuelKg - q.remainingFuelKg) - integral[0]) <= 8 * stockUlp + 1e-10L * integral[0],
                "inventory actually debited once");
        const auto memory = app::runDynamicToMemory(c, 3);
        require(memory.execution == RunStatus::Completed && memory.recording == app::MemoryRecordingStatus::Complete &&
                    memory.samples.size() == q.generation + 1 && all(memory.lastAccepted) == all(s),
                "tiny recording contains initial plus every public fuel commit");
        std::cout << std::setprecision(17) << "tiny tau=" << tau << " dx=" << s.motion.positionM - before.motion.positionM
                  << " fuel=" << right[0] - left[0] << " stock_debit=" << old.remainingFuelKg - q.remainingFuelKg << '\n';
    }
}
void unrepresentable_inventory() {
    auto c = tinyFixture(5e-13);
    c.inventory.fuelKg = std::numeric_limits<double>::max();
    ExtendedExperiment e(c);
    rollback(e, "LostInventoryDecrement");
    const auto memory = app::runDynamicToMemory(c, 3);
    require(memory.execution == RunStatus::Failed && memory.samples.size() == 1 &&
                available(memory.lastAccepted).generation == 0 && available(memory.lastAccepted).consumedFuelKg == 0 &&
                memory.diagnostic.find("LostInventoryDecrement") != std::string::npos,
            "time-representable but inventory-unrepresentable step cannot append a success row");
}
void retry_exhaustion() {
    auto c = fixture();
    c.chassis.base.durationS = .001;
    c.initial.speedMps = .31 * 29;
    c.initial.frontOmegaRadS = c.initial.rearOmegaRadS = 29;
    c.mechanicalMap.torqueNm.assign(4, 2);
    c.fuelModel.bsfc->torqueAxisNm = {1, 3};
    c.fuelModel.bsfc->bsfcKgJ.assign(4, 1e-7);
    c.numerics.fuelAtolKg = c.numerics.workAtolJ = c.numerics.relativeTolerance = 1e-300;
    ExtendedExperiment e(c);
    require(e.snapshot().sourcePowerW == 0 && rate(available(e.snapshot())).fuelRateKgS > 0,
            "steady matched wheels, accessory-only fuel, exact zero thermal RHS");
    rollback(e, "StepExhaustion: 40 embedded-error/domain retries exhausted");
    const auto memory = app::runDynamicToMemory(c, 3);
    require(memory.execution == RunStatus::Failed && memory.samples.size() == 1 &&
                available(memory.lastAccepted).generation == 0 && available(memory.lastAccepted).consumedFuelKg == 0 &&
                memory.diagnostic.find("40 embedded-error/domain retries exhausted") != std::string::npos,
            "continuous embedded rejection is bounded and cannot debit or append");
}
void bsfc_nodes_edges() {
    const auto c = fixture();
    const f::FuelModel model(c.fuelModel);
    for (double w : {140.0, 174.0, 210.0})
        for (double t : {40.0, 68.0, 100.0}) {
            f::ExplicitOperatingPoint p{0, w, w, t, 347, f::Mode::FiredCoupled, src("s;rad/s;N*m;K"),
                                        f::AccessoryInput{0, f::AccessoryOwnership::ExternalCrankshaftMechanical, src("W")}, std::nullopt};
            const auto result = model.evaluate(p);
            const double expected = 1.3e-7 * (1 + .0008 * (w - 174) + .003 * (t - 68)) * t * w;
            near(std::get<f::AvailableFuel>(result).fuelRateKgS, expected, "independent D1 BSFC nodes/edges/interior");
        }
}
void strict_domain_sources() {
    const double inf = std::numeric_limits<double>::infinity();
    auto c = fixture();
    c.initial.rearOmegaRadS = std::nextafter(35.0, inf);
    throws([&] { ExtendedExperiment e(c); }, "InitialStateOutsideCompactDomain");
    c = fixture();
    c.initial.rearOmegaRadS = 35;
    c.mechanicalMap.speedAxisRadS[1] = std::nextafter(210.0, 0.0);
    throws([&] { ExtendedExperiment e(c); }, "MechanicalMapOutOfDomain");
    c = fixture();
    c.initial.rearOmegaRadS = 20;
    c.transmission.gearRatio.value = 61. / 60;
    throws([&] { ExtendedExperiment e(c); }, "StrictlyAboveIdle");
    c = fixture();
    c.initial.rearOmegaRadS = 0;
    throws([&] { ExtendedExperiment e(c); }, "InitialStateOutsideCompactDomain");
    c = fixture();
    c.fuelModel.idleSpeedRadS.reset();
    throws([&] { ExtendedExperiment e(c); }, "MissingIdleSpeed");
    c = fixture();
    c.chassis.source.sourceReference = "";
    throws([&] { ExtendedExperiment e(c); }, "missing source");
    c = fixture();
    c.numerics.source.provenance = static_cast<f::Provenance>(99);
    throws([&] { ExtendedExperiment e(c); }, "invalid provenance");
    c = fixture();
    c.sourcePolicy = f::SourcePolicy::Scientific;
    throws([&] { ExtendedExperiment e(c); }, "ExploratoryOnly");
    c = fixture();
    c.accessory.powerW = inf;
    throws([&] { ExtendedExperiment e(c); }, "NonFinite");
    c = fixture();
    c.mode = f::Mode::DecoupledIdle;
    throws([&] { ExtendedExperiment e(c); }, "FixedForwardCoupledOnly");
    c = fixture();
    // The public port was already checked against independent 68 Nm above.
    // Anchor the representational ULP test to its actual floating-point query,
    // not to a decimal that can differ by one ULP after interpolation.
    const double actualTorque = rate(available(ExtendedExperiment(c).snapshot())).engineTorqueNm;
    c.fuelModel.bsfc->torqueAxisNm[0] = std::nextafter(actualTorque, inf);
    throws([&] { ExtendedExperiment e(c); }, "MapOutOfDomain");
    c = fixture();
    c.fuelModel.bsfc->temperatureK.hi = std::nextafter(347.0, 0.0);
    throws([&] { ExtendedExperiment e(c); }, "ThermalOutOfDomain");
}
void backdrive_dfco() {
    auto c = fixture(true);
    ExtendedExperiment e(c);
    auto s = e.snapshot();
    const auto& q = available(s);
    near(s.motion.shaftTorqueNm, -42, "D2 Ts");
    near(q.endpoint.mechanical.rearTorqueNm, -336, "D2 Tr");
    near(q.endpoint.mechanical.shaftPowerW, -7308, "D2 Ps");
    near(q.endpoint.mechanical.rearPowerW, -9744, "D2 Pr");
    near(q.endpoint.mechanical.lossPowerW, 2436, "D2 loss");
    near(rate(q).enginePowerW, -6960, "D2 Pe");
    require(rate(q).branch == f::Branch::ExplicitDfco && rate(q).fuelRateKgS == 0, "only explicit DFCO zero");
    e.step();
    s = e.snapshot();
    near(available(s).rearNetWorkJ, -s.engineBrakeEnergyJ, "no positive source, unique backdrag");
    near(s.axles[0].engineBrakeTorqueNm, 0, "front no drag");
    auto run = app::runDynamicToMemory(c, 151);
    require(run.execution == RunStatus::Completed && run.recording == app::MemoryRecordingStatus::Complete, "D2 unchanged .15s trajectory");
    std::cout << std::setprecision(17) << "D2 v=" << run.lastAccepted.motion.speedMps
              << " WR=" << run.lastAccepted.axles[1].wheelSpeedRadS
              << " fuel=" << available(run.lastAccepted).consumedFuelKg << '\n';
    c.fuelModel.dfco.reset();
    throws([&] { ExtendedExperiment bad(c); }, "MissingDfco");
    c = fixture(true);
    c.dfcoControl->throttleClosed = false;
    throws([&] { ExtendedExperiment bad(c); }, "UnavailableFuel");
    // Fuel unavailable cannot alter independent mechanical authority.
    rwd::FixedRwdModel mech(c.transmission);
    near(mech.resolve({{29, src("rad/s")}, rwd::ShaftTorque{-42, src("N*m")}}).rearTorqueNm, -336, "DFCO not torque controller");
}
void late_atomicity() {
    auto c = fixture();
    c.chassis.cgHeightM = .4;
    c.chassis.steerAngleRad = .8;
    c.chassis.lateralAssumed.frontCorneringStiffnessNPerRad = 1e6;
    c.chassis.lateralAssumed.rearCorneringStiffnessNPerRad = 1e6;
    // Legal first contact state, with opposing axle lateral forces. Unlike
    // the old vy=0 fixture, this does not fail immediately at RK4 k1.
    c.initial.lateral.lateralVelocityMps = 3.2;
    ExtendedExperiment lateral(c);
    lateral.advance(3);
    require(available(lateral.snapshot()).generation == 3 && available(lateral.snapshot()).consumedFuelKg > 0,
            "late contact failure follows three real fuel commits");
    rollback(lateral, "NonPositiveWheelLoad: front wheel lift (no rollover model): RK4 k4");
    const auto memory = app::runDynamicToMemory(c, 151);
    require(memory.execution == RunStatus::Failed && memory.recording == app::MemoryRecordingStatus::Incomplete &&
                memory.samples.size() == 4 && available(memory.lastAccepted).generation == 3 &&
                memory.diagnostic.find("RK4 k4") != std::string::npos,
            "contact failure cannot append a candidate scientific sample");
    require(all(memory.lastAccepted) == all(memory.samples.back()) &&
                std::get<std::shared_ptr<const DynamicFuelAvailable>>(memory.lastAccepted.fuel) ==
                    std::get<std::shared_ptr<const DynamicFuelAvailable>>(memory.samples.back().fuel),
            "memory recording retains exact accepted motion/loads/energy/fuel pointer");
    std::cout << "late contact accepted=3 records=" << memory.samples.size() << " diagnostic=" << memory.diagnostic << '\n';
    c = fixture();
    c.inventory.fuelKg = 1e-8;
    ExtendedExperiment stock(c);
    rollback(stock, "InsufficientFuelStock");
    c = fixture();
    c.inventory.fuelKg = 1e-8;
    c.numerics.fuelAtolKg = 1e-25;
    c.numerics.relativeTolerance = 1e-15;
    ExtendedExperiment retryStock(c);
    // Same first b5 is over inventory AND over error tolerance: failure must
    // be on that first candidate, not after halving/accepting shorter segments.
    rollback(retryStock, "t=0.001 s: InsufficientFuelStock");
    c = fixture();
    c.inventory.fuelKg = std::numeric_limits<double>::max();
    ExtendedExperiment lost(c);
    rollback(lost, "LostInventoryDecrement");
    c = fixture(); // late within a public step: starting map valid, decreasing WR crosses its boundary
    c.mechanicalMap.speedAxisRadS[0] = 173.95;
    ExtendedExperiment domain(c);
    rollback(domain, "MechanicalMapOutOfDomain");
    c = fixture();
    c.chassis.steerAngleRad = std::numeric_limits<double>::max();
    ExtendedExperiment nonfinite(c);
    rollback(nonfinite, "non-finite");
    c = fixture();
    c.initial.frontAngleRad = std::numeric_limits<double>::max();
    ExtendedExperiment angle(c);
    rollback(angle, "LostIncrement");
    ExtendedExperiment count(fixture());
    throws([&] { count.advance(std::numeric_limits<std::size_t>::max()); }, "count exceeds");
    require(available(count.snapshot()).generation == 0, "resource rejection no public commit");
}
void rejection_no_double_fuel() {
    auto c = fixture();
    c.chassis.base.durationS = .001;
    // Explicit tighter fuel scale, while physical RHS unchanged.
    c.numerics.fuelAtolKg = 1e-25;
    c.numerics.relativeTolerance = 1e-15;
    ExtendedExperiment e(c);
    e.step();
    const auto s = e.snapshot();
    const auto& q = available(s);
    require(q.rejectedTrials > 0, "embedded fuel actively rejects");
    double fuel = 0, allFuel = 0;
    for (const auto& a : q.audit) {
        allFuel += a.fifthIncrement[0];
        if (a.accepted)
            fuel += a.fifthIncrement[0];
    }
    near(q.consumedFuelKg, fuel, "rejected stages not double debit", 1e-14);
    require(allFuel > fuel && q.generation == 1, "one public commit only");
    near(q.remainingFuelKg, .017 - fuel, "inventory once", 1e-14);
    const auto& first = q.audit.front();
    const double massError = std::abs(first.fifthIncrement[0] - first.fourthIncrement[0]) /
                             (c.numerics.fuelAtolKg + c.numerics.relativeTolerance *
                                                          std::max(std::abs(first.fifthIncrement[0]), std::abs(first.fourthIncrement[0])));
    require(!first.accepted && massError > 1, "kg coordinate itself requires rejection");
    std::cout << "fuel-active rejected=" << q.rejectedTrials << " actual_stages=" << q.stageEvaluations
              << " first_mass_error=" << massError << '\n';
}
void negative_quadrature() {
    auto c = fixture();
    c.chassis.base.durationS = .001;
    ExtendedExperiment base(c);
    base.step();
    const auto audit = available(base.snapshot()).audit.front();
    const double peak = 6 * audit.stages[4].rearOmegaRadS;
    const double width = std::abs(peak - 6 * audit.stages[5].rearOmegaRadS) / 20;
    c.fuelModel.bsfc = f::BsfcMap{{140, peak - width, peak, peak + width, 210}, {40, 100}, {1e-7, 1e-7, 1e-7, 1e-7, .01, .01, 1e-7, 1e-7, 1e-7, 1e-7}, {330, 365}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories, src("rad/s;N*m;K;kg/J")};
    // Adversarial map is NOT D1, nor vehicle evidence.
    ExtendedExperiment e(c);
    e.step();
    const auto& q = available(e.snapshot());
    bool negative = false;
    double consumed = 0;
    for (const auto& a : q.audit) {
        for (const auto& stage : a.stages)
            require(stage.fuelRateKgS > 0, "nonnegative physical rates");
        if (a.fifthIncrement[0] < 0) {
            negative = true;
            require(!a.accepted, "negative increment rejected not clamped");
        }
        if (a.accepted) {
            require(a.fifthIncrement[0] >= 0, "accepted nonnegative");
            consumed += a.fifthIncrement[0];
        }
    }
    require(negative && q.rejectedTrials > 0, "real negative b5 adversary");
    near(q.consumedFuelKg, consumed, "bounded retry accepted only");
    std::cout << "negative-quadrature first_b5_kg=" << q.audit.front().fifthIncrement[0]
              << " rejected=" << q.rejectedTrials << " committed_kg=" << q.consumedFuelKg << '\n';
}
void memory_and_compatibility() {
    auto run = app::runDynamicToMemory(fixture(), 1);
    require(run.recording == app::MemoryRecordingStatus::Failed && run.execution != RunStatus::Completed &&
                run.samples.size() == 1 && available(run.lastAccepted).generation == 1,
            "recording full retains executed commit separately");
    auto c = fixture();
    c.chassis.base.durationS = .001;
    run = app::runDynamicToMemory(c, 1);
    require(run.execution == RunStatus::Completed && run.recording == app::MemoryRecordingStatus::Failed, "integration completion not recording completion");
    c = fixture();
    c.inventory.fuelKg = 1e-8;
    run = app::runDynamicToMemory(c, 151);
    require(run.execution == RunStatus::Failed && run.recording == app::MemoryRecordingStatus::Incomplete &&
                available(run.lastAccepted).generation == 0,
            "solver fail not success default");
    ExtendedExperiment e(fixture());
    throws([&] { e.config(); }, "DemoConfigNotAvailable");
    auto old = assumedExtendedDemo();
    ExtendedExperiment demo(old);
    require(std::holds_alternative<FuelNotSelected>(demo.snapshot().fuel), "demo no fake fuel zero");
    throws([&] { demo.dynamicConfig(); }, "NotSelected");
    storage::ExtendedCsvWriter writer("dynamic-rejected-old.csv", old);
    throws([&] { writer.write(e.snapshot()); }, "StageAHasNoLegacyCsvFormat");
    writer.close();
    auto original = e.snapshot();
    auto copied = available(original).configuration;
    c = fixture();
    ExtendedExperiment frozen(c);
    c.mechanicalMap.torqueNm[0] = 100000;
    near(frozen.snapshot().motion.shaftTorqueNm, 66, "configuration frozen no aliases");
    require(copied->configurationId == "des004-dynamic", "snapshot frozen config identity");
}
void bound_and_refinement() {
    auto c = fixture();
    c.chassis.cgHeightM = .8;
    const auto bound = validateDynamicFuel(c);
    require(std::isfinite(bound.LPerS) && bound.LPerS > 0 && bound.minimumAxleLoadN > 0, "finite conservative full compact domain bound");
    // Independent long-double DES row-0 oracle, including temperature columns.
    // Nonzero CG makes omission of the implicit denominator observable.
    const long double mu = .82L, q = static_cast<long double>(c.chassis.cgHeightM) / c.chassis.wheelbaseM;
    const long double N = 1420.L * static_cast<long double>(9.80665);
    const long double transfer = q * mu * N, denom = 1 - 2 * q * mu;
    const std::array<long double, 2> maxLoad{.47L * N + transfer, (1 - .47L) * N + transfer};
    std::array<long double, 5> sums{};
    for (int a = 0; a < 2; ++a) {
        const long double slipMax = std::max(std::abs(.31L * 20 - 12), std::abs(.31L * 35 - 6));
        sums[0] += 18000.L * (1.L / 6 + slipMax / 36);
        sums[1 + a] += 18000.L * .31L / 6;
        sums[3 + a] += mu * maxLoad[a] * .55L / 45;
    }
    long double row0 = 0;
    for (auto b : sums)
        row0 += (b + 2 * mu * q * b / denom) / 1420;
    require(static_cast<long double>(bound.weightedRowSums[0]) >= row0,
            "outward implicit row encloses independent long-double formula");
    std::cout << std::setprecision(17) << "implicit row0=" << bound.weightedRowSums[0]
              << " oracle=" << row0 << " d0=" << denom << '\n';
    auto derivative = [](const ExtendedSnapshot& s) {
        std::array<double, 5> d{s.motion.accelerationMps2, 0, 0, 0, 0};
        for (std::size_t a = 0; a < 2; ++a) {
            const auto& w = s.axles[a];
            d[1 + a] = (w.driveTorqueNm - w.engineBrakeTorqueNm - .31 * w.longitudinalForceN - w.brakeTorqueNm - w.rollingTorqueNm) / 3.2;
            d[3 + a] = (w.tireHeatInputW - w.tireCoolingW) / 22000;
        }
        return d;
    };
    std::array<double, 5> rows{};
    for (std::size_t j = 0; j < 5; ++j) {
        auto lo = c, hi = c;
        constexpr double delta = 1e-4;
        auto field = [&](DynamicFuelConfig& x) -> double& {
            switch (j) {
            case 0:
                return x.initial.speedMps;
            case 1:
                return x.initial.frontOmegaRadS;
            case 2:
                return x.initial.rearOmegaRadS;
            case 3:
                return x.initial.frontTemperatureK;
            default:
                return x.initial.rearTemperatureK;
            }
        };
        field(lo) -= delta;
        field(hi) += delta;
        auto dl = derivative(ExtendedExperiment(lo).snapshot()), dh = derivative(ExtendedExperiment(hi).snapshot());
        for (std::size_t i = 0; i < 5; ++i)
            rows[i] += std::abs(dh[i] - dl[i]) / (2 * delta);
    }
    for (std::size_t i = 0; i < 5; ++i)
        require(rows[i] <= bound.weightedRowSums[i], "finite-difference diagnostic below analytical bound");
    auto scaled = c;
    scaled.numerics.scales = {2, .5, 3, 10, 7};
    const auto scaledBound = validateDynamicFuel(scaled);
    unsigned points = 0;
    for (double v : {6., 8., 12.})
        for (double wf : {20., 35.})
            for (double wr : {24., 34.}) // inside the map-covered compact domain
                for (double temp : {300., 321., 350.}) {
                    auto point = scaled;
                    point.initial.speedMps = v;
                    point.initial.frontOmegaRadS = wf;
                    point.initial.rearOmegaRadS = wr;
                    point.initial.frontTemperatureK = temp;
                    point.initial.rearTemperatureK = 650 - temp;
                    std::array<double, 5> weighted{};
                    const std::array<f::Range, 5> domain{c.numerics.speedMps, c.numerics.frontOmegaRadS,
                                                         c.numerics.rearOmegaRadS, c.numerics.tireTemperatureK, c.numerics.tireTemperatureK};
                    for (std::size_t j = 0; j < 5; ++j) {
                        auto lo = point, hi = point;
                        const auto field = [j](DynamicFuelConfig& x) -> double& {
                            switch (j) {
                            case 0:
                                return x.initial.speedMps;
                            case 1:
                                return x.initial.frontOmegaRadS;
                            case 2:
                                return x.initial.rearOmegaRadS;
                            case 3:
                                return x.initial.frontTemperatureK;
                            default:
                                return x.initial.rearTemperatureK;
                            }
                        };
                        field(lo) = std::max(domain[j].lo, field(lo) - 1e-4);
                        field(hi) = std::min(domain[j].hi, field(hi) + 1e-4);
                        const auto dl = derivative(ExtendedExperiment(lo).snapshot()), dh = derivative(ExtendedExperiment(hi).snapshot());
                        for (std::size_t i = 0; i < 5; ++i)
                            weighted[i] += std::abs(dh[i] - dl[i]) / (field(hi) - field(lo)) * scaled.numerics.scales[j] / scaled.numerics.scales[i];
                    }
                    for (std::size_t i = 0; i < 5; ++i)
                        require(weighted[i] <= scaledBound.weightedRowSums[i], "boundary/signed-slip unequal-scale derivative below global bound");
                    ++points;
                }
    std::cout << "compact finite-difference diagnostic points=" << points << " (not a full-domain proof)\n";
    c.chassis.cgHeightM = 10;
    throws([&] { validateDynamicFuel(c); }, "CannotGuaranteePositiveAxle");
    c = fixture();
    c.numerics.scales[0] = std::numeric_limits<double>::denorm_min();
    throws([&] { validateDynamicFuel(c); }, "NonFinite");
    std::array<std::array<double, 9>, 3> values{};
    for (int i = 0; i < 3; ++i) {
        auto cfg = fixture();
        cfg.chassis.base.stepS = .001 / std::pow(2, i);
        cfg.numerics.maxInternalStepS = .0002 / std::pow(2, i);
        cfg.numerics.fuelAtolKg /= std::pow(8, i);
        cfg.numerics.workAtolJ /= std::pow(8, i);
        cfg.numerics.relativeTolerance /= std::pow(8, i);
        cfg.numerics.captureStageAudit = false;
        auto run = app::runDynamicToMemory(cfg, 601);
        require(run.execution == RunStatus::Completed && run.recording == app::MemoryRecordingStatus::Complete, "unchanged D1 refinement duration/domain");
        const auto& s = run.lastAccepted;
        const auto& q = available(s);
        values[i] = {s.motion.positionM, s.motion.speedMps, s.axles[1].wheelSpeedRadS, q.consumedFuelKg, q.accessoryEnergyJ, q.transmissionLossJ, q.shaftWorkJ, q.engineWorkJ, q.rearNetWorkJ};
        std::cout << std::setprecision(17) << "refine h=" << cfg.chassis.base.stepS << " min_h=" << q.minimumInternalStepS << " substeps=" << s.internalSubsteps << '\n';
    }
    double maxDifference = 0;
    for (std::size_t j = 0; j < 9; ++j) {
        const double d1 = values[1][j] - values[0][j], d2 = values[2][j] - values[1][j];
        near(values[1][j], values[2][j], "last-two <=1% frozen scale SI 1", .01);
        maxDifference = std::max(maxDifference, std::abs(d2) / std::max(1.0, std::abs(values[2][j])));
        std::cout << "refine quantity " << j << " d12=" << d1 << " d23=" << d2
                  << ((d1 * d2 <= 0) ? " [UNVALIDATED] non-monotone/roundoff; no order" : (std::abs(d2) >= std::abs(d1) ? " [UNVALIDATED] non-contracting/roundoff; no order" : " monotone")) << '\n';
    }
    std::cout << "max_last_two_normalized=" << maxDifference << '\n';
}
} // namespace
int main(int argc, char** argv) {
    const std::vector<std::pair<std::string, std::function<void()>>> tests{
        {"tiny_terminal", tiny_terminal}, {"unrepresentable_inventory", unrepresentable_inventory}, {"retry_exhaustion", retry_exhaustion}, {"initial_oracle", initial_oracle}, {"dynamic_trace", dynamic_trace}, {"stage_quadrature", stage_quadrature}, {"bsfc_nodes_edges", bsfc_nodes_edges}, {"strict_domain_sources", strict_domain_sources}, {"backdrive_dfco", backdrive_dfco}, {"late_atomicity", late_atomicity}, {"rejection_no_double_fuel", rejection_no_double_fuel}, {"negative_quadrature", negative_quadrature}, {"memory_compatibility", memory_and_compatibility}, {"bound_refinement", bound_and_refinement}};
    try {
        require(argc == 2, "one named test required");
        for (const auto& [name, fn] : tests)
            if (name == argv[1]) {
                fn();
                std::cout << "PASS " << name << '\n';
                return 0;
            }
        throw std::runtime_error("unknown test");
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << '\n';
        return 1;
    }
}
