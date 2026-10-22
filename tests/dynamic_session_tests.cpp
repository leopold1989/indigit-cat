#include "dynamic_config.hpp"
#include "vehicle/dynamic_recording.hpp"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <new>

namespace {
namespace app = vehicle::app;
namespace io = vehicle::dynamic_io;
namespace fs = std::filesystem;
using vehicle::RunStatus;
void check(bool b, const char* text) {
    if (!b)
        throw std::runtime_error(text);
}
template <class F>
void rejects(F f) {
    try {
        f();
    } catch (const std::exception&) {
        return;
    }
    throw std::runtime_error("Expected explicit rejection");
}
std::string read(const fs::path& p) {
    std::ifstream f(p, std::ios::binary);
    check(bool(f), "Cannot read test artifact");
    return {(std::istreambuf_iterator<char>(f)), {}};
}
void write(const fs::path& p, const std::string& bytes) {
    std::ofstream f(p, std::ios::binary);
    f.exceptions(std::ios::failbit | std::ios::badbit);
    f << bytes;
    f.close();
}
fs::path fixture(bool d2 = false) {
    return fs::path(VEHICLE_DYNAMIC_DATA) / (d2 ? "dynamic-d2.json" : "dynamic-d1.json");
}
const vehicle::DynamicFuelAvailable& fuel(const vehicle::ExtendedSnapshot& s) {
    return *std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(s.fuel);
}
fs::path scratch(const std::string& name) {
    auto dir = fs::temp_directory_path() / ("vehicle-dynamic-session-" + name);
    fs::remove_all(dir); // Exclusively test-owned selector directory.
    fs::create_directories(dir);
    return dir;
}
void finish(app::DynamicInteractiveSession& s) {
    while (s.state().snapshot.motion.status != RunStatus::Completed) {
        check(s.state().snapshot.motion.status != RunStatus::Failed, "Session failed while finishing");
        s.step();
    }
}
void lifecycle() {
    app::DynamicInteractiveSession s(app::prepareDynamic(fixture()), 60002);
    const auto t0 = s.state();
    check(t0.snapshot.motion.status == RunStatus::Ready && t0.recordedSamples == 1 &&
              fuel(t0.snapshot).generation == 0 && fuel(t0.snapshot).consumedFuelKg == 0,
          "t0");
    for (int i = 0; i < 200; ++i)
        check(&fuel(s.state().snapshot) == &fuel(t0.snapshot) &&
                  fuel(s.state().snapshot).stageEvaluations == fuel(t0.snapshot).stageEvaluations,
              "Display reads reran/recreated domain");
    rejects([&] { s.exportCompleted(scratch("early") / "ready.csv"); });
    s.start();
    s.pause();
    check(&fuel(s.state().snapshot) == &fuel(t0.snapshot), "Start/pause evaluated physics");
    s.step();
    const auto step = s.state();
    check(step.snapshot.motion.status == RunStatus::Paused &&
              step.lastAccepted.motion.status == RunStatus::Running &&
              step.lastRecorded->motion.status == RunStatus::Running &&
              fuel(step.snapshot).generation == 1 && step.recordedSamples == 2,
          "True accepted manual status");
    rejects([&] { s.exportCompleted(scratch("paused") / "paused.csv"); });
    s.start();
    rejects([&] { s.reset(); });
    s.pause();
    s.reset();
    check(s.state().snapshot.motion.timeS == 0 && s.state().recordedSamples == 1 &&
              fuel(s.state().snapshot).consumedFuelKg == 0,
          "Reset timeline");
    rejects([&] { app::DynamicInteractiveSession zero(app::prepareDynamic(fixture()), 0); });
}
void mixed(bool d2) {
    const auto dir = scratch(d2 ? "mixed-d2" : "mixed-d1");
    app::DynamicInteractiveSession s(app::prepareDynamic(fixture(d2)), 60002);
    const auto config = fuel(s.state().snapshot).configuration;
    while (s.state().snapshot.motion.status != RunStatus::Completed) {
        const auto g = fuel(s.state().snapshot).generation;
        if (g % 3 == 0) {
            s.start();
            s.pause();
        } else if (g % 3 == 1)
            s.start();
        s.step();
        const auto state = s.state();
        const auto& a = fuel(state.lastAccepted);
        const auto& p = a.endpoint.mechanical;
        check(a.configuration == config, "Recreated frozen domain on display/step");
        check(std::abs(p.shaftPowerW - p.shaftTorqueNm * p.shaftOmegaRadS) /
                      std::max(1.0, std::abs(p.shaftPowerW)) <=
                  1e-10,
              "Actual shaft P=T omega");
        check(std::abs(p.rearPowerW - p.rearTorqueNm * p.query.actualRearWheelOmegaRadS.value) /
                          std::max(1.0, std::abs(p.rearPowerW)) <=
                      1e-10 &&
                  p.frontTransmissionTorqueNm == 0,
              "Rear/front ports");
        if (state.snapshot.motion.status == RunStatus::Running)
            s.pause();
    }
    const auto before = s.state();
    const auto out = dir / "desktop.csv";
    s.exportCompleted(out);
    const auto after = s.state();
    check(&fuel(before.snapshot) == &fuel(after.snapshot) &&
              fuel(before.snapshot).stageEvaluations == fuel(after.snapshot).stageEvaluations &&
              before.recordedSamples == after.recordedSamples,
          "Export evaluated/replaced solver");
    const auto replay = app::replayDynamic(app::manifestPathFor(out));
    check(replay.passed && replay.structureMatches && replay.maxNormalizedDifference <= app::replayTolerance &&
              replay.rows == before.recordedSamples,
          "Mixed schedule discrete/numerical replay");
    const auto& f = std::get<vehicle::fuel::AvailableFuel>(fuel(after.snapshot).endpoint.fuel);
    check(!d2 || (f.branch == vehicle::fuel::Branch::ExplicitDfco && f.fuelRateKgS == 0 &&
                  fuel(after.snapshot).consumedFuelKg == 0),
          "DFCO available zero");
}
void frozen_reset() {
    const auto dir = scratch("frozen");
    const auto source = dir / fs::path(u8"任意 文件.json");
    const auto bytes = read(fixture());
    write(source, bytes);
    auto p = app::prepareDynamic(source);
    const auto originalHash = p.identity().rawSha256;
    auto changed = io::parse(bytes);
    changed.object["configurationId"] = io::Json::string("changed-id");
    write(source, io::compact(changed));
    app::DynamicInteractiveSession s(std::move(p), 60002);
    const auto frozen = fuel(s.state().snapshot).configuration;
    s.step();
    s.reset();
    check(fuel(s.state().snapshot).configuration == frozen && s.identity().rawSha256 == originalHash, "Reset reread/rebuilt config");
    write(source, "{}");
    finish(s);
    const auto output = dir / "frozen.csv";
    s.exportCompleted(output); // Existing frozen journal can be sealed, original still required by replay.
    rejects([&] { app::replayDynamic(app::manifestPathFor(output)); });
    write(source, bytes);
    check(app::replayDynamic(app::manifestPathFor(output)).passed, "Restored exact raw input cannot replay");
}
void capacity() {
    app::DynamicInteractiveSession s(app::prepareDynamic(fixture()), 2);
    s.step();
    s.step();
    const auto state = s.state();
    check(state.snapshot.motion.status == RunStatus::Failed && state.recordingFailed && !state.recordingComplete &&
              fuel(state.lastAccepted).generation == 2 && fuel(*state.lastRecorded).generation == 1 &&
              fuel(state.snapshot).consumedFuelKg == fuel(state.lastAccepted).consumedFuelKg &&
              state.recordedSamples == 2 && !state.diagnostic.empty(),
          "Full journal dropped/rolled back accepted step");
    rejects([&] { s.step(); });
    rejects([&] { s.start(); });
    rejects([&] { s.exportCompleted(scratch("failed") / "failed.csv"); });
    s.reset();
    check(s.state().snapshot.motion.status == RunStatus::Ready && s.state().recordedSamples == 1, "Capacity reset");
    app::DynamicInteractiveSession terminal(app::prepareDynamic(fixture()), 150);
    for (int i = 0; i < 150; ++i)
        terminal.step();
    const auto stopped = terminal.state();
    check(stopped.snapshot.motion.status == RunStatus::Failed && stopped.recordingFailed &&
              !stopped.recordingComplete && stopped.lastAccepted.motion.status == RunStatus::Completed &&
              fuel(stopped.lastAccepted).generation == 150 && fuel(*stopped.lastRecorded).generation == 149,
          "Terminal accepted solver step hid recording failure as Completed");
    rejects([&] { terminal.exportCompleted(scratch("terminal-capacity") / "failed.csv"); });
}
void allocation_failure() {
    rejects([&] {
        app::DynamicInteractiveSession s(app::prepareDynamic(fixture()), 60002,
                                         [](std::uint64_t) { throw std::bad_alloc(); });
    });
    app::DynamicInteractiveSession s(app::prepareDynamic(fixture()), 60002,
                                     [](std::uint64_t g) { if (g == 2) throw std::bad_alloc(); });
    s.step();
    s.step();
    const auto state = s.state();
    check(state.recordingFailed && state.snapshot.motion.status == RunStatus::Failed &&
              fuel(state.lastAccepted).generation == 2 && fuel(*state.lastRecorded).generation == 1,
          "Allocation failure success/rollback");
    rejects([&] { s.exportCompleted(scratch("allocation") / "failed.csv"); });
}
void solver_failure() {
    const auto dir = scratch("solver-failure");
    auto j = io::parse(read(fixture()));
    j.object["inventory"].object["fuelKg"] = io::Json::number(1e-15);
    const auto input = dir / "insufficient.json";
    write(input, io::compact(j));
    app::DynamicInteractiveSession s(app::prepareDynamic(input), 60002);
    const auto initial = s.state();
    s.step();
    const auto failed = s.state();
    check(failed.snapshot.motion.status == RunStatus::Failed && !failed.recordingComplete &&
              !failed.recordingFailed && failed.recordedSamples == 1 && !failed.diagnostic.empty() &&
              &fuel(failed.snapshot) == &fuel(initial.snapshot) &&
              fuel(failed.lastAccepted).generation == 0 && fuel(*failed.lastRecorded).generation == 0,
          "Solver failure produced fallback/accepted fuel or a success record");
    rejects([&] { s.exportCompleted(dir / "failed.csv"); });
    s.reset();
    check(s.state().snapshot.motion.status == RunStatus::Ready && s.state().recordedSamples == 1,
          "Solver Failed reset did not preserve frozen inputs");
    // Actual contact exit after accepted fuel/energy, not an inventory proxy.
    auto contactJson = io::parse(read(fixture()));
    auto& chassis = contactJson.object["chassis"].object;
    chassis["cgHeightM"] = io::Json::number(.4);
    chassis["steerAngleRad"] = io::Json::number(.8);
    for (const char* key : {"frontCorneringStiffnessNPerRad", "rearCorneringStiffnessNPerRad"})
        chassis["lateralAssumed"].object[key] = io::Json::number(1e6);
    contactJson.object["initial"].object["lateral"].object["lateralVelocityMps"] = io::Json::number(3.2);
    const auto contactInput = dir / "contact.json";
    write(contactInput, io::compact(contactJson));
    app::DynamicInteractiveSession contact(app::prepareDynamic(contactInput), 151);
    contact.start();
    for (int i = 0; i < 3; ++i)
        contact.step();
    const auto before = contact.state();
    check(before.recordedSamples == 4 && fuel(before.snapshot).consumedFuelKg > 0,
          "Contact fixture must have an accepted nonzero journal/stock delta");
    contact.step();
    const auto after = contact.state();
    check(after.snapshot.motion.status == RunStatus::Failed && !after.recordingComplete && !after.recordingFailed &&
              after.diagnostic.find("NonPositiveWheelLoad") != std::string::npos && after.diagnostic.find("RK4 k4") != std::string::npos,
          "Contact failure phase/lifecycle must be exact");
    check(after.recordedSamples == before.recordedSamples &&
              &fuel(after.snapshot) == &fuel(before.snapshot) &&
              &fuel(after.lastAccepted) == &fuel(before.lastAccepted) &&
              &fuel(*after.lastRecorded) == &fuel(*before.lastRecorded) &&
              after.snapshot.motion.timeS == before.snapshot.motion.timeS &&
              after.snapshot.motion.positionM == before.snapshot.motion.positionM &&
              after.snapshot.motion.speedMps == before.snapshot.motion.speedMps &&
              after.snapshot.internalSubsteps == before.snapshot.internalSubsteps &&
              after.snapshot.mechanicalEnergyResidualJ == before.snapshot.mechanicalEnergyResidualJ &&
              after.snapshot.thermalEnergyResidualJ == before.snapshot.thermalEnergyResidualJ,
          "Contact failure changed accepted journal/time/motion/energy/fuel pointer");
    for (std::size_t a = 0; a < 2; ++a)
        check(after.snapshot.axles[a].normalForceN == before.snapshot.axles[a].normalForceN &&
                  after.snapshot.axles[a].leftNormalForceN == before.snapshot.axles[a].leftNormalForceN &&
                  after.snapshot.axles[a].rightNormalForceN == before.snapshot.axles[a].rightNormalForceN,
              "Contact failure published candidate wheel loads");
    const auto rejectedExport = dir / "contact-failed.csv";
    rejects([&] { contact.exportCompleted(rejectedExport); });
    check(!fs::exists(rejectedExport) && !fs::exists(app::manifestPathFor(rejectedExport)), "Failed contact journal exported success");
    contact.reset();
    check(contact.state().recordedSamples == 1 && fuel(contact.state().snapshot).generation == 0,
          "Contact reset must atomically restore frozen initial journal");
}
void entry_compat() {
    const auto dir = scratch("entry");
    auto cli = app::prepareDynamic(fixture());
    const auto cliOut = dir / "cli.csv";
    app::runDynamicToCsv(cli, cliOut);
    const auto cliBytes = read(cliOut);
    check(cliBytes.substr(0, cliBytes.find('\n')).find("entry_point") == std::string::npos, "Old CLI descriptor changed");
    check(app::replayDynamic(app::manifestPathFor(cliOut)).passed, "Old CLI schema3 replay");
    app::DynamicInteractiveSession s(app::prepareDynamic(fixture()), 60002);
    finish(s);
    const auto desktop = dir / "desktop.csv";
    s.exportCompleted(desktop);
    auto manifest = io::parse(read(app::manifestPathFor(desktop)));
    check(manifest.at("entry_point").str() == "desktop" && manifest.object.size() ==
                                                               io::parse(read(app::manifestPathFor(cliOut))).object.size(),
          "Schema3 keys expanded");
    check(!manifest.object.contains("events") && !manifest.object.contains("stop_after_steps"), "Forbidden metadata");
    auto descriptor = read(desktop).substr(0, read(desktop).find('\n'));
    check(descriptor.find("\"entry_point\":\"desktop\"") != std::string::npos, "Desktop descriptor identity missing");
    const auto desktopBytes = read(desktop);
    check(desktopBytes.substr(desktopBytes.find('\n')) == cliBytes.substr(cliBytes.find('\n')),
          "Desktop accepted rows differ from unchanged CLI bytes");
    auto original = read(app::manifestPathFor(desktop));
    manifest.object["entry_point"] = io::Json::string("cli");
    write(app::manifestPathFor(desktop), io::compact(manifest));
    const auto tampered = app::replayDynamic(app::manifestPathFor(desktop));
    check(!tampered.passed && !tampered.structureMatches, "Known entry tamper replayed");
    manifest.object["entry_point"] = io::Json::string("unknown");
    write(app::manifestPathFor(desktop), io::compact(manifest));
    rejects([&] { app::replayDynamic(app::manifestPathFor(desktop)); });
    write(app::manifestPathFor(desktop), original);
    check(app::replayDynamic(app::manifestPathFor(desktop)).passed, "Desktop replay");
}
void file_failure() {
    const auto dir = scratch("file-failure");
    app::DynamicInteractiveSession s(app::prepareDynamic(fixture()), 60002);
    finish(s);
    const auto state = s.state();
    const auto out = dir / "result.csv";
    fs::create_directory(fs::path(out.string() + ".recording-lock"));
    rejects([&] { s.exportCompleted(out); });
    check(!fs::exists(app::manifestPathFor(out)), "Locked save published success");
    fs::remove(fs::path(out.string() + ".recording-lock"));
    const auto failedOut = dir / "interrupted.csv";
    rejects([&] {
        s.exportCompleted(failedOut, app::DynamicEntryPoint::Desktop,
                          [](app::testing::DynamicIoPhase phase, std::uint64_t g) {
                              if (phase == app::testing::DynamicIoPhase::AcceptedWrite && g == 7)
                                  throw std::runtime_error("test disk failure at generation 7");
                          });
    });
    const auto failure = io::parse(read(fs::path(failedOut.string() + ".failure.json")));
    check(failure.at("lastAccepted").uint64() == 150 && failure.at("lastRecorded").uint64() == 6 &&
              failure.at("execution_status").str() == "completed" &&
              failure.at("recording_status").str() == "failed" &&
              !fs::exists(app::manifestPathFor(failedOut)) &&
              fs::exists(fs::path(failedOut.string() + ".partial")) &&
              s.state().recordingComplete && &fuel(s.state().snapshot) == &fuel(state.snapshot),
          "File failure confused accepted, memory-recorded and flushed file rows");
    s.exportCompleted(out);
    rejects([&] { s.exportCompleted(out); });
    check(&fuel(s.state().snapshot) == &fuel(state.snapshot) &&
              app::replayDynamic(app::manifestPathFor(out)).passed,
          "Save failure changed/replaced accepted data");
}
} // namespace
int main(int argc, char** argv) {
    try {
        check(argc == 2, "selector required");
        const std::string s = argv[1];
        if (s == "lifecycle")
            lifecycle();
        else if (s == "mixed_d1")
            mixed(false);
        else if (s == "mixed_d2")
            mixed(true);
        else if (s == "frozen_reset")
            frozen_reset();
        else if (s == "capacity")
            capacity();
        else if (s == "allocation_failure")
            allocation_failure();
        else if (s == "solver_failure")
            solver_failure();
        else if (s == "entry_compat")
            entry_compat();
        else if (s == "file_failure")
            file_failure();
        else
            throw std::runtime_error("unknown selector");
        std::cout << "PASS dynamic_session." << s << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
