#pragma once
#include "vehicle/component_suspension.hpp"

namespace vehicle::prototype {
inline constexpr std::string_view dynamicsSchema = "prototype-guided-mechanical-config-1";
inline constexpr std::string_view dynamicsKinematics = "prototype-guided-seven-vertical-1";
inline constexpr std::string_view dynamicsMass = "prototype-partition-spin-cross-1";
struct MechanicalGeometry {
    component::Vector3 sprungCgM{}, totalCgM{};
    std::array<component::Vector3, 4> wheelCenterM{}, contactPointM{}, unsprungCgM{};
    std::array<component::Tensor3, 4> carrierToBody{};
    std::array<double, 4> loadedRadiusM{}, effectiveRadiusM{};
};
struct MechanicalMass {
    double sprungKg{}, totalMassKg{};
    std::array<double, 4> unsprungKg{}, spinInertiaKgM2{};
    component::Tensor3 sprungInertiaAtCgKgM2{};
    std::array<component::Tensor3, 4> lockedInertiaAtUnsprungCgKgM2{};
};
struct MechanicalReference {
    MechanicalGeometry geometry;
    MechanicalMass mass;
};
MechanicalReference mechanicalReference(const wheel_contact::ContactDefinition&);

class PrototypeDynamics final {
  public:
    explicit PrototypeDynamics(component_suspension::FullDefinition);
    const auto& definition() const noexcept { return mechanics_.definition(); }
    const auto& canonicalBytes() const noexcept { return mechanics_.canonicalBytes(); }
    const auto& configurationSha256() const noexcept { return mechanics_.configurationSha256(); }
    const auto& preload() const noexcept { return mechanics_.preload(); }
    auto initialize(const component_suspension::FullInitial& s) const { return mechanics_.initialize(s); }
    auto deriveKinematics(const component_suspension::FullState& s, std::string id) const { return mechanics_.deriveKinematics(s, std::move(id)); }
    auto evaluate(const component_suspension::FullState& s, std::string id) const { return mechanics_.evaluate(s, std::move(id)); }
    auto evaluateCoupled(const component_suspension::FullState& s, component_suspension::ErrorContext c,
                         const std::array<int, 4>& side) const { return mechanics_.evaluateCoupled(s, std::move(c), side); }
    double nextTimeBoundary(double t, double target) const { return mechanics_.nextTimeBoundary(t, target); }
    void checkAccepted(const component_suspension::FullState& s, const component_suspension::FullStage& stage,
                       const component_suspension::ErrorContext& c) const { mechanics_.checkAccepted(s, stage, c); }
    static std::size_t evaluationScratchBytes() noexcept { return component_suspension::SevenVerticalVehicle::evaluationScratchBytes(); }
    auto trial(const component_suspension::FullState& s, double h, std::string id) const { return mechanics_.trial(s, h, std::move(id)); }
    auto advance(const component_suspension::FullState& s, component_suspension::FullAdvanceRequest r) const { return mechanics_.advance(s, std::move(r)); }

  private:
    component_suspension::SevenVerticalVehicle mechanics_;
};
} // namespace vehicle::prototype
