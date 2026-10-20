#include "fixture_model.hpp"
#include "offline_cli.hpp"
#include "causal_csv.hpp"
#include <cmath>
#include <algorithm>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <numbers>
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
    test::clearFixture();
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
    const auto golden = diagnoseTireReport({7, -11, 1234}, {1, 2, 0}, {3, 4, 5}, {});
    near(golden.supportWorldZN, 1234);
    check(golden.tireMomentAboutRefWorldNm == Vector3{2471, -1230, -20}, "S4 literal golden moment");
    check(diagnoseTireReport({7, -11, 1234}, {1, 2, 0}, {3, 4, 5}, {1, -1, 2}).tireMomentAboutRefWorldNm == Vector3{3683, -10, -16}, "S4 nonzero REF");
    check(diagnoseTireReport({7, -11, 1234}, {1, 2, 0}, {3, 4, 5}, {1, 2, 0}).tireMomentAboutRefWorldNm == Vector3{3, 4, 5}, "S4 coincident reference");
    near(diagnoseTireReport({}, {}, {}, {}).supportWorldZN, 0);
    check(diagnoseTireReport({}, {1000, 1000, 1000}, {}, {}).tireMomentAboutRefWorldNm == Vector3{}, "report P is not the wheel-center domain guard");
    near(diagnoseTireReport({0, 0, -3}, {}, {}, {}).supportWorldZN, -3);
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
        for (int channel = 0; channel < 4; ++channel) {
            for (int axis = 0; axis < 3; ++axis) {
                std::array<Vector3, 4> report{};
                report[channel][axis] = bad;
                rejects([&] { diagnoseTireReport(report[0], report[1], report[2], report[3]); });
            }
        }
        for (int axis = 0; axis < 3; ++axis) {
            Vector3 point{};
            point[axis] = bad;
            rejects([&] { validateWheelPoint(point); });
        }
    }
    const double huge = std::numeric_limits<double>::max();
    rejects([&] { diagnoseTireReport({}, {huge, 0, 0}, {}, {-huge, 0, 0}); });
    rejects([&] { diagnoseTireReport({0, 0, 2}, {0, huge, 0}, {}, {}); });
    for (Vector3 point : {Vector3{200, 0, 0}, Vector3{-200, 0, 0}, Vector3{0, 40, 0}, Vector3{0, -40, 0}, Vector3{201, 0, 0}, Vector3{-201, 0, 0}, Vector3{0, 41, 0}, Vector3{0, -41, 0}})
        rejects([&] { validateWheelPoint(point); });
    for (Vector3 point : {Vector3{199, 39, 0}, Vector3{-199, -39, 0}, Vector3{0, 20, 0}})
        validateWheelPoint(point);
    test::clearFixture();
    ChronoVehicleBackend b;
    b.initialize(config());
    auto s = b.step();
    for (std::size_t i = 0; i < 4; ++i)
        near(s.wheels[i].supportWorldZN, 101.0 * static_cast<double>(i + 1));
    check(test::advances > 0, "fixture never advanced");
    for (auto q : {std::array<double, 4>{1, 0, 0, 0}, std::array<double, 4>{0.5, 0.5, 0.5, 0.5}}) {
        test::clearFixture();
        test::bodyQuaternion = q;
        test::zeroVelocity = true;
        test::refPositionWorldM = {};
        test::reports[0] = {{7, -11, 1234}, {1, 2, 0}, {3, 4, 5}};
        ChronoVehicleBackend rotated;
        rotated.initialize(config());
        const auto observed = rotated.step();
        check(observed.wheels[0].tireMomentAboutRefWorldNm == Vector3{2471, -1230, -20}, "world report rotated with body");
        check(rotated.lastAccepted()->wheels[0].tireMomentAboutRefWorldNm == Vector3{2471, -1230, -20}, "S4 lastAccepted literal golden moment");
        near(observed.wheels[0].supportWorldZN, 1234);
    }
}
void causalVerifierTests() {
    std::array<test::CausalRun, 3> runs;
    double previous = 0;
    for (std::size_t step = 0; step < 6000; ++step) {
        const double time = previous + 0.001;
        for (std::size_t i = 0; i < runs.size(); ++i) {
            auto& run = runs[i];
            run.header = "SYNTHETIC_VALIDATOR_UNIT_NOT_CHRONO";
            run.metadata = {"synthetic_same_candidate"};
            constexpr std::array<double, 3> metadataRequest{0, 0.05, -0.05};
            run.steeringMetadata = metadataRequest[i];
            test::CausalRow row{};
            row[0] = 1;
            row[1] = static_cast<double>(step + 1);
            row[2] = time;
            row[14] = 1;
            row[19] = step == 0 ? 0 : 1;
            row[20] = previous;
            row[24] = previous;
            row[25] = time;
            row[34] = -0.03;
            row[35] = 0.03;
            if (previous >= 3) {
                constexpr std::array<double, 3> request{0, 0.05, -0.05};
                constexpr std::array<double, 3> response{0, 0.02, -0.02};
                row[23] = request[i];
                row[34] += response[i];
                row[35] += response[i];
            }
            run.rows.push_back(row);
        }
        previous = time;
    }
    std::ostringstream valid;
    test::validatePairedAngles(runs, valid);
    check(valid.str().find("paired_causal_direction=PASS") != std::string::npos, "synthetic validator positive control");
    auto bad = runs;
    bad[1].rows.back()[34] = runs[0].rows.back()[34];
    rejects([&] { test::validatePairedAngles(bad, valid); });
    bad = runs;
    bad[2].rows.back()[35] = runs[0].rows.back()[35] + 0.02;
    rejects([&] { test::validatePairedAngles(bad, valid); });
    bad = runs;
    bad[1].rows[100][34] += 1e-4;
    rejects([&] { test::validatePairedAngles(bad, valid); });
    bad = runs;
    bad[1].metadata = {"different_candidate"};
    rejects([&] { test::validatePairedAngles(bad, valid); });
    bad = runs;
    bad[1].rows.back()[2] += 0.001;
    rejects([&] { test::validatePairedAngles(bad, valid); });
    bad = runs;
    bad[1].rows[5500][34] = 1.56;
    bad[1].rows[5501][34] = -1.56;
    rejects([&] { test::validatePairedAngles(bad, valid); });
    bad = runs;
    bad[1].rows.back()[34] = runs[0].rows.back()[34] + std::numbers::pi / 2;
    rejects([&] { test::validatePairedAngles(bad, valid); });
    bad = runs;
    bad[2].rows.back()[23] = 0;
    rejects([&] { test::validatePairedAngles(bad, valid); });
}
void wheelAngles() {
    causalVerifierTests();
    for (double angle : {0.0, 0.2, -0.3, 2.0}) {
        const Vector3 axis{-std::sin(angle), std::cos(angle), 0};
        const double expected = angle == 2 ? 2 - std::numbers::pi : angle;
        near(roadWheelAngleBodyRad(axis), expected);
        near(roadWheelAngleBodyRad({-axis[0], -axis[1], 0}), expected);
    }
    near(roadWheelAngleBodyRad({-1, 0, 0}), -std::numbers::pi / 2);
    near(roadWheelAngleBodyRad({1, 0, 0}), -std::numbers::pi / 2);
    for (Vector3 axis : {Vector3{0, 0, 1}, Vector3{1e-12, 0, 1}, Vector3{0, 5e-13, 1}})
        rejects([&] { roadWheelAngleBodyRad(axis); });
    for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()})
        for (int i = 0; i < 3; ++i) {
            Vector3 axis{0, 1, 0};
            axis[i] = bad;
            rejects([&] { roadWheelAngleBodyRad(axis); });
        }
    test::clearFixture();
    test::zeroVelocity = true;
    test::reports = {};
    auto c = config();
    c.schedule.steerStartS = 0;
    c.schedule.steeringNormalized = 0.5;
    ChronoVehicleBackend b;
    b.initialize(c);
    auto s = b.step();
    near(s.frontWheelAngleBodyRad[0], 0.2);
    near(s.frontWheelAngleBodyRad[1], -0.3);
    near(s.inputs.steeringNormalized, 0.5);
    for (const auto& wheel : s.wheels)
        near(wheel.supportWorldZN, 0);
    for (double bad : {-2.0, std::numbers::pi / 2, std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
        s.frontWheelAngleBodyRad[0] = bad;
        rejects([&] { validateCandidate(s, 0, s.timeS); });
    }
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
    for (auto fault : {test::Fault::Advance, test::Fault::Sample, test::Fault::FourthWheel, test::Fault::NonFinite, test::Fault::Time, test::Fault::Quaternion, test::Fault::MissingTire, test::Fault::FrontQuaternion, test::Fault::FrontProjection, test::Fault::ReportOverflow, test::Fault::CandidateAngle, test::Fault::CandidateMoment}) {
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
                check(retained.frontWheelAngleBodyRad == previous->frontWheelAngleBodyRad, "failed wheel angles published");
                for (std::size_t i = 0; i < 4; ++i)
                    check(retained.wheels[i].tireMomentAboutRefWorldNm == previous->wheels[i].tireMomentAboutRefWorldNm, "failed wheel moment published");
            }
            const auto calls = test::advances;
            rejects([&] { b.step(); });
            b.cancel();
            check(test::advances == calls && b.state() == BackendState::Failed, "failed backend advanced or lost reason");
            auto d = *b.diagnostic();
            check(!d.phase.empty() && !d.reason.empty() && d.attemptedStep == static_cast<std::size_t>(accepted + 1), "missing failure diagnostic");
            near(d.attemptedTimeS, time + 0.001);
            test::fault = test::Fault::None;
            b.reset();
            const auto fresh = b.step();
            check(fresh.runId != d.runId && !fresh.duBodyDtMps2, "reset after channel failure");
            near(fresh.frontWheelAngleBodyRad[0], 0.2);
            check(fresh.wheels[0].tireMomentAboutRefWorldNm == Vector3{-199, 206, 5}, "reset did not reread report");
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
std::vector<std::string> cells(const std::string& line) {
    std::istringstream input(line);
    std::vector<std::string> result;
    std::string cell;
    while (std::getline(input, cell, ','))
        result.push_back(cell);
    return result;
}
const std::string expectedHeader = "run_id,accepted_step,time_s,pos_world_x_m,pos_world_y_m,pos_world_z_m,vel_world_x_mps,vel_world_y_mps,vel_world_z_mps,vel_body_x_mps,vel_body_y_mps,vel_body_z_mps,speed_norm_mps,yaw_rad,q_bw_w,q_bw_x,q_bw_y,q_bw_z,du_body_dt_mps2,du_body_dt_available,input_eval_time_s,throttle,brake,steering_normalized,force_kinematics_time_s,force_report_time_s,axle_speed_fl_radps,axle_speed_fr_radps,axle_speed_rl_radps,axle_speed_rr_radps,support_world_z_fl_N,support_world_z_fr_N,support_world_z_rl_N,support_world_z_rr_N,road_wheel_angle_fl_rad,road_wheel_angle_fr_rad,tire_moment_ref_world_x_fl_Nm,tire_moment_ref_world_y_fl_Nm,tire_moment_ref_world_z_fl_Nm,tire_moment_ref_world_x_fr_Nm,tire_moment_ref_world_y_fr_Nm,tire_moment_ref_world_z_fr_Nm,tire_moment_ref_world_x_rl_Nm,tire_moment_ref_world_y_rl_Nm,tire_moment_ref_world_z_rl_Nm,tire_moment_ref_world_x_rr_Nm,tire_moment_ref_world_y_rr_Nm,tire_moment_ref_world_z_rr_Nm";
std::vector<std::vector<std::string>> csvRows(const std::string& csv) {
    std::istringstream input(csv);
    std::string line;
    std::vector<std::vector<std::string>> rows;
    bool headerFound = false;
    while (std::getline(input, line)) {
        if (line.empty() || line[0] == '#')
            continue;
        if (!headerFound) {
            check(line == expectedHeader, "exact schema3 names/units/wheel/XYZ order");
            headerFound = true;
            continue;
        }
        auto row = cells(line);
        check(row.size() == 48, "schema3 must have exactly 48 columns");
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (i == 18 && rows.empty()) {
                check(row[i].empty() && row[19] == "0", "first derivative availability");
                continue;
            }
            std::size_t consumed = 0;
            const double value = std::stod(row[i], &consumed);
            check(consumed == row[i].size() && std::isfinite(value), "required CSV cell not finite numeric");
        }
        near(std::stod(row[24]), std::stod(row[20]));
        near(std::stod(row[25]), std::stod(row[2]));
        near(std::stod(row[34]), 0.2);
        near(std::stod(row[35]), -0.3);
        near(std::stod(row[23]), 0.5);
        rows.push_back(std::move(row));
    }
    check(headerFound, "CSV header missing");
    return rows;
}
void cliContract() {
    const auto directory = "fixture_outputs_" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count());
    std::filesystem::create_directory(directory);
    std::filesystem::current_path(directory);
    test::clearFixture();
    volatile std::sig_atomic_t signal = 0;
    auto run = [&](const std::string& name, OutputFault fault, int expected) {
        const std::string target = name + ".csv";
        const std::array<std::string_view, 10> args{"--duration", "0.0025", "--throttle-at", "0", "--steer-at", "0", "--steer", "0.5", "--output", target};
        std::ostringstream out, err;
        check(runCli(args, out, err, signal, fault) == expected, "CLI exit mismatch");
        std::ofstream exits("exits.log", std::ios::app);
        exits << "SDK_FREE_FIXTURE runCli --duration 0.0025 --throttle-at 0 --steer-at 0 --steer 0.5 --output " << target
              << " output_fault=" << static_cast<int>(fault) << " exit=" << expected << '\n';
        std::ofstream(name + ".stdout.log") << out.str();
        std::ofstream(name + ".stderr.log") << err.str();
        if (expected == 0) {
            check(std::filesystem::exists(target) && !std::filesystem::exists(target + ".partial"), "completion sealing");
            check(out.str().find("complete") != std::string::npos, "completion summary missing");
            const auto csv = read(target);
            check(csv.find("SDK_FREE_FIXTURE") != std::string::npos, "fixture identity missing");
            check(csv.find("chrono_offline_contract=3") != std::string::npos &&
                      csv.find("patch_m=400x80; patch_open_xy_m=(-200,200)x(-40,40)") != std::string::npos &&
                      csv.find("terrain_provenance=assumed; terrain_guard=wheel_center_projection_open_xy") != std::string::npos &&
                      csv.find("road_wheel_angle_source=wheel_state_rot_local_Y") != std::string::npos &&
                      csv.find("tire_moment_role=diagnostic_only") != std::string::npos,
                  "schema3 metadata");
            check(csv.find(",,0,0,") != std::string::npos, "first derivative not missing");
            std::istringstream lines(csv);
            std::string line;
            int rows = 0;
            while (std::getline(lines, line))
                if (!line.empty() && line[0] != '#' && line[0] != 'r') {
                    ++rows;
                    check(std::count(line.begin(), line.end(), ',') == 47, "CSV column count");
                }
            check(rows == 2, "tail should record exactly 2 steps");
            const auto parsed = csvRows(csv);
            check(parsed.size() == 2, "schema3 parsed rows");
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
    const std::array<Vector3, 4> normalMoments{{{-199, 206, 5}, {-401, 408, 5}, {-603, 610, 5}, {-805, 812, 5}}};
    for (const auto& row : csvRows(read("tail.csv")))
        for (std::size_t i = 0; i < 4; ++i) {
            near(std::stod(row[30 + i]), 101.0 * static_cast<double>(i + 1));
            for (std::size_t axis = 0; axis < 3; ++axis)
                near(std::stod(row[36 + 3 * i + axis]), normalMoments[i][axis]);
        }
    test::refPositionWorldM = {};
    test::zeroVelocity = true;
    test::reports = {{{{7, -11, 1234}, {1, 2, 0}, {3, 4, 5}},
                      {{2, 3, 202}, {-1, 1, 2}, {11, 12, 13}},
                      {{-5, 4, 303}, {2, -1, 3}, {-2, 7, 9}},
                      {{6, -7, 404}, {-2, -3, 1}, {8, -9, 10}}}};
    run("s4_golden", OutputFault::None, 0);
    const std::array<Vector3, 4> goldenMoments{{{2471, -1230, -20}, {207, 218, 8}, {-317, -614, 12}, {-1197, 805, 42}}};
    for (const auto& row : csvRows(read("s4_golden.csv"))) {
        near(std::stod(row[3]), 0);
        near(std::stod(row[4]), 0);
        near(std::stod(row[5]), 0);
        near(std::stod(row[30]), 1234);
        for (std::size_t i = 0; i < 4; ++i)
            for (std::size_t axis = 0; axis < 3; ++axis)
                near(std::stod(row[36 + 3 * i + axis]), goldenMoments[i][axis]);
    }
    test::reports = {};
    run("zero_report_angles", OutputFault::None, 0);
    for (const auto& row : csvRows(read("zero_report_angles.csv"))) {
        near(std::stod(row[12]), 0);
        for (std::size_t i = 30; i < 34; ++i)
            near(std::stod(row[i]), 0);
    }
    test::clearFixture();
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
        std::ofstream("seal-source.partial") << "SOURCE";
        std::ofstream("seal-target.csv") << "TARGET";
        check(!moveNoReplace("seal-source.partial", "seal-target.csv") &&
                  read("seal-source.partial") == "SOURCE" && read("seal-target.csv") == "TARGET",
              "non-replacing seal changed bytes");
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
    for (auto fault : {test::Fault::FrontQuaternion, test::Fault::FrontProjection, test::Fault::NonFinite, test::Fault::ReportOverflow, test::Fault::CandidateAngle, test::Fault::CandidateMoment}) {
        for (std::size_t accepted : {0U, 3U}) {
            test::clearFixture();
            test::fault = fault;
            test::faultAfterSteps = accepted;
            const auto name = "channel_failure_" + std::to_string(static_cast<int>(fault)) + "_" + std::to_string(accepted);
            const auto target = name + ".csv";
            const std::array<std::string_view, 10> args{"--duration", "0.006", "--throttle-at", "0", "--steer-at", "0", "--steer", "0.5", "--output", target};
            std::ostringstream failureOut, failureErr;
            const int result = runCli(args, failureOut, failureErr, signal);
            std::ofstream(name + ".stdout.log") << failureOut.str();
            std::ofstream(name + ".stderr.log") << failureErr.str();
            std::ofstream("exits.log", std::ios::app) << name << " exit=" << result << '\n';
            check(result == 1 && failureOut.str().empty() && !std::filesystem::exists(target), "failed channel completion published");
            check(csvRows(read(target + ".partial")).size() == accepted, "failed candidate wrote a CSV row");
            check(failureErr.str().find("accepted_steps=" + std::to_string(accepted) + " recorded_steps=" + std::to_string(accepted)) != std::string::npos, "failed channel counters");
        }
    }
    test::clearFixture();
    test::rebuildFailure = true;
    run("initialize_failure", OutputFault::None, 1);
}
} // namespace
int main(int argc, char** argv) {
    try {
        if (argc == 6 && std::string_view(argv[1]) == "causal_csv") {
            const std::array<test::CausalRun, 3> runs{test::readCausalCsv(argv[2]), test::readCausalCsv(argv[3]), test::readCausalCsv(argv[4])};
            test::validatePairedAngles(runs, std::cout);
            test::validateHalfSteering(test::readCausalCsv(argv[5]), std::cout);
            return 0;
        }
        check(argc == 2, "test case required");
        std::string name = argv[1];
        if (name == "derivative")
            derivative();
        else if (name == "inputs")
            inputs();
        else if (name == "force_world")
            forceWorld();
        else if (name == "wheel_angles")
            wheelAngles();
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
