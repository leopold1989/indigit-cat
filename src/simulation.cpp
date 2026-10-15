#include "vehicle/simulation.hpp"
#include "vehicle/road.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <limits>
#include <numbers>
#include <sstream>
#include <stdexcept>
#include <string>

namespace vehicle {
namespace {

constexpr double gravity = 9.80665;
constexpr double maximumDurationS = 3600.0;
constexpr double electricRatio = 9.0;
constexpr double electricTorqueNm = 260.0;
constexpr double electricPowerW = 90000.0;
constexpr double combustionRatio = 10.0;
constexpr std::array<double, 6> engineRpm{800, 1500, 2500, 4000, 5500, 6500};
constexpr std::array<double, 6> engineTorqueNm{110, 160, 210, 220, 175, 0};

std::string diagnostic(const char* subsystem, double time, const std::string& detail) {
    std::ostringstream text;
    text << "vehicle M0 [" << subsystem << "] t=" << std::setprecision(17)
         << time << " s: " << detail;
    return text.str();
}

[[noreturn]] void fail(const char* subsystem, double time, const std::string& detail) {
    throw std::runtime_error(diagnostic(subsystem, time, detail));
}

double finite(double value, const char* subsystem, double time, const char* field) {
    if (!std::isfinite(value)) {
        fail(subsystem, time, std::string("non-finite ") + field);
    }
    return value;
}

void validateConfig(const Config& c) {
    (void)ConstantGradeRoad(c.roadGrade);
    const auto check = [](bool valid, const char* message) {
        if (!valid) {
            throw std::invalid_argument(diagnostic("config", 0.0, message));
        }
    };
    const auto positive = [&](double value, const char* field) {
        check(std::isfinite(value) && value > 0.0, field);
    };
    const auto nonnegative = [&](double value, const char* field) {
        check(std::isfinite(value) && value >= 0.0, field);
    };
    const auto unitInterval = [&](double value, const char* field) {
        check(std::isfinite(value) && value >= 0.0 && value <= 1.0, field);
    };
    check(c.powertrain == Powertrain::Electric ||
              c.powertrain == Powertrain::Combustion,
          "powertrain must be Electric or Combustion");
    positive(c.massKg, "massKg must be finite and positive");
    positive(c.wheelRadiusM, "wheelRadiusM must be finite and positive");
    positive(c.airDensityKgM3, "airDensityKgM3 must be finite and positive");
    positive(c.durationS, "durationS must be finite and positive");
    check(c.durationS <= maximumDurationS, "durationS exceeds demo limit 3600 s");
    check(std::isfinite(c.stepS) && c.stepS >= 0.0001 && c.stepS <= 0.01,
          "stepS must be finite and in [0.0001,0.01] s");
    nonnegative(c.dragAreaM2, "dragAreaM2 must be finite and nonnegative");
    nonnegative(c.rollingCoefficient,
                "rollingCoefficient must be finite and nonnegative");
    positive(c.frictionCoefficient,
             "frictionCoefficient must be finite and positive");
    nonnegative(c.initialSpeedMps, "initialSpeedMps must be finite and nonnegative");
    unitInterval(c.throttle, "throttle must be finite and in [0,1]");
    unitInterval(c.brake, "brake must be finite and in [0,1]");
    check(std::isfinite(c.windMps), "windMps must be finite");
}

double ratio(const Config& c) {
    return c.powertrain == Powertrain::Electric ? electricRatio : combustionRatio;
}

double fullThrottleTorque(const Config& c, double omega, double time) {
    if (c.powertrain == Powertrain::Electric) {
        return omega <= electricPowerW / electricTorqueNm
                   ? electricTorqueNm
                   : electricPowerW / omega;
    }
    const double rpm = finite(omega * (60.0 / (2.0 * std::numbers::pi)),
                              "powertrain", time, "engine rpm");
    if (rpm <= engineRpm.front()) {
        return engineTorqueNm.front();
    }
    if (rpm >= engineRpm.back()) {
        return 0.0;
    }
    for (std::size_t i = 1; i < engineRpm.size(); ++i) {
        if (rpm <= engineRpm[i]) {
            const double weight = (rpm - engineRpm[i - 1]) /
                                  (engineRpm[i] - engineRpm[i - 1]);
            return engineTorqueNm[i - 1] +
                   weight * (engineTorqueNm[i] - engineTorqueNm[i - 1]);
        }
    }
    fail("powertrain", time, "ICE torque lookup did not find a valid interval");
}

struct Loads {
    double drive;
    double brake;
    double aero;
    double rolling;
    double normal;
    double omega;
    double torque;
    double acceleration;
    double gravityAlongRoad;
    double reaction;
};

// Pure trial evaluation. No charge, fuel, energy, or lifecycle is changed here.
Loads evaluate(const Config& c, double speed, double time) {
    if (!std::isfinite(speed) || speed < 0.0) {
        fail("model", time, "speedMps is outside the forward-motion domain");
    }
    Loads f{};
    const ConstantGradeRoad road(c.roadGrade);
    f.normal = finite(c.massKg * gravity * road.cosAngle(), "road", time, "normalForceN");
    f.gravityAlongRoad = finite(-c.massKg * gravity * road.sinAngle(), "road", time, "gravityAlongRoadForceN");
    const double traction = finite(c.frictionCoefficient * f.normal,
                                   "traction", time, "traction limit");
    const double brakeBudget = c.brake * traction;
    const double rollingBudget = finite(c.rollingCoefficient * f.normal,
                                        "road", time, "rolling limit");
    f.omega = finite((speed / c.wheelRadiusM) * ratio(c),
                     "powertrain", time, "shaftSpeedRadS");
    const double requestedTorque = c.throttle * fullThrottleTorque(c, f.omega, time);
    const double requestedDrive = finite((requestedTorque / c.wheelRadiusM) * ratio(c),
                                         "powertrain", time, "requested drive force");
    f.drive = std::min(requestedDrive, std::max(0.0, traction - brakeBudget));
    f.torque = finite((f.drive / ratio(c)) * c.wheelRadiusM,
                      "powertrain", time, "delivered shaft torque");
    const double relative = finite(speed - c.windMps, "aero", time, "relative wind");
    // Multiply coefficient first, so disabling drag avoids needless v^2 overflow.
    const double coefficient = finite((0.5 * c.airDensityKgM3) * c.dragAreaM2,
                                      "aero", time, "drag coefficient");
    f.aero = finite(-(coefficient * relative) * std::abs(relative),
                    "aero", time, "aeroForceN");
    f.brake = -brakeBudget;
    f.rolling = -rollingBudget;
    bool heldAtRest = false;
    if (speed == 0.0) {
        const double forward = std::max(0.0, finite(f.drive + f.aero + f.gravityAlongRoad,
                                                    "road", time, "rest force"));
        f.brake = -std::min(brakeBudget, forward);
        const double afterBrake = std::max(0.0, forward + f.brake);
        f.rolling = -std::min(rollingBudget, afterBrake);
        heldAtRest = afterBrake <= rollingBudget;
    }
    if (speed == 0.0)
        f.reaction = std::max(0.0, -(f.drive + f.aero + f.gravityAlongRoad + f.brake + f.rolling));
    const double net = finite(finite(f.drive + f.aero, "model", time, "drive+aero") +
                                  f.gravityAlongRoad + f.reaction +
                                  finite(f.brake + f.rolling, "model", time,
                                         "brake+rolling"),
                              "model", time, "net longitudinal force");
    f.acceleration = finite(net / c.massKg, "model", time, "accelerationMps2");
    if (speed == 0.0) {
        // Static holding is exact even when separately summed force outputs
        // differ by a few rounding bits. Do not turn cancellation into creep.
        f.acceleration = heldAtRest ? 0.0 : std::max(0.0, f.acceleration);
    }
    return f;
}

double kineticEnergy(const Config& c, double speed, double time) {
    return finite(((0.5 * c.massKg) * speed) * speed,
                  "energy", time, "kineticEnergyJ");
}

Snapshot makeSnapshot(const Config& c, double time, double position, double speed,
                      double work, double dissipation, RunStatus status) {
    Snapshot s{};
    s.timeS = finite(time, "state", time, "timeS");
    s.positionM = finite(position, "state", time, "positionM");
    s.speedMps = finite(speed, "state", time, "speedMps");
    if (time < 0.0 || time > c.durationS || position < 0.0 || speed < 0.0 ||
        work < 0.0 || dissipation < 0.0) {
        fail("state", time, "invalid time, position, speed, or energy range");
    }
    const Loads f = evaluate(c, speed, time);
    s.accelerationMps2 = f.acceleration;
    s.driveForceN = f.drive;
    s.brakeForceN = f.brake;
    s.aeroForceN = f.aero;
    s.rollingForceN = f.rolling;
    s.normalForceN = f.normal;
    s.gravityForceN = -c.massKg * gravity;
    const ConstantGradeRoad road(c.roadGrade);
    s.roadGrade = road.grade();
    s.roadAngleRad = road.angleRad();
    const auto world = road.point(position);
    s.worldXPositionM = finite(world[0], "state", time, "worldXPositionM");
    s.worldZPositionM = finite(world[2], "state", time, "worldZPositionM");
    s.gravityAlongRoadForceN = f.gravityAlongRoad;
    s.domainReactionN = f.reaction;
    s.potentialEnergyJ = finite(c.massKg * gravity * world[2], "energy", time, "potentialEnergyJ");
    s.shaftSpeedRadS = f.omega;
    s.shaftTorqueNm = f.torque;
    s.wheelAngleRad = finite(position / c.wheelRadiusM, "state", time, "wheelAngleRad");
    s.mechanicalPowerW = finite(f.torque * f.omega, "powertrain", time,
                                "mechanicalPowerW");
    s.kineticEnergyJ = kineticEnergy(c, speed, time);
    s.workJ = finite(work, "energy", time, "workJ");
    s.dissipatedEnergyJ = finite(dissipation, "energy", time, "dissipatedEnergyJ");
    s.energyResidualJ = finite(
        finite(s.kineticEnergyJ - kineticEnergy(c, c.initialSpeedMps, 0.0),
               "energy", time, "kinetic energy change") -
            work + dissipation + s.potentialEnergyJ,
        "energy", time, "energyResidualJ");
    s.status = status;
    return s;
}

struct Segment {
    double speed;
    double displacement;
    double work;
    double dissipation;
};

Segment segmentFromLoads(double v0, double v1, double dt, const Loads& f, double time) {
    Segment s{};
    s.speed = v1;
    // This form also avoids an unnecessary overflow in v0+v1.
    s.displacement = finite((0.5 * v0 + 0.5 * v1) * dt,
                            "integrator", time, "segment displacement");
    const double input = finite(f.drive + std::max(0.0, f.aero),
                                "energy", time, "external work force");
    const double loss = finite(finite(-f.brake - f.rolling, "energy", time,
                                      "brake+rolling loss") +
                                   std::max(0.0, -f.aero),
                               "energy", time, "dissipative force");
    s.work = finite(input * s.displacement, "energy", time, "segment work");
    s.dissipation = finite(loss * s.displacement, "energy", time, "segment dissipation");
    return s;
}

// Solve v1-v0 = dt*a((v0+v1)/2). Bracketing is deterministic; all model
// evaluations are temporary. ICE's rising torque branch need not be globally
// monotone; extreme assumed inputs have no claimed physical uniqueness.
Segment movingSegment(const Config& c, double v0, double dt, double time) {
    const double midpointTime = time + 0.5 * dt;
    const Loads initial = evaluate(c, v0, time);
    if (v0 == 0.0 && initial.acceleration == 0.0) {
        return Segment{0.0, 0.0, 0.0, 0.0};
    }
    const auto residual = [&](double v1) {
        const Loads f = evaluate(c, 0.5 * v0 + 0.5 * v1, midpointTime);
        return finite((v1 - v0) - dt * f.acceleration,
                      "integrator", midpointTime, "midpoint residual");
    };
    double low = 0.0;
    const double lowResidual = residual(low);
    if (lowResidual > 0.0) {
        fail("integrator", time, "unsplit stop event");
    }
    if (lowResidual == 0.0) {
        return segmentFromLoads(v0, 0.0, dt, evaluate(c, 0.5 * v0, midpointTime),
                                midpointTime);
    }

    // For v>=0, drive is bounded by the peak torque and traction reserve;
    // positive drag is bounded by its value at rest (positive tailwind).
    const Loads rest = evaluate(c, 0.0, time);
    const double traction = c.frictionCoefficient * rest.normal;
    const double peakTorque = c.powertrain == Powertrain::Electric
                                  ? electricTorqueNm
                                  : 220.0;
    const double peakDrive = finite(
        ((c.throttle * peakTorque) / c.wheelRadiusM) * ratio(c),
        "integrator", time, "peak drive bound");
    const double driveBound = std::min(peakDrive, traction * (1.0 - c.brake));
    const double accelerationBound = finite(
        finite(driveBound + std::max(0.0, rest.aero) + std::max(0.0, rest.gravityAlongRoad), "integrator", time,
               "forward force bound") /
            c.massKg,
        "integrator", time, "forward acceleration bound");
    double high = finite(v0 + finite(dt * accelerationBound, "integrator", time,
                                     "speed increment bound"),
                         "integrator", time, "speed bracket");
    if (residual(high) < 0.0) {
        // A few ulps of room for differently rounded traction/force expressions.
        high = finite(high + 64.0 * std::numeric_limits<double>::epsilon() *
                                 std::max(1.0, high),
                      "integrator", time, "expanded speed bracket");
        if (residual(high) < 0.0) {
            fail("integrator", time, "could not bracket forward speed");
        }
    }
    for (std::size_t i = 0; i < 160; ++i) {
        const double next = low + 0.5 * (high - low);
        const double defect = residual(next);
        const double tolerance = 32.0 * std::numeric_limits<double>::epsilon() *
                                 std::max({1.0, v0, next});
        if (std::abs(defect) <= tolerance) {
            return segmentFromLoads(v0, next, dt,
                                    evaluate(c, 0.5 * v0 + 0.5 * next, midpointTime),
                                    midpointTime);
        }
        if (next == low || next == high) {
            break;
        }
        if (defect > 0.0) {
            high = next;
        } else {
            low = next;
        }
    }
    fail("integrator", time, "implicit midpoint solve did not converge");
}

Segment integrate(const Config& c, double v0, double dt, double time) {
    if (v0 > 0.0) {
        const Loads stopLoads = evaluate(c, 0.5 * v0, time + 0.5 * dt);
        if (stopLoads.acceleration < 0.0) {
            // Midpoint event interpolation: zero speed exactly, no clamping
            // after a full-duration moving step and no work while held at rest.
            const double stopTime = v0 / (-stopLoads.acceleration);
            if (stopTime <= dt) {
                Segment stopped = segmentFromLoads(v0, 0.0, stopTime, stopLoads,
                                                   time + 0.5 * stopTime);
                const double remaining = dt - stopTime;
                if (remaining > 0.0) {
                    const Segment after = movingSegment(c, 0.0, remaining,
                                                        time + stopTime);
                    stopped.speed = after.speed;
                    stopped.displacement = finite(stopped.displacement + after.displacement,
                                                  "integrator", time, "split displacement");
                    stopped.work = finite(stopped.work + after.work, "energy", time,
                                          "split work");
                    stopped.dissipation = finite(stopped.dissipation + after.dissipation,
                                                 "energy", time, "split dissipation");
                }
                return stopped;
            }
        }
    }
    return movingSegment(c, v0, dt, time);
}

void requireUsable(const Snapshot& s) {
    if (s.status == RunStatus::Failed) {
        throw std::logic_error(diagnostic("lifecycle", s.timeS,
                                          "experiment Failed; reset is required"));
    }
}

} // namespace

Experiment::Experiment(Config config)
    : config_(config) {
    validateConfig(config_);
    if (config_.roadGrade == 0)
        config_.roadGrade = 0;
    try {
        current_ = makeSnapshot(config_, 0.0, 0.0, config_.initialSpeedMps,
                                0.0, 0.0, RunStatus::Ready);
    } catch (const std::runtime_error& error) {
        throw std::invalid_argument(
            diagnostic("config", 0.0, std::string("invalid derived initial state: ") + error.what()));
    }
}

const Config& Experiment::config() const {
    return config_;
}

Snapshot Experiment::snapshot() const {
    return current_;
}

void Experiment::start() {
    requireUsable(current_);
    if (current_.status == RunStatus::Ready || current_.status == RunStatus::Paused) {
        current_.status = RunStatus::Running;
    }
}

void Experiment::pause() {
    requireUsable(current_);
    if (current_.status == RunStatus::Running) {
        current_.status = RunStatus::Paused;
    }
}

void Experiment::reset() {
    try {
        const Snapshot initial = makeSnapshot(config_, 0.0, 0.0, config_.initialSpeedMps,
                                              0.0, 0.0, RunStatus::Ready);
        current_ = initial;
        acceptedSteps_ = 0;
    } catch (...) {
        current_.status = RunStatus::Failed;
        throw;
    }
}

void Experiment::step() {
    requireUsable(current_);
    if (current_.status == RunStatus::Completed) {
        return;
    }
    try {
        // Grid index prevents accumulated time-roundoff drift. The final time
        // is the configured double value itself, not an epsilon comparison.
        const double end = std::min(config_.durationS,
                                    static_cast<double>(acceptedSteps_ + 1) * config_.stepS);
        const double dt = end - current_.timeS;
        if (!std::isfinite(dt) || dt <= 0.0) {
            fail("integrator", current_.timeS, "time grid cannot advance");
        }
        const Segment next = integrate(config_, current_.speedMps, dt, current_.timeS);
        const RunStatus status = end == config_.durationS
                                     ? RunStatus::Completed
                                 : current_.status == RunStatus::Running
                                     ? RunStatus::Running
                                     : RunStatus::Paused;
        const Snapshot accepted = makeSnapshot(
            config_, end, current_.positionM + next.displacement, next.speed,
            current_.workJ + next.work, current_.dissipatedEnergyJ + next.dissipation,
            status);
        // The only commit point. Any failed trial leaves all accepted numeric
        // state and energy untouched; only the failure status is published.
        current_ = accepted;
        ++acceptedSteps_;
    } catch (...) {
        current_.status = RunStatus::Failed;
        throw;
    }
}

void Experiment::advance(std::size_t steps) {
    requireUsable(current_);
    for (std::size_t i = 0; i < steps && current_.status != RunStatus::Completed; ++i) {
        step();
    }
}

} // namespace vehicle
