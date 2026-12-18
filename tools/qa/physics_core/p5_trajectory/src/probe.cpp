// Offline probe for PHYS-CORE-1218-P5.
// Calls the unmodified ExtendedExperiment. Quadrature references are rebuilt
// here and do not call the solver as ground truth.
// Inputs are assumed. scientific_validation remains unvalidated. Not an RD72 run.

#include "vehicle/extended.hpp"
#include "vehicle/lateral.hpp"
#include "vehicle/road.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

using vehicle::ExtendedConfig;
using vehicle::ExtendedExperiment;
using vehicle::ExtendedSnapshot;
using vehicle::Powertrain;
using vehicle::RunStatus;

constexpr double kGravity = 9.80665;
constexpr double kSpeedFloor = 0.5;
constexpr double kPrimarySpeed = 10.0;
constexpr double kPrimaryDuration = 2.0;

static_assert(vehicle::standardGravity == kGravity);
static_assert(vehicle::lateral::minimumSpeedMps == kSpeedFloor);

struct Sample {
    double t = 0;
    double position = 0;
    double motionWorldX = 0;
    double worldX = 0;
    double worldZ = 0;
    double lateral = 0;
    double heading = 0;
    double speed = 0;
    double accel = 0;
    double yaw = 0;
    double vy = 0;
    double energy = 0;
    double potential = 0;
    std::size_t substeps = 0;
};

struct Run {
    std::string name;
    std::string role;
    ExtendedConfig config;
    std::vector<Sample> samples;
    std::string error;
};

struct StraightQuad {
    long double rectangle = 0;
    long double trapezoid = 0;
    double replayWorldX = 0;
    double replayLateral = 0;
    double replayHeading = 0;
    double maxCodeResidualM = 0;
    double maxStepGapM = 0;
    int steps = 0;
    int aboveFloor = 0;
    int belowFloor = 0;
};

struct Pose {
    long double psi = 0;
    long double x = 0;
    long double y = 0;
};

std::string text(double value) {
    std::ostringstream out;
    out.setf(std::ios::fmtflags(0), std::ios::floatfield);
    out << std::setprecision(17) << value;
    return out.str();
}

std::string textLd(long double value) {
    std::ostringstream out;
    out.setf(std::ios::fmtflags(0), std::ios::floatfield);
    out << std::setprecision(17) << static_cast<double>(value);
    return out.str();
}

Sample capture(const ExtendedSnapshot& s) {
    Sample out;
    out.t = s.motion.timeS;
    out.position = s.motion.positionM;
    out.motionWorldX = s.motion.worldXPositionM;
    out.worldX = s.worldXPositionM;
    out.worldZ = s.motion.worldZPositionM;
    out.lateral = s.lateralPositionM;
    out.heading = s.headingRad;
    out.speed = s.motion.speedMps;
    out.accel = s.motion.accelerationMps2;
    out.yaw = s.yawRateRadS;
    out.vy = s.lateralVelocityMps;
    out.energy = s.mechanicalEnergyResidualJ;
    out.potential = s.motion.potentialEnergyJ;
    out.substeps = s.internalSubsteps;
    return out;
}

Run runNative(const std::string& name, const std::string& role, ExtendedConfig config) {
    Run out;
    out.name = name;
    out.role = role;
    out.config = config;
    try {
        ExtendedExperiment experiment(config);
        experiment.start();
        out.samples.push_back(capture(experiment.snapshot()));
        const auto cap = static_cast<std::size_t>(std::ceil(config.base.durationS / config.base.stepS)) + 5;
        while (experiment.snapshot().motion.status != RunStatus::Completed) {
            if (out.samples.size() > cap)
                throw std::runtime_error("public step cap exceeded before Completed");
            experiment.step();
            out.samples.push_back(capture(experiment.snapshot()));
            if (experiment.snapshot().motion.status == RunStatus::Failed)
                throw std::runtime_error("solver entered Failed");
        }
    } catch (const std::exception& error) {
        out.error = error.what();
    }
    return out;
}

ExtendedConfig factory() {
    return vehicle::assumedExtendedDemo(Powertrain::Electric);
}

ExtendedConfig primaryConfig(double stepS) {
    auto config = factory();
    config.base.initialSpeedMps = kPrimarySpeed;
    config.base.durationS = kPrimaryDuration;
    config.base.stepS = stepS;
    return config;
}

bool sameSample(const Sample& a, const Sample& b) {
    return a.t == b.t && a.position == b.position && a.motionWorldX == b.motionWorldX &&
           a.worldX == b.worldX && a.worldZ == b.worldZ && a.lateral == b.lateral &&
           a.heading == b.heading && a.speed == b.speed && a.yaw == b.yaw && a.vy == b.vy;
}

