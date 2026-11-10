#include "prototype_import.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <type_traits>

namespace {
namespace fs = std::filesystem;
namespace io = vehicle::prototype_io;
namespace json = vehicle::dynamic_io;
using namespace vehicle::prototype;
using J = json::Json;
fs::path artifacts;
void require(bool ok, const std::string& why) {
    if (!ok)
        throw std::runtime_error(why);
}
void write(const fs::path& p, std::string_view bytes) {
    std::ofstream out;
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out.open(p, std::ios::binary | std::ios::trunc);
    out << bytes;
    out.close();
}
std::string read(const fs::path& p) {
    return vehicle::common::readFileBounded(p, io::definitionByteLimit + 1);
}
template <class F>
void rejects(const std::string& label, F fn) {
    try {
        fn();
    } catch (const std::exception& e) {
        std::cout << "REJECT " << label << ": " << e.what() << '\n';
        return;
    }
    throw std::runtime_error("accepted invalid input: " + label);
}
J fixture(bool ev = false) {
    return json::parse(read(fs::path(VEHICLE_PROTOTYPE_DATA) / (ev ? "definition-ev.json" : "definition-ice.json")));
}
std::string reversed(const J& j) {
    if (j.kind == J::Kind::Object) {
        std::string out = "{";
        for (auto i = j.object.rbegin(); i != j.object.rend(); ++i) {
            if (out.size() > 1)
                out += ',';
            out += json::compact(J::string(i->first)) + ":" + reversed(i->second);
        }
        return out + '}';
    }
    if (j.kind == J::Kind::Array) {
        std::string out = "[";
        for (const auto& v : j.array) {
            if (out.size() > 1)
                out += ',';
            out += reversed(v);
        }
        return out + ']';
    }
    return json::compact(j);
}
void roundtrip() {
    static_assert(std::is_same_v<decltype(std::declval<const PrototypeDefinition&>().input()), const DefinitionInput&>);
    static_assert(!std::is_copy_assignable_v<PrototypeDefinition> && !std::is_move_assignable_v<PrototypeDefinition>);
    for (const bool ev : {false, true}) {
        auto base = fixture(ev);
        const auto frozen = io::importDefinition(json::compact(base));
        const auto hash = frozen.configurationSha256();
        const auto file = artifacts / (ev ? "ev.json" : "ice.json");
        io::writeDefinition(frozen, file);
        const auto restored = io::readDefinition(file);
        require(hash == restored.configurationSha256() && frozen.canonicalBytes() == restored.canonicalBytes(), "fresh export/readback identity");
        require(hash == vehicle::common::sha256(frozen.canonicalBytes()), "content-addressed identity");
        require(io::importDefinition(reversed(base)).configurationSha256() == hash, "object key ordering changed identity");
        auto ordered = base;
        for (const auto* field : {"models", "instances", "capabilities", "ports"})
            std::reverse(ordered.object.at(field).array.begin(), ordered.object.at(field).array.end());
        require(io::importDefinition(json::compact(ordered)).configurationSha256() == hash, "unordered records changed identity");
        auto numeric = base;
        numeric.object.at("models").array[0].object.at("parameters").object.at("massKg").object.at("data").object.at("value") = json::parse("1e3");
        numeric.object.at("assembly").object.at("mounts").array[0].object.at("translationM").object.at("value").array[0] = json::parse("-0.0");
        require(io::importDefinition(json::compact(numeric)).configurationSha256() == hash, "equivalent numeric spelling changed identity");
        const auto& missing = restored.input().models[0];
        require(!missing.price.amount.value && !missing.parameters.at(ParameterId::PeakPowerW).data.value, "missing price/power invented");
        require(!restored.input().assembly.wheels[0].rotor, "missing rotor partition invented");
        for (const auto source : {vehicle::component::Source::OfficialSpec, vehicle::component::Source::Measured, vehicle::component::Source::Calibrated, vehicle::component::Source::Estimated, vehicle::component::Source::Assumed}) {
            auto d = frozen.input();
            auto& s = *d.models[0].parameters.at(ParameterId::MassKg).data.source;
            s.source = source;
            if (source == vehicle::component::Source::Calibrated)
                s.calibration = vehicle::component::CalibrationRecord{"fixture only", "fit", vehicle::common::sha256("fit"), {"fit-run"}, "holdout", vehicle::common::sha256("holdout"), {"holdout-run"}};
            const PrototypeDefinition variant(std::move(d));
            const auto imported = io::importDefinition(io::exportDefinition(variant));
            require(imported.configurationSha256() == variant.configurationSha256() && imported.input().models[0].parameters.at(ParameterId::MassKg).data.source->source == source, "provenance/calibration transport lost");
        }
        for (int edit = 0; edit < 18; ++edit) {
            auto d = frozen.input();
            switch (edit) {
            case 0:
                d.models[0].parameters.at(ParameterId::MassKg).data.value = 1001;
                break;
            case 1:
                d.solver.version += "-2";
                break;
            case 2:
                d.solver.maxStepS *= 2;
                break;
            case 3:
                d.solver.tolerances[0].absolute *= 2;
                break;
            case 4:
                d.models[0].parameters.at(ParameterId::MassKg).data.source->uncertainty = "unknown, revised";
                break;
            case 5:
                d.domain.limitations += "; revised";
                break;
            case 6:
                d.ports[0].version += "-2";
                break;
            case 7:
                d.capabilities[0].state = CapabilityState::Unsupported;
                break;
            case 8:
                d.capabilities[0].dependencies.push_back("missing-source/2");
                break;
            case 9:
                d.contracts.commit += "-2";
                break;
            case 10:
                d.assembly.elements[0].localCgM.value->at(1) = .01;
                break;
            case 11:
                d.models[0].parameters.at(ParameterId::MassKg).data.source->source = vehicle::component::Source::Estimated;
                break;
            case 12:
                d.models[0].parameters.at(ParameterId::MassKg).data.source->sourceVersion += "-2";
                break;
            case 13:
                d.capabilities[0].version += "-2";
                break;
            case 14:
                d.models[0].parameters.at(ParameterId::MassKg).data.source->sourceHash = vehicle::common::sha256("revised original source");
                break;
            case 15:
                d.domain.version += "-2";
                break;
            case 16:
                d.solver.maxTrials += 1;
                break;
            case 17:
                d.assembly.wheels[0].spinInertiaKgM2.value = 1.1;
                break;
            }
            const PrototypeDefinition changed(std::move(d));
            require(changed.configurationSha256() != hash, "meaningful mutation retained identity: " + std::to_string(edit));
            require(io::importDefinition(io::exportDefinition(changed)).configurationSha256() == changed.configurationSha256(), "mutation roundtrip changed identity");
            std::cout << "MUTATION " << edit << " sha256=" << changed.configurationSha256() << '\n';
        }
        auto copy = frozen.input();
        const PrototypeDefinition owns(copy);
        copy.solver.maxStepS = 9;
        require(owns.configurationSha256() == hash && owns.input().solver.maxStepS == .001, "mutable input leaked into frozen definition");
        std::cout << "ROUNDTRIP " << file.string() << " definition_sha256=" << hash << " file_sha256=" << vehicle::common::sha256(read(file)) << '\n';
    }
}
void visit(J& j, const std::string& path, const std::function<void(J&, const std::string&)>& fn) {
    if (j.kind == J::Kind::Object) {
        fn(j, path);
        for (auto& [key, v] : j.object)
            visit(v, path + "." + key, fn);
    } else if (j.kind == J::Kind::Array)
        for (std::size_t i = 0; i < j.array.size(); ++i)
            visit(j.array[i], path + "[" + std::to_string(i) + "]", fn);
}
void reject_malformed() {
    auto base = fixture();
    const auto raw = json::compact(base);
    const auto frozen = io::importDefinition(raw);
    const auto sentinel = artifacts / "sentinel.json";
    const std::string sentinelBytes("foreign\0output\r\n", 16);
    write(sentinel, sentinelBytes);
    const auto before = vehicle::common::sha256(read(sentinel));
    const auto rejectBytes = [&](const std::string& label, const std::string& bytes) {
        rejects(label, [&] { (void)io::importDefinition(bytes); });
        require(read(sentinel) == sentinelBytes, "failure changed existing sentinel: " + label);
    };
    for (const auto& s : {raw.substr(0, raw.size() - 1), std::string("{\"x\":1,\"x\":2}"), std::string("NaN"), std::string("1e999"), std::string("01"), std::string("+1"), std::string(".5"), std::string("1."), std::string("1e"), std::string("{} trailing")})
        rejectBytes("malformed", s);
    visit(base, "$", [&](J& object, const std::string& path) {
        const auto document = json::compact(base), subtree = json::compact(object);
        const auto position = document.find(subtree);
        require(position != std::string::npos, "nested object location");
        const auto& first = *object.object.begin();
        auto duplicate = document;
        duplicate.insert(position + 1, json::compact(J::string(first.first)) + ":" + json::compact(first.second) + ",");
        rejects("duplicate " + path, [&] { (void)io::importDefinition(duplicate); });
        object.object.emplace("unknown", J::number(1));
        rejects("unknown " + path, [&] { (void)io::importDefinition(json::compact(base)); });
        object.object.erase("unknown");
        const auto original = object;
        for (const auto& [key, v] : original.object) {
            object.object.erase(key);
            if (path.ends_with(".parameters") && key != "massKg") {
                const auto accepted = io::importDefinition(json::compact(base));
                std::size_t count = 0;
                for (const auto& m : accepted.input().models)
                    count += m.parameters.size();
                require(count == 3, "omitted optional catalog parameter was defaulted");
            } else
                rejects("missing " + path + "." + key, [&] { (void)io::importDefinition(json::compact(base)); });
            object.object.emplace(key, v);
        }
    });
    auto bad = fixture();
    auto& mass = bad.object.at("models").array[0].object.at("parameters").object.at("massKg");
    mass.object.at("unit") = J::string("lb");
    rejectBytes("unit switch", json::compact(bad));
    mass.object.at("unit") = J::string("kg");
    mass.object.at("data").object.at("source").object.at("source") = J::string("derived");
    rejectBytes("unknown provenance", json::compact(bad));
    bad = fixture();
    bad.object.at("models").array[0].object.at("parameters").object.at("massKg").object.at("data").object.at("value") = json::parse("1e999");
    rejectBytes("nested nonfinite", json::compact(bad));
    for (const auto* field : {"schema", "solver", "capabilities", "ports", "assembly"}) {
        bad = fixture();
        bad.object.at(field) = J::number(0);
        rejectBytes(std::string("wrong type ") + field, json::compact(bad));
    }
    bad = fixture();
    bad.object.at("capabilities").array[0].object.at("state") = J::string("approved");
    rejectBytes("unknown capability state", json::compact(bad));
    bad = fixture();
    bad.object.at("ports").array[0].object.at("flowUnit") = J::string("rpm");
    rejectBytes("port unit switch", json::compact(bad));
    auto calibrated = frozen.input();
    auto& source = *calibrated.models[0].parameters.at(ParameterId::MassKg).data.source;
    source.source = vehicle::component::Source::Calibrated;
    source.calibration = vehicle::component::CalibrationRecord{"fixture", "fit", vehicle::common::sha256("fit"), {"fit-run"}, "holdout", vehicle::common::sha256("holdout"), {"holdout-run"}};
    bad = json::parse(io::exportDefinition(PrototypeDefinition(std::move(calibrated))));
    bad.object.at("models").array[0].object.at("parameters").object.at("massKg").object.at("data").object.at("source").object.at("calibration").object.emplace("unknown", J::number(0));
    rejectBytes("nested calibration unknown", json::compact(bad));
    require(io::importDefinition(raw + std::string(io::definitionByteLimit - raw.size(), ' ')).configurationSha256() == frozen.configurationSha256(), "exact byte budget rejected");
    rejectBytes("oversize bytes", std::string(io::definitionByteLimit + 1, ' '));
    const auto over = artifacts / "oversize.json";
    write(over, raw + std::string(io::definitionByteLimit, ' '));
    rejects("oversize file", [&] { (void)io::readDefinition(over); });
    std::istringstream growing(raw + std::string(io::definitionByteLimit, ' '));
    rejects("stream reader byte limit", [&] { (void)io::readDefinition(growing); });
    rejects("existing output", [&] { io::writeDefinition(frozen, sentinel); });
    const auto alias = artifacts / "sentinel-hardlink.json";
    fs::create_hard_link(sentinel, alias);
    rejects("existing hardlink output", [&] { io::writeDefinition(frozen, alias); });
    const auto dir = artifacts / "existing-directory";
    fs::create_directory(dir);
    rejects("existing directory", [&] { io::writeDefinition(frozen, dir); });
    rejects("missing parent", [&] { io::writeDefinition(frozen, artifacts / "absent" / "out.json"); });
    require(read(sentinel) == sentinelBytes && read(alias) == sentinelBytes, "no-clobber publication changed foreign bytes");
    require(vehicle::common::sha256(read(sentinel)) == before, "sentinel hash changed");
    fs::remove(alias);
    fs::remove(over);
    fs::remove(dir);
    for (const auto& entry : fs::directory_iterator(artifacts))
        require(entry.path().filename() == "sentinel.json", "owned staging leaked: " + entry.path().string());
    std::cout << "SENTINEL unchanged_sha256=" << before << " bytes=" << sentinelBytes.size() << "\nCLEANUP staging/oversize/link/directory removed\n";
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc >= 2 && argc <= 3, "selector [artifact-directory] required");
        vehicle::common::ScratchDirectory scratch;
        for (const auto* name : {"ice.json", "ev.json", "sentinel.json", "sentinel-hardlink.json", "oversize.json", "existing-directory"})
            (void)scratch.file(name);
        artifacts = argc == 3 ? fs::path(argv[2]) : scratch.path();
        if (argc == 3)
            require(fs::create_directory(artifacts), "artifact directory must be fresh");
        const std::string selector = argv[1];
        if (selector == "roundtrip")
            roundtrip();
        else if (selector == "reject_malformed")
            reject_malformed();
        else
            throw std::invalid_argument("unknown selector");
        if (argc == 2) {
            for (const auto& e : fs::directory_iterator(artifacts))
                fs::remove(e.path());
        }
        std::cout << "[PASS] " << selector << " (engineering definition only; unvalidated)\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "[FAIL] " << e.what() << '\n';
        return 1;
    }
}
