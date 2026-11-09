#include "vehicle/prototype_assembly.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <type_traits>
#include <utility>

namespace {
using namespace vehicle::prototype;
using namespace vehicle::component;
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
double maximumError = 0;
void near(double actual, double expected) {
    const double error = std::abs(actual - expected) / std::max(1., std::abs(expected));
    maximumError = std::max(maximumError, error);
    require(std::isfinite(actual) && error <= 1e-10, "normalized error >1e-10: actual=" + std::to_string(actual) + " expected=" + std::to_string(expected));
}
template <class T>
void nearArray(const T& actual, const T& expected) {
    for (std::size_t i = 0; i < actual.size(); ++i)
        near(actual[i], expected[i]);
}
template <class F>
void rejects(F action, AssemblyErrorCode code) {
    try {
        action();
    } catch (const AssemblyError& e) {
        require(e.code() == code && !e.paths().empty(), "wrong assembly diagnostic");
        return;
    }
    throw std::runtime_error("invalid assembly accepted");
}
template <class F>
void rejectsComponent(F action, ErrorCode code) {
    try {
        action();
    } catch (const ComponentError& e) {
        require(e.code() == code && !e.fieldPath().empty(), std::string("wrong diagnostic: ") + e.what());
        return;
    }
    throw std::runtime_error("invalid component accepted");
}
template <class T>
Parameter<T> input(T value, std::string unit, std::string identity, std::string frame, std::string point) {
    SourceRecord s;
    s.source = Source::Assumed;
    s.sourceReference = "inline:original task8 math fixture from DES062 and independent task5 oracles";
    s.sourceHash = vehicle::common::sha256(s.sourceReference);
    s.applicableIdentity = std::move(identity);
    s.sourceVersion = "1";
    s.originalUnits = s.siUnits = std::move(unit);
    s.conversionReference = "identity SI";
    s.frame = std::move(frame);
    s.referencePoint = std::move(point);
    s.quantityDefinition = "explicit mathematical input";
    s.extractionDate = "2026-11-10";
    s.licenseStatus = "original assumed fixture";
    s.uncertainty = "missing";
    s.domainReference = "math/1";
    if constexpr (std::is_same_v<T, double>)
        s.valueRangeSI = {{-1e8, 1e8}};
    else
        s.valueRangeSI.assign(value.size(), {-1e8, 1e8});
    return {value, s};
}
struct Fixture {
    ComponentCatalog catalog;
    AssemblyDefinition definition{"math", "task8", "fixed", {}, {}, {}};
    void add(std::string id, double mass, MassGroup group, Vector3 cg, Tensor3 inertia) {
        ComponentModel m;
        m.key = {id, "1"};
        m.kind = ComponentKind::Body;
        m.domain = {"math", "1", "math only", "not measured"};
        m.parameters[ParameterId::MassKg] = {"kg", input(mass, "kg", id, "F", "quantity_definition")};
        catalog.importModels({m});
        catalog.importInstances({{id, m.key}});
        definition.elements.push_back({id, id, "body", group, MassShape::Rigid, input(cg, "m", id, "F", "O_F"), input(inertia, "kg*m^2", id, "F", "CG_F"), std::nullopt});
    }
    Fixture() {
        definition.mounts.push_back({"body", "", input(identityRotation, "1", "math", "B", "O"), input(Vector3{}, "m", "math", "B", "O")});
        for (std::size_t i = 0; i < 4; ++i) {
            const Vector3 c{i < 2 ? 1.2 : -1.6, i % 2 == 0 ? .8 : -.8, .3};
            add("wheel" + std::to_string(i), 50, static_cast<MassGroup>(i + 1), c, {1, 0, 0, 0, 2, 0, 0, 0, 1});
            definition.wheels[i] = {"body", input(c, "m", "math", "body", "O_body"), input(Vector3{c[0], c[1], 0}, "m", "math", "body", "O_body"), input(.3, "m", "math", "body", "O_body"), input(.32, "m", "math", "body", "O_body"), input(2., "kg*m^2", "math", "body", "O_body"), std::nullopt};
        }
        add("chassis", 1400, MassGroup::Sprung, {1. / 35, 0, 41. / 70}, {500, 0, 0, 0, 1800, 0, 0, 0, 2000});
    }
};
VehicleDefinition legacyDefinition() {
    VehicleDefinition d;
    d.identity = "math";
    d.configurationId = "task8";
    d.loadingId = "fixed";
    d.definitionSchema = std::string(definitionSchema);
    d.geometryContract = std::string(geometryContract);
    d.massContract = std::string(massContract);
    d.domain = ParameterDomain{"math", "1", "math", "fixed", SourcePolicy::Exploratory, "math only", "flat", std::array<double, 4>{0, 0, 0, 0}, "B fixed O", "no runtime validation", true, {}};
    const auto set = [&]<class T>(std::string p, T v, std::string u, std::string point = "quantity_definition") {
        auto parameter = input(v, u, "math", "B", point);
        d.domain->ranges[p] = parameter.source->valueRangeSI;
        return parameter;
    };
    d.geometry = {set("geometry.aM", 1.2, "m"), set("geometry.bM", 1.6, "m"), set("geometry.frontTrackM", 1.6, "m"), set("geometry.rearTrackM", 1.6, "m"), set("geometry.totalCgHeightM", .55, "m")};
    d.mass = {set("mass.sprungKg", 1400., "kg"), set("mass.sprungInertiaAtCgKgM2", Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0")};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = "wheels[" + std::to_string(i) + "].", n = std::to_string(i);
        d.wheels[i] = {set(p + "unsprungKg", 50., "kg"), set(p + "loadedRadiusM", .3, "m"), set(p + "effectiveRadiusM", .32, "m"), set(p + "unsprungCgFromCenterM", Vector3{}, "m", "W_" + n), set(p + "lockedInertiaAtUnsprungCgKgM2", Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", "U0_" + n), set(p + "spinInertiaKgM2", 2., "kg*m^2", "W_" + n + "_axis_positive_Y")};
    }
    return d;
}
void workedValues() {
    Fixture f;
    f.definition.elements.pop_back();
    f.add("one", 2, MassGroup::Sprung, {}, {2, 0, 0, 0, 3, 0, 0, 0, 4});
    f.add("two", 3, MassGroup::Sprung, {1, 0, 0}, {3, 0, 0, 0, 4, 0, 0, 0, 5});
    f.definition.mounts.push_back({"one", "", input(identityRotation, "1", "math", "B", "O"), input(Vector3{1, 0, 0}, "m", "math", "B", "O")});
    f.definition.mounts.push_back({"two", "", input(Tensor3{0, -1, 0, 1, 0, 0, 0, 0, 1}, "1", "math", "B", "O"), input(Vector3{0, 1, 1}, "m", "math", "B", "O")});
    f.definition.elements[4].mountId = "one";
    f.definition.elements[5].mountId = "two";
    const PrototypeAssembly a(f.catalog, f.definition);
    near(a.groups()[0].massKg, 5);
    nearArray(a.groups()[0].cgM, Vector3{.4, 1.2, .6});
    nearArray(a.groups()[0].inertiaAtCgKgM2, Tensor3{12, 2.4, 1.2, 2.4, 8.4, -2.4, 1.2, -2.4, 15});
}
void offsetRotated() {
    Fixture f;
    const PrototypeAssembly before(f.catalog, f.definition);
    f.definition.elements.pop_back();
    f.add("A", 600, MassGroup::Sprung, {.1, -.2, .05}, {30, -4, -4, -4, 20, -6, -4, -6, 30});
    f.add("B", 400, MassGroup::Sprung, {-.15, .1, -.1}, {53. / 3, 4. / 3, -4, 4. / 3, 23, -2, -4, -2, 64. / 3});
    f.definition.mounts.push_back({"A", "", input(Tensor3{.6, -.8, 0, .8, .6, 0, 0, 0, 1}, "1", "math", "B", "O"), input(Vector3{1, .4, .5}, "m", "math", "B", "O")});
    f.definition.mounts.push_back({"moduleB", "", input(Tensor3{5. / 13, 0, 12. / 13, 0, 1, 0, -12. / 13, 0, 5. / 13}, "1", "math", "B", "O"), input(Vector3{-.8, -.3, .7}, "m", "math", "B", "O")});
    f.definition.elements[4].mountId = "A";
    f.definition.elements[5].mountId = "moduleB";
    for (std::size_t i = 0; i < 2; ++i) {
        (*f.definition.wheels[i].centerM.value)[0] = i == 0 ? 2. : 1.8;
        (*f.definition.wheels[i].contactM.value)[0] = i == 0 ? 2. : 1.8;
        (*f.definition.elements[i].localCgM.value)[0] = i == 0 ? 2. : 1.8;
    }
    const PrototypeAssembly a(f.catalog, f.definition);
    near(a.groups()[0].massKg, 1000);
    nearArray(a.groups()[0].cgM, Vector3{.352, .136, .65});
    nearArray(a.groups()[0].inertiaAtCgKgM2, Tensor3{8597116. / 63375, -107648. / 375, 115527. / 845, -107648. / 375, 148837. / 125, 124. / 5, 115527. / 845, 124. / 5, 3185099. / 2535});
    near(a.total().massKg, 1200);
    nearArray(a.total().cgM, Vector3{191. / 600, 17. / 150, 71. / 120});
    nearArray(a.total().inertiaAtCgKgM2, Tensor3{4920503. / 16900, -7491. / 25, 1266841. / 10140, -7491. / 25, 137956. / 75, 253. / 15, 1266841. / 10140, 253. / 15, 20399983. / 10140});
    near(a.wheels()[0].contactM[0] - a.wheels()[2].contactM[0], 3.6);
    near(a.wheels()[1].contactM[0], 1.8);
    near(a.wheels()[0].loadedRadiusM, .3);
    near(a.wheels()[0].effectiveRadiusM, .32);
    require(before.configurationSha256() != a.configurationSha256(), "edit did not change identity");
    rejects([&] { (void)a.toLegacy(legacyDefinition()); }, AssemblyErrorCode::UnsupportedLegacyGeometry);
    std::cout << std::setprecision(17) << "M=" << a.total().massKg << " CG=";
    for (double x : a.total().cgM)
        std::cout << x << ' ';
    std::cout << " I=";
    for (double x : a.total().inertiaAtCgKgM2)
        std::cout << x << ' ';
    std::cout << '\n';
}
void rejectDuplicate() {
    Fixture f;
    const PrototypeAssembly accepted(f.catalog, f.definition);
    const auto hash = accepted.configurationSha256(), bytes = accepted.canonicalBytes();
    auto bad = f.definition;
    bad.elements.push_back(bad.elements[0]);
    rejects([&] { PrototypeAssembly a(f.catalog, bad); }, AssemblyErrorCode::DuplicateMassOwnership);
    bad = f.definition;
    bad.elements[4].massElementId = bad.elements[0].massElementId;
    rejects([&] { PrototypeAssembly a(f.catalog, bad); }, AssemblyErrorCode::DuplicateMassOwnership);
    bad = f.definition;
    bad.elements[4].shape = MassShape::Aggregate;
    rejects([&] { PrototypeAssembly a(f.catalog, bad); }, AssemblyErrorCode::MissingMassCoverage);
    bad.elements[4].coveredInstanceIds = {{"wheel0"}};
    rejects([&] { PrototypeAssembly a(f.catalog, bad); }, AssemblyErrorCode::DuplicateMassOwnership);
    require(accepted.configurationSha256() == hash && accepted.canonicalBytes() == bytes && accepted.total().massKg == 1600, "failed construction changed accepted object");
}
void rejectInputs() {
    Fixture f;
    for (const Tensor3 t : {Tensor3{-1, 0, 0, 0, 3, 0, 0, 0, 4}, Tensor3{1, 0, 0, 0, 1, 0, 0, 0, 3}, Tensor3{1, 2, 0, 2, 1, 0, 0, 0, 1}, Tensor3{}}) {
        auto bad = f.definition;
        bad.elements[4].inertiaAtLocalCgKgM2.value = t;
        rejectsComponent([&] { PrototypeAssembly a(f.catalog, bad); }, ErrorCode::InvalidInertia);
    }
    for (double x : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
        auto bad = f.definition;
        (*bad.elements[4].inertiaAtLocalCgKgM2.value)[0] = x;
        rejectsComponent([&] { PrototypeAssembly a(f.catalog, bad); }, ErrorCode::NonFiniteParameter);
    }
    for (Tensor3 r : {Tensor3{-1, 0, 0, 0, 1, 0, 0, 0, 1}, Tensor3{1, .01, 0, 0, 1, 0, 0, 0, 1}}) {
        auto bad = f.definition;
        bad.mounts[0].rotation.value = r;
        rejects([&] { PrototypeAssembly a(f.catalog, bad); }, AssemblyErrorCode::InvalidRotation);
    }
    auto bad = f.definition;
    bad.elements[4].inertiaAtLocalCgKgM2.value.reset();
    rejectsComponent([&] { PrototypeAssembly a(f.catalog, bad); }, ErrorCode::MissingParameter);
    bad = f.definition;
    bad.elements[4].localCgM.source.reset();
    rejectsComponent([&] { PrototypeAssembly a(f.catalog, bad); }, ErrorCode::MissingSource);
    bad = f.definition;
    bad.mounts[0].parentId = "body";
    rejects([&] { PrototypeAssembly a(f.catalog, bad); }, AssemblyErrorCode::InvalidTopology);
    for (int edit = 0; edit < 8; ++edit) {
        bad = f.definition;
        switch (edit) {
        case 0:
            bad.elements[4].localCgM.source->siUnits = "mm";
            break;
        case 1:
            bad.elements[4].localCgM.source->frame = "B";
            break;
        case 2:
            bad.elements[4].localCgM.source->applicableIdentity = "other";
            break;
        case 3:
            bad.elements[4].localCgM.source->sourceHash = std::string(64, '0');
            break;
        case 4:
            bad.elements[4].localCgM.source->valueRangeSI.clear();
            break;
        case 5:
            bad.elements[4].localCgM.value.reset();
            break;
        case 6:
            bad.elements[4].localCgM.source->domainReference = "other/1";
            break;
        case 7:
            bad.elements[4].localCgM.source->source = Source::Calibrated;
            bad.elements[4].localCgM.source->calibration = CalibrationRecord{"math", "fit", "bad", {"fit-run"}, "holdout", vehicle::common::sha256("holdout"), {"holdout-run"}};
            break;
        }
        const std::array<ErrorCode, 8> codes{ErrorCode::InvalidUnits, ErrorCode::InvalidReference, ErrorCode::SourceIdentityMismatch, ErrorCode::InvalidSourceHash, ErrorCode::MissingDomain, ErrorCode::MissingParameter, ErrorCode::InvalidDomain, ErrorCode::InvalidSourceHash};
        rejectsComponent([&] { PrototypeAssembly a(f.catalog, bad); }, codes[edit]);
    }
    bad = f.definition;
    bad.elements[4].inertiaAtLocalCgKgM2.value = Tensor3{1e-12, 0, 0, 0, 1, 0, 0, 0, 1};
    rejectsComponent([&] { PrototypeAssembly a(f.catalog, bad); }, ErrorCode::IllConditionedInertia);
    bad = f.definition;
    (*bad.elements[4].inertiaAtLocalCgKgM2.value)[1] = 1;
    rejectsComponent([&] { PrototypeAssembly a(f.catalog, bad); }, ErrorCode::InconsistentInertia);
}
void nestedOwnership() {
    Fixture f;
    auto d = f.definition;
    d.mounts.push_back({"nested", "body", input(Tensor3{0, -1, 0, 1, 0, 0, 0, 0, 1}, "1", "math", "body", "O_body"), input(Vector3{1, 2, 3}, "m", "math", "body", "O_body")});
    d.elements[4].mountId = "nested";
    d.elements[4].localCgM.value = Vector3{1, 2, 3};
    const PrototypeAssembly nested(f.catalog, d);
    nearArray(nested.groups()[0].cgM, Vector3{-1, 3, 6});
    nearArray(nested.groups()[0].inertiaAtCgKgM2, Tensor3{1800, 0, 0, 0, 500, 0, 0, 0, 2000});
    const auto bytes = nested.canonicalBytes();
    std::reverse(d.mounts.begin(), d.mounts.end());
    std::reverse(d.elements.begin(), d.elements.end());
    require(PrototypeAssembly(f.catalog, d).canonicalBytes() == bytes, "insertion order changed canonical identity");
    d = f.definition;
    d.elements[4].shape = MassShape::Aggregate;
    f.catalog.importInstances({{"internal-descriptor", {"chassis", "1"}}});
    d.elements[4].coveredInstanceIds = {{"internal-descriptor"}};
    const PrototypeAssembly pack(f.catalog, d);
    near(pack.total().massKg, 1600);
    d.elements[4].coveredInstanceIds = {{"missing-descriptor"}};
    rejectsComponent([&] { PrototypeAssembly a(f.catalog, d); }, ErrorCode::MissingParameter);
    f.catalog.importInstances({{"same-model-second-instance", {"chassis", "1"}}});
    d = f.definition;
    auto second = d.elements[4];
    second.instanceId = "same-model-second-instance";
    second.massElementId = "second";
    d.elements.push_back(second);
    const PrototypeAssembly twoInstances(f.catalog, d);
    near(twoInstances.total().massKg, 3000);
    d.elements.back().shape = MassShape::PointMass;
    d.elements.back().inertiaAtLocalCgKgM2.value = Tensor3{};
    const PrototypeAssembly point(f.catalog, d);
    nearArray(point.groups()[0].inertiaAtCgKgM2, Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000});
}
void legacyRoundtrip() {
    Fixture f;
    const ComponentVehicle old(legacyDefinition());
    const auto a = PrototypeAssembly::fromLegacy(f.catalog, {old, {"chassis", "wheel0", "wheel1", "wheel2", "wheel3"}});
    const auto result = a.toLegacy();
    require(result.canonicalBytes() == old.canonicalBytes() && result.configurationSha256() == old.configurationSha256(), "v1 identity changed");
    require(a.configurationSha256() != old.configurationSha256(), "new schema reused old identity");
    nearArray(a.total().inertiaAtCgKgM2, old.massProperties().totalLockedInertiaAtCgKgM2.value);
    nearArray(a.total().cgM, Vector3{0, 0, .55});
    near(result.referenceGravityPotentialJ(9.80665), 8629.852);
    near(result.staticAxleLoads(9.80665).frontN, 8966.08);
    const PrototypeAssembly general(f.catalog, f.definition);
    require(general.toLegacy(legacyDefinition()).canonicalBytes() == old.canonicalBytes(), "general v1 mapping changed original bytes");
    for (std::size_t i = 0; i < 5; ++i) {
        nearArray(a.groups()[i].cgM, general.groups()[i].cgM);
        nearArray(a.groups()[i].inertiaAtCgKgM2, general.groups()[i].inertiaAtCgKgM2);
        near(a.groups()[i].massKg, general.groups()[i].massKg);
    }
}
void legacyRejections() {
    Fixture f;
    for (double offset : {1e-12, .2}) {
        auto d = f.definition;
        (*d.elements[4].localCgM.value)[1] += offset;
        const PrototypeAssembly a(f.catalog, d);
        require(a.total().cgM[1] != 0, "lateral CG lost");
        rejects([&] { (void)a.toLegacy(legacyDefinition()); }, AssemblyErrorCode::UnsupportedLegacyGeometry);
    }
    auto d = f.definition;
    (*d.wheels[0].centerM.value)[0] += 1e-12;
    (*d.wheels[0].contactM.value)[0] += 1e-12;
    const PrototypeAssembly staggered(f.catalog, d);
    rejects([&] { (void)staggered.toLegacy(legacyDefinition()); }, AssemblyErrorCode::UnsupportedLegacyGeometry);
    d = f.definition;
    d.wheels[0].spinInertiaKgM2.value = 2.01;
    rejectsComponent([&] { PrototypeAssembly a(f.catalog, d); }, ErrorCode::InvalidInertia);
    auto mapping = legacyDefinition();
    mapping.wheels[0].spinInertiaKgM2.value = 2.01;
    const PrototypeAssembly valid(f.catalog, f.definition);
    rejectsComponent([&] { (void)valid.toLegacy(mapping); }, ErrorCode::InvalidInertia);
    mapping = legacyDefinition();
    (*mapping.wheels[0].unsprungCgFromCenterM.value)[0] = 100;
    rejectsComponent([&] { (void)valid.toLegacy(mapping); }, ErrorCode::InvalidGeometry);
}
void rotorPartition() {
    Fixture f;
    const PrototypeAssembly missing(f.catalog, f.definition);
    rejects([&] { missing.validateRotorPartitions(); }, AssemblyErrorCode::MissingRotorPartition);
    for (auto& w : f.definition.wheels)
        w.rotor = RotorPartition{input(20., "kg", "math", "body", "O_body"), input(1., "kg*m^2", "math", "body", "O_body")};
    const PrototypeAssembly a(f.catalog, f.definition);
    a.validateRotorPartitions();
    require(a.total().inertiaAtCgKgM2 == missing.total().inertiaAtCgKgM2 && a.total().massKg == missing.total().massKg, "spin subset counted twice");
    f.definition.wheels[0].rotor->transverseInertiaKgM2.value = 2.;
    const PrototypeAssembly bad(f.catalog, f.definition);
    rejects([&] { bad.validateRotorPartitions(); }, AssemblyErrorCode::InvalidRotorPartition);
}
void mountTransformNested() {
    static_assert(std::is_same_v<decltype(std::declval<const PrototypeAssembly&>().mountTransform("battery")), const AssemblyTransform&>);
    Fixture f;
    const Tensor3 rz{0, -1, 0, 1, 0, 0, 0, 0, 1}, rx{1, 0, 0, 0, 0, -1, 0, 1, 0}, ry{0, 0, 1, 0, 1, 0, -1, 0, 0};
    f.definition.mounts.push_back({"pack", "", input(rz, "1", "math", "B", "O"), input(Vector3{1, 2, 3}, "m", "math", "B", "O")});
    f.definition.mounts.push_back({"tray", "pack", input(rx, "1", "math", "pack", "O_pack"), input(Vector3{4, 5, 6}, "m", "math", "pack", "O_pack")});
    f.definition.mounts.push_back({"battery", "tray", input(ry, "1", "math", "tray", "O_tray"), input(Vector3{7, 8, 9}, "m", "math", "tray", "O_tray")});
    f.definition.elements[4].mountId = "battery";
    f.definition.elements[4].localCgM.value = Vector3{.25, .5, .75};

    const PrototypeAssembly assembly(f.catalog, f.definition);

    // Independent expansion: Rz*Rx*Ry=[-1,0,0;0,0,1;0,1,0].
    // t_tray=(1,2,3)+(-5,4,6); t_battery=(-4,6,9)+(9,7,8), m.
    nearArray(assembly.mountTransform("B").r, identityRotation);
    nearArray(assembly.mountTransform("B").t, Vector3{});
    nearArray(assembly.mountTransform("pack").r, rz);
    nearArray(assembly.mountTransform("pack").t, Vector3{1, 2, 3});
    nearArray(assembly.mountTransform("tray").r, Tensor3{0, 0, 1, 1, 0, 0, 0, 1, 0});
    nearArray(assembly.mountTransform("tray").t, Vector3{-4, 6, 9});
    nearArray(assembly.mountTransform("battery").r, Tensor3{-1, 0, 0, 0, 0, 1, 0, 1, 0});
    nearArray(assembly.mountTransform("battery").t, Vector3{5, 13, 17});
    nearArray(assembly.groups()[0].cgM, Vector3{4.75, 13.75, 17.5});
    const auto& accepted = std::get<AssemblyDefinition>(assembly.input());
    require(accepted.mounts.back().translationM.source->applicableIdentity == accepted.identity && accepted.mounts.back().translationM.source->frame == "tray", "transform lost original source binding");
    std::cout << "nested3 battery R=[-1,0,0;0,0,1;0,1,0] t=[5,13,17] CG=[4.75,13.75,17.5] hash=" << assembly.configurationSha256() << '\n';
}
void mountTransformMovedBattery() {
    Fixture f;
    f.definition.elements.pop_back();
    f.add("reference", 6, MassGroup::Sprung, {0, 0, 1}, identityRotation);
    f.add("battery", 2, MassGroup::Sprung, {.25, 0, 0}, identityRotation);
    const Tensor3 rz{0, -1, 0, 1, 0, 0, 0, 0, 1};
    f.definition.mounts.push_back({"battery", "", input(rz, "1", "math", "B", "O"), input(Vector3{0, .5, 1}, "m", "math", "B", "O")});
    f.definition.elements.back().mountId = "battery";
    const PrototypeAssembly before(f.catalog, f.definition);
    const auto& retained = before.mountTransform("battery");
    const auto hash = before.configurationSha256();
    (*f.definition.mounts.back().translationM.value)[1] = 1;

    const PrototypeAssembly moved(f.catalog, f.definition);

    // DES-063 P1: 2 kg battery, 6 kg reference. The four 50 kg wheels'
    // first moment is (-40,0,60) kg*m; the sprung group remains 8 kg.
    nearArray(retained.r, rz);
    nearArray(retained.t, Vector3{0, .5, 1});
    nearArray(moved.mountTransform("battery").r, rz);
    nearArray(moved.mountTransform("battery").t, Vector3{0, 1, 1});
    nearArray(before.groups()[0].cgM, Vector3{0, .1875, 1});
    nearArray(moved.groups()[0].cgM, Vector3{0, .3125, 1});
    nearArray(before.total().cgM, Vector3{-5. / 26, 3. / 416, 17. / 52});
    nearArray(moved.total().cgM, Vector3{-5. / 26, 5. / 416, 17. / 52});
    require(before.configurationSha256() == hash && moved.configurationSha256() != hash && moved.canonicalBytes() != before.canonicalBytes(), "moved mount identity not associated with its CG");
    std::cout << "battery Y:0.5->1; sprung CG Y:0.1875->0.3125; old=" << hash << " new=" << moved.configurationSha256() << '\n';
}
void mountTransformUnavailable() {
    Fixture f;
    const PrototypeAssembly accepted(f.catalog, f.definition);
    const auto hash = accepted.configurationSha256(), bytes = accepted.canonicalBytes();
    const auto& retained = accepted.mountTransform("body");
    const auto legacy = PrototypeAssembly::fromLegacy(f.catalog, {ComponentVehicle(legacyDefinition()), {"chassis", "wheel0", "wheel1", "wheel2", "wheel3"}});
    const auto lookupRejects = [](const PrototypeAssembly& a, const std::string& id, AssemblyErrorCode code) {
        try {
            (void)a.mountTransform(id);
        } catch (const AssemblyError& error) {
            require(error.code() == code && error.paths() == std::vector<std::string>{id}, "lookup diagnostic must identify the requested mount");
            return;
        }
        throw std::runtime_error("unavailable mount returned a transform: " + id);
    };

    for (const std::string id : {"missing", "battery", ""})
        lookupRejects(accepted, id, AssemblyErrorCode::MissingMount);
    for (const std::string id : {"body", "battery", "wheel0", ""})
        lookupRejects(legacy, id, AssemblyErrorCode::UnavailableMountTransform);
    nearArray(legacy.mountTransform("B").r, identityRotation);
    nearArray(legacy.mountTransform("B").t, Vector3{});
    for (int edit = 0; edit < 2; ++edit) {
        auto bad = f.definition;
        if (edit == 0) {
            bad.mounts[0].rotation.value = Tensor3{1, 0, 0, 0, 1, 0, 0, 0, -1};
            rejects([&] { PrototypeAssembly candidate(f.catalog, bad); }, AssemblyErrorCode::InvalidRotation);
        } else {
            bad.elements.push_back(bad.elements.front());
            rejects([&] { PrototypeAssembly candidate(f.catalog, bad); }, AssemblyErrorCode::DuplicateMassOwnership);
        }
    }
    require(accepted.configurationSha256() == hash && accepted.canonicalBytes() == bytes, "rejected construction changed accepted identity");
    nearArray(retained.r, identityRotation);
    nearArray(retained.t, Vector3{});
    near(accepted.total().massKg, 1600);
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    const std::map<std::string, std::function<void()>> cases{{"worked_values", workedValues}, {"offset_rotated", offsetRotated}, {"reject_duplicate", rejectDuplicate}, {"reject_inputs", rejectInputs}, {"legacy_roundtrip", legacyRoundtrip}, {"legacy_rejections", legacyRejections}, {"rotor_partition", rotorPartition}, {"nested_ownership", nestedOwnership}, {"mount_transform_nested", mountTransformNested}, {"mount_transform_moved_battery", mountTransformMovedBattery}, {"mount_transform_unavailable", mountTransformUnavailable}};
    try {
        if (!cases.contains(argv[1]))
            return 2;
        cases.at(argv[1])();
        std::cout << "prototype_assembly." << argv[1] << " passed; normalized_max=" << std::setprecision(17) << maximumError << " threshold=1e-10\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
