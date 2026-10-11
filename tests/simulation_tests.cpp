#include "vehicle/simulation.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <exception>
#include <iostream>
#include <limits>
#include <numbers>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

using vehicle::Config;
using vehicle::Experiment;
using vehicle::Powertrain;
using vehicle::RunStatus;
using vehicle::Snapshot;

constexpr double gravity = 9.80665;

void require(bool condition, const std::string& message) {
    if (!condition) {
        throw std::runtime_error(message);
    }
}

// Physical scales and tolerances are fixed before execution, never chosen
// after inspecting a result: 1 m, 1 m/s, 1 N, 1 J etc. unless specified.
void near(double actual, double expected, double relativeTolerance,
          double absoluteScale, const std::string& message) {
    require(std::isfinite(actual) && std::isfinite(expected), message + ": non-finite");
    const double error = std::abs(actual - expected) /
                         std::max(std::abs(expected), absoluteScale);
    require(error <= relativeTolerance,
            message + ": actual=" + std::to_string(actual) +
                " expected=" + std::to_string(expected) +
                " normalized error=" + std::to_string(error));
}

std::array<double, 18> values(const Snapshot& s) {
    return {s.timeS, s.positionM, s.speedMps, s.accelerationMps2,
            s.driveForceN, s.brakeForceN, s.aeroForceN, s.rollingForceN,
            s.normalForceN, s.gravityForceN, s.shaftSpeedRadS, s.shaftTorqueNm,
            s.wheelAngleRad, s.mechanicalPowerW, s.kineticEnergyJ, s.workJ,
            s.dissipatedEnergyJ, s.energyResidualJ};
}

void checkSnapshot(const Config& c, const Snapshot& s) {
    for (const double value : values(s)) {
        require(std::isfinite(value), "all snapshot numeric fields must be finite");
    }
    require(s.timeS >= 0.0 && s.timeS <= c.durationS, "time in configured interval");
    require(s.positionM >= 0.0 && s.speedMps >= 0.0, "forward state must stay nonnegative");
    require(s.workJ >= 0.0 && s.dissipatedEnergyJ >= 0.0, "nonnegative energy totals");
    require(s.driveForceN >= 0.0 && s.brakeForceN <= 0.0 && s.rollingForceN <= 0.0,
            "longitudinal force signs");
    near(s.normalForceN, c.massKg * gravity, 1e-10, 1.0, "normal force");
    near(s.gravityForceN, -s.normalForceN, 1e-10, 1.0, "gravity once, static balance");
    near(s.mechanicalPowerW, s.shaftTorqueNm * s.shaftSpeedRadS,
         1e-10, 1.0, "shaft power relation");
    near(s.mechanicalPowerW, s.driveForceN * s.speedMps,
         1e-10, 1.0, "ideal wheel/shaft power relation");
    near(s.wheelAngleRad, s.positionM / c.wheelRadiusM, 1e-10, 1.0, "wheel angle");
    const double relative = s.speedMps - c.windMps;
    near(s.aeroForceN, -0.5 * c.airDensityKgM3 * c.dragAreaM2 *
                          relative * std::abs(relative),
         1e-10, 1.0, "relative-wind drag at snapshot state");
    const double rawAcceleration =
        (s.driveForceN + s.brakeForceN + s.aeroForceN + s.rollingForceN) / c.massKg;
    near(s.accelerationMps2,
         s.speedMps == 0.0 ? std::max(0.0, rawAcceleration) : rawAcceleration,
         1e-10, 1.0, "endpoint acceleration and unilateral rest constraint");
}

Snapshot finish(Experiment& experiment) {
    experiment.start();
    const Config& c = experiment.config();
    const std::size_t bound = static_cast<std::size_t>(std::ceil(c.durationS / c.stepS)) + 2;
    std::size_t count = 0;
    while (experiment.snapshot().status != RunStatus::Completed && count < bound) {
        experiment.step();
        checkSnapshot(c, experiment.snapshot());
        ++count;
    }
    const Snapshot end = experiment.snapshot();
    require(end.status == RunStatus::Completed, "run must complete within step bound");
    require(end.timeS == c.durationS, "duration boundary must be exact");
    return end;
}

