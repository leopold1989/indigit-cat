#pragma once
#include "vehicle/wheel_contact.hpp"
#include "vehicle/component_suspension.hpp"
#include <array>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
#include <variant>

namespace vehicle::component_dynamics {
using component::Parameter;
using component::Range;
using component::SourceRecord;
using component::Tensor3;
using component::Vector3;
using component::WheelId;
inline constexpr std::string_view configSchema = "component-planar-config-1";
inline constexpr std::string_view reductionContract = "planar-fixed-geometry-1";
inline constexpr std::string_view integratorContract = "dormand-prince-54-planar-stage-1";
inline constexpr std::string_view loadProgramContract = "planar-load-program-1";
inline constexpr std::string_view otherMechanicalLosses = "explicitly-disabled-1";
// Mixed-unit source manifests use this fixed order; valueRangeSI has 14/13 entries.
inline constexpr std::string_view domainUnits = "s;m/s;m/s;rad/s;rad/s;rad;m;m;rad;rad;N*m;N*m;N;N*m";
inline constexpr std::string_view solverUnits = "1;m;rad;m/s;rad/s;J;s;s;1;1;1;1;1";
enum class ErrorCode { MissingParameter,
                       MissingSource,
                       MissingDomain,
                       InvalidSource,
                       InvalidUnits,
                       InvalidParameter,
                       InvalidDomain,
                       InvalidProgram,
                       UnknownContract,
                       ConfigurationMismatch,
                       UnmappableAeroReference,
                       UnsupportedPlanarReduction,
                       InvalidSupportBalance,
                       InvalidInertia,
                       NonFiniteInput,
                       NonFiniteForce,
                       NonFiniteEvaluation,
                       StageOutsideDomain,
                       ContactFailure,
                       BrakeZeroEventRequired,
                       InvalidTargetTime,
                       StepExhausted,
                       PowerResidual,
                       AngularMomentumResidual };
std::string_view errorCodeName(ErrorCode code);
struct ErrorContext {
    std::string requestId, trialId, stageId, configurationSha256;
    std::optional<double> timeS;
};
class PlanarError final : public std::invalid_argument {
  public:
    PlanarError(ErrorCode code, std::string fieldPath, std::string reason, ErrorContext context = {}, std::optional<WheelId> wheel = {}, std::optional<wheel_contact::ErrorCode> upstream = {});
    ErrorCode code() const noexcept { return code_; }
    const std::string& fieldPath() const noexcept { return path_; }
    const std::string& reason() const noexcept { return reason_; }
    std::optional<WheelId> wheelId() const noexcept { return wheel_; }
    std::optional<wheel_contact::ErrorCode> upstreamCode() const noexcept { return upstream_; }
    const std::string& requestId() const noexcept { return context_.requestId; }
    const std::string& trialId() const noexcept { return context_.trialId; }
    const std::string& stageId() const noexcept { return context_.stageId; }
    const std::string& configurationSha256() const noexcept { return context_.configurationSha256; }
    std::optional<double> timeS() const noexcept { return context_.timeS; }

