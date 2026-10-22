#include "vehicle/extended.hpp"
#include "vehicle/extended_csv.hpp"
#include "vehicle/detail/contact_load.hpp"
#include "lateral_endpoint_oracle.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <exception>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numbers>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using namespace vehicle;
constexpr double g = 9.80665;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

void near(double actual, double expected, double tolerance, double scale,
          const std::string& message) {
    require(std::isfinite(actual) && std::isfinite(expected), message + ": non-finite");
    const double error = std::abs(actual - expected) / std::max(scale, std::abs(expected));
    require(error <= tolerance, message + ": actual=" + std::to_string(actual) +
                                    " expected=" + std::to_string(expected) + " normalized=" + std::to_string(error));
}

std::vector<double> values(const ExtendedSnapshot& s) {
    const auto& m = s.motion;
    std::vector<double> v{m.timeS, m.positionM, m.speedMps, m.accelerationMps2,
                          m.driveForceN, m.brakeForceN, m.aeroForceN, m.rollingForceN, m.normalForceN,
                          m.gravityForceN, m.shaftSpeedRadS, m.shaftTorqueNm, m.wheelAngleRad,
                          m.mechanicalPowerW, m.kineticEnergyJ, m.workJ, m.dissipatedEnergyJ,
                          m.energyResidualJ, s.relativeAirSpeedMps, s.airDensityKgM3, s.boostFraction,
                          s.engineTemperatureK, s.engineHeatInputW, s.engineCoolingW, s.engineTorqueFactor,
                          s.sourcePowerW, s.driveTorqueNm, s.engineBrakeTorqueNm, s.slipEnergyJ,
                          s.brakeEnergyJ, s.rollingEnergyJ, s.engineBrakeEnergyJ, s.aeroWorkJ,
                          s.sourceWorkJ, s.wheelKineticEnergyJ, s.mechanicalEnergyResidualJ,
                          s.tireHeatInputJ, s.tireCoolingJ, s.engineHeatInputJ, s.engineCoolingJ,
                          s.thermalEnergyResidualJ, s.domainReactionN, s.frontDriveTorqueFraction};
    for (const auto& a : s.axles) {
        v.insert(v.end(), {a.wheelSpeedRadS, a.wheelAngleRad, a.longitudinalForceN,
                           a.normalForceN, a.slipRatio, a.slipVelocityMps, a.slipPowerW,
                           a.tireTemperatureK, a.effectiveFriction, a.driveTorqueNm, a.engineBrakeTorqueNm, a.brakeTorqueNm,
                           a.rollingTorqueNm, a.tireHeatInputW, a.tireCoolingW,
                           a.leftNormalForceN, a.rightNormalForceN});
    }
    v.insert(v.end(), {s.lateralVelocityMps, s.yawRateRadS, s.lateralAccelerationMps2,
                       s.headingRad, s.lateralPositionM, s.worldXPositionM});
    return v;
}

void check(const ExtendedConfig& c, const ExtendedSnapshot& s) {
    for (double v : values(s))
        require(std::isfinite(v), "every snapshot field finite");
    const double mass = c.base.massKg + c.payloadKg;
    require(s.motion.timeS >= 0 && s.motion.timeS <= c.base.durationS, "bounded time");
    require(s.motion.speedMps >= 0 && s.motion.positionM >= 0, "forward domain");
    require(s.gear >= 1 && s.gear <= static_cast<int>(c.gearRatios.size()), "valid gear");
    near(s.frontDriveTorqueFraction, c.frontDriveTorqueFraction, 1e-12, 1, "frozen split");
    require(s.shiftPhase == ShiftPhase::Engaged || s.shiftPhase == ShiftPhase::TorqueCut,
            "valid shift phase");
    require(s.boostFraction >= 0 && s.boostFraction <= 1, "bounded boost");
    near(s.motion.normalForceN, mass * g, 1e-12, 1, "static support once");
    near(s.motion.gravityForceN, -mass * g, 1e-12, 1, "gravity once");
    double contact = 0;
    double wheelK = 0;
    double sourcePower = 0;
    double engineBrakePower = 0;
    double coupledWheelOmega = 0;
    for (std::size_t axle = 0; axle < s.axles.size(); ++axle) {
        const auto& a = s.axles[axle];
        const double fraction = axle == 0 ? c.frontDriveTorqueFraction : 1 - c.frontDriveTorqueFraction;
        require(a.wheelSpeedRadS >= 0, "nonnegative active wheel state without clamping");
        require(a.slipPowerW >= 0, "s*Fx is dissipative for either slip sign");
        require(a.effectiveFriction > 0, "smooth positive grip");
        require(a.normalForceN >= 0 && a.normalForceN <= mass * g,
                "axle vertical load bounded by total weight");
        near(a.slipVelocityMps, c.base.wheelRadiusM * a.wheelSpeedRadS - s.motion.speedMps, 1e-12, 1, "signed slip velocity");
        near(a.slipRatio, a.slipVelocityMps / std::max(s.motion.speedMps, c.slipRegularizationMps), 1e-12, 1, "signed slip");
        const double limit = a.effectiveFriction * a.normalForceN;
        near(a.longitudinalForceN, limit * std::tanh(c.tireStiffnessN * a.slipRatio / limit), 1e-12, 1, "tanh tire force, no reserved traction budget");
        near(a.slipPowerW, a.slipVelocityMps * a.longitudinalForceN, 1e-12, 1,
             "actual slip heat power");
        near(a.tireHeatInputW, 0.8 * a.slipPowerW, 1e-12, 1, "80% tire heat input");
        require(a.brakeTorqueNm * a.wheelSpeedRadS >= 0 &&
                    a.rollingTorqueNm * a.wheelSpeedRadS >= 0,
                "passive resistance power");
        near(a.driveTorqueNm, fraction * s.driveTorqueNm, 1e-12, 1, "fixed axle drive split");
        near(a.engineBrakeTorqueNm, fraction * s.engineBrakeTorqueNm, 1e-12, 1,
             "engine brake uses identical fixed split");
        sourcePower += a.driveTorqueNm * a.wheelSpeedRadS;
        engineBrakePower += a.engineBrakeTorqueNm * a.wheelSpeedRadS;
        coupledWheelOmega += fraction * a.wheelSpeedRadS;
        contact += a.longitudinalForceN;
        wheelK += 0.5 * c.wheelInertiaKgM2 * a.wheelSpeedRadS * a.wheelSpeedRadS;
    }
    near(s.axles[0].normalForceN + s.axles[1].normalForceN, mass * g, 1e-9, mass * g,
         "vertical load conserved across axles");
    require(std::isfinite(s.yawRateRadS) && std::isfinite(s.lateralVelocityMps) &&
                std::isfinite(s.lateralAccelerationMps2) && std::isfinite(s.pathRadiusM) &&
                std::isfinite(s.headingRad) && std::isfinite(s.lateralPositionM) &&
                std::isfinite(s.steerAngleRad),
            "lateral snapshot fields finite");
    require(std::abs(s.steerAngleRad) <= 0.8 + 1e-12, "steer within validated range");
    near(s.motion.accelerationMps2, (contact + s.motion.aeroForceN + s.domainReactionN) / mass, 1e-11, 1, "only contact+aero+explicit domain support moves body");
    near(s.motion.driveForceN, s.driveTorqueNm / c.base.wheelRadiusM, 1e-12, 1,
         "driveForce is labeled torque-equivalent, not contact");
    near(s.axles[0].driveTorqueNm + s.axles[1].driveTorqueNm, s.driveTorqueNm,
         1e-12, 1, "sum axle drive torques");
    near(s.axles[0].engineBrakeTorqueNm + s.axles[1].engineBrakeTorqueNm, s.engineBrakeTorqueNm,
         1e-12, 1, "sum axle engine brake torques");
    const double gearing = c.base.powertrain == Powertrain::Electric ? 9 : c.finalDriveRatio * c.gearRatios[static_cast<std::size_t>(s.gear - 1)];
    near(s.motion.shaftSpeedRadS, gearing * coupledWheelOmega, 1e-12, 1,
         "actual split-weighted shaft kinematics, no idle floor");
    near(s.sourcePowerW, sourcePower, 1e-12, 1, "sum delivered axle source powers");
    near(s.sourcePowerW, s.driveTorqueNm * coupledWheelOmega, 1e-12, 1, "weighted wheel power");
    near(s.sourcePowerW, s.motion.shaftTorqueNm * s.motion.shaftSpeedRadS, 1e-12, 1,
         "ideal shaft/unequal axle power closure");
    require(engineBrakePower >= 0, "engine braking remains passive");
    if (c.base.powertrain == Powertrain::Combustion && c.base.throttle <= 1e-6 &&
        s.shiftPhase == ShiftPhase::Engaged) {
        const double idle = 800 * (2 * std::numbers::pi / 60);
        const double expectedDrag = gearing * (22 + 0.018 * (std::max(idle, s.motion.shaftSpeedRadS) - idle)) *
                                    std::tanh(coupledWheelOmega * c.base.wheelRadiusM / 0.1);
        near(s.engineBrakeTorqueNm, expectedDrag, 1e-12, 1, "weighted passive engine drag law");
    }
    near(s.motion.mechanicalPowerW, s.sourcePowerW, 1e-12, 1, "common wheel power label");
    near(s.motion.wheelAngleRad, s.axles[1].wheelAngleRad, 1e-12, 1,
         "rear display angle, not pos/R");
    near(s.wheelKineticEnergyJ, wheelK, 1e-12, 1, "both wheel group inertias");
    near(s.motion.kineticEnergyJ, 0.5 * mass * s.motion.speedMps * s.motion.speedMps,
         1e-12, 1, "common translational K");
    near(s.relativeAirSpeedMps, s.motion.speedMps - c.base.windMps, 1e-12, 1,
         "air velocity sign");
    near(s.motion.aeroForceN, -0.5 * s.airDensityKgM3 * (c.base.dragAreaM2 + c.roofDragAreaM2) * s.relativeAirSpeedMps * std::abs(s.relativeAirSpeedMps), 1e-12, 1, "dry atmosphere relative aero");
}

