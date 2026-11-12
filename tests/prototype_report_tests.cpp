#include "vehicle/prototype_report.hpp"

#include <filesystem>
#include <fstream>
#include <iostream>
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
        {"case-1", "<candidate & one>", "flat", "nominal", {"case-csv", "case-manifest"}}};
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
    const auto directory =
        fs::temp_directory_path() / "vehicle-prototype-report-tamper";
    fs::remove_all(directory);
    fs::create_directory(directory);
    try {
        write(directory / "case.csv", "time_s,value\n0,1\n");
        write(directory / "case.csv.manifest.json", "{\"schema\":\"fixture\"}\n");
        write(directory / "note.txt", "external <b>note</b> & evidence\n");
        write(directory / "omitted.txt", "VENDOR-BYTES-DO-NOT-BUNDLE\n");
        const auto manifest = directory / "study.manifest.json";
        writePrototypeReportManifest(manifest, fixture(directory));

        const auto report = directory / "report.html";
        writePrototypeReport({manifest, report});
        const auto rendered = read(report);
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

} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "tamper_and_escape")
            tamperAndEscape();
        else
            return 2;
        std::cout << "prototype_report." << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
