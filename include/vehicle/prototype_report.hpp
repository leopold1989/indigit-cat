#pragma once

#include <cstdint>
#include <filesystem>
#include <string>
#include <string_view>
#include <vector>

// Application-layer package/report contract for a completed prototype study.
// Every artifact is hash-verified before display or publication.
namespace vehicle::prototype {

inline constexpr std::string_view prototypeReportManifestSchema =
    "prototype-report-manifest-1";

enum class PrototypeArtifactLicense { ProjectGenerated,
                                      Authorized };

struct PrototypeReportArtifact {
    std::string id;
    std::string kind;
    std::filesystem::path sourcePath;
    PrototypeArtifactLicense license = PrototypeArtifactLicense::ProjectGenerated;
};

struct PrototypeReportCase {
    std::string id;
    std::string candidateId;
    std::string scenarioId;
    std::string sampleId;
    std::vector<std::string> artifactIds;
};

struct PrototypeReportEntry {
    std::string id;
    std::string label;
    std::string value;
    std::string unit;
    std::string caseId;
    std::string parameterId;
    std::string evidenceId;
};

// Only non-sensitive descriptive metadata is retained. The path and bytes of
// an omitted original never enter the report package.
struct PrototypeOmittedOriginal {
    std::string kind;
    std::string description;
    std::string reason;
};

struct PrototypeReportManifestInput {
    std::string studyId;
    std::uint64_t seed = 0;
    std::string engineeringStatus = "complete";
    std::string scientificStatus = "EXCLUDED";
    std::string commercialStatus = "EXCLUDED";
    std::vector<PrototypeReportArtifact> artifacts;
    std::vector<PrototypeReportCase> cases;
    std::vector<PrototypeReportEntry> bom;
    std::vector<PrototypeReportEntry> layout;
    std::vector<PrototypeReportEntry> goals;
    std::vector<PrototypeReportEntry> residuals;
    std::vector<PrototypeReportEntry> front;
    std::vector<PrototypeReportEntry> uncertainty;
    std::vector<PrototypeReportEntry> measurements;
    std::vector<PrototypeOmittedOriginal> omittedOriginals;
};

struct PrototypeReportRequest {
    std::filesystem::path manifest;
    std::filesystem::path outputHtml;
};

struct PrototypeReportBundleRequest {
    std::filesystem::path manifest;
    std::filesystem::path outputDir;
};

// Computes artifact size/SHA-256 values and writes a new manifest next to the
// referenced files. The manifest identity covers every field except itself.
void writePrototypeReportManifest(
    const std::filesystem::path& manifestPath,
    const PrototypeReportManifestInput& input);

// Verifies manifest identity, path containment, artifact bytes and SHA-256
// before atomically publishing a new HTML report.
void writePrototypeReport(const PrototypeReportRequest& request);

// Verifies the same contract, copies only manifest-authorized artifacts,
// writes a self-contained report and replay metadata, then publishes the
// complete directory atomically. Existing output directories are not replaced.
void writePrototypeReportBundle(const PrototypeReportBundleRequest& request);

} // namespace vehicle::prototype
