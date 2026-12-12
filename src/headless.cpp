#include "cycle_import.hpp"
#include "prototype_session_config.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle/dynamic_recording.hpp"
#include "vehicle/experiment_report.hpp"
#include "vehicle/paired_experiment.hpp"
#include "vehicle/prototype_recording.hpp"
#include "vehicle/prototype_report.hpp"
#include "vehicle/prototype_study.hpp"
#include <charconv>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
namespace app = vehicle::app;
namespace common = vehicle::common;
namespace dynamic_io = vehicle::dynamic_io;
namespace fs = std::filesystem;
namespace prototype = vehicle::prototype;
namespace prototype_io = vehicle::prototype_io;
using dynamic_io::Json;

inline constexpr std::string_view prototypeRunManifestSchema = "prototype-run-1";
inline constexpr std::string_view prototypeStudyCliSchema = "prototype-study-1";

std::size_t prototypeRecordingCapacity(const app::PrototypeSessionDefinition& definition) {
    const auto count = std::ceil(definition.endTimeS / definition.stepS);
    if (!std::isfinite(count) || count < 1 ||
        count > static_cast<double>(common::replayRowLimit - 1))
        throw std::invalid_argument("prototype config: accepted-step count exceeds the recording limit");
    return static_cast<std::size_t>(count) + 1;
}

void prototypeFinish(app::PrototypeInteractiveSession& session) {
    session.start();
    while (session.state().phase != app::PrototypeSessionPhase::Completed)
        session.step();
    session.complete();
}

bool prototypePathPresent(const fs::path& path) {
    std::error_code error;
    const auto status = fs::symlink_status(path, error);
    if (error && error != std::errc::no_such_file_or_directory &&
        error != std::errc::not_a_directory)
        throw fs::filesystem_error("Cannot inspect prototype artifact", path, error);
    return status.type() != fs::file_type::not_found && status.type() != fs::file_type::none;
}

void prototypeWriteFile(const fs::path& path, std::string_view bytes) {
    std::ofstream stream;
    stream.exceptions(std::ios::failbit | std::ios::badbit);
    stream.open(path, std::ios::binary | std::ios::trunc);
    stream.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    stream.flush();
    stream.close();
}

std::string prototypeRunManifest(std::string_view sessionManifest,
                                 std::string_view configBytes,
                                 std::string_view definitionBytes) {
    auto manifest = dynamic_io::parse(sessionManifest);
    manifest.object["manifest_schema"] = Json::string(std::string(prototypeRunManifestSchema));
    manifest.object["prototype_config"] = Json::string(std::string(configBytes));
    manifest.object["prototype_definition"] = Json::string(std::string(definitionBytes));
    manifest.object["prototype_config_sha256"] = Json::string(common::sha256(configBytes));
    manifest.object["prototype_definition_sha256"] =
        Json::string(common::sha256(definitionBytes));
    return dynamic_io::compact(manifest) + "\n";
}

