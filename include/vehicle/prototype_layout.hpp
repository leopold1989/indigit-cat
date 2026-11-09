#pragma once
#include "vehicle/prototype_assembly.hpp"

namespace vehicle::prototype {
inline constexpr std::string_view layoutAlgorithm = "prototype-layout-des063-1";
enum class LayoutVerdict { Pass,
                           Fail,
                           Unknown,
                           Inapplicable };
enum class LayoutExecution { Complete,
                             MissingInput,
                             Failed };
enum class LayoutKind { AllowedSpace,
                        Ground,
                        Pair };
enum class LayoutRelation { Unknown,
                            Inside,
                            Outside,
                            Above,
                            Below,
                            Separated,
                            Penetration,
                            TouchOrWithinTolerance };
enum class LayoutMetric { ContainmentMargin,
                          CornerPlaneDistance,
                          AabbEuclideanDistance,
                          AabbAxisExit };
enum class LayoutBasis { OriginalEngineering,
                         DisplayIllustration,
                         ManufacturerCad };
enum class LayoutErrorCode { InvalidMetadata,
                             InvalidUnits,
                             InvalidBinding,
                             InvalidBox,
                             InvalidPlane,
                             InvalidTarget,
                             DuplicateId,
                             UnknownInstance,
                             InvalidOverlap };
class LayoutError final : public std::invalid_argument {
  public:
    LayoutError(LayoutErrorCode code, std::string path);
    LayoutErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }

  private:
    LayoutErrorCode code_;
    std::string path_;
};
struct LayoutMetadata {
    std::string id, version, sourceHash, sourceReference, license, domain;
    std::string assemblySha256, frame, referencePoint, unit;
    std::optional<component::Source> source;
};
struct LayoutBox {
    component::Vector3 lowerM, upperM;
};
struct LayoutEnvelope {
    std::string instanceId;
    std::optional<LayoutBox> localBox;
    std::optional<LayoutMetadata> metadata;
    std::optional<LayoutBasis> basis;
    std::string coverage;
};
struct LayoutSpace {
    LayoutBox box;
    LayoutMetadata metadata;
    LayoutBasis basis;
};
struct LayoutGroundPlane {
    component::Vector3 normalB; // Unit, dimensionless, positive B/Z component.
    double offsetM;             // n_B dot x_B = offsetM; upper side is allowed.
    std::string normalUnit, referencePoseId;
    LayoutMetadata metadata;
    LayoutBasis basis;
};
struct LayoutScalar {
    double valueM;
    LayoutMetadata metadata;
};
struct LayoutInstanceTargets {
    std::string instanceId;
    std::optional<LayoutScalar> allowedSpaceM, groundM;
};
struct LayoutPairTarget {
    std::string first, second;
    std::optional<LayoutScalar> clearanceM;
};
struct LayoutOverlapGroup {
    LayoutMetadata metadata;
    std::vector<std::string> members;
    std::string reason;
};
struct LayoutDefinition {
    std::string assemblySha256;
    std::vector<LayoutEnvelope> envelopes;
    std::optional<LayoutSpace> allowedSpace;
    std::optional<LayoutGroundPlane> ground;
    std::optional<LayoutScalar> epsilonM;
    std::vector<LayoutInstanceTargets> instanceTargets;
    std::vector<LayoutPairTarget> pairTargets;
    std::optional<std::vector<LayoutOverlapGroup>> overlapGroups;
};
struct LayoutWitness {
    std::string label;
    component::Vector3 firstB;
    std::optional<component::Vector3> secondB;
};
struct LayoutPlacement {
    std::string instanceId;
    std::optional<std::string> envelopeId;
    std::optional<std::array<component::Vector3, 8>> cornersB;
    std::optional<LayoutBox> aabbB;
    LayoutExecution execution = LayoutExecution::MissingInput;
    std::string diagnostic;
};
struct LayoutConstraint {
    std::string id, assemblySha256, frame = "B", unit = "m";
    LayoutKind kind;
    std::vector<std::string> instanceIds;
    std::vector<std::optional<std::string>> envelopeIds;
    std::optional<std::string> boundaryId;
    LayoutVerdict verdict = LayoutVerdict::Unknown;
    LayoutExecution execution = LayoutExecution::MissingInput;
    LayoutRelation relation = LayoutRelation::Unknown;
    LayoutMetric metric;
    std::optional<double> distanceM, targetM, residualM, epsilonM;
    std::optional<std::array<double, 6>> faceMarginsM;
    std::optional<component::Vector3> axisGapsM, positiveGapsM;
    std::vector<LayoutWitness> witnesses;
    std::vector<std::string> overlapGroupIds, overlapReasons, diagnostics;
};
class PrototypeLayout final {
  public:
    PrototypeLayout(PrototypeAssembly assembly, LayoutDefinition definition);
    const PrototypeAssembly& assembly() const noexcept { return assembly_; }
    const LayoutDefinition& input() const noexcept { return definition_; }
    const auto& placements() const noexcept { return placements_; }
    const auto& constraints() const noexcept { return constraints_; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    LayoutVerdict verdict() const noexcept { return verdict_; }
    bool complete() const noexcept { return complete_; }
    // Pass means only DES-063's frozen reference envelope screening, within
    // supplied epsilon. AABB conflicts are potential interference, not collision
    // depth; no manufacturing, dynamic sweep or scientific acceptance is implied.
    bool screeningPassed() const noexcept { return complete_ && verdict_ == LayoutVerdict::Pass; }

  private:
    PrototypeAssembly assembly_;
    LayoutDefinition definition_;
    std::vector<LayoutPlacement> placements_;
    std::vector<LayoutConstraint> constraints_;
    std::string canonical_, hash_;
    LayoutVerdict verdict_ = LayoutVerdict::Unknown;
    bool complete_ = false;
};
} // namespace vehicle::prototype