struct Budget {
    double mechanical = 0;
    double thermal = 0;
    void sample(const ExtendedConfig& c, const ExtendedSnapshot& s) {
        // Predefined normalization: 1000 J floor, initial total K plus all
        // absolute external/dissipative work; thermal uses all heat throughput.
        // This formula is fixed before running, never selected from results.
        const double initialOmega = c.base.initialSpeedMps / c.base.wheelRadiusM;
        const double initialK = 0.5 * (c.base.massKg + c.payloadKg) *
                                    c.base.initialSpeedMps * c.base.initialSpeedMps +
                                c.wheelInertiaKgM2 * initialOmega * initialOmega;
        const double mech = std::max(1000.0, initialK + std::abs(s.sourceWorkJ) +
                                                 std::abs(s.aeroWorkJ) + s.motion.dissipatedEnergyJ);
        const double therm = std::max(1000.0, s.tireHeatInputJ +
                                                  std::abs(s.tireCoolingJ) + s.engineHeatInputJ + std::abs(s.engineCoolingJ));
        mechanical = std::max(mechanical, std::abs(s.mechanicalEnergyResidualJ) / mech);
        thermal = std::max(thermal, std::abs(s.thermalEnergyResidualJ) / therm);
    }
    void report(const std::string& name) const {
        std::cout << name << " max normalized mechanical=" << mechanical
                  << " thermal=" << thermal << " (required <=0.001)\n";
        require(mechanical <= 0.001 && thermal <= 0.001, name + " 0.1% budget");
    }
};

ExtendedSnapshot finish(ExtendedExperiment& e,
                        const std::function<void(const ExtendedSnapshot&)>& observer = {}) {
    e.start();
    const auto& c = e.config();
    const std::size_t bound = static_cast<std::size_t>(std::ceil(c.base.durationS /
                                                                 c.base.stepS)) +
                              2;
    ExtendedSnapshot previous = e.snapshot();
    check(c, previous);
    std::size_t accepted = 0;
    while (e.snapshot().motion.status != RunStatus::Completed && accepted < bound) {
        e.step();
        const auto s = e.snapshot();
        check(c, s);
        require(s.internalSubsteps > previous.internalSubsteps, "all accepted substeps counted");
        require(s.slipEnergyJ >= previous.slipEnergyJ &&
                    s.brakeEnergyJ >= previous.brakeEnergyJ &&
                    s.rollingEnergyJ >= previous.rollingEnergyJ &&
                    s.engineBrakeEnergyJ >= previous.engineBrakeEnergyJ &&
                    s.tireHeatInputJ >= previous.tireHeatInputJ &&
                    s.engineHeatInputJ >= previous.engineHeatInputJ,
                "all accepted quadratures monotone");
        ++accepted;
        near(s.motion.timeS, std::min(c.base.durationS, accepted * c.base.stepS),
             1e-13, 1, "accepted public grid, no dropped steps");
        if (observer)
            observer(s);
        previous = s;
    }
    require(previous.motion.status == RunStatus::Completed, "bounded completion");
    require(previous.motion.timeS == c.base.durationS, "exact shortened terminal duration");
    require(accepted == static_cast<std::size_t>(std::ceil(c.base.durationS / c.base.stepS)),
            "every expected public step accepted");
    require(previous.internalSubsteps >= accepted, "cumulative internal count");
    return previous;
}

ExtendedConfig losslessEV() {
    auto c = assumedExtendedDemo(Powertrain::Electric);
    c.base.throttle = 0;
    c.base.dragAreaM2 = 0;
    c.base.rollingCoefficient = 0;
    c.accessoryPowerW = 0;
    return c;
}

void tinyTerminal() {
    for (const double duration : {.001 + 5e-13, 5e-13}) {
        auto c = losslessEV();
        c.base.initialSpeedMps = 20; // m/s, assumed constant-motion oracle
        c.base.stepS = .001;         // s
        c.base.durationS = duration;
        ExtendedExperiment e(c);
        if (duration > c.base.stepS)
            e.step();
        const auto before = e.snapshot();
        const double tau = duration - before.motion.timeS;
        // DES-030 O7: fixed from analytic x_begin, never measured residuals.
        const double xb = 20 * before.motion.timeS;
        const double ulp = std::nextafter(xb, INFINITY) - xb;
        e.step();
        const auto after = e.snapshot();
        require(after.motion.timeS == duration && after.motion.timeS > before.motion.timeS &&
                    after.motion.status == RunStatus::Completed,
                "exact requested short endpoint");
        require(after.internalSubsteps > before.internalSubsteps, "terminal segment actually evaluated");
        const double dx = after.motion.positionM - before.motion.positionM;
        require(dx > 0 && std::abs(dx - 20 * tau) <= 8 * ulp + .001 * std::abs(20 * tau),
                "tail displacement follows independent constant velocity oracle");
        near(after.motion.positionM, 20 * duration, .001, 20 * duration, "full short position");
        for (std::size_t a = 0; a < 2; ++a) {
            require(after.axles[a].wheelAngleRad > before.axles[a].wheelAngleRad, "tail wheel angle advances");
            near(after.axles[a].wheelAngleRad, 20 / c.base.wheelRadiusM * duration,
                 .001, 20 / c.base.wheelRadiusM * duration, "independent rolling angle");
        }
        require(after.sourceWorkJ == 0 && after.aeroWorkJ == 0, "lossless short interval has zero work");
        c.base.dragAreaM2 = .65; // m2; CG drag left rectangle has O(tau^2) error.
        ExtendedExperiment drag(c);
        if (duration > c.base.stepS)
            drag.step();
        const auto left = drag.snapshot();
        const double work = left.motion.aeroForceN * left.motion.speedMps * tau;
        const double workUlp = std::nextafter(std::abs(left.aeroWorkJ), INFINITY) - std::abs(left.aeroWorkJ);
        drag.step();
        const double dw = drag.snapshot().aeroWorkJ - left.aeroWorkJ;
        require(dw < 0 && std::abs(dw - work) <= 8 * workUlp + .001 * std::abs(work),
                "nonzero signed external work really integrated on tail");
    }
}

void stepExhaustion() {
    // The stop time is below representable time, despite a legal public grid.
    auto c = losslessEV();
    c.base.initialSpeedMps = std::numeric_limits<double>::denorm_min();
    c.base.windMps = -100;  // m/s
    c.base.dragAreaM2 = 20; // m2
    c.base.durationS = .001;
    ExtendedExperiment e(c);
    const auto before = e.snapshot();
    bool failed = false;
    try {
        e.step();
    } catch (const std::runtime_error& error) {
        failed = std::string(error.what()).find("StepExhaustion") != std::string::npos;
        require(failed, std::string("wrong exhaustion diagnostic: ") + error.what());
    }
    require(failed && e.snapshot().motion.status == RunStatus::Failed &&
                values(e.snapshot()) == values(before) && e.snapshot().internalSubsteps == before.internalSubsteps,
            "unresolvable event retains complete public state/energy/counters");
}

void fixedSplitCases() {
    ExtendedExperiment defaults(ExtendedConfig{});
    require(defaults.config().base.powertrain == Powertrain::Combustion &&
                defaults.config().frontDriveTorqueFraction == 0.35 &&
                defaults.config().gearRatios.size() == 8,
            "default extended config is assumed combustion AWD/eight-speed");
    // Soft tires retain appreciably unequal axle speeds, making a rear-only
    // power implementation fail even if equal-speed torque sums pass.
    for (const double fraction : {0.0, 0.35, 0.5, 1.0}) {
        auto c = assumedExtendedDemo();
        c.cgHeightM = 0; // Isolate split/power closure from the load-transfer model.
        c.frontDriveTorqueFraction = fraction;
        c.base.throttle = 1;
        c.base.durationS = 0.5;
        c.tireStiffnessN = 1000;
        c.wheelInertiaKgM2 = 20;
        c.accessoryPowerW = 0;
        ExtendedExperiment e(c);
        require(e.snapshot().motion.shaftSpeedRadS == 0 && e.snapshot().sourcePowerW == 0 &&
                    e.snapshot().driveTorqueNm > 0,
                "idle surrogate does not invent delivered shaft work");
        Budget b;
        bool unequal = false;
        const auto end = finish(e, [&](const auto& s) {
            b.sample(c, s);
            if (fraction != 0.5 && s.driveTorqueNm > 0 &&
                std::abs(s.axles[0].wheelSpeedRadS - s.axles[1].wheelSpeedRadS) > 0.01) {
                unequal = true; // check() verifies weighted and summed power for every sample.
                const double wrongAxleOmega = s.axles[fraction == 0 ? 0 : 1].wheelSpeedRadS;
                require(std::abs(s.sourcePowerW - s.driveTorqueNm * wrongAxleOmega) > 1,
                        "asymmetric fixture distinguishes wrong single-axle source power");
            }
        });
        b.report("fixed split launch f=" + std::to_string(fraction));
        if (fraction == 0.5) {
            require(end.axles[0].wheelSpeedRadS == end.axles[1].wheelSpeedRadS &&
                        end.axles[0].tireTemperatureK == end.axles[1].tireTemperatureK,
                    "equal split symmetric axle trajectories");
        } else
            require(unequal, "fixture exercises unequal wheel speed");
        if (fraction == 0) {
            require(end.axles[0].driveTorqueNm == 0 && end.axles[0].slipVelocityMps < 0 &&
                        end.axles[1].slipVelocityMps > 0,
                    "fraction zero retains RWD launch");
            near(end.sourcePowerW, end.driveTorqueNm * end.axles[1].wheelSpeedRadS,
                 1e-12, 1, "RWD source power regression");
        }
        if (fraction == 1)
            require(end.axles[1].driveTorqueNm == 0 &&
                        end.axles[1].slipVelocityMps < 0 && end.axles[0].slipVelocityMps > 0,
                    "fraction one drives only front");

        c.base.initialSpeedMps = 20;
        c.base.throttle = 0;
        ExtendedExperiment passive(c);
        Budget passiveBudget;
        double integratedPower = 0;
        const auto brakingPower = [](const auto& s) {
            double p = 0;
            for (const auto& a : s.axles)
                p += a.engineBrakeTorqueNm * a.wheelSpeedRadS;
            return p;
        };
        double previousPower = brakingPower(passive.snapshot());
        double previousTime = 0;
        const auto slowed = finish(passive, [&](const auto& s) {
            passiveBudget.sample(c, s);
            const double power = brakingPower(s);
            integratedPower += 0.5 * (power + previousPower) * (s.motion.timeS - previousTime);
            previousPower = power;
            previousTime = s.motion.timeS;
        });
        near(slowed.engineBrakeEnergyJ, integratedPower, 1e-5, 1000,
             "accepted engine drag quadrature agrees with sum of unequal axle powers");
        require(slowed.sourceWorkJ == 0 && slowed.engineBrakeEnergyJ > 0,
                "passive split removes work without drive");
        if (fraction != 0.5)
            require(std::abs(slowed.axles[0].wheelSpeedRadS -
                             slowed.axles[1].wheelSpeedRadS) > 0.01,
                    "engine drag fixture has unequal axle speeds");
        passiveBudget.report("fixed split engine drag f=" + std::to_string(fraction));
    }
}

