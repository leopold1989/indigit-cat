#pragma once
#include "vehicle/prototype_stage_ports.hpp"
#include <array>
#include <optional>
#include <string>
#include <vector>

// Task 17 interface gate. DES-036's quality profile stays PROPOSED/UNFROZEN.
// This module admits explicit assumed fixture_only requests for the wrench
// transform and does not approve real CFD, holdout, or scientific validity.
namespace vehicle::prototype {
inline constexpr std::string_view aeroModuleSchema = "prototype-sixwrench-cell-1";

enum class AeroErrorCode {
    MissingData = 0,
    MissingWrench = 1,
    IterationNotEstablished = 2,
    GridUnqualified = 3,
    QualityProfileUnapproved = 4,
    InvalidFrame = 5,
    InvalidHash = 6,
    OutsideDomain = 7,
    UnsupportedAttitude = 8,
    DuplicateApplication = 9,
};

class AeroError final : public std::invalid_argument {
  public:
    AeroError(AeroErrorCode, std::string path, std::string reason);
    AeroErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }
    const std::string& reason() const noexcept { return reason_; }

  private:
    AeroErrorCode code_;
    std::string path_, reason_;
};

enum class AeroRequestKind { PrescribedFixture,
                             GridQualifiedFixture };

struct AeroVector {
    double x = 0, y = 0, z = 0;
};
struct AeroCoefficients {
    double cx = 0, cy = 0, cz = 0, cmx = 0, cmy = 0, cmz = 0;
    bool cxPresent = true, cyPresent = true, czPresent = true;
    bool cmxPresent = true, cmyPresent = true, cmzPresent = true;
};
struct IterationRecord {
    AeroCoefficients coefficient;
    std::array<double, 6> initialResidual{}; // p, Ux, Uy, Uz, k, omega
    double massImbalanceRatio = 0;
};
struct GridHistory {
    std::string geometryHash, configHash;
    AeroVector referencePoint;
    double areaM2 = 0, lengthM = 0, densityKgM3 = 0;
    std::vector<IterationRecord> records; // 2000 outer iterations, index 0 = iteration 1
};
struct AeroDomain {
    bool pitchActive = false, rollActive = false, alphaActive = false;
    double fixedPitchRad = 0, fixedRollRad = 0, fixedAlphaRad = 0;
    double speedLo = 0, speedHi = 0, betaLo = 0, betaHi = 0, heightLo = 0, heightHi = 0;
    bool cellComplete = true;
};
struct AeroKinematics {
    AeroVector sprungCgB, totalCgB;
    AeroVector velocityAtQB, angularVelocityB, totalCgVelocityB, uniformWindB;
    bool uniformWind = true;
};
struct AeroDefinition {
    std::string schema = std::string(aeroModuleSchema);
    std::optional<component::Source> provenance;
    bool realPackage = false;
    std::string qualityProfile;
    std::array<double, 9> sourceToBody{1, 0, 0, 0, 1, 0, 0, 0, 1};
    AeroVector originOffsetB, sourcePoint;
    bool anglesInDegrees = false;
    AeroRequestKind kind = AeroRequestKind::PrescribedFixture;
    AeroCoefficients sourceCoefficients;
    bool directForce = false;
    AeroVector directForceN, directMomentNm;
    double densityKgM3 = 0, speedMps = 0, areaM2 = 0, lengthM = 0;
    AeroKinematics motion;
    AeroDomain domain;
    double querySpeedMps = 0, queryBetaRad = 0, queryHeightM = 0;
    double queryPitchRad = 0, queryRollRad = 0, queryAlphaRad = 0;
    std::vector<GridHistory> grids; // coarse, mid, fine when a grid fixture is requested
    std::string bytes, declaredHash;
    int priorApplications = 0;
    bool repeatMomentTransfer = false;
};
struct AeroEvaluation {
    AeroVector pointB, forceB, consumedMomentB;
    AeroVector reportedMomentAtSprungCgB, reportedMomentAtTotalCgB;
    AeroVector totalCgSlipB;
    double bodyPowerW = 0, airReferencePowerW = 0, windTranslationPowerW = 0, totalCgSlipPowerW = 0;
    int forceApplications = 0, momentApplications = 0;
    std::string momentReference = "Q";
    std::string admission = "fixture_only_unvalidated";
    bool scientificValidated = false;
    bool realMapEligible = false;
    bool iterationEstablished = false;
    bool gridQualified = false;
    AeroCoefficients admittedSourceCoefficients;
};

// A constant, explicitly assumed wrench at body-fixed Q. Bounds are for the
// live stage query in U, beta, height above the common road, pitch, roll, alpha.
struct PrescribedAeroFixture {
    component::Vector3 pointB, forceB, momentAtQBNm, windWorldMps;
    std::array<component::Range, 6> domain;
};

class PrescribedAeroStagePort final : public StagePortProvider {
  public:
    PrescribedAeroStagePort(PrescribedAeroFixture, component::SourceRecord, component::Range timeS);
    const StagePortDescriptor& descriptor() const noexcept override { return descriptor_; }
    const std::string& canonicalBytes() const noexcept override { return canonical_; }
    std::unique_ptr<const StagePortProvider> frozenCopy() const override;
    StagePortContribution evaluate(const StagePortInput&) const override;

  private:
    PrescribedAeroFixture fixture_;
    StagePortDescriptor descriptor_;
    std::string canonical_;
};

// Canonical fixture bytes exclude the seal itself. Admission recomputes them.
std::string canonicalAeroBytes(const AeroDefinition&);
[[nodiscard]] AeroEvaluation admitPrototypeAero(const AeroDefinition&);
} // namespace vehicle::prototype
