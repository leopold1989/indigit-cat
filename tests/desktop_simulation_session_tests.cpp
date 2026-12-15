#include "desktop_simulation_session.hpp"
#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <future>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string_view>

namespace {
namespace app = vehicle::app;
namespace fs = std::filesystem;
using Session = vehicle::desktop::SimulationSession;
using Command = Session::Command;
using vehicle::RunStatus;
using namespace std::chrono_literals;

void check(bool ok, const char* what) {
    if (!ok)
        throw std::runtime_error(what);
}
template <class F>
void rejects(F action, std::string_view expected) {
    try {
        action();
    } catch (const std::exception& e) {
        if (std::string_view(e.what()).find(expected) != std::string_view::npos)
            return;
        throw;
    }
    throw std::runtime_error("Missing rejection: " + std::string(expected));
}
template <class F>
void await(F ready, const char* what) {
    const auto limit = std::chrono::steady_clock::now() + 15s;
    while (!ready()) {
        check(std::chrono::steady_clock::now() < limit, what);
        std::this_thread::yield();
    }
}
Session::Frame settled(Session& session) {
    std::optional<Session::PresentationView> view;
    await([&] {
        view = session.tryPresentation();
        return view && view->stable;
    },
          "worker did not publish a stable presentation");
    check(view->error == session.error(), "presentation error mismatch");
    return view->frame;
}
void submit(Session& session, Command command) {
    session.command(command);
    await([&] { return session.stable(); }, "command was not acknowledged");
}
void latencies(Session& session, std::size_t expected) {
    // A demo command publishes its audit before taking the latency sample.
    await([&] { return session.latenciesMs().size() >= expected; }, "missing command latency");
    const auto samples = session.latenciesMs();
    check(samples.size() == expected && std::all_of(samples.begin(), samples.end(),
                                                    [](double ms) { return std::isfinite(ms) && ms >= 0; }),
          "latency count or units changed");
}

auto motion(const vehicle::Snapshot& s) {
    return std::array{s.timeS, s.positionM, s.speedMps, s.accelerationMps2, s.driveForceN, s.brakeForceN,
                      s.aeroForceN, s.rollingForceN, s.normalForceN, s.gravityForceN, s.shaftSpeedRadS,
                      s.shaftTorqueNm, s.wheelAngleRad, s.mechanicalPowerW, s.kineticEnergyJ, s.workJ,
                      s.dissipatedEnergyJ, s.energyResidualJ, s.roadGrade, s.roadAngleRad, s.worldXPositionM,
                      s.worldZPositionM, s.gravityAlongRoadForceN, s.potentialEnergyJ, s.domainReactionN};
}
void same(const vehicle::Snapshot& actual, const vehicle::Snapshot& expected) {
    check(actual.status == expected.status && motion(actual) == motion(expected), "motion or status diverged");
}
template <typename Writer, typename Config, typename Records>
std::string csv(const Config& config, const Records& records) {
    std::ostringstream output;
    Writer writer(output, config);
    for (const auto& record : records)
        writer.write(record);
    writer.close();
    return output.str();
}
void event(const app::AuditEvent& item, const char* label, std::size_t step, double time) {
    check(item.command == label && item.acceptedStep == step && item.simTimeS == time, "audit event diverged");
}

vehicle::ExtendedConfig demoConfig(const vehicle::Config& config) {
    vehicle::ExtendedConfig ext;
    ext.base = config;
    if (config.powertrain == vehicle::Powertrain::Electric)
        ext.frontDriveTorqueFraction = 0; // The extended EV demo is rear-wheel drive.
    return ext;
}

// Compare manual steps with the same synchronous backend, including the shortened final step.
void demo(bool extended, vehicle::Powertrain powertrain) {
    vehicle::Config config{powertrain};
    config.durationS = .0135;
    config.roadGrade = .02;
    const auto ext = demoConfig(config);
    const auto options = extended ? std::optional{ext} : std::nullopt;
    Session session(config, options);
    auto copy = session.frame();
    copy.motion.timeS = -1;
    check(session.snapshot().timeS == 0 && !session.isDynamic() && session.config().powertrain == powertrain &&
              session.extendedConfig().has_value() == extended,
          "configuration or snapshot ownership");
    rejects([&] { session.queueBatchForSmoke({Command::Start}); }, "stable dynamic boundary");
    session.setLatencyRecording(true);
    std::optional<vehicle::Experiment> basic;
    std::optional<vehicle::ExtendedExperiment> full;
    if (extended)
        full.emplace(ext);
    else
        basic.emplace(config);
    std::vector<vehicle::Snapshot> expectedBasic;
    std::vector<vehicle::ExtendedSnapshot> expectedFull;
    for (std::size_t step = 0; step <= 14; ++step) {
        if (step) {
            if (extended)
                full->step();
            else
                basic->step();
            submit(session, Command::Step);
        }
        const auto frame = settled(session);
        if (extended)
            expectedFull.push_back(full->snapshot());
        else
            expectedBasic.push_back(basic->snapshot());
        const auto& expected = extended ? expectedFull.back().motion : expectedBasic.back();
        same(frame.motion, expected);
        same(session.snapshot(), expected);
        check(!frame.dynamic && frame.extended.has_value() == extended, "wrong frame kind");
        if (extended) {
            same(frame.extended->motion, expected);
            check(csv<vehicle::storage::ExtendedCsvWriter>(ext, std::array{*frame.extended}) ==
                      csv<vehicle::storage::ExtendedCsvWriter>(ext, std::array{expectedFull.back()}),
                  "extended frame diverged");
        }
        const auto recording = session.recording();
        same(recording.frame.motion, expected);
        check(recording.events.size() == step + 1, "missing command event");
        event(recording.events.back(), step ? "Step" : "Reset", step, expected.timeS);
    }
    latencies(session, 14);
    session.setLatencyRecording(false);
    submit(session, Command::Step);
    const auto results = session.recording();
    check(results.events.size() == 16 && session.latenciesMs().empty(), "terminal audit or measurement opt-out");
    event(results.events.back(), "Step", 14, config.durationS);
    check(results.frame.motion.status == RunStatus::Completed && results.records.size() == expectedBasic.size() &&
              results.extendedRecords.size() == expectedFull.size(),
          "completed record count");
    std::string bytes;
    if (extended) {
        bytes = csv<vehicle::storage::ExtendedCsvWriter>(ext, results.extendedRecords);
        check(bytes == csv<vehicle::storage::ExtendedCsvWriter>(ext, expectedFull) &&
                  bytes == csv<vehicle::storage::ExtendedCsvWriter>(ext, session.extendedRecords()),
              "extended samples diverged");
    } else {
        bytes = csv<vehicle::storage::CsvWriter>(config, results.records);
        check(bytes == csv<vehicle::storage::CsvWriter>(config, expectedBasic) &&
                  bytes == csv<vehicle::storage::CsvWriter>(config, session.records()),
              "legacy samples diverged");
    }
    std::cout << app::sha256(bytes) << '\n';
    Session replacement(config, options);
    const auto initial = replacement.recording();
    check(initial.frame.motion.status == RunStatus::Ready && initial.frame.motion.timeS == 0 &&
              initial.events.size() == 1,
          "replacement kept prior generation");
    event(initial.events.front(), "Reset", 0, 0);
}

// Start/pause are asynchronous. Check the actual accepted step instead of requiring a particular wall-clock schedule.
void controls(bool extended, vehicle::Powertrain powertrain) {
    const auto ext = demoConfig(vehicle::Config{powertrain});
    Session session(ext.base, extended ? std::optional{ext} : std::nullopt);
    session.setLatencyRecording(true);
    session.command(Command::Start);
    await([&] { return session.snapshot().status == RunStatus::Running; }, "worker never ran");
    check(!session.stable(), "running session reported stable");
    rejects([&] { (void)session.recording(); }, "stable paused/terminal boundary");
    submit(session, Command::Pause);
    const auto paused = session.recording();
    const auto count = extended ? paused.extendedRecords.size() : paused.records.size();
    check(paused.frame.motion.status == RunStatus::Paused && count > 0 && paused.events.size() == 3, "pause boundary");
    event(paused.events[1], "Start", 0, 0);
    event(paused.events[2], "Pause", count - 1, paused.frame.motion.timeS);
    submit(session, Command::Step);
    const auto stepped = session.recording();
    check(stepped.frame.motion.status == RunStatus::Paused && stepped.frame.motion.timeS > paused.frame.motion.timeS &&
              stepped.events.size() == 4,
          "step after pause");
    event(stepped.events[3], "Step", count, stepped.frame.motion.timeS);
    latencies(session, 3);
}

std::uint64_t generation(const vehicle::ExtendedSnapshot& snapshot) {
    return std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(snapshot.fuel)->generation;
}
void ready(Session& session, const app::DynamicFrozenIdentity& input) {
    const auto frame = settled(session);
    check(frame.dynamic && frame.extended && session.isDynamic() && session.error().empty(), "dynamic state missing");
    const auto& d = *frame.dynamic;
    check(frame.motion.status == RunStatus::Ready && frame.motion.timeS == 0 && d.recordedSamples == 1 &&
              !d.recordingFailed && !d.recordingComplete && d.diagnostic.empty() && d.lastRecorded &&
              generation(d.snapshot) == 0 && generation(d.lastAccepted) == 0 && generation(*d.lastRecorded) == 0,
          "reset did not start a fresh journal");
    const auto& frozen = session.dynamicIdentity();
    check(frozen.rawSha256 == input.rawSha256 && frozen.canonicalSha256 == input.canonicalSha256 &&
              frozen.canonical == input.canonical && frozen.path == input.path &&
              frozen.rawBytes == input.rawBytes && frozen.canonicalBytes == input.canonicalBytes,
          "identity drift");
}
void dynamic(const fs::path& fixture, const fs::path& dir) {
    auto prepared = app::prepareDynamic(fixture);
    const auto input = prepared.identity();
    Session session(std::move(prepared));
    // Ready is already published by the constructor. A no-op Pause also confirms
    // the worker has started before testing the deliberately non-blocking export.
    submit(session, Command::Pause);
    ready(session, input);
    rejects([&] { (void)session.config(); }, "no demo solver");
    const auto out = dir / "dynamic.csv";
    rejects([&] { session.exportDynamic(out); }, "not successfully Completed");
    session.setLatencyRecording(true);
    session.queueBatchForSmoke({Command::Start, Command::Pause, Command::Step});
    const auto paused = settled(session);
    check(paused.dynamic && paused.motion.status == RunStatus::Paused && paused.dynamic->recordedSamples == 2 &&
              paused.dynamic->lastRecorded && paused.dynamic->lastRecorded->motion.status == RunStatus::Running &&
              generation(*paused.dynamic->lastRecorded) == 1,
          "manual step rewrote accepted state");
    rejects([&] { session.exportDynamic(out); }, "not successfully Completed");
    submit(session, Command::Reset);
    ready(session, input);
    latencies(session, 4);
    app::DynamicInteractiveSession reference(app::prepareDynamic(fixture), 60002);
    while (reference.state().snapshot.motion.status != RunStatus::Completed) {
        reference.step();
        submit(session, Command::Step);
        const auto frame = settled(session);
        const auto expected = reference.state();
        check(expected.snapshot.motion.status != RunStatus::Failed && frame.dynamic && frame.extended, "dynamic stepping failed");
        const auto& d = *frame.dynamic;
        same(frame.motion, expected.snapshot.motion);
        check(d.lastRecorded && expected.lastRecorded && d.recordedSamples == expected.recordedSamples &&
                  d.recordingComplete == expected.recordingComplete && !d.recordingFailed && d.diagnostic.empty() &&
                  app::dynamicRecordingRow(*frame.extended) == app::dynamicRecordingRow(expected.snapshot) &&
                  app::dynamicRecordingRow(d.snapshot) == app::dynamicRecordingRow(expected.snapshot) &&
                  app::dynamicRecordingRow(d.lastAccepted) == app::dynamicRecordingRow(expected.lastAccepted) &&
                  app::dynamicRecordingRow(*d.lastRecorded) == app::dynamicRecordingRow(*expected.lastRecorded),
              "dynamic recording diverged");
    }
    check(!fs::exists(out), "early export published a file");
    session.exportDynamic(out);
    const auto manifest = app::manifestPathFor(out);
    const auto first = app::sha256File(out), second = app::sha256File(manifest);
    const auto replay = app::replayDynamic(manifest);
    check(replay.passed && replay.maxNormalizedDifference == 0, "dynamic replay drift");
    rejects([&] { session.exportDynamic(out); }, "refusing existing recording artifact");
    check(first == app::sha256File(out) && second == app::sha256File(manifest), "repeated export changed original");
    std::cout << first << ' ' << second << '\n';
    submit(session, Command::Reset);
    ready(session, input);
    submit(session, Command::Start);
    const auto end = settled(session);
    check(end.dynamic && end.dynamic->recordingComplete && end.dynamic->recordedSamples == reference.state().recordedSamples,
          "running worker lost accepted samples");
    same(end.motion, reference.state().snapshot.motion);
}

void failed(Session& session, const fs::path& out, std::string_view diagnostic) {
    const auto frame = settled(session);
    check(frame.dynamic && frame.extended && frame.motion.status == RunStatus::Failed &&
              frame.extended->motion.status == RunStatus::Failed && frame.dynamic->snapshot.motion.status == RunStatus::Failed &&
              !frame.dynamic->recordingComplete && frame.dynamic->diagnostic == session.error() &&
              session.error().find(diagnostic) != std::string::npos,
          "failure was hidden");
    rejects([&] { session.command(Command::Start); }, "only reset is allowed");
    rejects([&] { (void)session.recording(); }, "failed solver");
    rejects([&] { session.exportDynamic(out); }, "not successfully Completed");
    check(!fs::exists(out) && !fs::exists(app::manifestPathFor(out)), "failed session published an artifact");
}
void faults(const fs::path& fixture, const fs::path& out) {
    std::atomic_bool rejectReset = false;
    Session session(app::prepareDynamic(fixture), 2, [&](std::uint64_t g) {
        if (g == 0 && rejectReset)
            throw std::runtime_error("reset journal failure");
    });
    const auto input = session.dynamicIdentity();
    session.setLatencyRecording(true);
    session.queueBatchForSmoke({Command::Step, Command::Step, Command::Pause, Command::Start});
    failed(session, out, "recording capacity exhausted");
    const auto lost = *session.frame().dynamic;
    check(lost.recordingFailed && lost.recordedSamples == 2 && generation(lost.lastAccepted) == 2 &&
              lost.lastRecorded && generation(*lost.lastRecorded) == 1,
          "accepted vs recorded boundary");
    latencies(session, 2);
    rejectReset = true;
    submit(session, Command::Reset);
    failed(session, out, "reset journal failure");
    check(!session.frame().dynamic->lastRecorded, "old generation remained after failed reset");
    rejectReset = false;
    submit(session, Command::Reset);
    ready(session, input);
    session.queueBatchForSmoke({Command::Start, Command::Step, Command::Pause});
    failed(session, out, "Dynamic command failed: Single step requires non-running boundary");
    latencies(session, 6);
    submit(session, Command::Reset);
    // A failed command drops queued ordinary commands but preserves an explicit Reset.
    session.queueBatchForSmoke({Command::Start, Command::Step, Command::Pause, Command::Reset});
    ready(session, input);
    latencies(session, 10);
    Session late(app::prepareDynamic(fixture), 60002, [](std::uint64_t g) {
        if (g == 3)
            throw std::runtime_error("injected append failure");
    });
    submit(late, Command::Start);
    failed(late, out, "injected append failure");
    check(late.frame().dynamic->recordedSamples == 3, "late failure dropped the prefix");
}

void queueBound(const fs::path& fixture) {
    Session session(app::prepareDynamic(fixture));
    session.setLatencyRecording(true);
    constexpr auto p = Command::Pause;
    rejects([&] {
        session.queueBatchForSmoke({p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p});
    },
            "stable dynamic boundary");
    session.queueBatchForSmoke({p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p, p});
    check(settled(session).motion.status == RunStatus::Ready, "pause-only queue moved state");
    latencies(session, 32);
}

void inFlight(const fs::path& fixture, const fs::path& out) {
    std::promise<void> entered, release;
    auto running = entered.get_future();
    auto gate = release.get_future();
    std::atomic_bool exited = false;
    auto session = std::make_unique<Session>(app::prepareDynamic(fixture), 60002, [&](std::uint64_t g) {
        if (g == 1) {
            entered.set_value();
            check(gate.wait_for(15s) == std::future_status::ready, "journal gate was not released");
            exited = true;
        }
    });
    session->command(Command::Step);
    check(running.wait_for(15s) == std::future_status::ready, "journal hook never ran");
    check(!session->tryPresentation() && !session->stable(), "busy journal blocked or leaked presentation");
    rejects([&] { session->command(Command::Reset); }, "Reset rejected: command/solver in flight");
    rejects([&] { session->exportDynamic(out); }, "Dynamic export rejected: command/solver in flight");
    check(!fs::exists(out) && !exited, "busy export bypassed the worker");
    std::promise<void> destroying;
    auto start = destroying.get_future();
    bool joined = false;
    std::jthread owner([&, owned = std::move(session)]() mutable {
        destroying.set_value();
        owned.reset();
        joined = exited;
    });
    start.wait();
    release.set_value();
    owner.join();
    check(joined, "session destruction did not join the worker");
}

void capacity(Command command, const char* diagnostic) {
    vehicle::Config config;
    config.durationS = 61;
    Session session(config);
    // The initial snapshot and Reset consume slot zero. Drive the real queues to each production limit.
    for (int i = 1; i < 60002; ++i)
        submit(session, command);
    check(session.error().empty(), "recording stopped before the documented capacity");
    submit(session, command);
    check(session.error() == diagnostic && settled(session).motion.status == RunStatus::Failed, "capacity diagnostic lost");
    rejects([&] { session.command(Command::Start); }, "Worker stopped");
    rejects([&] { (void)session.recording(); }, "failed solver");
}

enum class RunningAction { Pause,
                           FailAppend,
                           Shutdown };

void runningStep(const fs::path& fixture, RunningAction action) {
    // Hold the first automatic journal append, without depending on how long a
    // 150-step fixture happens to stay Running on this particular scheduler.
    std::promise<void> entered, release;
    auto started = entered.get_future();
    auto gate = release.get_future();
    Session active(app::prepareDynamic(fixture), 60002, [&](std::uint64_t g) {
        if (g == 1) {
            entered.set_value();
            check(gate.wait_for(15s) == std::future_status::ready, "automatic append was not released");
            if (action == RunningAction::FailAppend)
                throw std::runtime_error("injected automatic append failure");
        }
    });
    active.setLatencyRecording(true);
    active.command(Command::Start);
    check(started.wait_for(15s) == std::future_status::ready, "dynamic did not run");
    const auto view = active.tryPresentation();
    if (!view) {
        release.set_value();
        throw std::runtime_error("automatic append blocked the published presentation");
    }
    check(!view->stable && !active.stable() && view->frame.dynamic && view->frame.motion.status == RunStatus::Running &&
              view->frame.motion.timeS == 0 && view->frame.dynamic->recordedSamples == 1 &&
              generation(view->frame.dynamic->lastAccepted) == 0,
          "automatic append leaked an uncommitted step");
    same(active.snapshot(), view->frame.motion);
    rejects([&] { active.command(Command::Step); }, "Single step requires a stable non-running boundary");
    rejects([&] { active.command(Command::Reset); }, "Reset rejected:");
    rejects([&] { (void)active.recording(); }, "stable paused/terminal boundary");
    rejects([&] { active.exportDynamic({}); }, "Dynamic export rejected: running/queued/in-flight commands");
    if (action != RunningAction::Shutdown)
        active.command(Command::Pause);
    release.set_value();
    if (action == RunningAction::Shutdown)
        return;

    const auto frame = settled(active);
    check(frame.dynamic && frame.dynamic->lastRecorded && generation(frame.dynamic->lastAccepted) == 1,
          "queued pause missed the first safe boundary");
    if (action == RunningAction::FailAppend) {
        check(frame.motion.status == RunStatus::Failed && frame.dynamic->recordingFailed &&
                  frame.dynamic->recordedSamples == 1 && generation(*frame.dynamic->lastRecorded) == 0 &&
                  active.error().find("injected automatic append failure") != std::string::npos,
              "queued Pause overwrote a journal failure");
        latencies(active, 1);
        const auto input = active.dynamicIdentity();
        submit(active, Command::Reset);
        ready(active, input);
    } else {
        check(frame.motion.status == RunStatus::Paused && frame.dynamic->recordedSamples == 2 &&
                  generation(*frame.dynamic->lastRecorded) == 1 && active.error().empty(),
              "queued Pause dropped a recorded sample");
        latencies(active, 2);
        app::DynamicInteractiveSession reference(app::prepareDynamic(fixture), 60002);
        reference.step();
        same(frame.motion, reference.state().snapshot.motion);
    }
}

void shutdown(const fs::path& fixture) {
    for (int i = 0; i < 100; ++i) {
        Session immediate(vehicle::Config{});
    }
    for (int i = 0; i < 10; ++i) {
        Session started(vehicle::Config{});
        started.command(Command::Start);
        await([&] { return started.snapshot().status == RunStatus::Running; }, "legacy did not run");
    }
    runningStep(fixture, RunningAction::Pause);
    runningStep(fixture, RunningAction::FailAppend);
    runningStep(fixture, RunningAction::Shutdown);
}

void invalidReset() {
    for (const auto extended : {false, true}) {
        vehicle::ExtendedConfig config;
        Session session(config.base, extended ? std::optional{config} : std::nullopt);
        rejects([&] { session.command(Command::Reset); }, "Reset requires a dynamic session");
        const auto result = session.recording();
        check(result.events.size() == 1 && result.frame.motion.status == RunStatus::Ready, "invalid Reset reached worker");
        submit(session, Command::Step);
        check(session.recording().events.size() == 2, "invalid Reset stopped worker");
    }
}
} // namespace

int main(int argc, char** argv) {
    try {
        check(argc == 3, "expected selector and dynamic fixture");
        const std::string name(argv[1]);
        const fs::path fixture(argv[2]);
        if (name == "legacy" || name == "extended") {
            for (const auto type : {vehicle::Powertrain::Combustion, vehicle::Powertrain::Electric}) {
                demo(name == "extended", type);
                controls(name == "extended", type);
            }
        } else if (name == "dynamic" || name == "faults" || name == "in_flight") {
            const auto dir = fs::current_path() / ("desktop-" + name + "-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
            check(fs::create_directory(dir), "fresh artifact directory required");
            if (name == "dynamic")
                dynamic(fixture, dir);
            else if (name == "faults")
                faults(fixture, dir / "failed.csv");
            else
                inFlight(fixture, dir / "busy.csv");
        } else if (name == "queue")
            queueBound(fixture);
        else if (name == "shutdown")
            shutdown(fixture);
        else if (name == "capacity") {
            capacity(Command::Pause, "Scientific audit recording capacity exceeded");
            capacity(Command::Step, "Scientific recording capacity exceeded");
        } else if (name == "invalid_reset")
            invalidReset();
        else
            throw std::runtime_error("unknown desktop session test");
        std::cout << name << " PASS\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
