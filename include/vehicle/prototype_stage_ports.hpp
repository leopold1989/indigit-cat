#pragma once
#include "vehicle/component_vehicle.hpp"
#include <memory>

namespace vehicle::component_suspension {
struct FullKinematics;
struct FullInputs;
} // namespace vehicle::component_suspension
namespace vehicle::prototype {
inline constexpr std::string_view stagePortContract = "prototype-immutable-stage-ports-1";
enum class StagePortErrorCode {
    MissingMetadata,
    InvalidSource,
    InvalidUnits,
    InvalidDomain,
    NonFinite,
    SourceIdentityMismatch,
    InvalidAxes,
    Shape,
    MissingCell,
    OutOfMap,
    UnknownVoltage,
    ConditionMismatch,
    MissingNegativeTorqueMap,
    NonPassiveMap,
    DuplicateLoss,
    UnsupportedNormalization,
    UnsupportedRegeneration,
    UnsupportedShaftTopology,
    UnsupportedMode,
    MissingIdleMap,
    UnsupportedChemicalClosure,
    OwnershipViolation,
    StageIdentityMismatch,
    DerivativeUnavailable,
    ResourceLimit
};
std::string_view stagePortErrorName(StagePortErrorCode);
class StagePortError final : public std::invalid_argument {
  public:
    StagePortError(StagePortErrorCode, std::string path, std::string reason);
    StagePortErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }
    const std::string& reason() const noexcept { return reason_; }

  private:
    StagePortErrorCode code_;
    std::string path_, reason_;
};
struct PortEncoding {
    std::string bytes;
    void text(std::string_view);
    void number(double);
    void source(const component::SourceRecord&);
};
void validatePortSource(const component::SourceRecord&);
struct PortScalar {
    double value{};
    std::array<double, 28> stateGradient{}; // partials wrt q14,v14 in physical SI
    double timeDerivative{};                // partial at fixed q/v, SI per second
};
struct ShaftStageReport {
    PortScalar mapSpeedRadS, mapTorqueNm, shaftPowerW, wheelPowerW, gearLossW;
    std::optional<PortScalar> dcPowerW, sourceLossW, fuelRateKgS;
    std::array<double, 4> rotorAbsolutePowerW{}, carrierReactionPowerW{};
    bool fuelChemicalClosureSupported = false, batteryRegenerationSupported = false;
};
enum class StagePortRole { WheelDrive,
                           BodyWrench };
struct StagePortDescriptor {
    std::string id, version;
    StagePortRole role;
    component::SourceRecord source;
    component::Range timeS;
    std::vector<double> timeBreakpoints;
    std::array<bool, 4> drivenWheels{};
    std::optional<component::Vector3> pointB;
    std::string referencePointId;
    std::vector<std::string> lossIds;
};
struct StagePortInput {
    std::string configurationSha256, stageId;
    double timeS;
    std::array<double, 28> mechanical;
    const component_suspension::FullKinematics& kinematics; // no solved acceleration
    const component_suspension::FullInputs& prescribed;
};
struct StagePortContribution {
    std::string configurationSha256, stageId;
    double timeS{};
    std::array<PortScalar, 4> driveNm{};             // paired rotor/carrier torque at W, +relative chi
    std::array<PortScalar, 3> forceB{}, momentBNm{}; // N/N*m at descriptor's fixed point
    std::optional<ShaftStageReport> shaft;
};
// Implementations own frozen value data. No callbacks, solver, external mutable
// aliases or caches. canonicalBytes covers every input; frozenCopy deep-owns it.
class StagePortProvider {
  public:
    virtual ~StagePortProvider() = default;
    virtual const StagePortDescriptor& descriptor() const noexcept = 0;
    virtual const std::string& canonicalBytes() const noexcept = 0;
    virtual std::unique_ptr<const StagePortProvider> frozenCopy() const = 0;
    virtual StagePortContribution evaluate(const StagePortInput&) const = 0;
};
struct StagePortEvaluation : StagePortContribution {
    std::string providerSetSha256;
    std::array<double, 28> inputMechanical{};
    std::array<bool, 4> drivenWheels{};
    bool bodyWrench = false;
};
class StagePortSet final {
  public:
    explicit StagePortSet(const std::vector<std::shared_ptr<const StagePortProvider>>&);
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    const std::vector<StagePortDescriptor>& descriptors() const noexcept { return descriptors_; }
    StagePortEvaluation evaluate(const StagePortInput&) const;
    double nextTimeBoundary(double timeS, double targetS) const;

  private:
    std::vector<std::unique_ptr<const StagePortProvider>> providers_;
    std::vector<StagePortDescriptor> descriptors_;
    std::vector<std::string> providerBytes_;
    std::string canonical_, hash_;
};
} // namespace vehicle::prototype
