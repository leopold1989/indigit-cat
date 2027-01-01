// allow: SIZE_OK - manifest validation, rendering, and atomic publication implement one integrity-bound package contract.
#include "vehicle/prototype_report.hpp"

#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include "strict_json.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <fstream>
#include <set>
#include <sstream>
#include <stdexcept>

namespace vehicle::prototype {
namespace {
namespace fs = std::filesystem;
using dynamic_io::Json;

constexpr std::size_t manifestLimit = 1U << 20;
constexpr std::size_t artifactLimit = 64U << 20;
constexpr std::size_t artifactCountLimit = 8192;
constexpr std::size_t caseCountLimit = 100000;

[[noreturn]] void fail(std::string_view message) {
    throw std::runtime_error("prototype report: " + std::string(message));
}

void required(std::string_view value, std::string_view path) {
    if (value.empty())
        fail(std::string(path) + " must not be blank");
}

bool isHex(std::string_view value) {
    return value.size() == 64 &&
           value.find_first_not_of("0123456789abcdef") == std::string_view::npos;
}

std::string pathText(const fs::path& path) {
    return common::pathUtf8(path);
}

fs::path inputPath(std::string_view value) {
    return common::utf8Path(value);
}

Json object(std::initializer_list<std::pair<const std::string, Json>> values) {
    Json result;
    for (const auto& [key, value] : values)
        result.object.emplace(key, value);
    return result;
}

Json strings(const std::vector<std::string>& values) {
    std::vector<Json> result;
    result.reserve(values.size());
    for (const auto& value : values)
        result.push_back(Json::string(value));
    return Json::list(std::move(result));
}

Json entryJson(const PrototypeReportEntry& entry) {
    return object({{"id", Json::string(entry.id)},
                   {"label", Json::string(entry.label)},
                   {"value", Json::string(entry.value)},
                   {"unit", Json::string(entry.unit)},
                   {"case_id", Json::string(entry.caseId)},
                   {"parameter_id", Json::string(entry.parameterId)},
                   {"evidence_id", Json::string(entry.evidenceId)}});
}

Json entriesJson(const std::vector<PrototypeReportEntry>& entries) {
    std::vector<Json> result;
    result.reserve(entries.size());
    for (const auto& entry : entries)
        result.push_back(entryJson(entry));
    return Json::list(std::move(result));
}

void validateInputEntries(const std::vector<PrototypeReportEntry>& entries,
                          std::string_view path) {
    std::set<std::string> ids;
    for (std::size_t i = 0; i < entries.size(); ++i) {
        required(entries[i].id, std::string(path) + "[" + std::to_string(i) + "].id");
        required(entries[i].label,
                 std::string(path) + "[" + std::to_string(i) + "].label");
        if (!ids.insert(entries[i].id).second)
            fail(std::string(path) + " contains a duplicate id");
    }
}

std::string identityOf(Json manifest) {
    manifest.object.erase("identity");
    return common::sha256(dynamic_io::compact(manifest));
}

bool contained(const fs::path& directory, const fs::path& candidate) {
    auto parent = directory.begin();
    auto child = candidate.begin();
    for (; parent != directory.end(); ++parent, ++child)
        if (child == candidate.end() || *parent != *child)
            return false;
    return true;
}

fs::path containedFile(const fs::path& directory, std::string_view value,
                       const std::string& field) {
    const auto relative = inputPath(value);
    if (value.empty() || relative.is_absolute() || relative.has_root_path() ||
        relative.lexically_normal().empty())
        fail(field + " must be a nonempty relative path");
    for (const auto& part : relative) {
        if (part == "..")
            fail(field + " must not traverse outside the manifest directory");
    }
    std::error_code error;
    const auto candidate = fs::weakly_canonical(directory / relative, error);
    if (error)
        fail(field + " cannot be resolved: " + error.message());
    if (!contained(directory, candidate) || candidate == directory)
        fail(field + " is outside the manifest directory");
    if (!fs::is_regular_file(candidate, error))
        fail(field + " is missing or not a regular file: " + std::string(value));
    return candidate;
}

std::string readArtifact(const fs::path& source, const std::string& context) {
    try {
        return common::readFileBounded(source, artifactLimit);
    } catch (const std::runtime_error& error) {
        fail(context + ": " + error.what());
    }
}

void writeFileNew(const fs::path& path, std::string_view bytes) {
    if (path.empty() || path.filename().empty())
        fail("output path requires a filename");
    const auto output = fs::absolute(path).lexically_normal();
    if (fs::symlink_status(output).type() != fs::file_type::not_found)
        fail("refusing to replace an existing output");
    const auto parent = fs::canonical(output.parent_path());
    if (!fs::is_directory(parent))
        fail("output parent is not a directory");
    common::ScratchDirectory scratch(parent);
    const auto staged = scratch.file("staged.json");
    std::ofstream stream(staged, std::ios::binary | std::ios::trunc);
    stream.exceptions(std::ios::badbit | std::ios::failbit);
    stream.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    stream.close();
    std::error_code error;
    fs::create_hard_link(staged, parent / output.filename(), error);
    if (error)
        fail("cannot publish output: " + pathText(output.filename()));
}

struct Artifact {
    std::string id;
    std::string kind;
    fs::path path;
    std::string relative;
    std::string sha256;
    std::uint64_t bytes = 0;
    std::string license;
};

std::string readVerifiedArtifact(const Artifact& artifact,
                                 const std::string& context) {
    const auto bytes = readArtifact(artifact.path, context);
    if (bytes.size() != artifact.bytes)
        fail(context + " byte count does not match");
    if (common::sha256(bytes) != artifact.sha256)
        fail(context + " SHA-256 does not match");
    return bytes;
}

struct LoadedManifest {
    fs::path path;
    fs::path directory;
    std::string identity;
    Json root;
    std::string bytes;
    std::vector<Artifact> artifacts;
};

void validateEntries(const Json& values, std::string_view path) {
    if (values.kind != Json::Kind::Array)
        fail(std::string(path) + " must be an array");
    for (std::size_t i = 0; i < values.array.size(); ++i) {
        const auto& value = values.array[i];
        dynamic_io::keys(value,
                         {"id", "label", "value", "unit", "case_id", "parameter_id",
                          "evidence_id"});
        required(value.at("id").str(), std::string(path) + "[" + std::to_string(i) + "].id");
        required(value.at("label").str(),
                 std::string(path) + "[" + std::to_string(i) + "].label");
    }
}

LoadedManifest loadManifest(const fs::path& manifestPath) {
    if (manifestPath.empty())
        fail("manifest path is required");
    LoadedManifest loaded;
    loaded.bytes = common::readFileBounded(manifestPath, manifestLimit);
    loaded.path = fs::canonical(manifestPath);
    loaded.directory = loaded.path.parent_path();
    loaded.root = dynamic_io::parse(loaded.bytes);
    dynamic_io::keys(
        loaded.root,
        {"schema", "identity", "study_id", "seed", "status", "artifacts",
         "omitted_originals", "cases", "bom", "layout", "goals", "residuals",
         "front", "uncertainty", "measurements", "recompute"});
    if (loaded.root.at("schema").str() != prototypeReportManifestSchema)
        fail("unsupported manifest schema");
    loaded.identity = loaded.root.at("identity").str();
    if (!isHex(loaded.identity) || identityOf(loaded.root) != loaded.identity)
        fail("manifest identity does not match its contents");
    if (!isHex(loaded.root.at("study_id").str()))
        fail("study_id must be a lowercase SHA-256");
    (void)loaded.root.at("seed").uint64();

    const auto& status = loaded.root.at("status");
    dynamic_io::keys(status, {"engineering", "scientific", "commercial"});
    const auto engineering = status.at("engineering").str();
    const auto scientific = status.at("scientific").str();
    const auto commercial = status.at("commercial").str();
    if (engineering != "complete" && engineering != "partial" &&
        engineering != "failed")
        fail("unsupported engineering status");
    if (scientific != "EXCLUDED" && scientific != "UNVALIDATED")
        fail("scientific acceptance cannot be claimed by this report contract");
    if (commercial != "EXCLUDED" && commercial != "UNVALIDATED")
        fail("commercial acceptance cannot be claimed by this report contract");

    const auto& artifacts = loaded.root.at("artifacts");
    if (artifacts.kind != Json::Kind::Array || artifacts.array.empty() ||
        artifacts.array.size() > artifactCountLimit)
        fail("artifacts must be a nonempty bounded array");
    std::set<std::string> ids;
    std::set<std::string> paths;
    for (std::size_t i = 0; i < artifacts.array.size(); ++i) {
        const auto& value = artifacts.array[i];
        const auto path = "artifacts[" + std::to_string(i) + "]";
        dynamic_io::keys(value,
                         {"id", "kind", "path", "sha256", "bytes",
                          "license_status"});
        Artifact artifact;
        artifact.id = value.at("id").str();
        artifact.kind = value.at("kind").str();
        artifact.relative = value.at("path").str();
        artifact.sha256 = value.at("sha256").str();
        artifact.bytes = value.at("bytes").uint64();
        artifact.license = value.at("license_status").str();
        required(artifact.id, path + ".id");
        required(artifact.kind, path + ".kind");
        if (!ids.insert(artifact.id).second)
            fail(path + ".id is duplicated");
        if (!paths.insert(artifact.relative).second)
            fail(path + ".path is duplicated");
        if (!isHex(artifact.sha256))
            fail(path + ".sha256 must be a lowercase SHA-256");
        if (artifact.license != "project_generated" &&
            artifact.license != "authorized")
            fail(path + ".license_status does not authorize bundling");
        artifact.path = containedFile(loaded.directory, artifact.relative,
                                      path + ".path");
        (void)readVerifiedArtifact(artifact, path + " (" + artifact.id + ")");
        loaded.artifacts.push_back(std::move(artifact));
    }

    const auto& cases = loaded.root.at("cases");
    if (cases.kind != Json::Kind::Array || cases.array.size() > caseCountLimit)
        fail("cases must be a bounded array");
    std::set<std::string> caseIds;
    for (std::size_t i = 0; i < cases.array.size(); ++i) {
        const auto& value = cases.array[i];
        const auto path = "cases[" + std::to_string(i) + "]";
        dynamic_io::keys(value,
                         {"id", "candidate_id", "scenario_id", "sample_id",
                          "artifacts"});
        const auto id = value.at("id").str();
        required(id, path + ".id");
        required(value.at("candidate_id").str(), path + ".candidate_id");
        required(value.at("scenario_id").str(), path + ".scenario_id");
        required(value.at("sample_id").str(), path + ".sample_id");
        if (!caseIds.insert(id).second)
            fail(path + ".id is duplicated");
        const auto& references = value.at("artifacts");
        if (references.kind != Json::Kind::Array)
            fail(path + ".artifacts must be an array");
        for (const auto& reference : references.array)
            if (!ids.contains(reference.str()))
                fail(path + " references an unknown artifact");
    }

    for (const auto* key : {"bom", "layout", "goals", "residuals", "front",
                            "uncertainty", "measurements"})
        validateEntries(loaded.root.at(key), key);

    const auto& omitted = loaded.root.at("omitted_originals");
    if (omitted.kind != Json::Kind::Array)
        fail("omitted_originals must be an array");
    for (std::size_t i = 0; i < omitted.array.size(); ++i) {
        dynamic_io::keys(omitted.array[i], {"kind", "description", "reason"});
        required(omitted.array[i].at("kind").str(),
                 "omitted_originals[" + std::to_string(i) + "].kind");
        required(omitted.array[i].at("description").str(),
                 "omitted_originals[" + std::to_string(i) + "].description");
        required(omitted.array[i].at("reason").str(),
                 "omitted_originals[" + std::to_string(i) + "].reason");
    }

    const auto& recompute = loaded.root.at("recompute");
    dynamic_io::keys(recompute, {"prototype_replays", "report", "bundle"});
    if (recompute.at("prototype_replays").kind != Json::Kind::Array)
        fail("recompute.prototype_replays must be an array");
    for (const auto& value : recompute.at("prototype_replays").array)
        required(value.str(), "recompute.prototype_replays[]");
    required(recompute.at("report").str(), "recompute.report");
    required(recompute.at("bundle").str(), "recompute.bundle");
    return loaded;
}

std::string html(std::string_view value, bool path = false) {
    if (path) {
        const auto last = value.find_last_of("/\\");
        if (last != std::string_view::npos)
            value.remove_prefix(last + 1);
    }
    if (value.empty())
        return "&#x7f3a;&#x5931; / UNKNOWN";
    std::string result;
    for (const auto character : value) {
        switch (character) {
        case '&':
            result += "&amp;";
            break;
        case '<':
            result += "&lt;";
            break;
        case '>':
            result += "&gt;";
            break;
        case '"':
            result += "&quot;";
            break;
        case '\'':
            result += "&#39;";
            break;
        default:
            if (static_cast<unsigned char>(character) < 0x20)
                result += "&#xfffd;";
            else
                result += character;
        }
    }
    return result;
}

void row(std::ostream& out, std::string_view key, std::string_view value,
         bool path = false) {
    out << "<tr><th>" << html(key) << "</th><td>" << html(value, path)
        << "</td></tr>\n";
}

void entries(std::ostream& out, const Json& root, std::string_view key,
             std::string_view title, std::string_view note) {
    out << "<section><h2>" << html(title) << "</h2><p>" << html(note) << "</p>";
    const auto& values = root.at(key);
    if (values.array.empty()) {
        out << "<div class=missing>MISSING / UNKNOWN. No value is inferred.</div></section>";
        return;
    }
    out << "<div class=table-scroll role=region aria-label=\"Scrollable data table\" tabindex=0>"
           "<table class=wide><thead><tr><th>ID</th><th>Object</th><th>Value</th>"
           "<th>Unit</th><th>Original case</th><th>Parameter</th><th>Evidence</th>"
           "</tr></thead><tbody>";
    for (const auto& value : values.array) {
        out << "<tr>";
        for (const auto* field : {"id", "label", "value", "unit", "case_id",
                                  "parameter_id", "evidence_id"})
            out << "<td>" << html(value.at(field).str()) << "</td>";
        out << "</tr>\n";
    }
    out << "</tbody></table></div></section>";
}

std::string render(const LoadedManifest& manifest) {
    const auto& root = manifest.root;
    std::ostringstream out;
    out << R"(<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'none'; base-uri 'none'; form-action 'none'">
<title>Prototype design report</title><style>
:root{color-scheme:light dark;--bg:#eef2f4;--surface:#fbfcfc;--surface-alt:#f0f5f6;--ink:#172b35;--muted:#52646e;--rule:#d6e0e4;--line:#e0e7ea;--accent:#0f5c64;--notice-bg:#fff8e8;--notice-border:#d8b96f}
@media(prefers-color-scheme:dark){:root{--bg:#0e171a;--surface:#172226;--surface-alt:#1d2b30;--ink:#e6eff0;--muted:#a8b8bc;--rule:#314247;--line:#2b393e;--accent:#75c5c8;--notice-bg:#2b281d;--notice-border:#a4894e}}
*{box-sizing:border-box}html{background:var(--bg);scrollbar-color:var(--muted) var(--bg);scrollbar-width:thin}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,sans-serif}::selection{background:var(--accent);color:var(--surface)}main{max-width:1180px;margin:auto;padding:36px 24px}header{border-top:5px solid var(--accent);padding:22px 0}h1{font-size:32px;line-height:1.25;margin:6px 0}h2{font-size:20px;margin:0 0 10px}h3{font-size:16px}p{max-width:75ch}section{background:var(--surface);border:1px solid var(--rule);border-radius:8px;padding:22px;margin:24px 0;break-inside:avoid}.table-scroll{max-width:100%;overflow-x:auto;overscroll-behavior-inline:contain}.table-scroll:focus-visible{outline:2px solid var(--accent);outline-offset:2px}table{width:100%;border-collapse:collapse;font-size:13px;table-layout:fixed;font-variant-numeric:tabular-nums}table.wide{min-width:760px}th,td{text-align:left;vertical-align:top;padding:8px 9px;border-bottom:1px solid var(--line);overflow-wrap:anywhere;white-space:pre-wrap}thead{background:var(--surface-alt)}.notice,.missing{border:1px solid var(--notice-border);background:var(--notice-bg);padding:14px 18px;margin:14px 0}.identity{font:12px/1.5 ui-monospace,monospace;overflow-wrap:anywhere}.muted{color:var(--muted);font-size:13px}.eyebrow{font-size:12px;letter-spacing:1.5px;color:var(--accent)}code{font:12px/1.5 ui-monospace,monospace;overflow-wrap:anywhere}@media(max-width:680px){main{padding:18px 10px}section{padding:14px}h1{font-size:26px}th,td{padding:6px 4px}}
</style><main><header><div class="eyebrow">PROTOTYPE DESIGN PACKAGE | REPRODUCIBILITY ONLY</div>
<h1>Bounded prototype study report</h1><p>Manifest integrity was verified before this report was published. Scientific and commercial acceptance remain separate and excluded.</p></header>
<div class=notice><strong>No scientific acceptance, confidence interval, ROI, or strict uncertainty bound is inferred.</strong>
<p>Bounded samples describe only the supplied domain. Missing values remain UNKNOWN rather than zero.</p></div>
<section><h2>Package identity</h2><div class=table-scroll role=region aria-label="Scrollable data table" tabindex=0><table><tbody>)";
    row(out, "Manifest", pathText(manifest.path.filename()), true);
    const std::string_view matchedIdentity(manifest.identity);
    row(out, "Recomputed identity (matched)", matchedIdentity);
    row(out, "Study identity", root.at("study_id").str());
    row(out, "Seed", std::to_string(root.at("seed").uint64()));
    const auto& status = root.at("status");
    row(out, "Engineering status", status.at("engineering").str());
    row(out, "Scientific status", status.at("scientific").str());
    row(out, "Commercial status", status.at("commercial").str());
    out << "</tbody></table></div></section><section><h2>Verified artifacts</h2><p>Every byte count and SHA-256 below was checked against the referenced file. Only the listed license statuses are eligible for a bundle.</p>"
           "<div class=table-scroll role=region aria-label=\"Scrollable data table\" tabindex=0>"
           "<table class=wide><thead><tr><th>ID</th><th>Kind</th><th>Path</th><th>SHA-256</th><th>Bytes</th><th>License</th></tr></thead><tbody>";
    for (const auto& artifact : manifest.artifacts)
        out << "<tr><td>" << html(artifact.id) << "</td><td>" << html(artifact.kind)
            << "</td><td>" << html(artifact.relative, true) << "</td><td class=identity>"
            << html(artifact.sha256) << "</td><td>" << artifact.bytes << "</td><td>"
            << html(artifact.license) << "</td></tr>\n";
    out << "</tbody></table></div></section><section><h2>Original cases</h2>"
           "<div class=table-scroll role=region aria-label=\"Scrollable data table\" tabindex=0>"
           "<table class=wide><thead><tr>"
           "<th>Case</th><th>Candidate</th><th>Scenario</th><th>Sample</th><th>Artifacts</th>"
           "</tr></thead><tbody>";
    for (const auto& value : root.at("cases").array) {
        out << "<tr><td>" << html(value.at("id").str()) << "</td><td>"
            << html(value.at("candidate_id").str()) << "</td><td>"
            << html(value.at("scenario_id").str()) << "</td><td>"
            << html(value.at("sample_id").str()) << "</td><td>";
        for (const auto& artifact : value.at("artifacts").array)
            out << html(artifact.str()) << "<br>";
        out << "</td></tr>\n";
    }
    out << "</tbody></table></div></section>";
    entries(out, root, "bom", "BOM",
            "Only explicit inventory entries are shown; missing inventory is not zero.");
    entries(out, root, "layout", "Layout",
            "Only explicit package layout data are shown; no geometry is synthesized.");
    entries(out, root, "goals", "Goals",
            "Objectives remain the registered source objectives only.");
    entries(out, root, "residuals", "Residuals",
            "No residual is calculated from missing validation data.");
    entries(out, root, "front", "Feasible front",
            "The front is exactly the supplied bounded result, not a global optimum.");
    entries(out, root, "uncertainty", "Uncertainty",
            "Deterministic sample extrema are not strict bounds. No confidence interval appears without a validated probability distribution.");
    entries(out, root, "measurements", "Next measurements",
            "Recommendations retain their source case, parameter and evidence; missing cost does not create ROI.");
    out << "<section><h2>Omitted originals</h2><p>These records are not copied into report bundles.</p>";
    const auto& omitted = root.at("omitted_originals");
    if (omitted.array.empty())
        out << "<div class=missing>None declared.</div>";
    else {
        out << "<div class=table-scroll role=region aria-label=\"Scrollable data table\" tabindex=0>"
               "<table class=wide><thead><tr><th>Kind</th><th>Description</th><th>Reason</th>"
               "</tr></thead><tbody>";
        for (const auto& value : omitted.array)
            out << "<tr><td>" << html(value.at("kind").str()) << "</td><td>"
                << html(value.at("description").str()) << "</td><td>"
                << html(value.at("reason").str()) << "</td></tr>\n";
        out << "</tbody></table></div>";
    }
    out << "</section><section><h2>Recompute entry points</h2><p>Replay establishes reproducibility in the current binary; it is not scientific validation.</p>";
    const auto& recompute = root.at("recompute");
    for (const auto& command : recompute.at("prototype_replays").array)
        out << "<p><code>" << html(command.str()) << "</code></p>";
    out << "<p><code>" << html(recompute.at("report").str())
        << "</code></p><p><code>" << html(recompute.at("bundle").str())
        << "</code></p></section><footer class=muted>Report identity is the SHA-256 of the complete manifest excluding its identity field.</footer></main></html>\n";
    return out.str();
}

fs::path stagingDirectory(const fs::path& parent) {
    static std::atomic<unsigned long long> sequence{0};
    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        const auto candidate =
            parent / (".prototype-bundle-" +
                      std::to_string(std::chrono::steady_clock::now()
                                         .time_since_epoch()
                                         .count()) +
                      "-" + std::to_string(sequence.fetch_add(1)));
        if (fs::create_directory(candidate))
            return candidate;
    }
    fail("cannot reserve bundle staging directory");
}

bool reservedBundleRoot(const fs::path& relative) {
    // Use the same portable rule for case-sensitive and case-insensitive hosts.
    // Win32 also treats trailing dots and spaces as aliases of the root name.
    auto root = pathText(*relative.begin());
    for (auto& ch : root)
        if (ch >= 'A' && ch <= 'Z')
            ch = static_cast<char>(ch + ('a' - 'A'));
    while (!root.empty() && (root.back() == '.' || root.back() == ' '))
        root.pop_back();
    return root == "study.manifest.json" || root == "report.html" ||
           root == "replay.json";
}

void copyVerified(const fs::path& destination, const Artifact& artifact) {
    const auto bytes =
        readVerifiedArtifact(artifact, "packaging artifact " + artifact.id);
    fs::create_directories(destination.parent_path());
    std::ofstream stream(destination, std::ios::binary | std::ios::trunc);
    stream.exceptions(std::ios::badbit | std::ios::failbit);
    stream.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    stream.close();
}

} // namespace

void writePrototypeReportManifest(
    const fs::path& manifestPath,
    const PrototypeReportManifestInput& input) {
    if (!isHex(input.studyId))
        fail("study_id must be a lowercase SHA-256");
    if (input.engineeringStatus != "complete" &&
        input.engineeringStatus != "partial" &&
        input.engineeringStatus != "failed")
        fail("unsupported engineering status");
    if (input.scientificStatus != "EXCLUDED" &&
        input.scientificStatus != "UNVALIDATED")
        fail("scientific acceptance cannot be claimed");
    if (input.commercialStatus != "EXCLUDED" &&
        input.commercialStatus != "UNVALIDATED")
        fail("commercial acceptance cannot be claimed");
    if (input.artifacts.empty())
        fail("at least one artifact is required");
    validateInputEntries(input.bom, "bom");
    validateInputEntries(input.layout, "layout");
    validateInputEntries(input.goals, "goals");
    validateInputEntries(input.residuals, "residuals");
    validateInputEntries(input.front, "front");
    validateInputEntries(input.uncertainty, "uncertainty");
    validateInputEntries(input.measurements, "measurements");

    const auto output = fs::absolute(manifestPath).lexically_normal();
    if (fs::symlink_status(output).type() != fs::file_type::not_found)
        fail("refusing to replace an existing manifest");
    const auto directory = fs::canonical(output.parent_path());
    std::set<std::string> artifactIds;
    std::set<std::string> artifactPaths;
    std::vector<Json> artifacts;
    std::vector<std::string> replayCommands;
    for (std::size_t i = 0; i < input.artifacts.size(); ++i) {
        const auto& value = input.artifacts[i];
        const auto path = "artifacts[" + std::to_string(i) + "]";
        required(value.id, path + ".id");
        required(value.kind, path + ".kind");
        if (!artifactIds.insert(value.id).second)
            fail(path + ".id is duplicated");
        std::error_code error;
        const auto source = fs::canonical(value.sourcePath, error);
        if (error)
            fail(path + ".sourcePath cannot be resolved: " + error.message());
        if (!contained(directory, source) || source == directory ||
            !fs::is_regular_file(source))
            fail(path + ".sourcePath must be a file inside the manifest directory");
        const auto relative = fs::relative(source, directory).generic_u8string();
        const auto relativeText =
            std::string(reinterpret_cast<const char*>(relative.data()), relative.size());
        if (!artifactPaths.insert(relativeText).second)
            fail(path + ".sourcePath is duplicated");
        for (const auto& part : fs::relative(source, directory))
            if (part == "..")
                fail(path + ".sourcePath escapes the manifest directory");
        const auto bytes = readArtifact(source, path + ".sourcePath");
        const auto license =
            value.license == PrototypeArtifactLicense::Authorized
                ? "authorized"
                : "project_generated";
        artifacts.push_back(
            object({{"id", Json::string(value.id)},
                    {"kind", Json::string(value.kind)},
                    {"path", Json::string(relativeText)},
                    {"sha256", Json::string(common::sha256(bytes))},
                    {"bytes", Json::integer(bytes.size())},
                    {"license_status", Json::string(license)}}));
        if (value.kind == "prototype_run_manifest")
            replayCommands.push_back("vehicle_cli --replay " + relativeText);
    }

    std::vector<Json> cases;
    std::set<std::string> caseIds;
    for (std::size_t i = 0; i < input.cases.size(); ++i) {
        const auto& value = input.cases[i];
        const auto path = "cases[" + std::to_string(i) + "]";
        required(value.id, path + ".id");
        required(value.candidateId, path + ".candidate_id");
        required(value.scenarioId, path + ".scenario_id");
        required(value.sampleId, path + ".sample_id");
        if (!caseIds.insert(value.id).second)
            fail(path + ".id is duplicated");
        for (const auto& artifact : value.artifactIds)
            if (!artifactIds.contains(artifact))
                fail(path + " references an unknown artifact");
        cases.push_back(
            object({{"id", Json::string(value.id)},
                    {"candidate_id", Json::string(value.candidateId)},
                    {"scenario_id", Json::string(value.scenarioId)},
                    {"sample_id", Json::string(value.sampleId)},
                    {"artifacts", strings(value.artifactIds)}}));
    }
    std::vector<Json> omitted;
    for (std::size_t i = 0; i < input.omittedOriginals.size(); ++i) {
        const auto& value = input.omittedOriginals[i];
        required(value.kind, "omitted_originals[" + std::to_string(i) + "].kind");
        required(value.description,
                 "omitted_originals[" + std::to_string(i) + "].description");
        required(value.reason,
                 "omitted_originals[" + std::to_string(i) + "].reason");
        omitted.push_back(
            object({{"kind", Json::string(value.kind)},
                    {"description", Json::string(value.description)},
                    {"reason", Json::string(value.reason)}}));
    }

    Json status = object(
        {{"engineering", Json::string(input.engineeringStatus)},
         {"scientific", Json::string(input.scientificStatus)},
         {"commercial", Json::string(input.commercialStatus)}});
    Json recompute = object(
        {{"prototype_replays", strings(replayCommands)},
         {"report",
          Json::string("vehicle_cli --prototype-report study.manifest.json "
                       "--report-output report.html")},
         {"bundle",
          Json::string("vehicle_cli --prototype-bundle study.manifest.json "
                       "--output-dir bundle")}});
    Json manifest = object(
        {{"schema", Json::string(std::string(prototypeReportManifestSchema))},
         {"study_id", Json::string(input.studyId)},
         {"seed", Json::integer(input.seed)},
         {"status", std::move(status)},
         {"artifacts", Json::list(std::move(artifacts))},
         {"omitted_originals", Json::list(std::move(omitted))},
         {"cases", Json::list(std::move(cases))},
         {"bom", entriesJson(input.bom)},
         {"layout", entriesJson(input.layout)},
         {"goals", entriesJson(input.goals)},
         {"residuals", entriesJson(input.residuals)},
         {"front", entriesJson(input.front)},
         {"uncertainty", entriesJson(input.uncertainty)},
         {"measurements", entriesJson(input.measurements)},
         {"recompute", std::move(recompute)}});
    manifest.object["identity"] = Json::string(identityOf(manifest));
    writeFileNew(output, dynamic_io::compact(manifest) + "\n");
}

void writePrototypeReport(const PrototypeReportRequest& request) {
    if (request.outputHtml.empty())
        fail("report output path is required");
    const auto output = fs::absolute(request.outputHtml).lexically_normal();
    if (fs::symlink_status(output).type() != fs::file_type::not_found)
        fail("refusing to replace an existing report");
    const auto parent = fs::canonical(output.parent_path());
    if (!fs::is_directory(parent))
        fail("report parent is not a directory");
    const auto loaded = loadManifest(request.manifest);
    common::ScratchDirectory scratch(parent);
    const auto staged = scratch.file("report.html");
    std::ofstream stream(staged, std::ios::binary | std::ios::trunc);
    stream.exceptions(std::ios::badbit | std::ios::failbit);
    const auto bytes = render(loaded);
    stream.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    stream.close();
    std::error_code error;
    fs::create_hard_link(staged, parent / output.filename(), error);
    if (error)
        fail("cannot publish report");
}

void writePrototypeReportBundle(const PrototypeReportBundleRequest& request) {
    if (request.outputDir.empty())
        fail("bundle output directory is required");
    const auto output = fs::absolute(request.outputDir).lexically_normal();
    if (fs::symlink_status(output).type() != fs::file_type::not_found)
        fail("refusing to replace an existing bundle");
    const auto parent = fs::canonical(output.parent_path());
    if (!fs::is_directory(parent))
        fail("bundle parent is not a directory");
    const auto loaded = loadManifest(request.manifest);
    const auto staging = stagingDirectory(parent);
    try {
        for (const auto& artifact : loaded.artifacts) {
            const auto relative = inputPath(artifact.relative).lexically_normal();
            if (reservedBundleRoot(relative))
                fail("artifact path conflicts with reserved bundle root name: " + artifact.relative);
            const auto destination = staging / relative;
            if (!contained(staging, destination))
                fail("artifact destination escapes bundle");
            copyVerified(destination, artifact);
        }
        const auto stagedManifest = staging / "study.manifest.json";
        // Package the exact manifest snapshot whose identity was verified.
        writeFileNew(stagedManifest, loaded.bytes);
        writePrototypeReport({stagedManifest, staging / "report.html"});

        Json replay = object(
            {{"schema", Json::string("prototype-report-replay-1")},
             {"identity", Json::string(loaded.identity)},
             {"study_id", Json::string(loaded.root.at("study_id").str())},
             {"manifest", Json::string("study.manifest.json")},
             {"report", Json::string("report.html")},
             {"verification", Json::string("artifact SHA-256 and byte counts match "
                                           "the manifest identity")}});
        writeFileNew(staging / "replay.json", dynamic_io::compact(replay) + "\n");
        fs::rename(staging, output);
    } catch (...) {
        std::error_code ignored;
        fs::remove_all(staging, ignored);
        throw;
    }
}

} // namespace vehicle::prototype