void csvSplit() {
    const auto path = std::filesystem::temp_directory_path() /
                      ("vehicle-extended-split-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + ".csv");
    struct Cleanup {
        std::filesystem::path path;
        ~Cleanup() {
            std::error_code error;
            std::filesystem::remove(path, error);
        }
    } cleanup{path};
    auto c = assumedExtendedDemo();
    c.base.initialSpeedMps = 10;
    ExtendedExperiment e(c);
    c.frontDriveTorqueFraction = 1; // Writer must use frozen experiment config.
    storage::ExtendedCsvWriter writer(path, e.config());
    writer.write(e.snapshot());
    writer.close();
    std::ifstream input(path);
    require(input.is_open(), "read CSV fixture");
    std::string line, metadata, header, row;
    while (std::getline(input, line)) {
        if (line.starts_with('#'))
            metadata += line + '\n';
        else if (header.empty())
            header = line;
        else
            row = line;
    }
    require(!input.bad(), "CSV fixture read succeeds");
    require(metadata.find("schema=longitudinal-slip-thermal-8") != std::string::npos &&
                metadata.find("validation=unvalidated") != std::string::npos &&
                metadata.find("provenance=assumed") != std::string::npos &&
                metadata.find("G80-inspired") != std::string::npos &&
                metadata.find("memoryless_fixed_ideal_same_drive_and_engine_drag") != std::string::npos &&
                metadata.find("front_drive_torque_fraction=0.34999999999999998") != std::string::npos,
            "versioned assumed fixed-split CSV metadata freezes configuration");
    const auto split = [](const std::string& text) {
        std::vector<std::string> fields;
        std::istringstream stream(text);
        std::string field;
        while (std::getline(stream, field, ','))
            fields.push_back(field);
        return fields;
    };
    const auto columns = split(header), cells = split(row);
    require(columns.size() == cells.size(), "CSV header/data column alignment");
    const auto field = [&](const std::string& name) {
        const auto it = std::find(columns.begin(), columns.end(), name);
        require(it != columns.end(), "CSV field exists: " + name);
        return std::stod(cells[static_cast<std::size_t>(it - columns.begin())]);
    };
    const auto s = e.snapshot();
    near(field("front_drive_torque_fraction"), 0.35, 1e-12, 1, "CSV snapshot frozen fraction");
    for (std::size_t a = 0; a < s.axles.size(); ++a) {
        const std::string prefix = a == 0 ? "front_" : "rear_";
        near(field(prefix + "drive_Nm"), s.axles[a].driveTorqueNm, 1e-12, 1, "CSV actual axle drive");
        near(field(prefix + "engine_brake_Nm"), s.axles[a].engineBrakeTorqueNm,
             1e-12, 1, "CSV actual axle engine drag");
    }
}

void launchSlip() {
    fixedSplitCases();
    csvSplit();
    auto c = assumedExtendedDemo();
    c.base.throttle = 1;
    c.base.durationS = 0.5;
    ExtendedExperiment e(c);
    const auto end = finish(e);
    require(end.slipEnergyJ > 0 && end.tireHeatInputJ > 0, "launch has slip dissipation");
    require(end.axles[1].tireTemperatureK > c.initialTireTemperatureK,
            "launch heats rear tires from actual slip");
    require(end.axles[1].wheelAngleRad > end.motion.positionM / c.base.wheelRadiusM,
            "rear wheel angle is integrated, not cosmetic pos/R");
    require(end.axles[0].wheelAngleRad < end.axles[1].wheelAngleRad, "rear-biased independent axles");
    require(end.axles[1].slipVelocityMps > 0, "driven positive slip");
    require(end.axles[0].slipVelocityMps > 0 && end.axles[0].driveTorqueNm > 0,
            "default AWD front axle has driven positive slip");
    near(end.tireHeatInputJ, 0.8 * end.slipEnergyJ, 1e-10, 1, "same-method heat integral");
    std::cout << "assumed launch rear slip=" << end.axles[1].slipRatio
              << " rear temperature=" << end.axles[1].tireTemperatureK
              << " K; not BMW acceleration/temperature data\n";
}

void thermalCooling() {
    auto c = losslessEV();
    c.base.durationS = 10;
    c.initialTireTemperatureK = 373.15;
    ExtendedExperiment stationary(c);
    Budget b;
    const auto atRest = finish(stationary, [&](const auto& s) { b.sample(c, s); });
    const double restExpected = c.ambientTemperatureK +
                                (c.initialTireTemperatureK - c.ambientTemperatureK) *
                                    std::exp(-55.0 * c.base.durationS / c.tireHeatCapacityJPerK);
    near(atRest.axles[0].tireTemperatureK, restExpected, 1e-9, 1, "analytic stationary cooling");
    require(atRest.tireHeatInputJ == 0 && atRest.slipEnergyJ == 0, "no fake stationary heat");
    b.report("10s stationary cooling");
    c.base.initialSpeedMps = 20;
    ExtendedExperiment moving(c);
    const auto inMotion = finish(moving);
    const double coefficient = 55.0 + 10.0 * std::sqrt(20.0);
    const double expected = c.ambientTemperatureK +
                            (c.initialTireTemperatureK - c.ambientTemperatureK) *
                                std::exp(-coefficient * c.base.durationS / c.tireHeatCapacityJPerK);
    near(inMotion.axles[0].tireTemperatureK, expected, 1e-9, 1, "speed convection analytic");
    require(inMotion.axles[0].tireTemperatureK < atRest.axles[0].tireTemperatureK,
            "speed improves cooling");
    c.base.durationS = 1;
    c.initialTireTemperatureK = 223.15;
    ExtendedExperiment cold(c);
    const auto warmed = finish(cold);
    require(warmed.tireCoolingJ < 0 && warmed.axles[0].tireTemperatureK >
                                           c.initialTireTemperatureK,
            "signed cooling admits heat from surroundings");
    auto optimum = c;
    optimum.initialTireTemperatureK = optimum.tireGripOptimalTemperatureK;
    ExtendedExperiment best(optimum);
    require(best.snapshot().axles[0].effectiveFriction > cold.snapshot().axles[0].effectiveFriction,
            "cold grip reduction");
    optimum.initialTireTemperatureK = 473.15;
    ExtendedExperiment hot(optimum);
    require(best.snapshot().axles[0].effectiveFriction > hot.snapshot().axles[0].effectiveFriction,
            "hot grip reduction");
}

void engineWarmup() {
    auto c = assumedExtendedDemo();
    c.base.throttle = 0;
    c.base.durationS = 60;
    c.initialEngineTemperatureK = c.ambientTemperatureK;
    ExtendedExperiment idle(c);
    const auto end = finish(idle);
    require(end.engineTemperatureK > c.initialEngineTemperatureK, "external baseline warms idle");
    require(end.motion.positionM == 0 && end.sourceWorkJ == 0, "idle is not delivered wheel work");
    require(end.engineHeatInputW == 8000 && end.engineHeatInputJ > 0, "explicit assumed idle source");
    const double expected = c.ambientTemperatureK + 8000.0 / 150.0 *
                                                        (1 - std::exp(-150.0 * 60 / c.engineHeatCapacityJPerK));
    near(end.engineTemperatureK, expected, 1e-9, 1, "analytic external-heat warmup");
    near(c.engineHeatCapacityJPerK * (end.engineTemperatureK - c.initialEngineTemperatureK),
         end.engineHeatInputJ - end.engineCoolingJ, 1e-8, 1000, "engine integral boundary");
    c.base.throttle = 0.7;
    c.initialEngineTemperatureK = 313.15;
    ExtendedExperiment cool(c);
    c.initialEngineTemperatureK = 433.15;
    ExtendedExperiment hot(c);
    require(hot.snapshot().engineTorqueFactor < cool.snapshot().engineTorqueFactor &&
                hot.snapshot().driveTorqueNm < cool.snapshot().driveTorqueNm,
            "thermal torque feedback");
    std::cout << "60s assumed idle engine temperature=" << end.engineTemperatureK
              << " K; heat is external, fuel/DFCO unavailable\n";
}

void shiftBoost() {
    // Deliberately non-production ratios force every upshift at high initial
    // speed without requiring the demo engine to reach a manufacturer top speed.
    auto bounded = assumedExtendedDemo();
    bounded.gearRatios = {10, 9, 8, 7, 6, 5, 4, 3};
    bounded.base.initialSpeedMps = 100;
    bounded.base.durationS = 8;
    bounded.base.dragAreaM2 = 0;
    bounded.base.rollingCoefficient = 0;
    ExtendedExperiment topGear(bounded);
    int maximumGear = 1;
    int boundEvents = 0;
    const auto top = finish(topGear, [&](const auto& s) {
        if (s.gear > maximumGear) {
            maximumGear = s.gear;
            ++boundEvents;
        }
    });
    require(bounded.gearRatios.size() == 8 && maximumGear == 8 && top.gear == 8 &&
                boundEvents == 7,
            "all eight gears reached and top gear held without out-of-bounds ratio access");

    auto c = assumedExtendedDemo();
    c.cgHeightM = 0; // Shift-logic fixture: isolate from load transfer.
    c.base.throttle = 0.85;
    c.base.durationS = 60;
    ExtendedExperiment e(c);
    e.step();
    const auto early = e.snapshot();
    require(early.boostFraction > 0 && early.boostFraction < c.base.throttle * 0.01,
            "finite turbo rise lag, no instant boost");
    e.reset();
    int gear = 1;
    int events = 0;
    int upshifts = 0;
    int downshifts = 0;
    bool sawCut = false;
    bool sawBoostFall = false;
    double previousBoost = 0;
    double lastEvent = -10;
    const auto end = finish(e, [&](const auto& s) {
        if (s.gear != gear) {
            require(s.motion.timeS - lastEvent >= 0.8 - 2 * c.base.stepS,
                    "accepted-boundary gear dwell");
            require(std::abs(s.gear - gear) == 1, "one gear per rule boundary");
            require(s.shiftPhase == ShiftPhase::TorqueCut, "gear change begins cut phase");
            if (s.gear > gear)
                ++upshifts;
            else
                ++downshifts;
            lastEvent = s.motion.timeS;
            gear = s.gear;
            ++events;
        }
        if (s.shiftPhase == ShiftPhase::TorqueCut) {
            sawCut = true;
            require(s.driveTorqueNm == 0 && s.sourcePowerW == 0, "shift interrupts wheel torque");
            if (s.boostFraction < previousBoost)
                sawBoostFall = true;
        }
        previousBoost = s.boostFraction;
    });
    require(upshifts > 0 && downshifts > 0 && sawCut && sawBoostFall,
            "60s ICE exercises up/down shifts, torque cut and turbo fall lag");
    require(end.engineTemperatureK > c.initialEngineTemperatureK, "loaded ICE warmup");
    require(end.boostFraction > 0 && end.boostFraction <= c.base.throttle, "bounded boost feedback");
    std::cout << "60s assumed ICE gear events=" << events << " up=" << upshifts
              << " down=" << downshifts << " final gear=" << end.gear
              << " boost=" << end.boostFraction << " engine=" << end.engineTemperatureK
              << " K; kinematic equivalent coupling, not dynamic engine/clutch\n";
}

void environment() {
    auto c = assumedExtendedDemo();
    c.base.initialSpeedMps = 10;
    ExtendedExperiment reference(c);
    const auto original = reference.snapshot();
    auto high = c;
    high.altitudeM = 2000;
    ExtendedExperiment altitude(high);
    require(altitude.snapshot().airDensityKgM3 < original.airDensityKgM3 &&
                altitude.snapshot().driveTorqueNm < original.driveTorqueNm,
            "altitude air and intake effect");
    near(original.airDensityKgM3, 101325 / (287.05 * c.ambientTemperatureK),
         1e-12, 1, "sea level dry ideal gas");
    auto cold = c;
    cold.ambientTemperatureK = 253.15;
    ExtendedExperiment coldAir(cold);
    require(coldAir.snapshot().airDensityKgM3 > original.airDensityKgM3, "cold air density");
    auto loaded = c;
    loaded.payloadKg = 400;
    ExtendedExperiment payload(loaded);
    near(payload.snapshot().motion.normalForceN, 2000 * g, 1e-12, 1, "payload total mass");
    auto roof = c;
    roof.roofDragAreaM2 = 0.2;
    ExtendedExperiment roofed(roof);
    require(roofed.snapshot().motion.aeroForceN < original.motion.aeroForceN, "roof drag addition");
    auto low = c;
    low.tirePressurePa = 160000;
    ExtendedExperiment underPressure(low);
    near(underPressure.snapshot().axles[0].rollingTorqueNm,
         original.axles[0].rollingTorqueNm * 1.5, 1e-12, 1, "assumed inverse pressure rolling");
    auto accessory = c;
    accessory.accessoryPowerW = 5000;
    ExtendedExperiment demand(accessory);
    require(demand.snapshot().driveTorqueNm < original.driveTorqueNm, "accessory torque demand");
    double lastMu = 10;
    for (auto road : {RoadCondition::Dry, RoadCondition::Wet, RoadCondition::Snow, RoadCondition::Ice}) {
        auto onRoad = c;
        onRoad.road = road;
        ExtendedExperiment r(onRoad);
        const double mu = r.snapshot().axles[1].effectiveFriction;
        require(mu < lastMu && mu > 0, "assumed dry/wet/snow/ice ordering");
        lastMu = mu;
    }
    auto matched = c;
    matched.base.windMps = matched.base.initialSpeedMps;
    ExtendedExperiment zeroWind(matched);
    require(zeroWind.snapshot().relativeAirSpeedMps == 0 &&
                zeroWind.snapshot().motion.aeroForceN == 0,
            "zero relative wind force exactly zero");
    matched = c;
    matched.base.airDensityKgM3 = 4;
    ExtendedExperiment ignoredLegacyDensity(matched);
    require(ignoredLegacyDensity.snapshot().airDensityKgM3 == original.airDensityKgM3,
            "atmosphere explicitly replaces legacy density, no duplicate density factor");
    auto rest = losslessEV();
    rest.base.dragAreaM2 = 0.65;
    rest.base.windMps = -20;
    rest.base.durationS = 1;
    ExtendedExperiment headwind(rest);
    const auto held = finish(headwind);
    require(held.motion.speedMps == 0 && held.motion.positionM == 0 &&
                held.domainReactionN > 0,
            "explicit forward-domain headwind support");
    require(held.motion.aeroForceN < 0 && held.aeroWorkJ == 0, "headwind has no work at rest");
    rest.base.windMps = 20;
    ExtendedExperiment tailwind(rest);
    const auto pushed = finish(tailwind);
    require(pushed.motion.speedMps > 0 && pushed.aeroWorkJ > 0 &&
                pushed.domainReactionN == 0,
            "tailwind is external positive aero work");
}

void energy() {
    for (auto powertrain : {Powertrain::Combustion, Powertrain::Electric}) {
        auto c = assumedExtendedDemo(powertrain);
        c.base.durationS = 10;
        ExtendedExperiment e(c);
        Budget b;
        const auto end = finish(e, [&](const auto& s) { b.sample(c, s); });
        require(end.slipEnergyJ > 0 && end.sourceWorkJ > 0 &&
                    end.rollingEnergyJ > 0,
                "open driven mechanical budget populated");
        b.report(powertrain == Powertrain::Combustion ? "10s ICE drive" : "10s EV drive");
    }
    auto coast = losslessEV();
    coast.base.initialSpeedMps = 20;
    coast.base.durationS = 10;
    ExtendedExperiment closed(coast);
    Budget closedBudget;
    const auto end = finish(closed, [&](const auto& s) { closedBudget.sample(coast, s); });
    near(end.motion.speedMps, 20, 1e-12, 1, "lossless translation constant");
    near(end.motion.positionM, 200, 1e-10, 1, "lossless position");
    require(end.sourceWorkJ == 0 && end.slipEnergyJ == 0 && end.aeroWorkJ == 0,
            "no success-shaped manufactured work");
    closedBudget.report("10s closed translation+wheel K");
    auto c = assumedExtendedDemo();
    c.base.durationS = 10;
    c.base.initialSpeedMps = 20;
    c.base.throttle = 0;
    c.base.brake = 0.5;
    ExtendedExperiment passive(c);
    Budget passiveBudget;
    const auto slowed = finish(passive, [&](const auto& s) { passiveBudget.sample(c, s); });
    require(slowed.engineBrakeEnergyJ > 0 && slowed.brakeEnergyJ > 0 &&
                slowed.sourceWorkJ == 0,
            "closed throttle engine drag, no invented DFCO fuel");
    passiveBudget.report("10s ICE passive braking");
}

std::array<double, 6> outputs(const ExtendedSnapshot& s) {
    return {s.motion.speedMps, s.motion.positionM, s.axles[1].wheelAngleRad,
            s.axles[1].tireTemperatureK, s.engineTemperatureK, s.sourceWorkJ};
}

void convergence() {
    std::array<ExtendedSnapshot, 3> smooth{};
    auto c = assumedExtendedDemo(Powertrain::Electric);
    // Deliberately soft assumed tire/high wheel inertia case: the stiffness
    // ceiling is above h, so this actually refines internal integration too.
    // Start above the EV torque/power transition to keep this case smooth.
    c.base.initialSpeedMps = 15;
    c.base.throttle = 0.25;
    c.base.durationS = 2;
    c.tireStiffnessN = 1000;
    c.wheelInertiaKgM2 = 20;
    for (std::size_t i = 0; i < 3; ++i) {
        c.base.stepS = 0.008 / static_cast<double>(std::size_t{1} << i);
        ExtendedExperiment e(c);
        smooth[i] = finish(e);
    }
    // Fixed physical scales: 1 m/s, 1 m, 1 rad, 1 K, 1 K, 1000 J.
    constexpr std::array<double, 6> scales{1, 1, 1, 1, 1, 1000};
    const auto a = outputs(smooth[0]), b = outputs(smooth[1]), d = outputs(smooth[2]);
    double last = 0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        const double denominator = std::max(scales[i], std::abs(d[i]));
        const double coarse = std::abs(a[i] - b[i]) / denominator;
        const double fine = std::abs(b[i] - d[i]) / denominator;
        last = std::max(last, fine);
        require(fine <= 0.01, "smooth h/2,h/4 difference <=1%");
        std::cout << "smooth output[" << i << "] h/h2=" << coarse << " h2/h4=" << fine;
        if (fine > coarse && fine > 1e-10)
            std::cout << " UNVALIDATED nonmonotone (no order claim)";
        else if (coarse < 1e-10)
            std::cout << " roundoff/stiffness-ceiling limited (no order claim)";
        std::cout << '\n';
    }
    require(last <= 0.01, "smooth final refinement");
    std::array<ExtendedSnapshot, 3> shifted{};
    c = assumedExtendedDemo();
    c.base.durationS = 10;
    c.base.throttle = 0.85;
    for (std::size_t i = 0; i < 3; ++i) {
        c.base.stepS = 0.004 / static_cast<double>(std::size_t{1} << i);
        ExtendedExperiment e(c);
        shifted[i] = finish(e);
    }
    const double coarse = std::abs(shifted[0].motion.speedMps - shifted[1].motion.speedMps);
    const double fine = std::abs(shifted[1].motion.speedMps - shifted[2].motion.speedMps);
    std::cout << "UNVALIDATED shift-event refinement speed differences " << coarse << ", "
              << fine << " m/s; control/torque-map boundaries are nonsmooth";
    if (fine > coarse)
        std::cout << ", NONMONOTONE";
    std::cout << "; no full-domain convergence/order claim\n";
}

