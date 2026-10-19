#include "fixture_model.hpp"
#include "offline_cli.hpp"
#include <cmath>
#include <algorithm>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <vector>

using namespace vehicle_adapter;
using namespace vehicle_adapter::detail;
namespace {
void check(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}
template <class F>
void rejects(F action) {
    bool rejected = false;
    try {
        action();
    } catch (const std::exception&) {
        rejected = true;
    }
    check(rejected, "expected rejection");
}
void near(double value, double expected) {
    check(std::abs(value - expected) / std::max(1.0, std::abs(expected)) <= 1e-10, "normalized arithmetic error > 1e-10 (scale 1 SI)");
}
RunConfig config() {
    RunConfig c;
    c.durationS = 0.006;
    c.schedule.throttleRampStartS = 0;
    return c;
}
void derivative() {
    test::clearFixture();
    ChronoVehicleBackend b;
    b.initialize(config());
    check(!b.step().duBodyDtMps2, "first derivative must be unavailable");
    near(*b.step().duBodyDtMps2, 4);
    near(*b.step().duBodyDtMps2, 4);
    b.reset();
    b.step();
    test::fault = test::Fault::NonFinite;
    rejects([&] { b.step(); });
    check(b.stepCount() == 1 && !b.lastAccepted()->duBodyDtMps2, "failed derivative history changed");
    test::fault = test::Fault::None;
    b.reset();
    check(!b.step().duBodyDtMps2, "reset leaked derivative history");
}
void inputs() {
    for (double steering : {-1.0, 0.0, 1.0}) {
        auto c = config();
        c.schedule.steerStartS = 0;
        c.schedule.steeringNormalized = steering;
        validateConfig(c);
        ChronoVehicleBackend b;
        b.initialize(c);
        b.step();
        check(test::actualInputs.steeringNormalized == steering && test::actualInputs.clutch == 0, "input mapping/clutch");
    }
    for (double value : {-1.0001, 1.0001, std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
        auto c = config();
        c.schedule.steeringNormalized = value;
        rejects([&] { validateConfig(c); });
    }
    for (double value : {0.0, 1.0}) {
        auto c = config();
        c.schedule.throttleFull = value;
        c.schedule.brakeFull = value;
        validateConfig(c);
    }
    for (double value : {-0.001, 1.001}) {
        auto c = config();
        c.schedule.throttleFull = value;
        rejects([&] { validateConfig(c); });
        c = config();
        c.schedule.brakeFull = value;
        rejects([&] { validateConfig(c); });
    }
    auto c = config();
    c.schedule.steerStartS = 0.0015;
    c.schedule.steeringNormalized = 1;
    c.schedule.brakeStartS = 0.0015;
    ChronoVehicleBackend b;
    b.initialize(c);
    check(b.step().inputs.steeringNormalized == 0, "event too early");
    check(b.step().inputs.steeringNormalized == 0, "event split public step");
    auto s = b.step();
    check(s.inputs.steeringNormalized == 1 && s.inputs.braking == c.schedule.brakeFull, "event not consumed at next start");
    near(s.inputEvalTimeS, 0.002);
    near(s.forceKinematicsTimeS, 0.002);
    near(s.forceReportTimeS, 0.003);
}
void forceWorld() {
    near(validateSupport({7, -11, 1234}, {1, 2, 0}, {3, 4, 5}), 1234);
    near(validateSupport({}, {}, {}), 0);
    near(validateSupport({0, 0, -3}, {}, {}), -3);
    const double nan = std::numeric_limits<double>::quiet_NaN();
    for (int channel = 0; channel < 3; ++channel) {
        for (int axis = 0; axis < 3; ++axis) {
            std::array<Vector3, 3> report{};
            report[channel][axis] = nan;
            rejects([&] { validateSupport(report[0], report[1], report[2]); });
        }
    }
    for (Vector3 point : {Vector3{200, 0, 0}, Vector3{-200, 0, 0}, Vector3{0, 20, 0}, Vector3{0, -20, 0}})
        rejects([&] { validateWheelPoint(point); });
    validateWheelPoint({199, 19, 0});
    ChronoVehicleBackend b;
    b.initialize(config());
    auto s = b.step();
    for (std::size_t i = 0; i < 4; ++i)
        near(s.wheels[i].supportWorldZN, 101.0 * static_cast<double>(i + 1));
    check(test::advances > 0, "fixture never advanced");
}
void boundsParse() {
    const std::vector<std::vector<std::string_view>> invalid = {
        {"--step"}, {"--step", ""}, {"--step", "1junk"}, {"--step", "1e999"}, {"--step", "1e-999"}, {"--step", "nan"}, {"--step", "inf"}, {"--step", "0"}, {"--step", "-0.001"}, {"--step", "0.010001"}, {"--duration", "60.001"}, {"--duration", "0"}, {"--duration", "0.0005", "--throttle-at", "0"}, {"--duration", "60", "--step", "0.00001"}, {"--step", " 0.001"}, {"--step", "0.001 "}, {"--step", "0x1p-10"}, {"--step", "+"}, {"--step", "1e"}, {"--step", "."}, {"--nope", "1"}, {"position"}, {"--step=0.001"}, {"--step", "0.001", "--step", "0.001"}, {"--help", "--duration", "1"}, {"--output", ""}, {"--output"}, {"--output", "--step"}, {"--brake-at", "-0.5"}, {"--steer-at", "-2"}, {"--throttle-at", "6"}, {"--steer", "1.0001"}, {"--steer", "-1.0001"}, {"--throttle", "1.01"}, {"--brake", "-0.01"}, {"--duration", "1e999"}, {"--duration", "NaN"}, {"--duration", "-1"}};
    test::clearFixture();
    volatile std::sig_atomic_t signal = 0;
    for (const auto& args : invalid) {
        std::ostringstream out, err;
        check(runCli(args, out, err, signal) == 2, "invalid CLI must exit 2");
        check(out.str().empty() && test::modelCreations == 0, "invalid CLI created model/success output");
        check(!std::filesystem::exists("chrono_check.csv.partial"), "invalid CLI opened output");
    }
    auto checkDiagnostic = [&](std::span<const std::string_view> argv, const char* key) {
        std::ostringstream out, err;
        check(runCli(argv, out, err, signal) == 2, "diagnostic case must exit 2");
        check(err.str().find(key) != std::string::npos, "stderr must include option key");
    };
    checkDiagnostic(std::array<std::string_view, 2>{"--step", "nan"}, "--step");
    checkDiagnostic(std::array<std::string_view, 2>{"--step", "inf"}, "--step");
    checkDiagnostic(std::array<std::string_view, 2>{"--step", "0.001junk"}, "--step");
    checkDiagnostic(std::array<std::string_view, 2>{"--unknown", "1"}, "--unknown");
    checkDiagnostic(std::array<std::string_view, 1>{"--step"}, "--step");
    checkDiagnostic(std::array<std::string_view, 2>{"--step", "1e999"}, "--step");
    auto c = config();
    c.durationS = 0.95367431640625;
    c.stepS = 0.00000095367431640625;
    check(validateConfig(c).steps == 1000000, "exact maximum budget rejected");
    c = config();
    c.durationS = 0.0025;
    auto p = validateConfig(c);
    check(p.steps == 2, "tail plan");
    near(p.effectiveDurationS, 0.002);
    rejects([] { checkedTargetTime(1, std::numeric_limits<double>::denorm_min()); });
    rejects([] { checkedTargetTime(std::numeric_limits<double>::max(), std::numeric_limits<double>::max()); });
    const std::array<std::string_view, 2> plus{"--step", "+1e-3"};
    near(parseOptions(plus).config.stepS, 0.001);
    const std::array<std::string_view, 1> help{"--help"};
    std::ostringstream helpOut, helpErr;
    check(runCli(help, helpOut, helpErr, signal) == 0 && test::modelCreations == 0 &&
              helpOut.str().find("positive left") != std::string::npos && helpErr.str().empty(),
          "help must not create model");
    ChronoVehicleBackend invalidBackend;
    c = config();
    c.stepS = 0;
    rejects([&] { invalidBackend.initialize(c); });
    check(test::modelCreations == 0, "direct invalid configuration created model");
    c = config();
    c.schedule.throttleRampLengthS = 0;
    rejects([&] { validateConfig(c); });
    std::cout << "malformed_cases=" << invalid.size() << " model_creations=0 output_opens=0\n";
}
void acceptFail() {
    for (auto fault : {test::Fault::Advance, test::Fault::Sample, test::Fault::FourthWheel, test::Fault::NonFinite, test::Fault::Time, test::Fault::Quaternion, test::Fault::MissingTire}) {
        for (int accepted : {0, 3}) {
            test::clearFixture();
            ChronoVehicleBackend b;
            b.initialize(config());
            for (int i = 0; i < accepted; ++i)
                b.step();
            const auto previous = b.lastAccepted();
            const double time = b.timeS();
            test::fault = fault;
            rejects([&] { b.step(); });
            check(b.state() == BackendState::Failed && b.stepCount() == static_cast<std::size_t>(accepted), "failure publication/count");
            near(b.timeS(), time);
            if (!previous)
                check(!b.lastAccepted(), "invented accepted snapshot");
            else {
                const auto retained = *b.lastAccepted();
                check(retained.runId == previous->runId && retained.acceptedStep == previous->acceptedStep &&
                          retained.kinematics.velocityBodyMps == previous->kinematics.velocityBodyMps &&
                          retained.duBodyDtMps2 == previous->duBodyDtMps2 && retained.wheels[3].supportWorldZN == previous->wheels[3].supportWorldZN,
                      "failed candidate changed last accepted fields");
            }
            const auto calls = test::advances;
            rejects([&] { b.step(); });
            b.cancel();
            check(test::advances == calls && b.state() == BackendState::Failed, "failed backend advanced or lost reason");
            auto d = *b.diagnostic();
            check(!d.phase.empty() && !d.reason.empty() && d.attemptedStep == static_cast<std::size_t>(accepted + 1), "missing failure diagnostic");
            near(d.attemptedTimeS, time + 0.001);
        }
    }
    Kinematics invalid;
    const double nan = std::numeric_limits<double>::quiet_NaN();
    invalid.positionWorldM[2] = nan;
    rejects([&] { validateKinematics(invalid); });
    invalid = {};
    invalid.velocityWorldMps[1] = nan;
    rejects([&] { validateKinematics(invalid); });
    invalid = {};
    invalid.velocityBodyMps[0] = nan;
    rejects([&] { validateKinematics(invalid); });
    invalid = {};
    const double root = std::sqrt(0.5);
    invalid.quaternionBw = {root, 0, root, 0};
    rejects([&] { validateKinematics(invalid); });
}
void cancelReset() {
    test::clearFixture();
    ChronoVehicleBackend created;
    rejects([&] { created.reset(); });
    created.cancel();
    check(created.state() == BackendState::Cancelled, "created cancel");
    ChronoVehicleBackend b;
    b.initialize(config());
    b.cancel();
    b.cancel();
    rejects([&] { b.step(); });
    check(b.stepCount() == 0, "prestep cancel accepted a step");
    b.reset();
    check(b.state() == BackendState::Ready && b.initialState() && !b.lastAccepted(), "reset initial publication");
    auto first = b.step();
    b.step();
    b.step();
    b.cancel();
    const auto calls = test::advances;
    rejects([&] { b.step(); });
    check(calls == test::advances, "cancel advanced");
    b.reset();
    auto fresh = b.step();
    check(fresh.runId != first.runId && !fresh.duBodyDtMps2 && fresh.acceptedStep == 1, "reset identity/history");
    test::fault = test::Fault::Advance;
    rejects([&] { b.step(); });
    test::fault = test::Fault::None;
    b.reset();
    check(b.stepCount() == 0 && b.timeS() == 0 && !b.diagnostic(), "failed reset state leaked");
    for (std::size_t i = 0; i < validateConfig(config()).steps; ++i)
        b.step();
    rejects([&] { b.step(); });
    b.reset();
    check(!b.step().duBodyDtMps2, "completed reset derivative");
    const auto old = *b.lastAccepted();
    test::rebuildFailure = true;
    rejects([&] { b.reset(); });
    check(b.state() == BackendState::Failed && !b.lastAccepted() && !b.initialState() && b.stepCount() == 0 && b.timeS() == 0, "failed reset reused old run");
    check(b.diagnostic()->previousRunLastAccepted->runId == old.runId && b.diagnostic()->runId != old.runId, "old snapshot diagnostic identity");
    test::rebuildFailure = false;
    b.reset();
}
std::string read(const std::filesystem::path& path) {
    std::ifstream input(path);
    return {std::istreambuf_iterator<char>(input), {}};
}
void cliContract() {
    const auto directory = "fixture_outputs_" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count());
    std::filesystem::create_directory(directory);
    std::filesystem::current_path(directory);
    test::clearFixture();
    volatile std::sig_atomic_t signal = 0;
    auto run = [&](const std::string& name, OutputFault fault, int expected) {
        const std::string target = name + ".csv";
        const std::array<std::string_view, 6> args{"--duration", "0.0025", "--throttle-at", "0", "--output", target};
        std::ostringstream out, err;
        check(runCli(args, out, err, signal, fault) == expected, "CLI exit mismatch");
        std::ofstream exits("exits.log", std::ios::app);
        exits << "SDK_FREE_FIXTURE runCli --duration 0.0025 --throttle-at 0 --output " << target
              << " output_fault=" << static_cast<int>(fault) << " exit=" << expected << '\n';
        std::ofstream(name + ".stdout.log") << out.str();
        std::ofstream(name + ".stderr.log") << err.str();
        if (expected == 0) {
            check(std::filesystem::exists(target) && !std::filesystem::exists(target + ".partial"), "completion sealing");
            check(out.str().find("complete") != std::string::npos, "completion summary missing");
            const auto csv = read(target);
            check(csv.find("SDK_FREE_FIXTURE") != std::string::npos, "fixture identity missing");
            check(csv.find(",,0,0,") != std::string::npos, "first derivative not missing");
            std::istringstream lines(csv);
            std::string line;
            int rows = 0;
            while (std::getline(lines, line))
                if (!line.empty() && line[0] != '#' && line[0] != 'r') {
                    ++rows;
                    check(std::count(line.begin(), line.end(), ',') == 33, "CSV column count");
                }
            check(rows == 2, "tail should record exactly 2 steps");
        } else {
            check(!std::filesystem::exists(target), "failure created final target");
            check(out.str().find("complete") == std::string::npos && !err.str().empty(), "failure success-shaped");
            if (fault == OutputFault::Write)
                check(err.str().find("accepted_steps=1 recorded_steps=0") != std::string::npos, "accepted/recorded counts conflated");
        }
        return err.str();
    };
    run("tail", OutputFault::None, 0);
    run("repeat", OutputFault::None, 0);
    check(read("tail.csv") == read("repeat.csv"), "fixture repeat changed bytes");
    for (auto [name, fault] : {std::pair{"write", OutputFault::Write}, {"flush", OutputFault::Flush}, {"close", OutputFault::Close}, {"rename", OutputFault::Rename}}) {
        run(name, fault, 1);
        check(std::filesystem::exists(std::string(name) + ".csv.partial"), "partial missing");
    }
    run("nonexistent/out", OutputFault::None, 1);
    const auto before = read("tail.csv");
    const auto creations = test::modelCreations;
    const std::array<std::string_view, 2> existing{"--output", "tail.csv"};
    std::ostringstream out, err;
    check(runCli(existing, out, err, signal) == 2 && read("tail.csv") == before && creations == test::modelCreations, "existing output overwritten/initialized");
    const std::array<std::string_view, 2> partialExisting{"--output", "write.csv"};
    check(runCli(partialExisting, out, err, signal) == 2, "existing partial overwritten");
    {
        const std::filesystem::path sentinel = "f3-sentinel.partial";
        std::ofstream writer(sentinel);
        writer << "KEEP-ME";
        writer.close();
        bool rejected = false;
        try {
            ExclusivePartial second(sentinel);
        } catch (const std::exception&) {
            rejected = true;
        }
        check(rejected, "exclusive .partial creation must fail on existing path");
        check(read(sentinel) == "KEEP-ME", "existing .partial sentinel was truncated/overwritten");
    }
    signal = 1;
    run("cancel_before", OutputFault::None, 130);
    signal = 0;
    test::interruptDuringStep = &signal;
    auto diagnostic = run("cancel_during", OutputFault::None, 130);
    check(diagnostic.find("accepted_steps=1 recorded_steps=1") != std::string::npos, "cancel boundary incorrect");
    test::interruptDuringStep = nullptr;
    signal = 0;
    test::fault = test::Fault::FourthWheel;
    run("backend_failure", OutputFault::None, 1);
    test::fault = test::Fault::None;
    test::rebuildFailure = true;
    run("initialize_failure", OutputFault::None, 1);
}
} // namespace
int main(int argc, char** argv) {
    try {
        check(argc == 2, "test case required");
        std::string name = argv[1];
        if (name == "derivative")
            derivative();
        else if (name == "inputs")
            inputs();
        else if (name == "force_world")
            forceWorld();
        else if (name == "bounds_parse")
            boundsParse();
        else if (name == "accept_fail")
            acceptFail();
        else if (name == "cancel_reset")
            cancelReset();
        else if (name == "cli")
            cliContract();
        else
            throw std::runtime_error("unknown test");
        std::cout << "PASS SDK-free contract/fixture only: " << name << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
