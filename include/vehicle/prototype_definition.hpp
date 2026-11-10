#pragma once
#include "vehicle/prototype_assembly.hpp"
#include <cstdint>

namespace vehicle::prototype {
inline constexpr std::string_view prototypeDefinitionSchema = "prototype-definition-1";
enum class CapabilityState { Supported,
                             Unsupported,
                             Unverified };
enum class PortKind { Shaft,
                      Dc,
                      Thermal,
                      Wrench };
struct DefinitionCapability {
    std::string id, version, reason;
    CapabilityState state;
    std::vector<std::string> dependencies; // Field/source-domain references, not runtime admission.
};
struct DefinitionPort {
    std::string id, instanceId, version, frame, referencePoint, positiveDirection;
    PortKind kind;
    std::string effortUnit, flowUnit, domainReference;
    std::optional<std::string> connectedPortId;
    std::vector<std::string> includedLossIds;
};
struct StateTolerance {
    std::string id, unit;
    double absolute, relative;
};
struct DefinitionSolver {
    std::string id, version, stateContract;
    double maxStepS, eventTimeToleranceS, eventStateTolerance;
    std::uint64_t maxTrials, maxRejects;
    std::vector<StateTolerance> tolerances; // Named frozen slots; no implied missing scales.
};
struct DefinitionContracts {
    std::string geometry, mass, state, jointEvaluation, commit;
};
struct DefinitionInput {
    CatalogDomain domain;
    std::vector<ComponentModel> models;
    std::vector<ComponentInstance> instances;
    AssemblyDefinition assembly;
    DefinitionContracts contracts;
    std::vector<DefinitionPort> ports;
    DefinitionSolver solver;
    std::vector<DefinitionCapability> capabilities;
};
// REQ-038.6 / DES-062: by-value immutable declaration. Construction checks data
// and reference geometry only. It neither admits a runtime solver nor computes
// feasibility/scientific approval. No JSON, filesystem, Qt or mutable solver state.
class PrototypeDefinition final {
  public:
    explicit PrototypeDefinition(DefinitionInput input);
    PrototypeDefinition(const PrototypeDefinition&) = default;
    PrototypeDefinition(PrototypeDefinition&&) = default;
    PrototypeDefinition& operator=(const PrototypeDefinition&) = delete;
    PrototypeDefinition& operator=(PrototypeDefinition&&) = delete;
    const DefinitionInput& input() const noexcept { return input_; }
    const PrototypeAssembly& assembly() const noexcept { return assembly_; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }

  private:
    DefinitionInput input_;
    PrototypeAssembly assembly_;
    std::string canonical_, hash_;
};
} // namespace vehicle::prototype