Config lossless() {
    Config c;
    c.throttle = 0.0;
    c.dragAreaM2 = 0.0;
    c.rollingCoefficient = 0.0;
    return c;
}

void constantSpeed() {
    Config c = lossless();
    c.initialSpeedMps = 12.0;
    c.durationS = 10.0;
    for (const Powertrain powertrain : {Powertrain::Electric, Powertrain::Combustion}) {
        c.powertrain = powertrain;
        Experiment experiment(c);
        experiment.start();
        while (experiment.snapshot().status != RunStatus::Completed) {
            experiment.step();
            const Snapshot s = experiment.snapshot();
            checkSnapshot(c, s);
            near(s.positionM, c.initialSpeedMps * s.timeS, 0.001, 1.0,
                 "analytic constant-speed position, <=0.1%");
            near(s.speedMps, c.initialSpeedMps, 0.001, 1.0, "constant speed, <=0.1%");
            near(s.kineticEnergyJ, 0.5 * c.massKg * c.initialSpeedMps *
                                      c.initialSpeedMps,
                 0.001, 1.0, "10 s closed mechanical energy drift, <=0.1%");
            require(s.workJ == 0.0 && s.dissipatedEnergyJ == 0.0,
                    "lossless coasting must not accumulate work or losses");
        }
    }
}

void constantAcceleration() {
    Config c = lossless();
    c.throttle = 0.65;
    c.initialSpeedMps = 1.0;
    c.durationS = 2.0;
    const double acceleration = c.throttle * 260.0 * 9.0 /
                                (c.wheelRadiusM * c.massKg);
    Experiment experiment(c);
    experiment.start();
    while (experiment.snapshot().status != RunStatus::Completed) {
        experiment.step();
        const Snapshot s = experiment.snapshot();
        checkSnapshot(c, s);
        require(s.shaftSpeedRadS < 90000.0 / 260.0, "stay in EV constant-torque region");
        near(s.speedMps, c.initialSpeedMps + acceleration * s.timeS,
             0.001, 1.0, "analytic constant-acceleration velocity, <=0.1%");
        near(s.positionM, c.initialSpeedMps * s.timeS +
                              0.5 * acceleration * s.timeS * s.timeS,
             0.001, 1.0, "analytic constant-acceleration position, <=0.1%");
        near(s.accelerationMps2, acceleration, 1e-10, 1.0, "constant drive acceleration");
        near(s.workJ, s.kineticEnergyJ - 0.5 * c.massKg *
                                           c.initialSpeedMps * c.initialSpeedMps,
             1e-8, 1.0, "accepted midpoint work matches translational energy increase");
    }
}

void coastingEnergy() {
    Config c;
    c.throttle = 0.0;
    c.initialSpeedMps = 20.0;
    c.durationS = 10.0;
    Experiment experiment(c);
    experiment.start();
    Snapshot previous = experiment.snapshot();
    const double initialEnergy = previous.kineticEnergyJ;
    while (experiment.snapshot().status != RunStatus::Completed) {
        experiment.step();
        const Snapshot s = experiment.snapshot();
        checkSnapshot(c, s);
        require(s.kineticEnergyJ <= previous.kineticEnergyJ, "monotone no-wind energy loss");
        require(s.dissipatedEnergyJ >= previous.dissipatedEnergyJ, "monotone losses");
        require(s.workJ == 0.0, "coasting with no wind has no positive external work");
        near(s.kineticEnergyJ + s.dissipatedEnergyJ, initialEnergy,
             0.001, 1.0, "coasting energy budget, <=0.1%");
        previous = s;
    }
    require(previous.kineticEnergyJ < initialEnergy, "coasting actually dissipates energy");
}

