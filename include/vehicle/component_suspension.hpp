#pragma once
#include "vehicle/wheel_contact.hpp"
#include "vehicle/prototype_stage_ports.hpp"
#include <array>
#include <cstddef>
#include <map>
#include <memory>
#include <utility>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

// DES-033/037. SI, W right-handed Z up, B X forward/Y left. Pure value API.
namespace vehicle::component_suspension {
using component::Parameter;
using component::Range;
using component::SourceRecord;
using component::Tensor3;
using component::Vector3;
using component::WheelId;
using Matrix18 = std::array<double, 324>;
using Matrix14 = std::array<double, 196>;
inline constexpr std::string_view configSchema = "component-guided-full-config-1";
inline constexpr std::string_view kinematicsContract = "component-guided-seven-vertical-1";
inline constexpr std::string_view massContract = "component-partition-spin-cross-1";
inline constexpr std::string_view suspensionContract = "preloaded-guide-radial-1";
inline constexpr std::string_view rotorContract = "balanced-axisymmetric-rotor-at-wheel-center-1";
inline constexpr std::string_view integratorContract = "dormand-prince-54-full-guided-1";
inline constexpr std::string_view programContract = "full-guided-port-program-1";
enum class ErrorCode {
    MissingParameter,
    MissingSource,
    MissingDomain,
    InvalidSource,
    InvalidUnits,
    InvalidParameter,
    InvalidProgram,
    UnknownContract,
    ConfigurationMismatch,
    MissingRotorPartition,
    UnsupportedRotor,
    StaticEquilibriumUnavailable,
    StaticTangentialBiasUnsupported,
    MissingSteeringKinematics,
    UnsupportedRoad,
    AngleDomain,
    TravelLimit,
    LiftUnsupported,
    ContactFailure,
    NonFiniteInput,
    NonFiniteForce,
    NonFiniteEvaluation,
    MassMatrixInvalid,
    SpectrumNotConverged,
    SolveResidual,
    DerivativeFailure,
    OwnershipViolation,
    PowerResidual,
    EnergyBudget,
    InvalidTargetTime,
    NumericalStepLimit,
    StepExhausted,
    EventUnresolved,
    ResourceFailure,
    StagePortFailure
};
std::string_view errorCodeName(ErrorCode);
// Stage-A (2026-10-29) first-failure diagnostics for the fixed-world-origin momentum audit.
// Recognition only: the gate, its thresholds and every physical equation are unchanged, and
// no decision reads these values back. They exist so one future failure is explainable.
struct BalanceAxisDiagnostic {
    double lhs{};             // Pdot[j] (N) or Hdot_O[j] (N*m), signed world component
    double rhs{};             // Fext[j] (N) or Mext_O[j] (N*m), signed world component
    double residual{};        // lhs - rhs, signed
    double scale{};           // max(1, abs(lhs), abs(rhs)), the gate scale
    double threshold{};       // 1e-10 * scale, the unchanged gate threshold
    double exceedanceRatio{}; // abs(residual) / threshold; above 1 is over threshold
    bool exceeded{};          // abs(residual) > threshold, the same comparison as the gate
};
struct BalanceDiagnostics {
    std::array<BalanceAxisDiagnostic, 3> force{}, angularMomentum{}; // world X, Y, Z
    int failingAxis{-1};
    bool forceFailed{}, angularFailed{};
};
struct StepProgress {
    StepProgress() = default;
    StepProgress(unsigned accepted, unsigned rejected, unsigned total)
        : acceptedInternalSteps(accepted), rejectedTrials(rejected), totalTrials(total) {}
    unsigned acceptedInternalSteps{}, rejectedTrials{}, totalTrials{};
    std::optional<double> stepS;
};
struct FailureRecord {
    // Harness labels copied at capture time so a worker record is self-contained.
    std::string selector, sourceHead, executableIdentity;
    // Evaluation identity; requestId doubles as the scenario label used by the test harness.
    std::string configurationSha256, requestId, trialId, stageId;
    std::optional<double> timeS, stepS;
    std::optional<unsigned> divisor;
    unsigned long long workerThread{};
    bool stepCaptured{};
    unsigned acceptedInternalSteps{}, rejectedTrials{}, totalTrials{};
    BalanceDiagnostics balance;
};
struct DiagnosticHarness {
    std::string selector, sourceHead, executableIdentity;
};
struct ErrorContext {
    std::string configurationSha256, requestId, trialId, stageId;
    std::optional<double> timeS, suggestedUpperStepS, uncommittedCandidateTimeS;
    unsigned uncommittedAcceptedInternalSteps{};
    std::optional<StepProgress> progress;         // trial step h and solver counters
    std::shared_ptr<const FailureRecord> failure; // stage-A first-failure record, if captured
    ErrorContext() = default;
    ErrorContext(std::string config, std::string request, std::string trial, std::string stage,
                 std::optional<double> time)
        : configurationSha256(std::move(config)), requestId(std::move(request)),
          trialId(std::move(trial)), stageId(std::move(stage)), timeS(time) {}
};
class FullError final : public std::invalid_argument {
  public:
    FullError(ErrorCode, std::string path, std::string reason, ErrorContext = {},
              std::optional<WheelId> = {}, std::optional<wheel_contact::ErrorCode> = {},
              std::optional<component::ErrorCode> = {}, std::optional<prototype::StagePortErrorCode> = {});
    ErrorCode code() const noexcept { return code_; }
    const std::string& fieldPath() const noexcept { return path_; }
    const std::string& reason() const noexcept { return reason_; }
    const ErrorContext& context() const noexcept { return context_; }
    std::optional<WheelId> wheelId() const noexcept { return wheel_; }
    std::optional<wheel_contact::ErrorCode> upstreamCode() const noexcept { return upstream_; }
    std::optional<component::ErrorCode> componentCode() const noexcept { return component_; }
    std::optional<prototype::StagePortErrorCode> stagePortCode() const noexcept { return stagePort_; }

