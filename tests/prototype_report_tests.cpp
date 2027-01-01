#include "vehicle/prototype_report.hpp"

#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include "strict_json.hpp"

#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>

namespace {
namespace fs = std::filesystem;
using namespace vehicle::prototype;

void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}

std::string read(const fs::path& path) {
    std::ifstream input(path, std::ios::binary);
    require(input.is_open(), "open test artifact");
    return {std::istreambuf_iterator<char>(input), {}};
}

void write(const fs::path& path, std::string_view bytes) {
    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    output.exceptions(std::ios::badbit | std::ios::failbit);
    output << bytes;
}

PrototypeReportManifestInput fixture(const fs::path& directory) {
    PrototypeReportManifestInput package;
    package.studyId = std::string(64, 'a');
    package.seed = 42;
    package.artifacts = {
        {"case-csv", "prototype_csv", directory / "case.csv",
         PrototypeArtifactLicense::ProjectGenerated},
        {"case-manifest", "prototype_run_manifest",
         directory / "case.csv.manifest.json",
         PrototypeArtifactLicense::Authorized},
        {"note", "external_note", directory / "note.txt",
         PrototypeArtifactLicense::Authorized}};
    package.cases = {
        {"case-1", "<candidate & one>", "flat", "nominal", {"case-csv", "case-manifest"}},
        {"case-0", "second", "flat", "nominal", {"note"}}};
    package.bom = {
        {"z-last", "Last label", "2", "kg", "case-1", "mass", "evidence-z"},
        {"a-first", "First label", "1", "kg", "case-1", "mass", "evidence-a"}};
    package.uncertainty = {
        {"unc-1", "<script>alert('x')</script>", "12.0", "s", "case-1",
         "mass", "evidence-mass"}};
    package.measurements = {
        {"measure-1", "mass sweep", "validated=false; ROI=missing", "s",
         "case-1", "mass", "evidence-mass"}};
    package.omittedOriginals = {
        {"vendor_cad", "<script>vendor</script>",
         "not authorized for redistribution"}};
    return package;
}

