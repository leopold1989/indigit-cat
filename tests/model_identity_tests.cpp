#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/dynamic_recording.hpp"
#include "vehicle/experiment_report.hpp"
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>

namespace {
namespace fs = std::filesystem;
namespace app = vehicle::app;
namespace io = vehicle::dynamic_io;
using vehicle::common::ScratchDirectory;
const fs::path fixtures = VEHICLE_IDENTITY_FIXTURES;
constexpr const char* names[]{"legacy", "legacy-grade", "extended", "extended-grade", "mapped", "dynamic", "dynamic-d2"};

void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}
std::string read(const fs::path& p) {
    return vehicle::common::readFileBounded(p, vehicle::common::tableByteLimit);
}
void write(const fs::path& p, const std::string& bytes) {
    require(!fs::exists(p), "test output must be new");
    std::ofstream out(p, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out << bytes;
    out.close();
}
template <class F>
void rejects(F action, const std::string& code, const std::string& field = {}) {
    try {
        action();
    } catch (const std::exception& e) {
        const std::string message = e.what();
        require(message.find(code) != std::string::npos && message.find(field) != std::string::npos,
                "wrong diagnostic: " + message);
        return;
    }
    throw std::runtime_error("expected " + code + " " + field);
}
void verifyFixtures() {
    const auto receipt = io::parse(read(fixtures / "receipt.json"));
    require(receipt.at("source").str() == "c93973194874c75383de6e8cbe70c06ddc73b646" &&
                receipt.at("binarySha256").str() == "87cc96e1fc8ac60b0e1665a95a27ffa073d97b09bb0157377c01736fb2a24363",
            "genuine pre-edit binary/source receipt");
    for (const auto& [name, metadata] : receipt.at("files").object) {
        require(app::sha256File(fixtures / name) == metadata.at("sha256").str() &&
                    fs::file_size(fixtures / name) == metadata.at("bytes").uint64(),
                "immutable baseline bytes changed: " + name);
    }
}
io::Json relocated(const std::string& name, ScratchDirectory& scratch) {
    auto m = io::parse(read(fixtures / (name + ".csv.manifest.json")));
    const auto csvName = name + ".csv";
    write(scratch.file(csvName), read(fixtures / csvName));
    // Only a disposable manifest copy is relocated. Original bytes and all
    // model/solver/hash identities remain frozen in the fixture directory.
    if (name == "mapped") {
        const auto p = scratch.file("input.aeromap");
        write(p, read(fixtures / "assumed-planar.aeromap"));
        const auto value = vehicle::common::pathUtf8(p);
        m.object["aeromap_path"] = io::Json::string(value);
        for (auto& pair : m.object["options"].array)
            if (pair.array[0].str() == "--aeromap")
                pair.array[1] = io::Json::string(value);
    }
    if (name.starts_with("dynamic")) {
        const auto p = scratch.file("input.json");
        write(p, read(fixtures / (name == "dynamic" ? "dynamic-d1.json" : "dynamic-d2.json")));
        const auto value = vehicle::common::pathUtf8(p);
        m.object["dynamic_config_path"] = io::Json::string(value);
        for (auto& pair : m.object["options"].array)
            if (pair.array[0].str() == "--dynamic-config")
                pair.array[1] = io::Json::string(value);
    }
    return m;
}
fs::path seal(const std::string& name, ScratchDirectory& scratch, const io::Json& m) {
    const auto p = scratch.file(name + ".manifest.json");
    write(p, io::compact(m));
    return p;
}
io::Json fresh(const std::string& name, ScratchDirectory& scratch) {
    const auto old = relocated(name, scratch);
    const auto csv = scratch.file("current.csv");
    if (name.starts_with("dynamic")) {
        auto prepared = app::prepareDynamic(vehicle::common::utf8Path(old.at("dynamic_config_path").str()));
        app::runDynamicToCsv(prepared, csv);
    } else {
        app::Options options;
        for (const auto& pair : old.at("options").array)
            options.emplace_back(pair.array[0].str(), pair.array[1].str());
        const auto request = app::parseOptions(options);
        app::runToCsv(request, csv);
        auto manifest = app::describe(request, "cli");
        manifest.options = options;
        manifest.replayable = true;
        app::attachCsv(manifest, csv);
        app::writeManifest(manifest, app::manifestPathFor(csv));
    }
    return io::parse(read(app::manifestPathFor(csv)));
}
void rejectConsumers(const fs::path& p, ScratchDirectory& scratch, bool dynamic,
                     const std::string& code, const std::string& field) {
    rejects([&] { (void)app::replay(p); }, code, field);
    const auto html = scratch.file("report.html");
    if (!dynamic)
        rejects([&] { app::writeExperimentReport({p, {}, html}); }, code, field);
    require(!fs::exists(html), "rejected identity cannot publish a report");
}
void unsupported() {
    verifyFixtures();
    for (const std::string name : names) {
        ScratchDirectory scratch;
        auto m = relocated(name, scratch);
        // Task 3 changes E/G/A/D. These are genuine pre-change bytes with
        // their original identities. Only unchanged legacy needs a mutation.
        if (name.starts_with("legacy"))
            m.object["model_version"] = io::Json::string("unsupported-old-version");
        const auto old = m.at("model_version").str();
        const auto p = seal(name, scratch, m);
        rejectConsumers(p, scratch, name.starts_with("dynamic"), "UnsupportedModelVersion", old);
    }
    rejects([] { (void)app::parseOptions({{"--model", "component"}}); }, "UnsupportedModelVersion", "component");
    verifyFixtures();
}
void mixed() {
    verifyFixtures();
    for (const std::string name : names) {
        const bool dynamic = name.starts_with("dynamic");
        {
            ScratchDirectory scratch;
            const auto p = seal(name, scratch, fresh(name, scratch));
            const auto result = app::replay(p);
            require(result.passed && result.maxNormalizedDifference == 0, "fresh current export replays: " + name);
            if (dynamic) {
                const auto html = scratch.file("unsupported-dynamic.html");
                rejects([&] { app::writeExperimentReport({p, {}, html}); }, "dynamic manifest3", "not supported");
                require(!fs::exists(html), "unsupported dynamic report cannot publish");
            }
        }
        for (const std::string field : {"csv_schema", "manifest_schema", "integrator", "backend", "backend_version", "integration_identity"}) {
            if (!dynamic && (field == "backend" || field == "backend_version" || field == "integration_identity"))
                continue;
            ScratchDirectory scratch;
            auto m = fresh(name, scratch);
            m.object[field] = io::Json::string("foreign-contract");
            const auto p = seal(name, scratch, m);
            // Schema 3 routing is selected by its container. Exercise a mixed
            // schema 3 directly so its strict reader diagnoses that field.
            if (dynamic && field == "manifest_schema")
                rejects([&] { (void)app::replayDynamic(p); }, "MixedIdentityContract", field);
            else
                rejectConsumers(p, scratch, dynamic, "MixedIdentityContract", field);
        }
        for (const std::string field : {"step_s", "solver_threads", "seed"}) {
            ScratchDirectory scratch;
            auto m = fresh(name, scratch);
            m.object[field] = field == "step_s"           ? io::Json::number(.002)
                              : field == "solver_threads" ? io::Json::integer(2)
                                                          : io::Json::string("foreign-seed");
            const auto p = seal(name, scratch, m);
            rejects([&] { (void)app::replay(p); }, dynamic && field == "solver_threads" ? "solver_threads" : "MixedIdentityContract", field);
        }
        if (dynamic || name == "mapped") {
            ScratchDirectory scratch;
            auto m = fresh(name, scratch);
            const auto field = dynamic ? "dynamic_config_raw_sha256" : "aeromap_sha256";
            m.object[field] = io::Json::string(std::string(64, '0'));
            const auto p = seal(name, scratch, m);
            rejects([&] { (void)app::replay(p); }, "SourceIdentityMismatch");
        }
    }
    verifyFixtures();
}
void unchangedLegacy() {
    verifyFixtures();
    for (const std::string name : {"legacy", "legacy-grade"}) {
        ScratchDirectory scratch;
        auto m = relocated(name, scratch);
        const auto p = seal(name, scratch, m);
        require(app::replay(p).passed, "genuine legacy remains supported");
        const auto html = scratch.file("legacy.html");
        app::writeExperimentReport({p, {}, html});
        require(fs::exists(html), "unchanged legacy report accepted");
        for (const auto* field : {"events", "integrator", "seed", "solver_threads"})
            m.object.erase(field);
        const auto optional = seal("optional", scratch, m);
        require(app::replay(optional).passed, "old optional field absence stays compatible");
        m.object["model_version"] = io::Json::string("unsupported-old-version");
        const auto bad = seal("optional-bad", scratch, m);
        rejects([&] { (void)app::replay(bad); }, "UnsupportedModelVersion");
    }
    verifyFixtures();
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 2, "one selector required");
        const std::string name = argv[1];
        if (name == "unsupported_version")
            unsupported();
        else if (name == "mixed_contract")
            mixed();
        else if (name == "unchanged_legacy")
            unchangedLegacy();
        else
            throw std::runtime_error("unknown selector");
        std::cout << name << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