void braking() {
    Config c = lossless();
    c.brake = 1.0;
    c.durationS = 3.0;
    Experiment rest(c);
    const Snapshot stopped = finish(rest);
    require(stopped.speedMps == 0.0 && stopped.positionM == 0.0,
            "braking at rest has no chatter or backward motion");
    require(stopped.workJ == 0.0 && stopped.dissipatedEnergyJ == 0.0,
            "braking at rest does no work");

    c.initialSpeedMps = 10.0;
    Experiment experiment(c);
    experiment.start();
    double previousSpeed = c.initialSpeedMps;
    bool hasStopped = false;
    while (experiment.snapshot().status != RunStatus::Completed) {
        experiment.step();
        const Snapshot s = experiment.snapshot();
        checkSnapshot(c, s);
        require(s.speedMps <= previousSpeed, "braking speed is monotone");
        if (hasStopped) {
            require(s.speedMps == 0.0, "zero speed must remain exact after stopping");
        }
        hasStopped = hasStopped || s.speedMps == 0.0;
        previousSpeed = s.speedMps;
    }
    const Snapshot end = experiment.snapshot();
    require(hasStopped, "brake run must stop");
    near(end.positionM, c.initialSpeedMps * c.initialSpeedMps /
                           (2.0 * c.frictionCoefficient * gravity),
         0.001, 1.0, "constant brake analytic stopping distance");
    near(end.dissipatedEnergyJ, 0.5 * c.massKg * c.initialSpeedMps *
                                  c.initialSpeedMps,
         0.001, 1.0, "stopping energy including shortened stop segment");

    c = lossless();
    c.brake = 1.0;
    c.throttle = 1.0;
    c.durationS = 0.1;
    Experiment opposing(c);
    require(finish(opposing).speedMps == 0.0, "full brake wins shared traction budget");
}

void tailwind() {
    Config c = lossless();
    c.dragAreaM2 = 0.65;
    c.windMps = 15.0;
    c.initialSpeedMps = 5.0;
    c.durationS = 1.0;
    Experiment propelled(c);
    require(propelled.snapshot().aeroForceN > 0.0, "tailwind drag must propel");
    const Snapshot tail = finish(propelled);
    require(tail.speedMps > c.initialSpeedMps, "tailwind adds forward speed");
    require(tail.workJ > 0.0 && tail.dissipatedEnergyJ == 0.0,
            "positive aerodynamic work is external input, not negative loss");
    near(tail.workJ, tail.kineticEnergyJ -
                        0.5 * c.massKg * c.initialSpeedMps * c.initialSpeedMps,
         1e-8, 1.0, "tailwind energy budget");

    c.windMps = c.initialSpeedMps;
    Experiment matched(c);
    require(matched.snapshot().aeroForceN == 0.0, "zero relative wind means zero drag");
    near(finish(matched).speedMps, c.initialSpeedMps, 1e-10, 1.0, "matched air speed");

    c.windMps = -15.0;
    c.initialSpeedMps = 0.0;
    Experiment headwind(c);
    require(headwind.snapshot().aeroForceN < 0.0, "headwind force at rest remains signed");
    const Snapshot held = finish(headwind);
    require(held.speedMps == 0.0 && held.positionM == 0.0,
            "unilateral constraint prevents headwind-induced reverse motion");
}

void convergence() {
    for (const double duration : {1.013, 6.013}) {
        for (const double baseStep : {0.01, 0.001}) {
            Config c;
            c.initialSpeedMps = 5.0;
            c.throttle = 0.85;
            c.windMps = 2.0;
            c.durationS = duration;
            std::array<Snapshot, 3> results{};
            for (std::size_t i = 0; i < results.size(); ++i) {
                c.stepS = baseStep / std::pow(2.0, static_cast<double>(i));
                Experiment experiment(c);
                results[i] = finish(experiment);
            }
            std::size_t quantity = 0;
            const char* names[] = {"position_m", "speed_m_s", "work_J", "dissipation_J"};
            for (const auto member : {&Snapshot::positionM, &Snapshot::speedMps,
                                      &Snapshot::workJ, &Snapshot::dissipatedEnergyJ}) {
                const double coarseDifference = std::abs(results[0].*member - results[1].*member);
                const double fineDifference = std::abs(results[1].*member - results[2].*member);
                const bool monotone = fineDifference <= coarseDifference * 1.2 + 1e-8;
                std::cout << "[refinement] duration=" << duration << " h=" << baseStep
                          << " quantity=" << names[quantity++] << " coarse=" << coarseDifference
                          << " fine=" << fineDifference << " monotone=" << monotone << '\n';
                near(results[1].*member, results[2].*member, 0.01, 1.0,
                     "h/h2/h4 last two levels differ <=1%");
                if (duration < 2.0) {
                    require(monotone, "smooth benchmark refinement must be monotone");
                } else if (!monotone) {
                    // A piecewise torque law is not a smooth-order benchmark; retain its diagnostic.
                    std::cout << "[UNVALIDATED] non-monotone torque/power transition; "
                                 "no smooth-order or full-domain convergence claim\n";
                }
            }
        }
    }
}

