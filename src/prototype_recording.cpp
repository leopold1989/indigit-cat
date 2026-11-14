#include "vehicle/prototype_recording.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include <charconv>
#include <fstream>

namespace vehicle::app {
namespace {
namespace fs = std::filesystem;
using J = dynamic_io::Json;
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error("prototype recording: " + message);
}
std::string exact(double value) {
    char buffer[64];
    auto result = std::to_chars(buffer, buffer + sizeof buffer, value == 0 ? 0 : value,
                                std::chars_format::general, 17);
    require(result.ec == std::errc{}, "number encoding failed");
    return {buffer, result.ptr};
}
std::string hex(std::string_view bytes) {
    static constexpr char digits[] = "0123456789abcdef";
    std::string result(2 * bytes.size(), '0');
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        const auto value = static_cast<unsigned char>(bytes[i]);
        result[2 * i] = digits[value >> 4];
        result[2 * i + 1] = digits[value & 15];
    }
    return result;
}
std::string header(const PrototypeJournal& journal) {
    return "# schema=" + std::string(prototypeRecordingSchema) +
           "\n# configuration_sha256=" + journal.identity().canonicalSha256 +
           "\naccepted_step,time_s,snapshot_sha256,drive_work_j,aero_work_j,soc,temperature_k,state_hex\n";
}
std::string row(const PrototypeSnapshot& snapshot) {
    const auto work = snapshot.workJ();
    return std::to_string(snapshot.acceptedSteps()) + "," + exact(snapshot.timeS()) + "," + snapshot.sha256() + "," +
           exact(work[0]) + "," + exact(work[1]) + "," + (snapshot.hasElectrical() ? exact(snapshot.electrical().soc) : "") + "," +
           (snapshot.hasThermal() ? exact(snapshot.thermal().temperatureK) : "") + "," + hex(snapshot.canonicalBytes()) + "\n";
}
std::string utf8(const fs::path& path) {
    return common::pathUtf8(path);
}
bool present(const fs::path& path) {
    std::error_code error;
    const auto status = fs::symlink_status(path, error);
    if (error && error != std::errc::no_such_file_or_directory && error != std::errc::not_a_directory)
        throw fs::filesystem_error("Cannot inspect prototype recording", path, error);
    return status.type() != fs::file_type::not_found && status.type() != fs::file_type::none;
}
fs::path suffix(fs::path path, const char* value) {
    path += value;
    return path;
}
void write(const fs::path& path, const std::string& bytes) {
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(path, std::ios::binary | std::ios::trunc);
    output.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    output.flush();
    output.close();
}
} // namespace
struct PrototypeJournal::Impl {
    Impl(PrototypeFrozenIdentity value, std::size_t size, testing::PrototypeJournalHook journalHook)
        : identity(std::move(value)), capacity(size), hook(std::move(journalHook)) {
        require(capacity > 0, "capacity zero");
        samples.reserve(capacity);
    }
    PrototypeFrozenIdentity identity;
    std::size_t capacity;
    testing::PrototypeJournalHook hook;
    std::vector<std::shared_ptr<const PrototypeSnapshot>> samples;
    bool sealed = false;
};
PrototypeJournal::PrototypeJournal(PrototypeFrozenIdentity identity, std::size_t capacity,
                                   testing::PrototypeJournalHook hook)
    : impl_(std::make_unique<Impl>(std::move(identity), capacity, std::move(hook))) {}
