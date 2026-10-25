#include "dynamic_config.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/dynamic_recording.hpp"
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {
namespace f = vehicle::fuel;
namespace io = vehicle::dynamic_io;
namespace app = vehicle::app;
using J = io::Json;
void require(bool value, const char* why) {
    if (!value)
        throw std::runtime_error(why);
}
void near(double actual, double expected) {
    require(std::abs(actual - expected) / std::max(1., std::abs(expected)) <= 1e-10, "independent SI oracle");
}
template <class F>
void rejects(F action) {
    try {
        action();
    } catch (const std::exception&) {
        return;
    }
    throw std::runtime_error("expected explicit rejection");
}
f::Metadata source(const char* units) {
    return {f::Provenance::Assumed, "DES-041 synthetic verification; not EPA test data", "direct-rate-test-v1", io::genericRateIdentity,
            units, units, "2026-10-24", "original mathematical fixture", "uncalibrated", "direct-rate-test"};
}
f::FuelModelDefinition definition() {
    f::FuelModelDefinition d{"direct-rate-test", io::genericRateIdentity, f::SourcePolicy::Exploratory, f::DeclaredScalar{60, source("rad/s")}, {}, {}, {}};
    d.directRate = f::DirectFuelRateMap{{100, 200}, {20, 40, 60}, {.001, .002, .004, .003, .005, .009}, {350, 350}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories, source("rad/s;N*m;K;kg/s")};
    return d;
}
f::ExplicitOperatingPoint point(double speed = 150, double torque = 30) {
    return {0., speed, speed, torque, 350., f::Mode::FiredCoupled, source("s;rad/s;N*m;K"), f::AccessoryInput{0, f::AccessoryOwnership::ExternalCrankshaftMechanical, source("W")}, {}};
}
void oracle() {
    const f::FuelModel model(definition());
    auto value = std::get<f::AvailableFuel>(model.evaluate(point()));
    near(value.fuelRateKgS, .00275); // mean of four rate nodes, no multiplication by shaft power
    require(value.branch == f::Branch::DirectRate, "direct branch retained");
    near(std::get<f::AvailableFuel>(model.evaluate(point(200, 60))).fuelRateKgS, .009);
    near(std::get<f::AvailableFuel>(model.evaluate(point(100, 20))).fuelRateKgS, .001);
    // Interpolating node BSFC then multiplying power is a different function.
    const double wrong = .25 * (.001 / 2000 + .002 / 4000 + .003 / 4000 + .005 / 8000) * 4500;
    require(std::abs(value.fuelRateKgS - wrong) > 1e-5, "oracle distinguishes BSFC conversion");
    auto p = point();
    p.accessory->powerW = 1500; // engine torque 40 N*m, query boundary includes accessory once
    near(std::get<f::AvailableFuel>(model.evaluate(p)).fuelRateKgS, .0035);
    rejects([&] { (void)model.evaluate(point(std::nextafter(100., 0.), 30)); });
    rejects([&] { (void)model.evaluate(point(150, std::nextafter(60., 100.))); });
    p = point();
    p.temperatureK = std::nextafter(350., 400.);
    rejects([&] { (void)model.evaluate(p); });
    auto d = definition();
    d.directRate->fuelRateKgS[0] = 0;
    rejects([&] { f::FuelModel bad(d); });
    d = definition();
    d.directRate->source.siUnits = "g/s";
    rejects([&] { f::FuelModel bad(d); });
    d = definition();
    d.bsfc = f::BsfcMap{{100}, {20}, {1e-7}, {350, 350}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories, source("rad/s;N*m;K;kg/J")};
    rejects([&] { f::FuelModel bad(d); });
}
void identities(J& j) {
    if (j.kind == J::Kind::Object)
        for (auto& [key, value] : j.object) {
            if (key == "applicableIdentity")
                value = J::string(io::genericRateIdentity);
            else
                identities(value);
        }
}
J fixture() {
    auto j = io::parse(vehicle::common::readFileBounded(std::filesystem::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json", 1048576));
    identities(j);
    j.object["schema"] = J::string(io::rateConfigSchema);
    auto& m = j.object["fuelModel"];
    auto map = m.object.at("bsfc");
    m.object.erase("bsfc");
    map.object.erase("bsfcKgJ");
    map.object["fuelRateKgS"] = J::list({J::number(.001), J::number(.002), J::number(.003), J::number(.005)});
    map.object["source"].object["originalUnits"] = J::string("rad/s;N*m;K;kg/s");
    map.object["source"].object["siUnits"] = J::string("rad/s;N*m;K;kg/s");
    m.object["directRate"] = std::move(map);
    return j;
}
void write(const std::filesystem::path& p, const std::string& text) {
    std::ofstream out(p, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out << text;
    out.close();
}
void configReplay() {
    auto j = fixture();
    const auto d = io::decodeConfig(j);
    require(d.fuelModel.directRate && !d.fuelModel.bsfc, "schema 2 only direct rate");
    const auto normalized = io::encodeConfig(d);
    require(io::compact(io::encodeConfig(io::decodeConfig(normalized))) == io::compact(normalized), "canonical semantic roundtrip");
    auto bad = j;
    bad.object["schema"] = J::string(io::configSchema);
    rejects([&] { (void)io::decodeConfig(bad); });
    bad = j;
    bad.object["fuelModel"].object.erase("directRate");
    rejects([&] { (void)io::decodeConfig(bad); });
    bad = j;
    bad.object["initial"].object["source"].object["applicableIdentity"] = J::string(io::syntheticIdentity);
    rejects([&] { (void)io::decodeConfig(bad); });
    vehicle::common::ScratchDirectory scratch;
    const auto input = scratch.file("input.json"), csv = scratch.file("direct.csv");
    write(input, io::compact(j));
    auto prepared = app::prepareDynamic(input);
    app::runDynamicToCsv(prepared, csv);
    const auto manifest = app::manifestPathFor(csv);
    const auto text = vehicle::common::readFileBounded(manifest, 1048576);
    require(text.find(vehicle::identity::dynamicRate.version) != std::string::npos && text.find(io::genericRateIdentity) != std::string::npos, "new identity in actual manifest");
    const auto bytes = vehicle::common::readFileBounded(csv, 67108864);
    require(bytes.find("direct_rate") != std::string::npos && bytes.find("fuelModel.directRate.source") != std::string::npos, "CSV direct branch and source");
    auto result = app::replayDynamic(manifest);
    require(result.passed && result.maxNormalizedDifference == 0, "direct rate actual replay");
    auto m = io::parse(text);
    m.object["model_version"] = J::string(vehicle::identity::dynamic.version);
    const auto mixed = scratch.file("mixed.json");
    write(mixed, io::compact(m));
    rejects([&] { (void)app::replayDynamic(mixed); });
    write(input, io::compact(j) + "\n");
    rejects([&] { (void)app::replayDynamic(manifest); });
}
void atomicity() {
    auto d = io::decodeConfig(fixture());
    d.inventory.fuelKg = 1e-15;
    vehicle::ExtendedExperiment e(d);
    const auto before = std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(e.snapshot().fuel);
    e.start();
    rejects([&] { e.advance(1); });
    const auto after = std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(e.snapshot().fuel);
    require(after == before && after->remainingFuelKg == 1e-15 && after->consumedFuelKg == 0 && e.snapshot().motion.timeS == 0, "failed rate step commits no inventory or motion");
}
void stageQuadrature() {
    vehicle::ExtendedExperiment e(io::decodeConfig(fixture()));
    e.start();
    double integral = 0;
    constexpr double weights[]{35. / 384, 0, 500. / 1113, 125. / 192, -2187. / 6784, 11. / 84, 0};
    for (int step = 0; step < 3; ++step) {
        e.advance(1);
        const auto& accepted = *std::get<std::shared_ptr<const vehicle::DynamicFuelAvailable>>(e.snapshot().fuel);
        for (const auto& trial : accepted.audit) {
            double q = 0;
            for (std::size_t k = 0; k < 7; ++k) {
                const double w = 6 * trial.stages[k].rearOmegaRadS;
                const double torque = 66.26 + .01 * w; // independent expansion of original mechanical fixture at u=.4
                const double s = (w - 140) / 70, t = (torque - 40) / 60;
                const double rate = .001 + .002 * s + .001 * t + .001 * s * t;
                near(trial.stages[k].fuelRateKgS, rate);
                q += weights[k] * rate;
            }
            if (trial.accepted)
                integral += trial.hS * q;
        }
        near(accepted.consumedFuelKg, integral);
        near(accepted.initialFuelKg - accepted.remainingFuelKg, integral);
    }
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 2, "selector required");
        const std::string name = argv[1];
        if (name == "oracle")
            oracle();
        else if (name == "config_replay")
            configReplay();
        else if (name == "atomicity")
            atomicity();
        else if (name == "stage_quadrature")
            stageQuadrature();
        else
            throw std::invalid_argument("unknown selector");
        std::cout << "PASS direct_rate." << name << "; unvalidated\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
