#pragma once
#include "vehicle/prototype_assembly.hpp"
#include <cstdint>

// REQ-038.5: enumeration only, not a solver/study scheduler. SI, B: X/Y/Z
// forward/left/up. Passing necessary constraints never proves dynamic feasibility.
namespace vehicle::prototype {
enum class SpaceRole { DiscreteComponent,
                       ContinuousPlacement,
                       ReadOnlyDerived,
                       UncertainSource };
enum class SpaceTarget { Component,
                         TranslationX,
                         TranslationY,
                         TranslationZ,
                         TotalMass,
                         CgX,
                         CgY,
                         CgZ,
                         Inertia,
                         SourceParameter };
SpaceRole spaceRole(SpaceTarget target);
enum class SpaceErrorCode { InvalidInput,
                            DuplicateTarget,
                            ReadOnlyTarget,
                            InvalidUnits,
                            InvalidDomain,
                            UnboundedDimension,
                            CartesianOverflow,
                            BudgetExceeded,
                            ResumeUnsupported,
                            InvalidRevision };
class SpaceError final : public std::invalid_argument {
  public:
    SpaceError(SpaceErrorCode code, std::string path);
    SpaceErrorCode code() const noexcept { return code_; }
    const std::string& path() const noexcept { return path_; }

  private:
    SpaceErrorCode code_;
    std::string path_;
};
struct ComponentChoice {
    ModelKey model;
    component::Parameter<component::Vector3> localCgM;
    component::Parameter<component::Tensor3> inertiaAtLocalCgKgM2;
};
struct DiscreteComponent {
    std::string instanceId;
    std::vector<ComponentChoice> choices;
};
struct ContinuousPlacement {
    std::string mountId;
    SpaceTarget target;
    std::string unit;
    std::optional<component::Range> bounds;
    std::size_t samples; // Uniform inclusive grid; one sample requires lo==hi.
};
struct UncertainInput {
    ModelKey model;
    ParameterId parameter; // Catalog value/source/domain retained, including missing.
};
struct SpaceModelVersion {
    std::string id, version, sha256;
    std::vector<std::string> componentModelIds; // Empty means all cases.
};
struct SpaceSourceFamily {
    std::string id, version, sha256;
    std::vector<std::string> sourceReferences; // Explicit original-source membership.
};
struct DesignSpaceInput {
    ComponentCatalog catalog;
    AssemblyDefinition assembly;
    std::vector<DiscreteComponent> components;
    std::vector<ContinuousPlacement> placements;
    std::vector<UncertainInput> uncertainInputs;
    std::vector<SpaceModelVersion> models;
    std::vector<SpaceSourceFamily> sourceFamilies;
};
// Validates both models through the real catalog. Modified values need a new
// key, source hash and source version. Modified OEM inputs also need a new model
// identity and non-official provenance; unchanged parents remain traceable.
ComponentModel revisedComponent(const ComponentModel& parent, ComponentModel candidate);
struct SpaceResume {
    std::string expansionId;
    std::size_t usedCases;
};
struct SpaceRequest {
    std::uint64_t seed;
    std::size_t maxCases; // Required nonzero bound, not an implicit study budget.
    std::optional<SpaceResume> resume;
};
struct SpaceUsage {
    std::size_t reservedCases = 0;
    bool expansionStarted = false;
    bool operator==(const SpaceUsage&) const = default;
};
struct SpaceResultBinding {
    std::string caseId;
    std::map<std::string, std::string> dependencies;
    bool operator==(const SpaceResultBinding&) const = default;
};
class DesignCase final {
  public:
    const PrototypeAssembly& assembly() const noexcept { return assembly_; }
    const SpaceResultBinding& resultBinding() const noexcept { return binding_; }
    const std::string& caseId() const noexcept { return binding_.caseId; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    // A result belongs to these exact finite inputs and dependency versions.
    bool acceptsResult(const SpaceResultBinding& result) const { return result == binding_; }

  private:
    friend class PrototypeDesignSpace;
    DesignCase(PrototypeAssembly assembly, std::map<std::string, std::string> dependencies, std::uint64_t seed);
    PrototypeAssembly assembly_;
    SpaceResultBinding binding_;
    std::string canonical_;
};
class PrototypeDesignSpace final {
  public:
    explicit PrototypeDesignSpace(DesignSpaceInput input);
    PrototypeDesignSpace(const PrototypeDesignSpace&) = delete;
    PrototypeDesignSpace& operator=(const PrototypeDesignSpace&) = delete;
    const DesignSpaceInput& input() const noexcept { return input_; }
    std::size_t caseCount() const noexcept { return count_; }
    SpaceUsage usage() const noexcept { return usage_; }
    // Single use. Usage is reserved BEFORE materialization and retained even
    // after failure. All resume requests (also duplicate/mismatched IDs) and
    // repeated expansions reject. Task20 must own persistent study accounting;
    // constructing a new space grants no solver/study restart entitlement.
    const std::vector<DesignCase>& expand(const SpaceRequest& request);

  private:
    DesignCase materialize(std::size_t ordinal, std::uint64_t seed) const;
    DesignSpaceInput input_;
    std::size_t count_ = 1;
    SpaceUsage usage_;
    std::vector<DesignCase> cases_;
};
} // namespace vehicle::prototype
