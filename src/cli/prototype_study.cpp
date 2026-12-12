#include "prototype_commands.hpp"
#include "prototype_session_config.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/prototype_recording.hpp"
#include "vehicle/prototype_report.hpp"
#include "vehicle/prototype_study.hpp"
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace vehicle::cli {
namespace {
namespace fs = std::filesystem;
using dynamic_io::Json;
inline constexpr std::string_view prototypeStudyCliSchema = "prototype-study-1";

struct CaseFiles {
    std::string suffix;
    fs::path config, csv;
};
using CaseFilesById = std::map<std::string, CaseFiles, std::less<>>;

struct CasePatches {
    std::vector<Json> candidates, scenarios, samples;
};

// Each axis and its patches use the same positional indices as the study planner.
std::vector<Json> readAxis(const Json& matrix, const std::string& key, auto& axis) {
    const auto& entries = matrix.at(key);
    if (entries.kind != Json::Kind::Array || entries.array.empty())
        throw std::invalid_argument("prototype study: matrix." + key + " must be a nonempty array");
    std::vector<Json> patches;
    patches.reserve(entries.array.size());
    axis.reserve(entries.array.size());
    for (const auto& entry : entries.array) {
        dynamic_io::keys(entry, {"id"}, {"patch"});
        axis.push_back({entry.at("id").str()});
        const auto patch = entry.object.find("patch");
        patches.push_back(patch == entry.object.end() ? Json{} : patch->second);
    }
    return patches;
}

prototype::StudyCharge readCharge(const Json& chargeJson) {
    prototype::StudyCharge charge;
    dynamic_io::keys(chargeJson, {"evaluations", "modelCalls", "diskBytes", "wallTimeMilliseconds"});
    charge.evaluations = chargeJson.at("evaluations").uint64();
    charge.modelCalls = chargeJson.at("modelCalls").uint64();
    charge.diskBytes = chargeJson.at("diskBytes").uint64();
    charge.wallTimeMilliseconds = chargeJson.at("wallTimeMilliseconds").uint64();
    return charge;
}

prototype::StudyLimits readLimits(const Json& limitsJson) {
    prototype::StudyLimits limits;
    dynamic_io::keys(limitsJson,
                     {"evaluations", "modelCalls", "retries", "refinements", "diskBytes",
                      "wallTimeMilliseconds"});
    limits.evaluations = limitsJson.at("evaluations").uint64();
    limits.modelCalls = limitsJson.at("modelCalls").uint64();
    limits.retries = limitsJson.at("retries").uint64();
    limits.refinements = limitsJson.at("refinements").uint64();
    limits.diskBytes = limitsJson.at("diskBytes").uint64();
    limits.wallTimeMilliseconds = limitsJson.at("wallTimeMilliseconds").uint64();
    return limits;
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

CaseFilesById writeCases(const prototype::PrototypeStudy& study,
                         const prototype_io::LoadedSessionConfig& configuration,
                         const CasePatches& patches, const fs::path& outputDir) {
    fs::create_directories(outputDir);
    CaseFilesById files;
    for (std::size_t i = 0; i < study.cases().size(); ++i) {
        const auto& studyCase = study.cases()[i];
        const auto suffix = zeroPadded(i);
        const auto caseConfigPath =
            outputDir / ("case-" + suffix + ".prototype.json");
        const auto caseCsvPath = outputDir / ("case-" + suffix + ".csv");
        Json caseConfig = configuration.json;
        applyJsonPatch(caseConfig, patches.candidates[studyCase.candidateIndex]);
        applyJsonPatch(caseConfig, patches.scenarios[studyCase.scenarioIndex]);
        applyJsonPatch(caseConfig, patches.samples[studyCase.sampleIndex]);
        caseConfig.object["configurationId"] =
            Json::string(configuration.json.at("configurationId").str() +
                         "-case-" + suffix);
        caseConfig.object["definitionPath"] = Json::string(common::pathUtf8(configuration.definitionPath));
        writePrototypeStudyCaseConfig(caseConfigPath, caseConfig);
        files.emplace(studyCase.id, CaseFiles{suffix, caseConfigPath, caseCsvPath});
    }
    return files;
}

prototype::StudyRunResult executeCases(const prototype::PrototypeStudy& study, const CaseFilesById& files) {
    const prototype::StudyExecutor executor =
        [&](const prototype::StudyCase& studyCase, const prototype::StudyLaunch&,
            prototype::StudyCancellation&) {
            const auto& paths = files.at(studyCase.id);
            runPrototype(paths.config, paths.csv);
            prototype::StudyAttemptResult result;
            result.constraints = {
                {"finite_run", prototype::ConstraintState::Pass, prototype::ConstraintExecution::Complete, prototype::ConstraintIssue::None, "", true, false, {}, {}}};
            return result;
        };
    prototype::StudyCancellation cancellation;
    auto result = study.run(executor, cancellation);
    if (result.status != prototype::StudyRunStatus::Complete)
        throw std::runtime_error("prototype study did not complete all cases");
    return result;
}

void writeStudyIndex(const fs::path& outputDir, const prototype::StudyCheckpoint& checkpoint,
                     const CaseFilesById& files) {
    // The index is ordered by case ID. Report artifacts below retain checkpoint order.
    std::map<std::string, std::string, std::less<>> index;
    const auto packagePath = [&](const fs::path& path) {
        const auto relative = fs::relative(path, outputDir).generic_u8string();
        return std::string(reinterpret_cast<const char*>(relative.data()),
                           relative.size());
    };
    for (const auto& record : checkpoint.cases) {
        const auto& paths = files.at(record.studyCase.id);
        index.emplace(record.studyCase.id,
                      paths.suffix + "," + record.studyCase.id + "," +
                          packagePath(paths.config) + "," + packagePath(paths.csv) + "," +
                          packagePath(app::prototypeManifestPathFor(paths.csv)));
    }
    const auto path = outputDir / "study-index.csv";
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(path, std::ios::binary | std::ios::trunc);
    output << "case_index,case_id,prototype_config,prototype_csv,prototype_manifest\n";
    for (const auto& row : index)
        output << row.second << '\n';
}

void addReportCases(prototype::PrototypeReportManifestInput& package,
                    const prototype::StudyCheckpoint& checkpoint, const CaseFilesById& files) {
    for (const auto& record : checkpoint.cases) {
        const auto& paths = files.at(record.studyCase.id);
        const auto& suffix = paths.suffix;
        const auto configId = "case-" + suffix + "-config";
        const auto csvId = "case-" + suffix + "-csv";
        const auto manifestId = "case-" + suffix + "-manifest";
        package.artifacts.push_back(
            {configId, "prototype_config", paths.config,
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.artifacts.push_back(
            {csvId, "prototype_csv", paths.csv,
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.artifacts.push_back(
            {manifestId, "prototype_run_manifest",
             app::prototypeManifestPathFor(paths.csv),
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.cases.push_back(
            {record.studyCase.id, record.studyCase.candidateId, record.studyCase.scenarioId, record.studyCase.sampleId, {configId, csvId, manifestId}});
    }
}
} // namespace

void runPrototypeStudy(const fs::path& studyPath, const fs::path& outputDir) {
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
    auto configuration = prototype_io::loadSessionConfig(prototypeConfigPath);
    configuration.definitionPath = fs::absolute(configuration.definitionPath).lexically_normal();

    const auto& axes = studyJson.at("matrix");
    prototype::StudyMatrix matrix;
    const CasePatches patches{readAxis(axes, "candidates", matrix.candidates),
                              readAxis(axes, "scenarios", matrix.scenarios),
                              readAxis(axes, "samples", matrix.samples)};
    const auto charge = readCharge(studyJson.at("charge"));
    const auto limits = readLimits(studyJson.at("limits"));
    const auto seed = studyJson.at("seed").uint64();
    const prototype::PrototypeStudy study(matrix, charge, limits, seed);
    const auto files = writeCases(study, configuration, patches, outputDir);
    const auto result = executeCases(study, files);
    writeStudyIndex(outputDir, result.checkpoint, files);

    prototype::PrototypeReportManifestInput package;
    package.studyId = study.id();
    package.seed = seed;
    package.artifacts.push_back({"study-index", "study_index",
                                 outputDir / "study-index.csv",
                                 prototype::PrototypeArtifactLicense::ProjectGenerated});
    addReportCases(package, result.checkpoint, files);
    prototype::writePrototypeReportManifest(outputDir / "study.manifest.json",
                                            package);
    std::cout << "Completed prototype study; scientific_acceptance=EXCLUDED; cases="
              << result.checkpoint.cases.size() << "; output_dir="
              << common::pathUtf8(outputDir)
              << "; manifest=" << common::pathUtf8(outputDir / "study.manifest.json")
              << '\n';
}
} // namespace vehicle::cli
