#include "prototype_commands.hpp"
#include "prototype_session_config.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle/prototype_recording.hpp"
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <utility>

namespace vehicle::cli {
namespace {
namespace fs = std::filesystem;
using dynamic_io::Json;
inline constexpr std::string_view runManifestSchema = "prototype-run-1";

std::size_t recordingCapacity(const app::PrototypeSessionDefinition& definition) {
    const auto count = std::ceil(definition.endTimeS / definition.stepS);
    if (!std::isfinite(count) || count < 1 ||
        count > static_cast<double>(common::replayRowLimit - 1))
        throw std::invalid_argument("prototype config: accepted-step count exceeds the recording limit");
    return static_cast<std::size_t>(count) + 1;
}

void finish(app::PrototypeInteractiveSession& session) {
    session.start();
    while (session.state().phase != app::PrototypeSessionPhase::Completed)
        session.step();
    session.complete();
}

bool pathPresent(const fs::path& path) {
    std::error_code error;
    const auto status = fs::symlink_status(path, error);
    if (error && error != std::errc::no_such_file_or_directory &&
        error != std::errc::not_a_directory)
        throw fs::filesystem_error("Cannot inspect prototype artifact", path, error);
    return status.type() != fs::file_type::not_found && status.type() != fs::file_type::none;
}

// Check before starting an expensive run and again immediately before staging.
// Exclusive hard links below still protect against races after either check.
fs::path availableManifest(const fs::path& finalCsv) {
    const auto finalManifest = app::prototypeManifestPathFor(finalCsv);
    if (pathPresent(finalCsv) || pathPresent(finalManifest))
        throw std::runtime_error("refusing to replace an existing prototype artifact");
    return finalManifest;
}

void writeFile(const fs::path& path, std::string_view bytes) {
    std::ofstream stream;
    stream.exceptions(std::ios::failbit | std::ios::badbit);
    stream.open(path, std::ios::binary | std::ios::trunc);
    stream.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    stream.flush();
    stream.close();
}

std::string runManifest(std::string_view sessionManifest,
                        std::string_view configBytes,
                        std::string_view definitionBytes) {
    auto manifest = dynamic_io::parse(sessionManifest);
    manifest.object["manifest_schema"] = Json::string(std::string(runManifestSchema));
    manifest.object["prototype_config"] = Json::string(std::string(configBytes));
    manifest.object["prototype_definition"] = Json::string(std::string(definitionBytes));
    manifest.object["prototype_config_sha256"] = Json::string(common::sha256(configBytes));
    manifest.object["prototype_definition_sha256"] =
        Json::string(common::sha256(definitionBytes));
    return dynamic_io::compact(manifest) + "\n";
}

void publish(app::PrototypeInteractiveSession& session, const fs::path& finalCsv,
             const prototype_io::LoadedSessionConfig& input) {
    if (!finalCsv.has_filename())
        throw std::invalid_argument("prototype output requires a filename");
    const auto finalManifest = availableManifest(finalCsv);

    common::ScratchDirectory staging(finalCsv.parent_path());
    const auto filename = common::pathUtf8(finalCsv.filename());
    const auto stagedCsv = staging.file(filename);
    const auto stagedManifest = staging.file(filename + ".manifest.json");
    (void)app::exportPrototypeCompleted(session, stagedCsv);
    writeFile(stagedManifest,
              runManifest(
                  common::readFileBounded(stagedManifest, common::metadataByteLimit),
                  input.configBytes, input.definitionBytes));

    bool publishedCsv = false;
    try {
        fs::create_hard_link(stagedCsv, finalCsv);
        publishedCsv = true;
        fs::create_hard_link(stagedManifest, finalManifest);
    } catch (...) {
        if (publishedCsv) {
            std::error_code ignored;
            fs::remove(finalCsv, ignored);
        }
        throw;
    }
}

struct PrototypeReplayResult {
    bool passed{};
    std::uint64_t rows{};
    double maxNormalizedDifference{};
    bool hashMatches{}, structureMatches{};
};

app::PrototypeSessionDefinition embeddedDefinition(const Json& manifest) {
    dynamic_io::keys(manifest,
                     {"manifest_schema", "csv_schema", "backend", "integrator",
                      "configuration_sha256", "configuration_canonical_hex", "capability_sha256",
                      "source_sha256", "mechanical_configuration_sha256",
                      "electrical_configuration_sha256", "thermal_configuration_sha256",
                      "initial_snapshot_sha256", "parameter_provenance", "seed",
                      "execution_status", "recording_status", "recording_policy",
                      "scientific_validation", "scientific_acceptance", "solver_threads",
                      "step_s", "end_time_s", "csv_file", "csv_bytes", "csv_rows",
                      "csv_sha256", "accepted_steps", "prototype_config",
                      "prototype_definition", "prototype_config_sha256",
                      "prototype_definition_sha256"});
    const auto configBytes = manifest.at("prototype_config").str();
    const auto definitionBytes = manifest.at("prototype_definition").str();
    if (common::sha256(configBytes) != manifest.at("prototype_config_sha256").str() ||
        common::sha256(definitionBytes) !=
            manifest.at("prototype_definition_sha256").str())
        throw std::runtime_error("prototype manifest embedded input hash mismatch");
    const auto config = dynamic_io::parse(configBytes);
    return prototype_io::parseSessionConfig(config, definitionBytes);
}

PrototypeReplayResult replayRun(const fs::path& manifestPath, const Json& manifest) {
    auto definition = embeddedDefinition(manifest);
    const auto expectedRows = manifest.at("csv_rows").uint64();
    if (expectedRows == 0 || expectedRows > common::replayRowLimit + 1)
        throw std::runtime_error("prototype manifest row count outside the replay limit");
    const auto csvName = common::utf8Path(manifest.at("csv_file").str());
    if (csvName.empty() || csvName.has_parent_path())
        throw std::runtime_error("prototype manifest CSV must be a bare filename");
    const auto csvPath = manifestPath.parent_path() / csvName;
    const auto csvBytes = common::readFileBounded(csvPath, common::tableByteLimit);

    app::PrototypeInteractiveSession session(
        app::preparePrototype(std::move(definition)),
        static_cast<std::size_t>(expectedRows));
    finish(session);
    const auto& journal = session.journal();
    const auto recomputed = journal.bytes();
    PrototypeReplayResult result;
    result.rows = journal.samples().size();
    result.hashMatches =
        common::sha256(csvBytes) == manifest.at("csv_sha256").str();
    result.structureMatches =
        manifest.at("csv_bytes").uint64() == csvBytes.size() &&
        expectedRows == result.rows &&
        manifest.at("configuration_sha256").str() ==
            session.identity().canonicalSha256 &&
        manifest.at("capability_sha256").str() ==
            session.identity().capabilitySha256 &&
        manifest.at("source_sha256").str() ==
            session.identity().sourceSha256 &&
        manifest.at("mechanical_configuration_sha256").str() ==
            session.identity().mechanicalSha256 &&
        manifest.at("electrical_configuration_sha256").str() ==
            session.identity().electricalSha256 &&
        manifest.at("thermal_configuration_sha256").str() ==
            session.identity().thermalSha256 &&
        manifest.at("initial_snapshot_sha256").str() ==
            session.identity().initialSnapshotSha256 &&
        manifest.at("step_s").real() == session.identity().stepS &&
        manifest.at("end_time_s").real() == session.identity().endTimeS &&
        recomputed == csvBytes;
    const auto& accepted = manifest.at("accepted_steps");
    if (accepted.kind != Json::Kind::Array || accepted.array.size() + 1 != result.rows)
        result.structureMatches = false;
    else
        for (std::size_t i = 0; i < accepted.array.size(); ++i) {
            const auto& step = accepted.array[i];
            dynamic_io::keys(step, {"accepted_step", "time_s", "snapshot_sha256"});
            if (step.at("accepted_step").uint64() != i + 1 ||
                step.at("time_s").real() != journal.samples()[i + 1]->timeS() ||
                step.at("snapshot_sha256").str() !=
                    journal.samples()[i + 1]->sha256())
                result.structureMatches = false;
        }
    result.passed = result.hashMatches && result.structureMatches;
    result.maxNormalizedDifference = result.passed ? 0 : 1;
    return result;
}
} // namespace

std::optional<int> tryReplayPrototype(const fs::path& manifestPath) {
    // Keep the same bounded bytes for schema dispatch and replay. Non-prototype
    // formats, including malformed input, retain their existing replay diagnostics.
    Json manifest;
    try {
        manifest = dynamic_io::parse(common::readFileBounded(manifestPath, common::metadataByteLimit));
    } catch (const std::invalid_argument&) {
        return std::nullopt;
    } catch (const std::runtime_error&) {
        return std::nullopt;
    }
    const auto found = manifest.object.find("manifest_schema");
    if (found == manifest.object.end() || found->second.kind != Json::Kind::String)
        return std::nullopt;
    const auto schema = found->second.str();
    if (schema != runManifestSchema) {
        if (schema.starts_with("prototype-"))
            throw std::runtime_error("unsupported prototype manifest schema: " + schema);
        return std::nullopt;
    }

    PrototypeReplayResult result;
    try {
        result = replayRun(manifestPath, manifest);
    } catch (const std::exception& error) {
        throw std::runtime_error("prototype replay manifest: " + std::string(error.what()));
    }
    std::cout << "Prototype replay: hash_matches=" << result.hashMatches
              << " structure_matches=" << result.structureMatches
              << " rows=" << result.rows
              << " max_normalized_difference="
              << result.maxNormalizedDifference
              << " tolerance=" << vehicle::app::replayTolerance
              << (result.passed ? " -> REPRODUCED" : " -> MISMATCH")
              << " (reproducibility only; scientific validation: UNVALIDATED; "
                 "scientific_acceptance=EXCLUDED)\n";
    return result.passed ? 0 : 1;
}

void runPrototype(const fs::path& configPath, const fs::path& output) {
    const auto finalCsv = fs::absolute(output).lexically_normal();
    (void)availableManifest(finalCsv);

    const auto configuration = prototype_io::loadSessionConfig(configPath);
    auto definition = prototype_io::parseSessionConfig(configuration.json, configuration.definitionBytes);
    const auto capacity = recordingCapacity(definition);
    app::PrototypeInteractiveSession session(app::preparePrototype(std::move(definition)),
                                             capacity);
    finish(session);
    publish(session, finalCsv, configuration);

    const auto acceptedSteps = session.state().snapshot->acceptedSteps();
    const auto utf8 = finalCsv.u8string();
    std::cout << "Completed prototype model (scientific validation: UNVALIDATED; "
                 "scientific_acceptance=EXCLUDED); accepted_steps="
              << acceptedSteps << "; output=" << std::string(utf8.begin(), utf8.end())
              << " (+ .manifest.json)\n";
}
} // namespace vehicle::cli
