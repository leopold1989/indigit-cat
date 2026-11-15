#include "vehicle/prototype_thermal.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/prototype_stage_ports.hpp"
#include <algorithm>
#include <cmath>
#include <sstream>
#include <utility>

namespace vehicle::prototype {
namespace {
[[noreturn]] void fail(ThermalErrorCode code, std::string path, std::string reason) {
    throw ThermalError(code, std::move(path), std::move(reason));
}
void finite(double value, const char* path) {
    if (!std::isfinite(value))
        fail(ThermalErrorCode::NonFinite, path, "finite SI value required");
}
void required(const std::string& value, const char* path) {
    if (value.empty())
        fail(ThermalErrorCode::MissingMetadata, path, "required");
}
void range(const component::Range& span, const char* path, double minimum) {
    finite(span.lo, path);
    finite(span.hi, path);
    if (span.lo > span.hi || span.lo < minimum)
        fail(ThermalErrorCode::InvalidDomain, path, "invalid closed range");
}
void validateState(const ThermalState& state, const component::Range& timeS,
                   const component::Range& temperatureK) {
    finite(state.timeS, "thermal.state.time");
    finite(state.temperatureK, "thermal.state.temperature");
    if (state.timeS < timeS.lo || state.timeS > timeS.hi)
        fail(ThermalErrorCode::InvalidDomain, "thermal.state.time", "outside declared time domain");
    if (state.temperatureK < temperatureK.lo || state.temperatureK > temperatureK.hi)
        fail(ThermalErrorCode::TemperatureDomain, "thermal.state.temperature", "outside declared temperature domain");
    for (const auto& [owner, heat] : state.portHeatJ) {
        if (owner.empty())
            fail(ThermalErrorCode::PortOwnershipViolation, "thermal.state.port", "empty port owner");
        finite(heat, "thermal.state.portHeat");
        if (heat < 0)
            fail(ThermalErrorCode::PortOwnershipViolation, "thermal.state.portHeat", "negative port heat");
    }
}
void validatePorts(const std::vector<ThermalHeatPort>& ports) {
    if (ports.empty())
        fail(ThermalErrorCode::PortOwnershipViolation, "thermal.interval", "loss heat requires one port owner");
    if (ports.size() > 64)
        fail(ThermalErrorCode::InvalidDomain, "thermal.interval", "1..64 heat ports required");
    for (std::size_t i = 0; i < ports.size(); ++i) {
        if (ports[i].ownerId.empty())
            fail(ThermalErrorCode::PortOwnershipViolation, "thermal.interval.ownerId", "empty port owner");
        for (std::size_t j = i + 1; j < ports.size(); ++j) {
            if (ports[i].ownerId == ports[j].ownerId)
                fail(ThermalErrorCode::PortOwnershipViolation, "thermal.interval.ownerId", "duplicate heat port owner");
        }
        finite(ports[i].heatPowerW, "thermal.interval.heatPowerW");
        if (ports[i].heatPowerW < 0)
            fail(ThermalErrorCode::PortOwnershipViolation, "thermal.interval.heatPowerW", "negative loss heat");
    }
}
} // namespace

std::string_view thermalErrorName(ThermalErrorCode code) {
    switch (code) {
    case ThermalErrorCode::MissingMetadata:
        return "MissingMetadata";
    case ThermalErrorCode::InvalidDomain:
        return "InvalidDomain";
    case ThermalErrorCode::NonFinite:
        return "NonFinite";
    case ThermalErrorCode::TemperatureDomain:
        return "TemperatureDomain";
    case ThermalErrorCode::PowerDomain:
        return "PowerDomain";
    case ThermalErrorCode::PortOwnershipViolation:
        return "PortOwnershipViolation";
    case ThermalErrorCode::AtomicityFailure:
        return "AtomicityFailure";
    }
    return "UnknownThermalError";
}

ThermalError::ThermalError(ThermalErrorCode code, std::string path, std::string reason,
                           ThermalState accepted, ThermalState privatePrefix)
    : std::runtime_error(std::string(thermalErrorName(code)) + ":" + path + ":" + reason),
      code_(code), path_(std::move(path)), reason_(std::move(reason)), accepted_(std::move(accepted)),
      privatePrefix_(std::move(privatePrefix)) {}

ThermalModel::ThermalModel(ThermalDefinition definition)
    : definition_(std::move(definition)) {
    required(definition_.id, "thermal.id");
    required(definition_.version, "thermal.version");
    validatePortSource(definition_.source);
    range(definition_.timeS, "thermal.time", 0);
    finite(definition_.heatCapacityJPerK, "thermal.heatCapacityJPerK");
    if (!(definition_.heatCapacityJPerK > 0))
        fail(ThermalErrorCode::InvalidDomain, "thermal.heatCapacityJPerK", "positive heat capacity required");
    finite(definition_.heatTransferCoefficientWPerK, "thermal.heatTransferCoefficientWPerK");
    if (!(definition_.heatTransferCoefficientWPerK > 0))
        fail(ThermalErrorCode::InvalidDomain, "thermal.heatTransferCoefficientWPerK", "positive heat-transfer coefficient required");
    finite(definition_.boundaryTemperatureK, "thermal.boundaryTemperatureK");
    if (!(definition_.boundaryTemperatureK > 0))
        fail(ThermalErrorCode::InvalidDomain, "thermal.boundaryTemperatureK", "positive boundary temperature required");
    finite(definition_.continuousTemperatureK, "thermal.continuousTemperatureK");
    finite(definition_.peakPowerW, "thermal.peakPowerW");
    if (!(definition_.peakPowerW > 0))
        fail(ThermalErrorCode::InvalidDomain, "thermal.peakPowerW", "positive peak power required");
    range(definition_.temperatureK, "thermal.temperature", 0);
    if (definition_.boundaryTemperatureK < definition_.temperatureK.lo ||
        definition_.boundaryTemperatureK > definition_.temperatureK.hi)
        fail(ThermalErrorCode::TemperatureDomain, "thermal.boundaryTemperatureK", "outside declared temperature domain");
    if (definition_.continuousTemperatureK < definition_.boundaryTemperatureK)
        fail(ThermalErrorCode::InvalidDomain, "thermal.continuousTemperatureK", "below the boundary temperature");
    if (definition_.continuousTemperatureK < definition_.temperatureK.lo ||
        definition_.continuousTemperatureK > definition_.temperatureK.hi)
        fail(ThermalErrorCode::TemperatureDomain, "thermal.continuousTemperatureK", "outside declared temperature domain");
    PortEncoding encoding;
    encoding.text(thermalContract);
    encoding.text(definition_.id);
    encoding.text(definition_.version);
    encoding.source(definition_.source);
    encoding.number(definition_.timeS.lo);
    encoding.number(definition_.timeS.hi);
    encoding.number(definition_.heatCapacityJPerK);
    encoding.number(definition_.heatTransferCoefficientWPerK);
    encoding.number(definition_.boundaryTemperatureK);
    encoding.number(definition_.continuousTemperatureK);
    encoding.number(definition_.temperatureK.lo);
    encoding.number(definition_.temperatureK.hi);
    encoding.number(definition_.peakPowerW);
    canonical_ = encoding.bytes;
    hash_ = common::sha256(canonical_);
}

ThermalCapability ThermalModel::capability() const {
    const double continuous = definition_.heatTransferCoefficientWPerK *
                              (definition_.continuousTemperatureK - definition_.boundaryTemperatureK);
    ThermalCapability result;
    result.peakPowerW = definition_.peakPowerW;
    result.continuousPowerW = std::min(definition_.peakPowerW, continuous);
    result.continuousTemperatureK = definition_.continuousTemperatureK;
    result.boundaryTemperatureK = definition_.boundaryTemperatureK;
    result.heatTransferCoefficientWPerK = definition_.heatTransferCoefficientWPerK;
    result.continuousLimitActive = continuous < definition_.peakPowerW;
    return result;
}

ThermalRate ThermalModel::evaluateRate(const ThermalState& state, const std::vector<ThermalHeatPort>& ports,
                                       bool continuousOnly) const {
    validateState(state, definition_.timeS, definition_.temperatureK);
    if (!ports.empty())
        validatePorts(ports);
    ThermalRate rate;
    for (const auto& port : ports)
        rate.heatPowerW += port.heatPowerW;
    finite(rate.heatPowerW, "thermal.heatPowerW");
    if (rate.heatPowerW > definition_.peakPowerW)
        fail(ThermalErrorCode::PowerDomain, "thermal.peakPowerW", "requested heat exceeds the declared peak");
    if (continuousOnly && rate.heatPowerW > capability().continuousPowerW)
        fail(ThermalErrorCode::PowerDomain, "thermal.continuousLimit", "requested heat exceeds the continuous derating limit");
    rate.environmentPowerW = definition_.heatTransferCoefficientWPerK * (state.temperatureK - definition_.boundaryTemperatureK);
    rate.temperatureKPerS = (rate.heatPowerW - rate.environmentPowerW) / definition_.heatCapacityJPerK;
    finite(rate.temperatureKPerS, "thermal.temperatureRate");
    return rate;
}
ThermalStageResult ThermalModel::integrateStage(const ThermalState& accepted,
                                                const ThermalInterval& interval) const {
    finite(interval.durationS, "thermal.interval.duration");
    if (!(interval.durationS > 0))
        fail(ThermalErrorCode::InvalidDomain, "thermal.interval.duration", "positive duration required");
    validateState(accepted, definition_.timeS, definition_.temperatureK);
    validatePorts(interval.heatPorts);
    double heatPowerW = 0;
    for (const auto& port : interval.heatPorts) {
        const double contribution = port.heatPowerW;
        heatPowerW += contribution;
        if (!std::isfinite(heatPowerW))
            fail(ThermalErrorCode::NonFinite, "thermal.interval.heatPowerW", "heat power overflow");
    }
    if (heatPowerW > definition_.peakPowerW)
        fail(ThermalErrorCode::PowerDomain, "thermal.peakPowerW", "requested heat exceeds the declared peak");
    if (interval.continuousOnly && heatPowerW > capability().continuousPowerW)
        fail(ThermalErrorCode::PowerDomain, "thermal.continuousLimit", "requested heat exceeds the continuous derating limit");
    const double durationS = interval.durationS;
    const double timeS = accepted.timeS + durationS;
    if (timeS < definition_.timeS.lo || timeS > definition_.timeS.hi)
        fail(ThermalErrorCode::InvalidDomain, "thermal.state.time", "step would leave the time domain; refusing to clamp");
    const double capacity = definition_.heatCapacityJPerK;
    const double transfer = definition_.heatTransferCoefficientWPerK;
    const double boundary = definition_.boundaryTemperatureK;
    const double initialRise = accepted.temperatureK - boundary;
    const double equilibriumRise = heatPowerW / transfer;
    const double coolingFactor = std::exp(-transfer * durationS / capacity);
    const double finalTemperature = boundary + equilibriumRise + (initialRise - equilibriumRise) * coolingFactor;
    finite(finalTemperature, "thermal.state.temperature");
    if (finalTemperature < definition_.temperatureK.lo || finalTemperature > definition_.temperatureK.hi)
        fail(ThermalErrorCode::TemperatureDomain, "thermal.state.temperature", "step would leave the temperature domain; refusing to clamp");
    ThermalStageResult result;
    result.state = accepted;
    result.state.timeS = timeS;
    result.state.temperatureK = finalTemperature;
    for (const auto& port : interval.heatPorts) {
        const double portHeat = port.heatPowerW * durationS;
        if (!std::isfinite(portHeat))
            fail(ThermalErrorCode::NonFinite, "thermal.interval.portHeat", "port heat overflow");
        result.energy.portHeatJ[port.ownerId] += portHeat;
        result.state.portHeatJ[port.ownerId] += portHeat;
    }
    for (const auto& [owner, heat] : result.energy.portHeatJ)
        result.energy.portHeatTotalJ += heat;
    const double environmentHeatJ = heatPowerW * durationS +
                                    capacity * (initialRise - equilibriumRise) * (1 - coolingFactor);
    result.energy.capacityChangeJ = capacity * (finalTemperature - accepted.temperatureK);
    result.energy.environmentHeatJ = environmentHeatJ;
    result.energy.closureJ = result.energy.portHeatTotalJ - result.energy.environmentHeatJ -
                             result.energy.capacityChangeJ;
    if (!std::isfinite(result.energy.environmentHeatJ) || !std::isfinite(result.energy.closureJ))
        fail(ThermalErrorCode::NonFinite, "thermal.energy", "energy ledger overflow");
    result.initialTemperatureK = accepted.temperatureK;
    result.finalTemperatureK = finalTemperature;
    return result;
}

ThermalState ThermalModel::commit(const ThermalState& accepted,
                                  const std::vector<ThermalInterval>& intervals) const {
    if (intervals.empty() || intervals.size() > 64)
        fail(ThermalErrorCode::InvalidDomain, "thermal.commit", "1..64 intervals required");
    ThermalState privateState = accepted;
    for (const auto& interval : intervals) {
        try {
            privateState = integrateStage(privateState, interval).state;
        } catch (const ThermalError& error) {
            throw ThermalError(error.code(), error.path(), error.reason(), accepted, privateState);
        }
    }
    return privateState;
}
} // namespace vehicle::prototype
