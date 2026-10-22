#include "vehicle/manifest.hpp"

#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>

// Experiment manifest / replay tests (ARCHITECTURE section 9 subset).
// Reproducibility and explicit-failure checks only; not scientific validation.
namespace {
namespace fs = std::filesystem;
using namespace vehicle::app;

void require(bool condition, const std::string& message) {
    if (!condition)
        throw std::runtime_error(message);
}

fs::path scratch(const std::string& name) {
    const auto directory = fs::temp_directory_path() / ("vehicle-manifest-" + name);
    fs::remove_all(directory);
    fs::create_directories(directory);
    return directory;
}

fs::path record(const fs::path& directory, const Options& options) {
    const auto csv = directory / "run.csv";
    const auto request = parseOptions(options);
    runToCsv(request, csv);
    auto manifest = describe(request, "cli");
    manifest.options = options;
    manifest.replayable = true;
    manifest.replayNote = "test";
    attachCsv(manifest, csv);
    writeManifest(manifest, manifestPathFor(csv));
    return manifestPathFor(csv);
}

void manifestRoundtrip() {
    // FIPS 180-2 reference vectors for the std-only SHA-256.
    require(sha256("") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "sha256 empty");
    require(sha256("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "sha256 abc");
    require(sha256("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") ==
                "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1",
            "sha256 two-block");
    const auto directory = scratch("roundtrip");
    const Options options{{"--model", "extended"}, {"--duration", "0.2"}, {"--steer", "2"}, {"--road", "wet"}};
    const auto path = record(directory, options);
    const auto m = readManifest(path);
    require(m.model == "extended" && m.csvSchema == "longitudinal-slip-thermal-6", "model/schema roundtrip");
    require(m.options == options, "options roundtrip");
    require(m.stepS == 0.001 && m.seed == "none" && m.solverThreads == 1, "solver settings roundtrip");
    require(m.parameterProvenance == "assumed", "provenance roundtrip");
    require(m.executionStatus == "completed" && m.scientificValidation == "unvalidated",
            "execution status kept separate from validation");
    require(m.csvFile == "run.csv" && m.csvSha256 == sha256File(directory / "run.csv") &&
                m.csvBytes == fs::file_size(directory / "run.csv"),
            "csv hash/size roundtrip");
    // Unknown keys and missing required keys are rejected, not defaulted.
    {
        std::ofstream bad(directory / "bad.json");
        bad << "{\"manifest_schema\": \"vehicle-experiment-manifest-1\", \"model\": \"legacy\"}";
    }
    bool rejected = false;
    try {
        readManifest(directory / "bad.json");
    } catch (const std::runtime_error&) {
        rejected = true;
    }
    require(rejected, "manifest missing required keys must be rejected");
}

void replayCsvSemantics() {
    for (const auto& options : {Options{{"--duration", "0.01"}},
                                Options{{"--model", "extended"}, {"--duration", "0.01"}},
                                Options{{"--model", "extended"}, {"--powertrain", "combustion"}, {"--duration", "0.01"}}}) {
        const auto directory = scratch("csv-semantics");
        const auto path = record(directory, options);
        const auto csv = directory / "run.csv";
        auto manifest = readManifest(path);
        std::ifstream input(csv, std::ios::binary);
        const std::string original((std::istreambuf_iterator<char>(input)), {});
        require(!input.bad(), "read recorded CSV bytes");
        input.close();
        std::string lf;
        for (std::size_t i = 0; i < original.size(); ++i) {
            if (original[i] == '\r' && i + 1 < original.size() && original[i + 1] == '\n')
                continue;
            lf += original[i];
        }
        const auto writeCsv = [&](const std::string& bytes, bool refreshHash = true) {
            std::ofstream output(csv, std::ios::binary | std::ios::trunc);
            output.exceptions(std::ios::failbit | std::ios::badbit);
            output << bytes;
            output.close();
            if (refreshHash) {
                attachCsv(manifest, csv);
                writeManifest(manifest, path);
            }
        };
        const auto lineEndings = [](const std::string& text, const std::string& ending) {
            std::string bytes;
            for (const char ch : text)
                bytes += ch == '\n' ? ending : std::string(1, ch);
            return bytes;
        };
        for (const std::string ending : {"\n", "\r\n"}) {
            auto bytes = lineEndings(lf, ending);
            writeCsv(bytes, false);
            if (bytes != original) {
                const auto tampered = replay(path);
                require(!tampered.hashMatches && !tampered.passed, "line-ending changes still invalidate the byte hash");
            }
            writeCsv(bytes);
            const auto result = replay(path);
            require(result.hashMatches && result.structureMatches && result.passed && result.maxNormalizedDifference == 0,
                    "LF/CRLF comments, columns and numeric/empty cells must replay identically");
            bytes.resize(bytes.size() - ending.size());
            writeCsv(bytes);
            require(replay(path).passed, "final CSV row without a line ending must replay");
            // Restore the original manifest hash for the next stale-hash check.
            writeCsv(original);
        }
        const auto header = lf.find("\ntime_s,");
        require(header != std::string::npos, "CSV column header exists");
        const auto rowStart = lf.find('\n', header + 1) + 1;
        const auto rowEnd = lf.find('\n', rowStart);
        const auto lastComma = lf.rfind(',', rowEnd);
        require(lastComma >= rowStart && lastComma < rowEnd, "CSV final cell exists");
        for (const std::string ending : {"\n", "\r\n"}) {
            auto empty = lf;
            empty.erase(lastComma + 1, rowEnd - lastComma - 1);
            writeCsv(lineEndings(empty, ending));
            const auto result = replay(path);
            require(result.hashMatches && result.structureMatches && !result.passed,
                    "trailing empty cell is present but cannot match a numeric cell");
        }
        const auto requireRejected = [&](const std::string& bad) {
            writeCsv(bad);
            bool rejected = false;
            try {
                replay(path);
            } catch (const std::runtime_error&) {
                rejected = true;
            }
            require(rejected, "malformed CSV cells/rows must be rejected");
            require(!fs::exists(directory / "run.csv.replay.tmp"), "failed replay temporary removed");
        };
        for (const std::string cell : {"invalid", "nan", "1 ", "1\r2", "1\r\r"}) {
            auto bad = lf;
            bad.replace(lastComma + 1, rowEnd - lastComma - 1, cell);
            requireRejected(bad);
        }
        auto loneCr = lf;
        loneCr.back() = '\r';
        requireRejected(loneCr);
        auto blankRow = lf;
        blankRow.insert(rowStart, "\n");
        requireRejected(blankRow);
        for (const bool extraColumn : {false, true}) {
            auto bad = lf;
            if (extraColumn)
                bad.insert(rowEnd, ",0");
            else
                bad.erase(lastComma, rowEnd - lastComma);
            requireRejected(bad);
        }
        for (const auto position : {std::size_t{2}, header + 2}) {
            auto changed = lf;
            changed[position] = 'X';
            writeCsv(changed);
            const auto result = replay(path);
            require(result.hashMatches && !result.structureMatches && !result.passed,
                    "changed comments/columns must fail even with a matching hash");
        }
    }
}

void replayDeterminism() {
    replayCsvSemantics();
    for (const auto& options : {Options{{"--duration", "0.5"}},
                                Options{{"--model", "extended"}, {"--duration", "0.5"}, {"--steer", "3"}, {"--crosswind", "8"}}}) {
        const auto directory = scratch("replay");
        const auto path = record(directory, options);
        const auto result = replay(path);
        require(result.hashMatches && result.structureMatches && result.rows > 400, "replay structure");
        require(result.passed && result.maxNormalizedDifference <= replayTolerance, "replay within 1e-6");
        require(!fs::exists(directory / "run.csv.replay.tmp"), "replay temporary removed");
        // Tampered recorded data is detected through the hash, never passed.
        {
            std::ofstream append(directory / "run.csv", std::ios::app);
            append << "0\n";
        }
        const auto tampered = replay(path);
        require(!tampered.hashMatches && !tampered.passed, "tampered CSV must fail replay");
    }
}

void writeFailureExplicit() {
    const auto missing = fs::temp_directory_path() / "vehicle-manifest-missing-dir" / "nested" / "run.csv";
    fs::remove_all(fs::temp_directory_path() / "vehicle-manifest-missing-dir");
    bool csvFailed = false;
    try {
        runToCsv(parseOptions({{"--duration", "0.01"}}), missing);
    } catch (const std::exception&) {
        csvFailed = true;
    }
    require(csvFailed, "CSV write failure must throw");
    bool manifestFailed = false;
    try {
        writeManifest(Manifest{}, manifestPathFor(missing));
    } catch (const std::runtime_error&) {
        manifestFailed = true;
    }
    require(manifestFailed, "manifest write failure must throw");
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: vehicle_manifest_tests <case>\n";
        return 2;
    }
    const std::string name = argv[1];
    try {
        if (name == "cli.manifest_roundtrip")
            manifestRoundtrip();
        else if (name == "cli.replay_determinism")
            replayDeterminism();
        else if (name == "cli.write_failure_explicit")
            writeFailureExplicit();
        else
            throw std::invalid_argument("unknown case " + name);
        std::cout << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << name << " FAILED: " << error.what() << '\n';
        return 1;
    }
}
