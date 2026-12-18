#include "analytic_csv.hpp"
#include "vehicle/extended.hpp"
#include "vehicle/lateral.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {

struct Check {
    std::string name;
    bool pass;
    std::string detail;
};

struct Solved {
    p1in::Interval interval;
    double vyRk4;
    double yawRk4;
    long double vyExact;
    long double yawExact;
    int evaluations;
    p1ref::EigenPair eigen;
    long double radiusSubstep;
    long double radiusFull;
    int minimumDecayingSubsteps;
    bool productStable;
    bool continuousStable;
    long double exactNormRatio;
    long double rk4NormRatio;
    std::string judgment;
};

std::vector<Check> checks;

void expect(bool pass, const std::string& name, const std::string& detail) {
    checks.push_back({name, pass, detail});
}

bool near(long double got, long double want, long double relative, long double absoluteFloor) {
    return std::abs(got - want) <= relative * std::max(std::abs(want), absoluteFloor);
}

vehicle::lateral::Parameters parametersOf(const p1in::Plant& plant) {
    vehicle::lateral::Parameters parameters;
    parameters.massKg = plant.massKg;
    parameters.yawInertiaKgM2 = plant.yawInertiaKgM2;
    parameters.frontAxleToCgM = plant.frontAxleToCgM;
    parameters.rearAxleToCgM = plant.rearAxleToCgM;
    parameters.frontCorneringStiffnessNPerRad = plant.frontCorneringNPerRad;
    parameters.rearCorneringStiffnessNPerRad = plant.rearCorneringNPerRad;
    return parameters;
}

struct Integrated {
    double lateralVelocityMps;
    double yawRateRadS;
    int evaluations;
};

Integrated integrate(const p1in::Interval& row, double lateralVelocity, double yawRate, int substeps) {
    const vehicle::lateral::Parameters parameters = parametersOf(row.plant);
    const vehicle::lateral::ExternalInput input{row.lateralForceN, row.yawMomentNm};
    vehicle::lateral::State state{lateralVelocity, yawRate};
    for (int i = 0; i < substeps; ++i) {
        const double begin = row.durationS * static_cast<double>(i) / static_cast<double>(substeps);
        const double end = row.durationS * static_cast<double>(i + 1) / static_cast<double>(substeps);
        state = vehicle::lateral::advance(parameters, state, row.speedMps, row.steerRad, end - begin, input);
    }
    return {state.lateralVelocityMps, state.yawRateRadS, 4 * substeps};
}

long double normRatio(long double lateral, long double yaw, long double lateral0, long double yaw0) {
    return std::hypot(lateral, yaw) / std::hypot(lateral0, yaw0);
}

std::string judge(bool continuousStable, long double spectralRadius, long double exactRatio, long double rk4Ratio) {
    if (!continuousStable) {
        return "REAL_OVERSTEER_INSTABILITY";
    }
    if (spectralRadius > 1.0L + 1.0e-8L) {
        if (exactRatio < 1.0L && rk4Ratio > 1.0L) {
            return "NUMERICAL_AMPLIFICATION_EXCITED";
        }
        return "NUMERICAL_AMPLIFICATION_UNEXCITED_MODE";
    }
    return "CONTINUOUS_STABLE_RK4_INSIDE";
}

Solved solve(const p1in::Interval& row) {
    const Integrated numerical = integrate(row, row.lateralVelocity0Mps, row.yawRate0RadS, row.substeps);
    const p1ref::Plant plant = p1in::promote(row.plant);
    const p1ref::Affine system = p1ref::affineSystem(plant, row.speedMps, row.steerRad, row.lateralForceN, row.yawMomentNm);
    const p1ref::EigenPair eigen = p1ref::eigenvalues(system);
    const p1ref::State exact = p1in::exactInterval(row);
    const long double substep = row.durationS / static_cast<long double>(row.substeps);
    Solved solved;
    solved.interval = row;
    solved.vyRk4 = numerical.lateralVelocityMps;
    solved.yawRk4 = numerical.yawRateRadS;
    solved.vyExact = exact.lateralVelocityMps;
    solved.yawExact = exact.yawRateRadS;
    solved.evaluations = numerical.evaluations;
    solved.eigen = eigen;
    solved.radiusSubstep = p1ref::rk4SpectralRadius(eigen, substep);
    solved.radiusFull = p1ref::rk4SpectralRadius(eigen, row.durationS);
    solved.minimumDecayingSubsteps = p1ref::decayingModeSubsteps(eigen, row.durationS);
    solved.productStable = vehicle::lateral::isStableAtSpeed(parametersOf(row.plant), row.speedMps);
    solved.continuousStable = p1ref::asymptoticallyStable(eigen);
    solved.exactNormRatio = normRatio(exact.lateralVelocityMps, exact.yawRateRadS, row.lateralVelocity0Mps, row.yawRate0RadS);
    solved.rk4NormRatio = normRatio(numerical.lateralVelocityMps, numerical.yawRateRadS, row.lateralVelocity0Mps, row.yawRate0RadS);
    solved.judgment = judge(solved.continuousStable, solved.radiusSubstep, solved.exactNormRatio, solved.rk4NormRatio);
    return solved;
}

const Solved* findRow(const std::vector<Solved>& rows, const std::string& id) {
    for (const auto& row : rows) {
        if (row.interval.id == id) {
            return &row;
        }
    }
    return nullptr;
}

