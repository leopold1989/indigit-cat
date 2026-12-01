#pragma once
#include "vehicle/prototype_application.hpp"
#include <filesystem>

namespace vehicle::app {
inline constexpr std::string_view guidedWheelTravelIdentity = "original-guided-wheel-travel-display-v1";
struct GuidedWheelTravel {
    component::WheelId wheel;
    component::Vector3 centerBodyM{}, springUpperBodyM{};
    component::Tensor3 carrierToBody{};            // row-major; columns are carrier unit axes in B
    double springTravelM{}, installationLengthM{}; // signed lM, positive shortens spring; excludes preload
    bool operator==(const GuidedWheelTravel&) const = default;
};
struct GuidedWheelTravelFrame {
    std::string configurationSha256, mechanicalSha256, snapshotSha256;
    std::uint64_t acceptedStep{};
    double timeS{};
    std::array<GuidedWheelTravel, 4> wheels;
    bool operator==(const GuidedWheelTravelFrame&) const = default;
};
// Only journal-owned accepted snapshots can be selected; worker/trial states have no entry.
// B: O_body origin, right-handed X forward/Y left/Z up. SI metres.
GuidedWheelTravelFrame guidedWheelTravelFrame(const PrototypeInteractiveSession&, std::size_t sample);
// New directory, one selected frame (default last). OBJ uses mm for FreeCAD's unitless
// mesh import; JSON retains SI metres. Marker dimensions are assumed display geometry.
void exportGuidedWheelTravel(const PrototypeInteractiveSession&, const std::filesystem::path&,
                             std::optional<std::size_t> sample = {});
} // namespace vehicle::app
