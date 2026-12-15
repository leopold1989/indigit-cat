#include "vehicle/experiment_report.hpp"
#include "vehicle/manifest.hpp"

#include <charconv>
#include <filesystem>
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <sstream>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

// REQ-022 / REQ-054: real manifest/CSV records and path preservation.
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
bool fileLink(const fs::path& target, const fs::path& link) {
    std::error_code error;
#ifdef _WIN32
    // MinGW 13 create_symlink is unimplemented; exercise the actual OS API.
    if (!CreateSymbolicLinkW(link.c_str(), target.c_str(), SYMBOLIC_LINK_FLAG_ALLOW_UNPRIVILEGED_CREATE))
        error = std::error_code(static_cast<int>(GetLastError()), std::system_category());
#else
    fs::create_symlink(target, link, error);
#endif
    std::cout << "file_symlink=" << (error ? "NOT_RUN" : "CREATED") << " error=" << error.value() << ':' << error.message() << '\n';
    if (error) {
#ifdef _WIN32
        require(error.value() == ERROR_PRIVILEGE_NOT_HELD, "unexpected native link creation failure");
#else
        require(error == std::errc::operation_not_permitted || error == std::errc::operation_not_supported,
                "unexpected link creation failure");
#endif
    }
    if (!error) {
#ifdef _WIN32
        const auto attributes = GetFileAttributesW(link.c_str());
        require(attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_REPARSE_POINT),
                "native fixture is a real reparse point");
#else
        require(fs::is_symlink(fs::symlink_status(link)), "fixture is a real symlink");
#endif
    }
    return !error;
}
std::string_view attribute(std::string_view tag, std::string_view name) {
    const auto key = " " + std::string(name) + "=\"";
    const auto at = tag.find(key);
    require(at != std::string_view::npos, "SVG numeric attribute exists: " + std::string(name));
    const auto begin = at + key.size(), end = tag.find('"', begin);
    require(end != std::string_view::npos && end > begin, "SVG numeric attribute is complete and nonempty");
    return tag.substr(begin, end - begin);
}
double svgNumber(std::string_view token) {
    double value = 0;
    const auto parsed = std::from_chars(token.data(), token.data() + token.size(), value);
    require(!token.empty() && parsed.ec == std::errc{} && parsed.ptr == token.data() + token.size() && std::isfinite(value),
            "SVG numeric token is a complete finite number");
    return value;
}
std::vector<std::string_view> tags(std::string_view svg, std::string_view name) {
    std::vector<std::string_view> result;
    const auto opening = "<" + std::string(name) + " ";
    for (std::size_t at = 0; (at = svg.find(opening, at)) != std::string_view::npos;) {
        const auto end = svg.find('>', at);
        require(end != std::string_view::npos, "SVG opening tag is complete");
        result.push_back(svg.substr(at, end - at + 1));
        at = end + 1;
    }
    return result;
}
void finiteCharts(const std::string& html, std::size_t samplesPerChart) {
    // Guard actual plotted data, not arbitrary prose such as parameter_provenance.
    // Removing a chart/series/marker must fail before any coordinate loop.
    const auto charts = tags(html, "svg");
    require(charts.size() == 2, "both recorded speed and acceleration SVG charts exist");
    std::size_t position = 0;
    for (const auto opening : charts) {
        const auto at = html.find(opening, position), end = html.find("</svg>", at);
        require(end != std::string::npos, "SVG chart has a closing tag");
        const std::string_view svg(html.data() + at, end + 6 - at);
        position = end + 6;
        const auto lines = tags(svg, "polyline"), markers = tags(svg, "circle"), labels = tags(svg, "text");
        require(lines.size() == 1 && markers.size() == 2 && labels.size() >= 3,
                "single-record charts retain their series, both endpoint markers and axis labels");
        std::vector<std::pair<double, double>> points;
        std::istringstream input{std::string(attribute(lines.front(), "points"))};
        for (std::string token; input >> token;) {
            const auto comma = token.find(',');
            require(comma != std::string::npos && token.find(',', comma + 1) == std::string::npos,
                    "each SVG point has exactly two coordinates");
            const auto x = svgNumber(std::string_view(token).substr(0, comma));
            const auto y = svgNumber(std::string_view(token).substr(comma + 1));
            require(x >= 86 && x <= 880 && y >= 36 && y <= 276, "data coordinates stay inside the SVG plot area");
            points.emplace_back(x, y);
        }
        require(points.size() == samplesPerChart, "each original sample is retained in each chart");
        for (std::size_t i = 0; i < markers.size(); ++i) {
            const auto x = svgNumber(attribute(markers[i], "cx")), y = svgNumber(attribute(markers[i], "cy"));
            const auto endpoint = i == 0 ? points.front() : points.back();
            require(x == endpoint.first && y == endpoint.second && svgNumber(attribute(markers[i], "r")) > 0,
                    "visible endpoint markers coincide with actual finite data points");
        }
        for (const auto label : labels) {
            (void)svgNumber(attribute(label, "x"));
            (void)svgNumber(attribute(label, "y"));
        }
    }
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
    {
        Fixture f("degenerate-empty");
        auto text = read(f.csv);
        text.resize(text.find('\n', text.find("time_s,")) + 1);
        write(f.csv, text);
        f.seal();
        f.reject("empty data cannot be replaced by a fabricated chart", "data records");
    }
    for (const auto* stop : {"0", "2"}) {
        Fixture f(std::string("degenerate-") + stop, {{"--initial-speed", "0"}, {"--throttle", "0"}, {"--stop-after-steps", stop}});
        f.report();
        const auto html = read(f.html);
        require(html.find("parameter_provenance") != std::string::npos, "retain parameter source metadata");
        finiteCharts(html, std::string_view(stop) == "0" ? 1 : 3);
    }
    Fixture constant("degenerate-nonzero", {{"--initial-speed", "7"}, {"--throttle", "0"}, {"--rolling-coefficient", "0"}, {"--drag-area-m2", "0"}});
    constant.report();
    finiteCharts(read(constant.html), 4);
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
    finiteCharts(read(f.html), 2);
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
    {
        Fixture unicode("unicode");
        const auto originalDirectory = unicode.directory;
        unicode.directory += fs::path(u8" 中文 空格");
        fs::rename(originalDirectory, unicode.directory);
        unicode.csv = unicode.directory / fs::path(u8"记录 A.csv");
        unicode.manifest = unicode.directory / fs::path(u8"清单 A.json");
        unicode.html = unicode.directory / fs::path(u8"报告 A.html");
        fs::rename(unicode.directory / "A.csv", unicode.csv);
        fs::rename(unicode.directory / "A.csv.manifest.json", unicode.manifest);
        unicode.seal();
        const auto csv = read(unicode.csv), manifest = read(unicode.manifest);
        unicode.report();
        const auto html = read(unicode.html);
        require(html.find("<tr><th>清单文件</th><td>清单 A.json</td></tr>\n") != std::string::npos &&
                    html.find("<tr><th>CSV 文件</th><td>记录 A.csv</td></tr>\n") != std::string::npos,
                "Unicode manifest and CSV leaf names retain exact UTF-8 display");
        require(html.find("中文 空格") == std::string::npos,
                "Unicode absolute directory is not displayed");
        require(csv == read(unicode.csv) && manifest == read(unicode.manifest),
                "Unicode input records stay byte-identical");
        require(fs::is_regular_file(unicode.html), "Unicode report output is written");
    }
    for (const auto* path : {"../A.csv", "sub/A.csv", "sub\\A.csv", "C:A.csv", "/A.csv", ".", ".."}) {
        Fixture f("path");
        f.record.csvFile = path;
        writeManifest(f.record, f.manifest);
        f.reject("CSV must be a local filename");
    }
    for (const auto* kind : {"absolute", "relative", "chain"}) {
        Fixture f(std::string("local-link-") + kind);
        const auto original = read(f.csv);
        const auto alias = f.directory / "alias.csv";
        if (!fileLink(std::string_view(kind) == "absolute" ? f.csv : fs::path("A.csv"), alias))
            continue;
        if (std::string_view(kind) == "chain" && !fileLink("alias.csv", f.directory / "chain.csv"))
            continue;
        f.record.csvFile = std::string_view(kind) == "chain" ? "chain.csv" : "alias.csv";
        writeManifest(f.record, f.manifest);
        const auto manifest = read(f.manifest);
        f.report();
        require(fs::is_regular_file(f.html) && read(f.csv) == original && read(f.manifest) == manifest,
                "same-directory links preserve valid records and source bytes");
    }
    {
        Fixture hardlink("local-hardlink");
        fs::create_hard_link(hardlink.csv, hardlink.directory / "alias.csv");
        hardlink.record.csvFile = "alias.csv";
        writeManifest(hardlink.record, hardlink.manifest);
        const auto csv = read(hardlink.csv), manifest = read(hardlink.manifest);
        hardlink.report();
        require(read(hardlink.csv) == csv && read(hardlink.manifest) == manifest,
                "same-directory hardlink preserves original input bytes");
    }
    for (const auto* kind : {"absolute", "relative", "chain"}) {
        Fixture f(std::string("outside-link-") + kind);
        Fixture outside("outside");
        const auto target = std::string_view(kind) == "absolute" ? outside.csv : fs::relative(outside.csv, f.directory);
        if (!fileLink(target, f.directory / "alias.csv"))
            continue;
        if (std::string_view(kind) == "chain" && !fileLink("alias.csv", f.directory / "chain.csv"))
            continue;
        f.record.csvFile = std::string_view(kind) == "chain" ? "chain.csv" : "alias.csv";
        writeManifest(f.record, f.manifest);
        const auto csv = read(outside.csv), manifest = read(f.manifest);
        f.reject("resolved CSV escapes manifest directory", "resolved CSV escapes manifest directory");
        require(read(outside.csv) == csv && read(f.manifest) == manifest, "rejected link leaves originals unchanged");
    }
    for (const auto* kind : {"missing", "directory"}) {
        Fixture invalid(std::string("invalid-csv-") + kind);
        fs::remove(invalid.csv);
        if (std::string_view(kind) == "directory")
            fs::create_directory(invalid.csv);
        invalid.reject("missing or non-file CSV cannot produce a report");
    }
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
    const auto linkedOutput = f.directory / "linked-input.html";
    if (fileLink(f.csv, linkedOutput)) {
        failed = false;
        try {
            writeExperimentReport({f.manifest, {}, linkedOutput});
        } catch (const std::exception&) {
            failed = true;
        }
        require(failed && read(f.csv) == original, "output symlink cannot overwrite the original CSV");
    }
    if (fileLink(f.directory / "absent.html", dangling)) {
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