bool primaryOnlyChanged(const ExtendedConfig& config, double stepS) {
    const auto base = factory();
    const auto& a = config;
    const auto& b = base;
    return a.base.powertrain == Powertrain::Electric && a.base.massKg == b.base.massKg &&
           a.base.wheelRadiusM == b.base.wheelRadiusM && a.base.dragAreaM2 == b.base.dragAreaM2 &&
           a.base.rollingCoefficient == b.base.rollingCoefficient &&
           a.base.frictionCoefficient == b.base.frictionCoefficient &&
           a.base.airDensityKgM3 == b.base.airDensityKgM3 && a.base.throttle == b.base.throttle &&
           a.base.brake == b.base.brake && a.base.windMps == b.base.windMps &&
           a.base.roadGrade == b.base.roadGrade && a.base.roadGrade == 0 && a.base.windMps == 0 &&
           a.steerAngleRad == 0 && a.crossWindMps == 0 && a.payloadKg == b.payloadKg &&
           a.accessoryPowerW == b.accessoryPowerW && a.cgHeightM == b.cgHeightM &&
           a.wheelbaseM == b.wheelbaseM && a.frontDriveTorqueFraction == 0 &&
           !a.mappedAero.has_value() && a.base.initialSpeedMps == kPrimarySpeed &&
           a.base.durationS == kPrimaryDuration && a.base.stepS == stepS;
}

ExtendedConfig resistanceFree(double speed, double duration, double step, double steer) {
    auto config = factory();
    config.base.initialSpeedMps = speed;
    config.base.durationS = duration;
    config.base.stepS = step;
    config.base.throttle = 0;
    config.base.brake = 0;
    config.base.dragAreaM2 = 0;
    config.base.rollingCoefficient = 0;
    config.accessoryPowerW = 0;
    config.steerAngleRad = steer;
    return config;
}

StraightQuad straightQuad(const Run& run) {
    StraightQuad out;
    if (run.samples.size() < 2)
        return out;
    const double grade = run.config.base.roadGrade;
    const double cg = run.config.cgHeightM;
    const double cosine = 1.0 / std::sqrt(1.0 + grade * grade);
    const double sine = grade * cosine;
    double x = run.samples.front().worldX;
    double y = run.samples.front().lateral;
    double psi = run.samples.front().heading;
    out.replayWorldX = x;
    out.replayLateral = y;
    out.replayHeading = psi;
    for (std::size_t i = 1; i < run.samples.size(); ++i) {
        const auto& previous = run.samples[i - 1];
        const auto& sample = run.samples[i];
        const double h = sample.t - previous.t;
        const double ds = sample.position - previous.position;
        const bool above = sample.speed >= kSpeedFloor;
        if (above)
            ++out.aboveFloor;
        else
            ++out.belowFloor;
        ++out.steps;
        out.rectangle += static_cast<long double>(sample.speed) * static_cast<long double>(h);
        out.trapezoid += 0.5L * (static_cast<long double>(previous.speed) + static_cast<long double>(sample.speed)) *
                         static_cast<long double>(h);
        double predictedX = 0;
        double predictedY = 0;
        double predictedPsi = psi;
        if (grade != 0) {
            predictedX = sample.position * cosine - cg * sine;
            predictedY = 0;
            predictedPsi = psi;
        } else if (above) {
            predictedPsi = psi + sample.yaw * h;
            predictedX = x + (sample.speed * std::cos(predictedPsi) - sample.vy * std::sin(predictedPsi)) * h;
            predictedY = y + (sample.speed * std::sin(predictedPsi) + sample.vy * std::cos(predictedPsi)) * h;
        } else {
            predictedX = x + ds * std::cos(psi);
            predictedY = y + ds * std::sin(psi);
        }
        const double residual = std::max(std::abs(sample.worldX - predictedX),
                                         std::max(std::abs(sample.lateral - predictedY), std::abs(sample.heading - predictedPsi)));
        out.maxCodeResidualM = std::max(out.maxCodeResidualM, residual);
        out.maxStepGapM = std::max(out.maxStepGapM, std::abs((sample.worldX - previous.worldX) - ds));
        x = predictedX;
        y = predictedY;
        psi = predictedPsi;
    }
    out.replayWorldX = x;
    out.replayLateral = y;
    out.replayHeading = psi;
    return out;
}

Pose correctionTrapezoid(const Run& run) {
    Pose pose;
    if (run.samples.empty())
        return pose;
    pose.psi = run.samples.front().heading;
    pose.x = run.samples.front().worldX;
    pose.y = run.samples.front().lateral;
    for (std::size_t i = 1; i < run.samples.size(); ++i) {
        const auto& a = run.samples[i - 1];
        const auto& b = run.samples[i];
        const long double h = static_cast<long double>(b.t - a.t);
        const long double psi1 = pose.psi + 0.5L * (static_cast<long double>(a.yaw) + static_cast<long double>(b.yaw)) * h;
        const long double u0 = static_cast<long double>(a.speed) * std::cos(static_cast<double>(pose.psi)) -
                               static_cast<long double>(a.vy) * std::sin(static_cast<double>(pose.psi));
        const long double w0 = static_cast<long double>(a.speed) * std::sin(static_cast<double>(pose.psi)) +
                               static_cast<long double>(a.vy) * std::cos(static_cast<double>(pose.psi));
        const long double u1 = static_cast<long double>(b.speed) * std::cos(static_cast<double>(psi1)) -
                               static_cast<long double>(b.vy) * std::sin(static_cast<double>(psi1));
        const long double w1 = static_cast<long double>(b.speed) * std::sin(static_cast<double>(psi1)) +
                               static_cast<long double>(b.vy) * std::cos(static_cast<double>(psi1));
        pose.x += 0.5L * (u0 + u1) * h;
        pose.y += 0.5L * (w0 + w1) * h;
        pose.psi = psi1;
    }
    return pose;
}