PrototypeJournal::~PrototypeJournal() = default;
PrototypeJournal::PrototypeJournal(PrototypeJournal&&) noexcept = default;
PrototypeJournal& PrototypeJournal::operator=(PrototypeJournal&&) noexcept = default;
void PrototypeJournal::append(std::shared_ptr<const PrototypeSnapshot> snapshot, bool completesRun) {
    require(!impl_->sealed, "sealed journal cannot accept steps");
    require(snapshot && snapshot->acceptedSteps() == impl_->samples.size(), "noncontiguous accepted step");
    require(impl_->samples.size() < impl_->capacity, "capacity exhausted; candidate not committed");
    require(snapshot->timeS() <= impl_->identity.endTimeS, "accepted step exceeds the frozen end time");
    require(completesRun == (snapshot->timeS() == impl_->identity.endTimeS), "terminal snapshot/seal mismatch");
    if (impl_->hook)
        impl_->hook(snapshot->acceptedSteps());
    impl_->samples.push_back(std::move(snapshot));
    impl_->sealed = completesRun;
}
const PrototypeFrozenIdentity& PrototypeJournal::identity() const {
    return impl_->identity;
}
const std::vector<std::shared_ptr<const PrototypeSnapshot>>& PrototypeJournal::samples() const {
    return impl_->samples;
}
bool PrototypeJournal::sealed() const {
    return impl_->sealed;
}
std::string PrototypeJournal::bytes() const {
    std::string result = header(*this);
    for (const auto& sample : impl_->samples)
        result += row(*sample);
    return result;
}
std::string PrototypeJournal::manifest() const {
    const auto content = bytes();
    return manifest("journal.memory.csv", content.size(), common::sha256(content));
}
std::string PrototypeJournal::manifest(const std::string& csvFile, std::uint64_t csvBytes,
                                       const std::string& csvSha256) const {
    require(impl_->sealed && !impl_->samples.empty(), "complete success requires a sealed journal");
    require(impl_->samples.back()->timeS() == impl_->identity.endTimeS &&
                impl_->samples.size() == impl_->samples.back()->acceptedSteps() + 1,
            "accepted journal is incomplete");
    require(!csvFile.empty() && !common::utf8Path(csvFile).has_parent_path(), "CSV must be a bare filename");
    require(csvSha256.size() == 64, "CSV hash missing");
    J accepted = J::list({});
    for (const auto& sample : impl_->samples) {
        if (!sample->acceptedSteps())
            continue;
        J step;
        step.object["accepted_step"] = J::integer(sample->acceptedSteps());
        step.object["time_s"] = J::number(sample->timeS());
        step.object["snapshot_sha256"] = J::string(sample->sha256());
        accepted.array.push_back(std::move(step));
    }
    const auto& id = impl_->identity;
    J root;
    auto text = [&](const char* key, const std::string& value) { root.object[key] = J::string(value); };
    text("manifest_schema", std::string(prototypeManifestSchema));
    text("csv_schema", std::string(prototypeRecordingSchema));
    text("backend", std::string(prototypeSessionSchema));
    text("integrator", id.integrator);
    text("configuration_sha256", id.canonicalSha256);
    text("configuration_canonical_hex", hex(id.canonical));
    text("capability_sha256", id.capabilitySha256);
    text("source_sha256", id.sourceSha256);
    text("mechanical_configuration_sha256", id.mechanicalSha256);
    text("electrical_configuration_sha256", id.electricalSha256);
    text("thermal_configuration_sha256", id.thermalSha256);
    text("initial_snapshot_sha256", id.initialSnapshotSha256);
    text("parameter_provenance", "per-source");
    text("seed", "none");
    text("execution_status", "completed");
    text("recording_status", "complete");
    text("recording_policy", "initial-and-every-accepted-public-commit");
    text("scientific_validation", "unvalidated");
    text("scientific_acceptance", "EXCLUDED");
    root.object["solver_threads"] = J::integer(1);
    root.object["step_s"] = J::number(id.stepS);
    root.object["end_time_s"] = J::number(id.endTimeS);
    root.object["csv_file"] = J::string(csvFile);
    root.object["csv_bytes"] = J::integer(csvBytes);
    root.object["csv_rows"] = J::integer(impl_->samples.size());
    text("csv_sha256", csvSha256);
    root.object["accepted_steps"] = std::move(accepted);
    return dynamic_io::compact(root) + "\n";
}
fs::path prototypeManifestPathFor(const fs::path& csv) {
    return suffix(csv, ".manifest.json");
}
namespace {
PrototypeExportSummary exportRun(PrototypeInteractiveSession& session, const fs::path& output,
                                 const testing::PrototypeIoHook& hook) {
    require(!output.empty(), "empty output path");
    require(session.state().recordingComplete, "complete accepted session required");
    const auto& journal = session.journal();
    const auto csv = fs::absolute(output).lexically_normal();
    const auto partial = suffix(csv, ".partial"), manifest = prototypeManifestPathFor(csv),
               manifestPartial = suffix(manifest, ".partial");
    for (const auto& path : {csv, partial, manifest, manifestPartial})
        require(!present(path), "refusing existing artifact: " + utf8(path));
    bool csvPublished = false, manifestPublished = false;
    try {
        std::ofstream stream;
        stream.exceptions(std::ios::failbit | std::ios::badbit);
        stream.open(partial, std::ios::binary | std::ios::trunc);
        stream << header(journal);
        for (const auto& sample : journal.samples()) {
            if (hook)
                hook(sample->acceptedSteps() ? testing::PrototypeIoPhase::AcceptedWrite : testing::PrototypeIoPhase::InitialWrite,
                     sample->acceptedSteps());
            stream << row(*sample);
            stream.flush();
        }
        if (hook)
            hook(testing::PrototypeIoPhase::Flush, journal.samples().back()->acceptedSteps());
        stream.flush();
        if (hook)
            hook(testing::PrototypeIoPhase::Close, journal.samples().back()->acceptedSteps());
        stream.close();
        const auto csvBytes = fs::file_size(partial);
        const auto csvHash = common::sha256File(partial);
        const auto manifestBytes = journal.manifest(utf8(csv.filename()), csvBytes, csvHash);
        if (hook)
            hook(testing::PrototypeIoPhase::ManifestWrite, journal.samples().back()->acceptedSteps());
        write(manifestPartial, manifestBytes);
        PrototypeExportSummary summary{csv, manifest, journal.samples().size(), csvBytes, csvHash};
        require(!present(csv), "CSV appeared during recording");
        fs::rename(partial, csv);
        csvPublished = true;
        if (hook)
            hook(testing::PrototypeIoPhase::ManifestPublish, journal.samples().back()->acceptedSteps());
        require(!present(manifest), "manifest appeared during recording");
        fs::rename(manifestPartial, manifest);
        manifestPublished = true;
        return summary;
    } catch (...) {
        std::error_code ignored;
        fs::remove(partial, ignored);
        fs::remove(manifestPartial, ignored);
        if (csvPublished)
            fs::remove(csv, ignored);
        if (manifestPublished)
            fs::remove(manifest, ignored);
        throw;
    }
}
} // namespace
PrototypeExportSummary exportPrototypeCompleted(PrototypeInteractiveSession& session, const fs::path& output) {
    return exportRun(session, output, {});
}
namespace testing {
PrototypeExportSummary exportPrototypeCompleted(PrototypeInteractiveSession& session, const fs::path& output,
                                                const PrototypeIoHook& hook) {
    return exportRun(session, output, hook);
}
} // namespace testing
} // namespace vehicle::app