void determinism() {
    for (const Powertrain powertrain : {Powertrain::Electric, Powertrain::Combustion}) {
        Config c;
        c.powertrain = powertrain;
        c.initialSpeedMps = 3.0;
        c.durationS = 1.013;
        Experiment first(c);
        Experiment second(c);
        first.start();
        second.start();
        while (first.snapshot().status != RunStatus::Completed) {
            first.step();
            second.step();
            const Snapshot a = first.snapshot();
            const Snapshot b = second.snapshot();
            const auto av = values(a);
            const auto bv = values(b);
            require(a.timeS == b.timeS && a.status == b.status,
                    "deterministic time axis and lifecycle");
            for (std::size_t i = 0; i < av.size(); ++i) {
                near(av[i], bv[i], 1e-6, 1.0, "repeated snapshot tolerance <=1e-6");
            }
        }
    }
}

void expectInvalid(const Config& c) {
    bool thrown = false;
    try {
        Experiment experiment(c);
        (void)experiment;
    } catch (const std::invalid_argument& error) {
        thrown = true;
        const std::string message = error.what();
        require(message.find("config") != std::string::npos &&
                    message.find("t=") != std::string::npos,
                "configuration error has subsystem/time context");
    }
    require(thrown, "invalid configuration must throw invalid_argument");
}

void invalidConfig() {
    constexpr std::array<double Config::*, 12> fields{
        &Config::massKg, &Config::wheelRadiusM, &Config::dragAreaM2,
        &Config::rollingCoefficient, &Config::frictionCoefficient,
        &Config::airDensityKgM3, &Config::initialSpeedMps, &Config::durationS,
        &Config::stepS, &Config::throttle, &Config::brake, &Config::windMps};
    for (const auto member : fields) {
        for (const double value : {std::numeric_limits<double>::quiet_NaN(),
                                   std::numeric_limits<double>::infinity(),
                                   -std::numeric_limits<double>::infinity()}) {
            Config c;
            c.*member = value;
            expectInvalid(c);
        }
    }
    for (const auto member : {&Config::massKg, &Config::wheelRadiusM,
                              &Config::airDensityKgM3, &Config::durationS,
                              &Config::frictionCoefficient}) {
        Config c;
        c.*member = 0.0;
        expectInvalid(c);
    }
    for (const auto member : {&Config::dragAreaM2, &Config::rollingCoefficient,
                              &Config::initialSpeedMps, &Config::throttle, &Config::brake}) {
        Config c;
        c.*member = -0.01;
        expectInvalid(c);
    }
    for (const auto member : {&Config::throttle, &Config::brake}) {
        Config c;
        c.*member = 1.01;
        expectInvalid(c);
    }
    Config c;
    c.stepS = 0.000099;
    expectInvalid(c);
    c.stepS = 0.010001;
    expectInvalid(c);
    c = Config{};
    c.durationS = 3600.01;
    expectInvalid(c);
    c = Config{};
    c.powertrain = static_cast<Powertrain>(99);
    expectInvalid(c);
    c = Config{};
    c.initialSpeedMps = 1e308;
    expectInvalid(c); // Finite input but non-finite derived initial state.
    for (const double dt : {0.0001, 0.01}) {
        c = lossless();
        c.stepS = dt;
        c.durationS = 0.00005; // A duration shorter than one step is valid.
        Experiment experiment(c);
        require(finish(experiment).timeS == c.durationS, "legal dt boundaries");
    }
}

