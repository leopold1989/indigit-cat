#pragma once
#include "vehicle/prototype_application.hpp"

namespace vehicle::app::joint {
namespace f = component_suspension;
namespace p = prototype;
inline constexpr std::size_t socSlot = 38, chargeSlot = 39, dcSlot = 40, drawSlot = 41,
                             returnSlot = 42, ohmicSlot = 43, temperatureSlot = 44, heatSlot = 45, boundarySlot = 48;
using Vector = std::array<double, 49>;
inline constexpr std::array<const char*, 3> heatOwners{"powertrain-source", "transmission", "battery-ohmic"};
struct System {
    const PrototypeSessionDefinition& definition;
    const p::PrototypeDynamics& mechanical;
    const std::optional<p::BatteryModel>& battery;
    const std::optional<p::ThermalModel>& thermal;
};
struct Stage {
    f::FullStage mechanical;
    Vector rhs{};
    double ratePerS{};
};
struct Evaluation {
    f::ErrorContext context;
    std::array<int, 4> brakeSide{};
};
Vector pack(const PrototypeSnapshot::Data&);
PrototypeSnapshot::Data unpack(const PrototypeSnapshot::Data&, const Vector&, double timeS);
Stage evaluate(const System&, const PrototypeSnapshot::Data&, const Evaluation&);
double errorScale(const System&, std::size_t slot, double before, double after);
class Failure final : public std::runtime_error {
  public:
    Failure(std::string message, std::shared_ptr<const PrototypeJointFailure> value)
        : std::runtime_error(std::move(message)), diagnostic(std::move(value)) {}
    std::shared_ptr<const PrototypeJointFailure> diagnostic;
};
std::shared_ptr<const PrototypeSnapshot> advance(const System&, const PrototypeSnapshot&, double target);
} // namespace vehicle::app::joint
