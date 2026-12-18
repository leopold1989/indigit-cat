#include "prototype_import.hpp"
#include "vehicle/assembly_dynamics.hpp"
#include "vehicle/common/sha256.hpp"
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>

namespace {
using namespace vehicle;
using namespace vehicle::prototype;

void check(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}
void near(double actual, double expected) {
    if (!(std::abs(actual - expected) <= 1e-9))
        throw std::runtime_error("expected " + std::to_string(expected) + ", got " + std::to_string(actual));
}
ExtendedSnapshot finish(ExtendedExperiment experiment) {
    experiment.start();
    experiment.advance(1000);
    const auto s = experiment.snapshot();
    check(s.motion.status == RunStatus::Completed, "unfinished preview");
    near(s.motion.timeS, 1);
    near(s.motion.aeroForceN, 0);
    near(s.aeroWorkJ, 0);
    return s;
}

void geometry(const PrototypeDefinition& d) {
    const auto run = makeAssemblyPreview(d);
    const auto& c = run.config();
    check(!c.mappedAero && c.base.dragAreaM2 == 0 && c.roofDragAreaM2 == 0 && c.crossWindDragAreaM2 == 0, "unexpected aero");
    // Independent fixture moments: 1000 kg at x=0, two 50 kg wheels at
    // each of x=1.2 and -1.6. Offset the locked Izz about O to the CG.
    near(c.base.massKg, 1200);
    near(c.payloadKg, 0);
    near(c.lateralAssumed.massKg, 1200);
    near(c.lateralAssumed.yawInertiaKgM2, 2004 + 528 - 1200.0 / 900);
    near(c.lateralAssumed.frontAxleToCgM, 37.0 / 30);
    near(c.lateralAssumed.rearAxleToCgM, 47.0 / 30);
    near(c.wheelbaseM, 2.8);
    near(c.frontStaticLoadFraction, 47.0 / 84);
    near(c.cgHeightM, .55);
    near(c.base.wheelRadiusM, .32);
    near(c.wheelInertiaKgM2, 2);
    const auto initial = run.snapshot();
    near(initial.axles[0].normalForceN, 6584.465);
    near(initial.axles[1].normalForceN, 5183.515);
    const auto final = finish(run);
    near(final.axles[0].normalForceN + final.axles[1].normalForceN, 1200 * 9.80665);
    near(final.axles[0].normalForceN * 2.8 + .55 * 1200 * final.motion.accelerationMps2, 1200 * 9.80665 * 47 / 30);
    check(final.yawRateRadS > 0 && final.motion.speedMps > 8, "lateral or longitudinal coupling missing");
    auto translated = d.input();
    translated.assembly.mounts[0].translationM.value = component::Vector3{4, -2, .7};
    const auto other = finish(makeAssemblyPreview(PrototypeDefinition(translated)));
    near(other.motion.speedMps, final.motion.speedMps);
    near(other.yawRateRadS, final.yawRateRadS);
    near(other.axles[0].normalForceN, final.axles[0].normalForceN);
}

PrototypeDefinition withBallast(DefinitionInput input, double x) {
    auto model = input.models.at(0);
    model.key.modelId = "ballast";
    const auto describe = [&](component::SourceRecord& source, const std::string& field) {
        source.applicableIdentity = model.key.modelId;
        source.quantityDefinition = "assumed point ballast " + field + " at X=" + std::to_string(x) + " m, Y=0 m, Z=0.8 m";
        source.sourceReference = "inline:" + source.quantityDefinition;
        source.sourceHash = common::sha256(source.quantityDefinition);
    };
    model.kind = ComponentKind::Body;
    model.parameters.erase(ParameterId::PeakPowerW);
    auto& mass = model.parameters.at(ParameterId::MassKg).data;
    mass.value = 100;
    describe(*mass.source, "mass 100 kg");
    input.models.push_back(model);
    input.instances.push_back({"ballast", model.key});
    auto part = input.assembly.elements.at(0);
    part.massElementId = part.instanceId = model.key.modelId;
    part.shape = MassShape::PointMass;
    part.localCgM.value = component::Vector3{x, 0, .8};
    describe(*part.localCgM.source, "CG");
    part.inertiaAtLocalCgKgM2.value = component::Tensor3{};
    describe(*part.inertiaAtLocalCgKgM2.source, "zero local inertia");
    input.assembly.elements.push_back(part);
    return PrototypeDefinition(input);
}

void variations(const PrototypeDefinition& d) {
    const auto forward = withBallast(d.input(), .8);
    const auto aft = withBallast(d.input(), -.8);
    check(forward.assembly().configurationSha256() != aft.assembly().configurationSha256(), "stale assembly identity");
    const auto f = makeAssemblyPreview(forward), r = makeAssemblyPreview(aft);
    near(f.config().base.massKg, 1300);
    near(r.config().base.massKg, 1300);
    near(f.config().cgHeightM, 740.0 / 1300);
    near(f.snapshot().axles[0].normalForceN - r.snapshot().axles[0].normalForceN, 100 * 9.80665 * 1.6 / 2.8);
    check(f.config().lateralAssumed.yawInertiaKgM2 > r.config().lateralAssumed.yawInertiaKgM2, "stale Izz");
    const auto base = makeAssemblyPreview(d);
    const auto report = [](const char* name, const ExtendedExperiment& run) {
        const auto s = finish(run);
        std::cout << std::setprecision(10) << name << " mass_kg=" << run.config().base.massKg
                  << " initial_front_normal_n=" << run.snapshot().axles[0].normalForceN
                  << " yaw_inertia_kg_m2=" << run.config().lateralAssumed.yawInertiaKgM2
                  << " speed_mps=" << s.motion.speedMps << " yaw_rate_rad_s=" << s.yawRateRadS << '\n';
        return s;
    };
    const auto original = report("base", base);
    const auto s = report("forward", f);
    const auto rear = report("aft", r);
    check(s.motion.speedMps < original.motion.speedMps, "mass did not affect speed");
    check(std::abs(s.yawRateRadS - rear.yawRateRadS) > 1e-6, "mass placement did not affect yaw");

    auto longer = d.input();
    for (int i = 0; i < 2; ++i) {
        const component::Vector3 center{1.4, i == 0 ? .85 : -.85, .3};
        longer.assembly.wheels[i].centerM.value = longer.assembly.elements[i + 1].localCgM.value = center;
        longer.assembly.wheels[i].contactM.value = component::Vector3{center[0], center[1], 0};
    }
    const auto changed = makeAssemblyPreview(PrototypeDefinition(longer));
    const auto& c = changed.config();
    near(c.wheelbaseM, 3);
    near(c.frontTrackM, 1.7);
    near(c.rearTrackM, 1.6);
    near(c.lateralAssumed.frontAxleToCgM + c.lateralAssumed.rearAxleToCgM, c.wheelbaseM);
    near(c.frontStaticLoadFraction, c.lateralAssumed.rearAxleToCgM / c.wheelbaseM);
    check(std::abs(finish(changed).yawRateRadS - original.yawRateRadS) > 1e-6, "wheel geometry ignored");
}

void rejections(const PrototypeDefinition& d) {
    const auto reject = [&](const char* reason, auto edit) {
        auto input = d.input();
        edit(input);
        const PrototypeDefinition changed(input); // Valid assembly, unsupported reduction.
        try {
            (void)makeAssemblyPreview(changed);
        } catch (const std::invalid_argument& error) {
            if (std::string(error.what()).find(reason) != std::string::npos)
                return;
            throw;
        }
        throw std::runtime_error(std::string("expected rejection: ") + reason);
    };
    reject("lateral CG", [](auto& d) { (*d.assembly.elements[0].localCgM.value)[1] = .1; });
    reject("between axles", [](auto& d) { (*d.assembly.elements[0].localCgM.value)[0] = 2; });
    reject("rolling radii", [](auto& d) { d.assembly.wheels[1].effectiveRadiusM.value = .33; });
    reject("spin inertias", [](auto& d) { d.assembly.wheels[3].spinInertiaKgM2.value = .8; });
    reject("spin axis Y", [](auto& d) {
        d.assembly.mounts[0].rotation.value = component::Tensor3{-1, 0, 0, 0, -1, 0, 0, 0, 1};
    });
    reject("wheels[1].rotor", [](auto& d) {
        auto& w = d.assembly.wheels[0];
        auto mass = w.spinInertiaKgM2;
        mass.value = 10;
        mass.source->siUnits = mass.source->originalUnits = "kg";
        auto transverse = w.spinInertiaKgM2;
        transverse.value = .5;
        w.rotor = RotorPartition{mass, transverse};
    });
    reject("front axle X", [](auto& d) {
        auto& w = d.assembly.wheels[0];
        (*w.centerM.value)[0] = (*w.contactM.value)[0] = 1.3;
    });
    reject("contact plane", [](auto& d) {
        auto& w = d.assembly.wheels[2];
        (*w.centerM.value)[2] = .31;
        (*w.contactM.value)[2] = .01;
    });
    reject("frontTrackM", [](auto& d) { std::swap(d.assembly.wheels[0], d.assembly.wheels[1]); });
    reject("drive family", [](auto& d) { d.models[1].kind = ComponentKind::Ice; });
    reject("drive family", [](auto& d) {
        d.models[0].kind = ComponentKind::Body;
        d.models[0].parameters.erase(ParameterId::PeakPowerW);
    });
}
} // namespace

int main(int argc, char** argv) {
    try {
        check(argc == 3, "expected test name and definition");
        const auto definition = vehicle::prototype_io::readDefinition(std::filesystem::path(argv[2]));
        const std::string test = argv[1];
        if (test == "geometry")
            geometry(definition);
        else if (test == "variations")
            variations(definition);
        else if (test == "rejections")
            rejections(definition);
        else
            throw std::runtime_error("unknown test");
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