void lifecycle() {
    Config c = lossless();
    c.initialSpeedMps = 2.0;
    c.durationS = 0.0035;
    Experiment experiment(c);
    require(experiment.snapshot().status == RunStatus::Ready, "constructor Ready");
    experiment.pause();
    experiment.advance(0);
    require(experiment.snapshot().status == RunStatus::Ready, "Ready no-op commands");
    experiment.step();
    require(experiment.snapshot().status == RunStatus::Paused, "Ready single-step -> Paused");
    require(experiment.snapshot().timeS == c.stepS, "single-step advances fixed time");
    const Snapshot detached = experiment.snapshot();
    Snapshot modified = detached;
    modified.speedMps = 999.0;
    require(experiment.snapshot().speedMps == detached.speedMps, "snapshot copy isolation");
    experiment.step();
    require(experiment.snapshot().status == RunStatus::Paused, "Paused single-step stays Paused");
    experiment.start();
    experiment.start();
    require(experiment.snapshot().status == RunStatus::Running, "start is idempotent");
    experiment.pause();
    require(experiment.snapshot().status == RunStatus::Paused, "Running -> Paused");
    experiment.start();
    experiment.advance(100);
    const Snapshot completed = experiment.snapshot();
    require(completed.status == RunStatus::Completed && completed.timeS == c.durationS,
            "terminal step -> Completed exactly");
    experiment.start();
    experiment.pause();
    experiment.step();
    experiment.advance(100);
    require(values(experiment.snapshot()) == values(completed), "Completed commands are no-ops");
    experiment.reset();
    require(experiment.snapshot().status == RunStatus::Ready, "reset -> Ready");
    require(experiment.snapshot().timeS == 0.0 && experiment.snapshot().workJ == 0.0 &&
                experiment.snapshot().dissipatedEnergyJ == 0.0,
            "reset clears accepted time and energy");
    require(experiment.config().durationS == c.durationS, "frozen config survives reset");
    const Snapshot repeated = finish(experiment);
    require(values(repeated) == values(completed), "reset produces identical run");
}

void finiteEndPower() {
    for (const Powertrain powertrain : {Powertrain::Electric, Powertrain::Combustion}) {
        Config c;
        c.powertrain = powertrain;
        c.durationS = 0.0103;
        c.stepS = 0.003;
        Experiment experiment(c);
        const Snapshot end = finish(experiment);
        require(end.timeS == 0.0103, "shortened last step must end at configured value");
        require(end.status == RunStatus::Completed, "finite terminal state");
    }
}

void tractionBudget() {
    Config c = lossless();
    c.throttle = 1.0;
    c.brake = 0.4;
    c.frictionCoefficient = 0.05;
    c.initialSpeedMps = 5.0;
    c.durationS = 0.1;
    Experiment experiment(c);
    experiment.start();
    while (experiment.snapshot().status != RunStatus::Completed) {
        const Snapshot s = experiment.snapshot();
        near(s.driveForceN - s.brakeForceN, c.frictionCoefficient * s.normalForceN,
             1e-10, 1.0, "shared drive+brake traction budget");
        near(-s.brakeForceN, c.brake * c.frictionCoefficient * s.normalForceN,
             1e-10, 1.0, "brake priority reservation");
        experiment.step();
        checkSnapshot(c, experiment.snapshot());
    }
}

void powertrainModels() {
    Config c = lossless();
    c.throttle = 1.0;
    c.initialSpeedMps = 30.0;
    c.durationS = 0.02;
    Experiment electric(c);
    const Snapshot ev = finish(electric);
    near(ev.mechanicalPowerW, 90000.0, 1e-10, 1.0, "EV mechanical power cap");

    c.powertrain = Powertrain::Combustion;
    for (const auto pair : {std::array<double, 2>{0.0, 110.0},
                            std::array<double, 2>{1500.0, 160.0},
                            std::array<double, 2>{2000.0, 185.0},
                            std::array<double, 2>{6500.0, 0.0},
                            std::array<double, 2>{7000.0, 0.0}}) {
        c.initialSpeedMps = pair[0] * (2.0 * std::numbers::pi / 60.0) *
                            c.wheelRadiusM / 10.0;
        Experiment ice(c);
        const Snapshot s = ice.snapshot();
        near(s.shaftTorqueNm, pair[1], 1e-10, 1.0, "assumed ICE rpm torque lookup");
        near(s.shaftSpeedRadS, c.initialSpeedMps * 10.0 / c.wheelRadiusM,
             1e-10, 1.0, "ICE reports kinematic speed, not artificial idle rotation");
        if (pair[0] == 0.0) {
            require(s.mechanicalPowerW == 0.0, "idle lookup does not invent stationary work");
        }
        checkSnapshot(c, finish(ice));
    }
}

