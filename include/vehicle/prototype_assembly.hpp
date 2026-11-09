#pragma once
#include "vehicle/prototype_catalog.hpp"
#include <variant>

// DES-062 / REQ-038.2. SI; fixed O, B: X forward, Y left, Z up.
namespace vehicle::prototype {
inline constexpr component::Tensor3 identityRotation{1, 0, 0, 0, 1, 0, 0, 0, 1};
enum class MassGroup { Sprung,
                       FL,
                       FR,
                       RL,
                       RR };
enum class MassShape { Rigid,
                       PointMass,
                       Aggregate };
enum class AssemblyErrorCode { DuplicateMassOwnership,
                               MissingMassCoverage,
                               InvalidRotation,
                               InvalidTopology,
                               UnsupportedLegacyGeometry,
                               MissingRotorPartition,
                               InvalidRotorPartition };
class AssemblyError final : public std::invalid_argument {
  public:
    AssemblyError(AssemblyErrorCode code, std::vector<std::string> paths);
    AssemblyErrorCode code() const noexcept { return code_; }
    const std::vector<std::string>& paths() const noexcept { return paths_; }

  private:
    AssemblyErrorCode code_;
    std::vector<std::string> paths_;
};
struct AssemblyMount {
    std::string id, parentId; // Empty parent means B; one parent per node.
    // x_parent = translationM + rotation * x_local. Sources: parent frame,
    // reference O_parent (B/O for a root); applicableIdentity = assembly identity.
    component::Parameter<component::Tensor3> rotation;
    component::Parameter<component::Vector3> translationM;
};
struct AssemblyMassElement {
    std::string instanceId, massElementId, mountId;
    MassGroup group = MassGroup::Sprung;
    MassShape shape = MassShape::Rigid;
    // Mass comes exclusively from this catalog instance's model, never a copy.
    // Sources: model identity, F/O_F for CG, F/CG_F for inertia.
    component::Parameter<component::Vector3> localCgM;
    component::Parameter<component::Tensor3> inertiaAtLocalCgKgM2;
    // Aggregate leaves must explicitly identify all physical instances covered.
    // Ordinary leaves cover their own instance. Covered members are descriptors,
    // not additional counted leaves. Every covered ID must resolve in the catalog.
    std::optional<std::vector<std::string>> coveredInstanceIds;
};
struct RotorPartition {
    // Balanced axisymmetric subset already contained in the unsprung rigid body.
    component::Parameter<double> massKg, transverseInertiaKgM2;
};
struct AssemblyWheel {
    std::string mountId; // Carrier frame: spin axis +Y; installation may be arbitrary.
    // Sources: assembly identity, carrier frame mountId, reference O_mountId.
    component::Parameter<component::Vector3> centerM, contactM;
    component::Parameter<double> loadedRadiusM, effectiveRadiusM, spinInertiaKgM2;
    std::optional<RotorPartition> rotor;
};
struct AssemblyDefinition {
    std::string identity, configurationId, loadingId;
    std::vector<AssemblyMount> mounts;
    std::vector<AssemblyMassElement> elements;
    std::array<AssemblyWheel, 4> wheels; // FL, FR, RL, RR; no symmetry assumption.
};
struct AssemblyGroupProperties {
    double massKg = 0;
    component::Vector3 cgM{};             // B, about fixed O
    component::Tensor3 inertiaAtCgKgM2{}; // B, locked, includes spin subset once
};
struct AssemblyWheelGeometry {
    component::Vector3 centerM{}, contactM{}, spinAxisB{};
    component::Tensor3 carrierToB{};
    double loadedRadiusM = 0, effectiveRadiusM = 0, spinInertiaKgM2 = 0;
};
struct LegacyAssemblyInput {
    component::ComponentVehicle vehicle;
    std::array<std::string, 5> instanceIds; // Aggregate sprung + four unsprung.
};
class PrototypeAssembly final {
  public:
    PrototypeAssembly(ComponentCatalog catalog, AssemblyDefinition definition);
    // Keeps the original v1 definition/hash/sources by value. Catalog masses must
    // match all five explicit aggregate instances; no internal parts are invented.
    static PrototypeAssembly fromLegacy(ComponentCatalog catalog, LegacyAssemblyInput input);
    const auto& input() const noexcept { return input_; }
    const ComponentCatalog& catalog() const noexcept { return catalog_; }
    const auto& groups() const noexcept { return groups_; }
    const AssemblyGroupProperties& total() const noexcept { return total_; }
    const auto& wheels() const noexcept { return wheels_; }
    const auto& inertiaDiagnostics() const noexcept { return diagnostics_; }
    const std::string& canonicalBytes() const noexcept { return canonical_; }
    const std::string& configurationSha256() const noexcept { return hash_; }
    // Explicit source/domain mapping supplied by the consumer. All v1 validation
    // executes, then every physical field is compared. Never projects geometry.
    component::ComponentVehicle toLegacy(component::VehicleDefinition mapping) const;
    component::ComponentVehicle toLegacy() const; // Only a preserved v1 input.
    // Separate dynamic admission: missing rotor split is unverified, not guessed.
    void validateRotorPartitions() const;

  private:
    PrototypeAssembly(ComponentCatalog catalog, LegacyAssemblyInput input);
    void freezeIdentity();
    ComponentCatalog catalog_;
    std::variant<AssemblyDefinition, LegacyAssemblyInput> input_;
    std::array<AssemblyGroupProperties, 5> groups_{};
    AssemblyGroupProperties total_{};
    std::array<AssemblyWheelGeometry, 4> wheels_{};
    std::vector<component::InertiaDiagnostic> diagnostics_;
    std::string canonical_, hash_;
};
} // namespace vehicle::prototype
