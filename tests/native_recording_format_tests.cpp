#include "../src/workbench_recording.hpp"
#include "aeromap_test_helpers.hpp"
#include "dynamic_config.hpp"
#include <fstream>
#include <iostream>
#include <iterator>
#include <functional>
#include <cmath>

namespace {
using namespace vehicle;
using namespace vehicle::app;
namespace io = dynamic_io;
namespace fs = std::filesystem;
using J = io::Json;
void check(bool value, const char* why) {
    if (!value)
        throw std::runtime_error(why);
}
std::string read(const fs::path& path) {
    return common::readFileBounded(path, common::tableByteLimit);
}
void write(const fs::path& path, const std::string& bytes) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(path, std::ios::binary | std::ios::trunc);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    out.close();
}
void command(WorkbenchSession& s, WorkbenchCommand c) {
    const auto f = s.snapshot();
    s.command(f->lastCommandSequence + 1, c, f->generation, f->acceptedStep);
}
struct Captured {
    std::string csv, header;
    std::uint64_t rows = 0, batches = 0;
    std::vector<AuditEvent> events;
};
Captured completed(WorkbenchSession& session, const WorkbenchRequest& input, const fs::path& evidence,
                   const std::string& name, bool manual,
                   const std::function<void(const WorkbenchSnapshot&)>& qtWrite = {}) {
    Captured result;
    const bool dynamic = session.snapshot()->model == WorkbenchModel::Dynamic;
    if (!dynamic)
        result.events.push_back({0, 0, "Reset"});
    std::uint64_t first = 0;
    const auto drain = [&] {
        const auto frames = session.journal(first, 128);
        check(!frames.empty() && frames.size() <= 128, "bounded accepted window missing or oversized");
        const auto supplement = recording::supplement(input, frames, "formatter-test", ++result.batches,
                                                      sha256("formatter-only-not-P-proof"), result.events);
        check(supplement.at("generation").uint64() == 1, "worker generation identity changed");
        const auto& side = supplement.at("sides").array.at(0);
        check(side.at("statusMapping").str() == "identity", "recording-only export must not relabel accepted native status");
        if (result.header.empty()) {
            result.header = side.at("header").str();
            result.csv = result.header;
        } else
            check(side.at("header").str() == result.header, "native header/configuration changed across captured windows");
        check(side.at("rows").array.size() == frames.size(), "captured row count differs from accepted window");
        for (std::size_t n = 0; n < frames.size(); ++n) {
            const auto& frame = *frames[n];
            check(frame.acceptedStep == result.rows, "accepted recording has gap/overlap");
            if (dynamic) {
                const auto& actual = frame.sides.at(0);
                check(actual.acceptedRecording.has_value(), "actual accepted recording absent");
                check(actual.extended->motion.timeS == actual.acceptedRecording->motion.timeS, "control pause advanced physics");
                if (manual && frame.acceptedStep && frame.status != WorkbenchStatus::Completed)
                    check(frame.status == WorkbenchStatus::Paused && actual.acceptedRecording->motion.status == RunStatus::Running,
                          "accepted status and public control boundary must remain distinct");
            }
            if (qtWrite)
                qtWrite(frame);
            result.csv += side.at("rows").array[n].str();
            ++result.rows;
        }
        check(result.csv.size() <= common::tableByteLimit, "existing CSV table bound exceeded");
        const auto raw = io::compact(supplement);
        check(raw.size() <= recording::supplementLimit, "existing supplement byte bound exceeded");
        write(evidence / (name + "-supplement-batch-" + std::to_string(result.batches) + ".json"), raw);
        // The actual typed window is formatted and captured before release.
        // Retained producer capacity stays128; no accepted sample is dropped.
        first = frames.back()->acceptedStep + 1;
        session.releaseJournalPrefix(frames.back()->generation, frames.back()->acceptedStep);
    };
    while (session.snapshot()->status != WorkbenchStatus::Completed) {
        check(session.retainedSamples() <= 128, "producer retained window exceeds128");
        if (session.retainedSamples() == 128)
            drain();
        if (!manual && session.snapshot()->status == WorkbenchStatus::Ready) {
            command(session, WorkbenchCommand::Start);
            if (!dynamic)
                result.events.push_back({session.snapshot()->sides.at(0).motion.timeS, session.snapshot()->acceptedStep, "Start"});
        }
        const auto previous = session.snapshot()->acceptedStep;
        command(session, manual ? WorkbenchCommand::SingleStep : WorkbenchCommand::Advance);
        check(session.snapshot()->acceptedStep == previous + 1, "public accepted step did not progress exactly once");
        if (manual && !dynamic)
            result.events.push_back({session.snapshot()->sides.at(0).motion.timeS, session.snapshot()->acceptedStep, "Step"});
    }
    if (session.retainedSamples())
        drain();
    check(session.snapshot()->status == WorkbenchStatus::Completed, "test specimen did not complete");
    check(result.rows == session.snapshot()->acceptedStep + 1, "complete accepted recording is truncated");
    return result;
}
void verifyFiles(const WorkbenchRequest& input, const WorkbenchSession& session, const Captured& captured,
                 const fs::path& candidate, const fs::path& qt) {
    check(read(candidate) == read(qt), "all native CSV bytes must equal actual Qt writer bytes");
    J request;
    request.object["sideId"] = J::string("A");
    request.object["csvFile"] = J::string(candidate.filename().string());
    request.object["csvBytes"] = J::integer(fs::file_size(candidate));
    request.object["csvSha256"] = J::string(sha256File(candidate));
    const auto raw = recording::finalize(input, *session.snapshot(), "formatter-test", captured.batches,
                                         sha256("formatter-only-not-P-proof"), request, captured.events);
    const auto path = manifestPathFor(candidate);
    write(path, raw);
    check(read(path) == raw, "native manifest bytes changed during file publication");
    const auto manifest = io::parse(raw);
    // Complete closed objects: only their JSON whitespace differs between the
    // Qt schema1/2 renderer and native compact wire. No fields are projected out.
    const auto golden = io::parse(read(manifestPathFor(qt)));
    check(io::compact(manifest) == io::compact(golden), "complete Qt/native manifest field or type mismatch");
    check(raw == io::compact(golden) + '\n', "native manifest differs from complete canonical Qt field bytes");
    check(manifest.at("csv_file").str() == candidate.filename().string(), "native manifest file link differs");
    check(manifest.at("csv_bytes").uint64() == fs::file_size(candidate), "native manifest byte count differs");
    check(manifest.at("csv_sha256").str() == sha256File(candidate), "native manifest CSV hash differs");
    if (session.snapshot()->model == WorkbenchModel::Dynamic)
        check(manifest.at("csv_rows").uint64() == captured.rows, "dynamic manifest does not bind the complete accepted row count");
    const auto replayed = replay(path);
    check(replayed.hashMatches && replayed.structureMatches && replayed.passed && replayed.rows == captured.rows &&
              std::isfinite(replayed.maxNormalizedDifference) && replayed.maxNormalizedDifference <= replayTolerance,
          "native manifest/file/replay parity failed at the existing tolerance");
    J proof;
    proof.object["rows"] = J::integer(replayed.rows);
    proof.object["maxNormalizedDifference"] = J::number(replayed.maxNormalizedDifference);
    proof.object["passed"] = J::flag(replayed.passed);
    proof.object["scientificStatus"] = J::string("unvalidated");
    write(candidate.parent_path() / (candidate.stem().string() + "-replay.json"), io::compact(proof));
}
void demo(const fs::path& evidence, const std::string& name, RunRequest request) {
    WorkbenchRequest input{request, "SI"};
    WorkbenchSession session(128);
    session.prepare(1, input);
    const auto expected = evidence / (name + "-qt.csv");
    Captured captured;
    if (request.extendedModel) {
        storage::ExtendedCsvWriter writer(expected, request.extended);
        captured = completed(session, input, evidence, name, false, [&](const auto& frame) { writer.write(*frame.sides.at(0).extended); });
        writer.close();
    } else {
        storage::CsvWriter writer(expected, request.config);
        captured = completed(session, input, evidence, name, false, [&](const auto& frame) { writer.write(frame.sides.at(0).motion); });
        writer.close();
    }
    const auto candidate = evidence / "candidate" / expected.filename();
    fs::create_directories(candidate.parent_path());
    write(candidate, captured.csv);
    check(captured.csv == read(expected), "all native demo CSV bytes must equal Qt writer output");
    request.stopAfterSteps = session.snapshot()->acceptedStep;
    auto manifest = describe(request, "desktop");
    manifest.options = frozenOptions(request);
    manifest.events = captured.events;
    manifest.executionStatus = "completed";
    manifest.replayable = true;
    manifest.replayNote = "frozen SI config and accepted-step prefix; command events are audit only";
    attachCsv(manifest, expected);
    writeManifest(manifest, manifestPathFor(expected));
    verifyFiles(input, session, captured, candidate, expected);
}
void genericIdentities(J& value) {
    if (value.kind != J::Kind::Object)
        return;
    for (auto& [key, child] : value.object) {
        if (key == "applicableIdentity")
            child = J::string(io::genericRateIdentity);
        else
            genericIdentities(child);
    }
}
J directRateFixture(const fs::path& source) {
    // Exact existing tests/direct_rate_tests.cpp:80-92 fixture transform.
    auto value = io::parse(read(source));
    genericIdentities(value);
    value.object["schema"] = J::string(io::rateConfigSchema);
    auto& fuel = value.object["fuelModel"];
    auto map = fuel.object.at("bsfc");
    fuel.object.erase("bsfc");
    map.object.erase("bsfcKgJ");
    map.object["fuelRateKgS"] = J::list({J::number(.001), J::number(.002), J::number(.003), J::number(.005)});
    map.object["source"].object["originalUnits"] = J::string("rad/s;N*m;K;kg/s");
    map.object["source"].object["siUnits"] = J::string("rad/s;N*m;K;kg/s");
    fuel.object["directRate"] = std::move(map);
    return value;
}
void dynamic(const fs::path& evidence, const fs::path& path, const std::string& name) {
    WorkbenchRequest input{DynamicWorkbenchInput{path, 0}, "SI"};
    WorkbenchSession session(128);
    session.prepare(1, input);
    const auto captured = completed(session, input, evidence, name, false);
    // Existing Qt desktop whole-recording capacity; this is the independent
    // golden recorder, not the producer's unchanged128-sample pending window.
    DynamicInteractiveSession qt(prepareDynamic(path), 60002);
    check(qt.configuration().chassis.base.durationS == .15 && qt.configuration().chassis.base.stepS == .001,
          "frozen dynamic specimen timing changed");
    while (!qt.state().recordingComplete)
        qt.step();
    const auto expected = evidence / (name + "-qt.csv");
    qt.exportCompleted(expected);
    check(captured.rows == 151 && captured.batches == 2 && qt.state().recordedSamples == captured.rows,
          "frozen dynamic specimen must capture all151 samples through two bounded windows");
    const auto candidate = evidence / "candidate" / expected.filename();
    fs::create_directories(candidate.parent_path());
    write(candidate, captured.csv);
    check(captured.csv == read(expected), "dynamic header, all values, missing cells, bools, source IDs and accepted status must equal Qt");
    verifyFiles(input, session, captured, candidate, expected);
    WorkbenchSession manual(128);
    manual.prepare(1, input);
    const auto exactManual = completed(manual, input, evidence, name + "-manual-native-source", true);
    check(exactManual.rows == 151 && exactManual.batches == 2, "manual dynamic accepted recording is incomplete");
    check(exactManual.csv == read(expected), "true pre-control accepted manual rows must match Qt CSV bytes without relabelling");
}
} // namespace
int main(int argc, char** argv) {
    try {
        check(argc == 2, "supply a new evidence directory inside the current authorized attempt");
        const fs::path evidence = common::utf8Path(argv[1]);
        check(!fs::exists(evidence) && fs::create_directories(evidence), "evidence directory must be new");
        for (bool extended : {false, true})
            for (auto power : {Powertrain::Electric, Powertrain::Combustion})
                for (double grade : {0., .1}) {
                    RunRequest r;
                    r.extendedModel = extended;
                    r.config.powertrain = power;
                    r.config.durationS = .002;
                    r.config.stepS = .001;
                    r.config.roadGrade = grade;
                    r.extended = assumedExtendedDemo(power);
                    r.extended.base = r.config;
                    demo(evidence, std::string(extended ? "extended" : "legacy") + (power == Powertrain::Electric ? "-ev" : "-ice") + (grade ? "-grade" : "-flat"), r);
                }
        for (auto power : {Powertrain::Electric, Powertrain::Combustion}) {
            auto options = aerotest::options(VEHICLE_PLANAR_MAP);
            options.emplace_back("--powertrain", power == Powertrain::Electric ? "electric" : "combustion");
            auto r = parseOptions(options);
            demo(evidence, power == Powertrain::Electric ? "mapped-ev" : "mapped-ice", r);
        }
        const auto original = fs::path(VEHICLE_SOURCE_ROOT) / "tests/data/dynamic-d1.json";
        dynamic(evidence, original, "dynamic-bsfc");
        const auto rate = evidence / "source-backed-schema2.json";
        write(rate, io::compact(directRateFixture(original)));
        dynamic(evidence, rate, "dynamic-direct-rate");
        write(evidence / "receipt.json", "{\"continuousFormatterParityPassed\":true,\"formatCases\":12,\"manifestCases\":12,\"replayCases\":12,\"manualDynamicQtParity\":true,\"scientificStatus\":\"unvalidated\",\"scope\":\"native CSV byte parity, complete manifest field/file/replay parity and true accepted-status capture; full P/B/ACK/service/UI acceptance remains separate\"}\n");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
