#pragma once

#include "vehicle/extended.hpp"
#include "vehicle/simulation.hpp"
#include <array>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

// Minimal experiment manifest + replay (application layer, std-only; shared by
// vehicle_cli and vehicle_desktop). ARCHITECTURE section 9 subset: model and
// CSV schema versions, frozen run options, solver settings, seed, parameter
// provenance, CSV SHA-256, and execution status kept separate from scientific
// validation. Not an HDF5 package and not a validation claim.
namespace vehicle::app {

using Options = std::vector<std::pair<std::string, std::string>>;

struct FrozenStageAxis {
    std::string name; // U, beta, h, theta, phi, alpha
    bool active = false;
    std::vector<double> values;
};
struct FrozenAeroMap {
    std::string path, sha256, fnv1a64, schema, policy, provenance;
    std::optional<double> rideHeightM; // absence is an error for legacy maps, never a default
    // Versioned six-axis record (`aeromap-component-cell-2`); legacy `aeromap-1`
    // manifests leave these empty/default and keep their old meaning.
    std::string format = "aeromap-1";
    std::vector<FrozenStageAxis> stageAxes;
    std::array<double, 3> qPointBodyM{};
    bool hasQPoint = false;
    std::string sourceSha256;   // SHA-256 of the frozen map bytes
    std::string evidenceSha256; // SHA-256 over the sorted artifact id:sha declarations
    bool stageMapEligible = false;
};
// Parses and freezes a six-axis map without running any solver. The caller-owned
// record keeps the exact source/evidence hashes and the declared active/fixed
// axes; no admission is re-issued. Throws on any structural/contract violation.
FrozenAeroMap freezeStageAeromap(const std::filesystem::path& mapPath);
struct RunRequest {
    bool extendedModel = false;
    Config config;
    ExtendedConfig extended = assumedExtendedDemo();
    Options frozenOptions;
    std::optional<FrozenAeroMap> aeromap;
    // Schema 1/2 application recording boundary, not a solver input.
    // Absent = complete legacy/extended run. Dynamic schema 3 is a separate
    // strict contract and does not accept this option or audit extensions.
    std::optional<std::uint64_t> stopAfterSteps;
};

// Parses CLI-style option/value pairs (ASCII, without --output/--replay/
// --perf-report). Throws std::invalid_argument on unknown or invalid input.
RunRequest parseOptions(const Options& options);
// Lossless SI option/value pairs from the frozen request, never UI values.
Options frozenOptions(const RunRequest& request);

struct RunSummary {
    std::uint64_t acceptedSteps = 0;
    double simulatedTimeS = 0.0;
    double finalSpeedMps = 0.0;
    double stepS = 0.0;
};

// Records initialization and every accepted step up to completion or the
// requested boundary. Unreachable step counts are rejected before CSV creation.
// Stream failures throw
// (the writers use failbit/badbit exceptions); samples are never dropped.
RunSummary runToCsv(const RunRequest& request, const std::filesystem::path& csv);

struct AuditEvent {
    double simTimeS = 0;
    std::uint64_t acceptedStep = 0;
    std::string command; // Start / Pause / Step / Reset, audit only.
};

struct Manifest {
    std::string manifestSchema = identity::manifest1;
    std::string entryPoint;         // "cli" or "desktop"
    std::string model;              // "legacy" or "extended"
    std::string csvSchema;          // e.g. longitudinal-demo-1
    std::string modelVersion;       // e.g. assumed-1d-v0.1
    Options options;                // Frozen run options, replay input.
    std::vector<AuditEvent> events; // Optional in schema 1/2; audit only, not solver input.
    double stepS = 0.0;
    std::string integrator;
    std::string seed = "none";
    int solverThreads = 1;
    std::string parameterProvenance = "assumed";
    std::string csvFile; // UTF-8 file name, relative to the manifest directory.
    std::uint64_t csvBytes = 0;
    std::string csvSha256;
    std::string executionStatus = "completed";
    std::string scientificValidation = "unvalidated";
    bool replayable = false;
    std::string replayNote;
    std::optional<FrozenAeroMap> aeromap;
};

std::string sha256(std::string_view bytes);
std::string sha256File(const std::filesystem::path& path);

// Fills model/schema/version/solver fields for a request.
Manifest describe(const RunRequest& request, std::string entryPoint);
// Hashes `csv` and records its name relative to the manifest directory.
void attachCsv(Manifest& manifest, const std::filesystem::path& csv);
// Throws std::runtime_error on any write failure (never silent).
std::string renderManifest(const Manifest& manifest);
void writeManifest(const Manifest& manifest, const std::filesystem::path& path);
Manifest readManifest(const std::filesystem::path& path);
std::filesystem::path manifestPathFor(const std::filesystem::path& csv);

struct ReplayResult {
    bool hashMatches = false;
    bool structureMatches = false;
    std::size_t rows = 0;
    double maxNormalizedDifference = 0.0;
    std::string worstColumn;
    bool passed = false; // hash, headers/rows identical, max diff <= threshold.
};
inline constexpr double replayTolerance = 1e-6;

// Verifies the recorded CSV hash, recomputes from the frozen options into a
// temporary CSV and compares every numeric column. Normalized difference per
// value: |replay - recorded| / max(|recorded|, column scale), column scale =
// max |recorded| in that column (1 for an all-zero column), fixed before the
// comparison runs.
ReplayResult replay(const std::filesystem::path& manifestPath);

} // namespace vehicle::app