Pose correctionArc(const Run& run) {
    Pose pose;
    if (run.samples.empty())
        return pose;
    pose.psi = run.samples.front().heading;
    pose.x = run.samples.front().worldX;
    pose.y = run.samples.front().lateral;
    for (std::size_t i = 1; i < run.samples.size(); ++i) {
        const auto& a = run.samples[i - 1];
        const auto& b = run.samples[i];
        const long double h = static_cast<long double>(b.t - a.t);
        const long double ds = static_cast<long double>(b.position - a.position);
        const long double dpsi = 0.5L * (static_cast<long double>(a.yaw) + static_cast<long double>(b.yaw)) * h;
        const long double mid = pose.psi + 0.5L * dpsi;
        const long double vy = 0.5L * (static_cast<long double>(a.vy) + static_cast<long double>(b.vy));
        pose.x += ds * std::cos(static_cast<double>(mid)) - vy * std::sin(static_cast<double>(mid)) * h;
        pose.y += ds * std::sin(static_cast<double>(mid)) + vy * std::cos(static_cast<double>(mid)) * h;
        pose.psi += dpsi;
    }
    return pose;
}

double orderOf(double coarse, double fine, double hCoarse, double hFine) {
    if (!(std::abs(coarse) > 0 && std::abs(fine) > 0 && hCoarse > hFine))
        return std::numeric_limits<double>::quiet_NaN();
    return std::log(std::abs(coarse / fine)) / std::log(hCoarse / hFine);
}

struct Bicycle {
    double mass = 0;
    double inertia = 0;
    double a = 0;
    double b = 0;
    double cf = 0;
    double cr = 0;
    double speed = 0;
    double steer = 0;
};

struct State5 {
    double vy = 0;
    double r = 0;
    double psi = 0;
    double x = 0;
    double y = 0;
};

State5 addScaled(const State5& left, const State5& right, double scale) {
    return {left.vy + scale * right.vy, left.r + scale * right.r, left.psi + scale * right.psi,
            left.x + scale * right.x, left.y + scale * right.y};
}

State5 lateralRate(const Bicycle& model, double vy, double r) {
    const double alphaFront = model.steer - (vy + model.a * r) / model.speed;
    const double alphaRear = (model.b * r - vy) / model.speed;
    const double forceFront = model.cf * alphaFront;
    const double forceRear = model.cr * alphaRear;
    State5 rate;
    rate.vy = (forceFront + forceRear) / model.mass - model.speed * r;
    rate.r = (model.a * forceFront - model.b * forceRear) / model.inertia;
    return rate;
}

State5 coupledRate(const Bicycle& model, const State5& state) {
    State5 rate = lateralRate(model, state.vy, state.r);
    rate.psi = state.r;
    rate.x = model.speed * std::cos(state.psi) - state.vy * std::sin(state.psi);
    rate.y = model.speed * std::sin(state.psi) + state.vy * std::cos(state.psi);
    return rate;
}

State5 rk4Coupled(const Bicycle& model, State5 state, double h) {
    const State5 k1 = coupledRate(model, state);
    const State5 k2 = coupledRate(model, addScaled(state, k1, 0.5 * h));
    const State5 k3 = coupledRate(model, addScaled(state, k2, 0.5 * h));
    const State5 k4 = coupledRate(model, addScaled(state, k3, h));
    State5 sum = addScaled(k1, k2, 2.0);
    sum = addScaled(sum, k3, 2.0);
    sum = addScaled(sum, k4, 1.0);
    return addScaled(state, sum, h / 6.0);
}

State5 rk4Lateral(const Bicycle& model, State5 state, double h) {
    const auto rate = [&](double vy, double r) { return lateralRate(model, vy, r); };
    const State5 k1 = rate(state.vy, state.r);
    const State5 k2 = rate(state.vy + 0.5 * h * k1.vy, state.r + 0.5 * h * k1.r);
    const State5 k3 = rate(state.vy + 0.5 * h * k2.vy, state.r + 0.5 * h * k2.r);
    const State5 k4 = rate(state.vy + h * k3.vy, state.r + h * k3.r);
    state.vy += h / 6.0 * (k1.vy + 2 * k2.vy + 2 * k3.vy + k4.vy);
    state.r += h / 6.0 * (k1.r + 2 * k2.r + 2 * k3.r + k4.r);
    return state;
}

State5 endpointPose(const Bicycle& model, State5 state, double h) {
    state = rk4Lateral(model, state, h);
    state.psi += state.r * h;
    state.x += (model.speed * std::cos(state.psi) - state.vy * std::sin(state.psi)) * h;
    state.y += (model.speed * std::sin(state.psi) + state.vy * std::cos(state.psi)) * h;
    return state;
}