std::vector<double*> parameters(ExtendedConfig& c) {
    auto& b = c.base;
    std::vector<double*> v{&b.massKg, &b.wheelRadiusM, &b.dragAreaM2, &b.rollingCoefficient,
                           &b.frictionCoefficient, &b.airDensityKgM3, &b.initialSpeedMps, &b.durationS,
                           &b.stepS, &b.throttle, &b.brake, &b.windMps, &c.payloadKg,
                           &c.ambientTemperatureK, &c.roadTemperatureK, &c.altitudeM, &c.tirePressurePa,
                           &c.accessoryPowerW, &c.roofDragAreaM2, &c.initialEngineTemperatureK,
                           &c.initialTireTemperatureK, &c.tireHeatCapacityJPerK, &c.engineHeatCapacityJPerK,
                           &c.tireGripOptimalTemperatureK, &c.engineDerateTemperatureK, &c.wheelInertiaKgM2,
                           &c.tireStiffnessN, &c.slipRegularizationMps, &c.turboRiseTimeS, &c.turboFallTimeS,
                           &c.shiftDurationS, &c.finalDriveRatio, &c.frontDriveTorqueFraction};
    for (double& r : c.gearRatios)
        v.push_back(&r);
    return v;
}

template <class Exception, class F>
void throws(F action, const std::string& message) {
    bool caught = false;
    try {
        action();
    } catch (const Exception&) {
        caught = true;
    }
    require(caught, message);
}

