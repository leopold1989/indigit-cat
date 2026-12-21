#include "cycle_import.hpp"
#include "prototype_import.hpp"
#include "strict_json.hpp"
#include "vehicle/assembly_dynamics.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/manifest.hpp"
#include "vehicle/dynamic_recording.hpp"
#include "vehicle/experiment_report.hpp"
#include "vehicle/paired_experiment.hpp"
#include "vehicle/prototype_powertrain.hpp"
#include "vehicle/prototype_recording.hpp"
#include "vehicle/guided_wheel_travel.hpp"
#include "vehicle/prototype_report.hpp"
#include "vehicle/prototype_study.hpp"
#include <charconv>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <tuple>
#include <vector>

namespace {
namespace app = vehicle::app;
namespace common = vehicle::common;
namespace component = vehicle::component;
namespace component_suspension = vehicle::component_suspension;
namespace dynamic_io = vehicle::dynamic_io;
namespace fs = std::filesystem;
namespace prototype = vehicle::prototype;
namespace prototype_io = vehicle::prototype_io;
namespace wheel_contact = vehicle::wheel_contact;
using J = dynamic_io::Json;

inline constexpr std::string_view prototypeRunManifestSchema = "prototype-run-1";
inline constexpr std::string_view prototypeStudyCliSchema = "prototype-study-1";

void prototypeKeys(const J& json, std::initializer_list<std::string_view> required,
                   std::initializer_list<std::string_view> optional = {}) {
    dynamic_io::keys(json, required, optional);
}

std::string prototypeString(const J& json, std::string_view key) {
    return json.at(key).str();
}

double prototypeNumber(const J& json, std::string_view key) {
    return json.at(key).real();
}

std::vector<double> prototypeNumbers(const J& json, std::size_t expected = 0) {
    if (json.kind != J::Kind::Array || (expected && json.array.size() != expected))
        throw std::invalid_argument(
            "prototype config: numeric array dimension mismatch actual=" +
            std::to_string(json.kind == J::Kind::Array ? json.array.size() : 0) +
            " expected=" + std::to_string(expected));
    std::vector<double> result;
    result.reserve(json.array.size());
    for (const auto& value : json.array)
        result.push_back(value.real());
    return result;
}

std::vector<bool> prototypeBooleans(const J& json, std::size_t expected = 0) {
    if (json.kind != J::Kind::Array || (expected && json.array.size() != expected))
        throw std::invalid_argument("prototype config: boolean array dimension mismatch");
    std::vector<bool> result;
    result.reserve(json.array.size());
    for (const auto& value : json.array)
        result.push_back(value.bit());
    return result;
}

component::Range prototypeRange(const J& json) {
    const auto values = prototypeNumbers(json, 2);
    return {values[0], values[1]};
}

component::Range prototypeRange(const J& json, std::string_view key) {
    return prototypeRange(json.at(key));
}

component::SourceRecord prototypeSource(const J& json) {
    prototypeKeys(json,
                  {"source", "sourceReference", "sourceHash", "applicableIdentity", "sourceVersion",
                   "originalUnits", "siUnits", "conversionReference", "frame", "referencePoint",
                   "quantityDefinition", "extractionDate", "licenseStatus", "uncertainty",
                   "domainReference", "valueRangeSI", "calibration", "fixedConstraint"});
    component::SourceRecord source;
    source.source = component::sourceFromString(prototypeString(json, "source"));
    source.sourceReference = prototypeString(json, "sourceReference");
    source.sourceHash = prototypeString(json, "sourceHash");
    source.applicableIdentity = prototypeString(json, "applicableIdentity");
    source.sourceVersion = prototypeString(json, "sourceVersion");
    source.originalUnits = prototypeString(json, "originalUnits");
    source.siUnits = prototypeString(json, "siUnits");
    source.conversionReference = prototypeString(json, "conversionReference");
    source.frame = prototypeString(json, "frame");
    source.referencePoint = prototypeString(json, "referencePoint");
    source.quantityDefinition = prototypeString(json, "quantityDefinition");
    source.extractionDate = prototypeString(json, "extractionDate");
    source.licenseStatus = prototypeString(json, "licenseStatus");
    source.uncertainty = prototypeString(json, "uncertainty");
    source.domainReference = prototypeString(json, "domainReference");
    if (json.at("valueRangeSI").kind != J::Kind::Array)
        throw std::invalid_argument("prototype config: source ranges must be an array");
    for (const auto& range : json.at("valueRangeSI").array) {
        prototypeKeys(range, {"lo", "hi"});
        source.valueRangeSI.push_back(
            {prototypeNumber(range, "lo"), prototypeNumber(range, "hi")});
    }
    if (json.at("calibration").kind != J::Kind::Null)
        throw std::invalid_argument("prototype config: calibration records are not supported by the CLI fixture");
    source.fixedConstraint = prototypeString(json, "fixedConstraint");
    return source;
}

component::SourceRecord prototypeSource(component::SourceRecord source, std::string unit,
                                        std::string frame, std::string referencePoint,
                                        std::string domainReference, std::size_t rangeCount = 1) {
    source.originalUnits = source.siUnits = std::move(unit);
    source.frame = std::move(frame);
    source.referencePoint = std::move(referencePoint);
    source.domainReference = std::move(domainReference);
    source.valueRangeSI.assign(rangeCount, {-1e8, 1e8});
    return source;
}

template <class T>
component::Parameter<T> prototypeParameter(T value, component::SourceRecord source) {
    return {std::move(value), std::move(source)};
}

component_suspension::TimeFunction prototypeConstant(double value = 0) {
    component_suspension::TimeFunction result;
    result.kind = component_suspension::FunctionKind::Constant;
    result.constant = value;
    return result;
}

unsigned prototypeUnsigned(const J& json, std::string_view key) {
    const auto value = json.at(key).uint64();
    if (value > std::numeric_limits<unsigned>::max())
        throw std::invalid_argument("prototype config: unsigned value overflow");
    return static_cast<unsigned>(value);
}

std::size_t prototypeSize(const J& json, std::string_view key) {
    const auto value = json.at(key).uint64();
    if (value > std::numeric_limits<std::size_t>::max())
        throw std::invalid_argument("prototype config: size value overflow");
    return static_cast<std::size_t>(value);
}

void prototypeRootKeys(const J& config) {
    // battery, thermal, batteryTemperatureK and jointSolver are optional so mechanical-only
    // records keep their original key set. Presence is validated together below.
    prototypeKeys(config,
                  {"schema", "definitionPath", "definitionSha256", "configurationId", "source",
                   "gravityMps2", "crossPreloadN", "stepS", "endTimeS", "initial", "wheel",
                   "contact", "tire", "domain", "solver", "program", "powertrain"},
                  {"battery", "thermal", "batteryTemperatureK", "jointSolver"});
    if (prototypeString(config, "schema") != app::prototypeSessionSchema)
        throw std::invalid_argument("prototype config: unsupported schema");
}

app::PrototypeSessionDefinition prototypeSession(const J& config, std::string_view definitionBytes);

struct PrototypeConfiguration {
    J json;
    std::string configBytes, definitionBytes;
};

PrototypeConfiguration readPrototypeConfiguration(const fs::path& path) {
    PrototypeConfiguration result;
    result.configBytes = common::readFileBounded(path, common::metadataByteLimit);
    result.json = dynamic_io::parse(result.configBytes);
    prototypeRootKeys(result.json);
    auto definitionPath = common::utf8Path(prototypeString(result.json, "definitionPath"));
    if (definitionPath.is_relative())
        definitionPath = path.parent_path() / definitionPath;
    result.definitionBytes =
        common::readFileBounded(definitionPath, prototype_io::definitionByteLimit);
    if (common::sha256(result.definitionBytes) != prototypeString(result.json, "definitionSha256"))
        throw std::invalid_argument("prototype config: definition SHA-256 does not match the declared bytes");
    return result;
}

void prototypeFiniteClosed(component::Range range, std::string_view path, bool nonnegative) {
    if (!(std::isfinite(range.lo) && std::isfinite(range.hi) && range.lo <= range.hi &&
          (!nonnegative || range.lo >= 0)))
        throw std::invalid_argument("prototype config: " + std::string(path) +
                                    " must be a finite closed range");
}

void prototypePositive(double value, std::string_view path) {
    if (!(std::isfinite(value) && value > 0))
        throw std::invalid_argument("prototype config: " + std::string(path) +
                                    " must be finite and positive");
}

component::SourceRecord prototypeBoundSource(const J& owner) {
    const auto sourceBytes = prototypeString(owner, "sourceBytes");
    if (sourceBytes.empty())
        throw std::invalid_argument("prototype config: sourceBytes must be non-empty");
    auto source = prototypeSource(owner.at("source"));
    if (source.sourceHash != common::sha256(sourceBytes))
        throw std::invalid_argument(
            "prototype config: source SHA-256 does not match the declared sourceBytes");
    return source;
}

prototype::PortTimeCurve prototypeCurve(const J& json) {
    prototypeKeys(json, {"timeS", "values"});
    prototype::PortTimeCurve curve;
    curve.timeS = prototypeNumbers(json.at("timeS"));
    curve.values = prototypeNumbers(json.at("values"));
    if (curve.timeS.size() < 2 || curve.timeS.size() != curve.values.size())
        throw std::invalid_argument("prototype config: time curve dimension mismatch");
    for (std::size_t i = 1; i < curve.timeS.size(); ++i)
        if (!(curve.timeS[i] > curve.timeS[i - 1]))
            throw std::invalid_argument("prototype config: time curve must be strictly increasing");
    return curve;
}

void prototypeSocValue(double soc, component::Range domain) {
    if (!(std::isfinite(soc) && soc >= domain.lo && soc <= domain.hi && soc >= 0 && soc <= 1))
        throw std::invalid_argument("prototype config: illegal SOC");
}

void prototypeTemperature(double temperature, component::Range domain, std::string_view path) {
    if (!(std::isfinite(temperature) && temperature > 0 && temperature >= domain.lo &&
          temperature <= domain.hi))
        throw std::invalid_argument("prototype config: illegal temperature at " + std::string(path));
}

prototype::BatteryDefinition prototypeBattery(const J& json, prototype::ElectricalInventory& initial) {
    prototypeKeys(json,
                  {"id", "version", "sourceBytes", "source", "capacityC", "openCircuitVoltageV",
                   "resistanceSoc", "resistanceTemperatureK", "resistanceOhm", "soc",
                   "temperatureK", "terminalVoltageV", "dischargeCurrentA", "chargeCurrentA",
                   "dischargePowerW", "chargeAcceptancePowerW", "socReference",
                   "openCircuitDependsOnTemperature", "capacityDependsOnTemperature", "initial"});
    if (json.at("openCircuitDependsOnTemperature").bit() ||
        json.at("capacityDependsOnTemperature").bit())
        throw std::invalid_argument(
            "prototype config: battery open-circuit voltage and capacity are temperature-independent");
    prototype::BatteryDefinition battery;
    battery.id = prototypeString(json, "id");
    battery.version = prototypeString(json, "version");
    battery.source = prototypeBoundSource(json);
    battery.capacityC = prototypeNumber(json, "capacityC");
    prototypePositive(battery.capacityC, "battery.capacityC");
    const auto& ocv = json.at("openCircuitVoltageV");
    prototypeKeys(ocv, {"soc", "voltageV"});
    battery.openCircuitVoltageV = {prototypeNumbers(ocv.at("soc")),
                                   prototypeNumbers(ocv.at("voltageV"))};
    if (battery.openCircuitVoltageV.x.size() < 2 ||
        battery.openCircuitVoltageV.x.size() != battery.openCircuitVoltageV.y.size())
        throw std::invalid_argument("prototype config: openCircuitVoltageV soc/voltage shape");
    battery.resistanceSoc = prototypeNumbers(json.at("resistanceSoc"));
    battery.resistanceTemperatureK = prototypeNumbers(json.at("resistanceTemperatureK"));
    battery.resistanceOhm = prototypeNumbers(json.at("resistanceOhm"));
    if (battery.resistanceSoc.size() < 2 || battery.resistanceTemperatureK.size() < 2 ||
        battery.resistanceOhm.size() !=
            battery.resistanceSoc.size() * battery.resistanceTemperatureK.size())
        throw std::invalid_argument(
            "prototype config: resistanceOhm must be temperature-major over resistanceSoc x resistanceTemperatureK");
    battery.soc = prototypeRange(json, "soc");
    prototypeFiniteClosed(battery.soc, "battery.soc", true);
    if (battery.soc.lo < 0 || battery.soc.hi > 1)
        throw std::invalid_argument("prototype config: battery.soc must lie in [0,1]");
    battery.temperatureK = prototypeRange(json, "temperatureK");
    prototypeFiniteClosed(battery.temperatureK, "battery.temperatureK", true);
    if (!(battery.temperatureK.lo > 0))
        throw std::invalid_argument("prototype config: illegal temperature at battery.temperatureK");
    battery.terminalVoltageV = prototypeRange(json, "terminalVoltageV");
    prototypeFiniteClosed(battery.terminalVoltageV, "battery.terminalVoltageV", true);
    if (!(battery.terminalVoltageV.lo > 0))
        throw std::invalid_argument("prototype config: battery.terminalVoltageV must be positive");
    battery.dischargeCurrentA = prototypeRange(json, "dischargeCurrentA");
    battery.chargeCurrentA = prototypeRange(json, "chargeCurrentA");
    battery.dischargePowerW = prototypeRange(json, "dischargePowerW");
    battery.chargeAcceptancePowerW = prototypeRange(json, "chargeAcceptancePowerW");
    for (const auto& [range, path] :
         std::initializer_list<std::pair<component::Range, const char*>>{
             {battery.dischargeCurrentA, "battery.dischargeCurrentA"},
             {battery.chargeCurrentA, "battery.chargeCurrentA"},
             {battery.dischargePowerW, "battery.dischargePowerW"},
             {battery.chargeAcceptancePowerW, "battery.chargeAcceptancePowerW"}})
        prototypeFiniteClosed(range, path, true);
    battery.socReference = prototypeNumber(json, "socReference");
    prototypeSocValue(battery.socReference, battery.soc);
    const auto& initialJson = json.at("initial");
    prototypeKeys(initialJson, {"timeS", "soc", "chargeOutC", "dcNetJ", "dcDrawJ", "dcReturnJ",
                                "ohmicLossJ"});
    initial.timeS = prototypeNumber(initialJson, "timeS");
    initial.soc = prototypeNumber(initialJson, "soc");
    initial.chargeOutC = prototypeNumber(initialJson, "chargeOutC");
    initial.dcNetJ = prototypeNumber(initialJson, "dcNetJ");
    initial.dcDrawJ = prototypeNumber(initialJson, "dcDrawJ");
    initial.dcReturnJ = prototypeNumber(initialJson, "dcReturnJ");
    initial.ohmicLossJ = prototypeNumber(initialJson, "ohmicLossJ");
    prototypeSocValue(initial.soc, battery.soc);
    for (const auto& [value, path] : std::initializer_list<std::pair<double, const char*>>{
             {initial.chargeOutC, "battery.initial.chargeOutC"},
             {initial.dcNetJ, "battery.initial.dcNetJ"},
             {initial.dcDrawJ, "battery.initial.dcDrawJ"},
             {initial.dcReturnJ, "battery.initial.dcReturnJ"},
             {initial.ohmicLossJ, "battery.initial.ohmicLossJ"}})
        if (!std::isfinite(value))
            throw std::invalid_argument("prototype config: " + std::string(path) +
                                        " must be finite");
    if (initial.dcDrawJ < 0 || initial.dcReturnJ < 0 || initial.ohmicLossJ < 0)
        throw std::invalid_argument(
            "prototype config: initial battery draw, return and ohmic inventories must be nonnegative");
    return battery;
}

prototype::ThermalDefinition prototypeThermal(const J& json, prototype::ThermalState& initial) {
    prototypeKeys(json,
                  {"id", "version", "sourceBytes", "source", "timeS", "heatCapacityJPerK",
                   "heatTransferCoefficientWPerK", "boundaryTemperatureK", "continuousTemperatureK",
                   "temperatureK", "peakPowerW", "initial"});
    prototype::ThermalDefinition thermal;
    thermal.id = prototypeString(json, "id");
    thermal.version = prototypeString(json, "version");
    thermal.source = prototypeBoundSource(json);
    thermal.timeS = prototypeRange(json, "timeS");
    prototypeFiniteClosed(thermal.timeS, "thermal.timeS", true);
    thermal.heatCapacityJPerK = prototypeNumber(json, "heatCapacityJPerK");
    thermal.heatTransferCoefficientWPerK = prototypeNumber(json, "heatTransferCoefficientWPerK");
    thermal.boundaryTemperatureK = prototypeNumber(json, "boundaryTemperatureK");
    thermal.continuousTemperatureK = prototypeNumber(json, "continuousTemperatureK");
    thermal.peakPowerW = prototypeNumber(json, "peakPowerW");
    for (const auto& [value, path] : std::initializer_list<std::pair<double, const char*>>{
             {thermal.heatCapacityJPerK, "thermal.heatCapacityJPerK"},
             {thermal.heatTransferCoefficientWPerK, "thermal.heatTransferCoefficientWPerK"},
             {thermal.boundaryTemperatureK, "thermal.boundaryTemperatureK"},
             {thermal.peakPowerW, "thermal.peakPowerW"}})
        prototypePositive(value, path);
    thermal.temperatureK = prototypeRange(json, "temperatureK");
    prototypeFiniteClosed(thermal.temperatureK, "thermal.temperatureK", true);
    prototypeTemperature(thermal.boundaryTemperatureK, thermal.temperatureK,
                         "thermal.boundaryTemperatureK");
    prototypeTemperature(thermal.continuousTemperatureK, thermal.temperatureK,
                         "thermal.continuousTemperatureK");
    if (thermal.continuousTemperatureK < thermal.boundaryTemperatureK)
        throw std::invalid_argument(
            "prototype config: continuousTemperatureK must be at least the boundary temperature");
    const auto& initialJson = json.at("initial");
    prototypeKeys(initialJson, {"timeS", "temperatureK", "portHeatJ"});
    initial.timeS = prototypeNumber(initialJson, "timeS");
    initial.temperatureK = prototypeNumber(initialJson, "temperatureK");
    prototypeTemperature(initial.temperatureK, thermal.temperatureK, "thermal.initial.temperatureK");
    const auto& ports = initialJson.at("portHeatJ");
    if (ports.kind != J::Kind::Object)
        throw std::invalid_argument("prototype config: thermal.initial.portHeatJ must be an object");
    for (const auto& [owner, heat] : ports.object) {
        if (owner.empty() || !(std::isfinite(heat.real()) && heat.real() >= 0))
            throw std::invalid_argument(
                "prototype config: thermal port heat must name an owner and be nonnegative");
        initial.portHeatJ.emplace(owner, heat.real());
    }
    return thermal;
}

app::PrototypeJointSettings prototypeJointSolver(const J& json) {
    prototypeKeys(json, {"relativeTolerance", "socAbsoluteTolerance",
                         "temperatureAbsoluteToleranceK", "chargeAbsoluteToleranceC",
                         "electricalWorkAbsoluteToleranceJ", "thermalWorkAbsoluteToleranceJ",
                         "socRateScale", "temperatureRateScaleK"});
    app::PrototypeJointSettings settings;
    settings.relativeTolerance = prototypeNumber(json, "relativeTolerance");
    settings.socAbsoluteTolerance = prototypeNumber(json, "socAbsoluteTolerance");
    settings.temperatureAbsoluteToleranceK = prototypeNumber(json, "temperatureAbsoluteToleranceK");
    settings.chargeAbsoluteToleranceC = prototypeNumber(json, "chargeAbsoluteToleranceC");
    settings.electricalWorkAbsoluteToleranceJ =
        prototypeNumber(json, "electricalWorkAbsoluteToleranceJ");
    settings.thermalWorkAbsoluteToleranceJ = prototypeNumber(json, "thermalWorkAbsoluteToleranceJ");
    settings.socRateScale = prototypeNumber(json, "socRateScale");
    settings.temperatureRateScaleK = prototypeNumber(json, "temperatureRateScaleK");
    for (const auto& [value, path] : std::initializer_list<std::pair<double, const char*>>{
             {settings.relativeTolerance, "jointSolver.relativeTolerance"},
             {settings.socAbsoluteTolerance, "jointSolver.socAbsoluteTolerance"},
             {settings.temperatureAbsoluteToleranceK, "jointSolver.temperatureAbsoluteToleranceK"},
             {settings.chargeAbsoluteToleranceC, "jointSolver.chargeAbsoluteToleranceC"},
             {settings.electricalWorkAbsoluteToleranceJ, "jointSolver.electricalWorkAbsoluteToleranceJ"},
             {settings.thermalWorkAbsoluteToleranceJ, "jointSolver.thermalWorkAbsoluteToleranceJ"},
             {settings.socRateScale, "jointSolver.socRateScale"},
             {settings.temperatureRateScaleK, "jointSolver.temperatureRateScaleK"}})
        prototypePositive(value, path);
    return settings;
}

void prototypeAttachJoint(const J& config, app::PrototypeSessionDefinition& session) {
    const bool batteryRequested = config.object.contains("battery");
    const bool thermalRequested = config.object.contains("thermal");
    const bool fixedTemperatureRequested = config.object.contains("batteryTemperatureK");
    const bool jointRequested = config.object.contains("jointSolver");
    if (fixedTemperatureRequested != (batteryRequested && !thermalRequested))
        throw std::invalid_argument(
            "prototype config: batteryTemperatureK is the fixed battery temperature and is required exactly when a battery is present and the thermal module is absent");
    if (jointRequested != (batteryRequested || thermalRequested))
        throw std::invalid_argument(
            "prototype config: jointSolver is required exactly when battery or thermal is configured");
    if (!batteryRequested && !thermalRequested)
        return;
    const double time = *session.initial.timeS.value;
    if (batteryRequested) {
        prototype::ElectricalInventory initial;
        session.battery = prototypeBattery(config.at("battery"), initial);
        if (initial.timeS != time)
            throw std::invalid_argument(
                "prototype config: battery initial time must equal the mechanical initial time");
        session.electricalInitial = initial;
    }
    if (thermalRequested) {
        prototype::ThermalState initial;
        session.thermal = prototypeThermal(config.at("thermal"), initial);
        if (initial.timeS != time)
            throw std::invalid_argument(
                "prototype config: thermal initial time must equal the mechanical initial time");
        if (initial.timeS < session.thermal->timeS.lo || initial.timeS > session.thermal->timeS.hi)
            throw std::invalid_argument(
                "prototype config: thermal initial time is outside the declared thermal time domain");
        session.thermalInitial = std::move(initial);
    }
    if (batteryRequested && !thermalRequested) {
        session.batteryTemperatureK = prototypeNumber(config, "batteryTemperatureK");
        prototypeTemperature(session.batteryTemperatureK, session.battery->temperatureK,
                             "batteryTemperatureK");
    } else if (batteryRequested) {
        prototypeTemperature(session.thermalInitial.temperatureK, session.battery->temperatureK,
                             "thermal.initial.temperatureK");
    }
    session.jointSolver = prototypeJointSolver(config.at("jointSolver"));
}

app::PrototypeSessionDefinition prototypeSession(const J& config, std::string_view definitionBytes) {
    prototypeRootKeys(config);
    if (common::sha256(definitionBytes) != prototypeString(config, "definitionSha256"))
        throw std::invalid_argument("prototype config: definition SHA-256 does not match the frozen bytes");

    const auto baseSourceRecord = prototypeSource(config.at("source"));
    const auto configurationId = prototypeString(config, "configurationId");
    const auto domainVersion = baseSourceRecord.domainReference;
    const double stepS = prototypeNumber(config, "stepS");
    const double endTimeS = prototypeNumber(config, "endTimeS");

    auto declarationSource = prototype_io::importDefinition(definitionBytes);
    auto definitionInput = declarationSource.input();
    const auto& wheelJson = config.at("wheel");
    prototypeKeys(wheelJson,
                  {"spinInertiaKgM2", "springRateNpm", "damperNspm", "radialRateNpm",
                   "radialDamperNspm", "installationLengthM", "rotorMassKg",
                   "rotorTransverseInertiaKgM2", "temperatureK", "pressurePa"});
    const double spinInertiaKgM2 = prototypeNumber(wheelJson, "spinInertiaKgM2");
    const double rotorMassKg = prototypeNumber(wheelJson, "rotorMassKg");
    const double rotorInertiaKgM2 = prototypeNumber(wheelJson, "rotorTransverseInertiaKgM2");
    for (auto& wheel : definitionInput.assembly.wheels) {
        wheel.spinInertiaKgM2 =
            prototypeParameter(spinInertiaKgM2,
                               prototypeSource(baseSourceRecord, "kg*m^2", "body", "O_body",
                                               domainVersion));
        wheel.rotor = prototype::RotorPartition{
            prototypeParameter(rotorMassKg,
                               prototypeSource(baseSourceRecord, "kg", "body", "O_body",
                                               domainVersion)),
            prototypeParameter(rotorInertiaKgM2,
                               prototypeSource(baseSourceRecord, "kg*m^2", "body", "O_body",
                                               domainVersion))};
    }
    prototype::PrototypeDefinition declaration(std::move(definitionInput));
    const auto assembly = declaration.assembly();

    component_suspension::FullDefinition mechanical;
    mechanical.schema = prototype::dynamicsSchema;
    mechanical.configurationId = configurationId + "-mechanical";
    mechanical.kinematicsContract = prototype::dynamicsKinematics;
    mechanical.massContract = prototype::dynamicsMass;
    mechanical.suspensionContract = component_suspension::suspensionContract;
    mechanical.rotorContract = component_suspension::rotorContract;
    mechanical.otherMechanicalLosses = "explicitly-disabled-1";
    mechanical.kinematicsSource = prototypeSource(baseSourceRecord, "1", "B", "quantity_definition",
                                                  domainVersion);
    mechanical.massSource = mechanical.kinematicsSource;
    mechanical.suspensionSource = mechanical.kinematicsSource;
    mechanical.rotorSource = mechanical.kinematicsSource;
    mechanical.gravityMps2 =
        prototypeParameter(prototypeNumber(config, "gravityMps2"),
                           prototypeSource(baseSourceRecord, "m/s^2", "W", "quantity_definition",
                                           domainVersion));
    mechanical.crossPreloadN =
        prototypeParameter(prototypeNumber(config, "crossPreloadN"),
                           prototypeSource(baseSourceRecord, "N", "B", "quantity_definition",
                                           domainVersion));
    mechanical.ownership = {"state_radial", "wheel_center_carrier_spin_projection",
                            "eliminated_audit_only", "absent", "disabled"};

    const auto& contactJson = config.at("contact");
    prototypeKeys(contactJson, {"vEpsilonMps"});
    wheel_contact::ContactDefinition contact;
    contact.schema = wheel_contact::configSchema;
    contact.configurationId = configurationId + "-contact";
    contact.assembly = assembly;
    contact.lowSpeedContract = wheel_contact::lowSpeedContract;
    contact.kinematicsContract = wheel_contact::kinematicsContract;
    contact.radiusWrenchContract = wheel_contact::radiusWrenchContract;
    contact.vEpsilonMps =
        prototypeParameter(prototypeNumber(contactJson, "vEpsilonMps"),
                           prototypeSource(baseSourceRecord, "m/s", "C",
                                           "contact_reference_line", "contact-contract/1"));
    contact.kinematicsSource =
        prototypeSource(baseSourceRecord, "1", "B", "quantity_definition", "contact-contract/1");
    contact.radiusClosureSource = contact.kinematicsSource;

    const auto& tireJson = config.at("tire");
    prototypeKeys(tireJson, {"coefficients", "domain"});
    const auto& coefficientJson = tireJson.at("coefficients");
    if (coefficientJson.kind != J::Kind::Object)
        throw std::invalid_argument("prototype config: tire coefficients must be an object");
    const auto& tireDomainJson = tireJson.at("domain");
    prototypeKeys(tireDomainJson,
                  {"normalLoadN", "vxMps", "vyMps", "omegaRadS", "kappa", "alphaPublicRad",
                   "gammaRad", "temperatureK", "pressurePa", "currentLoadedRadiusM",
                   "effectiveRadiusM"});
    const auto tireDomainId = configurationId + "-tire";
    wheel_contact::ContactDomain tireDomain{
        tireDomainId,
        "1",
        baseSourceRecord.applicableIdentity,
        "inline:original-task19-cli-fixture",
        "assumed",
        prototypeRange(tireDomainJson, "normalLoadN"),
        prototypeRange(tireDomainJson, "vxMps"),
        prototypeRange(tireDomainJson, "vyMps"),
        prototypeRange(tireDomainJson, "omegaRadS"),
        prototypeRange(tireDomainJson, "kappa"),
        prototypeRange(tireDomainJson, "alphaPublicRad"),
        prototypeRange(tireDomainJson, "gammaRad"),
        prototypeRange(tireDomainJson, "temperatureK"),
        prototypeRange(tireDomainJson, "pressurePa"),
        prototypeRange(tireDomainJson, "currentLoadedRadiusM"),
        prototypeRange(tireDomainJson, "effectiveRadiusM")};
    for (std::size_t i = 0; i < 4; ++i) {
        wheel_contact::TireDefinition tire;
        tire.wheelId = static_cast<component::WheelId>(i);
        tire.identity = baseSourceRecord.applicableIdentity;
        tire.model = vehicle::tire::TireModel{};
        tire.model->provenance = "assumed";
        tire.model->sourceFrame = wheel_contact::canonicalSide;
        tire.model->sourceSchema = wheel_contact::coefficientConvention;
        tire.coefficientConvention = wheel_contact::coefficientConvention;
        tire.canonicalSide = wheel_contact::canonicalSide;
        tire.installationWheelIds = {component::WheelId::FL, component::WheelId::FR,
                                     component::WheelId::RL, component::WheelId::RR};
        for (const auto& [name, value] : coefficientJson.object)
            wheel_contact::bindCoefficient(tire, name, value.real());
        tire.source =
            prototypeSource(baseSourceRecord, std::string(wheel_contact::coefficientConvention),
                            "C", "P", tireDomainId + "/1", 100);
        tire.domain = tireDomain;
        contact.wheels[i] = std::move(tire);

        auto& wheel = mechanical.wheels[i];
        wheel.wheelId = static_cast<component::WheelId>(i);
        wheel.springRateNpm =
            prototypeParameter(prototypeNumber(wheelJson, "springRateNpm"),
                               prototypeSource(baseSourceRecord, "N/m", "B", "quantity_definition",
                                               domainVersion));
        wheel.damperNspm =
            prototypeParameter(prototypeNumber(wheelJson, "damperNspm"),
                               prototypeSource(baseSourceRecord, "N*s/m", "B", "quantity_definition",
                                               domainVersion));
        wheel.radialRateNpm =
            prototypeParameter(prototypeNumber(wheelJson, "radialRateNpm"),
                               prototypeSource(baseSourceRecord, "N/m", "B", "quantity_definition",
                                               domainVersion));
        wheel.radialDamperNspm =
            prototypeParameter(prototypeNumber(wheelJson, "radialDamperNspm"),
                               prototypeSource(baseSourceRecord, "N*s/m", "B",
                                               "quantity_definition", domainVersion));
        wheel.installationLengthM =
            prototypeParameter(prototypeNumber(wheelJson, "installationLengthM"),
                               prototypeSource(baseSourceRecord, "m", "B", "quantity_definition",
                                               domainVersion));
        wheel.rotorMassKg =
            prototypeParameter(rotorMassKg,
                               prototypeSource(baseSourceRecord, "kg", "B", "quantity_definition",
                                               domainVersion));
        wheel.rotorTransverseInertiaKgM2 =
            prototypeParameter(rotorInertiaKgM2,
                               prototypeSource(baseSourceRecord, "kg*m^2", "B",
                                               "quantity_definition", domainVersion));
        wheel.temperatureK =
            prototypeParameter(prototypeNumber(wheelJson, "temperatureK"),
                               prototypeSource(baseSourceRecord, "K", "B", "quantity_definition",
                                               domainVersion));
        wheel.pressurePa =
            prototypeParameter(prototypeNumber(wheelJson, "pressurePa"),
                               prototypeSource(baseSourceRecord, "Pa", "B", "quantity_definition",
                                               domainVersion));
    }
    mechanical.contact = std::move(contact);

    const auto& domainJson = config.at("domain");
    prototypeKeys(domainJson,
                  {"timeS", "q", "v", "wheel", "steerRad", "steerRateRadS",
                   "steerAccelerationRadS2", "roadHeightM", "roadRateMps",
                   "roadTangentVelocityMps", "driveTorqueNm", "brakeMagnitudeNm",
                   "aeroForceComponentN", "aeroMomentComponentNm"});
    const auto& wheelDomainJson = domainJson.at("wheel");
    prototypeKeys(wheelDomainJson,
                  {"lM", "ldotMps", "springCompressionM", "radialCompressionM",
                   "currentRadiusM", "normalLoadN", "spinRelativeRadS"});
    component_suspension::FullDomain domain;
    domain.version = domainVersion;
    domain.source =
        prototypeSource(baseSourceRecord, "1", "B/W", "quantity_definition", domainVersion);
    domain.timeS = prototypeRange(domainJson, "timeS");
    const auto qRange = prototypeRange(domainJson, "q");
    const auto vRange = prototypeRange(domainJson, "v");
    for (std::size_t i = 0; i < 14; ++i) {
        domain.q[i] = qRange;
        domain.v[i] = vRange;
    }
    for (auto i : {0, 1}) {
        domain.q[i] = {-1000, 1000};
        domain.v[i] = {-60, 60};
    }
    for (auto i : {3, 6, 7, 8, 9})
        domain.q[i] = {0, 2};
    for (auto i : {4, 5}) {
        domain.q[i] = {-.08, .08};
        domain.v[i] = {-1, 1};
    }
    domain.v[2] = {-1.5, 1.5};
    for (auto i : {3, 6, 7, 8, 9})
        domain.v[i] = {-2, 2};
    for (std::size_t i = 0; i < 4; ++i) {
        domain.lM[i] = prototypeRange(wheelDomainJson, "lM");
        domain.ldotMps[i] = prototypeRange(wheelDomainJson, "ldotMps");
        domain.springCompressionM[i] = prototypeRange(wheelDomainJson, "springCompressionM");
        domain.radialCompressionM[i] = prototypeRange(wheelDomainJson, "radialCompressionM");
        domain.currentRadiusM[i] = prototypeRange(wheelDomainJson, "currentRadiusM");
        domain.normalLoadN[i] = prototypeRange(wheelDomainJson, "normalLoadN");
        domain.spinRelativeRadS[i] = prototypeRange(wheelDomainJson, "spinRelativeRadS");
    }
    domain.steerRad = prototypeRange(domainJson, "steerRad");
    domain.steerRateRadS = prototypeRange(domainJson, "steerRateRadS");
    domain.steerAccelerationRadS2 = prototypeRange(domainJson, "steerAccelerationRadS2");
    domain.roadHeightM = prototypeRange(domainJson, "roadHeightM");
    domain.roadRateMps = prototypeRange(domainJson, "roadRateMps");
    domain.roadTangentVelocityMps = prototypeRange(domainJson, "roadTangentVelocityMps");
    domain.driveTorqueNm = prototypeRange(domainJson, "driveTorqueNm");
    domain.brakeMagnitudeNm = prototypeRange(domainJson, "brakeMagnitudeNm");
    domain.aeroForceComponentN = prototypeRange(domainJson, "aeroForceComponentN");
    domain.aeroMomentComponentNm = prototypeRange(domainJson, "aeroMomentComponentNm");
    mechanical.domain = std::move(domain);

    const auto& solverJson = config.at("solver");
    prototypeKeys(solverJson,
                  {"relativeTolerance", "positionAbsoluteToleranceM", "angleAbsoluteToleranceRad",
                   "linearVelocityAbsoluteToleranceMps", "angularVelocityAbsoluteToleranceRadS",
                   "workAbsoluteToleranceJ", "initialInternalStepS", "maxInternalStepS",
                   "safetyFactor", "minimumFactor", "maximumFactor", "maxTrials",
                   "maxConsecutiveRejected", "resolutionDivisor", "rateTimeScaleS",
                   "rateCoordinateScaleM", "rateCoordinateScaleRad",
                   "rateLinearVelocityScaleMps", "rateAngularVelocityScaleRadS",
                   "eventSpinToleranceRadS", "eventTimeToleranceS", "eventMaxIterations",
                   "scratchLimitBytes", "trialLimitBytes"});
    component_suspension::FullDP54Settings solver;
    solver.integratorContract = component_suspension::integratorContract;
    solver.source =
        prototypeSource(baseSourceRecord, "1", "B/W", "quantity_definition", domainVersion);
    solver.relativeTolerance = prototypeNumber(solverJson, "relativeTolerance");
    solver.positionAbsoluteToleranceM = prototypeNumber(solverJson, "positionAbsoluteToleranceM");
    solver.angleAbsoluteToleranceRad = prototypeNumber(solverJson, "angleAbsoluteToleranceRad");
    solver.linearVelocityAbsoluteToleranceMps =
        prototypeNumber(solverJson, "linearVelocityAbsoluteToleranceMps");
    solver.angularVelocityAbsoluteToleranceRadS =
        prototypeNumber(solverJson, "angularVelocityAbsoluteToleranceRadS");
    solver.workAbsoluteToleranceJ = prototypeNumber(solverJson, "workAbsoluteToleranceJ");
    solver.initialInternalStepS = prototypeNumber(solverJson, "initialInternalStepS");
    solver.maxInternalStepS = prototypeNumber(solverJson, "maxInternalStepS");
    solver.safetyFactor = prototypeNumber(solverJson, "safetyFactor");
    solver.minimumFactor = prototypeNumber(solverJson, "minimumFactor");
    solver.maximumFactor = prototypeNumber(solverJson, "maximumFactor");
    solver.maxTrials = prototypeUnsigned(solverJson, "maxTrials");
    solver.maxConsecutiveRejected = prototypeUnsigned(solverJson, "maxConsecutiveRejected");
    solver.resolutionDivisor = prototypeUnsigned(solverJson, "resolutionDivisor");
    solver.rateTimeScaleS = prototypeNumber(solverJson, "rateTimeScaleS");
    solver.rateCoordinateScaleM = prototypeNumber(solverJson, "rateCoordinateScaleM");
    solver.rateCoordinateScaleRad = prototypeNumber(solverJson, "rateCoordinateScaleRad");
    solver.rateLinearVelocityScaleMps = prototypeNumber(solverJson, "rateLinearVelocityScaleMps");
    solver.rateAngularVelocityScaleRadS =
        prototypeNumber(solverJson, "rateAngularVelocityScaleRadS");
    solver.eventSpinToleranceRadS = prototypeNumber(solverJson, "eventSpinToleranceRadS");
    solver.eventTimeToleranceS = prototypeNumber(solverJson, "eventTimeToleranceS");
    solver.eventMaxIterations = prototypeUnsigned(solverJson, "eventMaxIterations");
    solver.scratchLimitBytes = prototypeSize(solverJson, "scratchLimitBytes");
    solver.trialLimitBytes = prototypeSize(solverJson, "trialLimitBytes");
    mechanical.solver = std::move(solver);

    const auto& programJson = config.at("program");
    prototypeKeys(programJson, {"timeS", "wheel"});
    const auto programTime = prototypeRange(programJson, "timeS");
    const auto& programWheelJson = programJson.at("wheel");
    prototypeKeys(programWheelJson,
                  {"steerRad", "driveTorqueNm", "brakeMagnitudeNm", "roadHeightM",
                   "roadTangentVelocityWorldMps"});
    const double programSteer = prototypeNumber(programWheelJson, "steerRad");
    const double programDrive = prototypeNumber(programWheelJson, "driveTorqueNm");
    const double programBrake = prototypeNumber(programWheelJson, "brakeMagnitudeNm");
    const double programRoadHeight = prototypeNumber(programWheelJson, "roadHeightM");
    const auto programRoadVelocity =
        prototypeNumbers(programWheelJson.at("roadTangentVelocityWorldMps"), 2);
    component_suspension::FullProgram program;
    program.version = component_suspension::programContract;
    program.source =
        prototypeSource(baseSourceRecord, "1", "B/W", "quantity_definition", domainVersion);
    program.timeS = programTime;
    program.aero.mode = component_suspension::AeroMode::Disabled;
    program.quantitySources["timeS.lo"] =
        prototypeSource(baseSourceRecord, "s", "W", "quantity_definition", domainVersion);
    program.quantitySources["timeS.hi"] = program.quantitySources.at("timeS.lo");
    const auto addSource = [&](const std::string& path, const std::string& unit,
                               const std::string& frame) {
        program.quantitySources[path] =
            prototypeSource(baseSourceRecord, unit, frame, "quantity_definition", domainVersion);
    };
    for (std::size_t i = 0; i < 4; ++i) {
        auto& wheel = program.wheels[i];
        wheel.steerRad = prototypeConstant(programSteer);
        wheel.driveTorqueNm = prototypeConstant(programDrive);
        wheel.brakeMagnitudeNm = prototypeConstant(programBrake);
        wheel.roadHeightM = prototypeConstant(programRoadHeight);
        wheel.roadTangentVelocityWorldMps = {prototypeConstant(programRoadVelocity[0]),
                                             prototypeConstant(programRoadVelocity[1])};
        const auto prefix = "wheels[" + std::to_string(i) + "].";
        addSource(prefix + "steerRad.constant", "rad", "B");
        addSource(prefix + "driveTorqueNm.constant", "N*m", "B");
        addSource(prefix + "brakeMagnitudeNm.constant", "N*m", "B");
        addSource(prefix + "roadHeightM.constant", "m", "W");
        addSource(prefix + "roadTangentVelocityWorldMps[0].constant", "m/s", "W");
        addSource(prefix + "roadTangentVelocityWorldMps[1].constant", "m/s", "W");
    }
    mechanical.program = std::move(program);

    const auto& initialJson = config.at("initial");
    prototypeKeys(initialJson,
                  {"timeS", "excitationScaleJ", "longitudinalSpeedMps", "pitchRateRadS",
                   "wheelSpinRelativeRadS"});
    const auto wheelSpin = prototypeNumbers(initialJson.at("wheelSpinRelativeRadS"), 4);
    component_suspension::FullInitial initial;
    initial.mode = component_suspension::InitialMode::CheckedDynamic;
    initial.timeS =
        prototypeParameter(prototypeNumber(initialJson, "timeS"),
                           prototypeSource(baseSourceRecord, "s", "W", "initial_state",
                                           domainVersion));
    initial.excitationScaleJ =
        prototypeParameter(prototypeNumber(initialJson, "excitationScaleJ"),
                           prototypeSource(baseSourceRecord, "J", "W", "initial_state",
                                           domainVersion));
    for (std::size_t i = 0; i < 14; ++i) {
        const bool length = i < 2 || i == 3 || (i >= 6 && i < 10);
        double q = 0, v = 0;
        if (i < 2)
            q = assembly.total().cgM[i];
        if (i == 3)
            q = assembly.groups()[0].cgM[2];
        if (i >= 6 && i < 10)
            q = assembly.groups()[i - 5].cgM[2];
        if (i == 0)
            v = prototypeNumber(initialJson, "longitudinalSpeedMps");
        if (i == 5)
            v = prototypeNumber(initialJson, "pitchRateRadS");
        if (i >= 10)
            v = wheelSpin[i - 10];
        initial.q[i] =
            prototypeParameter(q, prototypeSource(baseSourceRecord, length ? "m" : "rad",
                                                  "W", "initial_state", domainVersion));
        initial.v[i] =
            prototypeParameter(v, prototypeSource(baseSourceRecord, length ? "m/s" : "rad/s",
                                                  "W", "initial_state", domainVersion));
    }

    const auto& powertrainJson = config.at("powertrain");
    prototypeKeys(powertrainJson,
                  {"id", "version", "sourceBytes", "map", "port", "transmission",
                   "requestedTorqueNm", "speedGainNmPerRadS", "referenceSpeedRadS",
                   "sourceLossMultiplier", "mode", "allowDcReturn"},
                  {"kind", "fixedVoltageV", "dcBoundaryPowerW", "voltageV"});
    const bool batteryRequested = config.object.contains("battery");
    const bool eduKindPresent = powertrainJson.object.contains("kind");
    std::string powertrainKind = "ice-fuel-rate";
    if (eduKindPresent)
        powertrainKind = prototypeString(powertrainJson, "kind");
    if (powertrainKind != "ice-fuel-rate" && powertrainKind != "edu-dc-power")
        throw std::invalid_argument("prototype config: unknown powertrain kind");
    if (batteryRequested && powertrainKind != "edu-dc-power")
        throw std::invalid_argument(
            "prototype config: battery requires an explicit edu-dc-power map so the same-stage DC current/power port exists");
    const bool edu = powertrainKind == "edu-dc-power";
    if (!edu)
        for (const char* key : {"fixedVoltageV", "dcBoundaryPowerW", "voltageV"})
            if (powertrainJson.object.contains(key))
                throw std::invalid_argument(std::string("prototype config: ") + key +
                                            " applies only to an edu-dc-power port");
    const auto& mapJson = powertrainJson.at("map");
    prototypeKeys(mapJson,
                  {"speedAxisRadS", "torqueAxisNm", "values", "validCells", "positiveLimit",
                   "includedLossIds", "efficiencyNormalization"});
    const auto& portJson = powertrainJson.at("port");
    prototypeKeys(portJson,
                  {"stationId", "housingId", "positiveAxisDefinition", "torqueMeaning"});
    prototype::PowerMapDefinition map;
    map.id = prototypeString(powertrainJson, "id") + "-map";
    map.version = prototypeString(powertrainJson, "version");
    map.kind = edu ? prototype::PowerMapKind::EduDcPower : prototype::PowerMapKind::IceFuelRate;
    map.sourceBytes = prototypeString(powertrainJson, "sourceBytes");
    map.source =
        prototypeSource(baseSourceRecord, edu ? "rad/s;N*m;W" : "rad/s;N*m;kg/s", "shaft-relative",
                        prototypeString(portJson, "stationId"), baseSourceRecord.domainReference, 3);
    map.source.sourceHash = common::sha256(map.sourceBytes);
    map.port = {prototypeString(portJson, "stationId"),
                prototypeString(portJson, "housingId"),
                prototypeString(portJson, "positiveAxisDefinition"),
                "relative_to_named_housing",
                prototypeString(portJson, "torqueMeaning")};
    map.speedAxisRadS = prototypeNumbers(mapJson.at("speedAxisRadS"));
    map.torqueAxisNm = prototypeNumbers(mapJson.at("torqueAxisNm"));
    if (mapJson.at("values").kind != J::Kind::Array)
        throw std::invalid_argument("prototype config: powertrain values must be an array");
    for (const auto& value : mapJson.at("values").array) {
        if (value.kind == J::Kind::Null)
            map.values.emplace_back();
        else
            map.values.emplace_back(value.real());
    }
    map.validCells = prototypeBooleans(mapJson.at("validCells"));
    const auto& limitJson = mapJson.at("positiveLimit");
    prototypeKeys(limitJson, {"speedRadS", "torqueNm"});
    map.positiveLimit = {prototypeNumbers(limitJson.at("speedRadS")),
                         prototypeNumbers(limitJson.at("torqueNm"))};
    if (mapJson.at("includedLossIds").kind != J::Kind::Array)
        throw std::invalid_argument("prototype config: includedLossIds must be an array");
    for (const auto& loss : mapJson.at("includedLossIds").array)
        map.includedLossIds.push_back(loss.str());
    map.efficiencyNormalization = prototypeNumber(mapJson, "efficiencyNormalization");
    std::optional<double> fixedVoltage;
    if (edu) {
        fixedVoltage = prototypeNumber(powertrainJson, "fixedVoltageV");
        prototypePositive(*fixedVoltage, "powertrain.fixedVoltageV");
        map.fixedVoltageV = fixedVoltage;
        if (map.includedLossIds.empty())
            throw std::invalid_argument(
                "prototype config: edu-dc-power requires declared current-path loss ids");
    }

    prototype::PowertrainDefinition powertrain;
    powertrain.id = prototypeString(powertrainJson, "id");
    powertrain.version = prototypeString(powertrainJson, "version");
    powertrain.source =
        prototypeSource(baseSourceRecord, "1", "B", "quantity_definition", domainVersion);
    powertrain.map = std::make_shared<const prototype::PowerMap>(std::move(map));
    const auto& transmissionJson = powertrainJson.at("transmission");
    prototypeKeys(transmissionJson,
                  {"ratio", "forwardEfficiency", "wheelShares", "lossId"});
    const auto shares = prototypeNumbers(transmissionJson.at("wheelShares"), 4);
    powertrain.transmission = {"equivalent-massless-fixed-share-1",
                               prototypeNumber(transmissionJson, "ratio"),
                               prototypeNumber(transmissionJson, "forwardEfficiency"),
                               {shares[0], shares[1], shares[2], shares[3]},
                               prototypeString(transmissionJson, "lossId")};
    const auto& torqueJson = powertrainJson.at("requestedTorqueNm");
    prototypeKeys(torqueJson, {"timeS", "values"});
    powertrain.requestedTorqueNm = {prototypeNumbers(torqueJson.at("timeS")),
                                    prototypeNumbers(torqueJson.at("values"))};
    powertrain.speedGainNmPerRadS = prototypeNumber(powertrainJson, "speedGainNmPerRadS");
    powertrain.referenceSpeedRadS = prototypeNumber(powertrainJson, "referenceSpeedRadS");
    powertrain.sourceLossMultiplier = prototypeNumber(powertrainJson, "sourceLossMultiplier");
    if (prototypeString(powertrainJson, "mode") != "lookup")
        throw std::invalid_argument("prototype config: only explicit lookup mode is supported");
    powertrain.mode = prototype::SourceMode::Lookup;
    powertrain.allowDcReturn = powertrainJson.at("allowDcReturn").bit();
    if (edu) {
        auto boundary = prototypeRange(powertrainJson, "dcBoundaryPowerW");
        prototypeFiniteClosed(boundary, "powertrain.dcBoundaryPowerW", false);
        powertrain.dcBoundaryPowerW = boundary;
        auto voltageCurve = prototypeCurve(powertrainJson.at("voltageV"));
        if (voltageCurve.timeS.front() != powertrain.requestedTorqueNm.timeS.front() ||
            voltageCurve.timeS.back() != powertrain.requestedTorqueNm.timeS.back())
            throw std::invalid_argument(
                "prototype config: voltageV must share the requested torque time interval");
        for (double sample : voltageCurve.values)
            if (sample != *fixedVoltage)
                throw std::invalid_argument(
                    "prototype config: fixed-voltage map requires voltageV to stay equal to fixedVoltageV");
        powertrain.voltageV = std::move(voltageCurve);
        if (batteryRequested && powertrain.allowDcReturn)
            throw std::invalid_argument(
                "prototype config: the DC port does not admit battery regeneration; allowDcReturn must be false");
    }
    mechanical.stagePorts =
        std::make_shared<const prototype::StagePortSet>(
            std::vector<std::shared_ptr<const prototype::StagePortProvider>>{
                std::make_shared<const prototype::PowertrainStagePort>(std::move(powertrain))});

    app::PrototypeSessionDefinition session{std::move(declaration), std::move(mechanical),
                                            std::move(initial), stepS, endTimeS};
    prototypeAttachJoint(config, session);
    return session;
}

std::size_t prototypeRecordingCapacity(const app::PrototypeSessionDefinition& definition) {
    const auto count = std::ceil(definition.endTimeS / definition.stepS);
    if (!std::isfinite(count) || count < 1 ||
        count > static_cast<double>(common::replayRowLimit - 1))
        throw std::invalid_argument("prototype config: accepted-step count exceeds the recording limit");
    return static_cast<std::size_t>(count) + 1;
}

void prototypeFinish(app::PrototypeInteractiveSession& session) {
    session.start();
    while (session.state().phase != app::PrototypeSessionPhase::Completed)
        session.step();
    session.complete();
}

bool prototypePathPresent(const fs::path& path) {
    std::error_code error;
    const auto status = fs::symlink_status(path, error);
    if (error && error != std::errc::no_such_file_or_directory &&
        error != std::errc::not_a_directory)
        throw fs::filesystem_error("Cannot inspect prototype artifact", path, error);
    return status.type() != fs::file_type::not_found && status.type() != fs::file_type::none;
}

void prototypeWriteFile(const fs::path& path, std::string_view bytes) {
    std::ofstream stream;
    stream.exceptions(std::ios::failbit | std::ios::badbit);
    stream.open(path, std::ios::binary | std::ios::trunc);
    stream.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    stream.flush();
    stream.close();
}

std::string prototypeRunManifest(std::string_view sessionManifest,
                                 std::string_view configBytes,
                                 std::string_view definitionBytes) {
    auto manifest = dynamic_io::parse(sessionManifest);
    manifest.object["manifest_schema"] = J::string(std::string(prototypeRunManifestSchema));
    manifest.object["prototype_config"] = J::string(std::string(configBytes));
    manifest.object["prototype_definition"] = J::string(std::string(definitionBytes));
    manifest.object["prototype_config_sha256"] = J::string(common::sha256(configBytes));
    manifest.object["prototype_definition_sha256"] =
        J::string(common::sha256(definitionBytes));
    return dynamic_io::compact(manifest) + "\n";
}

void prototypePublish(app::PrototypeInteractiveSession& session, const fs::path& output,
                      std::string_view configBytes, std::string_view definitionBytes) {
    const auto finalCsv = fs::absolute(output).lexically_normal();
    if (!finalCsv.has_filename())
        throw std::invalid_argument("prototype output requires a filename");
    const auto finalManifest = app::prototypeManifestPathFor(finalCsv);
    if (prototypePathPresent(finalCsv) || prototypePathPresent(finalManifest))
        throw std::runtime_error("refusing to replace an existing prototype artifact");

    common::ScratchDirectory staging(finalCsv.parent_path());
    const auto filename = common::pathUtf8(finalCsv.filename());
    const auto stagedCsv = staging.file(filename);
    const auto stagedManifest = staging.file(filename + ".manifest.json");
    (void)app::exportPrototypeCompleted(session, stagedCsv);
    prototypeWriteFile(stagedManifest,
                       prototypeRunManifest(
                           common::readFileBounded(stagedManifest, common::metadataByteLimit),
                           configBytes, definitionBytes));

    bool publishedCsv = false;
    try {
        fs::create_hard_link(stagedCsv, finalCsv);
        publishedCsv = true;
        fs::create_hard_link(stagedManifest, finalManifest);
    } catch (...) {
        if (publishedCsv) {
            std::error_code ignored;
            fs::remove(finalCsv, ignored);
        }
        throw;
    }
}

struct PrototypeReplayResult {
    bool passed{};
    std::uint64_t rows{};
    double maxNormalizedDifference{};
    bool hashMatches{}, structureMatches{};
};

PrototypeReplayResult replayPrototype(const fs::path& manifestPath) {
    try {
        const auto manifest = dynamic_io::parse(
            common::readFileBounded(manifestPath, common::metadataByteLimit));
        prototypeKeys(manifest,
                      {"manifest_schema", "csv_schema", "backend", "integrator",
                       "configuration_sha256", "configuration_canonical_hex", "capability_sha256",
                       "source_sha256", "mechanical_configuration_sha256",
                       "electrical_configuration_sha256", "thermal_configuration_sha256",
                       "initial_snapshot_sha256", "parameter_provenance", "seed",
                       "execution_status", "recording_status", "recording_policy",
                       "scientific_validation", "scientific_acceptance", "solver_threads",
                       "step_s", "end_time_s", "csv_file", "csv_bytes", "csv_rows",
                       "csv_sha256", "accepted_steps", "prototype_config",
                       "prototype_definition", "prototype_config_sha256",
                       "prototype_definition_sha256"});
        if (prototypeString(manifest, "manifest_schema") != prototypeRunManifestSchema)
            throw std::runtime_error("unsupported prototype manifest schema");
        const auto configBytes = prototypeString(manifest, "prototype_config");
        const auto definitionBytes = prototypeString(manifest, "prototype_definition");
        if (common::sha256(configBytes) != prototypeString(manifest, "prototype_config_sha256") ||
            common::sha256(definitionBytes) !=
                prototypeString(manifest, "prototype_definition_sha256"))
            throw std::runtime_error("prototype manifest embedded input hash mismatch");
        const auto config = dynamic_io::parse(configBytes);
        auto definition = prototypeSession(config, definitionBytes);
        const auto expectedRows = manifest.at("csv_rows").uint64();
        if (expectedRows == 0 || expectedRows > common::replayRowLimit + 1)
            throw std::runtime_error("prototype manifest row count outside the replay limit");
        const auto csvName = common::utf8Path(prototypeString(manifest, "csv_file"));
        if (csvName.empty() || csvName.has_parent_path())
            throw std::runtime_error("prototype manifest CSV must be a bare filename");
        const auto csvPath = manifestPath.parent_path() / csvName;
        const auto csvBytes = common::readFileBounded(csvPath, common::tableByteLimit);

        app::PrototypeInteractiveSession session(
            app::preparePrototype(std::move(definition)),
            static_cast<std::size_t>(expectedRows));
        prototypeFinish(session);
        const auto& journal = session.journal();
        const auto recomputed = journal.bytes();
        PrototypeReplayResult result;
        result.rows = journal.samples().size();
        result.hashMatches =
            common::sha256(csvBytes) == prototypeString(manifest, "csv_sha256");
        result.structureMatches =
            manifest.at("csv_bytes").uint64() == csvBytes.size() &&
            expectedRows == result.rows &&
            prototypeString(manifest, "configuration_sha256") ==
                session.identity().canonicalSha256 &&
            prototypeString(manifest, "capability_sha256") ==
                session.identity().capabilitySha256 &&
            prototypeString(manifest, "source_sha256") ==
                session.identity().sourceSha256 &&
            prototypeString(manifest, "mechanical_configuration_sha256") ==
                session.identity().mechanicalSha256 &&
            prototypeString(manifest, "electrical_configuration_sha256") ==
                session.identity().electricalSha256 &&
            prototypeString(manifest, "thermal_configuration_sha256") ==
                session.identity().thermalSha256 &&
            prototypeString(manifest, "initial_snapshot_sha256") ==
                session.identity().initialSnapshotSha256 &&
            manifest.at("step_s").real() == session.identity().stepS &&
            manifest.at("end_time_s").real() == session.identity().endTimeS &&
            recomputed == csvBytes;
        const auto& accepted = manifest.at("accepted_steps");
        if (accepted.kind != J::Kind::Array || accepted.array.size() + 1 != result.rows)
            result.structureMatches = false;
        else
            for (std::size_t i = 0; i < accepted.array.size(); ++i) {
                const auto& step = accepted.array[i];
                prototypeKeys(step, {"accepted_step", "time_s", "snapshot_sha256"});
                if (step.at("accepted_step").uint64() != i + 1 ||
                    step.at("time_s").real() != journal.samples()[i + 1]->timeS() ||
                    prototypeString(step, "snapshot_sha256") !=
                        journal.samples()[i + 1]->sha256())
                    result.structureMatches = false;
            }
        result.passed = result.hashMatches && result.structureMatches;
        result.maxNormalizedDifference = result.passed ? 0 : 1;
        return result;
    } catch (const std::exception& error) {
        throw std::runtime_error("prototype replay manifest: " + std::string(error.what()));
    }
}

bool isPrototypeRunManifest(const fs::path& path) {
    std::string schema;
    try {
        const auto manifest = dynamic_io::parse(
            common::readFileBounded(path, common::metadataByteLimit));
        auto found = manifest.object.find("manifest_schema");
        if (found != manifest.object.end() && found->second.kind == J::Kind::String)
            schema = found->second.str();
    } catch (...) {
        return false;
    }
    if (schema == prototypeRunManifestSchema)
        return true;
    if (schema.starts_with("prototype-"))
        throw std::runtime_error("unsupported prototype manifest schema: " + schema);
    return false;
}

void runPrototypeCli(const fs::path& configPath, const fs::path& output,
                     const fs::path& wheelOutput = {}, std::optional<std::size_t> wheelSample = {}) {
    const auto finalCsv = output.empty() ? fs::path{} : fs::absolute(output).lexically_normal();
    const auto finalManifest = app::prototypeManifestPathFor(finalCsv);
    if (!output.empty() && (prototypePathPresent(finalCsv) || prototypePathPresent(finalManifest)))
        throw std::runtime_error("refusing to replace an existing prototype artifact");
    if (!wheelOutput.empty() && prototypePathPresent(wheelOutput))
        throw std::runtime_error("refusing to replace existing wheel display directory");

    const auto configuration = readPrototypeConfiguration(configPath);
    auto definition = prototypeSession(configuration.json, configuration.definitionBytes);
    const auto capacity = prototypeRecordingCapacity(definition);
    app::PrototypeInteractiveSession session(app::preparePrototype(std::move(definition)),
                                             capacity);
    prototypeFinish(session);
    if (!wheelOutput.empty())
        app::exportGuidedWheelTravel(session, wheelOutput, wheelSample);
    else
        prototypePublish(session, finalCsv, configuration.configBytes,
                         configuration.definitionBytes);

    const auto acceptedSteps = session.state().snapshot->acceptedSteps();
    const auto utf8 = (wheelOutput.empty() ? finalCsv : fs::absolute(wheelOutput)).u8string();
    std::cout << "Completed prototype model (scientific validation: UNVALIDATED; "
                 "scientific_acceptance=EXCLUDED); accepted_steps="
              << acceptedSteps << "; output=" << std::string(utf8.begin(), utf8.end())
              << (wheelOutput.empty() ? " (+ .manifest.json)\n" : " (wheel-travel.obj + wheel-travel.json)\n");
}

void applyJsonPatch(J& target, const J& patch) {
    if (patch.kind != J::Kind::Object) {
        target = patch;
        return;
    }
    for (const auto& [key, value] : patch.object) {
        const auto existing = target.object.find(key);
        if (existing != target.object.end() && existing->second.kind == J::Kind::Object &&
            value.kind == J::Kind::Object)
            applyJsonPatch(existing->second, value);
        else
            target.object[key] = value;
    }
}

std::string zeroPadded(std::size_t value) {
    auto text = std::to_string(value);
    while (text.size() < 4)
        text.insert(text.begin(), '0');
    return text;
}

void writePrototypeStudyCaseConfig(const fs::path& path, const J& config) {
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(path, std::ios::binary | std::ios::trunc);
    output << dynamic_io::compact(config) << '\n';
}

void writePrototypeStudyIndex(
    const fs::path& path,
    const std::map<std::string, std::string, std::less<>>& index) {
    std::ofstream output;
    output.exceptions(std::ios::failbit | std::ios::badbit);
    output.open(path, std::ios::binary | std::ios::trunc);
    output << "case_index,case_id,prototype_config,prototype_csv,prototype_manifest\n";
    for (const auto& row : index)
        output << row.second << '\n';
}

void runStudyCli(const fs::path& studyPath, const fs::path& outputDir) {
    if (fs::exists(outputDir))
        throw std::runtime_error("refusing to replace an existing study output directory");

    const auto studyBytes = common::readFileBounded(studyPath, common::metadataByteLimit);
    const auto studyJson = dynamic_io::parse(studyBytes);
    dynamic_io::keys(studyJson,
                     {"schema", "prototypeConfig", "matrix", "charge", "limits", "seed"});
    if (prototypeString(studyJson, "schema") != prototypeStudyCliSchema)
        throw std::invalid_argument("prototype study: unsupported schema");

    auto prototypeConfigPath =
        common::utf8Path(prototypeString(studyJson, "prototypeConfig"));
    if (prototypeConfigPath.is_relative())
        prototypeConfigPath = studyPath.parent_path() / prototypeConfigPath;
    prototypeConfigPath = prototypeConfigPath.lexically_normal();
    const auto configuration = readPrototypeConfiguration(prototypeConfigPath);
    auto definitionPath =
        common::utf8Path(prototypeString(configuration.json, "definitionPath"));
    if (definitionPath.is_relative())
        definitionPath = prototypeConfigPath.parent_path() / definitionPath;
    definitionPath = fs::absolute(definitionPath).lexically_normal();

    struct StudyEntry {
        std::string id;
        J patch;
    };
    auto studyEntries = [&](const std::string& key) {
        const auto& entries = studyJson.at("matrix").at(key);
        if (entries.kind != J::Kind::Array || entries.array.empty())
            throw std::invalid_argument(
                "prototype study: matrix." + key + " must be a nonempty array");
        std::vector<StudyEntry> result;
        result.reserve(entries.array.size());
        for (std::size_t i = 0; i < entries.array.size(); ++i) {
            prototypeKeys(entries.array[i], {"id"}, {"patch"});
            result.push_back({prototypeString(entries.array[i], "id"),
                              entries.array[i].object.contains("patch")
                                  ? entries.array[i].object.at("patch")
                                  : J{}});
        }
        return result;
    };
    const auto candidates = studyEntries("candidates");
    const auto scenarios = studyEntries("scenarios");
    const auto samples = studyEntries("samples");

    prototype::StudyMatrix matrix;
    for (const auto& value : candidates)
        matrix.candidates.push_back({value.id});
    for (const auto& value : scenarios)
        matrix.scenarios.push_back({value.id});
    for (const auto& value : samples)
        matrix.samples.push_back({value.id});

    prototype::StudyCharge charge;
    const auto& chargeJson = studyJson.at("charge");
    prototypeKeys(chargeJson, {"evaluations", "modelCalls", "diskBytes", "wallTimeMilliseconds"});
    charge.evaluations = chargeJson.at("evaluations").uint64();
    charge.modelCalls = chargeJson.at("modelCalls").uint64();
    charge.diskBytes = chargeJson.at("diskBytes").uint64();
    charge.wallTimeMilliseconds = chargeJson.at("wallTimeMilliseconds").uint64();

    prototype::StudyLimits limits;
    const auto& limitsJson = studyJson.at("limits");
    prototypeKeys(limitsJson,
                  {"evaluations", "modelCalls", "retries", "refinements", "diskBytes",
                   "wallTimeMilliseconds"});
    limits.evaluations = limitsJson.at("evaluations").uint64();
    limits.modelCalls = limitsJson.at("modelCalls").uint64();
    limits.retries = limitsJson.at("retries").uint64();
    limits.refinements = limitsJson.at("refinements").uint64();
    limits.diskBytes = limitsJson.at("diskBytes").uint64();
    limits.wallTimeMilliseconds = limitsJson.at("wallTimeMilliseconds").uint64();

    const auto seed = studyJson.at("seed").uint64();
    const prototype::PrototypeStudy study(matrix, charge, limits, seed);
    fs::create_directories(outputDir);
    std::map<std::string, std::pair<std::size_t, fs::path>, std::less<>> caseConfigs;
    std::map<std::string, fs::path, std::less<>> caseCsvPaths;
    for (std::size_t i = 0; i < study.cases().size(); ++i) {
        const auto& studyCase = study.cases()[i];
        const auto suffix = zeroPadded(i);
        const auto caseConfigPath =
            outputDir / ("case-" + suffix + ".prototype.json");
        const auto caseCsvPath = outputDir / ("case-" + suffix + ".csv");
        J caseConfig = configuration.json;
        applyJsonPatch(caseConfig, candidates[studyCase.candidateIndex].patch);
        applyJsonPatch(caseConfig, scenarios[studyCase.scenarioIndex].patch);
        applyJsonPatch(caseConfig, samples[studyCase.sampleIndex].patch);
        caseConfig.object["configurationId"] =
            J::string(prototypeString(configuration.json, "configurationId") +
                      "-case-" + suffix);
        caseConfig.object["definitionPath"] = J::string(common::pathUtf8(definitionPath));
        writePrototypeStudyCaseConfig(caseConfigPath, caseConfig);
        caseConfigs.emplace(studyCase.id, std::pair{i, caseConfigPath});
        caseCsvPaths.emplace(studyCase.id, caseCsvPath);
    }

    const prototype::StudyExecutor executor =
        [&](const prototype::StudyCase& studyCase, const prototype::StudyLaunch&,
            prototype::StudyCancellation&) {
            runPrototypeCli(caseConfigs.at(studyCase.id).second,
                            caseCsvPaths.at(studyCase.id));
            prototype::StudyAttemptResult result;
            result.constraints = {
                {"finite_run", prototype::ConstraintState::Pass, prototype::ConstraintExecution::Complete, prototype::ConstraintIssue::None, "", true, false, {}, {}}};
            return result;
        };
    prototype::StudyCancellation cancellation;
    const auto result = study.run(executor, cancellation);
    if (result.status != prototype::StudyRunStatus::Complete)
        throw std::runtime_error("prototype study did not complete all cases");

    std::map<std::string, std::string, std::less<>> index;
    const auto packagePath = [&](const fs::path& path) {
        const auto relative = fs::relative(path, outputDir).generic_u8string();
        return std::string(reinterpret_cast<const char*>(relative.data()),
                           relative.size());
    };
    for (const auto& record : result.checkpoint.cases) {
        const auto& paths = caseConfigs.at(record.studyCase.id);
        index.emplace(record.studyCase.id,
                      zeroPadded(paths.first) + "," + record.studyCase.id + "," +
                          packagePath(paths.second) + "," +
                          packagePath(caseCsvPaths.at(record.studyCase.id)) + "," +
                          packagePath(app::prototypeManifestPathFor(
                              caseCsvPaths.at(record.studyCase.id))));
    }
    writePrototypeStudyIndex(outputDir / "study-index.csv", index);

    prototype::PrototypeReportManifestInput package;
    package.studyId = study.id();
    package.seed = seed;
    package.artifacts.push_back({"study-index", "study_index",
                                 outputDir / "study-index.csv",
                                 prototype::PrototypeArtifactLicense::ProjectGenerated});
    for (const auto& record : result.checkpoint.cases) {
        const auto& paths = caseConfigs.at(record.studyCase.id);
        const auto suffix = zeroPadded(paths.first);
        const auto configId = "case-" + suffix + "-config";
        const auto csvId = "case-" + suffix + "-csv";
        const auto manifestId = "case-" + suffix + "-manifest";
        package.artifacts.push_back(
            {configId, "prototype_config", paths.second,
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.artifacts.push_back(
            {csvId, "prototype_csv", caseCsvPaths.at(record.studyCase.id),
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.artifacts.push_back(
            {manifestId, "prototype_run_manifest",
             app::prototypeManifestPathFor(caseCsvPaths.at(record.studyCase.id)),
             prototype::PrototypeArtifactLicense::ProjectGenerated});
        package.cases.push_back(
            {record.studyCase.id, record.studyCase.candidateId, record.studyCase.scenarioId, record.studyCase.sampleId, {configId, csvId, manifestId}});
    }
    prototype::writePrototypeReportManifest(outputDir / "study.manifest.json",
                                            package);
    std::cout << "Completed prototype study; scientific_acceptance=EXCLUDED; cases="
              << result.checkpoint.cases.size() << "; output_dir="
              << common::pathUtf8(outputDir)
              << "; manifest=" << common::pathUtf8(outputDir / "study.manifest.json")
              << '\n';
}
} // namespace

double cycleNumber(std::string_view text, std::string_view option) {
    if (!text.empty() && text.front() == '+') {
        text.remove_prefix(1);
        if (!text.empty() && (text.front() == '+' || text.front() == '-'))
            throw std::invalid_argument("Invalid numeric sign for " + std::string(option));
    }
    double value = 0;
    const auto parsed = std::from_chars(text.data(), text.data() + text.size(), value);
    if (parsed.ec != std::errc{} || parsed.ptr != text.data() + text.size() || !std::isfinite(value))
        throw std::invalid_argument("Invalid finite number for " + std::string(option));
    return value;
}

vehicle::cycle::RoadLoad cycleRoadLoad(std::string_view text, double mass) {
    const auto first = text.find(','), second = text.find(',', first == std::string_view::npos ? 0 : first + 1);
    if (first == std::string_view::npos || second == std::string_view::npos ||
        text.find(',', second + 1) != std::string_view::npos)
        throw std::invalid_argument("--road-load requires exactly A,B,C in SI");
    return {cycleNumber(text.substr(0, first), "--road-load A"),
            cycleNumber(text.substr(first + 1, second - first - 1), "--road-load B"),
            cycleNumber(text.substr(second + 1), "--road-load C"), mass};
}

template <class Character>
std::string asciiArgument(const Character* argument) {
    std::string result;
    for (; *argument; ++argument) {
        const auto value = static_cast<unsigned long>(*argument);
        if (value > 127)
            throw std::invalid_argument("Options and numeric values must be ASCII");
        result.push_back(static_cast<char>(value));
    }
    return result;
}

std::string assemblyPreview(const fs::path& path) {
    const auto bytes = common::readFileBounded(path, prototype_io::definitionByteLimit);
    const auto definition = prototype_io::importDefinition(bytes);
    auto experiment = prototype::makeAssemblyPreview(definition);
    const auto& c = experiment.config();
    const auto& cg = definition.assembly().total().cgM;
    const auto initial = experiment.snapshot();
    experiment.start();
    while (experiment.snapshot().motion.status == vehicle::RunStatus::Running)
        experiment.step();
    const auto result = experiment.snapshot();
    if (result.motion.status != vehicle::RunStatus::Completed)
        throw std::runtime_error("assembly preview did not complete");

    J report;
    report.object = {
        {"schema", J::string("assembly-mechanical-preview-1")},
        {"solver_version", J::string(vehicle::identity::extended.version)},
        {"scientific_validation", J::string("unvalidated")},
        {"definition_file_sha256", J::string(common::sha256(bytes))},
        {"definition_sha256", J::string(definition.configurationSha256())},
        {"assembly_sha256", J::string(definition.assembly().configurationSha256())},
        {"aerodynamics", J::string("disabled")},
        {"scenario_source", J::string("assumed")},
        {"powertrain", J::string(c.base.powertrain == vehicle::Powertrain::Electric ? "electric" : "combustion")},
        {"initial_speed_mps", J::number(c.base.initialSpeedMps)},
        {"throttle", J::number(c.base.throttle)},
        {"steer_angle_rad", J::number(c.steerAngleRad)},
        {"step_s", J::number(c.base.stepS)},
        {"mass_kg", J::number(c.base.massKg)},
        {"cg_body_m", J::list({J::number(cg[0]), J::number(cg[1]), J::number(cg[2])})},
        {"cg_height_m", J::number(c.cgHeightM)},
        {"yaw_inertia_kg_m2", J::number(c.lateralAssumed.yawInertiaKgM2)},
        {"front_axle_to_cg_m", J::number(c.lateralAssumed.frontAxleToCgM)},
        {"rear_axle_to_cg_m", J::number(c.lateralAssumed.rearAxleToCgM)},
        {"wheelbase_m", J::number(c.wheelbaseM)},
        {"front_track_m", J::number(c.frontTrackM)},
        {"rear_track_m", J::number(c.rearTrackM)},
        {"effective_radius_m", J::number(c.base.wheelRadiusM)},
        {"spin_inertia_per_axle_kg_m2", J::number(c.wheelInertiaKgM2)},
        {"front_static_fraction", J::number(c.frontStaticLoadFraction)},
        {"initial_front_normal_n", J::number(initial.axles[0].normalForceN)},
        {"initial_rear_normal_n", J::number(initial.axles[1].normalForceN)},
        {"time_s", J::number(result.motion.timeS)},
        {"speed_mps", J::number(result.motion.speedMps)},
        {"acceleration_mps2", J::number(result.motion.accelerationMps2)},
        {"torque_cut", J::flag(result.shiftPhase == vehicle::ShiftPhase::TorqueCut)},
        {"yaw_rate_rad_s", J::number(result.yawRateRadS)},
        {"front_normal_n", J::number(result.axles[0].normalForceN)},
        {"rear_normal_n", J::number(result.axles[1].normalForceN)}};
    return dynamic_io::compact(report);
}

template <class Character>
int run(int argc, Character** argv) {
    bool reportMode = false;
    try {
        // Scan the entire native argument sequence before help or any old
        // option parser can discard a conflicting new production intent.
        const auto is = [](const Character* value, std::string_view token) {
            std::size_t i = 0;
            while (value[i] && i < token.size() && value[i] == static_cast<Character>(token[i]))
                ++i;
            return i == token.size() && !value[i];
        };
        bool dynamicIntent = false, prototypeIntent = false, replayIntent = false,
             reportIntent = false, pairedIntent = false, studyIntent = false,
             prototypeReportIntent = false, prototypeBundleIntent = false;
        for (int i = 1; i < argc; ++i) {
            if (is(argv[i], "--assembly-preview")) {
                if (i != 1 || argc != 3 || !argv[2][0] || argv[2][0] == '-')
                    throw std::invalid_argument("Expected --assembly-preview definition.json only");
                std::cout << assemblyPreview(fs::path(argv[2])) << '\n';
                return 0;
            }
            dynamicIntent |= is(argv[i], "--dynamic-config") ||
                             (is(argv[i], "--model") && i + 1 < argc && is(argv[i + 1], "dynamic"));
            prototypeIntent |= is(argv[i], "--prototype-config") ||
                               (is(argv[i], "--model") && i + 1 < argc &&
                                is(argv[i + 1], "prototype"));
            replayIntent |= is(argv[i], "--replay");
            studyIntent |= is(argv[i], "--prototype-study");
            prototypeReportIntent |= is(argv[i], "--prototype-report");
            prototypeBundleIntent |= is(argv[i], "--prototype-bundle");
            reportIntent |= is(argv[i], "--report-a") || is(argv[i], "--report-b") || is(argv[i], "--report-html");
            pairedIntent |= is(argv[i], "--compare-dir") || is(argv[i], "--cda-a-m2") || is(argv[i], "--cda-b-m2") ||
                            is(argv[i], "--body-a") || is(argv[i], "--body-b");
        }
        if (prototypeReportIntent || prototypeBundleIntent) {
            reportMode = true;
            if (prototypeReportIntent && prototypeBundleIntent)
                throw std::invalid_argument(
                    "--prototype-report and --prototype-bundle are mutually exclusive");
            const std::string manifestOption =
                prototypeReportIntent ? "--prototype-report" : "--prototype-bundle";
            const std::string outputOption =
                prototypeReportIntent ? "--report-output" : "--output-dir";
            std::filesystem::path manifest, output;
            bool haveManifest = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != manifestOption && option != outputOption)
                    throw std::invalid_argument("Prototype package mode forbids option " +
                                                option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing prototype package value for " +
                                                option);
                if (option == manifestOption) {
                    if (haveManifest)
                        throw std::invalid_argument("Duplicate " + manifestOption);
                    haveManifest = true;
                    manifest = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate " + outputOption);
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!haveManifest || !haveOutput)
                throw std::invalid_argument(
                    "Prototype package requires " + manifestOption +
                    " path and " + outputOption + " path");
            if (prototypeReportIntent) {
                prototype::writePrototypeReport({manifest, output});
                std::cout << "Prototype report published after manifest and artifact "
                             "integrity checks; scientific_acceptance=EXCLUDED.\n";
            } else {
                prototype::writePrototypeReportBundle({manifest, output});
                std::cout << "Prototype report bundle published; "
                             "scientific_acceptance=EXCLUDED; replayable=integrity-bound.\n";
            }
            return 0;
        }
        if (studyIntent) {
            std::filesystem::path config, output;
            bool haveStudy = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--prototype-study" && option != "--output-dir")
                    throw std::invalid_argument("Prototype study forbids option " + option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing prototype study value for " + option);
                if (option == "--prototype-study") {
                    if (haveStudy)
                        throw std::invalid_argument("Duplicate --prototype-study");
                    haveStudy = true;
                    config = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --output-dir");
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!haveStudy || !haveOutput)
                throw std::invalid_argument(
                    "Prototype study requires --prototype-study path --output-dir NEW_DIR");
            runStudyCli(config, output);
            return 0;
        }
        if (prototypeIntent) {
            std::filesystem::path config, output, wheelOutput;
            std::optional<std::size_t> wheelSample;
            bool model = false, haveConfig = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--model" && option != "--prototype-config" && option != "--output" &&
                    option != "--prototype-wheel-travel-output" && option != "--prototype-wheel-travel-sample")
                    throw std::invalid_argument("Prototype run forbids option " + option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing prototype value for " + option);
                if (option == "--model") {
                    if (model || !is(argv[i], "prototype"))
                        throw std::invalid_argument("--model prototype required exactly once");
                    model = true;
                } else if (option == "--prototype-config") {
                    if (haveConfig)
                        throw std::invalid_argument("Duplicate --prototype-config");
                    haveConfig = true;
                    config = std::filesystem::path(argv[i]);
                } else if (option == "--prototype-wheel-travel-output") {
                    if (!wheelOutput.empty())
                        throw std::invalid_argument("Duplicate --prototype-wheel-travel-output");
                    wheelOutput = std::filesystem::path(argv[i]);
                } else if (option == "--prototype-wheel-travel-sample") {
                    if (wheelSample)
                        throw std::invalid_argument("Duplicate --prototype-wheel-travel-sample");
                    const auto value = asciiArgument(argv[i]);
                    std::size_t index{};
                    const auto parsed = std::from_chars(value.data(), value.data() + value.size(), index);
                    if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size())
                        throw std::invalid_argument("Wheel travel sample must be an unsigned accepted sample index");
                    wheelSample = index;
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --output");
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!model || !haveConfig || (haveOutput == !wheelOutput.empty()))
                throw std::invalid_argument(
                    "Prototype run requires --model prototype --prototype-config path and exactly one of --output new.csv or --prototype-wheel-travel-output NEW_DIR");
            if (wheelSample && wheelOutput.empty())
                throw std::invalid_argument("Wheel travel sample requires --prototype-wheel-travel-output");
            runPrototypeCli(config, output, wheelOutput, wheelSample);
            return 0;
        }
        if (pairedIntent) {
            vehicle::app::PairRequest request;
            vehicle::app::Options common;
            std::filesystem::path directory;
            std::set<std::string> seen;
            std::set<std::string> physicalFields;
            for (int i = 1; i < argc; ++i) {
                const auto key = asciiArgument(argv[i]);
                if (!seen.insert(key).second)
                    throw std::invalid_argument("Duplicate paired option " + key);
                const auto canonical = key == "--steer" ? "--steer-rad" : key == "--tire-pressure" ? "--tire-pressure-pa"
                                                                      : key == "--ambient"         ? "--ambient-k"
                                                                                                   : key;
                if (!physicalFields.insert(canonical).second ||
                    (key == "--ambient" && !physicalFields.insert("--road-temperature-k").second))
                    throw std::invalid_argument("Duplicate paired physical input or alias " + key);
                if (key == "--output" || key == "--replay" || key.starts_with("--report-") || key == "--perf-report" ||
                    key.starts_with("--cycle-") || key == "--road-load" || key == "--mass" || key == "--dynamic-config" ||
                    key == "--stop-after-steps" || key == "--aeromap" || key == "--aero-policy" || key == "--ride-height-m" ||
                    key == "--drag-area-m2" || key == "--help")
                    throw std::invalid_argument("Paired mode forbids " + key);
                if (++i >= argc || !*argv[i] || (argv[i][0] == static_cast<Character>('-') && argv[i][1] == static_cast<Character>('-')))
                    throw std::invalid_argument("Missing paired value for " + key);
                if (key == "--compare-dir")
                    directory = std::filesystem::path(argv[i]);
                else if (key == "--cda-a-m2")
                    request.dragAreaAM2 = cycleNumber(asciiArgument(argv[i]), key);
                else if (key == "--cda-b-m2")
                    request.dragAreaBM2 = cycleNumber(asciiArgument(argv[i]), key);
                else if (key == "--body-a")
                    request.bodyA = asciiArgument(argv[i]);
                else if (key == "--body-b")
                    request.bodyB = asciiArgument(argv[i]);
                else
                    common.emplace_back(key, asciiArgument(argv[i]));
            }
            if (directory.empty() || !seen.contains("--model") || !seen.contains("--cda-a-m2") || !seen.contains("--cda-b-m2"))
                throw std::invalid_argument("Paired run requires --compare-dir NEW_DIR --model legacy|extended --cda-a-m2 A --cda-b-m2 B");
            request.common = vehicle::app::parseOptions(common);
            vehicle::app::PairedExperiment pair(std::move(request));
            pair.start();
            while (pair.frame().status == vehicle::RunStatus::Running)
                pair.advance();
            if (pair.frame().status != vehicle::RunStatus::Completed)
                throw std::runtime_error(pair.frame().diagnostic);
            vehicle::app::exportPairBundle(pair, directory, "cli");
            std::cout << "Completed paired accepted-journal bundle; scientific_validation=unvalidated; t=" << pair.frame().a.timeS << " s\n";
            return 0;
        }
        if (reportIntent) {
            reportMode = true;
            vehicle::app::ExperimentReportRequest request;
            bool haveA = false, haveB = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--report-a" && option != "--report-b" && option != "--report-html")
                    throw std::invalid_argument("Report mode forbids option " + option);
                if (++i >= argc || !*argv[i] ||
                    (argv[i][0] == static_cast<Character>('-') && argv[i][1] == static_cast<Character>('-')))
                    throw std::invalid_argument("Missing report value for " + option + "; prefix dash-prefixed filenames with ./");
                const std::filesystem::path path(argv[i]);
                if (option == "--report-a") {
                    if (haveA)
                        throw std::invalid_argument("Duplicate --report-a");
                    haveA = true;
                    request.manifestA = path;
                } else if (option == "--report-b") {
                    if (haveB)
                        throw std::invalid_argument("Duplicate --report-b");
                    haveB = true;
                    request.manifestB = path;
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --report-html");
                    haveOutput = true;
                    request.outputHtml = path;
                }
            }
            if (!haveA || !haveOutput)
                throw std::invalid_argument("Report requires --report-a manifest [--report-b manifest] --report-html new.html");
            vehicle::app::writeExperimentReport(request);
            std::cout << "Offline record report written; integrity/display only; no recomputation or scientific validation performed.\n";
            return 0;
        }
        if (dynamicIntent) {
            std::filesystem::path config, output;
            bool model = false, haveConfig = false, haveOutput = false;
            for (int i = 1; i < argc; ++i) {
                const auto option = asciiArgument(argv[i]);
                if (option != "--model" && option != "--dynamic-config" && option != "--output")
                    throw std::invalid_argument("Dynamic intent forbids option " + option);
                if (++i >= argc || !*argv[i])
                    throw std::invalid_argument("Missing dynamic value for " + option);
                if (option == "--model") {
                    if (model || !is(argv[i], "dynamic"))
                        throw std::invalid_argument("--model dynamic required exactly once");
                    model = true;
                } else if (option == "--dynamic-config") {
                    if (haveConfig)
                        throw std::invalid_argument("Duplicate --dynamic-config");
                    haveConfig = true;
                    config = std::filesystem::path(argv[i]);
                } else {
                    if (haveOutput)
                        throw std::invalid_argument("Duplicate --output");
                    haveOutput = true;
                    output = std::filesystem::path(argv[i]);
                }
            }
            if (!model || !haveConfig || !haveOutput)
                throw std::invalid_argument("Dynamic run requires --model dynamic --dynamic-config path --output path");
            auto prepared = vehicle::app::prepareDynamic(config);
            const auto summary = vehicle::app::runDynamicToCsv(prepared, output);
            std::cout << "Completed dynamic recording; scientific_validation=unvalidated; t=" << summary.simulatedTimeS << '\n';
            return 0;
        }
        if (replayIntent) {
            if (argc != 3 || !is(argv[1], "--replay") || !*argv[2])
                throw std::invalid_argument("--replay requires exactly one manifest and no other options");
        }
        vehicle::app::Options options;
        std::filesystem::path output, replayManifest, perfReport, cycleFile;
        bool cycleMode = false, simulationOptions = false;
        std::optional<std::string> roadLoad;
        std::optional<double> mass;
        for (int i = 1; i < argc; ++i) {
            const std::string option = asciiArgument(argv[i]);
            if (option == "--help") {
                std::cout << "vehicle_cli --output file.csv [--powertrain electric|combustion] "
                             "[--model legacy|extended] [--duration seconds] [--throttle 0..1] [--brake 0..1] "
                             "[--initial-speed m/s] [--wind m/s] [--road-grade rise/run (-0.30..0.30)] [--ambient degC] [--payload kg] "
                             "[--altitude m] [--accessory W] [--tire-pressure kPa] [--road dry|wet|snow|ice] "
                             "[--steer deg] [--crosswind m/s] (extended lateral layer, assumed) "
                             "[--aeromap path --aero-policy scientific|exploratory --ride-height-m m] (extended only) "
                             "[--mass-kg kg] [--initial-engine-temperature-k K] [--initial-tire-temperature-k K] "
                             "[--ambient-k K] [--road-temperature-k K] [--tire-pressure-pa Pa] [--steer-rad rad] "
                             "[--step-s seconds] [--stop-after-steps N] "
                             "[--perf-report file.json]\n"
                             "  writes <output>.manifest.json next to the CSV\n"
                             "vehicle_cli --replay file.csv.manifest.json  (recompute and compare, max normalized "
                             "difference <= 1e-6)\n"
                             "vehicle_cli --cycle-energy cycle.txt --road-load A,B,C --mass kg\n"
                             "vehicle_cli --model dynamic --dynamic-config synthetic.json --output new.csv\n"
                             "vehicle_cli --assembly-preview definition.json  (assumed mechanical preview, no aero, JSON stdout)\n"
                             "vehicle_cli --model prototype --prototype-config prototype.json --output new.csv\n"
                             "vehicle_cli --model prototype --prototype-config prototype.json --prototype-wheel-travel-output NEW_DIR [--prototype-wheel-travel-sample INDEX]\n"
                             "  prototype.json may add battery, thermal and jointSolver; batteryTemperatureK is the fixed\n"
                             "  battery temperature only when battery is present and thermal is absent. Mechanical-only\n"
                             "  configs keep the guided mechanical integrator. Units, source and initial time are required\n"
                             "  on battery/thermal objects. scientific_acceptance=EXCLUDED\n"
                             "vehicle_cli --report-a A.csv.manifest.json [--report-b B.csv.manifest.json] --report-html new.html\n"
                             "vehicle_cli --prototype-report study.manifest.json --report-output new.html\n"
                             "vehicle_cli --prototype-bundle study.manifest.json --output-dir NEW_DIR\n"
                             "vehicle_cli --compare-dir NEW_DIR --model legacy|extended --cda-a-m2 A --cda-b-m2 B [--duration seconds] [--body-a coupe|fastback|track] [--body-b coupe|fastback|track]\n"
                             "  offline record display only; no recomputation or scientific validation; manifest1/2 only\n"
                             "  wheel-end energy, SI coefficients; no efficiency/regeneration/5-cycle adjustment;\n"
                             "  scientific_validation=unvalidated; cannot combine with simulation/replay options\n";
                return 0;
            }
            if (++i >= argc)
                throw std::invalid_argument("Missing value for " + option);
            if (option == "--cycle-energy") {
                if (cycleMode)
                    throw std::invalid_argument("Duplicate --cycle-energy");
                cycleMode = true;
                cycleFile = std::filesystem::path(argv[i]);
            } else if (option == "--road-load") {
                if (roadLoad)
                    throw std::invalid_argument("Duplicate --road-load");
                roadLoad = asciiArgument(argv[i]);
            } else if (option == "--mass") {
                if (mass)
                    throw std::invalid_argument("Duplicate --mass");
                mass = cycleNumber(asciiArgument(argv[i]), "--mass");
            } else {
                simulationOptions = true;
                if (option == "--output")
                    output = std::filesystem::path(argv[i]);
                else if (option == "--replay")
                    replayManifest = std::filesystem::path(argv[i]);
                else if (option == "--perf-report")
                    perfReport = std::filesystem::path(argv[i]);
                else if (option == "--aeromap") {
                    const auto path = std::filesystem::path(argv[i]).u8string();
                    options.emplace_back(option, std::string(path.begin(), path.end()));
                } else
                    options.emplace_back(option, asciiArgument(argv[i]));
            }
        }
        if (cycleMode || roadLoad || mass) {
            if (simulationOptions)
                throw std::invalid_argument("--cycle-energy is mutually exclusive with simulation/replay options");
            if (!cycleMode || cycleFile.empty() || !roadLoad || !mass)
                throw std::invalid_argument("--cycle-energy requires a file, --road-load A,B,C and --mass kg");
            const auto load = cycleRoadLoad(*roadLoad, *mass);
            if (load.equivalentMassKg <= 0)
                throw std::invalid_argument("--mass must be positive");
            const auto imported = vehicle::cycle::importCycle(cycleFile);
            const auto energy = vehicle::cycle::tractiveEnergy(imported.trace, load);
            std::cout << std::setprecision(17) << "cycle_sha256=" << imported.fileSha256
                      << "\nduration_s=" << energy.durationS << "\ndistance_m=" << energy.distanceM
                      << "\npositive_J=" << energy.positiveJ << "\nnegative_J=" << energy.negativeJ
                      << "\npositive_J_per_m=" << energy.positiveJPerM << "\nscientific_validation=unvalidated\n";
            return 0;
        }
        if (!replayManifest.empty()) {
            if (!output.empty() || !perfReport.empty() || !options.empty())
                throw std::invalid_argument("--replay takes no other options; the manifest is the frozen input");
            if (isPrototypeRunManifest(replayManifest)) {
                const auto result = replayPrototype(replayManifest);
                std::cout << "Prototype replay: hash_matches=" << result.hashMatches
                          << " structure_matches=" << result.structureMatches
                          << " rows=" << result.rows
                          << " max_normalized_difference="
                          << result.maxNormalizedDifference
                          << " tolerance=" << vehicle::app::replayTolerance
                          << (result.passed ? " -> REPRODUCED" : " -> MISMATCH")
                          << " (reproducibility only; scientific validation: UNVALIDATED; "
                             "scientific_acceptance=EXCLUDED)\n";
                return result.passed ? 0 : 1;
            }
            const auto result = vehicle::app::replay(replayManifest);
            std::cout << "Replay: hash_matches=" << result.hashMatches
                      << " structure_matches=" << result.structureMatches << " rows=" << result.rows
                      << " max_normalized_difference=" << result.maxNormalizedDifference
                      << (result.worstColumn.empty() ? "" : " (" + result.worstColumn + ")")
                      << " tolerance=" << vehicle::app::replayTolerance
                      << (result.passed ? " -> REPRODUCED" : " -> MISMATCH")
                      << " (reproducibility only; scientific validation: UNVALIDATED)\n";
            return result.passed ? 0 : 1;
        }
        const auto request = vehicle::app::parseOptions(options);
        if (output.empty())
            throw std::invalid_argument("--output is required");
        const auto wallStart = std::chrono::steady_clock::now();
        if (request.aeromap && request.aeromap->policy == "exploratory")
            std::cerr << "WARNING: explicit exploratory AeroMap " << request.aeromap->path
                      << "; provenance=" << request.aeromap->provenance
                      << "; clamping recorded, scientific_validation=unvalidated\n";
        const auto summary = vehicle::app::runToCsv(request, output);
        const double wallS = std::chrono::duration<double>(std::chrono::steady_clock::now() - wallStart).count();
        auto manifest = vehicle::app::describe(request, "cli");
        manifest.replayable = true;
        manifest.replayNote = "deterministic headless run from frozen options";
        vehicle::app::attachCsv(manifest, output);
        vehicle::app::writeManifest(manifest, vehicle::app::manifestPathFor(output));
        if (!perfReport.empty()) {
            // ACCEPTANCE section 3: simulated time / wall time over the whole
            // run loop, including per-step CSV recording (conservative).
            std::ofstream report;
            report.exceptions(std::ios::failbit | std::ios::badbit);
            report.open(perfReport, std::ios::out | std::ios::trunc);
            report << std::setprecision(17) << "{\n  \"model\": \"" << manifest.model << "\",\n  \"step_s\": "
                   << summary.stepS << ",\n  \"accepted_steps\": " << summary.acceptedSteps
                   << ",\n  \"simulated_time_s\": " << summary.simulatedTimeS << ",\n  \"wall_time_s\": " << wallS
                   << ",\n  \"realtime_ratio\": " << summary.simulatedTimeS / wallS
                   << ",\n  \"timed_scope\": \"run loop incl. per-step CSV write; excludes manifest hashing\"\n}\n";
            report.close();
        }
        const auto utf8 = output.u8string();
        std::cout << (manifest.executionStatus == "completed" ? "Completed " : "Recorded prefix of ")
                  << manifest.model << " model (scientific validation: UNVALIDATED); t="
                  << summary.simulatedTimeS << " s, speed=" << summary.finalSpeedMps
                  << " m/s; output=" << std::string(utf8.begin(), utf8.end()) << " (+ .manifest.json)\n";
        return 0;
    } catch (const vehicle::app::DynamicReplayError& error) {
        std::cerr << "Dynamic replay MISMATCH: " << error.what() << '\n';
        return 1;
    } catch (const std::invalid_argument& error) {
        std::cerr << "Configuration error: " << error.what() << '\n';
        return 2;
    } catch (const std::exception& error) {
        std::cerr << (reportMode ? "Offline report failed; no new complete report published: " : "Experiment failed; output may be incomplete: ") << error.what() << '\n';
        return 3;
    }
}

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
    return run(argc, argv);
}
#else
int main(int argc, char** argv) {
    return run(argc, argv);
}
#endif
