#pragma once
#include "vehicle/prototype_stage_ports.hpp"

namespace vehicle::prototype {
inline constexpr std::string_view powerMapContract = "component-power-map-1";
enum class PowerMapKind { IceFuelRate,
                          EduDcPower };
enum class SourceMode { Lookup,
                        IdleReference,
                        DecoupledIdle,
                        Dfco,
                        Stopped };
struct MapEnvelope {
    std::vector<double> speedRadS, torqueNm;
};
struct ShaftMapPort {
    std::string stationId, housingId, positiveAxisDefinition, speedReference, torqueMeaning;
};
struct PowerMapDefinition {
    std::string id, version;
    PowerMapKind kind;
    component::SourceRecord source;
    std::string sourceBytes; // checked against sourceHash; no source-path IO in core
    ShaftMapPort port;
    std::vector<double> speedAxisRadS, torqueAxisNm;
    std::vector<std::optional<double>> values; // [speed][torque], kg/s or W
    std::vector<bool> validCells;
    MapEnvelope positiveLimit;
    std::optional<MapEnvelope> negativeLimit;
    std::optional<double> fixedVoltageV, fixedTemperatureK;
    std::vector<std::string> includedLossIds;
    std::optional<double> includedGearRatio;
    double efficiencyNormalization;
    std::optional<std::array<double, 3>> idleReference; // nu,T,kg/s; not an accessory map
};
struct PowerMapQuery {
    double speedRadS, torqueNm;
    std::optional<double> voltageV, temperatureK;
    SourceMode mode;
};
struct PowerMapSample {
    double value;
    std::optional<std::array<double, 2>> gradient; // d/dnu,d/dT; absent at masked edges
    std::optional<double> displayEfficiency;
};
class PowerMap final {
  public:
    explicit PowerMap(PowerMapDefinition);
    const PowerMapDefinition& definition() const noexcept { return definition_; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    PowerMapSample evaluate(const PowerMapQuery&) const;

  private:
    PowerMapDefinition definition_;
    std::string canonical_, hash_;
};
struct PortTimeCurve {
    std::vector<double> timeS, values;
};
struct ShaftTransmission {
    std::string topologyVersion;
    double ratio, forwardEfficiency;
    std::array<double, 4> wheelShares;
    std::optional<std::string> lossId;
};
struct PowertrainDefinition {
    std::string id, version;
    component::SourceRecord source; // explicit assumed request/transform, not real throttle data
    std::shared_ptr<const PowerMap> map;
    ShaftTransmission transmission;
    PortTimeCurve requestedTorqueNm;
    double speedGainNmPerRadS, referenceSpeedRadS, sourceLossMultiplier;
    std::optional<PortTimeCurve> voltageV, temperatureK;
    SourceMode mode;
    std::optional<component::Range> dcBoundaryPowerW; // external bench, not battery inventory
    bool allowDcReturn;
};
class PowertrainStagePort final : public StagePortProvider {
  public:
    explicit PowertrainStagePort(PowertrainDefinition);
    const PowertrainDefinition& definition() const noexcept { return definition_; }
    const StagePortDescriptor& descriptor() const noexcept override { return descriptor_; }
    const std::string& canonicalBytes() const noexcept override { return canonical_; }
    std::unique_ptr<const StagePortProvider> frozenCopy() const override;
    StagePortContribution evaluate(const StagePortInput&) const override;
    void requireChemicalClosure() const;

  private:
    PowertrainDefinition definition_;
    StagePortDescriptor descriptor_;
    std::string canonical_;
};
} // namespace vehicle::prototype