void lifecycleInvalid() {
    auto c = assumedExtendedDemo();
    const auto count = parameters(c).size();
    for (std::size_t i = 0; i < count; ++i) {
        for (double bad : {std::numeric_limits<double>::quiet_NaN(),
                           std::numeric_limits<double>::infinity()}) {
            auto invalid = c;
            *parameters(invalid)[i] = bad;
            throws<std::invalid_argument>([&] { ExtendedExperiment e(invalid); },
                                          "reject every nonfinite config field " + std::to_string(i));
        }
    }
    const std::vector<std::function<void(ExtendedConfig&)>> invalidations{
        [](auto& q) { q.base.powertrain = static_cast<Powertrain>(77); },
        [](auto& q) { q.road = static_cast<RoadCondition>(77); },
        [](auto& q) { q.base.massKg = 0; }, [](auto& q) { q.payloadKg = -1; },
        [](auto& q) { q.base.stepS = 0.00001; }, [](auto& q) { q.base.stepS = 0.1; },
        [](auto& q) { q.base.durationS = 0; }, [](auto& q) { q.base.durationS = 3601; },
        [](auto& q) { q.base.initialSpeedMps = -1; }, [](auto& q) { q.base.brake = 1.1; },
        [](auto& q) { q.base.throttle = -0.1; }, [](auto& q) { q.base.windMps = -101; },
        [](auto& q) { q.tirePressurePa = 0; }, [](auto& q) { q.altitudeM = 5001; },
        [](auto& q) { q.ambientTemperatureK = 200; }, [](auto& q) { q.roadTemperatureK = 400; },
        [](auto& q) { q.initialTireTemperatureK = 600; },
        [](auto& q) { q.initialEngineTemperatureK = 600; },
        [](auto& q) { q.engineHeatCapacityJPerK = 0; },
        [](auto& q) { q.tireHeatCapacityJPerK = 0; },
        [](auto& q) { q.wheelInertiaKgM2 = 0; },
        [](auto& q) { q.tireStiffnessN = 0; },
        [](auto& q) { q.slipRegularizationMps = 0; },
        [](auto& q) { q.turboRiseTimeS = 0; }, [](auto& q) { q.turboFallTimeS = 0; },
        [](auto& q) { q.shiftDurationS = 0; }, [](auto& q) { q.finalDriveRatio = 0; },
        [](auto& q) { q.frontDriveTorqueFraction = -0.01; },
        [](auto& q) { q.frontDriveTorqueFraction = 1.01; },
        [](auto& q) { q.base.powertrain = Powertrain::Electric; }, // Nonzero EV split is unsupported.
        [](auto& q) { q.gearRatios[2] = q.gearRatios[1]; },
        [](auto& q) { q.gearRatios.back() = -1; },
        [](auto& q) { q.gearRatios.back() = q.gearRatios[6]; },
        [](auto& q) { q.gearRatios.front() = 12.01; },
        [](auto& q) { q.gearRatios.back() = 0.09; },
        [](auto& q) { q.accessoryPowerW = -1; }, [](auto& q) { q.roofDragAreaM2 = -1; }};
    for (const auto& invalidate : invalidations) {
        auto bad = c;
        invalidate(bad);
        throws<std::invalid_argument>([&] { ExtendedExperiment e(bad); }, "reject invalid range");
    }
    throws<std::invalid_argument>([] { assumedExtendedDemo(static_cast<Powertrain>(-1)); },
                                  "factory enum validation");
    c.base.durationS = 0.00235;
    ExtendedExperiment e(c);
    auto copy = e.snapshot();
    copy.motion.speedMps = 42;
    copy.axles[1].wheelSpeedRadS = 100;
    require(e.snapshot().motion.speedMps == 0 && e.snapshot().axles[1].wheelSpeedRadS == 0,
            "snapshot independent immutable-by-copy");
    c.base.massKg = 2000;
    require(e.config().base.massKg == 1600, "frozen configuration copy");
    e.advance(0);
    require(e.snapshot().motion.status == RunStatus::Ready, "zero advance unchanged");
    throws<std::invalid_argument>([&] { e.advance(std::numeric_limits<std::size_t>::max()); },
                                  "bounded advance count");
    e.step();
    require(e.snapshot().motion.status == RunStatus::Paused, "ready single step pauses");
    e.start();
    e.pause();
    require(e.snapshot().motion.status == RunStatus::Paused, "start/pause");
    e.start();
    e.advance(10);
    const auto terminal = e.snapshot();
    require(terminal.motion.status == RunStatus::Completed && terminal.motion.timeS == 0.00235,
            "short terminal step exact");
    e.step();
    e.pause();
    e.start();
    require(values(e.snapshot()) == values(terminal), "completed is unchanged");
    e.reset();
    require(e.snapshot().motion.status == RunStatus::Ready && e.snapshot().internalSubsteps == 0 &&
                e.snapshot().sourceWorkJ == 0,
            "reset counters and quadratures");

    auto failure = assumedExtendedDemo(Powertrain::Electric);
    failure.base.throttle = 1;
    failure.base.durationS = 2;
    failure.base.wheelRadiusM = 0.1;
    failure.tireHeatCapacityJPerK = 100;
    failure.initialTireTemperatureK = 473.15;
    ExtendedExperiment failing(failure);
    ExtendedSnapshot last = failing.snapshot();
    bool failed = false;
    for (int i = 0; i < 2000; ++i) {
        last = failing.snapshot();
        try {
            failing.step();
        } catch (const std::runtime_error& error) {
            failed = true;
            const std::string text = error.what();
            require(text.find("[thermal]") != std::string::npos &&
                        text.find("t=") != std::string::npos,
                    "runtime failure contains subsystem/time");
            break;
        }
    }
    require(failed, "out-of-domain runtime temperature fails explicitly");
    const auto retained = failing.snapshot();
    require(retained.motion.status == RunStatus::Failed && values(retained) == values(last) &&
                retained.gear == last.gear && retained.shiftPhase == last.shiftPhase &&
                retained.internalSubsteps == last.internalSubsteps,
            "rejected public candidate commits no motion/energy/thermal/discrete counters");
    throws<std::logic_error>([&] { failing.start(); }, "failed start requires reset");
    throws<std::logic_error>([&] { failing.pause(); }, "failed pause requires reset");
    throws<std::logic_error>([&] { failing.step(); }, "failed step requires reset");
    throws<std::logic_error>([&] { failing.advance(0); }, "failed advance requires reset");
    failing.reset();
    require(failing.snapshot().motion.status == RunStatus::Ready &&
                failing.snapshot().motion.timeS == 0,
            "failure reset");
}

void determinism() {
    auto c = assumedExtendedDemo();
    c.base.durationS = 2;
    ExtendedExperiment a(c), b(c);
    a.start();
    b.start();
    while (a.snapshot().motion.status != RunStatus::Completed) {
        a.step();
        b.step();
        const auto x = a.snapshot(), y = b.snapshot();
        require(values(x) == values(y) && x.gear == y.gear && x.shiftPhase == y.shiftPhase &&
                    x.internalSubsteps == y.internalSubsteps && x.motion.status == y.motion.status,
                "same-build entire accepted sequence deterministic");
    }
    const auto first = a.snapshot();
    a.reset();
    const auto second = finish(a);
    require(values(first) == values(second) && first.gear == second.gear &&
                first.internalSubsteps == second.internalSubsteps,
            "reset repeatability including shifts");
}

void brakingRest() {
    for (double wind : {0.0, -20.0}) {
        auto c = assumedExtendedDemo(Powertrain::Electric);
        c.base.initialSpeedMps = 10;
        c.base.throttle = 0;
        c.base.brake = 1;
        c.base.windMps = wind;
        c.base.durationS = 10;
        ExtendedExperiment e(c);
        Budget budget;
        const auto end = finish(e, [&](const auto& s) {
            budget.sample(c, s);
            require(s.sourceWorkJ == 0, "no source energy during EV friction brake");
        });
        require(end.motion.speedMps < 1e-6 && end.axles[0].wheelSpeedRadS < 1e-5 &&
                    end.axles[1].wheelSpeedRadS < 1e-5,
                "regularized passive stop, no reverse overshoot");
        require(end.brakeEnergyJ > 0 && end.rollingEnergyJ > 0 && end.slipEnergyJ > 0,
                "resolved passive energy channels");
        if (wind < 0)
            require(end.motion.speedMps == 0 && end.domainReactionN > 0,
                    "resolved zero-speed event and explicit headwind reaction");
        budget.report(wind == 0 ? "10s zero-wind braking" : "10s headwind braking");
    }
    auto rest = losslessEV();
    rest.base.brake = 1;
    rest.base.durationS = 1;
    ExtendedExperiment e(rest);
    const auto end = finish(e);
    require(end.motion.speedMps == 0 && end.brakeEnergyJ == 0 &&
                end.axles[0].brakeTorqueNm == 0,
            "passive brake does not create energy at rest");
}

void ev() {
    auto c = assumedExtendedDemo(Powertrain::Electric);
    require(c.frontDriveTorqueFraction == 0, "EV factory explicitly keeps RWD");
    c.base.throttle = 1;
    c.accessoryPowerW = 0;
    ExtendedExperiment atRest(c);
    near(atRest.snapshot().driveTorqueNm, 9 * 260, 1e-12, 1, "assumed EV torque and ratio");
    require(atRest.snapshot().sourcePowerW == 0, "wheel power zero at rest");
    c.base.initialSpeedMps = 20;
    ExtendedExperiment atSpeed(c);
    near(atSpeed.snapshot().sourcePowerW, 90000, 1e-12, 1, "assumed EV power ceiling");
    near(atSpeed.snapshot().motion.shaftSpeedRadS, 9 * 20 / 0.32, 1e-12, 1, "EV fixed ratio");
    c.base.durationS = 10;
    c.initialEngineTemperatureK = 433.15;
    ExtendedExperiment e(c);
    const auto end = finish(e);
    require(end.axles[0].driveTorqueNm == 0 && end.axles[0].engineBrakeTorqueNm == 0 &&
                end.frontDriveTorqueFraction == 0,
            "EV remains rear drive with no engine drag");
    require(end.gear == 1 && end.shiftPhase == ShiftPhase::Engaged && end.boostFraction == 0,
            "EV no gearbox/boost state evolution");
    require(end.engineTemperatureK == c.initialEngineTemperatureK &&
                end.engineHeatInputW == 0 && end.engineCoolingW == 0 &&
                end.engineHeatInputJ == 0 && end.engineCoolingJ == 0 &&
                end.engineBrakeTorqueNm == 0 && end.engineBrakeEnergyJ == 0 &&
                end.engineTorqueFactor == 1,
            "EV optional engine placeholder has no physical effect");
    require(end.sourcePowerW <= 90000 * (1 + 1e-12), "no regeneration or SOC claims");
    c.base.durationS = 0.1;
    ExtendedExperiment hot(c);
    c.initialEngineTemperatureK = 223.15;
    ExtendedExperiment cold(c);
    const auto h = finish(hot), l = finish(cold);
    require(h.motion.speedMps == l.motion.speedMps && h.sourceWorkJ == l.sourceWorkJ &&
                h.axles[1].tireTemperatureK == l.axles[1].tireTemperatureK,
            "EV ignores initial engine temperature in dynamics/thermal tire model");
}

