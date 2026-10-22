#include "vehicle/manifest.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <stdexcept>

namespace {
namespace fs = std::filesystem;
using namespace vehicle::app;
void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}
std::string read(const fs::path& p) {
    std::ifstream in(p, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), {}};
}
void write(const fs::path& p, const std::string& bytes) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(p, std::ios::binary);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    out.close();
}
template <class F>
void rejects(F action) {
    bool rejected = false;
    try {
        action();
    } catch (const std::exception&) {
        rejected = true;
    }
    require(rejected, "malformed/oversize input must be rejected");
}
void replaceField(std::string& json, const std::string& field, const std::string& value) {
    const auto key = json.find('"' + field + '"');
    require(key != std::string::npos, "missing test field");
    const auto begin = json.find(':', key) + 1;
    const auto end = json.find_first_of(",}", begin);
    json.replace(begin, end - begin, value);
}
void test(const std::string& name, const fs::path& dir) {
    const auto csv = dir / "run.csv";
    const auto manifestPath = manifestPathFor(csv);
    const auto request = parseOptions({{"--duration", "0.003"}});
    runToCsv(request, csv);
    auto m = describe(request, "cli");
    m.replayable = true;
    attachCsv(m, csv);
    writeManifest(m, manifestPath);
    if (name == "integers") {
        for (const auto value : {std::uint64_t{9007199254740993ULL}, std::numeric_limits<std::uint64_t>::max()}) {
            m.csvBytes = value;
            writeManifest(m, manifestPath);
            require(readManifest(manifestPath).csvBytes == value, "uint64 must roundtrip exactly, not through double");
        }
    } else if (name == "integer_rejection") {
        const auto original = read(manifestPath);
        for (const auto field : {"csv_bytes", "solver_threads"}) {
            for (const auto value : {"1.5", "-1", "1e300", "18446744073709551616", "1e0"}) {
                auto bytes = original;
                replaceField(bytes, field, value);
                write(manifestPath, bytes);
                rejects([&] { (void)readManifest(manifestPath); });
            }
        }
    } else if (name == "scratch_ownership") {
        auto sentinel = csv;
        sentinel += ".replay.tmp";
        write(sentinel, "preexisting user data\n");
        require(replay(manifestPath).passed, "valid replay must succeed");
        require(read(sentinel) == "preexisting user data\n", "replay must not overwrite/delete unrelated temporary-looking files");
    } else if (name == "input_limits") {
        write(manifestPath, read(manifestPath) + std::string(1024 * 1024 + 1, ' '));
        rejects([&] { (void)readManifest(manifestPath); });
        rejects([&] { (void)replay(manifestPath); });
    } else if (name == "replay_preflight") {
        // A self-consistent hash does not authorize more solver work than the
        // supplied record. Keep the fixture small even before this fix exists.
        for (auto& [key, value] : m.options)
            if (key == "--duration")
                value = "0.03";
        writeManifest(m, manifestPath);
        rejects([&] { (void)replay(manifestPath); });
    } else if (name == "csv_nul") {
        auto bytes = read(csv);
        std::size_t pos = 0;
        while (bytes[pos] == '#')
            pos = bytes.find('\n', pos) + 1;
        pos = bytes.find('\n', pos) + 1;
        const auto comma = bytes.find(',', pos);
        bytes.insert(comma, std::string("\0unparsed", 9));
        write(csv, bytes);
        attachCsv(m, csv);
        writeManifest(m, manifestPath);
        rejects([&] { (void)replay(manifestPath); });
    } else {
        throw std::invalid_argument("unknown case");
    }
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    // CTest supplies a unique working directory for this suite's fixtures.
    const auto dir = fs::current_path() / (std::string("hardening-") + argv[1]);
    try {
        fs::create_directories(dir);
        test(argv[1], dir);
        std::cout << argv[1] << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << argv[1] << ": " << e.what() << '\n';
        return 1;
    }
}