void prototypePublish(app::PrototypeInteractiveSession& session, const fs::path& output,
                      std::string_view configBytes, std::string_view definitionBytes) {
    const auto finalCsv = fs::absolute(output).lexically_normal();
    if (!finalCsv.has_filename())
        throw std::invalid_argument("prototype output requires a filename");
    const auto finalManifest = app::prototypeManifestPathFor(finalCsv);
    if (prototypePathPresent(finalCsv) || prototypePathPresent(finalManifest))
        throw std::runtime_error("refusing to replace an existing prototype artifact");

    common::ScratchDirectory staging(finalCsv.parent_path());
    const auto filename = common::pathUtf8(finalCsv.filename());
    const auto stagedCsv = staging.file(filename);
    const auto stagedManifest = staging.file(filename + ".manifest.json");
    (void)app::exportPrototypeCompleted(session, stagedCsv);
    prototypeWriteFile(stagedManifest,
                       prototypeRunManifest(
                           common::readFileBounded(stagedManifest, common::metadataByteLimit),
                           configBytes, definitionBytes));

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

PrototypeReplayResult replayPrototype(const fs::path& manifestPath) {
    try {
        const auto manifest = dynamic_io::parse(
            common::readFileBounded(manifestPath, common::metadataByteLimit));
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
        if (manifest.at("manifest_schema").str() != prototypeRunManifestSchema)
            throw std::runtime_error("unsupported prototype manifest schema");
        const auto configBytes = manifest.at("prototype_config").str();
        const auto definitionBytes = manifest.at("prototype_definition").str();
        if (common::sha256(configBytes) != manifest.at("prototype_config_sha256").str() ||
            common::sha256(definitionBytes) !=
                manifest.at("prototype_definition_sha256").str())
            throw std::runtime_error("prototype manifest embedded input hash mismatch");
        const auto config = dynamic_io::parse(configBytes);
        auto definition = prototype_io::parseSessionConfig(config, definitionBytes);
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
        prototypeFinish(session);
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
    } catch (const std::exception& error) {
        throw std::runtime_error("prototype replay manifest: " + std::string(error.what()));
    }
}

bool isPrototypeRunManifest(const fs::path& path) {
    std::string schema;
    try {
        const auto manifest = dynamic_io::parse(
            common::readFileBounded(path, common::metadataByteLimit));
        auto found = manifest.object.find("manifest_schema");
        if (found != manifest.object.end() && found->second.kind == Json::Kind::String)
            schema = found->second.str();
    } catch (...) {
        return false;
    }
    if (schema == prototypeRunManifestSchema)
        return true;
    if (schema.starts_with("prototype-"))
        throw std::runtime_error("unsupported prototype manifest schema: " + schema);
    return false;
}

void runPrototypeCli(const fs::path& configPath, const fs::path& output) {
    const auto finalCsv = fs::absolute(output).lexically_normal();
    const auto finalManifest = app::prototypeManifestPathFor(finalCsv);
    if (prototypePathPresent(finalCsv) || prototypePathPresent(finalManifest))
        throw std::runtime_error("refusing to replace an existing prototype artifact");

    const auto configuration = prototype_io::loadSessionConfig(configPath);
    auto definition = prototype_io::parseSessionConfig(configuration.json, configuration.definitionBytes);
    const auto capacity = prototypeRecordingCapacity(definition);
    app::PrototypeInteractiveSession session(app::preparePrototype(std::move(definition)),
                                             capacity);
    prototypeFinish(session);
    prototypePublish(session, finalCsv, configuration.configBytes,
                     configuration.definitionBytes);

    const auto acceptedSteps = session.state().snapshot->acceptedSteps();
    const auto utf8 = finalCsv.u8string();
    std::cout << "Completed prototype model (scientific validation: UNVALIDATED; "
                 "scientific_acceptance=EXCLUDED); accepted_steps="
              << acceptedSteps << "; output=" << std::string(utf8.begin(), utf8.end())
              << " (+ .manifest.json)\n";
}

void applyJsonPatch(Json& target, const Json& patch) {
    if (patch.kind != Json::Kind::Object) {
        target = patch;
        return;
    }
    for (const auto& [key, value] : patch.object) {
        const auto existing = target.object.find(key);
        if (existing != target.object.end() && existing->second.kind == Json::Kind::Object &&
            value.kind == Json::Kind::Object)
            applyJsonPatch(existing->second, value);
        else
            target.object[key] = value;
    }
}

std::string zeroPadded(std::size_t value) {
    auto text = std::to_string(value);
    while (text.size() < 4)
        text.insert(text.begin(), '0');
    return text;
}

void writePrototypeStudyCaseConfig(const fs::path& path, const Json& config) {
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(path, std::ios::binary | std::ios::trunc);
    output << dynamic_io::compact(config) << '\n';
}

void writePrototypeStudyIndex(
    const fs::path& path,
    const std::map<std::string, std::string, std::less<>>& index) {
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(path, std::ios::binary | std::ios::trunc);
    output << "case_index,case_id,prototype_config,prototype_csv,prototype_manifest\n";
    for (const auto& row : index)
        output << row.second << '\n';
}

void runStudyCli(const fs::path& studyPath, const fs::path& outputDir) {
    if (fs::exists(outputDir))
        throw std::runtime_error("refusing to replace an existing study output directory");

    const auto studyBytes = common::readFileBounded(studyPath, common::metadataByteLimit);
    const auto studyJson = dynamic_io::parse(studyBytes);
    dynamic_io::keys(studyJson,
                     {"schema", "prototypeConfig", "matrix", "charge", "limits", "seed"});
    if (studyJson.at("schema").str() != prototypeStudyCliSchema)
        throw std::invalid_argument("prototype study: unsupported schema");

    auto prototypeConfigPath =
        common::utf8Path(studyJson.at("prototypeConfig").str());
    if (prototypeConfigPath.is_relative())
        prototypeConfigPath = studyPath.parent_path() / prototypeConfigPath;
    prototypeConfigPath = prototypeConfigPath.lexically_normal();
    const auto configuration = prototype_io::loadSessionConfig(prototypeConfigPath);
    const auto definitionPath = fs::absolute(configuration.definitionPath).lexically_normal();

    struct StudyEntry {
        std::string id;
        Json patch;
    };
    auto studyEntries = [&](const std::string& key) {
        const auto& entries = studyJson.at("matrix").at(key);
        if (entries.kind != Json::Kind::Array || entries.array.empty())
            throw std::invalid_argument(
                "prototype study: matrix." + key + " must be a nonempty array");
        std::vector<StudyEntry> result;
        result.reserve(entries.array.size());
        for (std::size_t i = 0; i < entries.array.size(); ++i) {
            dynamic_io::keys(entries.array[i], {"id"}, {"patch"});
            result.push_back({entries.array[i].at("id").str(),
                              entries.array[i].object.contains("patch")
                                  ? entries.array[i].object.at("patch")
                                  : Json{}});
        }
        return result;
    };
    const auto candidates = studyEntries("candidates");
    const auto scenarios = studyEntries("scenarios");
    const auto samples = studyEntries("samples");

    prototype::StudyMatrix matrix;
    for (const auto& value : candidates)
        matrix.candidates.push_back({value.id});
    for (const auto& value : scenarios)
        matrix.scenarios.push_back({value.id});
    for (const auto& value : samples)
        matrix.samples.push_back({value.id});

    prototype::StudyCharge charge;
    const auto& chargeJson = studyJson.at("charge");
    dynamic_io::keys(chargeJson, {"evaluations", "modelCalls", "diskBytes", "wallTimeMilliseconds"});
    charge.evaluations = chargeJson.at("evaluations").uint64();
    charge.modelCalls = chargeJson.at("modelCalls").uint64();
    charge.diskBytes = chargeJson.at("diskBytes").uint64();
    charge.wallTimeMilliseconds = chargeJson.at("wallTimeMilliseconds").uint64();

    prototype::StudyLimits limits;
    const auto& limitsJson = studyJson.at("limits");
    dynamic_io::keys(limitsJson,
                     {"evaluations", "modelCalls", "retries", "refinements", "diskBytes",
                      "wallTimeMilliseconds"});
    limits.evaluations = limitsJson.at("evaluations").uint64();
    limits.modelCalls = limitsJson.at("modelCalls").uint64();
    limits.retries = limitsJson.at("retries").uint64();
    limits.refinements = limitsJson.at("refinements").uint64();
    limits.diskBytes = limitsJson.at("diskBytes").uint64();
    limits.wallTimeMilliseconds = limitsJson.at("wallTimeMilliseconds").uint64();

    const auto seed = studyJson.at("seed").uint64();
    const prototype::PrototypeStudy study(matrix, charge, limits, seed);
    fs::create_directories(outputDir);
    std::map<std::string, std::pair<std::size_t, fs::path>, std::less<>> caseConfigs;
    std::map<std::string, fs::path, std::less<>> caseCsvPaths;
    for (std::size_t i = 0; i < study.cases().size(); ++i) {
        const auto& studyCase = study.cases()[i];
        const auto suffix = zeroPadded(i);
        const auto caseConfigPath =
            outputDir / ("case-" + suffix + ".prototype.json");
        const auto caseCsvPath = outputDir / ("case-" + suffix + ".csv");
        Json caseConfig = configuration.json;
        applyJsonPatch(caseConfig, candidates[studyCase.candidateIndex].patch);
        applyJsonPatch(caseConfig, scenarios[studyCase.scenarioIndex].patch);
        applyJsonPatch(caseConfig, samples[studyCase.sampleIndex].patch);
        caseConfig.object["configurationId"] =
            Json::string(configuration.json.at("configurationId").str() +
                         "-case-" + suffix);
        caseConfig.object["definitionPath"] = Json::string(common::pathUtf8(definitionPath));
        writePrototypeStudyCaseConfig(caseConfigPath, caseConfig);
        caseConfigs.emplace(studyCase.id, std::pair{i, caseConfigPath});
        caseCsvPaths.emplace(studyCase.id, caseCsvPath);
    }

    const prototype::StudyExecutor executor =
        [&](const prototype::StudyCase& studyCase, const prototype::StudyLaunch&,
            prototype::StudyCancellation&) {
            runPrototypeCli(caseConfigs.at(studyCase.id).second,
                            caseCsvPaths.at(studyCase.id));
            prototype::StudyAttemptResult result;
            result.constraints = {
                {"finite_run", prototype::ConstraintState::Pass, prototype::ConstraintExecution::Complete, prototype::ConstraintIssue::None, "", true, false, {}, {}}};
            return result;
        };
    prototype::StudyCancellation cancellation;
    const auto result = study.run(executor, cancellation);
    if (result.status != prototype::StudyRunStatus::Complete)
        throw std::runtime_error("prototype study did not complete all cases");

    std::map<std::string, std::string, std::less<>> index;
    const auto packagePath = [&](const fs::path& path) {
        const auto relative = fs::relative(path, outputDir).generic_u8string();
        return std::string(reinterpret_cast<const char*>(relative.data()),
                           relative.size());
    };
    for (const auto& record : result.checkpoint.cases) {
        const auto& paths = caseConfigs.at(record.studyCase.id);
        index.emplace(record.studyCase.id,
                      zeroPadded(paths.first) + "," + record.studyCase.id + "," +
                          packagePath(paths.second) + "," +
                          packagePath(caseCsvPaths.at(record.studyCase.id)) + "," +
                          packagePath(app::prototypeManifestPathFor(
                              caseCsvPaths.at(record.studyCase.id))));
    }
    writePrototypeStudyIndex(outputDir / "study-index.csv", index);

    prototype::PrototypeReportManifestInput package;
    package.studyId = study.id();
    package.seed = seed;
    package.artifacts.push_back({"study-index", "study_index",
                                 outputDir / "study-index.csv",
                                 prototype::PrototypeArtifactLicense::ProjectGenerated});
    for (const auto& record : result.checkpoint.cases) {
        const auto& paths = caseConfigs.at(record.studyCase.id);
        const auto suffix = zeroPadded(paths.first);
        const auto configId = "case-" + suffix + "-config";
        const auto csvId = "case-" + suffix + "-csv";
        const auto manifestId = "case-" + suffix + "-manifest";
        package.artifacts.push_back(
            {configId, "prototype_config", paths.second,
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.artifacts.push_back(
            {csvId, "prototype_csv", caseCsvPaths.at(record.studyCase.id),
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.artifacts.push_back(
            {manifestId, "prototype_run_manifest",
             app::prototypeManifestPathFor(caseCsvPaths.at(record.studyCase.id)),
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.cases.push_back(
            {record.studyCase.id, record.studyCase.candidateId, record.studyCase.scenarioId, record.studyCase.sampleId, {configId, csvId, manifestId}});
    }
    prototype::writePrototypeReportManifest(outputDir / "study.manifest.json",
                                            package);
    std::cout << "Completed prototype study; scientific_acceptance=EXCLUDED; cases="
              << result.checkpoint.cases.size() << "; output_dir="
              << common::pathUtf8(outputDir)
              << "; manifest=" << common::pathUtf8(outputDir / "study.manifest.json")
              << '\n';
}
} // namespace

double cycleNumber(std::string_view text, std::string_view option) {
    if (!text.empty() && text.front() == '+') {
        text.remove_prefix(1);
        if (!text.empty() && (text.front() == '+' || text.front() == '-'))
            throw std::invalid_argument("Invalid numeric sign for " + std::string(option));
    }
    double value = 0;
    const auto parsed = std::from_chars(text.data(), text.data() + text.size(), value);
    if (parsed.ec != std::errc{} || parsed.ptr != text.data() + text.size() || !std::isfinite(value))
        throw std::invalid_argument("Invalid finite number for " + std::string(option));
    return value;
}

vehicle::cycle::RoadLoad cycleRoadLoad(std::string_view text, double mass) {
    const auto first = text.find(','), second = text.find(',', first == std::string_view::npos ? 0 : first + 1);
    if (first == std::string_view::npos || second == std::string_view::npos ||
        text.find(',', second + 1) != std::string_view::npos)
        throw std::invalid_argument("--road-load requires exactly A,B,C in SI");
    return {cycleNumber(text.substr(0, first), "--road-load A"),
            cycleNumber(text.substr(first + 1, second - first - 1), "--road-load B"),
            cycleNumber(text.substr(second + 1), "--road-load C"), mass};
}

template <class Character>
std::string asciiArgument(const Character* argument) {
    std::string result;
    for (; *argument; ++argument) {
        const auto value = static_cast<unsigned long>(*argument);
        if (value > 127)
            throw std::invalid_argument("Options and numeric values must be ASCII");
        result.push_back(static_cast<char>(value));
    }
    return result;
}

template <class Character>
int run(int argc, Character** argv) {
    bool reportMode = false;
    try {
        // Scan the entire native argument sequence before help or any old
        // option parser can discard a conflicting new production intent.
        const auto is = [](const Character* value, std::string_view token) {
            std::size_t i = 0;
            while (value[i] && i < token.size() && value[i] == static_cast<Character>(token[i]))
                ++i;
            return i == token.size() && !value[i];
        };
        bool dynamicIntent = false, prototypeIntent = false, replayIntent = false,
             reportIntent = false, pairedIntent = false, studyIntent = false,
             prototypeReportIntent = false, prototypeBundleIntent = false;
        for (int i = 1; i < argc; ++i) {
            dynamicIntent |= is(argv[i], "--dynamic-config") ||
                             (is(argv[i], "--model") && i + 1 < argc && is(argv[i + 1], "dynamic"));
            prototypeIntent |= is(argv[i], "--prototype-config") ||
                               (is(argv[i], "--model") && i + 1 < argc &&
                                is(argv[i + 1], "prototype"));
            replayIntent |= is(argv[i], "--replay");
            studyIntent |= is(argv[i], "--prototype-study");
            prototypeReportIntent |= is(argv[i], "--prototype-report");
            prototypeBundleIntent |= is(argv[i], "--prototype-bundle");
            reportIntent |= is(argv[i], "--report-a") || is(argv[i], "--report-b") || is(argv[i], "--report-html");
            pairedIntent |= is(argv[i], "--compare-dir") || is(argv[i], "--cda-a-m2") || is(argv[i], "--cda-b-m2") ||
                            is(argv[i], "--body-a") || is(argv[i], "--body-b");
        }
        if (prototypeReportIntent || prototypeBundleIntent) {
            reportMode = true;
            if (prototypeReportIntent && prototypeBundleIntent)
                throw std::invalid_argument(
                    "--prototype-report and --prototype-bundle are mutually exclusive");
            const std::string manifestOption =
                prototypeReportIntent ? "--prototype-report" : "--prototype-bundle";
            const std::string outputOption =
                prototypeReportIntent ? "--report-output" : "--output-dir";
            std::filesystem::path manifest, output;
            bool haveManifest = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != manifestOption && option != outputOption)
                    throw std::invalid_argument("Prototype package mode forbids option " +
                                                option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing prototype package value for " +
                                                option);
                if (option == manifestOption) {
                    if (haveManifest)
                        throw std::invalid_argument("Duplicate " + manifestOption);
                    haveManifest = true;
                    manifest = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate " + outputOption);
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!haveManifest || !haveOutput)
                throw std::invalid_argument(
                    "Prototype package requires " + manifestOption +
                    " path and " + outputOption + " path");
            if (prototypeReportIntent) {
                prototype::writePrototypeReport({manifest, output});
                std::cout << "Prototype report published after manifest and artifact "
                             "integrity checks; scientific_acceptance=EXCLUDED.\n";
            } else {
                prototype::writePrototypeReportBundle({manifest, output});
                std::cout << "Prototype report bundle published; "
                             "scientific_acceptance=EXCLUDED; replayable=integrity-bound.\n";
            }
            return 0;
        }
        if (studyIntent) {
            std::filesystem::path config, output;
            bool haveStudy = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--prototype-study" && option != "--output-dir")
                    throw std::invalid_argument("Prototype study forbids option " + option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing prototype study value for " + option);
                if (option == "--prototype-study") {
                    if (haveStudy)
                        throw std::invalid_argument("Duplicate --prototype-study");
                    haveStudy = true;
                    config = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --output-dir");
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!haveStudy || !haveOutput)
                throw std::invalid_argument(
                    "Prototype study requires --prototype-study path --output-dir NEW_DIR");
            runStudyCli(config, output);
            return 0;
        }
        if (prototypeIntent) {
            std::filesystem::path config, output;
            bool model = false, haveConfig = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--model" && option != "--prototype-config" && option != "--output")
                    throw std::invalid_argument("Prototype run forbids option " + option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing prototype value for " + option);
                if (option == "--model") {
                    if (model || !is(argv[i], "prototype"))
                        throw std::invalid_argument("--model prototype required exactly once");
                    model = true;
                } else if (option == "--prototype-config") {
                    if (haveConfig)
                        throw std::invalid_argument("Duplicate --prototype-config");
                    haveConfig = true;
                    config = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --output");
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!model || !haveConfig || !haveOutput)
                throw std::invalid_argument(
                    "Prototype run requires --model prototype --prototype-config path --output new.csv");
            runPrototypeCli(config, output);
            return 0;
        }
        if (pairedIntent) {
            vehicle::app::PairRequest request;
            vehicle::app::Options common;
            std::filesystem::path directory;
            std::set<std::string> seen;
            std::set<std::string> physicalFields;
            for (int i = 1; i < argc; ++i) {
                const auto key = asciiArgument(argv[i]);
                if (!seen.insert(key).second)
                    throw std::invalid_argument("Duplicate paired option " + key);
                const auto canonical = key == "--steer" ? "--steer-rad" : key == "--tire-pressure" ? "--tire-pressure-pa"
                                                                      : key == "--ambient"         ? "--ambient-k"
                                                                                                   : key;
                if (!physicalFields.insert(canonical).second ||
                    (key == "--ambient" && !physicalFields.insert("--road-temperature-k").second))
                    throw std::invalid_argument("Duplicate paired physical input or alias " + key);
                if (key == "--output" || key == "--replay" || key.starts_with("--report-") || key == "--perf-report" ||
                    key.starts_with("--cycle-") || key == "--road-load" || key == "--mass" || key == "--dynamic-config" ||
                    key == "--stop-after-steps" || key == "--aeromap" || key == "--aero-policy" || key == "--ride-height-m" ||
                    key == "--drag-area-m2" || key == "--help")
                    throw std::invalid_argument("Paired mode forbids " + key);
                if (++i >= argc || !*argv[i] || (argv[i][0] == static_cast<Character>('-') && argv[i][1] == static_cast<Character>('-')))
                    throw std::invalid_argument("Missing paired value for " + key);
                if (key == "--compare-dir")
                    directory = std::filesystem::path(argv[i]);
                else if (key == "--cda-a-m2")
                    request.dragAreaAM2 = cycleNumber(asciiArgument(argv[i]), key);
                else if (key == "--cda-b-m2")
                    request.dragAreaBM2 = cycleNumber(asciiArgument(argv[i]), key);
                else if (key == "--body-a")
                    request.bodyA = asciiArgument(argv[i]);
                else if (key == "--body-b")
                    request.bodyB = asciiArgument(argv[i]);
                else
                    common.emplace_back(key, asciiArgument(argv[i]));
            }
            if (directory.empty() || !seen.contains("--model") || !seen.contains("--cda-a-m2") || !seen.contains("--cda-b-m2"))
                throw std::invalid_argument("Paired run requires --compare-dir NEW_DIR --model legacy|extended --cda-a-m2 A --cda-b-m2 B");
            request.common = vehicle::app::parseOptions(common);
            vehicle::app::PairedExperiment pair(std::move(request));
            pair.start();
            while (pair.frame().status == vehicle::RunStatus::Running)
                pair.advance();
            if (pair.frame().status != vehicle::RunStatus::Completed)
                throw std::runtime_error(pair.frame().diagnostic);
            vehicle::app::exportPairBundle(pair, directory, "cli");
            std::cout << "Completed paired accepted-journal bundle; scientific_validation=unvalidated; t=" << pair.frame().a.timeS << " s\n";
            return 0;
        }
        if (reportIntent) {
            reportMode = true;
            vehicle::app::ExperimentReportRequest request;
            bool haveA = false, haveB = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--report-a" && option != "--report-b" && option != "--report-html")
                    throw std::invalid_argument("Report mode forbids option " + option);
                if (++i >= argc || !*argv[i] ||
                    (argv[i][0] == static_cast<Character>('-') && argv[i][1] == static_cast<Character>('-')))
                    throw std::invalid_argument("Missing report value for " + option + "; prefix dash-prefixed filenames with ./");
                const std::filesystem::path path(argv[i]);
                if (option == "--report-a") {
                    if (haveA)
                        throw std::invalid_argument("Duplicate --report-a");
                    haveA = true;
                    request.manifestA = path;
                } else if (option == "--report-b") {
                    if (haveB)
                        throw std::invalid_argument("Duplicate --report-b");
                    haveB = true;
                    request.manifestB = path;
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --report-html");
                    haveOutput = true;
                    request.outputHtml = path;
                }
            }
            if (!haveA || !haveOutput)
                throw std::invalid_argument("Report requires --report-a manifest [--report-b manifest] --report-html new.html");
            vehicle::app::writeExperimentReport(request);
            std::cout << "Offline record report written; integrity/display only; no recomputation or scientific validation performed.\n";
            return 0;
        }
        if (dynamicIntent) {
            std::filesystem::path config, output;
            bool model = false, haveConfig = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--model" && option != "--dynamic-config" && option != "--output")
                    throw std::invalid_argument("Dynamic intent forbids option " + option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing dynamic value for " + option);
                if (option == "--model") {
                    if (model || !is(argv[i], "dynamic"))
                        throw std::invalid_argument("--model dynamic required exactly once");
                    model = true;
                } else if (option == "--dynamic-config") {
                    if (haveConfig)
                        throw std::invalid_argument("Duplicate --dynamic-config");
                    haveConfig = true;
                    config = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --output");
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!model || !haveConfig || !haveOutput)
                throw std::invalid_argument("Dynamic run requires --model dynamic --dynamic-config path --output path");
            auto prepared = vehicle::app::prepareDynamic(config);
            const auto summary = vehicle::app::runDynamicToCsv(prepared, output);
            std::cout << "Completed dynamic recording; scientific_validation=unvalidated; t=" << summary.simulatedTimeS << '\n';
            return 0;
        }
        if (replayIntent) {
            if (argc != 3 || !is(argv[1], "--replay") || !*argv[2])
                throw std::invalid_argument("--replay requires exactly one manifest and no other options");
        }
        vehicle::app::Options options;
        std::filesystem::path output, replayManifest, perfReport, cycleFile;
        bool cycleMode = false, simulationOptions = false;
        std::optional<std::string> roadLoad;
        std::optional<double> mass;
        for (int i = 1; i < argc; ++i) {
            const std::string option = asciiArgument(argv[i]);
            if (option == "--help") {
                std::cout << "vehicle_cli --output file.csv [--powertrain electric|combustion] "
                             "[--model legacy|extended] [--duration seconds] [--throttle 0..1] [--brake 0..1] "
                             "[--initial-speed m/s] [--wind m/s] [--road-grade rise/run (-0.30..0.30)] [--ambient degC] [--payload kg] "
                             "[--altitude m] [--accessory W] [--tire-pressure kPa] [--road dry|wet|snow|ice] "
                             "[--steer deg] [--crosswind m/s] (extended lateral layer, assumed) "
                             "[--aeromap path --aero-policy scientific|exploratory --ride-height-m m] (extended only) "
                             "[--mass-kg kg] [--initial-engine-temperature-k K] [--initial-tire-temperature-k K] "
                             "[--ambient-k K] [--road-temperature-k K] [--tire-pressure-pa Pa] [--steer-rad rad] "
                             "[--step-s seconds] [--stop-after-steps N] "
                             "[--perf-report file.json]\n"
                             "  writes <output>.manifest.json next to the CSV\n"
                             "vehicle_cli --replay file.csv.manifest.json  (recompute and compare, max normalized "
                             "difference <= 1e-6)\n"
                             "vehicle_cli --cycle-energy cycle.txt --road-load A,B,C --mass kg\n"
                             "vehicle_cli --model dynamic --dynamic-config synthetic.json --output new.csv\n"
                             "vehicle_cli --model prototype --prototype-config prototype.json --output new.csv\n"
                             "  prototype.json may add battery, thermal and jointSolver; batteryTemperatureK is the fixed\n"
                             "  battery temperature only when battery is present and thermal is absent. Mechanical-only\n"
                             "  configs keep the guided mechanical integrator. Units, source and initial time are required\n"
                             "  on battery/thermal objects. scientific_acceptance=EXCLUDED\n"
                             "vehicle_cli --report-a A.csv.manifest.json [--report-b B.csv.manifest.json] --report-html new.html\n"
                             "vehicle_cli --prototype-report study.manifest.json --report-output new.html\n"
                             "vehicle_cli --prototype-bundle study.manifest.json --output-dir NEW_DIR\n"
                             "vehicle_cli --compare-dir NEW_DIR --model legacy|extended --cda-a-m2 A --cda-b-m2 B [--duration seconds] [--body-a coupe|fastback|track] [--body-b coupe|fastback|track]\n"
                             "  offline record display only; no recomputation or scientific validation; manifest1/2 only\n"
                             "  wheel-end energy, SI coefficients; no efficiency/regeneration/5-cycle adjustment;\n"
                             "  scientific_validation=unvalidated; cannot combine with simulation/replay options\n";
                return 0;
            }
            if (++i >= argc)
                throw std::invalid_argument("Missing value for " + option);
            if (option == "--cycle-energy") {
                if (cycleMode)
                    throw std::invalid_argument("Duplicate --cycle-energy");
                cycleMode = true;
                cycleFile = std::filesystem::path(argv[i]);
            } else if (option == "--road-load") {
                if (roadLoad)
                    throw std::invalid_argument("Duplicate --road-load");
                roadLoad = asciiArgument(argv[i]);
            } else if (option == "--mass") {
                if (mass)
                    throw std::invalid_argument("Duplicate --mass");
                mass = cycleNumber(asciiArgument(argv[i]), "--mass");
            } else {
                simulationOptions = true;
                if (option == "--output")
                    output = std::filesystem::path(argv[i]);
                else if (option == "--replay")
                    replayManifest = std::filesystem::path(argv[i]);
                else if (option == "--perf-report")
                    perfReport = std::filesystem::path(argv[i]);
                else if (option == "--aeromap") {
                    const auto path = std::filesystem::path(argv[i]).u8string();
                    options.emplace_back(option, std::string(path.begin(), path.end()));
                } else
                    options.emplace_back(option, asciiArgument(argv[i]));
            }
        }
        if (cycleMode || roadLoad || mass) {
            if (simulationOptions)
                throw std::invalid_argument("--cycle-energy is mutually exclusive with simulation/replay options");
            if (!cycleMode || cycleFile.empty() || !roadLoad || !mass)
                throw std::invalid_argument("--cycle-energy requires a file, --road-load A,B,C and --mass kg");
            const auto load = cycleRoadLoad(*roadLoad, *mass);
            if (load.equivalentMassKg <= 0)
                throw std::invalid_argument("--mass must be positive");
            const auto imported = vehicle::cycle::importCycle(cycleFile);
            const auto energy = vehicle::cycle::tractiveEnergy(imported.trace, load);
            std::cout << std::setprecision(17) << "cycle_sha256=" << imported.fileSha256
                      << "\nduration_s=" << energy.durationS << "\ndistance_m=" << energy.distanceM
                      << "\npositive_J=" << energy.positiveJ << "\nnegative_J=" << energy.negativeJ
                      << "\npositive_J_per_m=" << energy.positiveJPerM << "\nscientific_validation=unvalidated\n";
            return 0;
        }
        if (!replayManifest.empty()) {
            if (!output.empty() || !perfReport.empty() || !options.empty())
                throw std::invalid_argument("--replay takes no other options; the manifest is the frozen input");
            if (isPrototypeRunManifest(replayManifest)) {
                const auto result = replayPrototype(replayManifest);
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
            const auto result = vehicle::app::replay(replayManifest);
            std::cout << "Replay: hash_matches=" << result.hashMatches
                      << " structure_matches=" << result.structureMatches << " rows=" << result.rows
                      << " max_normalized_difference=" << result.maxNormalizedDifference
                      << (result.worstColumn.empty() ? "" : " (" + result.worstColumn + ")")
                      << " tolerance=" << vehicle::app::replayTolerance
                      << (result.passed ? " -> REPRODUCED" : " -> MISMATCH")
                      << " (reproducibility only; scientific validation: UNVALIDATED)\n";
            return result.passed ? 0 : 1;
        }
        const auto request = vehicle::app::parseOptions(options);
        if (output.empty())
            throw std::invalid_argument("--output is required");
        const auto wallStart = std::chrono::steady_clock::now();
        if (request.aeromap && request.aeromap->policy == "exploratory")
            std::cerr << "WARNING: explicit exploratory AeroMap " << request.aeromap->path
                      << "; provenance=" << request.aeromap->provenance
                      << "; clamping recorded, scientific_validation=unvalidated\n";
        const auto summary = vehicle::app::runToCsv(request, output);
        const double wallS = std::chrono::duration<double>(std::chrono::steady_clock::now() - wallStart).count();
        auto manifest = vehicle::app::describe(request, "cli");
        manifest.replayable = true;
        manifest.replayNote = "deterministic headless run from frozen options";
        vehicle::app::attachCsv(manifest, output);
        vehicle::app::writeManifest(manifest, vehicle::app::manifestPathFor(output));
        if (!perfReport.empty()) {
            // ACCEPTANCE section 3: simulated time / wall time over the whole
            // run loop, including per-step CSV recording (conservative).
            std::ofstream report;
            report.exceptions(std::ios::failbit | std::ios::badbit);
            report.open(perfReport, std::ios::out | std::ios::trunc);
            report << std::setprecision(17) << "{\n  \"model\": \"" << manifest.model << "\",\n  \"step_s\": "
                   << summary.stepS << ",\n  \"accepted_steps\": " << summary.acceptedSteps
                   << ",\n  \"simulated_time_s\": " << summary.simulatedTimeS << ",\n  \"wall_time_s\": " << wallS
                   << ",\n  \"realtime_ratio\": " << summary.simulatedTimeS / wallS
                   << ",\n  \"timed_scope\": \"run loop incl. per-step CSV write; excludes manifest hashing\"\n}\n";
            report.close();
        }
        const auto utf8 = output.u8string();
        std::cout << (manifest.executionStatus == "completed" ? "Completed " : "Recorded prefix of ")
                  << manifest.model << " model (scientific validation: UNVALIDATED); t="
                  << summary.simulatedTimeS << " s, speed=" << summary.finalSpeedMps
                  << " m/s; output=" << std::string(utf8.begin(), utf8.end()) << " (+ .manifest.json)\n";
        return 0;
    } catch (const vehicle::app::DynamicReplayError& error) {
        std::cerr << "Dynamic replay MISMATCH: " << error.what() << '\n';
        return 1;
    } catch (const std::invalid_argument& error) {
        std::cerr << "Configuration error: " << error.what() << '\n';
        return 2;
    } catch (const std::exception& error) {
        std::cerr << (reportMode ? "Offline report failed; no new complete report published: " : "Experiment failed; output may be incomplete: ") << error.what() << '\n';
        return 3;
    }
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    return run(argc, argv);
}
#else
int main(int argc, char** argv) {
    return run(argc, argv);
}
#endif
