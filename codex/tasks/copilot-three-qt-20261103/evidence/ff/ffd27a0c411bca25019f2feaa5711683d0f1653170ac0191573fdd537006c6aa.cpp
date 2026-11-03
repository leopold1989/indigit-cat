#include "dynamic_config.hpp"
#include "vehicle/dynamic_recording.hpp"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <iterator>
#include <limits>
#include <sstream>

namespace {
namespace fs = std::filesystem;
namespace io = vehicle::dynamic_io;
namespace app = vehicle::app;
using J = io::Json;
void require(bool b, const std::string& s) {
    if (!b)
        throw std::runtime_error(s);
}
template <class F>
void rejects(F f) {
    try {
        f();
    } catch (const std::exception&) {
        return;
    }
    throw std::runtime_error("expected explicit failure");
}
std::string read(const fs::path& p) {
    std::ifstream f(p, std::ios::binary);
    require(bool(f), "test input");
    return {(std::istreambuf_iterator<char>(f)), {}};
}
void write(const fs::path& p, const std::string& s) {
    std::ofstream f(p, std::ios::binary | std::ios::trunc);
    f.exceptions(std::ios::failbit | std::ios::badbit);
    f << s;
    f.close();
}
fs::path scratch(const std::string& name) {
    auto p = fs::temp_directory_path() / ("vehicle-dynamic-test-" + name);
    // This named directory is owned exclusively by this selector.
    fs::remove_all(p);
    fs::create_directory(p);
    return p;
}
J fixture(bool back = false) {
    return io::parse(read(fs::path(VEHICLE_DYNAMIC_DATA) / (back ? "dynamic-d2.json" : "dynamic-d1.json")));
}
J& at(J& j, const std::vector<std::string>& p) {
    auto* v = &j;
    for (const auto& k : p)
        v = &v->object.at(k);
    return *v;
}
void objectPaths(const J& j, std::vector<std::string> p, std::vector<std::vector<std::string>>& out) {
    if (j.kind != J::Kind::Object)
        return;
    out.push_back(p);
    for (const auto& [k, v] : j.object) {
        auto child = p;
        child.push_back(k);
        objectPaths(v, child, out);
    }
}
void required_fields() {
    for (bool back : {false, true}) {
        auto base = fixture(back);
        std::vector<std::vector<std::string>> paths;
        objectPaths(base, {}, paths);
        for (const auto& p : paths)
            for (const auto& [key, value] : at(base, p).object) {
                (void)value;
                // BSFC in overrun is the one optional complete object in these fixtures.
                if (back && p == std::vector<std::string>{"fuelModel"} && key == "bsfc")
                    continue;
                auto bad = base;
                at(bad, p).object.erase(key);
                rejects([&] { (void)io::decodeConfig(bad); });
            }
        const auto c = io::decodeConfig(base);
        require(c.initial.frontOmegaRadS == 24 && c.initial.rearOmegaRadS == 29, "no v/R default");
        require(c.chassis.base.durationS == .15 && c.inventory.fuelKg == .017, "original DES fixture bounds");
    }
    const auto dir = scratch("missing");
    auto input = dir / "missing.json";
    auto bad = fixture();
    bad.object.erase("inventory");
    write(input, io::compact(bad));
    rejects([&] { (void)app::prepareDynamic(input); });
    require(!fs::exists(dir / "missing.csv"), "no successful sample after config failure");
}
void strict_json() {
    for (double value : {0.0, -0.0}) {
        const auto token = io::exact(value);
        require(token == (std::signbit(value) ? "-0.0" : "0"), "zero wire literal preserves decoder sign");
        const auto decoded = io::parse(token).real();
        require(decoded == 0 && std::signbit(decoded) == std::signbit(value), "exact zero sign roundtrip");
        const auto number = J::number(value);
        require(number.real() == 0 && std::signbit(number.real()) == std::signbit(value), "Json.number zero sign");
        const auto compacted = io::parse(io::compact(number)).real();
        require(compacted == 0 && std::signbit(compacted) == std::signbit(value), "compact zero sign roundtrip");
    }
    for (const std::string token : {"-0", "-0.0", "-0e0"}) {
        const auto number = io::parse(token);
        require(number.real() == 0 && std::signbit(number.real()), "raw negative zero parse sign");
        require(io::compact(number) == token, "raw number lexeme retained");
    }
    for (double value : {1.0, -1.0, 0.1, -0.1, std::numeric_limits<double>::min(),
                         std::numeric_limits<double>::denorm_min(), -std::numeric_limits<double>::denorm_min(),
                         std::numeric_limits<double>::max(),
                         std::numeric_limits<double>::lowest(), std::nextafter(1.0, 2.0)}) {
        require(io::parse(io::exact(value)).real() == value, "finite exact roundtrip");
        require(io::parse(io::compact(J::number(value))).real() == value, "finite Json.number roundtrip");
    }
    for (double value : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(),
                         -std::numeric_limits<double>::infinity()}) {
        rejects([&] { (void)io::exact(value); });
        rejects([&] { (void)J::number(value); });
    }
    J wire;
    wire.object["exactNegative"] = io::parse(io::exact(-0.0));
    wire.object["numberNegative"] = J::number(-0.0);
    wire.object["positive"] = J::number(0.0);
    const auto wireText = io::compact(wire);
    const auto decodedWire = io::parse(wireText);
    for (const auto key : {"exactNegative", "numberNegative"})
        require(decodedWire.at(key).real() == 0 && std::signbit(decodedWire.at(key).real()), "object zero sign");
    require(decodedWire.at("positive").real() == 0 && !std::signbit(decodedWire.at("positive").real()), "object positive zero");
    std::cout << "SIGNED_ZERO_JSON " << wireText << '\n';
    const auto base = fixture();
    for (double grade : {0., .1}) {
        auto badGrade = base;
        badGrade.object["chassis"].object["base"].object["roadGrade"] = J::number(grade);
        rejects([&] { (void)io::decodeConfig(badGrade); });
    }
    std::vector<std::vector<std::string>> paths;
    objectPaths(base, {}, paths);
    for (const auto& p : paths) {
        auto bad = base;
        at(bad, p).object["unknown"] = J::number(0);
        rejects([&] { (void)io::decodeConfig(bad); });
        auto text = io::compact(base), subtree = io::compact(at(bad = base, p));
        const auto& first = at(bad, p).object.begin();
        const auto duplicate = io::compact(J::string(first->first)) + ":" + io::compact(first->second) + ",";
        auto position = text.find(subtree);
        require(position != std::string::npos, "subtree");
        text.insert(position + 1, duplicate);
        rejects([&] { (void)io::parse(text); });
    }
    for (std::string s : {"NaN", "Inf", "0x1", "+1", ".5", "01", "1.", "1e", "--1", "[1,]", "{\"a\":1,}", "{}x",
                          "\"\\q\"", "\"\\uD800\"", "\"\\uDC00\"", "\"\\uD800\\u0041\"", "/* comment */ {}", "\"a\nb\""})
        rejects([&] { (void)io::parse(s); });
    for (const std::string bytes : {std::string("\xef\xbb\xbf{}"), std::string("\"\xc0\x80\""),
                                    std::string("\"\xed\xa0\x80\""), std::string("\"\xf4\x90\x80\x80\""), std::string("\"\xe2\x82\"")})
        rejects([&] { (void)io::parse(bytes); });
    for (const std::string s : {"1e309", "1e-999", "-1e-999"})
        rejects([&] { (void)io::parse(s).real(); });
    require(io::parse("\"\\uD83D\\uDE80\"").str() == "\xf0\x9f\x9a\x80", "valid surrogate pair");
    for (const auto& s : {"true", "null", "\"3\""})
        rejects([&] { (void)io::parse(s).real(); });
    auto bad = base;
    bad.object["initial"].object["speedMps"] = J::string("8");
    rejects([&] { (void)io::decodeConfig(bad); });
}
void provenance_units() {
    auto base = fixture();
    std::vector<std::vector<std::string>> paths;
    objectPaths(base, {}, paths);
    for (const auto& p : paths) {
        if (!at(base, p).object.contains("provenance"))
            continue;
        for (const char* key : {"originalUnits", "siUnits", "applicableIdentity"}) {
            auto bad = base;
            at(bad, p).object[key] = J::string("wrong");
            rejects([&] { (void)io::decodeConfig(bad); });
        }
        for (const auto& [key, v] : at(base, p).object) {
            (void)v;
            auto bad = base;
            at(bad, p).object[key] = J::string(" \t");
            rejects([&] { (void)io::decodeConfig(bad); });
        }
        for (const char* provenance : {"official_spec", "measured", "calibrated", "fabricated"}) {
            auto bad = base;
            at(bad, p).object["provenance"] = J::string(provenance);
            rejects([&] { (void)io::decodeConfig(bad); });
        }
        auto accepted = base;
        at(accepted, p).object["provenance"] = J::string("estimated");
        (void)io::decodeConfig(accepted);
    }
    for (const std::vector<std::string> p : {std::vector<std::string>{}, {"transmission"}, {"fuelModel"}}) {
        auto bad = base;
        at(bad, p).object["sourcePolicy"] = J::string("Scientific");
        rejects([&] { (void)io::decodeConfig(bad); });
        bad = base;
        at(bad, p).object["applicableIdentity"] = J::string("US 2024 BMW 330i");
        rejects([&] { (void)io::decodeConfig(bad); });
    }
    auto params = fs::path(VEHICLE_BASELINE_FILE);
    const auto original = read(params);
    rejects([&] { (void)app::prepareDynamic(params); });
    require(read(params) == original, "baseline must not change");
}
void canonical_optional() {
    auto dir = scratch("canonical");
    const auto input = dir / "config.json";
    auto original = read(fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json");
    write(input, original);
    auto lf = app::prepareDynamic(input);
    std::string crlf;
    for (char c : original)
        crlf += c == '\n' ? "\r\n" : std::string(1, c);
    write(input, crlf);
    auto cr = app::prepareDynamic(input);
    require(lf.identity().canonical == cr.identity().canonical && lf.identity().rawSha256 != cr.identity().rawSha256, "same semantics, different raw bytes");
    require(lf.identity().rawSha256 == app::sha256(original) && lf.identity().rawBytes == original.size(), "same buffer raw identity");
    auto node = fixture();
    node.object["initial"].object["headingRad"] = io::parse("-0");
    auto neg = io::compact(io::encodeConfig(io::decodeConfig(node)));
    node.object["initial"].object["headingRad"] = J::number(0);
    require(neg == io::compact(io::encodeConfig(io::decodeConfig(node))), "-0 normalization");
    const auto positiveRaw = io::compact(node) + "\n";
    write(input, positiveRaw);
    const auto positive = app::prepareDynamic(input);
    node.object["initial"].object["headingRad"] = io::parse("-0");
    const auto negativeRaw = io::compact(node) + "\n";
    write(input, negativeRaw);
    const auto negative = app::prepareDynamic(input);
    require(std::signbit(negative.configuration().initial.headingRad) &&
                !std::signbit(positive.configuration().initial.headingRad), "decoded zero signs remain untouched");
    require(negative.identity().canonical == positive.identity().canonical &&
                negative.identity().canonicalSha256 == positive.identity().canonicalSha256, "zero canonical bytes and hash equal");
    require(negative.identity().rawSha256 == app::sha256(negativeRaw) &&
                positive.identity().rawSha256 == app::sha256(positiveRaw) &&
                negative.identity().rawSha256 != positive.identity().rawSha256, "zero raw hashes retain original bytes");
    require(negative.identity().rawBytes == negativeRaw.size() && positive.identity().rawBytes == positiveRaw.size(),
            "zero raw byte counts retain original input");
    for (const std::string field : {"accessoryPowerW", "enginePowerW", "controlAxis"}) {
        auto zeroNode = fixture(true);
        auto& values = field == "controlAxis" ? zeroNode.object["mechanicalMap"].object[field]
                                              : zeroNode.object["fuelModel"].object["dfco"].object[field];
        const std::size_t index = field == "enginePowerW" ? 1 : 0;
        const auto nonzero = values.array[1 - index].real();
        values.array[index] = io::parse("0");
        const auto positiveArrayRaw = io::compact(zeroNode) + "\n";
        write(input, positiveArrayRaw);
        const auto positiveArray = app::prepareDynamic(input);
        values.array[index] = io::parse("-0.0");
        const auto negativeArrayRaw = io::compact(zeroNode) + "\n";
        write(input, negativeArrayRaw);
        const auto negativeArray = app::prepareDynamic(input);
        const auto& decoded = negativeArray.configuration();
        const double decodedZero = field == "controlAxis" ? decoded.mechanicalMap.controlAxis[0]
                                   : field == "enginePowerW" ? decoded.fuelModel.dfco->enginePowerW.hi
                                                            : decoded.fuelModel.dfco->accessoryPowerW.lo;
        require(decodedZero == 0 && std::signbit(decodedZero), field + " decoded negative zero retained");
        require(negativeArray.identity().canonical == positiveArray.identity().canonical &&
                    negativeArray.identity().canonicalSha256 == positiveArray.identity().canonicalSha256,
                field + " zero canonical bytes and hash equal");
        require(negativeArray.identity().rawSha256 == app::sha256(negativeArrayRaw) &&
                    positiveArray.identity().rawSha256 == app::sha256(positiveArrayRaw) &&
                    negativeArray.identity().rawSha256 != positiveArray.identity().rawSha256,
                field + " zero raw hashes distinct");
        require(negativeArray.identity().rawBytes == negativeArrayRaw.size() &&
                    positiveArray.identity().rawBytes == positiveArrayRaw.size(), field + " raw byte counts retained");
        const auto canonicalNode = io::parse(negativeArray.identity().canonical);
        const auto& canonicalValues = field == "controlAxis" ? canonicalNode.at("mechanicalMap").at(field)
                                                            : canonicalNode.at("fuelModel").at("dfco").at(field);
        require(canonicalValues.array[index].real() == 0 && !std::signbit(canonicalValues.array[index].real()),
                field + " canonical zero is positive");
        require(canonicalValues.array[1 - index].real() == nonzero, field + " nonzero endpoint unchanged");
    }
    node.object["initial"].object["headingRad"] = J::number(0);
    require(!io::parse(lf.identity().canonical).at("fuelModel").object.contains("idle"), "optional absent, not null/default");
    auto back = fixture(true);
    node.object["fuelModel"].object["dfco"] = back.at("fuelModel").at("dfco");
    node.object["dfcoControl"] = back.at("dfcoControl");
    auto idle = J{};
    idle.object["idleSpeedRadS"] = J::number(61);
    idle.object["accessoryAxisW"] = J::list({J::number(0), J::number(500)});
    idle.object["fuelRateKgS"] = J::list({J::number(.0002), J::number(.0003)});
    idle.object["temperatureK"] = J::list({J::number(330), J::number(365)});
    idle.object["source"] = node.at("fuelModel").at("bsfc").at("source");
    idle.object["source"].object["siUnits"] = J::string("rad/s;W;K;kg/s");
    idle.object["source"].object["originalUnits"] = J::string("rad/s;W;K;kg/s");
    node.object["fuelModel"].object["idle"] = idle;
    node.object["configurationId"] = J::string("unicode-\xe9\x85\x8d\xe7\xbd\xae-\xc3\xa9-e\xcc\x81");
    const auto c = io::decodeConfig(node);
    const auto canonical = io::compact(io::encodeConfig(c));
    require(io::compact(io::encodeConfig(io::decodeConfig(io::parse(canonical)))) == canonical, "complete roundtrip with all optionals, no NFC");
    require(canonical.find("idle") != std::string::npos && canonical.find("dfcoControl") != std::string::npos, "all optionals frozen");
    for (auto key : {"bsfc", "idle", "dfco"}) {
        auto bad = node;
        bad.object["fuelModel"].object[key].object["source"].object["originalUnits"] = J::string("rpm");
        rejects([&] { (void)io::decodeConfig(bad); });
    }
    auto bad = node;
    bad.object["fuelModel"].object["idle"].object["fuelRateKgS"] = J::list({J::number(0), J::number(0)});
    rejects([&] { (void)io::decodeConfig(bad); });
}
void uint64_exact() {
    for (const std::string s : {"9007199254740992", "9007199254740993", "18446744073709551615"}) {
        auto j = io::parse(s);
        require(io::compact(J::integer(j.uint64())) == s, "uint64 lexical precision");
    }
    require(io::parse("9007199254740992").uint64() + 1 == io::parse("9007199254740993").uint64(), "2^53+1 distinct");
    for (const std::string s : {"-0", "-0.0", "-1", "1.0", "1e0", "18446744073709551616", "\"1\"", "true"})
        rejects([&] { (void)io::parse(s).uint64(); });
}
void domain_maps() {
    const auto base = fixture();
    const std::vector<std::function<void(J&)>> mutations{
        [](J& j) { j.object["mechanicalMap"].object["speedAxisRadS"] = J::list({J::number(140)}); },
        [](J& j) { j.object["mechanicalMap"].object["speedAxisRadS"] = J::list({J::number(140), J::number(140)}); },
        [](J& j) { j.object["mechanicalMap"].object["controlAxis"] = J::list({J::number(-.1), J::number(.8)}); },
        [](J& j) { j.object["mechanicalMap"].object["controlAxis"] = J::list({J::number(0), J::number(1.1)}); },
        [](J& j) { j.object["mechanicalMap"].object["torqueNm"].array.pop_back(); },
        [](J& j) { j.object["mechanicalMap"].object["temperatureK"] = J::list({J::number(330)}); },
        [](J& j) { j.object["mechanicalMap"].object["station"] = J::string("wheel"); },
        [](J& j) { j.object["fuelModel"].object["bsfc"].object["bsfcKgJ"].array[0] = J::number(0); },
        [](J& j) { j.object["fuelModel"].object["bsfc"].object["bsfcKgJ"].array.pop_back(); },
        [](J& j) { j.object["fuelModel"].object["bsfc"].object["speedAxisRadS"] = J::list({J::number(210), J::number(140)}); },
        [](J& j) { j.object["transmission"].object["wheelSpeed"].object["capability"] = J::string("DisplayOnly"); },
        [](J& j) { j.object["transmission"].object["driveEfficiency"].object["value"] = J::number(1.1); },
        [](J& j) { j.object["inventory"].object["timeS"] = J::number(1); },
        [](J& j) { j.object["initial"].object["rearOmegaRadS"] = J::number(19); },
        [](J& j) { j.object["numerics"].object["scales"].array.pop_back(); },
        [](J& j) { j.object["numerics"].object["scales"].array[1] = J::number(0); },
        [](J& j) { j.object["numerics"].object["maxInternalStepS"] = J::number(0); },
        [](J& j) { j.object["chassis"].object["lateralAssumed"].object["massKg"] = J::number(1421); },
        [](J& j) { j.object["chassis"].object["cgHeightM"] = J::number(100); },
        [](J& j) { j.object["chassis"].object["ambientTemperatureK"] = J::number(400); },
        [](J& j) { j.object["mode"] = J::string("DecoupledIdle"); },
        [](J& j) { j.object["mechanicalMap"].object["source"].object["sourceReference"] = J::string("data/baseline/bmw-330i-sedan-rwd-2024-us.params"); }};
    for (const auto& mutate : mutations) {
        auto bad = base;
        mutate(bad);
        rejects([&] { (void)io::decodeConfig(bad); });
    }
    auto single = base;
    auto& bsfc = single.object["fuelModel"].object["bsfc"];
    bsfc.object["speedAxisRadS"] = J::list({J::number(174)});
    bsfc.object["torqueAxisNm"] = J::list({J::number(68)});
    bsfc.object["bsfcKgJ"] = J::list({J::number(1.3e-7)});
    (void)io::decodeConfig(single); // preserve the existing S0 single-node rule
    auto back = fixture(true);
    back.object["dfcoControl"].object["throttleClosed"] = J::flag(false);
    const auto dir = scratch("unavailable");
    write(dir / "config.json", io::compact(back));
    rejects([&] { (void)app::prepareDynamic(dir / "config.json"); });
    require(!fs::exists(dir / "config.csv.manifest.json"), "unavailable not encoded as successful zero");
}
struct Record {
    fs::path input, csv, manifest;
};
Record record(const std::string& name, bool back = false, std::function<void(J&)> mutate = {}) {
    auto dir = scratch(name);
    Record r{dir / "config.json", dir / "run.csv", dir / "run.csv.manifest.json"};
    auto node = fixture(back);
    if (mutate)
        mutate(node);
    write(r.input, io::compact(node) + "\n");
    auto p = app::prepareDynamic(r.input);
    const auto summary = app::runDynamicToCsv(p, r.csv);
    require(summary.acceptedSteps == 150 && summary.simulatedTimeS == .15, "streamed every public commit");
    rejects([&] { (void)app::runDynamicToCsv(p, dir / "second.csv"); });
    return r;
}
// Independent raw CSV parser: never calls the production writer/CSV parser,
// dynamic map, resolver or snapshot formatter to construct an A8 reference.
std::vector<std::string> split(const std::string& line) {
    std::vector<std::string> out;
    std::string cell;
    bool quote = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        char c = line[i];
        if (c == '"') {
            if (quote && i + 1 < line.size() && line[i + 1] == '"') {
                cell += '"';
                ++i;
            } else
                quote = !quote;
        } else if (c == ',' && !quote) {
            out.push_back(cell);
            cell.clear();
        } else
            cell += c;
    }
    require(!quote, "test CSV quoting");
    out.push_back(cell);
    return out;
}
struct RawCsv {
    std::vector<std::string> preamble, header;
    std::vector<std::vector<std::string>> rows;
    std::size_t index(const std::string& n) const {
        auto it = std::find(header.begin(), header.end(), n);
        require(it != header.end(), "column missing: " + n);
        return it - header.begin();
    }
    const std::string& get(std::size_t r, const std::string& n) const { return rows.at(r).at(index(n)); }
    double number(std::size_t r, const std::string& n) const {
        auto s = get(r, n);
        std::size_t used;
        auto v = std::stod(s, &used);
        require(used == s.size() && std::isfinite(v), "independent numeric parse");
        return v;
    }
};
RawCsv rawCsv(const fs::path& p) {
    std::istringstream in(read(p));
    RawCsv c;
    std::string line;
    for (int i = 0; i < 2; ++i) {
        require(bool(std::getline(in, line)), "preamble");
        c.preamble.push_back(line);
    }
    require(bool(std::getline(in, line)), "header");
    c.header = split(line);
    while (std::getline(in, line)) {
        c.rows.push_back(split(line));
        require(c.rows.back().size() == c.header.size(), "row width");
    }
    return c;
}
void near(double got, double expected, const std::string& what) {
    // Pre-registered SI physical scale = 1; power W, torque N*m, omega rad/s.
    require(std::abs(got - expected) / std::max(1.0, std::abs(expected)) <= 1e-10, what);
}
void schema_ports() {
    for (bool back : {false, true}) {
        const auto r = record(back ? "ports-d2" : "ports-d1", back);
        const auto c = rawCsv(r.csv);
        require(c.rows.size() == 151 && c.header.size() == 125, "fixed schema/row count");
        require(c.preamble[0].starts_with("# descriptor=") && c.preamble[1].starts_with("# configuration="), "two fixed preamble lines");
        const auto description = io::parse(c.preamble[0].substr(13));
        const auto& derived = description.at("derived_port_source");
        require(derived.object.size() == 10 && derived.at("provenance").str() == "estimated", "real complete derived source");
        require(derived.at("sourceReference").str().starts_with("parameter-dependent numerical derivation; "), "real derivation reference");
        require(derived.at("originalUnits").str() == "rad/s;1;N*m;K" && derived.at("siUnits").str() == "s;rad/s;N*m;K", "original source retained, derived units precise");
        require(c.get(0, "coverage") == "not_started" && c.get(0, "run_status") == "ready" &&
                    c.get(0, "minimum_internal_step_s").empty() && c.get(0, "internal_interval_defined") == "0",
                "t0 not integrated");
        for (const char* n : {"consumed_fuel_kg", "accessory_J", "transmission_loss_J", "shaft_work_J", "engine_work_J", "rear_net_work_J",
                              "source_work_J", "aero_work_J", "slip_J", "friction_brake_J", "rolling_J", "engine_brake_J", "mechanical_residual_J", "tire_heat_J", "tire_cooling_J", "tire_thermal_residual_J"})
            near(c.number(0, n), 0, std::string("initial cumulative zero: ") + n);
        near(c.number(0, "remaining_fuel_kg"), .017, "explicit initial fuel");
        near(c.number(0, "body_kinetic_J"), .5 * 1420 * 8 * 8, "actual body K0");
        near(c.number(0, "wheel_kinetic_J"), .5 * 3.2 * (24 * 24 + 29 * 29), "actual independent wheel K0");
        near(c.number(0, "shaft_rad_s"), 174, "hand omega");
        near(c.number(0, "shaft_Nm"), back ? -42 : 66, "hand Ts");
        near(c.number(0, "shaft_W"), back ? -7308 : 11484, "hand Ps");
        near(c.number(0, "rear_port_Nm"), back ? -336 : 316.8, "hand Tr");
        near(c.number(0, "rear_port_W"), back ? -9744 : 9187.2, "hand Pr");
        near(c.number(0, "engine_W"), back ? -6960 : 11832, "engine Pe, not drive power");
        near(c.number(0, "fuel_rate_kg_s"), back ? 0 : .00153816, "independent initial fuel");
        for (std::size_t i = 0; i < c.rows.size(); ++i) {
            near(c.number(i, "shaft_W"), c.number(i, "shaft_Nm") * c.number(i, "shaft_rad_s"), "A8 shaft P=Tomega");
            near(c.number(i, "rear_port_W"), c.number(i, "rear_port_Nm") * c.number(i, "rear_port_rad_s"), "A8 rear P=Tomega");
            require(c.get(i, "front_transmission_Nm") == "0", "front transmission exactly zero");
            near(c.number(i, "contact_x_N"), c.number(i, "front_force_x_N") + c.number(i, "rear_force_x_N"), "actual contact sum");
            require(c.get(i, "fuel_availability") == "available" && c.get(i, "fuel_branch") == (back ? "explicit_dfco" : "bsfc"), "DFCO available zero, not unavailable");
            require(c.get(i, "fixed_vehicle_mass") == "1" && c.get(i, "chemical_energy_closure_supported") == "0" &&
                        c.get(i, "scientific_validation") == "unvalidated" && c.get(i, "gear_index_applicable") == "0" &&
                        c.get(i, "gear_index").empty() && c.get(i, "chemical_energy_J").empty() && c.get(i, "exhaust_energy_J").empty() &&
                        c.get(i, "engine_thermal_energy_J").empty(),
                    "explicit unsupported/open budget");
            require(c.get(i, "generation") == std::to_string(i), "generation exact integer");
            require(c.get(i, "port_source_reference") == derived.at("sourceReference").str(), "row source truthful");
            const auto ids = io::parse(c.get(i, "fuel_source_ids"));
            require(ids.array[0].str() == "derived_port_source" && ids.array[1].str() == "fuelModel.idleSpeedRadS.source" &&
                        ids.array[2].str() == "accessory.source" && ids.array[3].str() == (back ? "fuelModel.dfco.source" : "fuelModel.bsfc.source"),
                    "actual source append order");
            if (i)
                require(c.get(i, "internal_interval_defined") == "1" && c.number(i, "minimum_internal_step_s") > 0, "accepted interval defined");
        }
        require(c.get(150, "run_status") == "completed" && c.number(150, "speed_m_s") != 8, "real dynamic trace");
        if (back)
            require(c.number(150, "shaft_work_J") < 0 && c.number(150, "source_work_J") == 0, "signed shaft work not source work");
        require(app::replay(r.manifest).passed, "shared end-to-end replay");
    }
    // World-Y is not arc length or world-X. Exercise nonzero initial coordinates.
    auto r = record("world", false, [](J& j) { j.object["initial"].object["worldXM"] = J::number(11);
        j.object["initial"].object["worldYM"] = J::number(23); });
    const auto c = rawCsv(r.csv);
    near(c.number(0, "world_x_m"), 11, "world X");
    near(c.number(0, "world_y_m"), 23, "world Y");
    auto worldConfig = fixture(false);
    worldConfig.object["initial"].object["worldXM"] = J::number(11);
    worldConfig.object["initial"].object["worldYM"] = J::number(23);
    vehicle::ExtendedExperiment worldExperiment(io::decodeConfig(worldConfig));
    near(worldExperiment.snapshot().motion.worldXPositionM, 11, "common initial world X");
    near(worldExperiment.snapshot().motion.worldXPositionM, worldExperiment.snapshot().worldXPositionM, "initial common/extended world X agree");
    worldExperiment.step();
    near(worldExperiment.snapshot().motion.worldXPositionM, worldExperiment.snapshot().worldXPositionM, "accepted common/extended world X agree");
    worldExperiment.reset();
    near(worldExperiment.snapshot().motion.worldXPositionM, 11, "reset common initial world X");
}
std::string joinCsv(const std::vector<std::string>& row) {
    std::string text;
    for (const auto& s : row) {
        if (!text.empty())
            text += ',';
        if (s.find_first_of(",\"") == std::string::npos)
            text += s;
        else {
            text += '"';
            for (char c : s) {
                if (c == '"')
                    text += '"';
                text += c;
            }
            text += '"';
        }
    }
    return text;
}
void tamperCsv(const Record& r, const std::string& column, const std::string& replacement) {
    auto c = rawCsv(r.csv);
    c.rows[1][c.index(column)] = replacement;
    std::string bytes = c.preamble[0] + "\n" + c.preamble[1] + "\n" + joinCsv(c.header) + "\n";
    for (const auto& row : c.rows)
        bytes += joinCsv(row) + "\n";
    write(r.csv, bytes);
    auto m = io::parse(read(r.manifest));
    m.object["csv_sha256"] = J::string(app::sha256(bytes));
    m.object["csv_bytes"] = J::integer(bytes.size());
    write(r.manifest, io::compact(m) + "\n");
}
void failsReplay(const fs::path& p) {
    bool failed = false;
    try {
        failed = !app::replay(p).passed;
    } catch (const std::exception&) {
        failed = true;
    }
    require(failed, "tampering must not REPRODUCE");
}
void replay_tamper() {
    auto r = record("tamper");
    const auto manifest = read(r.manifest), csv = read(r.csv);
    const auto base = io::parse(manifest);
    // Every descriptor/backend/config/status field is mandatory and strongly checked.
    for (const auto& [key, value] : base.object) {
        auto bad = base;
        bad.object.erase(key);
        write(r.manifest, io::compact(bad));
        failsReplay(r.manifest);
        bad = base;
        if (value.kind == J::Kind::String)
            bad.object[key] = J::string("tampered");
        else if (value.kind == J::Kind::Boolean)
            bad.object[key] = J::flag(!value.boolean);
        else if (value.kind == J::Kind::Number)
            bad.object[key] = J::number(999);
        else
            bad.object[key] = J::list({});
        write(r.manifest, io::compact(bad));
        failsReplay(r.manifest);
    }
    for (const std::string n : {"9007199254740992", "9007199254740993", "18446744073709551615", "-1", "1.0", "1e0", "18446744073709551616"})
        for (const char* k : {"csv_bytes", "csv_rows", "dynamic_config_raw_bytes", "dynamic_config_canonical_bytes", "solver_threads"}) {
            auto bad = base;
            bad.object[k] = io::parse(n);
            write(r.manifest, io::compact(bad));
            failsReplay(r.manifest);
        }
    // Even honest updated self-hashes must match the original input/backend.
    auto bad = base;
    auto canonical = io::parse(base.at("dynamic_config_canonical").str());
    canonical.object["mechanicalMap"].object["source"].object["uncertainty"] = J::string("changed");
    const auto text = io::compact(canonical) + "\n";
    bad.object["dynamic_config_canonical"] = J::string(text);
    bad.object["dynamic_config_canonical_bytes"] = J::integer(text.size());
    bad.object["dynamic_config_canonical_sha256"] = J::string(app::sha256(text));
    write(r.manifest, io::compact(bad));
    failsReplay(r.manifest);
    write(r.manifest, "{\"model\":\"dynamic\"," + manifest.substr(1));
    failsReplay(r.manifest);
    write(r.manifest, manifest);
    write(r.csv, csv + "x");
    failsReplay(r.manifest);
    write(r.csv, csv);
    for (const auto& [column, replacement] : std::vector<std::pair<std::string, std::string>>{
             {"fuel_availability", "unavailable"}, {"fuel_branch", "explicit_dfco"}, {"fuel_mode", "Overrun"}, {"coverage", "not_started"}, {"generation", "9007199254740993"}, {"rejected_trials", "1"}, {"stage_evaluations", "1"}, {"internal_substeps", "2"}, {"diagnostic_code", "failed"}, {"fixed_vehicle_mass", "0"}, {"chemical_energy_closure_supported", "1"}, {"engine_thermal_boost_supported", "1"}, {"gear_index_applicable", "1"}, {"scientific_validation", "validated"}, {"fuel_rate_kg_s", ""}, {"chemical_energy_J", "0"}, {"minimum_internal_step_s", ""}, {"time_s", "0.00100000001"}, {"port_provenance", "measured"}, {"port_source_reference", "changed"}, {"port_units", "rpm"}, {"fuel_source_ids", "[\"accessory.source\"]"}, {"gear_index", "1"}, {"run_status", "completed"}}) {
        write(r.manifest, manifest);
        write(r.csv, csv);
        tamperCsv(r, column, replacement);
        failsReplay(r.manifest);
    }
    write(r.manifest, manifest);
    write(r.csv, csv);
    auto c = rawCsv(r.csv);
    const double ref = c.number(1, "speed_m_s");
    tamperCsv(r, "speed_m_s", io::exact(ref * (1 + 1e-7)));
    require(app::replay(r.manifest).passed, "continuous tolerance remains 1e-6");
    write(r.manifest, manifest);
    write(r.csv, csv);
    tamperCsv(r, "speed_m_s", io::exact(ref * (1 + 1e-4)));
    failsReplay(r.manifest);
    write(r.manifest, manifest);
    write(r.csv, csv);
    fs::remove(r.input);
    failsReplay(r.manifest);
}
void frozen_input() {
    const auto dir = scratch("frozen");
    const auto input = dir / "original.json", csv = dir / "run.csv";
    const auto raw = io::compact(fixture()) + "\n";
    write(input, raw);
    auto prepared = app::prepareDynamic(input);
    const auto id = prepared.identity();
    write(input, raw + " \n");
    app::runDynamicToCsv(prepared, csv);
    const auto m = io::parse(read(app::manifestPathFor(csv)));
    require(m.at("dynamic_config_raw_sha256").str() == id.rawSha256 &&
                m.at("dynamic_config_raw_bytes").uint64() == raw.size(),
            "sealing never rereads original");
    failsReplay(app::manifestPathFor(csv));
    write(input, raw);
    require(app::replay(app::manifestPathFor(csv)).passed, "restore exact original");
}
void string_encoding() {
    auto r = record("strings", false, [](J& j) {
        j.object["mechanicalMap"].object["source"].object["sourceReference"] = J::string("synthetic, \"quoted\"\nline; \xe5\x90\x88\xe6\x88\x90");
        j.object["transmission"].object["gear"].object["label"] = J::string("fixed,\"label\"\npositive");
    });
    require(app::replay(r.manifest).passed, "standard CSV strings/newlines and UTF-8 preamble escape");
    const auto original = read(r.manifest);
    auto escaped = original;
    const auto schema = escaped.find("vehicle-experiment-manifest-3");
    require(schema != std::string::npos, "schema token");
    escaped.replace(schema, 1, "\\u0076");
    write(r.manifest, escaped);
    require(app::replay(r.manifest).passed, "schema dispatch honors legal JSON Unicode escapes");
    const auto base = io::parse(original);
    auto exponential = base;
    exponential.object["step_s"] = io::parse("1e-3");
    std::reverse(exponential.object["options"].array.begin(), exponential.object["options"].array.end());
    write(r.manifest, io::compact(exponential));
    require(app::replay(r.manifest).passed, "typed double and order-independent valid options");
    const auto legacyCsv = r.csv.parent_path() / "old.csv";
    const auto request = app::parseOptions({{"--duration", "0.001"}});
    app::runToCsv(request, legacyCsv);
    auto legacy = app::describe(request, "cli");
    legacy.replayable = true;
    legacy.replayNote = "note mentions vehicle-experiment-manifest-3, but this is valid schema 1";
    app::attachCsv(legacy, legacyCsv);
    app::writeManifest(legacy, app::manifestPathFor(legacyCsv));
    require(app::replay(app::manifestPathFor(legacyCsv)).passed, "dispatch follows schema, not an unrelated string token");
}
void io_failures() {
    using P = app::testing::DynamicIoPhase;
    int index = 0;
    for (P phase : {P::InitialWrite, P::AcceptedWrite, P::Flush, P::Close, P::Hash, P::ManifestWrite, P::ManifestPublish}) {
        const auto dir = scratch("io-" + std::to_string(index++));
        const auto input = dir / "config.json", output = dir / "run.csv";
        write(input, io::compact(fixture()));
        auto p = app::prepareDynamic(input);
        rejects([&] { app::testing::runDynamicToCsv(p, output, [&](P current, std::uint64_t generation) {
                          if (current == phase && (current != P::AcceptedWrite || generation == 1))
                              throw std::runtime_error("injected storage phase");
                      }); });
        require(!fs::exists(app::manifestPathFor(output)) && !fs::exists(dir / "run.csv.recording-lock"), "no success marker/owned lock released");
        const auto f = io::parse(read(dir / "run.csv.failure.json"));
        require(f.at("recording_status").str() == "failed" && !f.object.contains("fuel_rate_kg_s") && !f.object.contains("remaining_fuel_kg"), "failure never contains success fuel numbers");
        const auto expectedAccepted = phase == P::InitialWrite ? 0 : phase == P::AcceptedWrite ? 1
                                                                                               : 150;
        require(f.at("lastAccepted").uint64() == static_cast<std::uint64_t>(expectedAccepted), "lastAccepted is actual execution");
        if (phase == P::InitialWrite)
            require(f.at("lastRecorded").str() == "not_started", "initial I/O failed");
        else
            require(f.at("lastRecorded").uint64() == (phase == P::AcceptedWrite ? 0 : 150), "lastRecorded separate");
        if (phase == P::ManifestPublish)
            require(fs::exists(output), "orphan CSV not completed experiment");
    }
    const auto dir = scratch("dual-failure");
    const auto input = dir / "config.json";
    write(input, io::compact(fixture()));
    auto p = app::prepareDynamic(input);
    std::ostringstream error;
    auto* old = std::cerr.rdbuf(error.rdbuf());
    rejects([&] { app::testing::runDynamicToCsv(p, dir / "run.csv", [](P phase, std::uint64_t) {
                      if (phase == P::AcceptedWrite)
                          throw std::runtime_error("primary write error");
                      if (phase == P::FailureWrite)
                          throw std::runtime_error("secondary diagnostic error");
                  }); });
    std::cerr.rdbuf(old);
    require(error.str().find("primary write error") != std::string::npos && error.str().find("secondary diagnostic error") != std::string::npos, "dual errors both stderr");
    // Real OS open failure, not only an injected fault.
    auto missing = app::prepareDynamic(input);
    rejects([&] { app::runDynamicToCsv(missing, dir / "missing" / "run.csv"); });
    // A real solver failure retains the last accepted generation, no 0 fuel CSV fallback.
    auto node = fixture();
    node.object["inventory"].object["fuelKg"] = J::number(1e-7);
    write(input, io::compact(node));
    auto depleted = app::prepareDynamic(input);
    rejects([&] { app::runDynamicToCsv(depleted, dir / "depleted.csv"); });
    require(!fs::exists(app::manifestPathFor(dir / "depleted.csv")), "solver failure not completed");
    const auto failure = io::parse(read(dir / "depleted.csv.failure.json"));
    require(failure.at("execution_status").str() == "failed" && failure.at("lastAccepted").uint64() == 0, "actual failure boundary");
}
void path_ownership() {
    const auto dir = scratch("ownership");
    const auto input = dir / "config.json";
    const auto raw = io::compact(fixture());
    write(input, raw);
    auto p = app::prepareDynamic(input);
    rejects([&] { app::runDynamicToCsv(p, input); });
    require(read(input) == raw, "config/output alias preserved");
    for (const char* suffix : {"", ".partial", ".manifest.json", ".manifest.json.partial", ".failure.json", ".recording-lock"}) {
        auto output = dir / ("owned-" + std::to_string(std::char_traits<char>::length(suffix)) + ".csv");
        auto artifact = output;
        artifact += suffix;
        if (std::string(suffix) == ".recording-lock")
            fs::create_directory(artifact);
        else
            write(artifact, "foreign");
        auto prepared = app::prepareDynamic(input);
        rejects([&] { app::runDynamicToCsv(prepared, output); });
        require(fs::exists(artifact), "foreign artifact not removed");
        if (!fs::is_directory(artifact))
            require(read(artifact) == "foreign", "foreign artifact not overwritten");
    }
}
} // namespace
int main(int argc, char** argv) {
    const std::map<std::string, std::function<void()>> selectors{
        {"required_fields", required_fields}, {"strict_json", strict_json}, {"provenance_units", provenance_units}, {"canonical_optional", canonical_optional}, {"uint64_exact", uint64_exact}, {"domain_maps", domain_maps}, {"schema_ports", schema_ports}, {"replay_tamper", replay_tamper}, {"frozen_input", frozen_input}, {"string_encoding", string_encoding}, {"io_failures", io_failures}, {"path_ownership", path_ownership}};
    try {
        require(argc == 2 && selectors.contains(argv[1]), "known selector required");
        selectors.at(argv[1])();
        std::cout << "[PASS] " << argv[1] << " (engineering only; unvalidated)\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "[FAIL] " << e.what() << '\n';
        return 1;
    }
}