  private:
    ErrorCode code_;
    std::string path_, reason_;
    ErrorContext context_;
    std::optional<WheelId> wheel_;
    std::optional<wheel_contact::ErrorCode> upstream_;
};
enum class AeroMode { Disabled,
                      PrescribedWrench };
struct AeroAtReference {
    std::optional<AeroMode> mode;
    std::string referencePointId;
    std::optional<Vector3> pointB, forceB, momentAtPointBNm;
};
struct LoadKnot {
    std::optional<double> timeS;
    std::array<std::optional<double>, 4> driveTorqueNm, brakeMagnitudeNm;
    std::optional<AeroAtReference> aero;
};
struct LoadProgram {
    std::string version;
    SourceRecord source;
    std::map<std::string, SourceRecord> quantitySources;
    std::vector<LoadKnot> knots;
};
struct PlanarWheelDefinition {
    std::optional<WheelId> wheelId;
    Parameter<double> steerRad, normalLoadN, temperatureK, pressurePa;
    Parameter<Vector3> roadVelocityWorldMps;
};
// Source domainReference is domain.version. Scalar sources use B/quantity_definition,
// gravity W/quantity_definition and road velocities W/quantity_definition. Program
// aero sources use B and the declared referencePointId; time uses W.
struct PlanarDomain {
    std::string version;
    SourceRecord source;
    std::optional<Range> timeS, vxBodyMps, vyBodyMps, yawRateRadS, spinRelativeRadS, steerRad, XWorldM, YWorldM, yawUnwrappedRad, wheelAngleRelativeRad, driveTorqueNm, brakeMagnitudeNm, aeroForceComponentN, aeroMomentComponentNm;
};
struct DP54Settings {
    std::string integratorContract;
    SourceRecord source;
    std::optional<double> relativeTolerance, positionAbsoluteToleranceM, angleAbsoluteToleranceRad, linearVelocityAbsoluteToleranceMps, angularVelocityAbsoluteToleranceRadS, workAbsoluteToleranceJ, initialInternalStepS, maxInternalStepS, safetyFactor, minimumFactor, maximumFactor;
    std::optional<unsigned> maxTrials, maxConsecutiveRejected;
};
struct PlanarDefinition {
    std::string schema, configurationId;
    std::optional<wheel_contact::ContactDefinition> contact;
    std::string reductionContract;
    SourceRecord reductionSource;
    Parameter<double> gravityMps2;
    std::array<PlanarWheelDefinition, 4> wheels;
    std::optional<LoadProgram> program;
    std::optional<PlanarDomain> domain;
    std::optional<DP54Settings> solver;
    std::string otherMechanicalLosses;
};
struct PlanarInitial {
    std::optional<double> timeS, vxBodyMps, vyBodyMps, yawRateRadS, XWorldM, YWorldM, yawUnwrappedRad;
    std::array<std::optional<double>, 4> wheelAngleRelativeRad, spinRelativeRadS;
};
// SI order: u,v,r,X,Y,psi,chi[4],s_relative[4],Wsource,Waero,Wroad,Dcontact,Dbrake.
struct PlanarState {
    std::string configurationSha256, initialStateSha256;
    double timeS{}, KrefJ{};
    std::array<double, 19> y{};
    bool operator==(const PlanarState&) const = default;
};
struct PlanarStage {
    std::string configurationSha256, stageId;
    double timeS{};
    std::array<double, 19> rhs{};
    wheel_contact::ContactEvaluation contact;
    std::array<double, 4> spinRelativeRadS{}, omegaAbsoluteRadS{};
    LoadKnot load;
    Vector3 totalForceB{}, totalMomentAtGBNm{}, aeroMomentAtGBNm{}, lockMomentBNm{}, angularMomentumB{}, angularMomentumRateB{};
    double sourcePowerW{}, aeroPowerW{}, roadPowerW{}, contactDissipationW{}, brakeDissipationW{}, kineticEnergyJ{}, energyDerivativeResidualW{}, lockForceZN{}, angularMomentumZResidualNm{}, lockPowerW{};
    std::string reduction = std::string(reductionContract), normalLoadRole = "prescribed_reference_support";
    bool verticalDynamics = false;
};
struct DP54Trial {
    double hS{}, errorNorm{};
    std::array<double, 19> y5{}, y4{};
    std::array<PlanarStage, 7> stages;
    PlanarState state5, state4;
};
struct AdvanceRequest {
    std::string requestId;
    std::optional<double> targetTimeS;
};
struct PlanarAdvance {
    PlanarState finalState;
    PlanarStage endpointStage;
    std::array<double, 5> intervalIntegralsJ{};
    unsigned acceptedInternalSteps{}, rejectedTrials{}, totalTrials{};
    double maxErrorNorm{}, minInternalStepS{};
};
class FourWheelPlanar final {
  public:
    explicit FourWheelPlanar(PlanarDefinition definition);
    const PlanarDefinition& definition() const noexcept { return definition_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    const std::string& canonicalBytes() const noexcept { return bytes_; }
    PlanarState initialize(const PlanarInitial&) const;
    PlanarStage evaluate(const PlanarState&, std::string stageId) const;
    DP54Trial trial(const PlanarState&, double hS, std::string trialId) const;
    PlanarAdvance advance(const PlanarState&, AdvanceRequest request) const;

  private:
    PlanarDefinition definition_;
    wheel_contact::FourWheelContact contact_;
    std::string bytes_, hash_;
    Tensor3 inertia_{};
    double mass_{}, iz_{};
    void validateState(const PlanarState&, const ErrorContext&) const;
    PlanarStage evaluateAt(const PlanarState&, ErrorContext) const;
    DP54Trial trialAt(const PlanarState&, double, const std::string&, const std::string&) const;
    LoadKnot sample(double, const ErrorContext&) const;
    double kinetic(const std::array<double, 19>&, const ErrorContext& context = {}) const;
};
enum class MechanicsModel { PlanarFixed,
                            GuidedFull14 };
using MechanicalDefinition = std::variant<PlanarDefinition, component_suspension::FullDefinition>;
using MechanicalSolver = std::variant<FourWheelPlanar, component_suspension::SevenVerticalVehicle>;
MechanicsModel selectMechanics(std::string_view schema);
MechanicalSolver makeMechanicalSolver(MechanicsModel, MechanicalDefinition);
struct MechanicalSnapshot {
    MechanicsModel model;
    std::string configurationSha256, initialStateSha256;
    double timeS{}, yawUnwrappedRad{}, yawRateRadS{};
    Vector3 totalCgPositionWorldM{}, totalCgYawVelocityMps{};
    std::array<double, 4> spinRelativeRadS{}, omegaAbsoluteRadS{}, normalLoadN{};
    std::optional<Vector3> sprungPositionWorldM;
    std::optional<double> rollRad, pitchRad;
};
MechanicalSnapshot mechanicalSnapshot(const FourWheelPlanar&, const PlanarState&);
MechanicalSnapshot mechanicalSnapshot(const component_suspension::SevenVerticalVehicle&,
                                      const component_suspension::FullState&);
} // namespace vehicle::component_dynamics