void sameAcceptedContact(const ExtendedSnapshot& before, const ExtendedSnapshot& after) {
    require(after.motion.status == RunStatus::Failed, "contact failure lifecycle Failed");
    require(values(before) == values(after), "contact failure preserves motion, all axle fields, energy and heat");
    require(before.gear == after.gear && before.shiftPhase == after.shiftPhase &&
                before.internalSubsteps == after.internalSubsteps && before.pathRadiusM == after.pathRadiusM &&
                before.steerAngleRad == after.steerAngleRad && before.mappedAero.warnings == after.mappedAero.warnings &&
                before.mappedAeroStep.warnings == after.mappedAeroStep.warnings &&
                before.motion.worldXPositionM == after.motion.worldXPositionM &&
                before.motion.worldZPositionM == after.motion.worldZPositionM &&
                before.motion.potentialEnergyJ == after.motion.potentialEnergyJ && before.fuel.index() == after.fuel.index(),
            "contact failure preserves discrete counters, position, warnings and fuel selection");
}

ExtendedConfig wheelBoundaryConfig(double steer) {
    auto c = assumedExtendedDemo(Powertrain::Electric);
    c.base.massKg = 1024 / g;
    c.base.initialSpeedMps = 20;
    c.base.durationS = .001;
    c.base.throttle = c.base.brake = c.base.rollingCoefficient = c.base.dragAreaM2 = 0;
    c.accessoryPowerW = 0;
    c.frontTrackM = 1;
    c.frontRollStiffnessFraction = 1;
    c.lateralAssumed.frontCorneringStiffnessNPerRad = c.lateralAssumed.rearCorneringStiffnessNPerRad = 1024;
    c.lateralAssumed.yawInertiaKgM2 = 100000;
    c.steerAngleRad = steer;
    return c;
}

void zeroContact() {
    for (double steer : {.5, std::nextafter(.5, 1.)}) {
        const auto c = wheelBoundaryConfig(steer);
        // Exact, independent first-RK4-stage oracle: N=1024, Nf=512,
        // roll=.5*1024*steer, track=share=1. Zero and one ULP below zero.
        const double left = 256 - .5 * 1024 * steer;
        require(left <= 0, "manufactured zero/negative single-wheel contact");
        ExtendedExperiment e(c);
        e.start();
        const auto before = e.snapshot();
        require(before.axles[0].leftNormalForceN == 256, "legal t=0 half-load convention");
        bool failed = false;
        try {
            e.step();
        } catch (const std::runtime_error& error) {
            const std::string text = error.what();
            require(text.find("NonPositiveWheelLoad") != std::string::npos && text.find("RK4 k1") != std::string::npos,
                    "wrong zero-contact phase/code: " + text);
            failed = true;
            std::cout << "strict contact rejected oracle left=" << left << ": " << text << '\n';
        }
        require(failed, "zero/negative RK4 contact must not publish an accepted step");
        sameAcceptedContact(before, e.snapshot());
    }
}

void nonpositiveAxle() {
    auto c = assumedExtendedDemo(Powertrain::Electric);
    c.base.initialSpeedMps = 20;
    c.base.durationS = .1;
    c.base.throttle = .6;
    c.base.dragAreaM2 = c.base.rollingCoefficient = c.accessoryPowerW = 0;
    c.wheelbaseM = 2;
    c.cgHeightM = .8;
    c.frontStaticLoadFraction = .05;
    ExtendedExperiment e(c);
    e.start();
    std::size_t accepted = 0;
    for (int k = 0; k < 100; ++k) {
        const auto before = e.snapshot();
        try {
            e.step();
            ++accepted;
        } catch (const std::runtime_error& error) {
            const std::string text = error.what();
            require(text.find("NonPositiveAxleLoad") != std::string::npos && text.find("NoPositiveLoadRoot") != std::string::npos,
                    "driven unload must identify contact domain: " + text);
            require(accepted > 0 && before.sourceWorkJ > 0, "unload follows real accepted powered motion");
            sameAcceptedContact(before, e.snapshot());
            std::cout << "driven unload accepted=" << accepted << " at t=" << before.motion.timeS << ": " << text << '\n';
            return;
        }
    }
    throw std::runtime_error("driven axle unload did not trigger");
}

void loadFailureAtomicity() {
    const auto c = wheelBoundaryConfig(.5);
    ExtendedExperiment e(c);
    e.start();
    std::vector<ExtendedSnapshot> journal{e.snapshot()};
    const auto before = e.snapshot();
    bool failed = false;
    try {
        e.step();
        journal.push_back(e.snapshot());
    } catch (const std::runtime_error& error) {
        require(std::string(error.what()).find("NonPositiveWheelLoad") != std::string::npos, error.what());
        failed = true;
    }
    require(failed && journal.size() == 1, "failed contact step cannot append an accepted sample");
    sameAcceptedContact(before, e.snapshot());
    bool unusable = false;
    try {
        e.step();
    } catch (const std::logic_error&) {
        unusable = true;
    }
    require(unusable, "failed run requires reset");
    e.reset();
    require(e.snapshot().motion.status == RunStatus::Ready && e.snapshot().motion.timeS == 0,
            "reset restores the frozen legal initial state");
}

void cgAeroLoads() {
    auto c = assumedExtendedDemo(Powertrain::Electric);
    c.base.initialSpeedMps = 20;
    c.base.throttle = c.base.brake = c.base.rollingCoefficient = 0;
    c.accessoryPowerW = c.roofDragAreaM2 = 0;
    c.base.dragAreaM2 = 0;
    const auto still = ExtendedExperiment(c).snapshot();
    c.base.dragAreaM2 = .65;
    const auto drag = ExtendedExperiment(c).snapshot();
    require(drag.motion.aeroForceN < -100, "nontrivial CG drag");
    for (std::size_t a = 0; a < 2; ++a)
        near(drag.axles[a].normalForceN, still.axles[a].normalForceN, 1e-10,
             drag.motion.normalForceN, "CG drag has zero pitch arm");
    c.crossWindMps = 10;
    c.crossWindDragAreaM2 = .65;
    ExtendedExperiment e(c);
    e.start();
    e.step();
    const auto s = e.snapshot();
    const double mass = c.base.massKg + c.payloadKg;
    const double appliedY = .5 * s.airDensityKgM3 * .65 * 100;
    double moment = 0;
    for (std::size_t a = 0; a < 2; ++a)
        moment += (s.axles[a].rightNormalForceN - s.axles[a].leftNormalForceN) *
                  (a == 0 ? c.frontTrackM : c.rearTrackM) * .5;
    // Task 3 removes the CG arm from the existing ay diagnostic. Task 5
    // separately changes that diagnostic's average/endpoint time semantics.
    near(moment, c.cgHeightM * (mass * s.lateralAccelerationMps2 - appliedY),
         1e-10, mass * g * c.cgHeightM, "deduct actual applied CG side force once");
}

void contactMomentBalance() {
    // DES O2: manufacture the root using inverse tanh, not production solving.
    const double n = 16000, nf = 7200, nr = 8800, mu = .9, k = 70000, q = .5 / 2.8;
    const double ff = mu * nf / 4, fr = mu * nr / 2;
    const double f = (nf + q * (ff + fr)) / n;
    const detail::ContactLoadInput input{n, f, q, k, {mu * nf / k * std::atanh(.25), mu * nr / k * std::atanh(.5)}, {mu, mu}};
    const auto root = detail::solveContactLoad(input);
    near(root.frontN, nf, 1e-10, n, "manufactured independent positive root");
    near(root.rearN, nr, 1e-10, n, "manufactured rear root");
    require(root.evaluations <= 80, "bounded residual evaluations");
    for (double grade : {0., .05, -.05}) {
        auto c = assumedExtendedDemo(Powertrain::Electric);
        c.base.initialSpeedMps = 20;
        c.base.durationS = .02;
        c.base.roadGrade = grade;
        c.base.throttle = .8;
        ExtendedExperiment e(c);
        e.start();
        for (int k = 0; k < 20; ++k) {
            e.step();
            const auto s = e.snapshot();
            const double n = (c.base.massKg + c.payloadKg) * g / std::sqrt(1 + grade * grade);
            const double contact = s.axles[0].longitudinalForceN + s.axles[1].longitudinalForceN;
            // Independent pitch moment about CG: contact patches, body X/Z, N*m.
            const double a = (1 - c.frontStaticLoadFraction) * c.wheelbaseM, b = c.frontStaticLoadFraction * c.wheelbaseM;
            const double residual = b * s.axles[1].normalForceN - a * s.axles[0].normalForceN - c.cgHeightM * contact;
            near(s.axles[0].normalForceN + s.axles[1].normalForceN, n, 1e-10, n, "independent support sum");
            near(residual, 0, 1e-10, n * c.wheelbaseM, "accepted endpoint contact moment balance");
        }
    }
}

void loadSolverReject() {
    const auto rejects = [](const detail::ContactLoadInput& p, const std::string& code, double tol = 1e-13) {
        try {
            (void)detail::solveContactLoad(p, tol);
        } catch (const std::exception& e) {
            require(std::string(e.what()).find(code) != std::string::npos, std::string("wrong root error: ") + e.what());
            return;
        }
        throw std::runtime_error("expected root rejection " + code);
    };
    detail::ContactLoadInput p{16000, .05, .4, 18000, {0, .9 * 16000 / 18000 * std::atanh(.5)}, {.9, .9}};
    rejects(p, "NoPositiveLoadRoot"); // R(0)=(-.05+.4*.45)N > 0.
    rejects({1, .125, .25, 1, {0, std::atanh(.5)}, {1, 1}}, "NoPositiveLoadRoot");
    rejects({std::numeric_limits<double>::denorm_min(), .5, 0, 1, {0, 0}, {1, 1}}, "LoadNonFinite");
    rejects({1, .5, 0, std::numeric_limits<double>::denorm_min(), {.25, 0}, {1, 1}}, "LoadNonFinite");
    rejects({1, .5, 0, 1, {0, 0}, {1, 1}}, "LoadRootUnresolved", 0);
    p.heightOverWheelbase = 1;
    rejects(p, "LoadUniquenessNotProven");
    p.heightOverWheelbase = .2;
    p.slip[0] = std::numeric_limits<double>::quiet_NaN();
    rejects(p, "LoadNonFinite");
    p.slip[0] = std::numeric_limits<double>::max();
    p.frontFraction = .473; // Keep the first endpoint bracketed to reach overflow.
    rejects(p, "LoadNonFinite");
    p.slip = {.127, -.073};
    p.frontFraction = .473;
    rejects(p, "LoadRootUnresolved", std::numeric_limits<double>::denorm_min());
    auto c = assumedExtendedDemo(Powertrain::Electric);
    c.cgHeightM = 1.14;
    c.wheelbaseM = 2.85;
    c.frontStaticLoadFraction = .05;
    c.base.throttle = 1;
    c.base.durationS = 1;
    ExtendedExperiment e(c);
    e.start();
    bool rejected = false;
    for (int i = 0; i < 1000; ++i) {
        const auto before = values(e.snapshot());
        try {
            e.step();
        } catch (const std::exception& error) {
            require(std::string(error.what()).find("NoPositiveLoadRoot") != std::string::npos, error.what());
            require(e.snapshot().motion.status == RunStatus::Failed && before == values(e.snapshot()),
                    "root rejection retains complete accepted snapshot and quadratures");
            rejected = true;
            break;
        }
    }
    require(rejected, "driven no-root stage explicitly rejected");
    c = assumedExtendedDemo(Powertrain::Electric);
    c.cgHeightM = 1.2;
    c.wheelbaseM = 2;
    try {
        ExtendedExperiment unsupported(c);
        throw std::runtime_error("expected configuration uniqueness rejection");
    } catch (const std::invalid_argument& error) {
        require(std::string(error.what()).find("LoadUniquenessNotProven") != std::string::npos, error.what());
    }
}

