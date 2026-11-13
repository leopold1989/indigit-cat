#pragma once
#include "vehicle/component_vehicle.hpp"
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

// Assumed one-node thermal inventory. Not a measured component, validated cooling
// method, or approved temperature-accuracy gate.
namespace vehicle::prototype {
inline constexpr std::string_view thermalContract = "prototype-lumped-thermal-1";
enum class ThermalErrorCode {
    MissingMetadata,
    InvalidDomain,
    NonFinite,
    TemperatureDomain,
    PowerDomain,
    PortOwnershipViolation,
    AtomicityFailure
};
std::string_view thermalErrorName(ThermalErrorCode);
struct ThermalState {
    double timeS{};
    double temperatureK{};
    std::map<std::string, double> portHeatJ; // positive heat received by the node
    bool operator==(const ThermalState&) const = default;
};
class ThermalError final : public std::runtime_error {
  public:
    ThermalError(ThermalErrorCode, std::string path, std::string reason,
                 ThermalState accepted = {}, ThermalState privatePrefix = {});
    ThermalErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }
    const std::string& reason() const noexcept { return reason_; }
    const ThermalState& accepted() const noexcept { return accepted_; }
    const ThermalState& privatePrefix() const noexcept { return privatePrefix_; }

  private:
    ThermalErrorCode code_;
    std::string path_, reason_;
    ThermalState accepted_, privatePrefix_;
};
struct ThermalHeatPort {
    std::string ownerId; // exactly one named owner for each heat port
    double heatPowerW{};
};
struct ThermalInterval {
    double durationS{};
    std::vector<ThermalHeatPort> heatPorts;
    bool continuousOnly{}; // stage must obey the cooling-dependent derating limit
};
struct ThermalDefinition {
    std::string id, version;
    component::SourceRecord source;
    component::Range timeS;
    double heatCapacityJPerK{};
    double heatTransferCoefficientWPerK{};
    double boundaryTemperatureK{};
    double continuousTemperatureK{}; // assumed derating threshold, not a validated accuracy gate
    component::Range temperatureK;
    double peakPowerW{};
};
struct ThermalCapability {
    double peakPowerW{};
    double continuousPowerW{};
    double continuousTemperatureK{};
    double boundaryTemperatureK{};
    double heatTransferCoefficientWPerK{};
    bool continuousLimitActive{};
};
struct ThermalEnergyLedger {
    std::map<std::string, double> portHeatJ;
    double portHeatTotalJ{};
    double capacityChangeJ{};
    double environmentHeatJ{};
    double closureJ{};
};
struct ThermalStageResult {
    ThermalState state;
    double initialTemperatureK{};
    double finalTemperatureK{};
    ThermalEnergyLedger energy;
};
struct ThermalRate {
    double temperatureKPerS{}, environmentPowerW{}, heatPowerW{};
};
class ThermalModel final {
  public:
    explicit ThermalModel(ThermalDefinition);
    const ThermalDefinition& definition() const noexcept { return definition_; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    ThermalCapability capability() const;
    ThermalRate evaluateRate(const ThermalState&, const std::vector<ThermalHeatPort>&, bool continuousOnly) const;
    ThermalStageResult integrateStage(const ThermalState&, const ThermalInterval&) const;
    ThermalState commit(const ThermalState&, const std::vector<ThermalInterval>&) const;

  private:
    ThermalDefinition definition_;
    std::string canonical_, hash_;
};
} // namespace vehicle::prototype
