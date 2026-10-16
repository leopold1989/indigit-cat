#include "vehicle/experiment_report.hpp"
#include "vehicle/manifest.hpp"

#include <filesystem>
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <sstream>
#include <string>
#include <vector>

// REQ-022: real manifest/CSV records. These tests have not been run under the
// current no-build instruction; no red/green result is claimed.
namespace {
namespace fs = std::filesystem;
using namespace vehicle::app;
void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}
std::string read(const fs::path& path) {
    std::ifstream input(path, std::ios::binary);
    require(input.is_open(), "open test artifact");
    return {std::istreambuf_iterator<char>(input), {}};
}
void write(const fs::path& path, const std::string& bytes) {
    std::ofstream output(path, std::ios::binary | std::ios::trunc);
    output.exceptions(std::ios::badbit | std::ios::failbit);
    output << bytes;
}
void replace(std::string& text, const std::string& old, const std::string& value) {
    const auto at = text.find(old);
    require(at != std::string::npos, "test mutation target exists");
    text.replace(at, old.size(), value);
}
struct Fixture {
    fs::path directory, csv, manifest, html;
    Manifest record;
    explicit Fixture(const std::string& name, Options options = {}, const std::string& duration = "0.003") {
        directory = fs::temp_directory_path() / ("vehicle-report-" + name);
        fs::remove_all(directory);
        fs::create_directory(directory);
        csv = directory / "A.csv";
        manifest = manifestPathFor(csv);
        html = directory / "report.html";
        options.emplace_back("--duration", duration);
        const auto request = parseOptions(options);
        runToCsv(request, csv);
        record = describe(request, "cli");
        seal();
    }
    ~Fixture() {
        std::error_code ignored;
        fs::remove_all(directory, ignored);
    }
    void seal() {
        attachCsv(record, csv);
        writeManifest(record, manifest);
    }
    void report() { writeExperimentReport({manifest, {}, html}); }
    void reject(const std::string& reason, const std::string& diagnostic = {}) {
        bool failed = false;
        std::string message;
        try {
            report();
        } catch (const std::exception& error) {
            failed = true;
            message = error.what();
        }
        require(failed && !fs::exists(html), "must reject without report: " + reason);
        require(diagnostic.empty() || message.find(diagnostic) != std::string::npos,
                "specific rejection diagnostic for " + reason + ": " + message);
    }
};
void single() {
    Fixture f("single");
    const auto before = read(f.csv), originalManifest = read(f.manifest);
    f.report();
    const auto html = read(f.html);
    require(html.find("A.csv") != std::string::npos && html.find("SHA-256") != std::string::npos,
            "report identifies original record and digest");
    require(html.find("speed_x_m_s") != std::string::npos && html.find("acceleration_x_m_s2") != std::string::npos,
            "recorded field definitions");
    require(html.find("execution_status") != std::string::npos && html.find("scientific_validation") != std::string::npos,
            "separate execution/scientific status");
    require(html.find("未执行重算") != std::string::npos && html.find("未执行科学验证") != std::string::npos,
            "integrity is not replay or validation");
    require(html.find("<script") == std::string::npos && html.find("src=\"http") == std::string::npos && html.find("href=\"http") == std::string::npos,
            "self-contained report");
    require(before == read(f.csv) && originalManifest == read(f.manifest), "input files stay unchanged");
}
void schemas() {
    for (const auto& [name, options] : std::vector<std::pair<std::string, Options>>{
             {"legacy", {}}, {"extended", {{"--model", "extended"}}}, {"grade", {{"--road-grade", "0.1"}}}, {"extended-grade", {{"--model", "extended"}, {"--road-grade", "0.1"}}}, {"mapped", {{"--model", "extended"}, {"--aeromap", VEHICLE_PLANAR_MAP}, {"--aero-policy", "exploratory"}, {"--ride-height-m", "0.15"}}}}) {
        Fixture f(name, options);
        f.report();
        require(read(f.html).find(f.record.csvSchema) != std::string::npos, "all five schema identities");
        require(read(f.html).find(f.directory.generic_string()) == std::string::npos, "no internal absolute path");
        require(read(f.html).find(VEHICLE_PLANAR_MAP) == std::string::npos, "absolute AeroMap path stays in original manifest only");
    }
    Fixture ev("ev", {{"--model", "extended"}, {"--powertrain", "electric"}});
    ev.report(); // Explicit EV-only unavailable columns must remain accepted.
    require(read(ev.html).find("缺失/不适用") != std::string::npos, "explicit unavailable field definition");
}
void comparison() {
    Fixture a("comparison-A", {{"--initial-speed", "10"}}), b("comparison-B", {{"--step-s", "0.002"}}, "0.004");
    a.record.options.emplace_back("--A-only", "0");
    a.seal();
    b.record.options.emplace_back("--B-only", "12");
    b.seal();
    writeExperimentReport({a.manifest, b.manifest, a.html});
    const auto html = read(a.html);
    for (const auto* word : {"仅 A 有", "仅 B 有", "相同", "不同", "A ·", "B ·", "stroke-dasharray"})
        require(html.find(word) != std::string::npos, "A/B union or accessible legends");
    const auto points = [&](std::size_t& position) {
        position = html.find("points=\"", position);
        require(position != std::string::npos, "SVG series present");
        position += 8;
        const auto end = html.find('"', position);
        std::istringstream input(html.substr(position, end - position));
        position = end;
        std::vector<double> x;
        for (std::string point; input >> point;)
            x.push_back(std::stod(point.substr(0, point.find(','))));
        return x;
    };
    std::size_t position = 0;
    const auto ax = points(position), bx = points(position);
    require(ax.size() == 4 && bx.size() == 3, "each original sample is plotted");
    const double span = bx.back() - bx.front();
    require(span > 0 && std::abs((ax[1] - bx.front()) / span - 0.25) < 1e-12 &&
                std::abs((ax.back() - bx.front()) / span - 0.75) < 1e-12 &&
                std::abs((bx[1] - bx.front()) / span - 0.5) < 1e-12,
            "0.001/0.003/0.002 map to quarter/three-quarter/half of the real 0..0.004 time range");
}
void statuses() {
    for (const auto* status : {"partial (exported before completion)", "failed"}) {
        Fixture f(std::string(status).starts_with("partial") ? "partial" : "failed");
        f.record.executionStatus = status;
        f.record.scientificValidation = "validated <untrusted>";
        f.record.replayable = true;
        f.record.replayNote = "record claim only";
        f.seal();
        f.report();
        const auto html = read(f.html);
        require(html.find(status) != std::string::npos && html.find("validated &lt;untrusted&gt;") != std::string::npos,
                "preserve input status including untrusted validation claim");
        require(html.find("仅为记录声明") != std::string::npos, "do not certify replayability");
    }
}
void degenerate() {
    for (const auto* stop : {"0", "2"}) {
        Fixture f(std::string("degenerate-") + stop, {{"--initial-speed", "0"}, {"--throttle", "0"}, {"--stop-after-steps", stop}});
        f.report();
        const auto html = read(f.html);
        require(html.find("<circle") != std::string::npos && html.find("<polyline") != std::string::npos,
                "single and constant series have visible markers");
        require(html.find("nan") == std::string::npos && html.find("inf") == std::string::npos,
                "finite SVG ranges");
    }
}
void extremes() {
    // Replacing normalized scaling with (max-min) makes opposite finite
    // DBL_MAX-scale endpoints overflow, yielding invalid SVG coordinates.
    Fixture f("extremes");
    auto text = read(f.csv);
    const auto start = text.find('\n', text.find("time_s,")) + 1;
    const auto end = text.find('\n', start);
    const auto row = text.substr(start, end - start);
    const auto tail = row.substr(row.find(',', row.find(',', row.find(',') + 1) + 1));
    text = text.substr(0, start) + "-1.7e308,0,-1.7e308" + tail + "\n1.7e308,0,1.7e308" + tail + "\n";
    write(f.csv, text);
    f.seal();
    f.report();
    const auto html = read(f.html);
    std::size_t position = 0, count = 0;
    while ((position = html.find("points=\"", position)) != std::string::npos) {
        position += 8;
        const auto end = html.find('"', position);
        std::istringstream input(html.substr(position, end - position));
        for (std::string point; input >> point;) {
            const auto x = std::stod(point.substr(0, point.find(',')));
            const auto y = std::stod(point.substr(point.find(',') + 1));
            require(std::isfinite(x) && std::isfinite(y) && x >= 86 && x <= 880 && y >= 36 && y <= 276,
                    "all extreme-value plot coordinates are finite and within the SVG plot area");
            ++count;
        }
        position = end;
    }
    require(count == 4, "both two-point extreme series are retained");
}
void missingMetadata() {
    Fixture f("missing-metadata");
    auto text = read(f.manifest);
    for (const auto* key : {"execution_status", "scientific_validation", "replayable", "seed", "solver_threads", "parameter_provenance"}) {
        const auto at = text.find(std::string("  \"") + key + "\":");
        require(at != std::string::npos, "metadata fixture field");
        text.erase(at, text.find('\n', at) - at + 1);
    }
    write(f.manifest, text);
    f.report();
    const auto html = read(f.html);
    require(html.find("<th>execution_status</th><td>缺失</td>") != std::string::npos &&
                html.find("<th>seed</th><td>缺失</td>") != std::string::npos,
            "absent metadata is missing rather than Manifest struct defaults");
}
void escaping() {
    Fixture f("escaping");
    f.record.replayNote = "<img src=x onerror='bad'> & \"quoted\"";
    f.record.options.emplace_back("<key>", "<&\"'>");
    f.seal();
    f.report();
    const auto html = read(f.html);
    require(html.find("<img") == std::string::npos && html.find("&lt;img") != std::string::npos &&
                html.find("&amp;") != std::string::npos && html.find("&quot;") != std::string::npos &&
                html.find("&#39;") != std::string::npos,
            "all external text is escaped");
}
void identity() {
    for (int mode = 0; mode < 8; ++mode) {
        Fixture f("identity-" + std::to_string(mode));
        if (mode == 0)
            f.record.csvSha256 = std::string(64, '0');
        if (mode == 1)
            ++f.record.csvBytes;
        if (mode == 2)
            f.record.manifestSchema = "vehicle-experiment-manifest-3";
        if (mode == 3)
            f.record.csvSchema = "unknown";
        if (mode == 4)
            f.record.modelVersion = "wrong";
        if (mode == 5)
            f.record.integrator = "wrong";
        if (mode == 6)
            f.record.model = "extended";
        if (mode == 7)
            f.record.manifestSchema = "vehicle-experiment-manifest-2";
        writeManifest(f.record, f.manifest);
        f.reject("identity or digest");
    }
    // Keep CSV bytes unchanged; a self-consistent edit of manifest metadata
    // and frozen options must still be checked against its CSV declarations.
    for (int mode = 0; mode < 4; ++mode) {
        Fixture f("mapped-identity-" + std::to_string(mode),
                  {{"--model", "extended"}, {"--aeromap", VEHICLE_PLANAR_MAP}, {"--aero-policy", "exploratory"}, {"--ride-height-m", "0.15"}});
        if (mode == 0)
            f.record.aeromap->provenance = "measured";
        if (mode == 1)
            f.record.aeromap->schema = "unknown";
        if (mode == 2) {
            f.record.aeromap->policy = "scientific";
            for (auto& [key, value] : f.record.options)
                if (key == "--aero-policy")
                    value = "scientific";
        }
        if (mode == 3) {
            f.record.aeromap->rideHeightM = 0.16;
            for (auto& [key, value] : f.record.options)
                if (key == "--ride-height-m")
                    value = "0.16";
        }
        writeManifest(f.record, f.manifest);
        f.reject("manifest-only AeroMap declaration edit", mode == 1 ? "unsupported AeroMap schema" : "CSV AeroMap declarations");
    }
}
void malformed() {
    for (const auto* bad : {"nan", "inf", "1oops", "", "1e999"}) {
        Fixture f("number-" + std::string(bad).replace(0, 0, "x"));
        auto text = read(f.csv);
        const auto header = text.find("time_s,");
        const auto row = text.find('\n', header) + 1;
        text.replace(row, text.find(',', row) - row, bad);
        write(f.csv, text);
        f.seal();
        f.reject("invalid required finite number");
    }
    for (int mode = 0; mode < 7; ++mode) {
        Fixture f("structure-" + std::to_string(mode));
        auto text = read(f.csv);
        if (mode == 0)
            replace(text, "speed_x_m_s,", "speed_x_km_h,");
        if (mode == 1)
            replace(text, "position_x_m,", "time_s,");
        if (mode == 2)
            replace(text, "# frame=world;", "# frame=body;");
        if (mode == 3)
            replace(text, "# schema=longitudinal-demo-1", "# schema=unknown");
        if (mode == 4)
            text = text.substr(0, text.find('\n', text.find("time_s,")) + 1);
        if (mode == 5)
            text += "0,1\n";
        if (mode == 6) {
            const auto row = text.find('\n', text.find("time_s,")) + 1;
            const auto end = text.find('\n', row) + 1;
            text.insert(end, text.substr(row, end - row));
        }
        write(f.csv, text);
        f.seal();
        f.reject("schema/units/shape/time");
    }
    Fixture f("forbidden-empty");
    auto text = read(f.csv);
    const auto first = text.find('\n', text.find("time_s,")) + 1;
    const auto comma = text.find(',', first);
    text.erase(comma + 1, text.find(',', comma + 1) - comma - 1);
    write(f.csv, text);
    f.seal();
    f.reject("legacy position cannot be empty");
}
void paths() {
    for (const auto* path : {"../A.csv", "sub/A.csv", "sub\\A.csv", "C:A.csv", "/A.csv", ".", ".."}) {
        Fixture f("path");
        f.record.csvFile = path;
        writeManifest(f.record, f.manifest);
        f.reject("CSV must be a local filename");
    }
    Fixture f("symlink");
    Fixture outside("outside");
    std::error_code error;
    fs::create_symlink(outside.csv, f.directory / "alias.csv", error);
    if (!error) {
        f.record.csvFile = "alias.csv";
        writeManifest(f.record, f.manifest);
        f.reject("resolved CSV escapes manifest directory");
    } // Symlinks may require Windows developer mode; lexical paths always tested.
}
void limits() {
    {
        Fixture f("manifest-size");
        write(f.manifest, read(f.manifest) + std::string(1024 * 1024, ' '));
        f.reject("valid JSON exceeds manifest limit", "1 MiB");
    }
    {
        Fixture f("line-size");
        auto text = read(f.csv);
        text.insert(text.find('\n') + 1, "#" + std::string(64 * 1024, 'x') + "\n");
        write(f.csv, text);
        f.seal();
        f.reject("line limit", "64 KiB");
    }
    {
        Fixture f("csv-size");
        auto text = read(f.csv);
        const auto afterIdentity = text.find('\n') + 1;
        std::string legalComments;
        const auto comment = "#" + std::string(65534, ' ') + "\n";
        for (int i = 0; i < 1025; ++i)
            legalComments += comment;
        text.insert(afterIdentity, legalComments);
        write(f.csv, text);
        f.seal();
        f.reject("valid CSV exceeds size limit", "64 MiB");
    }
    {
        Fixture f("row-count");
        auto text = read(f.csv);
        const auto row = text.find('\n', text.find("time_s,")) + 1;
        const auto sample = text.substr(row, text.find('\n', row) - row + 1);
        auto header = text.substr(0, row);
        for (int i = 0; i < 200001; ++i)
            header += std::to_string(i) + sample.substr(sample.find(','));
        write(f.csv, header);
        f.seal();
        f.reject("record count limit", "200000");
    }
}
void output() {
    Fixture f("output");
    write(f.html, "existing report");
    bool failed = false;
    try {
        f.report();
    } catch (const std::exception&) {
        failed = true;
    }
    require(failed && read(f.html) == "existing report", "no clobber existing output");
    const auto original = read(f.csv);
    failed = false;
    try {
        writeExperimentReport({f.manifest, {}, f.csv});
    } catch (const std::exception&) {
        failed = true;
    }
    require(failed && read(f.csv) == original, "output cannot alias input");
    fs::create_hard_link(f.csv, f.directory / "alias.html");
    failed = false;
    try {
        writeExperimentReport({f.manifest, {}, f.directory / "alias.html"});
    } catch (const std::exception&) {
        failed = true;
    }
    require(failed && read(f.csv) == original, "hard-linked input preserved");
    failed = false;
    try {
        writeExperimentReport({f.manifest, {}, f.directory / "missing" / "report.html"});
    } catch (const std::exception&) {
        failed = true;
    }
    require(failed && !fs::exists(f.directory / "missing"), "write failure does not create success or parent");
    for (const auto& entry : fs::directory_iterator(f.directory))
        require(!entry.is_directory(), "staging cleaned after output failure");
    const auto dangling = f.directory / "dangling.html";
    std::error_code error;
    fs::create_symlink(f.directory / "absent.html", dangling, error);
    if (!error) {
        failed = false;
        try {
            writeExperimentReport({f.manifest, {}, dangling});
        } catch (const std::exception&) {
            failed = true;
        }
        require(failed && fs::is_symlink(fs::symlink_status(dangling)) && !fs::exists(f.directory / "absent.html"),
                "dangling output symlink cannot be followed or replaced");
    }
}
} // namespace
int main(int argc, char** argv) {
    try {
        const std::string name = argc == 2 ? argv[1] : "";
        if (name == "single")
            single();
        else if (name == "schemas")
            schemas();
        else if (name == "comparison")
            comparison();
        else if (name == "statuses")
            statuses();
        else if (name == "degenerate")
            degenerate();
        else if (name == "escaping")
            escaping();
        else if (name == "extremes")
            extremes();
        else if (name == "missing_metadata")
            missingMetadata();
        else if (name == "identity")
            identity();
        else if (name == "malformed")
            malformed();
        else if (name == "paths")
            paths();
        else if (name == "limits")
            limits();
        else if (name == "output")
            output();
        else
            throw std::runtime_error("unknown test");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