  private:
    ErrorCode code_;
    std::string path_, reason_;
    ErrorContext context_;
    std::optional<WheelId> wheel_;
    std::optional<wheel_contact::ErrorCode> upstream_;
    std::optional<component::ErrorCode> component_;
    std::optional<prototype::StagePortErrorCode> stagePort_;
};
// Stage-A diagnostics boundary: set the harness labels once before running cases, then read the
// bounded first-failure records (at most one per failing worker thread, 16 per process).
void setDiagnosticHarness(DiagnosticHarness);
std::vector<FailureRecord> firstFailureRecords();
enum class FunctionKind { Constant,
                          SinePowerPulse,
                          QuinticHermiteSegments };
struct TimeJet {
    double value{}, first{}, second{};
    bool operator==(const TimeJet&) const = default;
};
struct HermiteSegment {
    double startS{}, endS{};
    TimeJet left, right;
};
struct TimeFunction {
    std::optional<FunctionKind> kind;
    std::optional<double> constant, amplitude, startS, durationS;
    std::optional<unsigned> power;
    std::vector<HermiteSegment> segments;
};
enum class AeroMode { Disabled,
                      PrescribedBodyFixedWrench };
struct FullAeroPort {
    std::optional<AeroMode> mode;
    std::string referencePointId;
    Parameter<Vector3> pointB;
    std::array<TimeFunction, 3> forceB, momentAtPointBNm;
    std::optional<Vector3> uniformWindWorldMps;
};
struct WheelProgram {
    TimeFunction steerRad, driveTorqueNm, brakeMagnitudeNm, roadHeightM;
    std::array<TimeFunction, 2> roadTangentVelocityWorldMps;
};
struct FullProgram {
    std::string version;
    SourceRecord source;
    std::map<std::string, SourceRecord> quantitySources;
    std::optional<Range> timeS;
    std::array<WheelProgram, 4> wheels;
    FullAeroPort aero;
};
struct GuidedWheelDefinition {
    std::optional<WheelId> wheelId;
    Parameter<double> springRateNpm, damperNspm, radialRateNpm, radialDamperNspm,
        installationLengthM, rotorMassKg, rotorTransverseInertiaKgM2, temperatureK, pressurePa;
};
struct FullDomain {
    std::string version;
    SourceRecord source;
    std::optional<Range> timeS;
    std::array<std::optional<Range>, 14> q, v;
    std::array<std::optional<Range>, 4> lM, ldotMps, springCompressionM, radialCompressionM,
        currentRadiusM, normalLoadN, spinRelativeRadS;
    std::optional<Range> steerRad, steerRateRadS, steerAccelerationRadS2,
        roadHeightM, roadRateMps, roadTangentVelocityMps, driveTorqueNm, brakeMagnitudeNm,
        aeroForceComponentN, aeroMomentComponentNm;
};
struct FullDP54Settings {
    std::string integratorContract;
    SourceRecord source;
    std::optional<double> relativeTolerance, positionAbsoluteToleranceM, angleAbsoluteToleranceRad,
        linearVelocityAbsoluteToleranceMps, angularVelocityAbsoluteToleranceRadS,
        workAbsoluteToleranceJ, initialInternalStepS, maxInternalStepS, safetyFactor,
        minimumFactor, maximumFactor, rateTimeScaleS, rateCoordinateScaleM,
        rateCoordinateScaleRad, rateLinearVelocityScaleMps, rateAngularVelocityScaleRadS,
        eventSpinToleranceRadS, eventTimeToleranceS;
    std::optional<unsigned> maxTrials, maxConsecutiveRejected, resolutionDivisor, eventMaxIterations;
    std::optional<std::size_t> scratchLimitBytes, trialLimitBytes;
};
struct Ownership {
    std::string normal, contact, guide, planarLocks, oldTransfer;
};
struct FullDefinition {
    std::string schema, configurationId, kinematicsContract, massContract, suspensionContract,
        rotorContract, otherMechanicalLosses;
    SourceRecord kinematicsSource, massSource, suspensionSource, rotorSource;
    std::optional<wheel_contact::ContactDefinition> contact;
    Parameter<double> gravityMps2, crossPreloadN;
    std::array<GuidedWheelDefinition, 4> wheels;
    std::optional<FullProgram> program;
    std::optional<FullDomain> domain;
    std::optional<FullDP54Settings> solver;
    Ownership ownership;
    std::shared_ptr<const prototype::StagePortSet> stagePorts;
};
struct Preload {
    std::array<double, 4> springForceN{}, normalLoadN{}, springCompressionM{}, radialCompressionM{};
    std::array<std::array<double, 18>, 4> referenceLGradient{}, referenceCGradient{};
    double EstaticJ{};
    std::vector<std::string> parentPaths;
};
enum class InitialMode { ReferenceEquilibrium,
                         CheckedDynamic };
struct FullInitial {
    std::optional<InitialMode> mode;
    Parameter<double> timeS, excitationScaleJ;
    std::array<Parameter<double>, 14> q, v;
};
struct InitialAnchor {
    double time0S{}, excitationScale0J{};
    std::array<double, 14> q0{}, v0{};
    std::string initialSourcesCanonicalBytes;
    bool operator==(const InitialAnchor&) const = default;
};
// q14, v14, Wdrive/Waero/WroadTangent/Dslip/Dbrake/Wsteer/WroadNormal/Dsusp/Dradial/Aexternal.
struct FullState {
    std::string configurationSha256, initialStateSha256;
    double timeS{}, E0J{}, EstaticJ{}, excitationScaleJ{};
    std::array<double, 38> y{};
    InitialAnchor anchor;
    bool operator==(const FullState&) const = default;
};
struct PointMotion {
    std::string pointId;
    Vector3 positionWorldM{}, pointBFromO_m{}, linearVelocityWorldMps{}, pointRateInB_Mps{};
    std::array<double, 54> linearJacobianWorld{};
    Vector3 velocityBiasWorldMps{};
    std::optional<Vector3> accelerationBiasWorldMps2, accelerationWorldMps2;
};
struct AngularMotion {
    Vector3 velocityWorldRadS{}, accelerationBiasWorldRadS2{};
    std::array<double, 54> jacobianWorld{};
    std::optional<Vector3> accelerationWorldRadS2;
};
struct FullInputs {
    std::array<TimeJet, 4> steer, drive, brake, road;
    std::array<Vector3, 4> roadTangentVelocityWorldMps{};
    Vector3 aeroForceB{}, aeroMomentBNm{};
    std::optional<prototype::StagePortEvaluation> stagePorts;
};
struct FullKinematics {
    Tensor3 bodyToWorld{};
    std::array<Tensor3, 4> carrierToWorld{};
    PointMotion S, O, G;
    std::array<PointMotion, 4> U, W, P, springUpper;
    std::optional<PointMotion> Q;
    AngularMotion body;
    std::array<AngularMotion, 4> carrier, rotor;
    std::array<Vector3, 4> axleWorld{};
    std::array<double, 4> lM{}, ldotMps{}, cM{}, cdotMps{}, currentRadiusM{};
};
struct GuideAudit {
    Vector3 forceOnUnsprungWorldN{}, momentAtUnsprungWorldNm{}, momentAtWheelWorldNm{};
    double axialForceResidualN{}, axialMomentResidualNm{}, pairPowerResidualW{};
};
struct FullStage {
    std::string configurationSha256, contactConfigurationSha256, stageId;
    double timeS{};
    std::array<double, 38> rhs{};
    FullKinematics kinematics;
    FullInputs inputs;
    wheel_contact::ContactEvaluation contact;
    Matrix18 massMatrix{};
    std::array<double, 18> christoffel{}, potentialGradient{}, nonconservativeForce{};
    std::array<double, 14> acceleration{};
    std::array<double, 4> steerTorqueNm{}, springForceN{}, normalLoadN{}, spinRelativeRadS{}, omegaAbsoluteRadS{};
    std::array<GuideAudit, 4> guides;
    std::array<double, 784> mechanicalJacobian{}; // 28 x 28, physical SI derivatives
    std::array<double, 28> stagePortTimeDerivative{};
    double kineticEnergyJ{}, gravityEnergyJ{}, springEnergyJ{}, radialEnergyJ{}, potentialEnergyJ{}, energyJ{},
        powerResidualW{}, energyResidualJ{}, scaledConditionNumber{}, solveResidual{}, RfastPerS{},
        massReconstructionResidualJ{}, forceResidualN{}, angularMomentumResidualNm{};
    std::array<double, 10> ledgerPowerW{};
    std::string normalLoadRole = "state_radial";
    bool verticalDynamics = true;
};
struct EventBracket {
    WheelId wheel;
    double leftS{}, rightS{}, residualSpinRadS{};
};
struct FullTrial {
    double hS{}, errorNorm{};
    std::array<double, 38> y5{}, y4{};
    FullState state5, state4;
    std::array<FullStage, 7> stages;
    std::optional<EventBracket> event;
};
enum class Outcome { TargetReached,
                     StopBoundary };
struct FullAdvanceRequest {
    std::string requestId;
    std::optional<double> targetTimeS;
};
struct FullAdvance {
    struct Step {
        double timeS{}, stepS{}, errorNorm{};
    };
    FullState finalState;
    FullStage endpointStage;
    std::array<double, 10> intervalIntegralsJ{};
    unsigned acceptedInternalSteps{}, rejectedTrials{}, totalTrials{};
    double maxErrorNorm{}, minInternalStepS{}, maxInternalStepS{};
    Outcome outcome = Outcome::TargetReached;
    std::optional<EventBracket> stop;
    std::vector<Step> acceptedSteps;
};
class SevenVerticalVehicle final {
  public:
    explicit SevenVerticalVehicle(FullDefinition);
    const FullDefinition& definition() const noexcept { return definition_; }
    const std::string& canonicalBytes() const noexcept { return bytes_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    const Preload& preload() const noexcept { return preload_; }
    FullState initialize(const FullInitial&) const;
    FullKinematics deriveKinematics(const FullState&, std::string stageId) const;
    FullStage evaluate(const FullState&, std::string stageId) const;
    // Pure validated mechanical RHS for an application-owned joint integrator.
    FullStage evaluateCoupled(const FullState&, ErrorContext, const std::array<int, 4>& brakeSide) const;
    double nextTimeBoundary(double timeS, double targetS) const;
    void checkAccepted(const FullState&, const FullStage&, const ErrorContext&) const;
    static std::size_t evaluationScratchBytes() noexcept;
    FullTrial trial(const FullState&, double hS, std::string trialId) const;
    FullAdvance advance(const FullState&, FullAdvanceRequest) const;

  private:
    FullDefinition definition_;
    wheel_contact::FourWheelContact contact_;
    Preload preload_;
    std::string bytes_, hash_;
    void validateState(const FullState&, const ErrorContext&) const;
    FullStage evaluateAt(const FullState&, ErrorContext, bool rate,
                         const std::array<int, 4>* brakeSide = nullptr) const;
    std::unique_ptr<FullTrial> trialAt(const FullState&, double, const std::string&, const std::string&,
                                       const std::array<int, 4>* brakeSide = nullptr,
                                       StepProgress progress = {}, const FullStage* leftStage = nullptr) const;
};
} // namespace vehicle::component_suspension
