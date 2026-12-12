#include "prototype_session_detail.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/prototype_powertrain.hpp"
#include <cmath>
#include <stdexcept>
#include <utility>

namespace vehicle::prototype_io::session_detail {
namespace {
std::vector<bool> readBooleans(const Json& json, std::size_t expected = 0) {
    if (json.kind != Json::Kind::Array || (expected && json.array.size() != expected))
        throw std::invalid_argument("prototype config: boolean array dimension mismatch");
    std::vector<bool> result;
    result.reserve(json.array.size());
    for (const auto& value : json.array)
        result.push_back(value.bit());
    return result;
}

void requireFiniteClosed(component::Range range, std::string_view path, bool nonnegative) {
    if (!(std::isfinite(range.lo) && std::isfinite(range.hi) && range.lo <= range.hi &&
          (!nonnegative || range.lo >= 0)))
        throw std::invalid_argument("prototype config: " + std::string(path) +
                                    " must be a finite closed range");
}

void requirePositive(double value, std::string_view path) {
    if (!(std::isfinite(value) && value > 0))
        throw std::invalid_argument("prototype config: " + std::string(path) +
                                    " must be finite and positive");
}

component::SourceRecord readBoundSource(const Json& owner) {
    const auto sourceBytes = owner.at("sourceBytes").str();
    if (sourceBytes.empty())
        throw std::invalid_argument("prototype config: sourceBytes must be non-empty");
    auto source = readSource(owner.at("source"));
    if (source.sourceHash != common::sha256(sourceBytes))
        throw std::invalid_argument(
            "prototype config: source SHA-256 does not match the declared sourceBytes");
    return source;
}

prototype::PortTimeCurve readCurve(const Json& json) {
    dynamic_io::keys(json, {"timeS", "values"});
    prototype::PortTimeCurve curve;
    curve.timeS = readNumbers(json.at("timeS"));
    curve.values = readNumbers(json.at("values"));
    if (curve.timeS.size() < 2 || curve.timeS.size() != curve.values.size())
        throw std::invalid_argument("prototype config: time curve dimension mismatch");
    for (std::size_t i = 1; i < curve.timeS.size(); ++i)
        if (!(curve.timeS[i] > curve.timeS[i - 1]))
            throw std::invalid_argument("prototype config: time curve must be strictly increasing");
    return curve;
}

void checkSoc(double soc, component::Range domain) {
    if (!(std::isfinite(soc) && soc >= domain.lo && soc <= domain.hi && soc >= 0 && soc <= 1))
        throw std::invalid_argument("prototype config: illegal SOC");
}

void checkTemperature(double temperature, component::Range domain, std::string_view path) {
    if (!(std::isfinite(temperature) && temperature > 0 && temperature >= domain.lo &&
          temperature <= domain.hi))
        throw std::invalid_argument("prototype config: illegal temperature at " + std::string(path));
}

prototype::BatteryDefinition readBattery(const Json& json, prototype::ElectricalInventory& initial) {
    dynamic_io::keys(json,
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
    battery.id = json.at("id").str();
    battery.version = json.at("version").str();
    battery.source = readBoundSource(json);
    battery.capacityC = json.at("capacityC").real();
    requirePositive(battery.capacityC, "battery.capacityC");
    const auto& ocv = json.at("openCircuitVoltageV");
    dynamic_io::keys(ocv, {"soc", "voltageV"});
    battery.openCircuitVoltageV = {readNumbers(ocv.at("soc")),
                                   readNumbers(ocv.at("voltageV"))};
    if (battery.openCircuitVoltageV.x.size() < 2 ||
        battery.openCircuitVoltageV.x.size() != battery.openCircuitVoltageV.y.size())
        throw std::invalid_argument("prototype config: openCircuitVoltageV soc/voltage shape");
    battery.resistanceSoc = readNumbers(json.at("resistanceSoc"));
    battery.resistanceTemperatureK = readNumbers(json.at("resistanceTemperatureK"));
    battery.resistanceOhm = readNumbers(json.at("resistanceOhm"));
    if (battery.resistanceSoc.size() < 2 || battery.resistanceTemperatureK.size() < 2 ||
        battery.resistanceOhm.size() !=
            battery.resistanceSoc.size() * battery.resistanceTemperatureK.size())
        throw std::invalid_argument(
            "prototype config: resistanceOhm must be temperature-major over resistanceSoc x resistanceTemperatureK");
    battery.soc = readRange(json.at("soc"));
    requireFiniteClosed(battery.soc, "battery.soc", true);
    if (battery.soc.lo < 0 || battery.soc.hi > 1)
        throw std::invalid_argument("prototype config: battery.soc must lie in [0,1]");
    battery.temperatureK = readRange(json.at("temperatureK"));
    requireFiniteClosed(battery.temperatureK, "battery.temperatureK", true);
    if (!(battery.temperatureK.lo > 0))
        throw std::invalid_argument("prototype config: illegal temperature at battery.temperatureK");
    battery.terminalVoltageV = readRange(json.at("terminalVoltageV"));
    requireFiniteClosed(battery.terminalVoltageV, "battery.terminalVoltageV", true);
    if (!(battery.terminalVoltageV.lo > 0))
        throw std::invalid_argument("prototype config: battery.terminalVoltageV must be positive");
    battery.dischargeCurrentA = readRange(json.at("dischargeCurrentA"));
    battery.chargeCurrentA = readRange(json.at("chargeCurrentA"));
    battery.dischargePowerW = readRange(json.at("dischargePowerW"));
    battery.chargeAcceptancePowerW = readRange(json.at("chargeAcceptancePowerW"));
    for (const auto& [range, path] :
         std::initializer_list<std::pair<component::Range, const char*>>{
             {battery.dischargeCurrentA, "battery.dischargeCurrentA"},
             {battery.chargeCurrentA, "battery.chargeCurrentA"},
             {battery.dischargePowerW, "battery.dischargePowerW"},
             {battery.chargeAcceptancePowerW, "battery.chargeAcceptancePowerW"}})
        requireFiniteClosed(range, path, true);
    battery.socReference = json.at("socReference").real();
    checkSoc(battery.socReference, battery.soc);
    const auto& initialJson = json.at("initial");
    dynamic_io::keys(initialJson, {"timeS", "soc", "chargeOutC", "dcNetJ", "dcDrawJ", "dcReturnJ",
                                   "ohmicLossJ"});
    initial.timeS = initialJson.at("timeS").real();
    initial.soc = initialJson.at("soc").real();
    initial.chargeOutC = initialJson.at("chargeOutC").real();
    initial.dcNetJ = initialJson.at("dcNetJ").real();
    initial.dcDrawJ = initialJson.at("dcDrawJ").real();
    initial.dcReturnJ = initialJson.at("dcReturnJ").real();
    initial.ohmicLossJ = initialJson.at("ohmicLossJ").real();
    checkSoc(initial.soc, battery.soc);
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

prototype::ThermalDefinition readThermal(const Json& json, prototype::ThermalState& initial) {
    dynamic_io::keys(json,
                     {"id", "version", "sourceBytes", "source", "timeS", "heatCapacityJPerK",
                      "heatTransferCoefficientWPerK", "boundaryTemperatureK", "continuousTemperatureK",
                      "temperatureK", "peakPowerW", "initial"});
    prototype::ThermalDefinition thermal;
    thermal.id = json.at("id").str();
    thermal.version = json.at("version").str();
    thermal.source = readBoundSource(json);
    thermal.timeS = readRange(json.at("timeS"));
    requireFiniteClosed(thermal.timeS, "thermal.timeS", true);
    thermal.heatCapacityJPerK = json.at("heatCapacityJPerK").real();
    thermal.heatTransferCoefficientWPerK = json.at("heatTransferCoefficientWPerK").real();
    thermal.boundaryTemperatureK = json.at("boundaryTemperatureK").real();
    thermal.continuousTemperatureK = json.at("continuousTemperatureK").real();
    thermal.peakPowerW = json.at("peakPowerW").real();
    for (const auto& [value, path] : std::initializer_list<std::pair<double, const char*>>{
             {thermal.heatCapacityJPerK, "thermal.heatCapacityJPerK"},
             {thermal.heatTransferCoefficientWPerK, "thermal.heatTransferCoefficientWPerK"},
             {thermal.boundaryTemperatureK, "thermal.boundaryTemperatureK"},
             {thermal.peakPowerW, "thermal.peakPowerW"}})
        requirePositive(value, path);
    thermal.temperatureK = readRange(json.at("temperatureK"));
    requireFiniteClosed(thermal.temperatureK, "thermal.temperatureK", true);
    checkTemperature(thermal.boundaryTemperatureK, thermal.temperatureK,
                     "thermal.boundaryTemperatureK");
    checkTemperature(thermal.continuousTemperatureK, thermal.temperatureK,
                     "thermal.continuousTemperatureK");
    if (thermal.continuousTemperatureK < thermal.boundaryTemperatureK)
        throw std::invalid_argument(
            "prototype config: continuousTemperatureK must be at least the boundary temperature");
    const auto& initialJson = json.at("initial");
    dynamic_io::keys(initialJson, {"timeS", "temperatureK", "portHeatJ"});
    initial.timeS = initialJson.at("timeS").real();
    initial.temperatureK = initialJson.at("temperatureK").real();
    checkTemperature(initial.temperatureK, thermal.temperatureK, "thermal.initial.temperatureK");
    const auto& ports = initialJson.at("portHeatJ");
    if (ports.kind != Json::Kind::Object)
        throw std::invalid_argument("prototype config: thermal.initial.portHeatJ must be an object");
    for (const auto& [owner, heat] : ports.object) {
        if (owner.empty() || !(std::isfinite(heat.real()) && heat.real() >= 0))
            throw std::invalid_argument(
                "prototype config: thermal port heat must name an owner and be nonnegative");
        initial.portHeatJ.emplace(owner, heat.real());
    }
    return thermal;
}

app::PrototypeJointSettings readJointSolver(const Json& json) {
    dynamic_io::keys(json, {"relativeTolerance", "socAbsoluteTolerance",
                            "temperatureAbsoluteToleranceK", "chargeAbsoluteToleranceC",
                            "electricalWorkAbsoluteToleranceJ", "thermalWorkAbsoluteToleranceJ",
                            "socRateScale", "temperatureRateScaleK"});
    app::PrototypeJointSettings settings;
    settings.relativeTolerance = json.at("relativeTolerance").real();
    settings.socAbsoluteTolerance = json.at("socAbsoluteTolerance").real();
    settings.temperatureAbsoluteToleranceK = json.at("temperatureAbsoluteToleranceK").real();
    settings.chargeAbsoluteToleranceC = json.at("chargeAbsoluteToleranceC").real();
    settings.electricalWorkAbsoluteToleranceJ =
        json.at("electricalWorkAbsoluteToleranceJ").real();
    settings.thermalWorkAbsoluteToleranceJ = json.at("thermalWorkAbsoluteToleranceJ").real();
    settings.socRateScale = json.at("socRateScale").real();
    settings.temperatureRateScaleK = json.at("temperatureRateScaleK").real();
    for (const auto& [value, path] : std::initializer_list<std::pair<double, const char*>>{
             {settings.relativeTolerance, "jointSolver.relativeTolerance"},
             {settings.socAbsoluteTolerance, "jointSolver.socAbsoluteTolerance"},
             {settings.temperatureAbsoluteToleranceK, "jointSolver.temperatureAbsoluteToleranceK"},
             {settings.chargeAbsoluteToleranceC, "jointSolver.chargeAbsoluteToleranceC"},
             {settings.electricalWorkAbsoluteToleranceJ, "jointSolver.electricalWorkAbsoluteToleranceJ"},
             {settings.thermalWorkAbsoluteToleranceJ, "jointSolver.thermalWorkAbsoluteToleranceJ"},
             {settings.socRateScale, "jointSolver.socRateScale"},
             {settings.temperatureRateScaleK, "jointSolver.temperatureRateScaleK"}})
        requirePositive(value, path);
    return settings;
}

prototype::PowerMapDefinition readPowerMap(const Json& powertrainJson, bool edu,
                                           const component::SourceRecord& baseSource) {
    const auto& mapJson = powertrainJson.at("map");
    dynamic_io::keys(mapJson,
                     {"speedAxisRadS", "torqueAxisNm", "values", "validCells", "positiveLimit",
                      "includedLossIds", "efficiencyNormalization"});
    const auto& portJson = powertrainJson.at("port");
    dynamic_io::keys(portJson,
                     {"stationId", "housingId", "positiveAxisDefinition", "torqueMeaning"});
    prototype::PowerMapDefinition map;
    map.id = powertrainJson.at("id").str() + "-map";
    map.version = powertrainJson.at("version").str();
    map.kind = edu ? prototype::PowerMapKind::EduDcPower : prototype::PowerMapKind::IceFuelRate;
    map.sourceBytes = powertrainJson.at("sourceBytes").str();
    map.source =
        derivedSource(baseSource, edu ? "rad/s;N*m;W" : "rad/s;N*m;kg/s", "shaft-relative",
                      portJson.at("stationId").str(), baseSource.domainReference, 3);
    map.source.sourceHash = common::sha256(map.sourceBytes);
    map.port = {portJson.at("stationId").str(),
                portJson.at("housingId").str(),
                portJson.at("positiveAxisDefinition").str(),
                "relative_to_named_housing",
                portJson.at("torqueMeaning").str()};
    map.speedAxisRadS = readNumbers(mapJson.at("speedAxisRadS"));
    map.torqueAxisNm = readNumbers(mapJson.at("torqueAxisNm"));
    if (mapJson.at("values").kind != Json::Kind::Array)
        throw std::invalid_argument("prototype config: powertrain values must be an array");
    for (const auto& value : mapJson.at("values").array) {
        if (value.kind == Json::Kind::Null)
            map.values.emplace_back();
        else
            map.values.emplace_back(value.real());
    }
    map.validCells = readBooleans(mapJson.at("validCells"));
    const auto& limitJson = mapJson.at("positiveLimit");
    dynamic_io::keys(limitJson, {"speedRadS", "torqueNm"});
    map.positiveLimit = {readNumbers(limitJson.at("speedRadS")),
                         readNumbers(limitJson.at("torqueNm"))};
    if (mapJson.at("includedLossIds").kind != Json::Kind::Array)
        throw std::invalid_argument("prototype config: includedLossIds must be an array");
    for (const auto& loss : mapJson.at("includedLossIds").array)
        map.includedLossIds.push_back(loss.str());
    map.efficiencyNormalization = mapJson.at("efficiencyNormalization").real();
    if (edu) {
        const auto fixedVoltage = powertrainJson.at("fixedVoltageV").real();
        requirePositive(fixedVoltage, "powertrain.fixedVoltageV");
        map.fixedVoltageV = fixedVoltage;
        if (map.includedLossIds.empty())
            throw std::invalid_argument(
                "prototype config: edu-dc-power requires declared current-path loss ids");
    }
    return map;
}

bool usesElectricDrive(const Json& powertrainJson, bool batteryRequested) {
    dynamic_io::keys(powertrainJson,
                     {"id", "version", "sourceBytes", "map", "port", "transmission",
                      "requestedTorqueNm", "speedGainNmPerRadS", "referenceSpeedRadS",
                      "sourceLossMultiplier", "mode", "allowDcReturn"},
                     {"kind", "fixedVoltageV", "dcBoundaryPowerW", "voltageV"});
    const bool eduKindPresent = powertrainJson.object.contains("kind");
    std::string powertrainKind = "ice-fuel-rate";
    if (eduKindPresent)
        powertrainKind = powertrainJson.at("kind").str();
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
    return edu;
}
} // namespace

std::shared_ptr<const prototype::StagePortSet> powertrainPorts(const Json& config, const component::SourceRecord& baseSource) {
    const auto& powertrainJson = config.at("powertrain");
    const bool batteryRequested = config.object.contains("battery");
    const bool edu = usesElectricDrive(powertrainJson, batteryRequested);
    auto map = readPowerMap(powertrainJson, edu, baseSource);
    const auto fixedVoltage = map.fixedVoltageV;
    prototype::PowertrainDefinition powertrain;
    powertrain.id = powertrainJson.at("id").str();
    powertrain.version = powertrainJson.at("version").str();
    powertrain.source =
        derivedSource(baseSource, "1", "B", "quantity_definition", baseSource.domainReference);
    powertrain.map = std::make_shared<const prototype::PowerMap>(std::move(map));
    const auto& transmissionJson = powertrainJson.at("transmission");
    dynamic_io::keys(transmissionJson,
                     {"ratio", "forwardEfficiency", "wheelShares", "lossId"});
    const auto shares = readNumbers(transmissionJson.at("wheelShares"), 4);
    powertrain.transmission = {"equivalent-massless-fixed-share-1",
                               transmissionJson.at("ratio").real(),
                               transmissionJson.at("forwardEfficiency").real(),
                               {shares[0], shares[1], shares[2], shares[3]},
                               transmissionJson.at("lossId").str()};
    const auto& torqueJson = powertrainJson.at("requestedTorqueNm");
    dynamic_io::keys(torqueJson, {"timeS", "values"});
    powertrain.requestedTorqueNm = {readNumbers(torqueJson.at("timeS")),
                                    readNumbers(torqueJson.at("values"))};
    powertrain.speedGainNmPerRadS = powertrainJson.at("speedGainNmPerRadS").real();
    powertrain.referenceSpeedRadS = powertrainJson.at("referenceSpeedRadS").real();
    powertrain.sourceLossMultiplier = powertrainJson.at("sourceLossMultiplier").real();
    if (powertrainJson.at("mode").str() != "lookup")
        throw std::invalid_argument("prototype config: only explicit lookup mode is supported");
    powertrain.mode = prototype::SourceMode::Lookup;
    powertrain.allowDcReturn = powertrainJson.at("allowDcReturn").bit();
    if (edu) {
        auto boundary = readRange(powertrainJson.at("dcBoundaryPowerW"));
        requireFiniteClosed(boundary, "powertrain.dcBoundaryPowerW", false);
        powertrain.dcBoundaryPowerW = boundary;
        auto voltageCurve = readCurve(powertrainJson.at("voltageV"));
        if (powertrain.requestedTorqueNm.timeS.empty())
            throw std::invalid_argument("prototype config: requestedTorqueNm.timeS must be non-empty");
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
    return std::make_shared<const prototype::StagePortSet>(
        std::vector<std::shared_ptr<const prototype::StagePortProvider>>{
            std::make_shared<const prototype::PowertrainStagePort>(std::move(powertrain))});
}

void attachJoint(const Json& config, app::PrototypeSessionDefinition& session) {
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
        session.battery = readBattery(config.at("battery"), initial);
        if (initial.timeS != time)
            throw std::invalid_argument(
                "prototype config: battery initial time must equal the mechanical initial time");
        session.electricalInitial = initial;
    }
    if (thermalRequested) {
        prototype::ThermalState initial;
        session.thermal = readThermal(config.at("thermal"), initial);
        if (initial.timeS != time)
            throw std::invalid_argument(
                "prototype config: thermal initial time must equal the mechanical initial time");
        if (initial.timeS < session.thermal->timeS.lo || initial.timeS > session.thermal->timeS.hi)
            throw std::invalid_argument(
                "prototype config: thermal initial time is outside the declared thermal time domain");
        session.thermalInitial = std::move(initial);
    }
    if (batteryRequested && !thermalRequested) {
        session.batteryTemperatureK = config.at("batteryTemperatureK").real();
        checkTemperature(session.batteryTemperatureK, session.battery->temperatureK,
                         "batteryTemperatureK");
    } else if (batteryRequested) {
        checkTemperature(session.thermalInitial.temperatureK, session.battery->temperatureK,
                         "thermal.initial.temperatureK");
    }
    session.jointSolver = readJointSolver(config.at("jointSolver"));
}
} // namespace vehicle::prototype_io::session_detail
