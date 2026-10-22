// DES-031 assumed mathematical fixture A, never a vehicle baseline.
#include "vehicle/component_vehicle.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <functional>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <type_traits>

namespace {
using namespace vehicle::component;
constexpr auto fixtureBytes = "DES031 A: a=1.2,b=1.6,tf=1.6,tr=1.5,h=.55 m; ms=1400,mu=50 kg; "
                              "loaded=.30,effective=.32,dU=0 m; Is=diag(500,1800,2000),Iu=diag(1,2,1),J=2 kg*m^2; assumed math only";
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double ref, const std::string& label) {
    require(std::isfinite(actual) && std::abs(actual - ref) / std::max(1.0, std::abs(ref)) <= 1e-10, label);
}
template <class F>
void rejects(F action, ErrorCode code, const std::string& path) {
    try {
        action();
    } catch (const ComponentError& e) {
        require(e.code() == code && e.fieldPath() == path, "wrong diagnostic: " + std::string(e.what()));
        require(std::string(e.what()).starts_with("component:" + std::string(errorCodeName(code)) + ":" + path + ":"), "diagnostic format");
        return;
    }
    throw std::runtime_error("expected rejection at " + path);
}
template <class T>
Parameter<T> input(VehicleDefinition& d, std::string path, T value,
                   std::string unit, std::string point = "quantity_definition") {
    SourceRecord s;
    s.source = Source::Assumed;
    s.sourceReference = "inline:DES031-fixture-A";
    s.sourceHash = vehicle::common::sha256(fixtureBytes);
    s.applicableIdentity = d.identity;
    s.sourceVersion = "A-1";
    s.originalUnits = unit;
    s.siUnits = unit;
    s.conversionReference = "identity SI";
    s.frame = "B";
    s.referencePoint = point;
    s.quantityDefinition = path;
    s.extractionDate = "2026-10-23";
    s.licenseStatus = "original mathematical fixture";
    s.uncertainty = "缺失";
    s.domainReference = "flat-A/1";
    const auto count = [] { if constexpr(std::is_same_v<T,double>) return std::size_t{1}; else return std::tuple_size_v<T>; }();
    s.valueRangeSI.assign(count, Range{-1e8, 1e8});
    d.domain->ranges[path] = s.valueRangeSI;
    return {value, s};
}
VehicleDefinition fixture() {
    VehicleDefinition d;
    d.identity = "DES031-independent-math-A";
    d.configurationId = "A";
    d.loadingId = "fixed-math-load";
    d.definitionSchema = std::string(definitionSchema);
    d.geometryContract = std::string(geometryContract);
    d.massContract = std::string(massContract);
    d.domain = ParameterDomain{"flat-A", "1", d.identity, d.loadingId, SourcePolicy::Exploratory, "mathematical fixture only", "flat", std::array<double, 4>{0, 0, 0, 0}, "zero steer/camber, contacts directly below wheel centers; fixed mass", "no dynamic contact, slope, suspension or physical vehicle validation", true, {}};
    d.geometry.aM = input(d, "geometry.aM", 1.2, "m");
    d.geometry.bM = input(d, "geometry.bM", 1.6, "m");
    d.geometry.frontTrackM = input(d, "geometry.frontTrackM", 1.6, "m");
    d.geometry.rearTrackM = input(d, "geometry.rearTrackM", 1.5, "m");
    d.geometry.totalCgHeightM = input(d, "geometry.totalCgHeightM", .55, "m");
    d.mass.sprungKg = input(d, "mass.sprungKg", 1400., "kg");
    d.mass.sprungInertiaAtCgKgM2 = input(d, "mass.sprungInertiaAtCgKgM2", Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = "wheels[" + std::to_string(i) + "].";
        auto& w = d.wheels[i];
        w.unsprungKg = input(d, p + "unsprungKg", 50., "kg");
        w.loadedRadiusM = input(d, p + "loadedRadiusM", .3, "m");
        w.effectiveRadiusM = input(d, p + "effectiveRadiusM", .32, "m");
        w.unsprungCgFromCenterM = input(d, p + "unsprungCgFromCenterM", Vector3{0, 0, 0}, "m", "W_" + std::to_string(i));
        w.lockedInertiaAtUnsprungCgKgM2 = input(d, p + "lockedInertiaAtUnsprungCgKgM2", Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", "U0_" + std::to_string(i));
        w.spinInertiaKgM2 = input(d, p + "spinInertiaKgM2", 2., "kg*m^2", "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    return d;
}
void geometry() {
    auto d = fixture();
    const ComponentVehicle a(d);
    const auto& g = a.geometry();
    near(g.wheelbaseM.value, 2.8, "L");
    near(g.frontStaticLoadFraction.value, 4. / 7, "fraction");
    const std::array<Vector3, 4> points{{{1.2, .8, 0}, {1.2, -.8, 0}, {-1.6, .75, 0}, {-1.6, -.75, 0}}};
    for (std::size_t i = 0; i < 4; ++i)
        for (std::size_t k = 0; k < 3; ++k) {
            near(g.contactPointM[i][k], points[i][k], "P signs");
            near(g.wheelCenterM[i][k], points[i][k] + (k == 2 ? .3 : 0), "W uses loaded radius");
        }
    require(&g.frontContactPoint(WheelSide::Left) == &g.contactPointM[0], "named front");
    require(&g.rearContactPoint(WheelSide::Right) == &g.contactPointM[3], "named rear");
    d.geometry.aM.value = 1.3;
    d.geometry.bM.value = 1.5;
    const ComponentVehicle b(d);
    near(b.geometry().wheelbaseM.value, 2.8, "same L edit");
    near(b.geometry().frontStaticLoadFraction.value, 15. / 28, "same L new fraction");
    d.geometry.aM.value = 1.4;
    d.geometry.bM.value = 1.6;
    const ComponentVehicle c(d);
    near(c.geometry().wheelbaseM.value, 3, "new L");
    near(c.geometry().frontStaticLoadFraction.value, 8. / 15, "new fraction");
    near(a.geometry().wheelbaseM.value, 2.8, "old L");
    d = fixture();
    d.assertions.wheelbaseM = input(d, "assertions.wheelbaseM", 2.8 + 1e-11, "m");
    d.assertions.contactPointM[0] = input(d, "assertions.contactPointM[0]", points[0], "m", "O");
    const ComponentVehicle redundant(d);
    near(redundant.geometry().wheelbaseM.value, 2.8, "canonical L");
    d = fixture();
    d.domain->mathematicalFixture = false;
    d.geometry.aM.source->fixedConstraint = "explicit fixed a for this reference contract";
    d.geometry.aM.source->valueRangeSI = {{1.2, 1.2}};
    d.domain->ranges["geometry.aM"] = {{1.2, 1.2}};
    const ComponentVehicle fixed(d);
    near(fixed.geometry().aM, 1.2, "declared fixed constraint");
}
void massPartition() {
    auto d = fixture();
    const ComponentVehicle a(d);
    const auto& m = a.massProperties();
    const auto& g = a.geometry();
    near(m.totalMassKg.value, 1600, "mass no double count");
    const Vector3 expectedS{1. / 35, 0, 41. / 70};
    for (std::size_t j = 0; j < 3; ++j)
        near(g.sprungCgM.value[j], expectedS[j], "rational S");
    const Tensor3 expectedI{17879. / 28, 0, -80. / 7, 0, 15564. / 7, 0, -80. / 7, 0, 70711. / 28};
    for (std::size_t j = 0; j < 9; ++j)
        near(m.totalLockedInertiaAtCgKgM2.value[j], expectedI[j], "rational inertia");
    // Independent point-coordinate second moments, no production parallel-axis helper.
    std::array<Vector3, 5> r{{expectedS, {1.2, .8, .3}, {1.2, -.8, .3}, {-1.6, .75, .3}, {-1.6, -.75, .3}}};
    const std::array<double, 5> masses{1400, 50, 50, 50, 50};
    Vector3 moments{};
    Tensor3 pointI{504, 0, 0, 0, 1808, 0, 0, 0, 2004};
    for (std::size_t i = 0; i < 5; ++i) {
        for (std::size_t j = 0; j < 3; ++j)
            moments[j] += masses[i] * r[i][j];
        r[i][2] -= .55;
        for (std::size_t j = 0; j < 3; ++j)
            for (std::size_t k = 0; k < 3; ++k) {
                if (j == k) {
                    for (std::size_t l = 0; l < 3; ++l)
                        if (l != j)
                            pointI[j * 3 + k] += masses[i] * r[i][l] * r[i][l];
                } else
                    pointI[j * 3 + k] -= masses[i] * r[i][j] * r[i][k];
            }
    }
    near(moments[0], 0, "first moment x");
    near(moments[1], 0, "first moment y");
    near(moments[2], 880, "first moment z");
    for (std::size_t j = 0; j < 9; ++j)
        near(pointI[j], expectedI[j], "point oracle");
    const auto loads = a.staticAxleLoads(9.80665);
    near(loads.frontN, 8966.08, "Nf");
    near(loads.rearN, 6724.56, "Nr");
    near(loads.frontN + loads.rearN - 15690.64, 0, "force balance");
    near(1.2 * loads.frontN - 1.6 * loads.rearN, 0, "pitch balance");
    near(a.referenceGravityPotentialJ(9.80665), 8629.852, "potential");
    // Independent wrench/velocity transfer, DES031 9.3: both ports are 208 W.
    near(100 * 1.4 + 20 * 3.4, 208, "contact power");
    near(100 * 3 + 20 * 1 - 56 * 2, 208, "CG power");
    for (auto& w : d.wheels)
        (*w.unsprungCgFromCenterM.value)[2] = .02;
    const ComponentVehicle shifted(d);
    near(shifted.geometry().sprungCgM.value[2], 41. / 70 - 1. / 350, "U not W");
    d = fixture();
    d.assertions.totalMassKg = input(d, "assertions.totalMassKg", 1600. + 1e-9, "kg");
    const ComponentVehicle tolerance(d);
    near(tolerance.massProperties().totalMassKg.value, 1600, "mass assertion canonical");
}
void provenance() {
    const auto d = fixture();
    const ComponentVehicle a(d);
    for (const auto source : {Source::OfficialSpec, Source::Measured, Source::Calibrated, Source::Estimated, Source::Assumed}) {
        auto copy = d;
        copy.geometry.aM.source->source = source;
        if (source == Source::Calibrated)
            copy.geometry.aM.source->calibration = CalibrationRecord{
                "explicit mathematical method", "fit", vehicle::common::sha256("fit"), {"fit-run"}, "holdout", vehicle::common::sha256("holdout"), {"holdout-run"}};
        const ComponentVehicle c(copy);
        const auto& s = c.provenance().inputs.at("geometry.aM");
        require(s.source == source && sourceFromString(sourceName(source)) == source, "five source roundtrip");
        require(s.siUnits == "m" && s.domainReference == "flat-A/1" && s.sourceHash == vehicle::common::sha256(fixtureBytes), "traceability");
        require(c.geometry().wheelbaseM.parentPaths == std::vector<std::string>{"geometry.aM", "geometry.bM"}, "derived parents");
        require(c.geometry().wheelbaseM.configurationSha256 == c.configurationSha256(), "derived identity");
        if (source != Source::Assumed)
            require(c.configurationSha256() != a.configurationSha256(), "source hash");
    }
    auto changed = d;
    changed.domain->unsupportedCombinations += "; explicit domain edit";
    require(ComponentVehicle(changed).configurationSha256() != a.configurationSha256(), "domain hash");
    changed = d;
    changed.geometry.aM.source->sourceHash = vehicle::common::sha256("revised assumption");
    require(ComponentVehicle(changed).configurationSha256() != a.configurationSha256(), "sourceHash identity");
    require(vehicle::common::sha256(a.canonicalBytes()) == a.configurationSha256(), "common SHA");
    require(a.canonicalBytes().starts_with("6:schema26:component-vehicle-config-1\n"), "schema first record");
    changed = d;
    changed.definitionSchema = "component-vehicle-config-2";
    rejects([&] { ComponentVehicle bad(changed); }, ErrorCode::UnknownSchema, "definitionSchema");
}
void immutableConfig() {
    auto d = fixture();
    const ComponentVehicle a(d);
    const auto bytes = a.canonicalBytes(), hash = a.configurationSha256();
    auto& s = *d.geometry.aM.source;
    d.geometry.aM.value = 1.4;
    d.mass.sprungKg.value = 1450;
    s.sourceReference = "edited original";
    s.valueRangeSI[0].hi = 2;
    d.domain->purpose = "edited";
    const ComponentVehicle b(d);
    require(a.canonicalBytes() == bytes && a.configurationSha256() == hash && b.configurationSha256() != hash, "owning freeze");
    auto output = a.geometry();
    output.wheelCenterM[0][0] = 99;
    auto def = a.definition();
    def.wheels[0].unsprungKg.value = 99;
    for (int i = 0; i < 10; ++i) {
        (void)a.staticAxleLoads(9.80665);
        (void)a.referenceGravityPotentialJ(9.80665);
        require(a.canonicalBytes() == bytes && a.configurationSha256() == hash, "query purity");
    }
    auto invalid = fixture();
    invalid.mass.sprungKg.value = 0;
    rejects([&] { ComponentVehicle bad(invalid); }, ErrorCode::InvalidMass, "mass.sprungKg");
    require(a.canonicalBytes() == bytes && a.massProperties().totalMassKg.value == 1600, "failure atomicity");
    require(ComponentVehicle(fixture()).canonicalBytes() == bytes, "repeat deterministic");
    auto reordered = fixture();
    reordered.domain->ranges.clear();
    for (auto it = a.definition().domain->ranges.rbegin(); it != a.definition().domain->ranges.rend(); ++it)
        reordered.domain->ranges.insert(*it);
    require(ComponentVehicle(reordered).canonicalBytes() == bytes, "field insertion order irrelevant");
    auto zero = fixture();
    (*zero.wheels[0].unsprungCgFromCenterM.value)[0] = -0.;
    require(ComponentVehicle(zero).canonicalBytes() == bytes, "negative zero canonical");
    rejects([&] { (void)a.staticAxleLoads(0); }, ErrorCode::InvalidParameter, "gravityMps2");
    rejects([&] { (void)a.referenceGravityPotentialJ(std::numeric_limits<double>::quiet_NaN()); }, ErrorCode::NonFiniteParameter, "gravityMps2");
}
void inconsistentGeometry() {
    auto check = [](auto edit, ErrorCode code, std::string path) { auto d=fixture(); edit(d); rejects([&]{ ComponentVehicle bad(d); },code,path); };
    check([](auto& d) { d.assertions.wheelbaseM = input(d, "assertions.wheelbaseM", 2.85, "m"); }, ErrorCode::InconsistentGeometry, "assertions.wheelbaseM");
    check([](auto& d) { d.assertions.wheelbaseM = input(d, "assertions.wheelbaseM", 2.8 + 1e-6, "m"); }, ErrorCode::InconsistentGeometry, "assertions.wheelbaseM");
    check([](auto& d) { d.geometry.bM.value=1.5; d.assertions.wheelbaseM=input(d,"assertions.wheelbaseM",2.85,"m"); }, ErrorCode::InconsistentGeometry, "assertions.wheelbaseM");
    check([](auto& d) { d.assertions.frontStaticLoadFraction = input(d, "assertions.frontStaticLoadFraction", .5, "1"); }, ErrorCode::InconsistentGeometry, "assertions.frontStaticLoadFraction");
    check([](auto& d) { d.assertions.contactPointM[0] = input(d, "assertions.contactPointM[0]", Vector3{1.2, -.8, 0}, "m", "O"); }, ErrorCode::InconsistentGeometry, "assertions.contactPointM[0]");
    check([](auto& d) { d.geometry.totalCgHeightM.value = 0; }, ErrorCode::InvalidGeometry, "geometry.totalCgHeightM");
    check([](auto& d) { d.geometry.frontTrackM.value = -1; }, ErrorCode::InvalidGeometry, "geometry.frontTrackM");
    check([](auto& d) { d.wheels[0].effectiveRadiusM.value = 0; }, ErrorCode::InvalidGeometry, "wheels[0].effectiveRadiusM");
    check([](auto& d) { d.wheels[0].loadedRadiusM.value = -1; }, ErrorCode::InvalidGeometry, "wheels[0].loadedRadiusM");
    check([](auto& d) { for(auto& w:d.wheels) (*w.unsprungCgFromCenterM.value)[0]=100; }, ErrorCode::InvalidGeometry, "geometry.sprungCgM");
    check([](auto& d) { for(auto& w:d.wheels) (*w.unsprungCgFromCenterM.value)[2]=10; }, ErrorCode::InvalidGeometry, "geometry.sprungCgM");
    check([](auto& d) { d.assertions.sprungCgM = input(d, "assertions.sprungCgM", Vector3{0, 0, .55}, "m", "O"); }, ErrorCode::InconsistentMass, "assertions.sprungCgM");
    check([](auto& d) {
        const auto max = std::numeric_limits<double>::max();
        d.geometry.aM.value = max;
        d.geometry.bM.value = max;
        d.geometry.aM.source->valueRangeSI[0].hi = max;
        d.geometry.bM.source->valueRangeSI[0].hi = max;
        d.domain->ranges["geometry.aM"][0].hi = max;
        d.domain->ranges["geometry.bM"][0].hi = max;
    },
          ErrorCode::DerivedOverflow, "geometry.wheelbaseM");
}
void invalidInertia() {
    auto check = [](Tensor3 t, ErrorCode code) { auto d=fixture(); d.mass.sprungInertiaAtCgKgM2.value=t; rejects([&]{ ComponentVehicle bad(d); },code,"mass.sprungInertiaAtCgKgM2"); };
    for (std::size_t j : {0U, 4U, 8U}) {
        Tensor3 t{500, 0, 0, 0, 1800, 0, 0, 0, 2000};
        t[j] = 0;
        check(t, ErrorCode::InvalidInertia);
        t[j] = -1;
        check(t, ErrorCode::InvalidInertia);
    }
    check({1, 0, 0, 0, 1, 0, 0, 0, 3}, ErrorCode::InvalidInertia);
    check({1e-12, 0, 0, 0, 1, 0, 0, 0, 1}, ErrorCode::IllConditionedInertia);
    check({500, 1, 0, 0, 1800, 0, 0, 0, 2000}, ErrorCode::InconsistentInertia);
    for (double v : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()})
        check({v, 0, 0, 0, 1800, 0, 0, 0, 2000}, ErrorCode::NonFiniteParameter);
    auto d = fixture();
    d.mass.sprungInertiaAtCgKgM2.value = Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1};
    const ComponentVehicle thin(d);
    require(thin.massProperties().inertiaDiagnostics[0].secondMomentMinimumEigenvalue == 0, "PSD zero accepted");
    // Rotated physical inertia with known eigenvalues (1,2,3), non-diagonal Jacobi path.
    d.mass.sprungInertiaAtCgKgM2.value = Tensor3{1.5, -.5, 0, -.5, 1.5, 0, 0, 0, 3};
    const ComponentVehicle rotated(d);
    near(rotated.massProperties().inertiaDiagnostics[0].conditionNumber, 3, "rotated spectrum");
    d.mass.sprungInertiaAtCgKgM2.value = Tensor3{30. / 9, -6. / 9, 0, -6. / 9, 27. / 9, 6. / 9, 0, 6. / 9, 24. / 9};
    const ComponentVehicle spatial(d);
    near(spatial.massProperties().inertiaDiagnostics[0].conditionNumber, 2, "rational orthogonal rotation spectrum 2,3,4");
    require(spatial.massProperties().inertiaDiagnostics[0].inertiaSweeps > 0 &&
                spatial.massProperties().inertiaDiagnostics[0].inertiaSweeps <= 32,
            "bounded Jacobi sweeps");
    d.mass.sprungInertiaAtCgKgM2.value = Tensor3{1, 0, 0, 0, 2 + 5e-13, 0, 0, 0, 1};
    const ComponentVehicle roundoff(d);
    require(roundoff.massProperties().inertiaDiagnostics[0].secondMomentMinimumEigenvalue < 0, "negative roundoff spectrum retained");
    for (double j : {0., -1., 2.01}) {
        d = fixture();
        d.wheels[0].spinInertiaKgM2.value = j;
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidInertia, "wheels[0].spinInertiaKgM2");
    }
    d = fixture();
    (*d.wheels[0].unsprungCgFromCenterM.value)[2] = .1;
    d.wheels[0].spinInertiaKgM2.value = 2.4;
    const ComponentVehicle offset(d);
    near(offset.massProperties().spinInertiaKgM2[0], 2.4, "W-axis shifted upper bound");
    d = fixture();
    d.assertions.totalLockedInertiaAtCgKgM2 = input(d, "assertions.totalLockedInertiaAtCgKgM2", Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", "O");
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidReference, "assertions.totalLockedInertiaAtCgKgM2.source.referencePoint");
}
// Enumerate the public required fields, keeping omission tests independent of production visitation.
template <class F>
void eachInput(VehicleDefinition& d, F f) {
    f(d.geometry.aM, "geometry.aM");
    f(d.geometry.bM, "geometry.bM");
    f(d.geometry.frontTrackM, "geometry.frontTrackM");
    f(d.geometry.rearTrackM, "geometry.rearTrackM");
    f(d.geometry.totalCgHeightM, "geometry.totalCgHeightM");
    f(d.mass.sprungKg, "mass.sprungKg");
    f(d.mass.sprungInertiaAtCgKgM2, "mass.sprungInertiaAtCgKgM2");
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = d.wheels[i];
        const auto p = "wheels[" + std::to_string(i) + "].";
        f(w.unsprungKg, p + "unsprungKg");
        f(w.loadedRadiusM, p + "loadedRadiusM");
        f(w.effectiveRadiusM, p + "effectiveRadiusM");
        f(w.unsprungCgFromCenterM, p + "unsprungCgFromCenterM");
        f(w.lockedInertiaAtUnsprungCgKgM2, p + "lockedInertiaAtUnsprungCgKgM2");
        f(w.spinInertiaKgM2, p + "spinInertiaKgM2");
    }
}
void missingParameter() {
    auto original = fixture();
    eachInput(original, [&](auto&, const std::string& target) {
        auto d = fixture();
        eachInput(d, [&](auto& p, const std::string& path) { if(path==target) p.value.reset(); });
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingParameter, target);
        d = fixture();
        eachInput(d, [&](auto& p, const std::string& path) { if(path==target) p.source.reset(); });
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingSource, target + ".source");
        const std::array<std::pair<std::string SourceRecord::*, const char*>, 14> fields{{{&SourceRecord::sourceReference, "sourceReference"}, {&SourceRecord::sourceHash, "sourceHash"}, {&SourceRecord::applicableIdentity, "applicableIdentity"}, {&SourceRecord::sourceVersion, "sourceVersion"}, {&SourceRecord::originalUnits, "originalUnits"}, {&SourceRecord::siUnits, "siUnits"}, {&SourceRecord::conversionReference, "conversionReference"}, {&SourceRecord::frame, "frame"}, {&SourceRecord::referencePoint, "referencePoint"}, {&SourceRecord::quantityDefinition, "quantityDefinition"}, {&SourceRecord::extractionDate, "extractionDate"}, {&SourceRecord::licenseStatus, "licenseStatus"}, {&SourceRecord::uncertainty, "uncertainty"}, {&SourceRecord::domainReference, "domainReference"}}};
        for (const auto& [member, name] : fields) {
            d = fixture();
            eachInput(d, [&](auto& p, const std::string& path) {if(path==target) ((*p.source).*member).clear(); });
            const auto code = std::string(name) == "referencePoint" && target.find("Inertia") != std::string::npos ? ErrorCode::MissingInertiaReference : ErrorCode::MissingSource;
            rejects([&] { ComponentVehicle bad(d); }, code, target + ".source." + name);
        }
    });
    auto d = fixture();
    d.domain.reset();
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingDomain, "domain");
    d = fixture();
    d.mass.sprungInertiaAtCgKgM2.source->referencePoint.clear();
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingInertiaReference, "mass.sprungInertiaAtCgKgM2.source.referencePoint");
    d = fixture();
    d.geometry.aM.value = std::numeric_limits<double>::quiet_NaN();
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::NonFiniteParameter, "geometry.aM");
    for (double kg : {0., -1.}) {
        d = fixture();
        d.mass.sprungKg.value = kg;
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidMass, "mass.sprungKg");
        d = fixture();
        d.wheels[0].unsprungKg.value = kg;
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidMass, "wheels[0].unsprungKg");
    }
    for (double kg : {1650., 1600. + 1e-3}) {
        d = fixture();
        d.assertions.totalMassKg = input(d, "assertions.totalMassKg", kg, "kg");
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InconsistentMass, "assertions.totalMassKg");
    }
    for (const auto& [member, name] : std::array<std::pair<std::string ParameterDomain::*, const char*>, 8>{{{&ParameterDomain::domainId, "domainId"}, {&ParameterDomain::version, "version"}, {&ParameterDomain::referenceIdentity, "referenceIdentity"}, {&ParameterDomain::loadingId, "loadingId"}, {&ParameterDomain::purpose, "purpose"}, {&ParameterDomain::referenceRoad, "referenceRoad"}, {&ParameterDomain::referenceConvention, "referenceConvention"}, {&ParameterDomain::unsupportedCombinations, "unsupportedCombinations"}}}) {
        d = fixture();
        ((*d.domain).*member).clear();
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingDomain, "domain." + std::string(name));
    }
    d = fixture();
    d.domain->ranges.erase("geometry.aM");
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingDomain, "geometry.aM.domain");
    d = fixture();
    d.geometry.aM.source->valueRangeSI.clear();
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingDomain, "geometry.aM.valueRangeSI");
}
void unknownSource() {
    for (const auto text : {"synthetic", "derived", "unknown", "Assumed", "ASSUMED", ""})
        rejects([&] { (void)sourceFromString(text); }, ErrorCode::UnknownSource, "source");
    auto d = fixture();
    d.geometry.aM.source->source = static_cast<Source>(99);
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::UnknownSource, "geometry.aM.source.source");
    d = fixture();
    d.geometry.aM.source->source.reset();
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingSource, "geometry.aM.source.source");
    for (auto hash : {std::string(63, 'a'), std::string(64, 'G'), std::string(64, '0')}) {
        d = fixture();
        d.geometry.aM.source->sourceHash = hash;
        rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidSourceHash, "geometry.aM.source.sourceHash");
    }
    d = fixture();
    d.geometry.aM.source->siUnits = "mm";
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidUnits, "geometry.aM.source.siUnits");
    d = fixture();
    d.geometry.aM.source->applicableIdentity = "different vehicle";
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::SourceIdentityMismatch, "geometry.aM.source.applicableIdentity");
    d = fixture();
    d.domain->ranges["geometry.aM"][0].hi = 1.1;
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::OutOfParameterDomain, "geometry.aM");
    d = fixture();
    d.geometry.aM.source->source = Source::Calibrated;
    d.geometry.aM.source->calibration = CalibrationRecord{"fit", "a", vehicle::common::sha256("a"), {"same-run"}, "b", vehicle::common::sha256("b"), {"same-run"}};
    d.domain->policy = SourcePolicy::Scientific;
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidSource, "geometry.aM.source.calibration");
    d = fixture();
    d.geometry.aM.source->sourceReference = " \t";
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingSource, "geometry.aM.source.sourceReference");
    d = fixture();
    d.domain->referenceRollPitchSteerCamberRad.reset();
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::MissingDomain, "domain.referenceRollPitchSteerCamberRad");
    d = fixture();
    (*d.domain->referenceRollPitchSteerCamberRad)[0] = .1;
    rejects([&] { ComponentVehicle bad(d); }, ErrorCode::InvalidDomain, "domain.referenceRollPitchSteerCamberRad");
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "geometry")
            geometry();
        else if (name == "mass_partition")
            massPartition();
        else if (name == "provenance")
            provenance();
        else if (name == "immutable_config")
            immutableConfig();
        else if (name == "inconsistent_geometry")
            inconsistentGeometry();
        else if (name == "invalid_inertia")
            invalidInertia();
        else if (name == "missing_parameter")
            missingParameter();
        else if (name == "unknown_source")
            unknownSource();
        else
            return 2;
        std::cout << "component." << name << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