State5 trapezoidPose(const Bicycle& model, State5 state, double h) {
    const double vy0 = state.vy;
    const double r0 = state.r;
    const double psi0 = state.psi;
    State5 next = rk4Lateral(model, state, h);
    const double psi1 = psi0 + 0.5 * (r0 + next.r) * h;
    const double u0 = model.speed * std::cos(psi0) - vy0 * std::sin(psi0);
    const double w0 = model.speed * std::sin(psi0) + vy0 * std::cos(psi0);
    const double u1 = model.speed * std::cos(psi1) - next.vy * std::sin(psi1);
    const double w1 = model.speed * std::sin(psi1) + next.vy * std::cos(psi1);
    next.psi = psi1;
    next.x = state.x + 0.5 * (u0 + u1) * h;
    next.y = state.y + 0.5 * (w0 + w1) * h;
    return next;
}

State5 arcPose(const Bicycle& model, State5 state, double h) {
    const double vy0 = state.vy;
    const double r0 = state.r;
    const double psi0 = state.psi;
    State5 next = rk4Lateral(model, state, h);
    const double dpsi = 0.5 * (r0 + next.r) * h;
    const double mid = psi0 + 0.5 * dpsi;
    const double vy = 0.5 * (vy0 + next.vy);
    const double ds = model.speed * h;
    next.psi = psi0 + dpsi;
    next.x = state.x + ds * std::cos(mid) - vy * std::sin(mid) * h;
    next.y = state.y + ds * std::sin(mid) + vy * std::cos(mid) * h;
    return next;
}

template <class Step>
State5 march(const Bicycle& model, double duration, double step, Step stepFn) {
    // Same public grid as ExtendedExperiment::stepPolicy: endpoint n*h, not a running sum.
    State5 state;
    double begin = 0;
    for (std::size_t n = 0; begin < duration && n < 10000000; ++n) {
        const double end = std::min(duration, static_cast<double>(n + 1) * step);
        if (!(end > begin))
            break;
        state = stepFn(model, state, end - begin);
        begin = end;
    }
    return state;
}

Bicycle bicycleFrom(const ExtendedConfig& config) {
    Bicycle model;
    model.mass = config.base.massKg + config.payloadKg;
    model.inertia = config.lateralAssumed.yawInertiaKgM2;
    model.a = config.lateralAssumed.frontAxleToCgM;
    model.b = config.lateralAssumed.rearAxleToCgM;
    model.cf = config.lateralAssumed.frontCorneringStiffnessNPerRad;
    model.cr = config.lateralAssumed.rearCorneringStiffnessNPerRad;
    model.speed = config.base.initialSpeedMps;
    model.steer = config.steerAngleRad;
    return model;
}

double componentRectangleExcess() {
    const double force = 1000.0 / std::sqrt(82.0);
    const double acceleration = force / 400.0;
    return acceleration * 10.0 * 0.02 / 2.0;
}

void writeRow(std::ostream& out, const std::vector<std::string>& cells) {
    for (std::size_t i = 0; i < cells.size(); ++i) {
        if (i)
            out << '\t';
        out << cells[i];
    }
    out << '\n';
}