void writeComparison(std::ostream& out, const std::vector<Solved>& rows) {
    out << "id,substeps,duration_s,speed_mps,steer_rad,vy0_mps,r0_rad_s,vy_rk4_mps,r_rk4_rad_s,"
           "vy_exact_mps,r_exact_rad_s,abs_err_vy_mps,abs_err_r_rad_s,norm_ratio_rk4,norm_ratio_exact,"
           "derivative_evaluations,lambda1_re,lambda1_im,lambda2_re,lambda2_im,rk4_radius_substep,"
           "rk4_radius_full_duration,continuous,product_isStableAtSpeed,n_min_decaying,judgment\n";
    for (const auto& row : rows) {
        out << row.interval.id << ',' << row.interval.substeps << ',' << p1out::sci(row.interval.durationS) << ','
            << p1out::sci(row.interval.speedMps) << ',' << p1out::sci(row.interval.steerRad) << ','
            << p1out::sci(row.interval.lateralVelocity0Mps) << ',' << p1out::sci(row.interval.yawRate0RadS) << ','
            << p1out::sci(row.vyRk4) << ',' << p1out::sci(row.yawRk4) << ',' << p1out::sci(row.vyExact) << ','
            << p1out::sci(row.yawExact) << ',' << p1out::sci(std::abs(row.vyRk4 - row.vyExact)) << ','
            << p1out::sci(std::abs(row.yawRk4 - row.yawExact)) << ',' << p1out::sci(row.rk4NormRatio) << ','
            << p1out::sci(row.exactNormRatio) << ',' << row.evaluations << ',' << p1out::sci(row.eigen.first.real()) << ','
            << p1out::sci(row.eigen.first.imag()) << ',' << p1out::sci(row.eigen.second.real()) << ','
            << p1out::sci(row.eigen.second.imag()) << ',' << p1out::sci(row.radiusSubstep) << ','
            << p1out::sci(row.radiusFull) << ',' << (row.continuousStable ? "stable" : "unstable") << ','
            << (row.productStable ? "true" : "false") << ',' << row.minimumDecayingSubsteps << ',' << row.judgment << '\n';
    }
}

void markdownRow(std::ostream& out, const Solved& row) {
    out << "| `" << row.interval.id << "` | " << p1out::sci(row.interval.speedMps) << " | " << p1out::sci(row.interval.durationS)
        << " | " << row.interval.substeps << " | " << p1out::sci(row.vyRk4) << " | " << p1out::sci(row.vyExact) << " | "
        << p1out::sci(row.yawRk4) << " | " << p1out::sci(row.yawExact) << " | " << p1out::sci(std::abs(row.vyRk4 - row.vyExact))
        << " | " << row.evaluations << " | " << p1out::sci(row.radiusSubstep) << " | " << row.judgment << " |\n";
}

std::string markdownTable(const std::vector<Solved>& rows, std::size_t begin, std::size_t end) {
    std::ostringstream out;
    out << "| id | vx m/s | duration s | substeps | vy RK4 | vy exact | r RK4 | r exact | abs vy error | evals | RK4 radius | judgment |\n"
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|\n";
    for (std::size_t i = begin; i < end; ++i) {
        markdownRow(out, rows[i]);
    }
    return out.str();
}

struct ProbeText {
    std::string entry;
    std::string reachability;
    std::string piecewise;
    std::string extended;
};

void scalarReferenceChecks() {
    const p1ref::Plant plant = p1in::promote(p1in::baselinePlant());
    const long double speed = 0.5L;
    const long double time = 0.01L;
    const long double lambdaLateral = -(plant.frontCorneringNPerRad + plant.rearCorneringNPerRad) / (plant.massKg * speed);
    const long double lambdaYaw = -(plant.frontAxleToCgM * plant.frontAxleToCgM * plant.frontCorneringNPerRad +
                                     plant.rearAxleToCgM * plant.rearAxleToCgM * plant.rearCorneringNPerRad) /
                                   (plant.yawInertiaKgM2 * speed);
    const long double scalarLateral = 0.001L * std::exp(lambdaLateral * time);
    const p1ref::State matrix = p1ref::exactAt(plant, speed, 0, 0, 0, {0.001L, 0}, time);
    expect(near(matrix.lateralVelocityMps, scalarLateral, 1e-12L, 1e-18L), "scalar_vy_matches_matrix_exponential",
           "scalar=" + p1out::sci(scalarLateral) + " matrix=" + p1out::sci(matrix.lateralVelocityMps));
    expect(std::abs(matrix.yawRateRadS) < 1e-18L, "symmetric_homogeneous_yaw_exact_zero", p1out::sci(matrix.yawRateRadS));
    expect(lambdaLateral < 0 && lambdaYaw < 0, "baseline_eigenvalues_negative",
           "lambda_vy=" + p1out::sci(lambdaLateral) + " lambda_r=" + p1out::sci(lambdaYaw));

    const long double steeredSpeed = 5.0L;
    const long double steer = 0.01L;
    const long double steeredTime = 0.01L;
    const long double steeredYaw = -(plant.frontAxleToCgM * plant.frontAxleToCgM * plant.frontCorneringNPerRad +
                                      plant.rearAxleToCgM * plant.rearAxleToCgM * plant.rearCorneringNPerRad) /
                                    (plant.yawInertiaKgM2 * steeredSpeed);
    const long double wheelbase = plant.frontAxleToCgM + plant.rearAxleToCgM;
    const long double steadyYaw = steeredSpeed * steer / wheelbase;
    const long double scalarYaw = steadyYaw * (1.0L - std::exp(steeredYaw * steeredTime));
    const p1ref::State steered = p1ref::exactAt(plant, steeredSpeed, steer, 0, 0, {0, 0}, steeredTime);
    expect(near(steered.yawRateRadS, scalarYaw, 1e-12L, 1e-18L), "decoupled_steer_yaw_matches_matrix_exponential",
           "scalar=" + p1out::sci(scalarYaw) + " matrix=" + p1out::sci(steered.yawRateRadS));

    const long double boundary = p1ref::rk4NegativeRealBoundary();
    const long double boundaryMagnitude = std::abs(p1ref::rk4Factor(std::complex<long double>(boundary, 0)));
    expect(std::abs(boundaryMagnitude - 1.0L) < 1e-9L && boundary < -2.0L && boundary > -3.5L, "rk4_real_axis_boundary",
           "z=" + p1out::sci(boundary) + " |R|=" + p1out::sci(boundaryMagnitude));
}