void tamperAndEscape() {
    const vehicle::common::ScratchDirectory scratch;
    const auto& directory = scratch.path();
    try {
        write(directory / "case.csv", "time_s,value\n0,1\n");
        write(directory / "case.csv.manifest.json", "{\"schema\":\"fixture\"}\n");
        write(directory / "note.txt", "external <b>note</b> & evidence\n");
        write(directory / "omitted.txt", "VENDOR-BYTES-DO-NOT-BUNDLE\n");
        const auto manifest = directory / "study.manifest.json";
        writePrototypeReportManifest(manifest, fixture(directory));
        const auto secondManifest = directory / "second.manifest.json";
        writePrototypeReportManifest(secondManifest, fixture(directory));
        require(read(manifest) == read(secondManifest),
                "same inputs reproduce the exact manifest and identity");

        const auto report = directory / "report.html";
        writePrototypeReport({manifest, report});
        const auto rendered = read(report);
        const auto firstRow = rendered.find(
            "<tr><td>z-last</td><td>Last label</td><td>2</td><td>kg</td>"
            "<td>case-1</td><td>mass</td><td>evidence-z</td></tr>");
        const auto secondRow = rendered.find(
            "<tr><td>a-first</td><td>First label</td><td>1</td><td>kg</td>"
            "<td>case-1</td><td>mass</td><td>evidence-a</td></tr>");
        require(firstRow != std::string::npos && secondRow != std::string::npos &&
                    firstRow < secondRow,
                "BOM rows preserve input order and fixed column order");
        const auto firstCase = rendered.find("<tr><td>case-1</td><td>");
        const auto secondCase = rendered.find("<tr><td>case-0</td><td>");
        require(firstCase != std::string::npos && secondCase != std::string::npos &&
                    firstCase < secondCase,
                "case rows preserve input order");
        require(rendered.find("Recomputed identity (matched)") != std::string::npos &&
                    rendered.find(std::string(64, 'a')) != std::string::npos,
                "report displays the recomputed manifest identity");
        require(rendered.find("<script") == std::string::npos &&
                    rendered.find("&lt;script&gt;alert(&#39;x&#39;)&lt;/script&gt;") !=
                        std::string::npos,
                "external labels and values are HTML-escaped");
        require(rendered.find("MISSING / UNKNOWN") != std::string::npos,
                "missing sections remain visibly unknown instead of zero");
        require(rendered.find("No confidence interval") != std::string::npos &&
                    rendered.find("ROI") != std::string::npos &&
                    rendered.find("not copied") != std::string::npos,
                "report states uncertainty, ROI and bundling boundaries");

        const auto bundle = directory / "bundle";
        writePrototypeReportBundle({manifest, bundle});
        require(fs::is_regular_file(bundle / "study.manifest.json") &&
                    fs::is_regular_file(bundle / "report.html") &&
                    fs::is_regular_file(bundle / "replay.json") &&
                    fs::is_regular_file(bundle / "case.csv") &&
                    fs::is_regular_file(bundle / "case.csv.manifest.json"),
                "bundle contains the manifest, report, replay metadata and authorized artifacts");
        require(!fs::exists(bundle / "omitted.txt") &&
                    read(bundle / "study.manifest.json").find("VENDOR-BYTES-DO-NOT-BUNDLE") ==
                        std::string::npos,
                "unauthorized original path and bytes are not bundled");
        require(read(bundle / "study.manifest.json") == read(manifest) &&
                    read(bundle / "report.html") == rendered,
                "bundle retains the verified manifest bytes and original report");

        const auto replay = directory / "replayed.html";
        writePrototypeReport({bundle / "study.manifest.json", replay});
        require(read(replay) == read(bundle / "report.html"),
                "clean bundle manifest and artifacts regenerate the same report");
        require(read(bundle / "replay.json").find(std::string(64, 'a')) !=
                    std::string::npos,
                "replay metadata retains the package identity");

        write(directory / "case.csv", "tampered\n");
        const auto rejected = directory / "tampered.html";
        bool failed = false;
        try {
            writePrototypeReport({manifest, rejected});
        } catch (const std::exception&) {
            failed = true;
        }
        require(failed && !fs::exists(rejected),
                "tampered artifact bytes prevent report publication");
        std::cout << "tamper_and_escape identity=verified script=escaped "
                     "unknown=visible omitted=not_bundled replay=reproduced\n";
    } catch (...) {
        std::error_code ignored;
        fs::remove_all(directory, ignored);
        throw;
    }
    std::error_code ignored;
    fs::remove_all(directory, ignored);
}

template <typename Action>
void requireFailure(Action action, std::string_view diagnostic) {
    try {
        action();
    } catch (const std::exception& error) {
        require(std::string_view(error.what()).find(diagnostic) !=
                    std::string_view::npos,
                "expected diagnostic '" + std::string(diagnostic) +
                    "', got: " + error.what());
        return;
    }
    throw std::runtime_error("expected failure: " + std::string(diagnostic));
}

std::set<fs::path> directoryContents(const fs::path& directory) {
    std::set<fs::path> contents;
    for (const auto& entry : fs::directory_iterator(directory))
        contents.insert(entry.path());
    return contents;
}

void rejectsReportAndBundle(const fs::path& manifest, std::string_view diagnostic) {
    const auto directory = manifest.parent_path();
    const auto report = directory / "rejected.html";
    const auto bundle = directory / "rejected-bundle";
    const auto before = directoryContents(directory);
    requireFailure([&] { writePrototypeReport({manifest, report}); }, diagnostic);
    requireFailure([&] { writePrototypeReportBundle({manifest, bundle}); }, diagnostic);
    require(!fs::exists(report) && !fs::exists(bundle) &&
                directoryContents(directory) == before,
            "rejection publishes no output or staging directory");
}

