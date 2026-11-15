#include "vehicle/prototype_thermal.hpp"
#include "vehicle/common/sha256.hpp"
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

namespace {
namespace c = vehicle::component;
namespace p = vehicle::prototype;
constexpr const char* fixture = "task16 original assumed lumped node; SI; first-order cooling; no real-vehicle calibration; science unvalidated";
constexpr double capacityJPerK = 1000;
constexpr double boundaryK = 300;
constexpr double deratingK = 310;
constexpr double peakW = 2000;
constexpr double durationS = 20;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double expected, const char* label) {
    if (!std::isfinite(actual) || std::abs(actual - expected) > 1e-10 * std::max(1., std::abs(expected))) {
        std::ostringstream stream;
        stream.precision(17);
        stream << label << " actual=" << actual << " expected=" << expected;
        throw std::runtime_error(stream.str());
    }
}
c::SourceRecord source() {
    c::SourceRecord record;
    record.source = c::Source::Assumed;
    record.sourceReference = "inline:task16-assumed-lumped-node";
    record.sourceHash = vehicle::common::sha256(fixture);
    record.applicableIdentity = "task16";
    record.sourceVersion = "1";
    record.originalUnits = record.siUnits = "SI";
    record.conversionReference = "identity SI";
    record.frame = "B";
    record.referencePoint = "lumped_thermal_node";
    record.quantityDefinition = "original assumed mathematical first-order node";
    record.extractionDate = "2026-11-11";
    record.licenseStatus = "original assumption";
    record.uncertainty = "missing";
    record.domainReference = "assumed-first-order-cooling";
    record.valueRangeSI = {{0, 3600}, {250, 500}, {0, 1e6}, {0, 1e6}};
    return record;
}
p::ThermalDefinition definition(double transferWPerK) {
    p::ThermalDefinition definition;
    definition.id = "task16-assumed-lumped-node";
    definition.version = "1";
    definition.source = source();
    definition.timeS = {0, 3600};
    definition.heatCapacityJPerK = capacityJPerK;
    definition.heatTransferCoefficientWPerK = transferWPerK;
    definition.boundaryTemperatureK = boundaryK;
    definition.continuousTemperatureK = deratingK;
    definition.temperatureK = {250, 500};
    definition.peakPowerW = peakW;
    return definition;
}
p::ThermalState initial() {
    p::ThermalState state;
    state.temperatureK = boundaryK;
    return state;
}
p::ThermalHeatPort port(double heatPowerW, std::string ownerId = "loss") {
    p::ThermalHeatPort heat;
    heat.ownerId = std::move(ownerId);
    heat.heatPowerW = heatPowerW;
    return heat;
}
void expectUnchanged(const p::ThermalState& actual, const p::ThermalState& expected, const char* label) {
    require(actual == expected, std::string(label) + " state changed");
}
void continuousLimit() {
    auto cold = p::ThermalModel(definition(10));
    auto warm = p::ThermalModel(definition(12));
    require(cold.configurationSha256() != warm.configurationSha256(), "cooling condition changes configuration identity");
    const auto coldCapability = cold.capability();
    const auto warmCapability = warm.capability();
    require(coldCapability.peakPowerW == warmCapability.peakPowerW, "peak power changed");
    require(coldCapability.continuousPowerW != warmCapability.continuousPowerW, "cooling did not move continuous capability");
    near(coldCapability.continuousPowerW, 10 * (deratingK - boundaryK), "cold continuous power");
    near(warmCapability.continuousPowerW, 12 * (deratingK - boundaryK), "warm continuous power");
    const p::ThermalInterval interval{durationS, {port(coldCapability.peakPowerW)}};
    const auto coldRun = cold.integrateStage(initial(), interval);
    const auto warmRun = warm.integrateStage(initial(), interval);
    require(coldRun.finalTemperatureK != warmRun.finalTemperatureK, "same peak produced the same node temperature");
    near(coldRun.finalTemperatureK, 336.2538493844036, "cold final temperature");
    near(warmRun.finalTemperatureK, 335.56202315557437, "warm final temperature");
    near(coldRun.energy.portHeatJ.at("loss"), peakW * durationS, "cold port heat");
    near(warmRun.energy.portHeatJ.at("loss"), peakW * durationS, "warm port heat");
    near(coldRun.energy.capacityChangeJ, capacityJPerK * (coldRun.finalTemperatureK - boundaryK), "cold capacity change");
    near(warmRun.energy.capacityChangeJ, capacityJPerK * (warmRun.finalTemperatureK - boundaryK), "warm capacity change");
    near(coldRun.energy.closureJ, 0, "cold energy account closes");
    near(warmRun.energy.closureJ, 0, "warm energy account closes");
    std::cout << "continuous_limit peak_W=" << coldCapability.peakPowerW
              << " continuous_cold_W=" << coldCapability.continuousPowerW
              << " continuous_warm_W=" << warmCapability.continuousPowerW
              << " closure_cold_J=" << coldRun.energy.closureJ
              << " closure_warm_J=" << warmRun.energy.closureJ
              << " temperature_0_1_percent=unresolved thresholdApproval=missing scientific_acceptance=EXCLUDED "
              << "assumed_engineering_only=true science=unvalidated\n";
}
void requireRejection(const p::ThermalModel& model, const p::ThermalState& start,
                      const std::vector<p::ThermalInterval>& intervals, p::ThermalErrorCode code,
                      const char* reasonToken, bool prefixAdvances) {
    const auto saved = start;
    try {
        model.commit(start, intervals);
        throw std::runtime_error(std::string(reasonToken) + " produced a committed step");
    } catch (const p::ThermalError& error) {
        require(error.code() == code, error.what());
        require(error.reason().find(reasonToken) != std::string::npos, error.reason());
        expectUnchanged(error.accepted(), saved, reasonToken);
        expectUnchanged(start, saved, reasonToken);
        require((error.privatePrefix().temperatureK != saved.temperatureK ||
                 error.privatePrefix().timeS != saved.timeS) == prefixAdvances,
                std::string(reasonToken) + " private prefix");
        if (prefixAdvances)
            require(!error.privatePrefix().portHeatJ.empty(), "private port heat did not advance");
    }
}
void rollback() {
    auto modelDefinition = definition(10);
    modelDefinition.temperatureK = {250, 350};
    auto model = p::ThermalModel(modelDefinition);
    require(model.configurationSha256() == p::ThermalModel(modelDefinition).configurationSha256(),
            "definition hash unstable");
    require(model.configurationSha256().size() == 64, "definition hash");
    const auto start = initial();
    requireRejection(model, start,
                     {{durationS, {port(900)}}, {50, {port(2000, "loss")}}},
                     p::ThermalErrorCode::TemperatureDomain, "leave the temperature domain", true);
    requireRejection(model, start, {{durationS, {port(3000)}}}, p::ThermalErrorCode::PowerDomain, "peak", false);
    const p::ThermalInterval continuousRequest{durationS, {port(1200)}, true};
    requireRejection(model, start, {continuousRequest}, p::ThermalErrorCode::PowerDomain, "continuous", false);
    p::ThermalInterval noPort;
    noPort.durationS = durationS;
    requireRejection(model, start, {noPort}, p::ThermalErrorCode::PortOwnershipViolation, "port owner", false);
    p::ThermalHeatPort duplicate = port(100);
    p::ThermalInterval duplicatePort;
    duplicatePort.durationS = durationS;
    duplicatePort.heatPorts = {duplicate, duplicate};
    requireRejection(model, start, {duplicatePort}, p::ThermalErrorCode::PortOwnershipViolation, "duplicate", false);
    p::ThermalHeatPort negative = port(-1);
    p::ThermalInterval negativePort;
    negativePort.durationS = durationS;
    negativePort.heatPorts = {negative};
    requireRejection(model, start, {negativePort}, p::ThermalErrorCode::PortOwnershipViolation, "negative loss heat", false);
    requireRejection(model, start, {{0, {port(100)}}}, p::ThermalErrorCode::InvalidDomain, "positive duration", false);
    requireRejection(model, start, {{durationS, {port(100, "")}}}, p::ThermalErrorCode::PortOwnershipViolation, "empty port owner", false);
    p::ThermalState outside;
    outside.timeS = 4000;
    outside.temperatureK = boundaryK;
    requireRejection(model, outside, {{durationS, {port(100)}}}, p::ThermalErrorCode::InvalidDomain, "time", false);
    p::ThermalState cold;
    cold.temperatureK = 200;
    requireRejection(model, cold, {{durationS, {port(100)}}}, p::ThermalErrorCode::TemperatureDomain, "temperature", false);
    p::ThermalDefinition negativeCapacity = definition(10);
    negativeCapacity.heatCapacityJPerK = -1;
    try {
        p::ThermalModel invalidModel(negativeCapacity);
        throw std::runtime_error("negative heat capacity produced a model");
    } catch (const p::ThermalError& error) {
        require(error.code() == p::ThermalErrorCode::InvalidDomain, error.what());
        require(error.reason().find("positive heat capacity") != std::string::npos, error.reason());
    }
    const auto retried = model.commit(start, {{durationS, {port(900)}}});
    const p::ThermalInterval retryInterval{durationS, {port(900)}};
    const auto fresh = model.integrateStage(start, retryInterval);
    require(retried == fresh.state, "retry continued from a rejected prefix");
    near(retried.portHeatJ.at("loss"), 900 * durationS, "retry port heat");
    near(retried.temperatureK, 316.3142322229816, "retry temperature oracle");
    near(retried.timeS, durationS, "retry time");
    std::cout << "rollback negative_capacity_rejected=true no_endpoint_fill_in=true "
              << "failed_stage_prefix_isolated=true accepted_state_unchanged=true retry_independent=true "
              << "temperature_0_1_percent=unresolved thresholdApproval=missing scientific_acceptance=EXCLUDED "
              << "assumed_engineering_only=true science=unvalidated\n";
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    std::cout.precision(17);
    try {
        const std::string name = argv[1];
        if (name == "continuous_limit")
            continuousLimit();
        else if (name == "rollback")
            rollback();
        else
            return 2;
        std::cout << "prototype_thermal." << name << " PASS assumed_engineering_only=true science=unvalidated "
                  << "temperature_0_1_percent=unresolved\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
