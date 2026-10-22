#pragma once
#include <array>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

// DES-031: reference data only. SI, right-handed B: X forward, Y left, Z up.
// O is the fixed ground projection of reference total CG; no forces or state commits.
namespace vehicle::component {
inline constexpr std::string_view definitionSchema = "component-vehicle-config-1";
inline constexpr std::string_view geometryContract = "component-reference-geometry-1";
inline constexpr std::string_view massContract = "component-mass-partition-1";
using Vector3 = std::array<double, 3>;
using Tensor3 = std::array<double, 9>; // row-major, signed inertia elements, kg*m^2
enum class WheelId { FL = 0,
                     FR = 1,
                     RL = 2,
                     RR = 3 };
enum class WheelSide { Left,
                       Right };
enum class Source { OfficialSpec,
                    Measured,
                    Calibrated,
                    Estimated,
                    Assumed };
enum class SourcePolicy { Exploratory,
                          Scientific };
enum class ErrorCode {
    UnknownSchema,
    MissingParameter,
    MissingSource,
    MissingDomain,
    MissingInertiaReference,
    UnknownSource,
    InvalidSourceHash,
    SourceIdentityMismatch,
    InvalidSource,
    InvalidUnits,
    InvalidReference,
    NonFiniteParameter,
    InvalidParameter,
    InvalidDomain,
    OutOfParameterDomain,
    InvalidGeometry,
    InvalidMass,
    InvalidInertia,
    IllConditionedInertia,
    InertiaCheckFailed,
    InconsistentGeometry,
    InconsistentMass,
    InconsistentInertia,
    DerivedOverflow,
    UnmappableField
};
std::string_view errorCodeName(ErrorCode code);
class ComponentError final : public std::invalid_argument {
  public:
    ComponentError(ErrorCode code, std::string fieldPath, std::string reason);
    ErrorCode code() const noexcept { return code_; }
    const std::string& fieldPath() const noexcept { return fieldPath_; }

  private:
    ErrorCode code_;
    std::string fieldPath_;
};
std::string_view sourceName(Source source);
Source sourceFromString(std::string_view text);
struct Range {
    double lo, hi;
    bool operator==(const Range&) const = default;
};
struct CalibrationRecord {
    std::string method, calibrationGroup, calibrationHash;
    std::vector<std::string> calibrationRuns;
    std::string holdoutGroup, holdoutHash;
    std::vector<std::string> holdoutRuns;
};
struct SourceRecord {
    std::optional<Source> source;
    std::string sourceReference, sourceHash, applicableIdentity, sourceVersion;
    std::string originalUnits, siUnits, conversionReference;
    std::string frame, referencePoint, quantityDefinition;
    std::string extractionDate, licenseStatus, uncertainty, domainReference;
    std::vector<Range> valueRangeSI;
    std::optional<CalibrationRecord> calibration;
    std::string fixedConstraint;
};
template <class T>
struct Parameter {
    std::optional<T> value;
    std::optional<SourceRecord> source;
};
struct ParameterDomain {
    std::string domainId, version, referenceIdentity, loadingId;
    std::optional<SourcePolicy> policy;
    std::string purpose, referenceRoad;
    std::optional<std::array<double, 4>> referenceRollPitchSteerCamberRad;
    std::string referenceConvention, unsupportedCombinations;
    bool mathematicalFixture = false;
    std::map<std::string, std::vector<Range>> ranges;
};
struct GeometryDefinition {
    Parameter<double> aM, bM, frontTrackM, rearTrackM, totalCgHeightM;
};
struct MassDefinition {
    Parameter<double> sprungKg;
    Parameter<Tensor3> sprungInertiaAtCgKgM2;
};
struct WheelDefinition {
    Parameter<double> unsprungKg, loadedRadiusM, effectiveRadiusM;
    Parameter<Vector3> unsprungCgFromCenterM;
    Parameter<Tensor3> lockedInertiaAtUnsprungCgKgM2;
    Parameter<double> spinInertiaKgM2;
};
struct RedundantAssertions {
    std::optional<Parameter<double>> wheelbaseM, frontStaticLoadFraction, totalMassKg;
    std::optional<Parameter<Vector3>> sprungCgM, totalCgM;
    std::optional<Parameter<Tensor3>> totalLockedInertiaAtCgKgM2;
    std::array<std::optional<Parameter<Vector3>>, 4> wheelCenterM, contactPointM, unsprungCgM;
};
struct VehicleDefinition {
    std::string identity, configurationId, loadingId;
    std::string definitionSchema, geometryContract, massContract;
    std::optional<ParameterDomain> domain;
    GeometryDefinition geometry;
    MassDefinition mass;
    std::array<WheelDefinition, 4> wheels;
    RedundantAssertions assertions;
};
struct Derivation {
    std::string formulaId;
    std::vector<std::string> parentPaths; // references provenance().inputs by owning path
    std::string configurationSha256;
};
template <class T>
struct Derived : Derivation {
    T value;
};
struct Provenance {
    std::map<std::string, SourceRecord> inputs;
    std::map<std::string, Derivation> derived;
};
struct ReferenceGeometry {
    double aM, bM, frontTrackM, rearTrackM, totalCgHeightM;
    Derived<double> wheelbaseM, frontStaticLoadFraction;
    Vector3 totalCgM;
    Derived<Vector3> sprungCgM;
    std::array<Vector3, 4> contactPointM, wheelCenterM, unsprungCgM;
    std::array<double, 4> effectiveRadiusM, loadedRadiusM;
    const Vector3& frontContactPoint(WheelSide side) const;
    const Vector3& rearContactPoint(WheelSide side) const;
};
struct InertiaDiagnostic {
    std::string fieldPath;
    double normalizationScaleKgM2, symmetryResidual, conditionNumber;
    double secondMomentMinimumEigenvalue, reconstructionResidual, orthogonalityResidual;
    unsigned inertiaSweeps, secondMomentSweeps;
};
struct MassProperties {
    double sprungKg;
    std::array<double, 4> unsprungKg, spinInertiaKgM2;
    Derived<double> totalMassKg;
    Vector3 totalCgM;
    Tensor3 sprungInertiaAtCgKgM2;
    std::array<Tensor3, 4> lockedInertiaAtUnsprungCgKgM2;
    Derived<Tensor3> totalLockedInertiaAtCgKgM2;
    std::vector<InertiaDiagnostic> inertiaDiagnostics;
};
struct StaticAxleLoads {
    double frontN, rearN; // +Z normal support at front/rear axle, flat reference only
};
class ComponentVehicle final {
  public:
    explicit ComponentVehicle(VehicleDefinition definition);
    const VehicleDefinition& definition() const noexcept { return definition_; }
    const ReferenceGeometry& geometry() const noexcept { return geometry_; }
    const MassProperties& massProperties() const noexcept { return mass_; }
    const Provenance& provenance() const noexcept { return provenance_; }
    const std::string& canonicalBytes() const noexcept { return canonicalBytes_; }
    const std::string& configurationSha256() const noexcept { return sha256_; }
    StaticAxleLoads staticAxleLoads(double gravityMps2) const;
    double referenceGravityPotentialJ(double gravityMps2) const;

  private:
    VehicleDefinition definition_;
    ReferenceGeometry geometry_{};
    MassProperties mass_{};
    Provenance provenance_;
    std::string canonicalBytes_, sha256_;
};
} // namespace vehicle::component