void polynomialChecks(const std::vector<Solved>& rows) {
    const p1in::Plant baseline = p1in::baselinePlant();
    for (const auto& row : rows) {
        const bool symmetric = row.interval.plant.frontAxleToCgM == baseline.frontAxleToCgM &&
                               row.interval.plant.rearAxleToCgM == baseline.rearAxleToCgM &&
                               row.interval.plant.frontCorneringNPerRad == baseline.frontCorneringNPerRad &&
                               row.interval.plant.rearCorneringNPerRad == baseline.rearCorneringNPerRad &&
                               row.interval.plant.massKg == baseline.massKg &&
                               row.interval.steerRad == 0 && row.interval.lateralForceN == 0 &&
                               row.interval.yawMomentNm == 0 && row.interval.yawRate0RadS == 0 && row.interval.substeps == 1;
        if (!symmetric) {
            continue;
        }
        const long double lambda = -(baseline.frontCorneringNPerRad + baseline.rearCorneringNPerRad) /
                                   (baseline.massKg * row.interval.speedMps);
        const long double factor = p1ref::rk4Factor(std::complex<long double>(lambda * row.interval.durationS, 0)).real();
        const long double predicted = row.interval.lateralVelocity0Mps * factor;
        expect(near(row.vyRk4, predicted, 1e-9L, 1e-14L) && std::abs(row.yawRk4) < 1e-14L,
               "rk4_polynomial_" + row.interval.id,
               "advance=" + p1out::sci(row.vyRk4) + " polynomial=" + p1out::sci(predicted) + " r=" + p1out::sci(row.yawRk4));
        expect(row.productStable == row.continuousStable, "stability_agreement_" + row.interval.id,
               std::string(row.productStable ? "product_stable" : "product_unstable") + "/" +
                   (row.continuousStable ? "eigen_stable" : "eigen_unstable"));
    }
}

vehicle::fuel::Metadata metadata(std::string units) {
    return {vehicle::fuel::Provenance::Assumed, "PHYS-CORE-1218-P1 synthetic fixture", "p1-lateral-fixture",
            "p1-synthetic-only", units, units, "2026-12-18", "audit fixture, not a measurement",
            "uncalibrated; mathematical fixture only", "memory-original"};
}

vehicle::DynamicFuelConfig dynamicFixture() {
    namespace f = vehicle::fuel;
    vehicle::DynamicChassis chassis{
        {1420, .31, 0, 0, .82, .15, .001, .4, 0, 0},
        321, 321, 0, 250000, 22000, 321, 3.2, 18000, .8, 2.7, 0, .47, 1.55, 1.57, .46, 0, 0, 0,
        {1420, 2300, 1.25, 1.45, 57000, 61000},
        metadata("kg;m;m^2;1;s;K;m;Pa;J/K;kg*m^2;N;m/s;rad;kg*m^2;N/rad")};
    vehicle::DynamicInitial initial{0, 8, 24, 29, 0, 0, 321, 321, 347, 0, 0, 0, {0.001, 0},
                                    metadata("m;m/s;rad/s;rad;K;rad;m;m/s;rad/s")};
    vehicle::rwd::FixedRwdDefinition transmission{
        "p1-fixed", "p1-synthetic-only", "p1-rwd", f::SourcePolicy::Exploratory, {"fixed-positive", metadata("1")},
        {2, metadata("1")}, {3, metadata("1")}, {.8, metadata("1")}, {.75, metadata("1")},
        {vehicle::rwd::WheelSpeedCapability::ActualWithSlip, metadata("1")}};
    vehicle::NetMechanicalMap map{{140, 210}, {0, .8}, {}, {330, 365},
                                  f::MapStation::EngineBrakeOutputBeforeExternalAccessories,
                                  metadata("rad/s;1;N*m;K")};
    for (double speed : map.speedAxisRadS) {
        for (double control : map.controlAxis) {
            map.torqueNm.push_back(control * (200 + .05 * (speed - 174)) - (12 + .01 * (speed - 174)));
        }
    }
    f::BsfcMap bsfc{{140, 210}, {40, 100}, {}, {330, 365}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories,
                    metadata("rad/s;N*m;K;kg/J")};
    for (double speed : bsfc.speedAxisRadS) {
        for (double torque : bsfc.torqueAxisNm) {
            bsfc.bsfcKgJ.push_back(1.3e-7 * (1 + .0008 * (speed - 174) + .003 * (torque - 68)));
        }
    }
    f::FuelModelDefinition fuel{"p1-fuel", "p1-synthetic-only", f::SourcePolicy::Exploratory, f::DeclaredScalar{61, metadata("rad/s")},
                                bsfc, std::nullopt, std::nullopt};
    return {"p1-dynamic", "p1-synthetic-only", f::SourcePolicy::Exploratory, chassis, initial, transmission, map, fuel,
            {348, f::AccessoryOwnership::ExternalCrankshaftMechanical, metadata("W")},
            {0, .017, metadata("kg")}, f::Mode::FiredCoupled, std::nullopt,
            {{6, 12}, {20, 35}, {20, 35}, {300, 350}, {1, 1, 1, 1, 1}, .001, 1e-13, 1e-7, 1e-8, true,
             metadata("m/s;rad/s;K;s;kg;J;1")}};
}

