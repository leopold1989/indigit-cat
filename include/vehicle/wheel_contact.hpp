#pragma once
#include "vehicle/component_vehicle.hpp"
#include "vehicle/prototype_assembly.hpp"
#include "vehicle/tire.hpp"
#include <array>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

// DES-032, SI and B: X forward/Y left/Z up. Pure stage evaluation; no force application.
namespace vehicle::wheel_contact {
using component::Tensor3;
using component::Vector3;
using component::WheelId;
inline constexpr std::string_view configSchema = "wheel-contact-config-1";
inline constexpr std::string_view lowSpeedContract = "forward-max-den-0p5-1";
inline constexpr std::string_view kinematicsContract = "contact-reference-line-1";
inline constexpr std::string_view radiusWrenchContract = "effective-radius-contact-couple-1";
inline constexpr std::string_view coefficientConvention = "OCD-94f8fb1-SI-N-rad";
inline constexpr std::string_view canonicalSide = "C-left-positive-Y-no-mirror-1";
enum class ErrorCode { UnknownSchema,
                       MissingClosure,
                       InvalidClosure,
                       MissingCoefficients,
                       NonFiniteCoefficient,
                       MissingSource,
                       InvalidSource,
                       InvalidSourceHash,
                       SourceIdentityMismatch,
                       MissingKinematics,
                       InvalidReference,
                       NonFiniteInput,
                       InvalidContactFrame,
                       InvalidContactGeometry,
                       NonPositiveLoad,
                       ReverseContactVelocity,
                       OutOfDomain,
                       MissingDomain,
                       ForceEvaluationFailed,
                       NonFiniteEvaluation,
                       NonPassiveContact };
std::string_view errorCodeName(ErrorCode code);
class WheelContactError final : public std::invalid_argument {
  public:
    WheelContactError(ErrorCode code, std::string path, std::optional<WheelId> wheelId, std::string reason);
    ErrorCode code() const noexcept { return code_; }
    const std::string& fieldPath() const noexcept { return path_; }
    std::optional<WheelId> wheelId() const noexcept { return wheelId_; }
    const std::string& reason() const noexcept { return reason_; }

  private:
    ErrorCode code_;
    std::string path_;
    std::optional<WheelId> wheelId_;
    std::string reason_;
};
struct ContactDomain {
    std::string domainId, version, identity, evidenceReference, evidenceNature;
    std::optional<component::Range> normalLoadN, vxMps, vyMps, omegaRadS, kappa, alphaPublicRad, gammaRad,
        temperatureK, pressurePa, currentLoadedRadiusM, effectiveRadiusM;
};
struct TireDefinition {
    std::optional<WheelId> wheelId;
    std::string identity;
    std::optional<tire::TireModel> model;
    // Named optional bindings distinguish absence from explicit NaN, including unused fields.
    std::map<std::string, std::optional<double>> coefficientBindings;
    std::string coefficientConvention, canonicalSide;
    std::vector<WheelId> installationWheelIds;
    std::optional<component::SourceRecord> source;
    std::optional<ContactDomain> domain;
};
// Draft-only: binds a named value and its TireModel member together; never supplies defaults.
void bindCoefficient(TireDefinition& definition, std::string_view name, double value);
struct ContactDefinition {
    std::string schema, configurationId;
    std::optional<component::ComponentVehicle> component;
    std::array<std::optional<TireDefinition>, 4> wheels;
    std::string lowSpeedContract, kinematicsContract, radiusWrenchContract;
    component::Parameter<double> vEpsilonMps;
    std::optional<component::SourceRecord> kinematicsSource, radiusClosureSource;
    std::optional<prototype::PrototypeAssembly> assembly;
    const std::string& geometryIdentity() const;
    double loadedRadiusM(std::size_t wheel) const;
    double effectiveRadiusM(std::size_t wheel) const;
};
struct ReferenceMotion {
    std::string pointId;
    std::optional<Vector3> pointB, linearVelocityB, pointRateInB, bodyAngularVelocityB;
    bool operator==(const ReferenceMotion&) const = default;
};
struct WheelContactInput {
    std::optional<WheelId> wheelId;
    std::optional<Vector3> wheelCenterB, wheelCenterRateInB, contactPointB, normalB, rollingHeadingB, axleB, carrierAngularVelocityB;
    std::optional<double> spinRelativeRadS;
    std::optional<Vector3> roadVelocityAtContactB;
    std::optional<double> normalLoadN, tireTemperatureK, tirePressurePa;
    bool operator==(const WheelContactInput&) const = default;
};
struct ContactStage {
    std::string configurationSha256, stageId;
    std::optional<double> timeS;
    std::optional<ReferenceMotion> referenceMotion;
    std::array<WheelContactInput, 4> wheels;
    bool operator==(const ContactStage&) const = default;
};
struct WheelEvaluation {
    WheelId wheelId;
    std::string referencePointId;
    Vector3 wheelCenterB, contactPointB, referencePointB;
    Tensor3 contactToBody; // row-major matrix with columns ex,ey,n; C components -> B
    Vector3 axleB;
    double gammaRad, currentLoadedRadiusM, effectiveRadiusM;
    Vector3 wheelCenterVelocityB, transportVelocityB;
    double vxMps, vyMps, omegaRadS, spinRelativeRadS, qRadS, denominatorMps, slipNumeratorMps, kappa, alphaPublicRad;
    double normalLoadN, tireTemperatureK, tirePressurePa;
    std::string normalLoadRole = "input_only", temperaturePressureModel = "domain-only-1";
    tire::Forces forceC;
    Vector3 tangentialForceB; // N at P, no second normal force
    Vector3 radiusCoupleBNm, momentAtWheelCenterBNm, momentAtReferenceBNm;
    // The assumed free couple and spin projection describe ONE contact wrench, not MF native My/Mz.
    double tauSpinNm, wheelPowerW, roadPowerW, relativePowerW, dissipationW, radiusCouplePowerW;
    bool mfAligningMomentSupported = false;
};
struct ContactEvaluation {
    std::string stageId, configurationSha256;
    double timeS;
    std::array<WheelEvaluation, 4> wheels;
};
class FourWheelContact final {
  public:
    explicit FourWheelContact(ContactDefinition definition);
    const ContactDefinition& definition() const noexcept { return definition_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    const std::string& canonicalBytes() const noexcept { return bytes_; }
    ContactEvaluation evaluate(const ContactStage& stage) const;

  private:
    ContactDefinition definition_;
    std::string bytes_, hash_;
};
} // namespace vehicle::wheel_contact