void failureAtomicity() {
    // Deliberately absurd but initially finite inputs. Tailwind gives finite
    // force/acceleration; accumulated work/kinetic energy eventually overflows.
    // This verifies failure mechanics, not a scientifically usable scenario.
    Config c = lossless();
    c.massKg = 1e300;
    c.airDensityKgM3 = 1.0;
    c.dragAreaM2 = 1.0;
    c.windMps = 1e153;
    c.durationS = 1.0;
    c.stepS = 0.01;
    Experiment experiment(c);
    experiment.start();
    Snapshot last = experiment.snapshot();
    bool failed = false;
    for (std::size_t i = 0; i < 10; ++i) {
        last = experiment.snapshot();
        try {
            experiment.step();
        } catch (const std::runtime_error& error) {
            failed = true;
            const std::string message = error.what();
            require(message.find("energy") != std::string::npos &&
                        message.find("t=") != std::string::npos,
                    "numerical failure reports subsystem and simulation time");
            break;
        }
    }
    require(failed, "non-finite accepted state must throw, not become success");
    const Snapshot rejected = experiment.snapshot();
    require(rejected.status == RunStatus::Failed, "explicit Failed status");
    require(values(rejected) == values(last), "failed trial cannot commit state or energy");
    bool guarded = false;
    try {
        experiment.step();
    } catch (const std::logic_error&) {
        guarded = true;
    }
    require(guarded, "Failed cannot resume without reset");
    experiment.reset();
    require(experiment.snapshot().status == RunStatus::Ready, "reset can recover from Failed");
    require(experiment.snapshot().timeS == 0.0 && experiment.snapshot().workJ == 0.0,
            "failure reset restores initial state");
}

struct Test {
    std::string_view name;
    void (*run)();
};

constexpr std::array<Test, 13> tests{{
    {"constant_speed", constantSpeed},
    {"constant_acceleration", constantAcceleration},
    {"coasting_energy", coastingEnergy},
    {"braking", braking},
    {"tailwind", tailwind},
    {"convergence", convergence},
    {"determinism", determinism},
    {"invalid_config", invalidConfig},
    {"lifecycle", lifecycle},
    {"finite_end_power", finiteEndPower},
    {"traction_budget", tractionBudget},
    {"powertrain_models", powertrainModels},
    {"failure_atomicity", failureAtomicity},
}};

} // namespace

// No args: all tests. --list: exact names. Otherwise each argv is one exact
// test name, suitable for independent CTest registration by the parent.
// Unknown names -> 2; test failure -> 1; all selected tests pass -> 0.
int main(int argc, char* argv[]) {
    if (argc == 2 && std::string_view(argv[1]) == "--list") {
        for (const Test& test : tests) {
            std::cout << test.name << '\n';
        }
        return 0;
    }
    if (argc > 1) {
        for (int arg = 1; arg < argc; ++arg) {
            const std::string_view name(argv[arg]);
            const bool known = std::any_of(tests.begin(), tests.end(),
                                           [&](const Test& test) { return test.name == name; });
            if (!known) {
                std::cerr << "Unknown test: " << name << " (use --list)\n";
                return 2;
            }
        }
    }
    std::size_t failures = 0;
    std::size_t executed = 0;
    const auto run = [&](const Test& test) {
        ++executed;
        try {
            test.run();
            std::cout << "[PASS] " << test.name << '\n';
        } catch (const std::exception& error) {
            ++failures;
            std::cerr << "[FAIL] " << test.name << ": " << error.what() << '\n';
        } catch (...) {
            ++failures;
            std::cerr << "[FAIL] " << test.name << ": non-standard exception\n";
        }
    };
    if (argc == 1) {
        for (const Test& test : tests) {
            run(test);
        }
    } else {
        for (int arg = 1; arg < argc; ++arg) {
            for (const Test& test : tests) {
                if (test.name == std::string_view(argv[arg])) {
                    run(test);
                    break;
                }
            }
        }
    }
    std::cout << executed << " test(s), " << failures << " failure(s)\n";
    return failures == 0 ? 0 : 1;
}
