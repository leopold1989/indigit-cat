#pragma once
#include "vehicle/component_vehicle.hpp"
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

// Assumed quasi-static Thevenin inventory. Not a measured pack, vehicle regen claim, or closed chemical proof.
namespace vehicle::prototype {
inline constexpr std::string_view electricalContract = "prototype-electrical-thevenin-1";
enum class ElectricalErrorCode {
    MissingMetadata,
    InvalidDomain,
    NonFinite,
    NoRealCurrentRoot,
    SingularPowerBoundary,
    VoltageDomain,
    CurrentDomain,
    PowerDomain,
    SocDomain,
    TemperatureDomain,
    UnsupportedRegeneration,
    UnsupportedTemperatureDependence,
    UnsupportedVariation,
    StageIdentityMismatch,
    AtomicityFailure
};
std::string_view electricalErrorName(ElectricalErrorCode);
struct ElectricalInventory {
    double timeS{};
    double soc{};
    double chargeOutC{};
    double dcNetJ{};
    double dcDrawJ{};
    double dcReturnJ{};
    double ohmicLossJ{};
    bool operator==(const ElectricalInventory&) const = default;
};
class ElectricalError final : public std::runtime_error {
  public:
    ElectricalError(ElectricalErrorCode, std::string path, std::string reason, ElectricalInventory accepted = {}, ElectricalInventory privatePrefix = {});
    ElectricalErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }
    const std::string& reason() const noexcept { return reason_; }
    const ElectricalInventory& accepted() const noexcept { return accepted_; }
    const ElectricalInventory& privatePrefix() const noexcept { return privatePrefix_; }

  private:
    ElectricalErrorCode code_;
    std::string path_, reason_;
    ElectricalInventory accepted_, privatePrefix_;
};
struct AxisCurve {
    std::vector<double> x, y;
};
struct BatteryDefinition {
    std::string id, version;
    component::SourceRecord source;
    double capacityC{};            // coulombs; ampere-hours convert only through coulombsFromAmpereHours
    AxisCurve openCircuitVoltageV; // SOC -> V, temperature-independent
    std::vector<double> resistanceSoc, resistanceTemperatureK;
    std::vector<double> resistanceOhm; // temperature-major, then SOC
    component::Range soc, temperatureK, terminalVoltageV;
    component::Range dischargeCurrentA, chargeCurrentA;       // charge range is |I| for I<0
    component::Range dischargePowerW, chargeAcceptancePowerW; // acceptance range is |P| for P<0
    double socReference{};
    bool openCircuitDependsOnTemperature = false;
    bool capacityDependsOnTemperature = false;
};
struct CurrentSolution {
    double currentA{}; // >0 discharges
    double terminalVoltageV{};
    double openCircuitVoltageV{};
    double resistanceOhm{};
    double discriminant{};
    double dcPowerW{};
    double ohmicLossW{};
    double storedPowerW{}; // Voc*I = -dEbat/dt
    bool singularBoundary = false;
};
struct CurrentSensitivityBounds {
    double currentPerSoc{}, currentPerK{}, currentPerW{};
    double resistancePerSoc{}, resistancePerK{};
};
struct RegenCommand {
    bool negativeTorqueMapAdmitted = false;
    bool regenDisabled = false;
    bool regenRequired = false;
    bool frictionBrakeSufficient = false;
    double requestedAbsorptionPowerW{}; // mechanical port, >=0; not DC energy
    double batteryPortPowerW{};         // signed DC port; admitted regen is negative
};
struct RegenResult {
    ElectricalInventory inventory;
    double mechanicalBrakeJ{};
    double electricalRecoveryJ{};
    bool recoveryCapabilityMissing = false;
    bool admitted = false;
    CurrentSolution root{};
};
struct ElectricalInterval {
    double temperatureK{};
    double durationS{};
    double dcPowerW{};
    std::optional<RegenCommand> regen;
};
double coulombsFromAmpereHours(double ampereHours);
class BatteryModel final {
  public:
    explicit BatteryModel(BatteryDefinition);
    const BatteryDefinition& definition() const noexcept { return definition_; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    double openCircuitVoltage(double soc) const;
    double resistance(double soc, double temperatureK) const;
    double storedEnergyJ(double soc) const;
    CurrentSolution solveCurrent(double soc, double temperatureK, double dcPowerW) const;
    CurrentSensitivityBounds sensitivityBounds(const CurrentSolution&) const;
    ElectricalInventory integrateConstantPower(const ElectricalInventory&, double temperatureK, double dcPowerW, double durationS) const;
    RegenResult applyRegeneration(const ElectricalInventory&, double temperatureK, double durationS, const RegenCommand&) const;
    ElectricalInventory commit(const ElectricalInventory&, const std::vector<ElectricalInterval>&) const;

  private:
    BatteryDefinition definition_;
    std::string canonical_, hash_;
};
} // namespace vehicle::prototype
