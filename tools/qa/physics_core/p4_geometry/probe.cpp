// PHYS-CORE-1218-P4 geometry-identity audit.
// Calls the unmodified vehicle library and an independent rational reference.
// scientific_validation: unvalidated. Not an RD72 study identity.
#include "vehicle/common/sha256.hpp"
#include "vehicle/component_vehicle.hpp"
#include "vehicle/extended.hpp"
#include "vehicle/lateral.hpp"
#include "vehicle/prototype_assembly.hpp"

#include <bit>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>

namespace {
using vehicle::component::ComponentError;
using vehicle::component::ComponentVehicle;
using vehicle::component::ErrorCode;
using vehicle::component::Parameter;
using vehicle::component::ParameterDomain;
using vehicle::component::Range;
using vehicle::component::Source;
using vehicle::component::SourcePolicy;
using vehicle::component::SourceRecord;
using vehicle::component::Tensor3;
using vehicle::component::Vector3;
using vehicle::component::VehicleDefinition;
using vehicle::component::errorCodeName;
using vehicle::prototype::AssemblyDefinition;
using vehicle::prototype::AssemblyError;
using vehicle::prototype::AssemblyMassElement;
using vehicle::prototype::ComponentCatalog;
using vehicle::prototype::ComponentInstance;
using vehicle::prototype::ComponentKind;
using vehicle::prototype::ComponentModel;
using vehicle::prototype::MassGroup;
using vehicle::prototype::MassShape;
using vehicle::prototype::ParameterId;
using vehicle::prototype::PrototypeAssembly;

struct Rat {
    __int128 n = 0;
    __int128 d = 1;
};

__int128 igcd(__int128 a, __int128 b) {
    if (a < 0)
        a = -a;
    if (b < 0)
        b = -b;
    while (b) {
        const __int128 t = a % b;
        a = b;
        b = t;
    }
    return a == 0 ? 1 : a;
}

Rat norm(Rat r) {
    if (r.d < 0) {
        r.n = -r.n;
        r.d = -r.d;
    }
    const __int128 g = igcd(r.n, r.d);
    r.n /= g;
    r.d /= g;
    return r;
}

Rat R(long long n, long long d = 1) { return norm(Rat{n, d}); }

Rat operator+(Rat a, Rat b) { return norm({a.n * b.d + b.n * a.d, a.d * b.d}); }
Rat operator-(Rat a, Rat b) { return norm({a.n * b.d - b.n * a.d, a.d * b.d}); }
Rat operator*(Rat a, Rat b) { return norm({a.n * b.n, a.d * b.d}); }
Rat operator/(Rat a, Rat b) { return norm({a.n * b.d, a.d * b.n}); }
bool operator==(Rat a, Rat b) { return a.n == b.n && a.d == b.d; }

std::string u128(__int128 v) {
    if (v < 0)
        return "-" + u128(-v);
    if (v == 0)
        return "0";
    std::string s;
    while (v) {
        s.insert(s.begin(), char('0' + static_cast<int>(v % 10)));
        v /= 10;
    }
    return s;
}

std::string frac(Rat r) { return u128(r.n) + "/" + u128(r.d); }

std::string decimal(Rat r) {
    if (r.n < 0)
        return "-" + decimal(Rat{-r.n, r.d});
    __int128 n = r.n;
    __int128 d = r.d;
    int twos = 0, fives = 0;
    while (d % 2 == 0) {
        d /= 2;
        ++twos;
    }
    while (d % 5 == 0) {
        d /= 5;
        ++fives;
    }
    if (d != 1) {
        const __int128 den = r.d;
        std::string out = u128(n / den) + ".";
        __int128 rem = n % den;
        for (int i = 0; i < 24 && rem; ++i) {
            rem *= 10;
            out.push_back(static_cast<char>('0' + static_cast<int>(rem / den)));
            rem %= den;
        }
        if (rem)
            out += "...";
        return out;
    }
    const int scale = twos > fives ? twos : fives;
    for (int i = twos; i < scale; ++i)
        n *= 2;
    for (int i = fives; i < scale; ++i)
        n *= 5;
    std::string digits = u128(n);
    if (scale == 0)
        return digits;
    if (static_cast<int>(digits.size()) <= scale)
        digits = std::string(static_cast<std::size_t>(scale - static_cast<int>(digits.size()) + 1), '0') + digits;
    const auto point = digits.size() - static_cast<std::size_t>(scale);
    auto out = digits.substr(0, point) + "." + digits.substr(point);
    while (!out.empty() && out.back() == '0')
        out.pop_back();
    if (!out.empty() && out.back() == '.')
        out.pop_back();
    return out;
}

Rat fromDouble(double x) {
    if (x == 0)
        return R(0);
    const bool neg = x < 0;
    if (neg)
        x = -x;
    int exp = 0;
    const double mant = std::frexp(x, &exp);
    const auto bits = static_cast<__int128>(std::llrint(std::ldexp(mant, 53)));
    Rat r{bits, 1};
    const int shift = exp - 53;
    if (shift >= 0)
        r.n <<= shift;
    else
        r.d <<= -shift;
    r = norm(r);
    if (neg)
        r.n = -r.n;
    return r;
}

Rat absDiff(Rat exact, double actual) {
    Rat d = exact - fromDouble(actual);
    if (d.n < 0)
        d.n = -d.n;
    return d;
}

void line(const std::string& key, const std::string& value) { std::cout << key << "=" << value << "\n"; }

std::string num(double x) {
    std::ostringstream out;
    out.precision(17);
    out << x;
    return out.str();
}

void show(const std::string& key, Rat r) {
    line(key + ".fraction", frac(r));
    line(key + ".decimal", decimal(r));
}

void compare(const std::string& key, Rat exact, double actual) {
    const Rat err = absDiff(exact, actual);
    show(key + ".exact", exact);
    std::cout.precision(17);
    std::cout << key << ".library=" << actual << "\n" << std::hexfloat << key << ".library_hexfloat=" << actual << std::defaultfloat << "\n";
    show(key + ".abs_error", err);
    line(key + ".class", err == R(0) ? "DECIMAL_EXACT" : "DECIMAL_OFFSET");
}

#ifndef P4_BASELINE
#define P4_BASELINE "unknown"
#endif

const Rat kMass = R(1600);
const Rat kG = R(980665, 100000);
const Rat kWeight = kMass * kG;
const Rat kLateralA = R(6, 5);
const Rat kLateralB = R(3, 2);
const Rat kLateralL = kLateralA + kLateralB;
const Rat kLateralF = kLateralB / kLateralL;
const Rat kExtendedL = R(285, 100);
const Rat kExtendedF = R(1, 2);
const Rat kSpeed = R(20);
const Rat kCorner = R(60000);

Rat yawGain(Rat mass, Rat a, Rat b, Rat cf, Rat cr, Rat speed) {
    const Rat length = a + b;
    const Rat k = (mass / length) * (b / cf - a / cr);
    return speed / (length + k * speed * speed);
}

SourceRecord sourceFor(const std::string& identity, const std::string& unit, const std::string& frame,
                       const std::string& point, const std::string& domain, std::size_t count) {
    SourceRecord s;
    s.source = Source::Assumed;
    s.sourceReference = "inline:PHYS-CORE-1218-P4 assumed synthetic geometry; not a measured vehicle";
    s.sourceHash = vehicle::common::sha256(s.sourceReference);
    s.applicableIdentity = identity;
    s.sourceVersion = "1";
    s.originalUnits = s.siUnits = unit;
    s.conversionReference = "identity SI";
    s.frame = frame;
    s.referencePoint = point;
    s.quantityDefinition = "explicit assumed mathematical input";
    s.extractionDate = "2026-12-18";
    s.licenseStatus = "original assumed fixture";
    s.uncertainty = "missing";
    s.domainReference = domain;
    s.valueRangeSI.assign(count, Range{-1e8, 1e8});
    return s;
}

template <class T>
Parameter<T> param(T value, const std::string& identity, const std::string& unit, const std::string& frame,
                   const std::string& point, const std::string& domain) {
    const std::size_t count = [] {
        if constexpr (std::is_same_v<T, double>)
            return std::size_t{1};
        else
            return std::tuple_size_v<T>;
    }();
    return {value, sourceFor(identity, unit, frame, point, domain, count)};
}

void readFactory(const char* name, vehicle::Powertrain power) {
    const auto c = vehicle::assumedExtendedDemo(power);
    const auto bare = vehicle::lateral::Parameters{};
    line(std::string(name) + ".powertrain", power == vehicle::Powertrain::Electric ? "electric" : "combustion");
    line(std::string(name) + ".base.massKg", num(c.base.massKg));
    line(std::string(name) + ".payloadKg", num(c.payloadKg));
    line(std::string(name) + ".wheelbaseM", num(c.wheelbaseM));
    line(std::string(name) + ".cgHeightM", num(c.cgHeightM));
    line(std::string(name) + ".frontStaticLoadFraction", num(c.frontStaticLoadFraction));
    line(std::string(name) + ".frontDriveTorqueFraction", num(c.frontDriveTorqueFraction));
    line(std::string(name) + ".lateral.massKg", num(c.lateralAssumed.massKg));
    line(std::string(name) + ".lateral.yawInertiaKgM2", num(c.lateralAssumed.yawInertiaKgM2));
    line(std::string(name) + ".lateral.aM", num(c.lateralAssumed.frontAxleToCgM));
    line(std::string(name) + ".lateral.bM", num(c.lateralAssumed.rearAxleToCgM));
    line(std::string(name) + ".lateral.cf", num(c.lateralAssumed.frontCorneringStiffnessNPerRad));
    line(std::string(name) + ".lateral.cr", num(c.lateralAssumed.rearCorneringStiffnessNPerRad));
    line(std::string(name) + ".grade", num(c.base.roadGrade));
    line(std::string(name) + ".steerRad", num(c.steerAngleRad));
    line(std::string(name) + ".crossWindMps", num(c.crossWindMps));
    line(std::string(name) + ".initialSpeedMps", num(c.base.initialSpeedMps));
    const bool sameGeometry = c.wheelbaseM == 2.85 && c.frontStaticLoadFraction == 0.50 &&
                              c.lateralAssumed.frontAxleToCgM == bare.frontAxleToCgM &&
                              c.lateralAssumed.rearAxleToCgM == bare.rearAxleToCgM &&
                              c.lateralAssumed.massKg == bare.massKg &&
                              c.lateralAssumed.yawInertiaKgM2 == bare.yawInertiaKgM2;
    line(std::string(name) + ".stores_header_geometry_together", sameGeometry ? "yes" : "no");
    vehicle::ExtendedExperiment experiment(c);
    const auto snap = experiment.snapshot();
    line(std::string(name) + ".init.frontN", num(snap.axles[0].normalForceN));
    line(std::string(name) + ".init.rearN", num(snap.axles[1].normalForceN));
    line(std::string(name) + ".init.frontLeftN", num(snap.axles[0].leftNormalForceN));
    line(std::string(name) + ".init.frontRightN", num(snap.axles[0].rightNormalForceN));
    line(std::string(name) + ".init.speed", num(snap.motion.speedMps));
    line(std::string(name) + ".init.yawRate", num(snap.yawRateRadS));
    line(std::string(name) + ".config_after_init.lateral.massKg", num(experiment.config().lateralAssumed.massKg));
    compare(std::string(name) + ".init_front_vs_decimal_half_weight", kWeight * kExtendedF, snap.axles[0].normalForceN);
    compare(std::string(name) + ".init_rear_vs_decimal_half_weight", kWeight * (R(1) - kExtendedF), snap.axles[1].normalForceN);
    compare(std::string(name) + ".init_front_vs_lateral_geometry", kWeight * kLateralF, snap.axles[0].normalForceN);
    compare(std::string(name) + ".init_rear_vs_lateral_geometry", kWeight * (R(1) - kLateralF), snap.axles[1].normalForceN);
    const Rat front = fromDouble(snap.axles[0].normalForceN);
    const Rat rear = fromDouble(snap.axles[1].normalForceN);
    const Rat binaryWeight = fromDouble(1600.0 * 9.80665);
    line(std::string(name) + ".init_split_matches_binary_half",
         (front == binaryWeight * R(1, 2) && rear == binaryWeight * R(1, 2)) ? "yes" : "no");
    line(std::string(name) + ".stored_lateral_mass_still_1500", experiment.config().lateralAssumed.massKg == 1500.0 ? "yes" : "no");
}

void stepDoesNotStoreMassOverwrite() {
    auto c = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    c.base.initialSpeedMps = 20;
    c.base.durationS = 0.001;
    c.base.throttle = 0;
    c.base.brake = 0;
    c.steerAngleRad = 0.01;
    vehicle::ExtendedExperiment experiment(c);
    experiment.start();
    experiment.step();
    const auto after = experiment.config();
    line("step.stored_lateral_massKg", num(after.lateralAssumed.massKg));
    line("step.stored_aM", num(after.lateralAssumed.frontAxleToCgM));
    line("step.stored_bM", num(after.lateralAssumed.rearAxleToCgM));
    line("step.stored_wheelbaseM", num(after.wheelbaseM));
    line("step.stored_front_fraction", num(after.frontStaticLoadFraction));
    line("step.published_speed", num(experiment.snapshot().motion.speedMps));
    line("step.mass_overwrite_persisted", after.lateralAssumed.massKg == 1500.0 ? "no" : "yes");
    line("step.note", "extended.cpp copies totalMass onto a local lateral parameter when speed>=0.5; the stored lateral mass is not that copy. This probe does not use the lateral integrator as the truth of that assignment.");
}

void inversion() {
    const Rat aFromExtended = (R(1) - kExtendedF) * kExtendedL;
    const Rat bFromExtended = kExtendedF * kExtendedL;
    const Rat lFromLateral = kLateralA + kLateralB;
    const Rat fFromLateral = kLateralB / lFromLateral;
    show("invert.extended_L_f_to_a", aFromExtended);
    show("invert.extended_L_f_to_b", bFromExtended);
    show("invert.lateral_ab_to_L", lFromLateral);
    show("invert.lateral_ab_to_front_fraction", fFromLateral);
    line("invert.simultaneous", (aFromExtended == kLateralA && bFromExtended == kLateralB && lFromLateral == kExtendedL && fFromLateral == kExtendedF) ? "consistent" : "contradiction");
    show("invert.wheelbase_gap_m", kExtendedL - lFromLateral);
    show("invert.front_fraction_gap", kExtendedF - fFromLateral);
    show("invert.front_load_gap_N", kWeight * (kExtendedF - fFromLateral));
    line("invert.consistent_input", "L=27/10 m and front fraction=5/9 invert to a=6/5 m, b=3/2 m");
    line("invert.inconsistent_input", "stored L=2.85 m, front fraction=0.5 together with stored a=1.2 m, b=1.5 m");
}

VehicleDefinition componentDef(double a, double b) {
    VehicleDefinition d;
    d.identity = "p4-geometry-component";
    d.configurationId = "assumed";
    d.loadingId = "fixed-math";
    d.definitionSchema = std::string(vehicle::component::definitionSchema);
    d.geometryContract = std::string(vehicle::component::geometryContract);
    d.massContract = std::string(vehicle::component::massContract);
    d.domain = ParameterDomain{"p4", "1", d.identity, d.loadingId, SourcePolicy::Exploratory,
                               "assumed mathematical fixture", "flat", std::array<double, 4>{0, 0, 0, 0},
                               "B fixed O", "no measured vehicle", true, {}};
    const auto set = [&](const std::string& path, auto value, const std::string& unit, const std::string& point) {
        auto parameter = param(value, d.identity, unit, "B", point, "p4/1");
        d.domain->ranges[path] = parameter.source->valueRangeSI;
        return parameter;
    };
    d.geometry.aM = set("geometry.aM", a, "m", "quantity_definition");
    d.geometry.bM = set("geometry.bM", b, "m", "quantity_definition");
    d.geometry.frontTrackM = set("geometry.frontTrackM", 1.6, "m", "quantity_definition");
    d.geometry.rearTrackM = set("geometry.rearTrackM", 1.5, "m", "quantity_definition");
    d.geometry.totalCgHeightM = set("geometry.totalCgHeightM", 0.5, "m", "quantity_definition");
    d.mass.sprungKg = set("mass.sprungKg", 1400.0, "kg", "quantity_definition");
    d.mass.sprungInertiaAtCgKgM2 = set("mass.sprungInertiaAtCgKgM2", Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = "wheels[" + std::to_string(i) + "].";
        auto& w = d.wheels[i];
        w.unsprungKg = set(p + "unsprungKg", 50.0, "kg", "quantity_definition");
        w.loadedRadiusM = set(p + "loadedRadiusM", 0.25, "m", "quantity_definition");
        w.effectiveRadiusM = set(p + "effectiveRadiusM", 0.25, "m", "quantity_definition");
        w.unsprungCgFromCenterM = set(p + "unsprungCgFromCenterM", Vector3{0, 0, 0}, "m", "W_" + std::to_string(i));
        w.lockedInertiaAtUnsprungCgKgM2 = set(p + "lockedInertiaAtUnsprungCgKgM2", Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", "U0_" + std::to_string(i));
        w.spinInertiaKgM2 = set(p + "spinInertiaKgM2", 2.0, "kg*m^2", "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    return d;
}

void componentCases() {
    auto consistent = componentDef(1.2, 1.5);
    const ComponentVehicle derived(consistent);
    line("component.consistent.derived_L", num(derived.geometry().wheelbaseM.value));
    line("component.consistent.derived_front_fraction", num(derived.geometry().frontStaticLoadFraction.value));
    line("component.consistent.formula_L", derived.geometry().wheelbaseM.formulaId);
    line("component.consistent.formula_f", derived.geometry().frontStaticLoadFraction.formulaId);
    line("component.consistent.parents", "geometry.aM,geometry.bM");
    consistent.assertions.wheelbaseM = param(derived.geometry().wheelbaseM.value, consistent.identity, "m", "B", "quantity_definition", "p4/1");
    consistent.assertions.frontStaticLoadFraction = param(derived.geometry().frontStaticLoadFraction.value, consistent.identity, "1", "B", "quantity_definition", "p4/1");
    consistent.domain->ranges["assertions.wheelbaseM"] = consistent.assertions.wheelbaseM->source->valueRangeSI;
    consistent.domain->ranges["assertions.frontStaticLoadFraction"] = consistent.assertions.frontStaticLoadFraction->source->valueRangeSI;
    const ComponentVehicle accepted(consistent);
    const auto loads = accepted.staticAxleLoads(9.80665);
    line("component.consistent.accepted", "yes");
    compare("component.consistent.front_vs_lateral_fraction", kWeight * kLateralF, loads.frontN);
    compare("component.consistent.rear_vs_lateral_fraction", kWeight * (kLateralA / kLateralL), loads.rearN);
    line("component.consistent.note", "assertion values are the component's own a+b and b/(a+b) reads, not the extended 2.85/0.5 pair");

    auto badL = componentDef(1.2, 1.5);
    badL.assertions.wheelbaseM = param(2.85, badL.identity, "m", "B", "quantity_definition", "p4/1");
    badL.domain->ranges["assertions.wheelbaseM"] = badL.assertions.wheelbaseM->source->valueRangeSI;
    try {
        ComponentVehicle rejected(badL);
        line("component.inconsistent_L.rejected", "no");
    } catch (const ComponentError& error) {
        line("component.inconsistent_L.rejected", "yes");
        line("component.inconsistent_L.code", std::string(errorCodeName(error.code())));
        line("component.inconsistent_L.path", error.fieldPath());
    }
    auto badF = componentDef(1.2, 1.5);
    badF.assertions.frontStaticLoadFraction = param(0.5, badF.identity, "1", "B", "quantity_definition", "p4/1");
    badF.domain->ranges["assertions.frontStaticLoadFraction"] = badF.assertions.frontStaticLoadFraction->source->valueRangeSI;
    try {
        ComponentVehicle rejected(badF);
        line("component.inconsistent_f.rejected", "no");
    } catch (const ComponentError& error) {
        line("component.inconsistent_f.rejected", "yes");
        line("component.inconsistent_f.code", std::string(errorCodeName(error.code())));
        line("component.inconsistent_f.path", error.fieldPath());
    }
}

struct Part {
    Rat mass, x, y, z, izz;
};

Rat assemblyIzz(const Part* parts, std::size_t n, Rat xg, Rat yg) {
    Rat sum = R(0);
    for (std::size_t i = 0; i < n; ++i) {
        const Rat dx = parts[i].x - xg;
        const Rat dy = parts[i].y - yg;
        sum = sum + parts[i].izz + parts[i].mass * (dx * dx + dy * dy);
    }
    return sum;
}

PrototypeAssembly makeAssembly(double packX, bool dropPosition, bool dropInertia) {
    const std::string id = "p4-synth";
    const std::string domain = "math/1";
    ComponentCatalog catalog;
    AssemblyDefinition definition{id, "assumed", "fixed", {}, {}, {}};
    definition.mounts.push_back({"body", "", param(vehicle::prototype::identityRotation, id, "1", "B", "O", domain),
                                 param(Vector3{0, 0, 0}, id, "m", "B", "O", domain)});
    const auto addModel = [&](const std::string& name, double mass) {
        ComponentModel model;
        model.key = {name, "1"};
        model.kind = ComponentKind::Body;
        model.domain = {"math", "1", "assumed synthetic", "not measured"};
        model.parameters[ParameterId::MassKg] = {"kg", param(mass, name, "kg", "F", "quantity_definition", domain)};
        catalog.importModels({model});
        catalog.importInstances({ComponentInstance{name, model.key}});
    };
    addModel("chassis", 1200);
    addModel("pack", 200);
    const Tensor3 wheelI{1, 0, 0, 0, 2, 0, 0, 0, 1};
    const Tensor3 chassisI{400, 0, 0, 0, 900, 0, 0, 0, 1100};
    const Tensor3 zero{};
    definition.elements.push_back(AssemblyMassElement{"chassis", "chassis", "body", MassGroup::Sprung, MassShape::Rigid,
                                                      param(Vector3{0, 0, 0.5}, "chassis", "m", "F", "O_F", domain),
                                                      param(chassisI, "chassis", "kg*m^2", "F", "CG_F", domain), std::nullopt});
    Parameter<Vector3> packCg = param(Vector3{packX, 0, 0.5}, "pack", "m", "F", "O_F", domain);
    Parameter<Tensor3> packI = param(zero, "pack", "kg*m^2", "F", "CG_F", domain);
    if (dropPosition)
        packCg.value.reset();
    if (dropInertia)
        packI.value.reset();
    definition.elements.push_back(AssemblyMassElement{"pack", "pack", "body", MassGroup::Sprung,
                                                      dropInertia ? MassShape::Rigid : MassShape::PointMass, packCg, packI, std::nullopt});
    const MassGroup groups[4] = {MassGroup::FL, MassGroup::FR, MassGroup::RL, MassGroup::RR};
    for (std::size_t i = 0; i < 4; ++i) {
        const double x = i < 2 ? 1.5 : -1.5;
        const double y = i % 2 == 0 ? 0.75 : -0.75;
        const std::string name = "wheel" + std::to_string(i);
        addModel(name, 50);
        const Vector3 center{x, y, 0.25};
        const Vector3 contact{x, y, 0};
        definition.elements.push_back(AssemblyMassElement{name, name, "body", groups[i], MassShape::Rigid,
                                                          param(center, name, "m", "F", "O_F", domain),
                                                          param(wheelI, name, "kg*m^2", "F", "CG_F", domain), std::nullopt});
        definition.wheels[i] = {"body", param(center, id, "m", "body", "O_body", domain), param(contact, id, "m", "body", "O_body", domain),
                                param(0.25, id, "m", "body", "O_body", domain), param(0.25, id, "m", "body", "O_body", domain),
                                param(2.0, id, "kg*m^2", "body", "O_body", domain), std::nullopt};
    }
    return PrototypeAssembly(catalog, definition);
}

void foreAft() {
    const Rat pack = R(1, 2);
    const Rat xFront = R(3, 2);
    const Rat xRear = R(-3, 2);
    const Rat length = xFront - xRear;
    const Part fixed[] = {
        {R(1200), R(0), R(0), R(1, 2), R(1100)},
        {R(50), xFront, R(3, 4), R(1, 4), R(1)},
        {R(50), xFront, R(-3, 4), R(1, 4), R(1)},
        {R(50), xRear, R(3, 4), R(1, 4), R(1)},
        {R(50), xRear, R(-3, 4), R(1, 4), R(1)},
    };
    for (const std::pair<const char*, Rat> placement : {std::pair<const char*, Rat>{"center", R(0)}, {"fore", pack}, {"aft", R(0) - pack}}) {
        const std::string tag = placement.first;
        Part parts[6];
        for (int i = 0; i < 5; ++i)
            parts[i + 1] = fixed[i];
        parts[0] = {R(200), placement.second, R(0), R(1, 2), R(0)};
        Rat mass = R(0), mx = R(0), my = R(0);
        for (const auto& p : parts) {
            mass = mass + p.mass;
            mx = mx + p.mass * p.x;
            my = my + p.mass * p.y;
        }
        const Rat xg = mx / mass;
        const Rat yg = my / mass;
        const Rat a = xFront - xg;
        const Rat b = xg - xRear;
        const Rat nf = kWeight * (b / length);
        const Rat nr = kWeight * (a / length);
        const Rat moment = nf * a - nr * b;
        if (!(mass == kMass && yg == R(0) && nf + nr == kWeight && moment == R(0) && a + b == length))
            throw std::logic_error("independent static check failed to close");
        const Rat izz = assemblyIzz(parts, 6, xg, yg);
        const double packX = placement.second == pack ? 0.5 : (placement.second.n < 0 ? -0.5 : 0);
        const auto assembly = makeAssembly(packX, false, false);
        line("assembly." + tag + ".library_massKg", num(assembly.total().massKg));
        compare("assembly." + tag + ".mass", mass, assembly.total().massKg);
        compare("assembly." + tag + ".cg_x", xg, assembly.total().cgM[0]);
        compare("assembly." + tag + ".cg_y", yg, assembly.total().cgM[1]);
        compare("assembly." + tag + ".cg_z", (R(1200) * R(1, 2) + R(200) * R(1, 2) + R(200) * R(1, 4)) / kMass, assembly.total().cgM[2]);
        compare("assembly." + tag + ".izz", izz, assembly.total().inertiaAtCgKgM2[8]);
        show("assembly." + tag + ".a", a);
        show("assembly." + tag + ".b", b);
        show("assembly." + tag + ".front_fraction", b / length);
        show("assembly." + tag + ".frontN", nf);
        show("assembly." + tag + ".rearN", nr);
        line("assembly." + tag + ".axle_load_source", "independent static moment; PrototypeAssembly does not publish axle loads");
        line("assembly." + tag + ".yaw_gain_from_geometry_alone", "CANNOT_BE_DETERMINED");
        line("assembly." + tag + ".yaw_gain_reason", "cornering stiffness is not a mass, mount, or inertia quantity on this assembly");
        const Rat overlay = yawGain(mass, a, b, kCorner, kCorner, kSpeed);
        show("assembly." + tag + ".overlay_yaw_gain_per_rad", overlay);
        vehicle::lateral::Parameters p;
        p.massKg = 1600;
        p.yawInertiaKgM2 = assembly.total().inertiaAtCgKgM2[8];
        p.frontAxleToCgM = static_cast<double>(a.n) / static_cast<double>(a.d);
        p.rearAxleToCgM = static_cast<double>(b.n) / static_cast<double>(b.d);
        p.frontCorneringStiffnessNPerRad = 60000;
        p.rearCorneringStiffnessNPerRad = 60000;
        const double libraryGain = vehicle::lateral::steadyStateYawGain(p, 20);
        compare("assembly." + tag + ".overlay_library_gain", overlay, libraryGain);
        line("assembly." + tag + ".overlay_stiffness_source", "lateral.hpp defaults Cf=Cr=60000 N/rad, speed=20 m/s; assumed overlay, not derived");
        line("assembly." + tag + ".steady_gain_uses_izz", "no");
    }
    try {
        (void)makeAssembly(0.5, true, false);
        line("assembly.missing_position", "accepted");
    } catch (const ComponentError& error) {
        line("assembly.missing_position", "CANNOT_BE_DETERMINED");
        line("assembly.missing_position.code", std::string(errorCodeName(error.code())));
        line("assembly.missing_position.path", error.fieldPath());
    } catch (const AssemblyError& error) {
        line("assembly.missing_position", "CANNOT_BE_DETERMINED");
        line("assembly.missing_position.code", "AssemblyError");
        line("assembly.missing_position.path", error.paths().empty() ? "" : error.paths().front());
    }
    try {
        (void)makeAssembly(0.5, false, true);
        line("assembly.missing_inertia", "accepted");
    } catch (const ComponentError& error) {
        line("assembly.missing_inertia", "CANNOT_BE_DETERMINED");
        line("assembly.missing_inertia.code", std::string(errorCodeName(error.code())));
        line("assembly.missing_inertia.path", error.fieldPath());
    } catch (const AssemblyError& error) {
        line("assembly.missing_inertia", "CANNOT_BE_DETERMINED");
        line("assembly.missing_inertia.code", "AssemblyError");
        line("assembly.missing_inertia.path", error.paths().empty() ? "" : error.paths().front());
    }
}

void payloadHasNoMount() {
    auto c = vehicle::assumedExtendedDemo(vehicle::Powertrain::Combustion);
    c.payloadKg = 200;
    vehicle::ExtendedExperiment experiment(c);
    const auto snap = experiment.snapshot();
    line("payload.kg", "200");
    line("payload.mount", "absent");
    line("payload.cg_shift", "CANNOT_BE_DETERMINED");
    line("payload.axle_redistribution_from_geometry", "CANNOT_BE_DETERMINED");
    line("payload.yaw_inertia_contribution", "CANNOT_BE_DETERMINED");
    line("payload.not_inferred_from_kg", "yes");
    line("payload.code_keeps_front_fraction", num(experiment.config().frontStaticLoadFraction));
    line("payload.code_total_mass_kg", num(c.base.massKg + c.payloadKg));
    compare("payload.code_front_vs_same_fraction_scaled_weight", (kMass + R(200)) * kG * kExtendedF, snap.axles[0].normalForceN);
    line("payload.code_note", "the unchanged fraction scales both axle loads with total mass. That is the solver's assumption, not a recovered mount.");
}

void unification() {
    const Rat gainStoredMass = yawGain(R(1500), kLateralA, kLateralB, kCorner, kCorner, kSpeed);
    const Rat gainRuntimeMass = yawGain(kMass, kLateralA, kLateralB, kCorner, kCorner, kSpeed);
    const Rat gainExtendedGeometry = yawGain(kMass, kExtendedL * R(1, 2), kExtendedL * R(1, 2), kCorner, kCorner, kSpeed);
    const Rat gainLateralGeometry = gainRuntimeMass;
    show("unify.candidate_keep_L_f.a", kExtendedL * R(1, 2));
    show("unify.candidate_keep_L_f.b", kExtendedL * R(1, 2));
    show("unify.candidate_keep_L_f.K", R(0));
    show("unify.candidate_keep_L_f.yaw_gain_20", gainExtendedGeometry);
    show("unify.candidate_keep_L_f.frontN", kWeight * kExtendedF);
    show("unify.candidate_keep_ab.L", kLateralL);
    show("unify.candidate_keep_ab.front_fraction", kLateralF);
    show("unify.candidate_keep_ab.frontN", kWeight * kLateralF);
    show("unify.candidate_keep_ab.rearN", kWeight * kLateralA / kLateralL);
    show("unify.candidate_keep_ab.yaw_gain_20", gainLateralGeometry);
    show("unify.delta_frontN", kWeight * (kExtendedF - kLateralF));
    show("unify.delta_yaw_gain_20", gainExtendedGeometry - gainLateralGeometry);
    show("unify.mass_overwrite.gain_at_stored_1500", gainStoredMass);
    show("unify.mass_overwrite.gain_at_runtime_1600", gainRuntimeMass);
    show("unify.mass_overwrite.delta_gain_20", gainRuntimeMass - gainStoredMass);
    const Rat h = R(1, 2);
    show("unify.transfer_per_mps2.extended", kMass * h / kExtendedL);
    show("unify.transfer_per_mps2.lateral_L", kMass * h / kLateralL);
    show("unify.transfer_per_mps2.delta_N", kMass * h * (R(1) / kLateralL - R(1) / kExtendedL));
    line("unify.selection", "not_selected");
    line("unify.legacy", "wheelbase, front fraction, a, and b are separate manifest fields; omitted fields replay today's header defaults. Do not change those defaults and do not rewrite old recordings.");
    vehicle::lateral::Parameters current;
    current.massKg = 1600;
    const double libraryNow = vehicle::lateral::steadyStateYawGain(current, 20);
    compare("unify.library_gain_current_lateral_m1600", gainRuntimeMass, libraryNow);
    vehicle::lateral::Parameters neutral = current;
    neutral.frontAxleToCgM = 1.425;
    neutral.rearAxleToCgM = 1.425;
    compare("unify.library_gain_a_eq_b_1_425", gainExtendedGeometry, vehicle::lateral::steadyStateYawGain(neutral, 20));
}
} // namespace

int main() {
    std::cout.setf(std::ios::fmtflags(0), std::ios::floatfield);
    std::cout.precision(17);
    line("audit", "PHYS-CORE-1218-P4");
    line("scientific_validation", "unvalidated");
    line("baseline", P4_BASELINE);
    line("identity", "not an RD72 study identity");
    line("gravity.literal", "9.80665 m/s^2");
    show("gravity", kG);
    show("weight_1600", kWeight);
    line("reference", "rational decimal arithmetic in this file; library calls are observations");
    readFactory("combustion", vehicle::Powertrain::Combustion);
    readFactory("electric", vehicle::Powertrain::Electric);
    line("factory.geometry_identical", "electric and combustion share wheelbase, front fraction, and lateral a,b; electric overwrites frontDriveTorqueFraction from 0.35 to 0");
    line("dynamic_fuel.defaults", "absent");
    line("dynamic_fuel.note", "assumedExtendedDemo does not build DynamicFuelConfig. That path has no demo defaults, requires lateral mass == base mass, and still does not require a+b == wheelbase.");
    stepDoesNotStoreMassOverwrite();
    inversion();
    componentCases();
    foreAft();
    payloadHasNoMount();
    unification();
    line("simultaneous_in_force", "yes_as_independent_fields_no_as_one_geometry");
    line("physical_geometry_identity", "FAIL");
    line("physical_conclusion", "REPRODUCED");
    line("probe_exit", "0");
    return 0;
}
