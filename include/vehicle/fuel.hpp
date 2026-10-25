#pragma once

// DES-002 S0: independent, std-only fuel evaluation and held-interval accounting.
// SI throughout. No force/torque application, transmission, vehicle mass or
// chemical-energy closure. Scalar ports: TransmissionInput positive shaft axis
// and EngineBrakeOutputBeforeExternalAccessories positive engine axis. Positive
// rotation/torque are forward propulsion; these named local axes are NOT assumed
// to coincide with body +Y. No spatial force application is defined. P = T * omega.
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace vehicle::fuel {

enum class Provenance { OfficialSpec,
                        Measured,
                        Calibrated,
                        Estimated,
                        Assumed };
enum class SourcePolicy { Scientific,
                          Exploratory };
enum class ScientificValidation { Unvalidated };
enum class Mode { FiredCoupled,
                  DecoupledIdle,
                  Overrun };
enum class Branch { Bsfc,
                    Idle,
                    ExplicitDfco,
                    DirectRate };
enum class AccessoryOwnership { ExternalCrankshaftMechanical,
                                FuelChemical,
                                Independent };
enum class MapStation { EngineBrakeOutputBeforeExternalAccessories };

// Required nonempty traceability fields; strings are declarations, not evidence
// authentication. siUnits must match the specific quantity's contract.
struct Metadata {
    Provenance provenance;
    std::string sourceReference, modelVersion, applicableIdentity;
    std::string originalUnits, siUnits, extractionDate, licenseStatus;
    std::string uncertainty, dataIdentity;
    bool operator==(const Metadata&) const = default;
};

struct Range {
    double lo, hi;
    bool operator==(const Range&) const = default;
};

struct DeclaredScalar {
    double value;
    Metadata source;
};

struct BsfcMap {
    std::vector<double> speedAxisRadS, torqueAxisNm;
    std::vector<double> bsfcKgJ; // row-major [speed][torque]; strictly positive
    Range temperatureK;
    MapStation station;
    Metadata source; // siUnits = "rad/s;N*m;K;kg/J"
};

struct IdleMap {
    double idleSpeedRadS;
    std::vector<double> accessoryAxisW, fuelRateKgS; // strictly positive rates
    Range temperatureK;
    Metadata source; // siUnits = "rad/s;W;K;kg/s"
};

// DES-041: direct positive-power fuel mass rate, not a BSFC conversion.
// Values are row-major [speed][torque], kg/s; no extrapolation or DFCO inference.
struct DirectFuelRateMap {
    std::vector<double> speedAxisRadS, torqueAxisNm, fuelRateKgS;
    Range temperatureK;
    MapStation station;
    Metadata source; // siUnits = "rad/s;N*m;K;kg/s"
};

struct DfcoRule {
    Range speedRadS, enginePowerW, accessoryPowerW, temperatureK;
    bool requiredThrottleClosed;
    Metadata source; // siUnits = "rad/s;W;K;1"
};

struct FuelModelDefinition {
    std::string configurationId, applicableIdentity;
    SourcePolicy sourcePolicy;
    std::optional<DeclaredScalar> idleSpeedRadS; // source siUnits = "rad/s"
    std::optional<BsfcMap> bsfc;
    std::optional<IdleMap> idle;
    std::optional<DfcoRule> dfco;
    std::optional<DirectFuelRateMap> directRate = std::nullopt;
};

struct AccessoryInput {
    double powerW;
    AccessoryOwnership ownership;
    Metadata source; // siUnits = "W"
    bool operator==(const AccessoryInput&) const = default;
};

struct DfcoControl {
    bool throttleClosed;
    Metadata source; // siUnits = "1"
    bool operator==(const DfcoControl&) const = default;
};

// Missing is represented by absence, never a numeric default. Gear, ratio,
// efficiency and shift context are not_applicable throughout S0.
struct ExplicitOperatingPoint {
    std::optional<double> timeS, engineSpeedRadS, shaftSpeedRadS, shaftTorqueNm, temperatureK;
    std::optional<Mode> mode;
    std::optional<Metadata> source; // siUnits = "s;rad/s;N*m;K"
    std::optional<AccessoryInput> accessory;
    std::optional<DfcoControl> dfcoControl;
    bool operator==(const ExplicitOperatingPoint&) const = default;
};

enum class UnavailableReason {
    MissingOperatingInput,
    MissingIdleSpeed,
    MissingAccessory,
    MissingBsfcMap,
    MissingIdleMap,
    MissingDfcoControl,
    NoApplicableDfco,
    NonPositiveEnginePower
};

struct UnavailableFuel {
    UnavailableReason reason; // deliberately no fuel number
};

struct AvailableFuel {
    double fuelRateKgS;
    Branch branch;
    double shaftPowerW, enginePowerW, engineTorqueNm;
    std::vector<Metadata> sources;
    ScientificValidation scientificValidation;
    bool operator==(const AvailableFuel&) const = default;
};

using FuelEvaluation = std::variant<UnavailableFuel, AvailableFuel>;

class FuelLedger;
class FuelModel {
  public:
    // Freezes a validated copy; missing maps are permitted for diagnostics.
    // Malformed present fields and disallowed sources throw invalid_argument.
    explicit FuelModel(FuelModelDefinition definition);
    FuelEvaluation evaluate(const ExplicitOperatingPoint& point) const;
    const FuelModelDefinition& definition() const noexcept { return *definition_; }

  private:
    friend class FuelLedger;
    std::shared_ptr<const FuelModelDefinition> definition_;
};

struct InitialFuel {
    double timeS, fuelKg; // explicit finite, nonnegative initial inventory
    Metadata source;      // siUnits = "kg"
};

struct AcceptedInterval {
    double startTimeS, endTimeS;
    ExplicitOperatingPoint operatingPoint;
    AvailableFuel evaluation;
    bool operator==(const AcceptedInterval&) const = default;
};

enum class Coverage { NotStarted,
                      CompleteHeldIntervals };
struct FuelAccountingState {
    std::string configurationId;
    std::uint64_t generation;
    double timeS, initialFuelKg, remainingFuelKg, consumedFuelKg, accessoryEnergyJ;
    Metadata initialFuelSource;
    std::optional<AcceptedInterval> acceptedInterval;
    Coverage coverage;
    ScientificValidation scientificValidation;
    bool operator==(const FuelAccountingState&) const = default;
};

// Cannot be constructed or edited by callers. Copies are trial handles, not new
// authority: only the originating ledger/configuration/generation can commit.
class FuelTrial {
  public:
    FuelTrial(const FuelTrial&) = default;
    FuelTrial& operator=(const FuelTrial&) = default;
    std::uint64_t baseGeneration() const noexcept { return generation_; }
    double startTimeS() const noexcept { return *point_.timeS; }
    double endTimeS() const noexcept { return endTimeS_; }
    double deltaFuelKg() const noexcept { return deltaFuelKg_; }
    double deltaAccessoryEnergyJ() const noexcept { return deltaAccessoryEnergyJ_; }
    const AvailableFuel& evaluation() const noexcept { return evaluation_; }

  private:
    friend class FuelLedger;
    FuelTrial(std::shared_ptr<const int> owner, std::shared_ptr<const FuelModelDefinition> configuration,
              std::uint64_t generation, ExplicitOperatingPoint point, double endTimeS,
              AvailableFuel evaluation, double deltaFuelKg, double deltaAccessoryEnergyJ);
    std::shared_ptr<const int> owner_;
    std::shared_ptr<const FuelModelDefinition> configuration_;
    std::uint64_t generation_;
    ExplicitOperatingPoint point_;
    double endTimeS_;
    AvailableFuel evaluation_;
    double deltaFuelKg_, deltaAccessoryEnergyJ_;
};

class FuelLedger {
  public:
    // Explicit required modes are checked at initialization; absent required
    // maps/idle or unavailable intervals can never become successful zero fuel.
    FuelLedger(FuelModel model, InitialFuel initial, std::vector<Mode> requiredModes);
    FuelLedger(const FuelLedger&) = delete;
    FuelLedger& operator=(const FuelLedger&) = delete;
    FuelLedger(FuelLedger&&) = delete;
    FuelLedger& operator=(FuelLedger&&) = delete;
    FuelAccountingState snapshot() const { return *accepted_; }
    FuelTrial makeHeldTrial(const ExplicitOperatingPoint& point, double endTimeS) const;
    void commit(const FuelTrial& trial);

  private:
    FuelModel model_;
    std::vector<Mode> requiredModes_;
    std::shared_ptr<const int> owner_;
    std::shared_ptr<const FuelAccountingState> accepted_;
};

} // namespace vehicle::fuel
