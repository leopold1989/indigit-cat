#include "vehicle/assembly_dynamics.hpp"
#include <cmath>
#include <stdexcept>

namespace vehicle::prototype {
namespace {
// Tolerance for transforms in m, dimensionless axis components or kg*m^2.
// Do not fit or average incompatible hardware to the reduced axle model.
void requireSame(double a, double b, const char* field) {
    if (!(std::abs(a - b) <= 1e-9))
        throw std::invalid_argument(std::string("assembly preview: incompatible ") + field);
}

Powertrain driveFamily(const PrototypeDefinition& definition) {
    bool electric = false, combustion = false;
    for (const auto& instance : definition.input().instances) {
        const auto kind = definition.assembly().catalog().model(instance.model).kind;
        electric |= kind == ComponentKind::ElectricDrive;
        combustion |= kind == ComponentKind::Ice;
    }
    if (electric == combustion)
        throw std::invalid_argument("assembly preview: require one instantiated drive family (electric_drive or ice)");
    return electric ? Powertrain::Electric : Powertrain::Combustion;
}
} // namespace

ExtendedExperiment makeAssemblyPreview(const PrototypeDefinition& definition) {
    const auto& assembly = definition.assembly();
    const auto& total = assembly.total();
    const auto& wheels = assembly.wheels();
    const auto& [fl, fr, rl, rr] = wheels;
    // Explicit spin inertias suffice here. Check any declared rotor split as
    // a complete set, without inventing partitions for a multibody model.
    for (const auto& wheel : definition.input().assembly.wheels) {
        if (wheel.rotor) {
            assembly.validateRotorPartitions();
            break;
        }
    }
    for (const auto& wheel : wheels) {
        requireSame(wheel.contactM[2], fl.contactM[2], "contact plane");
        requireSame(wheel.effectiveRadiusM, fl.effectiveRadiusM, "effective rolling radii");
        requireSame(wheel.spinAxisB[0], 0, "wheel spin axis X");
        requireSame(wheel.spinAxisB[1], 1, "wheel spin axis Y");
        requireSame(wheel.spinAxisB[2], 0, "wheel spin axis Z");
    }
    requireSame(fl.contactM[0], fr.contactM[0], "front axle X");
    requireSame(rl.contactM[0], rr.contactM[0], "rear axle X");
    // Body origin O need not be on the vehicle centerline or road plane.
    requireSame(fl.contactM[1] - total.cgM[1], total.cgM[1] - fr.contactM[1], "front lateral CG offset");
    requireSame(rl.contactM[1] - total.cgM[1], total.cgM[1] - rr.contactM[1], "rear lateral CG offset");
    const double axleInertia = fl.spinInertiaKgM2 + fr.spinInertiaKgM2;
    requireSame(axleInertia, rl.spinInertiaKgM2 + rr.spinInertiaKgM2, "axle spin inertias");

    auto c = assumedExtendedDemo(driveFamily(definition));
    const double a = fl.contactM[0] - total.cgM[0];
    const double b = total.cgM[0] - rl.contactM[0];
    const double h = total.cgM[2] - fl.contactM[2];
    if (!(a > 0 && b > 0 && h > 0))
        throw std::invalid_argument("assembly preview: CG must be above the road and strictly between axles");
    c.base.massKg = c.lateralAssumed.massKg = total.massKg;
    c.payloadKg = 0; // All loaded masses already belong to the assembly.
    c.lateralAssumed.yawInertiaKgM2 = total.inertiaAtCgKgM2[8];
    c.lateralAssumed.frontAxleToCgM = a;
    c.lateralAssumed.rearAxleToCgM = b;
    c.wheelbaseM = a + b;
    c.frontStaticLoadFraction = b / c.wheelbaseM;
    c.cgHeightM = h;
    c.frontTrackM = fl.contactM[1] - fr.contactM[1];
    c.rearTrackM = rl.contactM[1] - rr.contactM[1];
    c.base.wheelRadiusM = fl.effectiveRadiusM;
    c.wheelInertiaKgM2 = axleInertia;

    // A common mechanical comparison, independent of any exterior or map.
    c.base.dragAreaM2 = c.roofDragAreaM2 = c.crossWindDragAreaM2 = 0;
    c.base.initialSpeedMps = 8;
    c.base.throttle = 0.4;
    c.steerAngleRad = 0.01;
    c.base.stepS = 0.001;
    c.base.durationS = 1;
    return ExtendedExperiment(c);
}
} // namespace vehicle::prototype