vehicle::ExtendedConfig coast(double speed, double step, double duration, double steer, double wind) {
    auto config = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    config.base.massKg = 1500;
    config.base.initialSpeedMps = speed;
    config.base.throttle = 0;
    config.base.brake = 0;
    config.base.dragAreaM2 = 0;
    config.base.rollingCoefficient = 0;
    config.accessoryPowerW = 0;
    config.base.stepS = step;
    config.base.durationS = duration;
    config.steerAngleRad = steer;
    config.crossWindMps = wind;
    config.wheelbaseM = 2.8;
    config.lateralAssumed = {1500, 2500, 1.4, 1.4, 120000, 120000};
    return config;
}

void writeText(const std::filesystem::path& path, const std::string& text) {
    std::ofstream out(path);
    if (!out) {
        throw std::runtime_error("cannot write " + path.string());
    }
    out << text;
}

std::string runProbe(const std::filesystem::path& directory) {
    std::filesystem::create_directories(directory);
    scalarReferenceChecks();

    const long double critical = p1ref::criticalSpeedMps(p1in::promote(p1in::oversteerPlant()));
    expect(std::isfinite(static_cast<double>(critical)) && critical > 0, "oversteer_critical_speed_finite", p1out::sci(critical));

    std::vector<p1in::Interval> intervals = p1in::baselineSubsteps();
    const auto sweep = p1in::speedStepSweep();
    const auto asymmetric = p1in::asymmetricCases();
    const auto oversteer = p1in::oversteerCases(static_cast<double>(critical));
    const auto sanity = p1in::sanityIntervals();
    intervals.insert(intervals.end(), sweep.begin(), sweep.end());
    intervals.insert(intervals.end(), asymmetric.begin(), asymmetric.end());
    intervals.insert(intervals.end(), oversteer.begin(), oversteer.end());
    intervals.insert(intervals.end(), sanity.begin(), sanity.end());

    std::vector<Solved> rows;
    rows.reserve(intervals.size());
    for (const auto& interval : intervals) {
        rows.push_back(solve(interval));
    }
    polynomialChecks(rows);
    for (const auto& row : rows) {
        if (row.interval.id.rfind("oversteer_", 0) == 0 || row.interval.id.rfind("asymmetric_", 0) == 0) {
            expect(row.productStable == row.continuousStable, "stability_agreement_" + row.interval.id,
                   std::string(row.productStable ? "product_stable" : "product_unstable") + "/" +
                       (row.continuousStable ? "eigen_stable" : "eigen_unstable"));
        }
    }

    const Solved* single = findRow(rows, "baseline_T10ms_n1");
    const Solved* fine = findRow(rows, "baseline_T10ms_n100");
    const Solved* affine = findRow(rows, "affine_sanity_vx5_h1ms");
    const Solved* above = findRow(rows, "oversteer_above_critical_h1ms");
    const Solved* horizon = findRow(rows, "oversteer_above_critical_T1s_h1ms");
    const Solved* below = findRow(rows, "oversteer_below_critical_moderate_h10ms");
    const Solved* unexcited = findRow(rows, "sweep_vx0.600000_h0.010000");
    expect(single && fine && affine && above && horizon && below, "required_rows_present", "baseline, sanity, oversteer");
    if (single && fine) {
        const long double singleError = std::abs(single->vyRk4 - single->vyExact);
        const long double fineError = std::abs(fine->vyRk4 - fine->vyExact);
        expect(fineError < singleError, "hundred_substeps_reduce_vy_error",
               "n1=" + p1out::sci(singleError) + " n100=" + p1out::sci(fineError));
    }
    if (affine) {
        expect(std::abs(affine->vyRk4 - affine->vyExact) < 1e-10L && std::abs(affine->yawRk4 - affine->yawExact) < 1e-10L,
               "affine_small_step_tracks_exact",
               "vy_err=" + p1out::sci(affine->vyRk4 - affine->vyExact) + " r_err=" + p1out::sci(affine->yawRk4 - affine->yawExact));
    }
    if (above) {
        expect(!above->continuousStable && above->radiusSubstep > 1.0L, "above_critical_mode_outside_unit_circle",
               "radius=" + p1out::sci(above->radiusSubstep) + " one_step_norm_ratio=" + p1out::sci(above->exactNormRatio));
    }
    if (horizon) {
        expect(horizon->exactNormRatio > 2.0L && near(horizon->rk4NormRatio, horizon->exactNormRatio, 1e-8L, 1e-8L),
               "above_critical_horizon_grows_and_rk4_tracks",
               "exact_ratio=" + p1out::sci(horizon->exactNormRatio) + " rk4_ratio=" + p1out::sci(horizon->rk4NormRatio));
    }
    if (below) {
        expect(below->continuousStable && below->exactNormRatio < 1.0L && below->radiusSubstep <= 1.0L + 1e-8L,
               "below_critical_decays_inside_rk4",
               "exact_ratio=" + p1out::sci(below->exactNormRatio) + " radius=" + p1out::sci(below->radiusSubstep));
    }

    const vehicle::lateral::Parameters baseline = parametersOf(p1in::baselinePlant());
    const vehicle::lateral::State initial{0.001, 0};
    const auto staged = vehicle::lateral::advanceWithStages(baseline, initial, 0.5, 0, 0.010);
    const auto once = vehicle::lateral::advance(baseline, initial, 0.5, 0, 0.010);
    expect(staged.stages.size() == 4 && staged.endpoint.lateralVelocityMps == once.lateralVelocityMps &&
               staged.endpoint.yawRateRadS == once.yawRateRadS,
           "advance_matches_staged_endpoint", "stages=" + std::to_string(staged.stages.size()));

    std::ostringstream entry;
    entry << "case,channel,speed_mps,step_s,threw,exception_type,message,vy_mps,r_rad_s\n";
    auto refusal = [&](const std::string& name, double speed, double step, bool shouldThrow) {
        bool threw = false;
        std::string type = "none";
        std::string message;
        double lateral = 0;
        double yaw = 0;
        try {
            const auto state = vehicle::lateral::advance(baseline, initial, speed, 0, step);
            lateral = state.lateralVelocityMps;
            yaw = state.yawRateRadS;
        } catch (const std::invalid_argument& error) {
            threw = true;
            type = "std::invalid_argument";
            message = error.what();
        } catch (const std::exception& error) {
            threw = true;
            type = "std::exception";
            message = error.what();
        }
        entry << name << ",lateral::advance," << p1out::sci(speed) << ',' << p1out::sci(step) << ','
              << (threw ? "true" : "false") << ',' << type << ",\"" << message << "\"," << p1out::sci(lateral) << ','
              << p1out::sci(yaw) << '\n';
        expect(threw == shouldThrow, "entry_" + name, threw ? message : "accepted vy=" + p1out::sci(lateral));
    };
    refusal("below_floor_0.49", 0.49, 0.001, true);
    refusal("just_below_floor", std::nextafter(0.5, 0.0), 0.001, true);
    refusal("zero_speed", 0, 0.001, true);
    refusal("negative_speed", -1, 0.001, true);
    refusal("nan_speed", std::numeric_limits<double>::quiet_NaN(), 0.001, true);
    refusal("floor_accepted", 0.5, 0.010, false);
    refusal("api_step_above_public_max", 0.5, 0.020, false);

    std::ostringstream reach;
    reach << "channel,item,reachable,executed,evidence\n";
    auto reachRow = [&](const std::string& channel, const std::string& item, const std::string& reachable,
                        const std::string& executed, const std::string& evidence) {
        reach << channel << ',' << item << ',' << reachable << ',' << executed << ",\"" << evidence << "\"\n";
    };
    reachRow("lateral::advance", "baseline_vy0.001_r0_vx0.5_h10ms_delta0", "yes", "yes", "direct call recorded in comparison.csv");
    reachRow("lateral::advance", "h_20ms", "yes", "yes", "API has no 10 ms upper bound");
    reachRow("ExtendedConfig", "t0_nonzero_lateral", "no", "yes", "demo reset forces lateral state to zero");
    reachRow("ExtendedConfig", "public_vx0.5_h10ms", "yes", "see extended table", "stepS upper bound is 0.01 s");
    reachRow("ExtendedConfig", "stepS_20ms", "no", "yes", "config range rejects stepS above 0.01 s");
    reachRow("DynamicInitial", "nonzero_lateral_at_fixture_speed", "yes", "yes", "synthetic dynamic fixture, speed domain [6,12] m/s");
    reachRow("DynamicInitial", "baseline_ic_at_vx0.5", "not rejected by lateral fields", "NOT_RUN",
             "available synthetic fixture speed domain is [6,12]; lowering it is a longitudinal configuration outside this lateral audit");

    std::ostringstream extended;
    extended << "case,result,detail\n";
    auto recordExtended = [&](const std::string& name, const std::string& result, const std::string& detail) {
        extended << name << ',' << result << ",\"" << detail << "\"\n";
    };

    bool publicStepRejected = false;
    std::string publicStepMessage;
    try {
        vehicle::ExtendedExperiment unused(coast(0.5, 0.02, 0.02, 0, 0));
        (void)unused;
    } catch (const std::invalid_argument& error) {
        publicStepRejected = true;
        publicStepMessage = error.what();
    } catch (const std::exception& error) {
        publicStepMessage = error.what();
    }
    recordExtended("extended_step_20ms", publicStepRejected ? "rejected" : "accepted", publicStepMessage);
    expect(publicStepRejected, "extended_rejects_20ms_public_step", publicStepMessage);

    try {
        auto config = coast(0.49, 0.01, 0.01, 0.02, 5);
        vehicle::ExtendedExperiment experiment(config);
        const auto before = experiment.snapshot();
        experiment.start();
        experiment.step();
        const auto after = experiment.snapshot();
        const bool frozen = after.lateralVelocityMps == 0 && after.yawRateRadS == 0 && after.lateralAccelerationMps2 == 0 &&
                            after.motion.status != vehicle::RunStatus::Failed;
        recordExtended("extended_freeze_vx0.49", frozen ? "published_zeros_no_throw" : "not_frozen",
                       "t0_vy=" + p1out::sci(before.lateralVelocityMps) + " vy=" + p1out::sci(after.lateralVelocityMps) +
                           " r=" + p1out::sci(after.yawRateRadS) + " ay=" + p1out::sci(after.lateralAccelerationMps2) +
                           " speed=" + p1out::sci(after.motion.speedMps) + " heading=" + p1out::sci(after.headingRad));
        expect(before.lateralVelocityMps == 0 && before.yawRateRadS == 0, "extended_t0_lateral_is_zero", "demo reset");
        expect(frozen, "extended_freeze_publishes_zeros", "steer and crosswind present, no exception");
        entry << "extended_freeze,ExtendedExperiment," << p1out::sci(0.49) << ',' << p1out::sci(0.01)
              << ",false,none,\"published vy=r=ay=0 while lateral::advance rejects 0.49\","
              << p1out::sci(after.lateralVelocityMps) << ',' << p1out::sci(after.yawRateRadS) << '\n';
    } catch (const std::exception& error) {
        recordExtended("extended_freeze_vx0.49", "threw", error.what());
        expect(false, "extended_freeze_publishes_zeros", error.what());
    }

    long double extendedCoarseVyError = -1;
    long double extendedFineVyError = -1;
    auto runCoast = [&](const std::string& name, double step, int count, double steer) {
        try {
            auto config = coast(0.5, step, step * count, steer, 0);
            vehicle::ExtendedExperiment experiment(config);
            experiment.start();
            p1ref::State exact{0, 0};
            double previousTime = 0;
            vehicle::lateral::State previous{0, 0};
            double maxLocal = 0;
            double minSpeed = 1e300;
            double maxSpeed = 0;
            std::size_t lastSubsteps = 0;
            for (int i = 0; i < count; ++i) {
                experiment.step();
                const auto snapshot = experiment.snapshot();
                const double dt = snapshot.motion.timeS - previousTime;
                const p1in::Plant plant = p1in::baselinePlant();
                exact = p1ref::exactAt(p1in::promote(plant), snapshot.motion.speedMps, steer, 0, 0, exact, dt);
                vehicle::lateral::Parameters parameters = parametersOf(plant);
                parameters.massKg = config.base.massKg + config.payloadKg;
                const auto local = vehicle::lateral::advance(parameters, previous, snapshot.motion.speedMps, steer, dt);
                if (snapshot.motion.speedMps >= vehicle::lateral::minimumSpeedMps) {
                    maxLocal = std::max(maxLocal, std::abs(local.lateralVelocityMps - snapshot.lateralVelocityMps));
                    maxLocal = std::max(maxLocal, std::abs(local.yawRateRadS - snapshot.yawRateRadS));
                }
                minSpeed = std::min(minSpeed, snapshot.motion.speedMps);
                maxSpeed = std::max(maxSpeed, snapshot.motion.speedMps);
                previous = {snapshot.lateralVelocityMps, snapshot.yawRateRadS};
                previousTime = snapshot.motion.timeS;
                lastSubsteps = snapshot.internalSubsteps;
            }
            const auto end = experiment.snapshot();
            const long double vyError = std::abs(end.lateralVelocityMps - exact.lateralVelocityMps);
            const long double yawError = std::abs(end.yawRateRadS - exact.yawRateRadS);
            recordExtended(name, end.motion.status == vehicle::RunStatus::Failed ? "failed" : "completed",
                           "vy=" + p1out::sci(end.lateralVelocityMps) + " r=" + p1out::sci(end.yawRateRadS) +
                               " exact_vy=" + p1out::sci(exact.lateralVelocityMps) + " exact_r=" + p1out::sci(exact.yawRateRadS) +
                               " abs_vy=" + p1out::sci(vyError) + " abs_r=" + p1out::sci(yawError) +
                               " speed_range=" + p1out::sci(minSpeed) + ".." + p1out::sci(maxSpeed) +
                               " local_advance_abs=" + p1out::sci(maxLocal) + " longitudinal_substeps=" + std::to_string(lastSubsteps) +
                               " lateral_evals_if_active=" + std::to_string(4 * count));
            if (name.find("h10ms_steer") != std::string::npos) {
                extendedCoarseVyError = vyError;
            }
            if (name.find("h1ms_steer") != std::string::npos) {
                extendedFineVyError = vyError;
            }
            expect(maxLocal < 1e-12, name + "_matches_one_advance_per_public_step", "max_local_abs=" + p1out::sci(maxLocal));
            expect(minSpeed >= vehicle::lateral::minimumSpeedMps, name + "_speed_stayed_at_or_above_floor",
                   "min_speed=" + p1out::sci(minSpeed));
        } catch (const std::exception& error) {
            recordExtended(name, "threw", error.what());
            expect(false, name + "_matches_one_advance_per_public_step", error.what());
        }
    };
    runCoast("extended_reachable_h10ms_steer1e-4_5steps", 0.01, 5, 1e-4);
    runCoast("extended_reachable_h1ms_steer1e-4_50steps", 0.001, 50, 1e-4);
    runCoast("extended_zero_input_h10ms_stays_zero", 0.01, 1, 0);

    try {
        auto config = dynamicFixture();
        vehicle::ExtendedExperiment experiment(config);
        const auto initialState = experiment.snapshot();
        expect(initialState.lateralVelocityMps == 0.001 && initialState.yawRateRadS == 0, "dynamic_t0_accepts_nonzero_lateral",
               "vy=" + p1out::sci(initialState.lateralVelocityMps));
        experiment.start();
        experiment.step();
        const auto next = experiment.snapshot();
        const auto& chassis = config.chassis;
        vehicle::lateral::Parameters parameters = chassis.lateralAssumed.parameters();
        parameters.massKg = chassis.base.massKg;
        const auto direct = vehicle::lateral::advance(parameters, {0.001, 0}, next.motion.speedMps, chassis.steerAngleRad,
                                                      chassis.base.stepS, {0, 0});
        const double mismatch = std::max(std::abs(direct.lateralVelocityMps - next.lateralVelocityMps),
                                          std::abs(direct.yawRateRadS - next.yawRateRadS));
        recordExtended("dynamic_initial_lateral_one_step", "completed",
                       "t0_vy=" + p1out::sci(initialState.lateralVelocityMps) + " end_speed=" + p1out::sci(next.motion.speedMps) +
                           " vy=" + p1out::sci(next.lateralVelocityMps) + " advance_vy=" + p1out::sci(direct.lateralVelocityMps) +
                           " abs=" + p1out::sci(mismatch));
        expect(mismatch < 1e-12, "dynamic_step_matches_advance", "abs=" + p1out::sci(mismatch));
    } catch (const std::exception& error) {
        recordExtended("dynamic_initial_lateral_one_step", "threw", error.what());
        expect(false, "dynamic_step_matches_advance", error.what());
    }

    std::ostringstream piecewise;
    piecewise << "method,piece,substeps_per_piece,vy_mps,r_rad_s,abs_err_vy_mps,abs_err_r_rad_s,derivative_evaluations\n";
    const auto chain = p1in::piecewiseExactChain();
    auto runChain = [&](const std::string& method, int substeps) {
        double lateral = 0.001;
        double yaw = 0;
        int evaluations = 0;
        int index = 0;
        for (const auto& point : chain) {
            ++index;
            p1in::Interval piece = point.piece;
            piece.lateralVelocity0Mps = lateral;
            piece.yawRate0RadS = yaw;
            const Integrated numerical = integrate(piece, lateral, yaw, substeps);
            evaluations += numerical.evaluations;
            lateral = numerical.lateralVelocityMps;
            yaw = numerical.yawRateRadS;
            piecewise << method << ',' << index << ',' << substeps << ',' << p1out::sci(lateral) << ',' << p1out::sci(yaw) << ','
                      << p1out::sci(std::abs(lateral - point.lateralVelocityMps)) << ','
                      << p1out::sci(std::abs(yaw - point.yawRateRadS)) << ',' << evaluations << '\n';
        }
    };
    runChain("fixed_rk4", 1);
    runChain("substep_rk4", 10);
    int index = 0;
    for (const auto& point : chain) {
        ++index;
        piecewise << "piecewise_exact," << index << ",0," << p1out::sci(point.lateralVelocityMps) << ','
                  << p1out::sci(point.yawRateRadS) << ",0,0,0\n";
    }

    {
        std::ofstream analytic(directory / "analytic_reference.csv");
        p1out::writeAnalyticCsv(analytic);
        std::ofstream comparison(directory / "comparison.csv");
        writeComparison(comparison, rows);
        writeText(directory / "entry_freeze.csv", entry.str());
        writeText(directory / "reachability.csv", reach.str());
        writeText(directory / "extended_dynamic.csv", extended.str());
        writeText(directory / "piecewise.csv", piecewise.str());
    }

    const long double boundary = p1ref::rk4NegativeRealBoundary();
    const p1ref::Affine floor = p1ref::affineSystem(p1in::promote(p1in::baselinePlant()), 0.5L, 0, 0, 0);
    const p1ref::EigenPair floorEigen = p1ref::eigenvalues(floor);
    const long double stiff = std::max(std::abs(floorEigen.first), std::abs(floorEigen.second));
    const long double hMax = -boundary / stiff;

    std::string amplification = "INCONCLUSIVE";
    if (single) {
        amplification = (single->exactNormRatio < 1.0L && single->rk4NormRatio > 1.0L) ? "REPRODUCED" : "NOT_REPRODUCED";
    }
    std::string oversteerFinding = "INCONCLUSIVE";
    if (horizon && below) {
        oversteerFinding = (!horizon->continuousStable && horizon->exactNormRatio > 2.0L && horizon->rk4NormRatio > 2.0L &&
                            below->continuousStable && below->exactNormRatio < 1.0L)
                               ? "REPRODUCED"
                               : "NOT_REPRODUCED";
    }
    std::string extendedFinding = "INCONCLUSIVE";
    if (extendedCoarseVyError > 1e-4L && extendedFineVyError >= 0 && extendedFineVyError < 1e-12L) {
        extendedFinding = "REPRODUCED";
    } else if (extendedCoarseVyError >= 0 && extendedFineVyError >= 0) {
        extendedFinding = "NOT_REPRODUCED";
    }

    int failed = 0;
    std::ostringstream checkText;
    checkText << "name,pass,detail\n";
    for (const auto& check : checks) {
        checkText << check.name << ',' << (check.pass ? "PASS" : "FAIL") << ",\"" << check.detail << "\"\n";
        if (!check.pass) {
            ++failed;
        }
    }
    writeText(directory / "execution_checks.csv", checkText.str());

    std::ostringstream summary;
    summary << "# PHYS-CORE-1218-P1 低速横向 RK4 对照\n\n";
    summary << "参数来源：`assumed`。科学状态：`unvalidated`。这不是 RD72 研究，不使用 RD72 研究哈希作为本单身份。\n\n";
    summary << "生产求解器未修改。数值对照调用未改动的 `lateral::advance`。解析参考是分段常输入线性系统的矩阵指数，不调用被测实现。\n\n";
    summary << "## 执行状态与物理判断\n\n";
    summary << "- execution_status: " << (failed == 0 ? "PASS" : "FAIL") << "\n";
    summary << "- failed_execution_checks: " << failed << "\n";
    summary << "- scientific_validation: unvalidated\n";
    summary << "- low_speed_single_step_amplifies_while_analytic_decays: " << amplification << "\n";
    summary << "- real_oversteer_distinct_from_numerical_amplification: " << oversteerFinding << "\n";
    summary << "- extended_public_step_departs_from_exact_solution: " << extendedFinding << "\n";
    summary << "- long_double_bytes: " << sizeof(long double) << "\n";
    summary << "- compiler: " << __VERSION__ << "\n\n";
    summary << "基准为中性转向（a=b，Cf=Cr，K=0），连续系统渐近稳定。过度转向失稳使用另一组 assumed 参数，只在临界车速以上出现正实部特征值。\n\n";
    summary << "RK4 负实轴绝对稳定边界 z = " << p1out::sci(boundary) << "。基准在 vx=0.5 m/s 的谱半径对应最大 |λ| = "
            << p1out::sci(stiff) << " 1/s，单步保持 |R|<=1 需要 h <= " << p1out::sci(hMax)
            << " s。扩展层允许的公共步长上界是 0.01 s，大于该边界。\n\n";
    summary << "衰减模态所需的最少等分子步 `n_min_decaying` 只约束 Re(λ)<=0 的模态。Re(λ)>0 的模态是物理失稳，不要求 |R|<=1。输出没有钳位：对称单步与标量 RK4 多项式一致。\n\n";
    if (single) {
        summary << "10 ms 单步：解析 vy 比 " << p1out::sci(single->exactNormRatio) << "，RK4 vy 比 "
                << p1out::sci(single->rk4NormRatio) << "，子步谱半径 " << p1out::sci(single->radiusSubstep) << "。判断："
                << single->judgment << "。两等分子步已使该初态衰减，但绝对误差仍大于解析增量；10 与 100 子步才接近解析解。\n\n";
    }
    if (unexcited) {
        summary << "vx=0.6 m/s、h=10 ms 时，这个 r=0 初态的 vy 仍衰减，但横摆特征值的 |R| 使谱半径为 "
                << p1out::sci(unexcited->radiusSubstep) << "。判断：" << unexcited->judgment
                << "。该步对任意初态并不处于 RK4 绝对稳定域。\n\n";
    }
    if (horizon && above) {
        summary << "临界车速以上，1 ms 单步的状态范数比可以仍小于 1，因为稳定模态的衰减暂时盖过不稳定模态；谱半径为 "
                << p1out::sci(above->radiusSubstep) << "。同一初态积分 1 s 后范数比约为 " << p1out::sci(horizon->exactNormRatio)
                << "，RK4 与解析解一致。这是真实过度转向失稳，不是低速数值放大。低速过多转向对照（Cf、Cr 较小）在 vx=0.5 m/s、h=10 ms 仍落在稳定域内，说明放大由 1/vx 刚度决定，不由 K 的符号决定。\n\n";
    }
    summary << "扩展入口在 vx=0.5 m/s、公共步长 10 ms、小转角下，5 步后偏离解析链；同一轨迹用 1 ms 公共步长则与解析链一致到舍入误差。每段横向积分就是一次 `advance`，纵向微步不会缩小横向步长。10 ms 偏离记为 " << extendedFinding << "。\n\n";
    const std::size_t baselineCount = p1in::baselineSubsteps().size();
    const std::size_t sweepCount = sweep.size();
    summary << "## 基准 10 ms 子步\n\n" << markdownTable(rows, 0, baselineCount);
    summary << "\n## 速度与步长扫描\n\n";
    summary << markdownTable(rows, baselineCount, baselineCount + sweepCount);
    summary << "\n## 非对称、过度转向与仿射小步\n\n";
    summary << markdownTable(rows, baselineCount + sweepCount, rows.size());
    summary << "\n过度转向临界车速（独立公式，assumed 参数）v_cr = " << p1out::sci(critical) << " m/s。\n\n";
    summary << "## 分段常输入链\n\n";
    summary << "第一段 vx=0.5 m/s、转角 0、10 ms；第二段 vx=5 m/s、转角 0.01 rad、10 ms。固定步每段 1 次 RK4（4 次导数求值），子步每段 10 次 RK4（40 次），解析链求值次数为 0。详见 `piecewise.csv`。\n\n";
    summary << "## 入口拒绝、扩展层冻结与可达性\n\n";
    summary << "`lateral::advance` 在 vx<0.5 m/s 抛出 `std::invalid_argument`。扩展层在同一速度不调用 advance：发布的 vy、r、ay 保持 0，转向和侧风不产生横向响应。二者不是同一机制。\n\n";
    summary << "扩展公共步把纵向区间末端速度当作整段常值，横向层每段只做一次步长为公共步长的 RK4，不继承纵向微步。`extended_dynamic.csv` 记录可到达的小转角轨迹以及它和分段常输入解析解的误差。\n\n";
    summary << "DynamicInitial 可以在 t=0 放入非零横向状态；本探针用合成夹具在其速度域 [6, 12] m/s 执行了一步。vx=0.5 m/s 的同一初态没有用动态燃油入口执行，记为 NOT_RUN。\n\n";
    summary << "## 未执行\n\n";
    summary << "- NOT_RUN: DynamicInitial 在 vx=0.5 m/s 的基准初态。原因：现成合成夹具的紧凑速度域是 [6, 12] m/s。\n";
    summary << "- NOT_RUN: RD72。本单明确不重跑。\n";
    summary << "- NOT_RUN: 对生产求解器应用子步修改。建议只写在 README，未改产品代码。\n\n";
    summary << "原始回归与这个边界反例分开保存。CTest 原始结果见同目录 `ctest_original.txt`。\n";
    writeText(directory / "summary.md", summary.str());

    std::ostringstream execution;
    execution << "execution_status=" << (failed == 0 ? "PASS" : "FAIL") << "\n";
    execution << "failed_execution_checks=" << failed << "\n";
    execution << "scientific_validation=unvalidated\n";
    execution << "parameter_source=assumed\n";
    execution << "low_speed_single_step_amplifies_while_analytic_decays=" << amplification << "\n";
    execution << "real_oversteer_distinct_from_numerical_amplification=" << oversteerFinding << "\n";
    execution << "extended_public_step_departs_from_exact_solution=" << extendedFinding << "\n";
    execution << "rd72_study=not_applicable\n";
    execution << "product_solver_modified=no\n";
    writeText(directory / "execution.txt", execution.str());

    std::cout << "execution_status=" << (failed == 0 ? "PASS" : "FAIL")
              << " low_speed_single_step=" << amplification
              << " real_oversteer=" << oversteerFinding
              << " extended_public_step=" << extendedFinding
              << " failed_checks=" << failed << '\n';
    for (const auto& check : checks) {
        if (!check.pass) {
            std::cout << "FAIL " << check.name << " " << check.detail << '\n';
        }
    }
    return failed == 0 ? std::string("PASS") : std::string("FAIL");
}

} // namespace

int main(int argc, char** argv) {
    try {
        if (argc != 2) {
            std::cerr << "usage: p1_lateral_probe <output-directory>\n";
            return 2;
        }
        const std::string status = runProbe(argv[1]);
        return status == "PASS" ? 0 : 1;
    } catch (const std::exception& error) {
        std::cerr << "probe failed: " << error.what() << '\n';
        return 1;
    }
}