const Sample& lastOf(const Run& run) {
    if (run.samples.empty())
        throw std::logic_error(run.name + " has no sample");
    return run.samples.back();
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: p5_trajectory_probe <output-directory>\n";
        return 64;
    }
    const std::filesystem::path root = argv[1];
    std::filesystem::create_directories(root);
    std::ofstream judgment(root / "judgment.txt");
    std::ofstream summary(root / "summary.tsv");
    std::ofstream orderFile(root / "order.tsv");
    std::ofstream correctionFile(root / "corrections.tsv");
    std::ofstream inputs(root / "inputs_used.tsv");
    std::ofstream steps(root / "primary_10ms_steps.tsv");
    if (!judgment || !summary || !orderFile || !correctionFile || !inputs || !steps) {
        std::cerr << "cannot write " << root << '\n';
        return 65;
    }

    const double analyticExcess = componentRectangleExcess();
    const double illustration24mm = 0.5 * 2.4 * kPrimaryDuration * 0.01;
    judgment << "scientific_validation\tunvalidated\n";
    judgment << "study_identity\tnot_RD72\n";
    judgment << "provenance\tassumed ExtendedConfig factory, Powertrain::Electric\n";
    judgment << "component_rectangle_excess_m\t" << text(analyticExcess) << '\n';
    judgment << "illustration_a2.4_T2_h10ms_m\t" << text(illustration24mm) << '\n';
    judgment << "illustration_note\t0.5*a*T*h with a=2.4 m/s^2 is 24 mm exactly; it is not a vehicle result\n";

    int executionFailures = 0;
    std::vector<Run> primary;
    const double stepsRequested[] = {0.01, 0.005, 0.0025, 0.001};
    for (double step : stepsRequested) {
        auto config = primaryConfig(step);
        if (!primaryOnlyChanged(config, step)) {
            judgment << "execution\tFAIL\tprimary config changed more than speed, duration, and step\n";
            return 2;
        }
        primary.push_back(runNative("primary_h_" + text(step), "primary", config));
    }
    if (!primary.empty() && primary.front().samples.size() > 1) {
        const auto& origin = primary.front().samples.front();
        for (const auto& run : primary) {
            if (run.samples.empty() || !sameSample(origin, run.samples.front())) {
                judgment << "execution\tFAIL\tprimary initial coordinates differ across step sizes\n";
                return 2;
            }
        }
        judgment << "initial_flat_position_m\t" << text(origin.position) << '\n';
        judgment << "initial_flat_world_x_m\t" << text(origin.worldX) << '\n';
        judgment << "initial_flat_motion_world_x_m\t" << text(origin.motionWorldX) << '\n';
        judgment << "initial_flat_lateral_m\t" << text(origin.lateral) << '\n';
        judgment << "initial_flat_heading_rad\t" << text(origin.heading) << '\n';
        judgment << "initial_flat_speed_mps\t" << text(origin.speed) << '\n';
        judgment << "initial_flat_world_z_m\t" << text(origin.worldZ) << '\n';
        judgment << "flat_grade\t" << text(primary.front().config.base.roadGrade) << '\n';
        judgment << "flat_wind_mps\t" << text(primary.front().config.base.windMps) << '\n';
        judgment << "flat_steer_rad\t" << text(primary.front().config.steerAngleRad) << '\n';
        judgment << "flat_crosswind_mps\t" << text(primary.front().config.crossWindMps) << '\n';
    }

    auto coast = factory();
    coast.base.initialSpeedMps = kPrimarySpeed;
    coast.base.durationS = kPrimaryDuration;
    coast.base.stepS = 0.01;
    coast.base.throttle = 0;
    auto brake = coast;
    brake.base.brake = 0.2;
    auto hold = resistanceFree(kPrimarySpeed, kPrimaryDuration, 0.01, 0);
    auto above = factory();
    above.base.initialSpeedMps = 0.55;
    above.base.durationS = 0.12;
    above.base.stepS = 0.01;
    auto below = factory();
    below.base.initialSpeedMps = 0.30;
    below.base.durationS = 0.02;
    below.base.stepS = 0.01;
    auto crossing = factory();
    crossing.base.initialSpeedMps = 0.80;
    crossing.base.durationS = 0.40;
    crossing.base.stepS = 0.01;
    crossing.base.throttle = 0;
    crossing.base.brake = 0.5;
    auto turnLeft = resistanceFree(kPrimarySpeed, kPrimaryDuration, 0.01, 0.04);
    auto turnRight = resistanceFree(kPrimarySpeed, kPrimaryDuration, 0.01, -0.04);
    auto turnLeftFine = resistanceFree(kPrimarySpeed, kPrimaryDuration, 0.005, 0.04);
    auto turnLeftFiner = resistanceFree(kPrimarySpeed, kPrimaryDuration, 0.0025, 0.04);
    auto turnAccel = factory();
    turnAccel.base.initialSpeedMps = kPrimarySpeed;
    turnAccel.base.durationS = kPrimaryDuration;
    turnAccel.base.stepS = 0.01;
    turnAccel.steerAngleRad = 0.04;
    auto gradeCoarse = primaryConfig(0.01);
    gradeCoarse.base.roadGrade = 0.10;
    auto gradeFine = primaryConfig(0.001);
    gradeFine.base.roadGrade = 0.10;
    auto belowSteer = factory();
    belowSteer.base.initialSpeedMps = 0.30;
    belowSteer.base.durationS = 0.02;
    belowSteer.base.stepS = 0.01;
    belowSteer.steerAngleRad = 0.04;

    std::vector<Run> extra;
    extra.push_back(runNative("coast_throttle0", "deceleration", coast));
    extra.push_back(runNative("brake_0.2", "deceleration", brake));
    extra.push_back(runNative("constant_speed", "constant_speed", hold));
    extra.push_back(runNative("above_0.5", "speed_floor", above));
    extra.push_back(runNative("below_0.5", "speed_floor", below));
    extra.push_back(runNative("cross_0.5", "speed_floor", crossing));
    extra.push_back(runNative("turn_left", "turn", turnLeft));
    extra.push_back(runNative("turn_right", "turn", turnRight));
    extra.push_back(runNative("turn_left_h5ms", "turn", turnLeftFine));
    extra.push_back(runNative("turn_left_h2.5ms", "turn", turnLeftFiner));
    extra.push_back(runNative("turn_accel_left", "turn", turnAccel));
    extra.push_back(runNative("grade_0.10_h10ms", "grade", gradeCoarse));
    extra.push_back(runNative("grade_0.10_h1ms", "grade", gradeFine));
    extra.push_back(runNative("below_0.5_steer", "speed_floor", belowSteer));

    writeRow(summary, {"name", "role", "status", "h_s", "duration_s", "v0_mps", "vT_mps", "position_m",
                       "world_x_m", "motion_world_x_m", "lateral_m", "heading_rad", "world_z_m",
                       "energy_residual_J", "potential_J", "gap_world_minus_arc_m", "rectangle_m",
                       "trapezoid_m", "code_replay_residual_m", "max_step_gap_m", "public_steps",
                       "internal_substeps", "steps_above_floor", "steps_below_floor", "grade", "steer_rad",
                       "throttle", "brake", "wind_mps"});
    writeRow(inputs, {"name", "role", "mass_kg", "v0_mps", "duration_s", "h_s", "throttle", "brake", "drag_m2",
                      "rolling", "wind_mps", "grade", "steer_rad", "crosswind_mps", "accessory_W", "cg_m",
                      "wheel_m", "payload_kg"});

    auto emit = [&](const Run& run) {
        const auto quad = straightQuad(run);
        const bool ok = run.error.empty() && !run.samples.empty();
        if (!ok)
            ++executionFailures;
        const Sample end = ok ? lastOf(run) : Sample{};
        const Sample begin = ok ? run.samples.front() : Sample{};
        writeRow(inputs, {run.name, run.role, text(run.config.base.massKg), text(run.config.base.initialSpeedMps),
                          text(run.config.base.durationS), text(run.config.base.stepS), text(run.config.base.throttle),
                          text(run.config.base.brake), text(run.config.base.dragAreaM2), text(run.config.base.rollingCoefficient),
                          text(run.config.base.windMps), text(run.config.base.roadGrade), text(run.config.steerAngleRad),
                          text(run.config.crossWindMps), text(run.config.accessoryPowerW), text(run.config.cgHeightM),
                          text(run.config.base.wheelRadiusM), text(run.config.payloadKg)});
        writeRow(summary,
                 {run.name, run.role, ok ? "ok" : run.error, text(run.config.base.stepS), text(end.t), text(begin.speed),
                  text(end.speed), text(end.position), text(end.worldX), text(end.motionWorldX), text(end.lateral),
                  text(end.heading), text(end.worldZ), text(end.energy), text(end.potential),
                  text(end.worldX - end.position), textLd(quad.rectangle), textLd(quad.trapezoid),
                  text(quad.maxCodeResidualM), text(quad.maxStepGapM), std::to_string(quad.steps),
                  std::to_string(end.substeps), std::to_string(quad.aboveFloor), std::to_string(quad.belowFloor),
                  text(run.config.base.roadGrade), text(run.config.steerAngleRad), text(run.config.base.throttle),
                  text(run.config.base.brake), text(run.config.base.windMps)});
        judgment << "trial\t" << run.name << '\t' << (ok ? "ok" : "FAIL") << '\t' << run.error << '\n';
        judgment << "trial_gap_m\t" << run.name << '\t' << text(end.worldX - end.position) << '\n';
        judgment << "trial_energy_J\t" << run.name << '\t' << text(end.energy) << '\n';
        judgment << "trial_code_residual_m\t" << run.name << '\t' << text(quad.maxCodeResidualM) << '\n';
        return quad;
    };

    std::vector<StraightQuad> primaryQuad;
    for (const auto& run : primary)
        primaryQuad.push_back(emit(run));
    for (const auto& run : extra)
        emit(run);

    writeRow(steps, {"t_s", "position_m", "world_x_m", "motion_world_x_m", "lateral_m", "heading_rad", "speed_mps",
                     "energy_residual_J", "step_gap_m"});
    if (!primary.empty() && primary.front().error.empty()) {
        const auto& samples = primary.front().samples;
        for (std::size_t i = 0; i < samples.size(); ++i) {
            const double gap = i == 0 ? 0 : (samples[i].worldX - samples[i - 1].worldX) - (samples[i].position - samples[i - 1].position);
            writeRow(steps, {text(samples[i].t), text(samples[i].position), text(samples[i].worldX),
                             text(samples[i].motionWorldX), text(samples[i].lateral), text(samples[i].heading),
                             text(samples[i].speed), text(samples[i].energy), text(gap)});
        }
    }

    writeRow(orderFile, {"pair", "h_coarse_s", "h_fine_s", "gap_coarse_m", "gap_fine_m", "rect_minus_trap_coarse_m",
                         "rect_minus_trap_fine_m", "arc_minus_trap_coarse_m", "arc_minus_trap_fine_m", "order_gap",
                         "order_rect_minus_trap", "order_arc_minus_trap"});
    if (primary.size() == 4 && executionFailures == 0) {
        for (int i = 0; i < 3; ++i) {
            const auto& coarse = lastOf(primary[static_cast<std::size_t>(i)]);
            const auto& fine = lastOf(primary[static_cast<std::size_t>(i + 1)]);
            const double h1 = primary[static_cast<std::size_t>(i)].config.base.stepS;
            const double h2 = primary[static_cast<std::size_t>(i + 1)].config.base.stepS;
            const double gap1 = coarse.worldX - coarse.position;
            const double gap2 = fine.worldX - fine.position;
            const double rt1 = static_cast<double>(primaryQuad[static_cast<std::size_t>(i)].rectangle - primaryQuad[static_cast<std::size_t>(i)].trapezoid);
            const double rt2 = static_cast<double>(primaryQuad[static_cast<std::size_t>(i + 1)].rectangle - primaryQuad[static_cast<std::size_t>(i + 1)].trapezoid);
            const double at1 = coarse.position - static_cast<double>(primaryQuad[static_cast<std::size_t>(i)].trapezoid);
            const double at2 = fine.position - static_cast<double>(primaryQuad[static_cast<std::size_t>(i + 1)].trapezoid);
            writeRow(orderFile, {primary[static_cast<std::size_t>(i)].name + "_over_" + primary[static_cast<std::size_t>(i + 1)].name,
                                 text(h1), text(h2), text(gap1), text(gap2), text(rt1), text(rt2), text(at1), text(at2),
                                 text(orderOf(gap1, gap2, h1, h2)), text(orderOf(rt1, rt2, h1, h2)), text(orderOf(at1, at2, h1, h2))});
        }
        const auto& p10 = lastOf(primary[0]);
        const double gap10 = p10.worldX - p10.position;
        const double speedChange = p10.speed - primary[0].samples.front().speed;
        const double closed = 0.5 * speedChange * primary[0].config.base.stepS;
        judgment << "primary_10ms_gap_m\t" << text(gap10) << '\n';
        judgment << "primary_10ms_gap_mm\t" << text(gap10 * 1000.0) << '\n';
        judgment << "primary_10ms_speed_change_mps\t" << text(speedChange) << '\n';
        judgment << "primary_10ms_half_h_dv_m\t" << text(closed) << '\n';
        judgment << "primary_10ms_rectangle_minus_trapezoid_m\t"
                 << textLd(primaryQuad[0].rectangle - primaryQuad[0].trapezoid) << '\n';
        judgment << "primary_10ms_arc_minus_trapezoid_m\t"
                 << text(p10.position - static_cast<double>(primaryQuad[0].trapezoid)) << '\n';
        judgment << "primary_10ms_world_minus_rectangle_m\t"
                 << text(p10.worldX - static_cast<double>(primaryQuad[0].rectangle)) << '\n';
        judgment << "primary_10ms_motion_world_minus_world_m\t" << text(p10.motionWorldX - p10.worldX) << '\n';
        judgment << "primary_10ms_energy_residual_J\t" << text(p10.energy) << '\n';
        judgment << "increments_identical\t" << (std::abs(gap10) > 1e-4 ? "NOT_IDENTICAL" : "IDENTICAL_AT_0.1mm") << '\n';
        const bool about = std::abs(std::abs(gap10) - 0.024) / 0.024 < 0.25;
        judgment << "clue_24mm\t" << (about ? "MEASURED_NEAR_24mm" : "MEASURED_NOT_NEAR_24mm") << '\n';
        judgment << "clue_24mm_note\tclassification band is 25 percent around 24 mm so a null gap cannot pass; full digits are above and are not rounded into that band\n";
    }

    writeRow(correctionFile, {"name", "native_world_x_m", "native_lateral_m", "native_heading_rad", "native_arc_m",
                              "c1_trapezoid_x_m", "c1_y_m", "c1_heading_rad", "c1_minus_arc_x_m", "c2_arc_proj_x_m",
                              "c2_y_m", "c2_heading_rad", "c2_minus_native_world_x_m", "c1_minus_native_world_x_m"});
    auto emitCorrection = [&](const Run& run) {
        if (!run.error.empty() || run.samples.empty())
            return;
        const auto end = lastOf(run);
        const Pose c1 = correctionTrapezoid(run);
        const Pose c2 = correctionArc(run);
        writeRow(correctionFile,
                 {run.name, text(end.worldX), text(end.lateral), text(end.heading), text(end.position), textLd(c1.x),
                  textLd(c1.y), textLd(c1.psi), textLd(c1.x - static_cast<long double>(end.position)), textLd(c2.x),
                  textLd(c2.y), textLd(c2.psi), textLd(c2.x - static_cast<long double>(end.worldX)),
                  textLd(c1.x - static_cast<long double>(end.worldX))});
    };
    for (const auto& run : primary)
        emitCorrection(run);
    for (const auto& run : extra)
        emitCorrection(run);

    auto findRun = [&](const std::string& name) -> const Run* {
        for (const auto& run : extra)
            if (run.name == name)
                return &run;
        for (const auto& run : primary)
            if (run.name == name)
                return &run;
        return nullptr;
    };
    if (const Run* left = findRun("turn_left")) {
        if (const Run* right = findRun("turn_right")) {
            if (left->error.empty() && right->error.empty()) {
                const auto& a = lastOf(*left);
                const auto& b = lastOf(*right);
                judgment << "mirror_heading_sum_rad\t" << text(a.heading + b.heading) << '\n';
                judgment << "mirror_lateral_sum_m\t" << text(a.lateral + b.lateral) << '\n';
                judgment << "mirror_world_x_diff_m\t" << text(a.worldX - b.worldX) << '\n';
                judgment << "mirror_arc_diff_m\t" << text(a.position - b.position) << '\n';
                judgment << "mirror_yaw_sum\t" << text(a.yaw + b.yaw) << '\n';
                judgment << "mirror_vy_sum\t" << text(a.vy + b.vy) << '\n';
            }
        }
    }

    if (const Run* grade = findRun("grade_0.10_h10ms")) {
        if (grade->error.empty()) {
            const auto& end = lastOf(*grade);
            const auto& begin = grade->samples.front();
            const double g = grade->config.base.roadGrade;
            const double cosine = 1.0 / std::sqrt(1.0 + g * g);
            const double sine = g * cosine;
            const double cg = grade->config.cgHeightM;
            const double xGeom = end.position * cosine - cg * sine;
            const double zGeom = end.position * sine + cg * cosine;
            const double mass = grade->config.base.massKg + grade->config.payloadKg;
            const double potential = mass * kGravity * end.position * sine;
            const double dx = end.worldX - begin.worldX;
            const double dz = end.worldZ - begin.worldZ;
            judgment << "grade\t" << text(g) << '\n';
            judgment << "grade_arc_m\t" << text(end.position) << '\n';
            judgment << "grade_world_x_m\t" << text(end.worldX) << '\n';
            judgment << "grade_world_z_m\t" << text(end.worldZ) << '\n';
            judgment << "grade_geom_x_minus_world_m\t" << text(xGeom - end.worldX) << '\n';
            judgment << "grade_geom_z_minus_world_m\t" << text(zGeom - end.worldZ) << '\n';
            judgment << "grade_world_x_minus_arc_m\t" << text(end.worldX - end.position) << '\n';
            judgment << "grade_horizontal_minus_arc_m\t" << text(dx - end.position) << '\n';
            judgment << "grade_euclidean_minus_arc_m\t" << text(std::hypot(dx, dz) - (end.position - begin.position)) << '\n';
            judgment << "grade_potential_minus_mgsq_J\t" << text(end.potential - potential) << '\n';
            judgment << "grade_energy_residual_J\t" << text(end.energy) << '\n';
            judgment << "grade_initial_world_x_m\t" << text(begin.worldX) << '\n';
            judgment << "grade_heading_rad\t" << text(end.heading) << '\n';
            judgment << "grade_lateral_m\t" << text(end.lateral) << '\n';
        }
    }

    if (const Run* left = findRun("turn_left")) {
        if (left->error.empty()) {
            const Bicycle model = bicycleFrom(left->config);
            const State5 fine = march(model, kPrimaryDuration, 1e-4, rk4Coupled);
            const State5 endpoint = march(model, kPrimaryDuration, 0.01, endpointPose);
            const State5 trap = march(model, kPrimaryDuration, 0.01, trapezoidPose);
            const State5 arc = march(model, kPrimaryDuration, 0.01, arcPose);
            const auto& native = lastOf(*left);
            judgment << "turn_fine_x_m\t" << text(fine.x) << '\n';
            judgment << "turn_fine_y_m\t" << text(fine.y) << '\n';
            judgment << "turn_fine_heading_rad\t" << text(fine.psi) << '\n';
            judgment << "turn_native_minus_fine_x_m\t" << text(native.worldX - fine.x) << '\n';
            judgment << "turn_native_minus_fine_y_m\t" << text(native.lateral - fine.y) << '\n';
            judgment << "turn_native_minus_fine_heading_rad\t" << text(native.heading - fine.psi) << '\n';
            judgment << "turn_endpoint_map_minus_fine_x_m\t" << text(endpoint.x - fine.x) << '\n';
            judgment << "turn_endpoint_map_minus_native_x_m\t" << text(endpoint.x - native.worldX) << '\n';
            judgment << "turn_c1_macro_minus_fine_x_m\t" << text(trap.x - fine.x) << '\n';
            judgment << "turn_c1_macro_minus_fine_y_m\t" << text(trap.y - fine.y) << '\n';
            judgment << "turn_c2_macro_minus_fine_x_m\t" << text(arc.x - fine.x) << '\n';
            judgment << "turn_c2_macro_minus_fine_y_m\t" << text(arc.y - fine.y) << '\n';
            judgment << "turn_native_speed_change_mps\t" << text(native.speed - left->samples.front().speed) << '\n';
            judgment << "turn_native_arc_minus_world_x_m\t" << text(native.position - native.worldX) << '\n';
            if (const Run* mid = findRun("turn_left_h5ms")) {
                if (const Run* fineRun = findRun("turn_left_h2.5ms")) {
                    if (mid->error.empty() && fineRun->error.empty()) {
                        const double e10 = std::hypot(native.worldX - fine.x, native.lateral - fine.y);
                        const double e5 = std::hypot(lastOf(*mid).worldX - fine.x, lastOf(*mid).lateral - fine.y);
                        const double e25 = std::hypot(lastOf(*fineRun).worldX - fine.x, lastOf(*fineRun).lateral - fine.y);
                        judgment << "turn_pose_error_10ms_m\t" << text(e10) << '\n';
                        judgment << "turn_pose_error_5ms_m\t" << text(e5) << '\n';
                        judgment << "turn_pose_error_2.5ms_m\t" << text(e25) << '\n';
                        judgment << "turn_pose_order_10_to_5\t" << text(orderOf(e10, e5, 0.01, 0.005)) << '\n';
                        judgment << "turn_pose_order_5_to_2.5\t" << text(orderOf(e5, e25, 0.005, 0.0025)) << '\n';
                    }
                }
            }
        }
    }

    judgment << "execution_failures\t" << executionFailures << '\n';
    judgment << "execution_status\t" << (executionFailures == 0 ? "PASS" : "FAIL") << '\n';
    judgment << "physical_status_recorded_separately\tsee increments_identical clue_24mm grade and turn lines\n";
    judgment.close();
    summary.close();
    std::cout << "wrote " << root << " execution_failures=" << executionFailures << '\n';
    return executionFailures == 0 ? 0 : 1;
}
