#pragma once
#include "vehicle/component_suspension.hpp"

// DES-036 / REQ-038.11. Pure, immutable, Qt/JSON-free numerical map interface.
// B: RH X forward/Y left/Z up. All forces act on sprung body at fixed Q from O.
namespace vehicle::prototype {
using AeroSix = std::array<double, 6>; // Cx,Cy,Cz,CMx,CMy,CMz; dimensionless
inline constexpr std::string_view aeroSchema = "prototype-sixwrench-cell-1";
inline constexpr std::string_view aeroFixtureProfile = "DES036-fixture-only-1";
inline constexpr AeroSix aeroCoefficientScales{.10, .05, .05, .01, .01, .01};
enum class AeroErrorCode {
    MissingData,
    InvalidData,
    IterationNotEstablished,
    GridNotQualified,
    QualityProfileUnapproved,
    InvalidFrame,
    InvalidUnits,
    HashMismatch,
    IdentityMismatch,
    OutsideCell,
    UnsupportedAttitude,
    UnsupportedAir,
    UnsupportedRate,
    ZeroRelativeSpeed,
    NonFiniteEvaluation
};
class AeroError final : public std::invalid_argument {
  public:
    AeroError(AeroErrorCode code, std::string path, std::string reason);
    AeroErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }

  private:
    AeroErrorCode code_;
    std::string path_;
};
enum class AeroDataKind { AssumedFixture,
                          RealCfd };
struct AeroIteration {
    unsigned iteration{};
    // Outer initial residual maxima: p,Ux,Uy,Uz,k,omega; never linear finals.
    std::optional<AeroSix> outerInitialResidual, coefficients;
    std::optional<double> inflowKgS, netBoundaryKgS;
};
struct AeroGrid {
    std::string id, familyId, configurationSha256, historySha256;
    // History digest is recomputed from canonical typed samples, not trusted.
    std::optional<double> cellSizeM;
    std::vector<AeroIteration> history;
};
std::string aeroHistoryBytes(const std::vector<AeroIteration>&);
struct AeroNode {
    std::string id;
    std::array<double, 6> condition{}; // U,beta,h,theta,phi,alpha, all canonical B
    std::array<AeroGrid, 3> grids;     // coarse, medium, fine; full six-load history
};
struct AeroDefinition {
    std::string schema, modelId, version, geometrySha256, configurationSha256;
    std::optional<AeroDataKind> dataKind;
    std::string qualityProfile;
    component::SourceRecord source;
    // Original source bytes, verified against source.sourceHash; never a path.
    // For fixtures these must describe the original assumed construction.
    std::string sourceBytes;
    std::string units;                       // Exact: SI;m;rad;m/s;kg/m3;m2;m2/s;dimensionless
    std::array<std::vector<double>, 6> axes; // size 1 is explicitly fixed
    std::optional<double> densityKgM3, kinematicViscosityM2S, areaM2, lengthM;
    std::optional<component::Tensor3> sourceToBody;
    std::optional<component::Vector3> sourceOriginBodyM, referencePointSourceM,
        heightPointBodyM;
    std::string referencePointId, heightPointId;
    // Explicit assumed-small-rate-1 bound; zero means rotation unsupported.
    std::optional<double> maxReducedAngularRate;
    std::vector<AeroNode> nodes; // full lattice, last axis varies fastest
};
struct AeroEnvironment {
    std::string stageId, geometrySha256;
    std::optional<component::Vector3> uniformWindWorldMps, groundPointWorldM,
        groundNormalWorld;
    std::optional<double> densityKgM3, kinematicViscosityM2S;
};
struct AeroEvaluation {
    std::string stageId, modelSha256;
    std::vector<std::string> nodeIds;
    std::array<double, 6> condition{};
    AeroSix coefficientsSource{};
    std::array<double, 36> wrenchJacobianCondition{};
    std::array<double, 18> wrenchJacobianRelativeWindBody{};
    AeroSix bodyPowerJacobianCondition{};
    component::Vector3 bodyPowerJacobianPointVelocityBody{}, bodyPowerJacobianAngularVelocityBody{};
    component::Vector3 pointBodyM{}, pointWorldM{}, pointVelocityWorldMps{},
        relativeVelocityBodyMps{}, forceBodyN{}, momentAtPointBodyNm{},
        momentAtSprungBodyNm{}, momentAtTotalCgBodyNm{};
    double bodyPowerW{}, airReferencePowerW{}, windTranslationPowerW{},
        totalCgSlipPowerW{};
};
class PrototypeAero final {
  public:
    explicit PrototypeAero(AeroDefinition);
    const AeroDefinition& definition() const noexcept { return definition_; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    const auto& gridLastDifferences() const noexcept { return gridDifferences_; }
    const auto& pointBodyM() const noexcept { return pointBodyM_; }
    // No solver mutation, cache, CFD or fallback. Current stage kinematics only.
    AeroEvaluation evaluate(const component_suspension::FullKinematics&,
                            const AeroEnvironment&) const;

  private:
    AeroDefinition definition_;
    std::vector<AeroSix> coefficients_, gridDifferences_;
    component::Vector3 pointBodyM_{};
    std::string canonical_, hash_;
};
} // namespace vehicle::prototype
