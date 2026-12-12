#include "prototype_session_config.hpp"
#include "vehicle/common/io.hpp"
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string_view>

namespace {
namespace app = vehicle::app;
namespace io = vehicle::prototype_io;
namespace component = vehicle::component;
using vehicle::dynamic_io::Json;
const std::filesystem::path data(VEHICLE_PROTOTYPE_DATA);

void require(bool condition, const char* reason) {
    if (!condition)
        throw std::runtime_error(reason);
}

void loadedMechanical() {
    const auto config = data / "ice-assumed.json";
    const auto loaded = io::loadSessionConfig(config);
    require(loaded.definitionPath == data / "definition-ice.json", "definition relative to configuration");
    require(loaded.configBytes == vehicle::common::readFileBounded(config, vehicle::common::metadataByteLimit),
            "original config bytes");
    require(loaded.definitionBytes == vehicle::common::readFileBounded(loaded.definitionPath, vehicle::common::metadataByteLimit),
            "original definition bytes");

    const auto session = io::parseSessionConfig(loaded.json, loaded.definitionBytes);
    require(session.stepS == .001 && session.endTimeS == .003, "session times");
    require(!session.battery && !session.thermal && session.mechanical.stagePorts, "mechanical configuration");
    const auto& energy = session.initial.excitationScaleJ;
    require(energy.value == 1 && energy.source && energy.source->siUnits == "J" &&
                energy.source->frame == "W" && energy.source->referencePoint == "initial_state",
            "initial energy SI, frame and point");
    const auto& contact = session.mechanical.contact.value();
    for (std::size_t i = 0; i < contact.wheels.size(); ++i) {
        const auto id = static_cast<component::WheelId>(i);
        const auto& wheel = session.mechanical.wheels[i];
        const auto& tire = contact.wheels[i].value();
        require(wheel.wheelId == id && tire.wheelId == id, "wheel and tire identity");
        const auto& rate = wheel.springRateNpm;
        require(rate.value == 40000 && rate.source && rate.source->siUnits == "N/m" &&
                    rate.source->frame == "B" && rate.source->referencePoint == "quantity_definition",
                "wheel rate source");
        require(tire.source && tire.source->source == component::Source::Assumed &&
                    tire.source->frame == "C" && tire.source->referencePoint == "P",
                "tire provenance and contact point");
    }
}

void embeddedJoint() {
    auto loaded = io::loadSessionConfig(data / "mechanical-electrical-thermal.json");
    const auto original = app::preparePrototype(io::parseSessionConfig(loaded.json, loaded.definitionBytes));
    // Replay must be independent of the original definition file and current working directory.
    loaded.json.object.at("definitionPath") = Json::string("not-present/definition-ev.json");
    const auto replay = app::preparePrototype(io::parseSessionConfig(loaded.json, loaded.definitionBytes));
    require(original.identity().canonicalSha256 == replay.identity().canonicalSha256 &&
                original.identity().initialSnapshotSha256 == replay.identity().initialSnapshotSha256,
            "embedded definition changed frozen identity");
    const auto& session = replay.configuration();
    require(session.battery && session.thermal && session.electricalInitial.soc == .5 &&
                session.thermalInitial.temperatureK == 310 && session.jointSolver.relativeTolerance == 1e-16,
            "joint initial state and solver settings");
}

void expectRejected(const Json& config, std::string_view bytes, std::string_view reason) {
    try {
        (void)io::parseSessionConfig(config, bytes);
    } catch (const std::invalid_argument& error) {
        if (std::string_view(error.what()).find(reason) != std::string_view::npos)
            return;
        throw;
    }
    throw std::runtime_error("invalid embedded session accepted");
}

void rejectFrozenInputs() {
    auto loaded = io::loadSessionConfig(data / "mechanical-electrical.json");
    const auto changed = loaded.definitionBytes + "\n";
    expectRejected(loaded.json, changed, "definition SHA-256 does not match the frozen bytes");
    loaded.json.object.at("battery").object.at("sourceBytes") = Json::string("changed");
    expectRejected(loaded.json, loaded.definitionBytes, "source SHA-256 does not match the declared sourceBytes");
    loaded.json.object["unknown"] = Json::flag(true);
    expectRejected(loaded.json, changed, "unknown field: unknown");
}
} // namespace

int main(int argc, char** argv) {
    try {
        const std::string_view test = argc == 2 ? argv[1] : "";
        if (test == "loaded_mechanical")
            loadedMechanical();
        else if (test == "embedded_joint")
            embeddedJoint();
        else if (test == "reject_frozen")
            rejectFrozenInputs();
        else
            throw std::runtime_error("unknown prototype session config test");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