void rejectionDiagnostics() {
    namespace json = vehicle::dynamic_io;
    const vehicle::common::ScratchDirectory scratch;
    const auto& directory = scratch.path();
    try {
        const auto csv = directory / "case.csv";
        const auto manifest = directory / "study.manifest.json";
        write(csv, "time_s,value\n0,1\n");
        write(directory / "case.csv.manifest.json", "{\"schema\":\"fixture\"}\n");
        write(directory / "note.txt", "external <b>note</b> & evidence\n");
        writePrototypeReportManifest(manifest, fixture(directory));
        const auto original = read(manifest);
        auto changed = json::parse(original);
        changed.object["seed"] = json::Json::integer(43);
        write(manifest, json::compact(changed));
        rejectsReportAndBundle(manifest, "manifest identity does not match");

        write(manifest, original);
        fs::remove(csv);
        rejectsReportAndBundle(manifest, "artifacts[0].path is missing");
        write(csv, "short\n");
        rejectsReportAndBundle(manifest, "artifacts[0] (case-csv) byte count");
        write(csv, "time_s,value\n0,2\n");
        rejectsReportAndBundle(manifest, "artifacts[0] (case-csv) SHA-256");
        write(csv, "time_s,value\n0,1\n");

        // Recompute the manifest identity so containment, rather than the
        // earlier identity check, must reject the invalid artifact path.
        changed = json::parse(original);
        changed.object.at("artifacts").array[0].object["path"] =
            json::Json::string("../outside.csv");
        changed.object.erase("identity");
        changed.object["identity"] =
            json::Json::string(vehicle::common::sha256(json::compact(changed)));
        write(manifest, json::compact(changed));
        rejectsReportAndBundle(manifest, "artifacts[0].path must not traverse");

        // A valid artifact named report.html collides with generated metadata
        // after earlier artifacts have been staged. Clean up the partial staging.
        write(directory / "report.html", "original report artifact\n");
        auto package = fixture(directory);
        package.artifacts.push_back({"original-report", "external_note",
                                     directory / "report.html",
                                     PrototypeArtifactLicense::Authorized});
        const auto collision = directory / "collision.manifest.json";
        writePrototypeReportManifest(collision, package);
        const auto bundle = directory / "rejected-bundle";
        const auto before = directoryContents(directory);
        requireFailure([&] { writePrototypeReportBundle({collision, bundle}); },
                       "reserved bundle root name: report.html");
        require(!fs::exists(bundle) && directoryContents(directory) == before &&
                    read(directory / "report.html") == "original report artifact\n",
                "staging failure leaves no partial bundle or modified source");

        // All generated root names are reserved, including case and lexical
        // aliases and directories occupying those root names. Each case uses
        // an independent fixture so case-insensitive filesystems do not collide.
        const char* const reservedNames[] = {
            "replay.json",
            "study.manifest.json",
            "REPLAY.JSON",
            "Study.Manifest.Json",
            "Report.HTML",
            "./replay.json",
            "./Study.Manifest.Json",
            "report.html/note.txt",
            "REPLAY.JSON/note.txt",
            "study.manifest.json/note.txt",
#ifndef _WIN32
            // These spellings are ordinary files on POSIX; on Win32 the
            // source-path API may already interpret them as aliases.
            "replay.json.",
            "report.html ",
#endif
        };
        unsigned metadataCase = 0;
        for (const auto* name : reservedNames) {
            const auto caseDirectory = directory / ("metadata-" + std::to_string(++metadataCase));
            fs::create_directory(caseDirectory);
            for (const auto* fixtureName : {"case.csv", "case.csv.manifest.json", "note.txt"})
                fs::copy_file(directory / fixtureName, caseDirectory / fixtureName);
            const auto source = caseDirectory / name;
            fs::create_directories(source.parent_path());
            const std::string sourceBytes = "original metadata artifact\n";
            write(source, sourceBytes);
            auto metadataPackage = fixture(caseDirectory);
            metadataPackage.artifacts.push_back({"original-metadata", "external_note", source,
                                                 PrototypeArtifactLicense::Authorized});
            const auto metadataManifest = caseDirectory / "input.manifest.json";
            writePrototypeReportManifest(metadataManifest, metadataPackage);
            // Preserve the supplied spelling even when the manifest writer
            // canonicalizes it on the current filesystem.
            auto metadataJson = json::parse(read(metadataManifest));
            metadataJson.object.at("artifacts").array.back().object["path"] = json::Json::string(name);
            metadataJson.object.erase("identity");
            metadataJson.object["identity"] =
                json::Json::string(vehicle::common::sha256(json::compact(metadataJson)));
            write(metadataManifest, json::compact(metadataJson));
            // Such paths are still legal in standalone reports.
            writePrototypeReport({metadataManifest, caseDirectory / "standalone.html"});
            const auto metadataBefore = directoryContents(caseDirectory);
            const auto metadataBundle = caseDirectory / "bundle";
            requireFailure([&] { writePrototypeReportBundle({metadataManifest, metadataBundle}); },
                           "reserved bundle root name: " + std::string(name));
            require(!fs::exists(metadataBundle) && directoryContents(caseDirectory) == metadataBefore &&
                        read(source) == sourceBytes,
                    "metadata collision leaves no partial bundle or changed source");
        }

        // Do not reserve the same names below an ordinary bundle directory.
        const auto nestedDirectory = directory / "nested-case";
        fs::create_directories(nestedDirectory / "evidence");
        for (const auto* fixtureName : {"case.csv", "case.csv.manifest.json", "note.txt"})
            fs::copy_file(directory / fixtureName, nestedDirectory / fixtureName);
        auto nestedPackage = fixture(nestedDirectory);
        for (const auto* name : {"replay.json", "study.manifest.json", "report.html"}) {
            const auto source = nestedDirectory / "evidence" / name;
            write(source, std::string("nested artifact: ") + name + "\n");
            nestedPackage.artifacts.push_back({std::string("nested-") + name, "external_note", source,
                                               PrototypeArtifactLicense::Authorized});
        }
        // The report intentionally includes its input manifest filename.
        const auto nestedManifest = nestedDirectory / "study.manifest.json";
        const auto nestedReport = nestedDirectory / "nested-report.html";
        const auto nestedBundle = nestedDirectory / "nested-bundle";
        const auto nestedReplay = nestedDirectory / "nested-replayed.html";
        writePrototypeReportManifest(nestedManifest, nestedPackage);
        writePrototypeReport({nestedManifest, nestedReport});
        writePrototypeReportBundle({nestedManifest, nestedBundle});
        for (const auto* name : {"replay.json", "study.manifest.json", "report.html"})
            require(read(nestedBundle / "evidence" / name) == read(nestedDirectory / "evidence" / name),
                    "nested metadata-named artifact preserves bytes");
        writePrototypeReport({nestedBundle / "study.manifest.json", nestedReplay});
        require(read(nestedManifest) == read(nestedBundle / "study.manifest.json") &&
                    read(nestedReport) == read(nestedBundle / "report.html") &&
                    read(nestedReport) == read(nestedReplay),
                "nested metadata-named artifacts replay with the same manifest and report bytes");
    } catch (...) {
        std::error_code ignored;
        fs::remove_all(directory, ignored);
        throw;
    }
    std::error_code ignored;
    fs::remove_all(directory, ignored);
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "tamper_and_escape") {
            tamperAndEscape();
            rejectionDiagnostics();
        } else if (name == "rejection_diagnostics") {
            rejectionDiagnostics();
        } else if (name == "identity_and_order") {
            tamperAndEscape();
        } else {
            return 2;
        }
        std::cout << "prototype_report." << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