void loadTransfer() {
    const double gravity = 9.80665;
    {
        // Drive torque shifts vertical load rearward: front < rear.
        auto c = assumedExtendedDemo();
        c.base.throttle = 1;
        c.accessoryPowerW = 0;
        c.base.durationS = 2.0;
        const double total = (c.base.massKg + c.payloadKg) * gravity;
        ExtendedExperiment e(c);
        bool accelerated = false, rearward = false;
        finish(e, [&](const ExtendedSnapshot& s) {
            near(s.axles[0].normalForceN + s.axles[1].normalForceN, total, 1e-9, total,
                 "vertical load conserved under acceleration");
            if (s.motion.accelerationMps2 > 0.5) {
                accelerated = true;
                if (s.axles[1].normalForceN > s.axles[0].normalForceN)
                    rearward = true;
            }
        });
        require(accelerated, "launch must accelerate");
        require(rearward, "drive must shift load rearward (front < rear)");
    }
    {
        // Braking shifts vertical load forward: front > rear.
        auto c = assumedExtendedDemo();
        c.base.initialSpeedMps = 27.0;
        c.base.throttle = 0;
        c.base.brake = 0.8;
        c.accessoryPowerW = 0;
        c.base.durationS = 1.0;
        ExtendedExperiment e(c);
        bool braking = false, forward = false;
        finish(e, [&](const ExtendedSnapshot& s) {
            if (s.motion.accelerationMps2 < -0.5) {
                braking = true;
                if (s.axles[0].normalForceN > s.axles[1].normalForceN)
                    forward = true;
            }
        });
        require(braking, "braking must decelerate");
        require(forward, "braking must shift load forward (front > rear)");
    }
}

void lateralTurn() {
    {
        // Constant steer converges to the linear bicycle steady-state gain.
        auto c = assumedExtendedDemo(Powertrain::Electric);
        c.base.initialSpeedMps = 20;
        c.base.throttle = 0;
        c.base.dragAreaM2 = 0;
        c.base.rollingCoefficient = 0;
        c.accessoryPowerW = 0;
        c.base.durationS = 12;
        c.steerAngleRad = 0.04;
        ExtendedExperiment e(c);
        const auto end = finish(e);
        auto params = c.lateralAssumed;
        params.massKg = c.base.massKg + c.payloadKg;
        const double gain = lateral::steadyStateYawGain(params, 20.0);
        const double expectedRate = gain * c.steerAngleRad;
        near(end.yawRateRadS, expectedRate, 1e-3, 0.01, "steady turn yaw gain");
        near(end.lateralAccelerationMps2, 20.0 * expectedRate, 1e-2, 0.1,
             "steady lateral acceleration");
        near(end.pathRadiusM, 20.0 / expectedRate, 1e-2, 1.0, "steady path radius");
        require(end.headingRad > 1.0, "vehicle turns substantially over 12 s");
        require(end.axles[0].normalForceN > 0 && end.axles[1].normalForceN > 0,
                "no longitudinal transfer at constant speed");
    }
    {
        // Crosswind produces bounded yaw and a world-frame drift, no blow-up.
        auto c = assumedExtendedDemo(Powertrain::Electric);
        c.base.initialSpeedMps = 20;
        c.base.throttle = 0;
        c.base.dragAreaM2 = 0;
        c.base.rollingCoefficient = 0;
        c.accessoryPowerW = 0;
        c.base.durationS = 6;
        c.crossWindMps = 12;
        ExtendedExperiment e(c);
        const auto end = finish(e);
        require(std::abs(end.yawRateRadS) > 1e-4 && std::abs(end.yawRateRadS) < 0.5,
                "bounded nonzero crosswind yaw response");
        require(end.lateralPositionM > 0.1, "world path drifts under crosswind");
        require(std::isfinite(end.lateralVelocityMps), "lateral velocity finite");
    }
    {
        // Out-of-range steer is rejected, never clamped.
        auto c = assumedExtendedDemo();
        c.steerAngleRad = 2.0;
        bool threw = false;
        try {
            ExtendedExperiment bad(c);
        } catch (const std::invalid_argument&) {
            threw = true;
        }
        require(threw, "out-of-range steer rejected");
    }
}

ExtendedConfig endpointConfig() {
    auto c = assumedExtendedDemo(Powertrain::Electric);
    c.base.initialSpeedMps = 20; // m/s, DES O4 initially vy=r=0
    c.base.throttle = c.base.dragAreaM2 = c.base.rollingCoefficient = 0;
    c.accessoryPowerW = 0;
    c.base.stepS = 0.004;   // s
    c.base.durationS = 0.2; // s, common refinement endpoint
    c.steerAngleRad = 0.01; // rad, assumed mathematical fixture
    return c;
}

void endpointBalance(const ExtendedConfig& c, const ExtendedSnapshot& s,
                     endpoint_test::Pair reference, double appliedY) {
    const double m = c.base.massKg + c.payloadKg;
    const double contact = endpoint_test::contactY(c, s.motion.speedMps, reference);
    near(s.lateralVelocityMps, reference[0], 1e-10, 1, "matrix endpoint vy (m/s)");
    near(s.yawRateRadS, reference[1], 1e-10, 1, "matrix endpoint r (rad/s)");
    near(s.lateralAccelerationMps2, (contact + appliedY) / m, 1e-10, g, "endpoint force balance (m/s2)");
    double moment = 0;
    for (std::size_t a = 0; a < 2; ++a) {
        const auto& axle = s.axles[a];
        const double track = a == 0 ? c.frontTrackM : c.rearTrackM;
        const double share = a == 0 ? c.frontRollStiffnessFraction : 1 - c.frontRollStiffnessFraction;
        require(axle.leftNormalForceN > 0 && axle.rightNormalForceN > 0, "positive endpoint wheels");
        near(axle.leftNormalForceN + axle.rightNormalForceN, axle.normalForceN, 1e-10, m * g, "axle support conserved");
        const double local = (axle.rightNormalForceN - axle.leftNormalForceN) * track / 2;
        near(local, share * c.cgHeightM * contact, 1e-10, m * g * c.wheelbaseM, "endpoint contact roll share");
        moment += local;
    }
    near(moment, c.cgHeightM * contact, 1e-10, m * g * c.wheelbaseM, "whole contact roll moment; no CG arm");
}

void endpointAy() {
    for (bool windOnly : {false, true}) {
        auto c = endpointConfig();
        c.base.durationS = c.base.stepS;
        if (windOnly) {
            c.steerAngleRad = 0;
            c.crossWindMps = 12; // m/s, CG input, initially zero tire side slip
        }
        ExtendedExperiment e(c);
        const auto initial = e.snapshot();
        require(initial.lateralVelocityMps == 0 && initial.yawRateRadS == 0 && initial.lateralAccelerationMps2 == 0,
                "t0 has no completed interval");
        for (const auto& a : initial.axles)
            require(a.leftNormalForceN == a.normalForceN / 2 && a.rightNormalForceN == a.normalForceN / 2, "t0 half loads");
        const double side = .5 * initial.airDensityKgM3 * c.crossWindDragAreaM2 * c.crossWindMps * std::abs(c.crossWindMps);
        const auto expected = endpoint_test::matrixStep(c, {}, 20, c.base.stepS, side);
        e.step();
        const auto s = e.snapshot();
        std::cout << std::setprecision(17) << "endpoint wind_only=" << windOnly << " published_ay=" << s.lateralAccelerationMps2
                  << " matrix_force_ay=" << (endpoint_test::contactY(c, 20, expected) + side) / c.base.massKg
                  << " old_mixed_ay=" << expected[0] / c.base.stepS + 20 * expected[1] << '\n';
        endpointBalance(c, s, expected, side);
    }
    auto c = endpointConfig();
    c.base.initialSpeedMps = .49;
    c.crossWindMps = 12;
    ExtendedExperiment slow(c);
    slow.step();
    const auto s = slow.snapshot();
    require(s.lateralVelocityMps == 0 && s.yawRateRadS == 0 && s.lateralAccelerationMps2 == 0, "below floor unapplied");
    for (const auto& a : s.axles)
        require(a.leftNormalForceN == a.normalForceN / 2 && a.rightNormalForceN == a.normalForceN / 2, "unapplied force no split");
}

void endpointAySymmetry() {
    auto c = endpointConfig();
    c.crossWindMps = 8;
    c.payloadKg = 120;
    c.frontTrackM = 1.52;
    c.rearTrackM = 1.61;
    c.frontRollStiffnessFraction = .62;
    auto mirror = c;
    mirror.steerAngleRad *= -1;
    mirror.crossWindMps *= -1;
    ExtendedExperiment left(c), right(mirror);
    endpoint_test::Pair state{};
    const double side = .5 * left.snapshot().airDensityKgM3 * c.crossWindDragAreaM2 * 64;
    for (int i = 0; i < 10; ++i) {
        state = endpoint_test::matrixStep(c, state, 20, c.base.stepS, side);
        left.step();
        right.step();
        const auto a = left.snapshot(), b = right.snapshot();
        endpointBalance(c, a, state, side);
        endpointBalance(mirror, b, {-state[0], -state[1]}, -side);
        near(a.lateralAccelerationMps2, -b.lateralAccelerationMps2, 1e-10, g, "ay sign symmetry");
        for (std::size_t k = 0; k < 2; ++k) {
            near(a.axles[k].leftNormalForceN, b.axles[k].rightNormalForceN, 1e-10, c.base.massKg * g, "left/right mirrored");
            near(a.axles[k].rightNormalForceN, b.axles[k].leftNormalForceN, 1e-10, c.base.massKg * g, "right/left mirrored");
        }
    }
}

