#include "vehicle/prototype_dynamics.hpp"

namespace vehicle::prototype {
namespace {
component::Tensor3 inCarrier(const component::Tensor3& tensorB, const component::Tensor3& carrierToBody) {
    component::Tensor3 result{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            for (std::size_t a = 0; a < 3; ++a)
                for (std::size_t b = 0; b < 3; ++b)
                    result[3 * i + j] += carrierToBody[3 * a + i] * tensorB[3 * a + b] * carrierToBody[3 * b + j];
    return result;
}
component_suspension::FullDefinition requireGeneral(component_suspension::FullDefinition d) {
    if (!d.contact || !d.contact->assembly || d.contact->component)
        throw component_suspension::FullError(component_suspension::ErrorCode::ConfigurationMismatch, "contact.assembly", "prototype requires exactly one general assembly provider");
    return d;
}
} // namespace
MechanicalReference mechanicalReference(const wheel_contact::ContactDefinition& d) {
    (void)d.geometryIdentity();
    MechanicalReference r;
    auto& g = r.geometry;
    auto& m = r.mass;
    if (d.component) {
        const auto& old = d.component->geometry();
        const auto& mass = d.component->massProperties();
        g.sprungCgM = old.sprungCgM.value;
        g.totalCgM = old.totalCgM;
        g.wheelCenterM = old.wheelCenterM;
        g.contactPointM = old.contactPointM;
        g.unsprungCgM = old.unsprungCgM;
        g.loadedRadiusM = old.loadedRadiusM;
        g.effectiveRadiusM = old.effectiveRadiusM;
        g.carrierToBody.fill(identityRotation);
        m.sprungKg = mass.sprungKg;
        m.totalMassKg = mass.totalMassKg.value;
        m.unsprungKg = mass.unsprungKg;
        m.spinInertiaKgM2 = mass.spinInertiaKgM2;
        m.sprungInertiaAtCgKgM2 = mass.sprungInertiaAtCgKgM2;
        m.lockedInertiaAtUnsprungCgKgM2 = mass.lockedInertiaAtUnsprungCgKgM2;
    } else {
        const auto& assembly = d.assembly.value();
        const auto& groups = assembly.groups();
        g.sprungCgM = groups[0].cgM;
        g.totalCgM = assembly.total().cgM;
        m.sprungKg = groups[0].massKg;
        m.totalMassKg = assembly.total().massKg;
        m.sprungInertiaAtCgKgM2 = groups[0].inertiaAtCgKgM2;
        for (std::size_t i = 0; i < 4; ++i) {
            const auto& wheel = assembly.wheels()[i];
            g.wheelCenterM[i] = wheel.centerM;
            g.contactPointM[i] = wheel.contactM;
            g.unsprungCgM[i] = groups[i + 1].cgM;
            g.loadedRadiusM[i] = wheel.loadedRadiusM;
            g.effectiveRadiusM[i] = wheel.effectiveRadiusM;
            g.carrierToBody[i] = wheel.carrierToB;
            m.unsprungKg[i] = groups[i + 1].massKg;
            m.spinInertiaKgM2[i] = wheel.spinInertiaKgM2;
            m.lockedInertiaAtUnsprungCgKgM2[i] = inCarrier(groups[i + 1].inertiaAtCgKgM2, wheel.carrierToB);
        }
    }
    return r;
}
PrototypeDynamics::PrototypeDynamics(component_suspension::FullDefinition d)
    : mechanics_(requireGeneral(std::move(d))) {}
} // namespace vehicle::prototype