void endpointAyRefinement() {
    std::array<std::array<double, 7>, 3> result{};
    for (std::size_t level = 0; level < 3; ++level) {
        auto c = endpointConfig();
        c.base.stepS = .004 / std::pow(2., level);
        ExtendedExperiment e(c);
        endpoint_test::Pair state{};
        while (e.snapshot().motion.status != RunStatus::Completed) {
            const double before = e.snapshot().motion.timeS;
            e.step();
            const auto s = e.snapshot();
            state = endpoint_test::matrixStep(c, state, 20, s.motion.timeS - before);
            endpointBalance(c, s, state, 0);
        }
        const auto s = e.snapshot();
        result[level] = {s.lateralVelocityMps, s.yawRateRadS, s.lateralAccelerationMps2,
                         s.axles[0].leftNormalForceN, s.axles[0].rightNormalForceN,
                         s.axles[1].leftNormalForceN, s.axles[1].rightNormalForceN};
    }
    const auto c = endpointConfig();
    const double normal = c.base.massKg * g;
    const std::array<double, 7> scales{1, 1, g, normal, normal, normal, normal}; // SI, DES O9 predeclared
    for (std::size_t j = 0; j < scales.size(); ++j) {
        near(result[1][j], result[2][j], .01, scales[j], "h/h2/h4 last two <=1%");
        std::cout << "endpoint refinement quantity=" << j << " coarse_difference=" << result[1][j] - result[0][j]
                  << " fine_difference=" << result[2][j] - result[1][j] << " (no formal order claim)\n";
    }
}

struct Case {
    std::string_view name;
    void (*run)();
};
void lateralLoadTransfer() {
    // 1. Steady-circle split. The per-axle share check is a transcription
    //    (self-consistency) check of Delta_i = phi_i*m*ay*h/t_i; the
    //    independent checks are the whole-vehicle overturning-moment balance
    //    sum_i (F_R - F_L)*t_i/2 == m*ay*h (independent of the phi split),
    //    load conservation and the sign convention.
    {
        auto c = assumedExtendedDemo();
        c.payloadKg = 120;
        c.frontTrackM = 1.52;
        c.rearTrackM = 1.61;
        c.cgHeightM = 0.53;
        c.frontRollStiffnessFraction = 0.62;
        const double m = c.base.massKg + c.payloadKg;
        const std::array<double, 2> axle{m * g * 0.52, m * g * 0.48};
        for (const double sign : {1.0, -1.0}) {
            const double v = 18.0, radius = 85.0;
            const double ay = sign * v * v / radius;
            const auto w = quasiStaticWheelLoads(c, axle, ay);
            const std::array<double, 2> phi{0.62, 0.38}, t{1.52, 1.61};
            for (std::size_t a = 0; a < 2; ++a) {
                near((w[a].rightN - w[a].leftN) * t[a] / 2, phi[a] * m * ay * 0.53, 1e-10, 1,
                     "analytic roll-moment share");
                near(w[a].leftN + w[a].rightN, axle[a], 1e-10, 1, "axle load conserved");
                require(sign > 0 ? w[a].rightN > w[a].leftN : w[a].leftN > w[a].rightN,
                        "left turn (+ay) loads right/outside wheels");
            }
            near(w[0].leftN + w[0].rightN + w[1].leftN + w[1].rightN, m * g, 1e-10, 1,
                 "four wheel loads sum to weight");
            near((w[0].rightN - w[0].leftN) * t[0] / 2 + (w[1].rightN - w[1].leftN) * t[1] / 2, m * ay * 0.53,
                 1e-10, 1, "whole-vehicle overturning moment m*ay*h");
        }
    }
    // 2. Integrated turn: every accepted snapshot obeys the split identity with
    //    its own published ay and axle loads (no second transfer/double count).
    auto turn = [](double stepS) {
        auto c = assumedExtendedDemo(Powertrain::Electric);
        c.base.initialSpeedMps = 18;
        c.base.throttle = 0.2;
        c.base.durationS = 3;
        c.base.stepS = stepS;
        c.steerAngleRad = 0.05;
        c.frontRollStiffnessFraction = 0.6;
        return c;
    };
    {
        const auto c = turn(0.002);
        ExtendedExperiment e(c);
        const double m = c.base.massKg + c.payloadKg;
        finish(e, [&](const ExtendedSnapshot& s) {
            for (std::size_t a = 0; a < 2; ++a) {
                const auto& x = s.axles[a];
                near(x.leftNormalForceN + x.rightNormalForceN, x.normalForceN, 1e-10, 1,
                     "integrated wheel sum equals axle load");
                const double phi = a == 0 ? c.frontRollStiffnessFraction : 1 - c.frontRollStiffnessFraction;
                const double t = a == 0 ? c.frontTrackM : c.rearTrackM;
                near((x.rightNormalForceN - x.leftNormalForceN) * t / 2,
                     phi * m * s.lateralAccelerationMps2 * c.cgHeightM, 1e-10, 1,
                     "integrated split uses published ay");
            }
        });
        require(e.snapshot().lateralAccelerationMps2 > 1.0 &&
                    e.snapshot().axles[0].rightNormalForceN > e.snapshot().axles[0].leftNormalForceN,
                "left turn transfers load to the right wheels");
    }
    // 3. Refinement h, h/2, h/4: last two levels differ <= 1% (scale m*g/4).
    {
        std::array<ExtendedSnapshot, 3> r{};
        const std::array<double, 3> hs{0.004, 0.002, 0.001};
        for (std::size_t i = 0; i < 3; ++i) {
            ExtendedExperiment e(turn(hs[i]));
            r[i] = finish(e);
        }
        const auto c = turn(0.001);
        const double scale = (c.base.massKg + c.payloadKg) * g / 4;
        const auto diff = [&](const ExtendedSnapshot& a, const ExtendedSnapshot& b) {
            double d = 0;
            for (std::size_t k = 0; k < 2; ++k)
                d = std::max({d, std::abs(a.axles[k].leftNormalForceN - b.axles[k].leftNormalForceN) / scale,
                              std::abs(a.axles[k].rightNormalForceN - b.axles[k].rightNormalForceN) / scale});
            d = std::max(d, std::abs(a.lateralAccelerationMps2 - b.lateralAccelerationMps2) /
                                std::max(1.0, std::abs(b.lateralAccelerationMps2)));
            return d;
        };
        const double coarse = diff(r[0], r[1]), fine = diff(r[1], r[2]);
        std::cout << "lateral_load_transfer refinement: |h-h/2|=" << coarse << " |h/2-h/4|=" << fine
                  << (fine <= coarse ? " (monotone)" : " (NON-MONOTONE: UNVALIDATED)") << '\n';
        require(fine <= 0.01, "lateral load refinement last two levels <= 1%");
    }
    // 4. Wheel lift is an explicit failure; last accepted state is retained.
    {
        auto c = turn(0.001);
        c.frontTrackM = 0.5;
        c.cgHeightM = 1.2;
        c.frontRollStiffnessFraction = 1.0;
        c.steerAngleRad = 0.08;
        ExtendedExperiment e(c);
        e.start();
        bool threw = false;
        ExtendedSnapshot before = e.snapshot();
        for (int i = 0; i < 3000 && !threw; ++i) {
            before = e.snapshot();
            try {
                e.step();
            } catch (const std::runtime_error& error) {
                threw = std::string(error.what()).find("lateral_load_transfer") != std::string::npos;
                require(threw, std::string("unexpected failure: ") + error.what());
            }
        }
        require(threw, "wheel lift raises an explicit lateral_load_transfer failure");
        const auto after = e.snapshot();
        require(after.motion.status == RunStatus::Failed, "status Failed after wheel lift");
        const auto a = values(before), b = values(after);
        for (std::size_t i = 0; i < a.size(); ++i)
            require(a[i] == b[i] || (std::isnan(a[i]) && std::isnan(b[i])),
                    "failed step leaves accepted fields unchanged");
    }
}

constexpr std::array<Case, 23> cases{{{"extended.endpoint_ay", endpointAy}, {"extended.endpoint_ay_symmetry", endpointAySymmetry}, {"extended.endpoint_ay_refinement", endpointAyRefinement}, {"extended.nonpositive_axle", nonpositiveAxle}, {"extended.zero_contact", zeroContact}, {"extended.load_failure_atomicity", loadFailureAtomicity}, {"extended.load_solver_reject", loadSolverReject}, {"extended.cg_aero_loads", cgAeroLoads}, {"extended.contact_moment_balance", contactMomentBalance}, {"extended.launch_slip", launchSlip}, {"extended.thermal_cooling", thermalCooling}, {"extended.engine_warmup", engineWarmup}, {"extended.shift_boost", shiftBoost}, {"extended.environment", environment}, {"extended.energy", energy}, {"extended.convergence", convergence}, {"extended.lifecycle_invalid", lifecycleInvalid}, {"extended.determinism", determinism}, {"extended.braking_rest", brakingRest}, {"extended.load_transfer", loadTransfer}, {"extended.lateral_turn", lateralTurn}, {"extended.lateral_load_transfer", lateralLoadTransfer}, {"extended.ev", ev}}};
} // namespace

int main(int argc, char** argv) {
    std::cout << std::setprecision(12);
    if (argc > 2) {
        std::cerr << "Usage: vehicle_extended_tests [extended.case]\n";
        return 2;
    }
    bool selected = false;
    int failures = 0;
    auto selectedCases = std::vector<Case>(cases.begin(), cases.end());
    selectedCases.push_back({"extended.tiny_terminal", tinyTerminal});
    selectedCases.push_back({"extended.step_exhaustion", stepExhaustion});
    for (const auto& test : selectedCases) {
        if (argc == 2 && test.name != argv[1])
            continue;
        selected = true;
        const auto begin = std::chrono::steady_clock::now();
        try {
            test.run();
            std::cout << "PASS " << test.name << " ("
                      << std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count()
                      << " s wall)\n";
        } catch (const std::exception& error) {
            ++failures;
            std::cerr << "FAIL " << test.name << ": " << error.what() << '\n';
        }
    }
    if (!selected) {
        std::cerr << "Unknown extended test: " << (argc == 2 ? argv[1] : "") << '\n';
        return 2;
    }
    return failures ? 1 : 0;
}
