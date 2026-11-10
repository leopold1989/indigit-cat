#include "vehicle/wheel_contact.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>
#include <type_traits>

namespace {
namespace c = vehicle::component;
using namespace vehicle::wheel_contact;
void require(bool v, const std::string& msg) {
    if (!v)
        throw std::runtime_error(msg);
}
void near(double a, double b, const std::string& msg) {
    require(std::isfinite(a) && std::abs(a - b) / std::max(1., std::abs(b)) <= 1e-10, msg + ": " + std::to_string(a) + " vs " + std::to_string(b));
}
void near(Vector3 a, Vector3 b, const std::string& msg) {
    for (std::size_t j = 0; j < 3; ++j)
        near(a[j], b[j], msg);
}
Vector3 add(Vector3 a, Vector3 b) {
    for (std::size_t j = 0; j < 3; ++j)
        a[j] += b[j];
    return a;
}
Vector3 sub(Vector3 a, Vector3 b) {
    for (std::size_t j = 0; j < 3; ++j)
        a[j] -= b[j];
    return a;
}
Vector3 mul(Vector3 a, double s) {
    for (auto& x : a)
        x *= s;
    return a;
}
double dot(Vector3 a, Vector3 b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
Vector3 cross(Vector3 a, Vector3 b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
template <class F>
void rejects(F f, ErrorCode code, const std::string& path, std::optional<WheelId> id) {
    try {
        f();
    } catch (const WheelContactError& e) {
        require(e.code() == code && e.fieldPath() == path && e.wheelId() == id, "wrong diagnostic: " + std::string(e.what()));
        return;
    }
    throw std::runtime_error("expected " + path);
}
constexpr auto geometryAssumption = "DES031 A SI: a1.2 b1.6 tf1.6 tr1.5 h.55 ms1400 mu50x4 loaded.30 eff.32 offsets0 Is500/1800/2000 Iu1/2/1 spin2";
constexpr auto zAssumption = "DES032 Z complete100 coefficients explicitly named by zFields below; assumed mathematics only";
std::string zSourceBytes();
c::SourceRecord source(const std::string& id, const std::string& unit, const std::string& domain, const std::string& frame = "B", const std::string& point = "quantity_definition", std::size_t count = 1) {
    c::SourceRecord s;
    s.source = c::Source::Assumed;
    s.sourceReference = "inline:DES032-math";
    s.sourceHash = vehicle::common::sha256(zSourceBytes());
    s.applicableIdentity = id;
    s.sourceVersion = "math-1";
    s.originalUnits = unit;
    s.siUnits = unit;
    s.conversionReference = "explicit SI per fixed OCD convention";
    s.frame = frame;
    s.referencePoint = point;
    s.quantityDefinition = "explicit mathematical definition";
    s.extractionDate = "2026-10-23";
    s.licenseStatus = "original assumption";
    s.uncertainty = "缺失";
    s.domainReference = domain;
    s.valueRangeSI.assign(count, c::Range{-1e8, 1e8});
    return s;
}
template <class T>
c::Parameter<T> gp(c::VehicleDefinition& d, std::string path, T value, std::string unit, std::string point = "quantity_definition") {
    std::size_t count = 1;
    if constexpr (!std::is_same_v<T, double>)
        count = value.size();
    auto s = source(d.identity, unit, "A/1", "B", point, count);
    s.sourceHash = vehicle::common::sha256(geometryAssumption);
    d.domain->ranges[path] = s.valueRangeSI;
    return {value, s};
}
c::ComponentVehicle vehicle(double loaded = .3, double effective = .32) {
    c::VehicleDefinition d;
    d.identity = "DES032-independent-math";
    d.configurationId = "A";
    d.loadingId = "fixed-A";
    d.definitionSchema = std::string(c::definitionSchema);
    d.geometryContract = std::string(c::geometryContract);
    d.massContract = std::string(c::massContract);
    d.domain = c::ParameterDomain{"A", "1", d.identity, d.loadingId, c::SourcePolicy::Exploratory, "math only", "flat", std::array<double, 4>{0, 0, 0, 0}, "zero reference angles", "no runtime suspension", true, {}};
    d.geometry.aM = gp(d, "geometry.aM", 1.2, "m");
    d.geometry.bM = gp(d, "geometry.bM", 1.6, "m");
    d.geometry.frontTrackM = gp(d, "geometry.frontTrackM", 1.6, "m");
    d.geometry.rearTrackM = gp(d, "geometry.rearTrackM", 1.5, "m");
    d.geometry.totalCgHeightM = gp(d, "geometry.totalCgHeightM", .55, "m");
    d.mass.sprungKg = gp(d, "mass.sprungKg", 1400., "kg");
    d.mass.sprungInertiaAtCgKgM2 = gp(d, "mass.sprungInertiaAtCgKgM2", Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = d.wheels[i];
        auto n = std::to_string(i), p = "wheels[" + n + "].";
        w.unsprungKg = gp(d, p + "unsprungKg", 50., "kg");
        w.loadedRadiusM = gp(d, p + "loadedRadiusM", loaded, "m");
        w.effectiveRadiusM = gp(d, p + "effectiveRadiusM", effective, "m");
        w.unsprungCgFromCenterM = gp(d, p + "unsprungCgFromCenterM", Vector3{0, 0, 0}, "m", "W_" + n);
        w.lockedInertiaAtUnsprungCgKgM2 = gp(d, p + "lockedInertiaAtUnsprungCgKgM2", Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", "U0_" + n);
        w.spinInertiaKgM2 = gp(d, p + "spinInertiaKgM2", 2., "kg*m^2", "W_" + n + "_axis_positive_Y");
    }
    return c::ComponentVehicle(d);
}
const std::pair<const char*, double> zFields[]{
    {"PCX1", 1}, {"PDX1", 1}, {"PDX2", 0}, {"PDX3", 0}, {"PEX1", 0}, {"PEX2", 0}, {"PEX3", 0}, {"PEX4", 0}, {"PKX1", 1}, {"PKX2", 0}, {"PKX3", 0}, {"PHX1", 0}, {"PHX2", 0}, {"PVX1", 0}, {"PVX2", 0}, {"RBX1", 1}, {"RBX2", 0}, {"RBX3", 0}, {"RCX1", 1}, {"REX1", 0}, {"REX2", 0}, {"RHX1", 0}, {"PTX1", 0}, {"PTX2", 0}, {"PTX3", 0}, {"PCY1", 1}, {"PDY1", 1}, {"PDY2", 0}, {"PDY3", 0}, {"PEY1", 0}, {"PEY2", 0}, {"PEY3", 0}, {"PEY4", 0}, {"PKY1", -1}, {"PKY2", 1}, {"PKY3", 0}, {"PHY1", 0}, {"PHY2", 0}, {"PHY3", 0}, {"PVY1", 0}, {"PVY2", 0}, {"PVY3", 0}, {"PVY4", 0}, {"RBY1", 1}, {"RBY2", 0}, {"RBY3", 0}, {"RCY1", 1}, {"REY1", 0}, {"REY2", 0}, {"RHY1", 0}, {"RHY2", 0}, {"RVY1", 0}, {"RVY2", 0}, {"RVY3", 0}, {"RVY4", 0}, {"RVY5", 0}, {"RVY6", 0}, {"PTY1", 0}, {"PTY2", 0}, {"PEY5", 0}, {"PKY4", 2}, {"PKY5", 0}, {"PKY6", 0}, {"PKY7", 0}, {"PPY1", 0}, {"PPY2", 0}, {"PPY3", 0}, {"PPY4", 0}, {"PPY5", 0}, {"RBY4", 0}, {"LFZO", 1}, {"LCX", 1}, {"LMUX", 1}, {"LEX", 1}, {"LKX", 1}, {"LHX", 1}, {"LVX", 1}, {"LGAX", 1}, {"LCY", 1}, {"LMUY", 1}, {"LEY", 1}, {"LKY", 1}, {"LKYG", 1}, {"LHY", 1}, {"LVY", 1}, {"LGAY", 1}, {"LTR", 1}, {"LRES", 1}, {"LGAZ", 1}, {"LXAL", 1}, {"LYKA", 1}, {"LVYKA", 1}, {"LS", 1}, {"LSGKP", 1}, {"LSGAL", 1}, {"LGYR", 1}, {"LMX", 1}, {"LVMX", 1}, {"LMY", 1}, {"FNOMIN", 1000}};
std::string zSourceBytes() {
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << zAssumption << '\n'
        << std::setprecision(17);
    for (const auto& [name, value] : zFields)
        out << name << '=' << value << '\n';
    return out.str();
}
ContactDefinition definition(double loaded = .3, double effective = .32) {
    ContactDefinition d;
    d.schema = std::string(configSchema);
    d.configurationId = "contact-Z";
    d.component = vehicle(loaded, effective);
    d.lowSpeedContract = std::string(lowSpeedContract);
    d.kinematicsContract = std::string(kinematicsContract);
    d.radiusWrenchContract = std::string(radiusWrenchContract);
    d.vEpsilonMps = {.5, source(d.component->definition().identity, "m/s", "contact-contract/1", "C", "contact_reference_line")};
    d.kinematicsSource = source(d.component->definition().identity, "1", "contact-contract/1");
    d.radiusClosureSource = source(d.component->definition().identity, "1", "contact-contract/1");
    for (std::size_t i = 0; i < 4; ++i) {
        TireDefinition t;
        t.wheelId = static_cast<WheelId>(i);
        t.identity = "DES032-Z";
        t.model = vehicle::tire::TireModel{};
        t.model->provenance = "assumed";
        t.model->sourceFrame = std::string(canonicalSide);
        t.model->sourceSchema = std::string(coefficientConvention);
        t.canonicalSide = std::string(canonicalSide);
        t.coefficientConvention = std::string(coefficientConvention);
        t.installationWheelIds = {WheelId::FL, WheelId::FR, WheelId::RL, WheelId::RR};
        for (const auto& [n, v] : zFields)
            bindCoefficient(t, n, v);
        t.source = source(t.identity, std::string(coefficientConvention), "Z-domain/1", "C", "P", 100);
        t.domain = ContactDomain{"Z-domain", "1", t.identity, "inline DES032 domain", "assumed math", c::Range{100, 10000}, c::Range{0, 60}, c::Range{-10, 10}, c::Range{-200, 200}, c::Range{-2, 2}, c::Range{-.6, .6}, c::Range{-.3, .3}, c::Range{280, 350}, c::Range{180000, 300000}, c::Range{.1, .6}, c::Range{.1, .6}};
        d.wheels[i] = t;
    }
    return d;
}
vehicle::prototype::PrototypeAssembly generalAssembly(double shift = .25) {
    namespace p = vehicle::prototype;
    const auto v = vehicle();
    const auto& g = v.geometry();
    const auto& m = v.massProperties();
    const auto parameter = [&]<class T>(T value, std::string unit, std::string identity, std::string frame, std::string point) {
        const std::size_t count = [&] { if constexpr (std::is_same_v<T, double>) return std::size_t(1); else return value.size(); }();
        return c::Parameter<T>{value, source(identity, unit, "general/1", frame, point, count)};
    };
    p::ComponentCatalog catalog;
    p::AssemblyDefinition a{v.definition().identity, "translated-asymmetric-radius", "fixed", {}, {}, {}};
    a.mounts.push_back({"carrier", "", parameter(p::identityRotation, "1", a.identity, "B", "O"), parameter(Vector3{}, "m", a.identity, "B", "O")});
    for (std::size_t i = 0; i < 5; ++i) {
        const auto id = "mass" + std::to_string(i);
        p::ComponentModel model;
        model.key = {id, "1"};
        model.kind = p::ComponentKind::Body;
        model.domain = {"general", "1", "mathematical fixture", "assumed"};
        model.parameters[p::ParameterId::MassKg] = {"kg", parameter(i == 0 ? m.sprungKg : m.unsprungKg[i - 1], "kg", id, "F", "quantity_definition")};
        catalog.importModels({model});
        catalog.importInstances({{id, model.key}});
        auto cg = i == 0 ? g.sprungCgM.value : g.unsprungCgM[i - 1];
        cg = add(cg, {shift, .15, 0});
        a.elements.push_back({id, id, "carrier", static_cast<p::MassGroup>(i), p::MassShape::Rigid,
                              parameter(cg, "m", id, "F", "O_F"), parameter(i == 0 ? m.sprungInertiaAtCgKgM2 : m.lockedInertiaAtUnsprungCgKgM2[i - 1], "kg*m^2", id, "F", "CG_F"), std::nullopt});
    }
    for (std::size_t i = 0; i < 4; ++i)
        a.wheels[i] = {"carrier", parameter(add(g.wheelCenterM[i], {shift, .15, 0}), "m", a.identity, "carrier", "O_carrier"),
                       parameter(add(g.contactPointM[i], {shift, .15, 0}), "m", a.identity, "carrier", "O_carrier"),
                       parameter(.3, "m", a.identity, "carrier", "O_carrier"), parameter(.31 + .01 * i, "m", a.identity, "carrier", "O_carrier"),
                       parameter(2., "kg*m^2", a.identity, "carrier", "O_carrier"), std::nullopt};
    return p::PrototypeAssembly(catalog, a);
}
void generalProvider() {
    auto d = definition();
    d.component.reset();
    d.assembly = generalAssembly();
    const FourWheelContact contact(d);
    ContactStage s;
    s.configurationSha256 = contact.configurationSha256();
    s.stageId = "general-radius";
    s.timeS = 0;
    s.referenceMotion = ReferenceMotion{"O", Vector3{}, Vector3{3.6, 0, 0}, Vector3{}, Vector3{}};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = d.assembly->wheels()[i];
        s.wheels[i] = WheelContactInput{static_cast<WheelId>(i), w.centerM, Vector3{}, w.contactM, Vector3{0, 0, 1}, Vector3{1, 0, 0}, Vector3{0, 1, 0}, Vector3{}, 12.5, Vector3{}, 1000., 300., 240000.};
    }
    const auto result = contact.evaluate(s);
    for (std::size_t i = 0; i < 4; ++i) {
        const double radius = .31 + .01 * i, slip = (12.5 * radius - 3.6) / 3.6;
        near(result.wheels[i].effectiveRadiusM, radius, "general per-wheel radius");
        near(result.wheels[i].forceC.FxN, 1000 * slip / std::sqrt(1 + slip * slip), "general MF analytic Z force");
    }
    const auto hash = contact.configurationSha256();
    d.assembly = generalAssembly(.4);
    require(FourWheelContact(d).configurationSha256() != hash, "assembly geometry absent from contact identity");
    require(contact.configurationSha256() == hash && contact.evaluate(s).wheels[0].wheelCenterB == s.wheels[0].wheelCenterB, "contact did not own frozen assembly");
    auto invalid = d;
    invalid.vEpsilonMps.source->applicableIdentity = "other-assembly";
    rejects([&] { (void)FourWheelContact(invalid); }, ErrorCode::SourceIdentityMismatch, "vEpsilonMps.source.applicableIdentity", std::nullopt);
    invalid = d;
    invalid.wheels[2]->domain->effectiveRadiusM = c::Range{.1, .325};
    rejects([&] { (void)FourWheelContact(invalid); }, ErrorCode::OutOfDomain, "wheels[2].effectiveRadiusM", WheelId::RL);
    invalid = d;
    invalid.wheels[0]->domain->currentLoadedRadiusM = c::Range{.31, .6};
    rejects([&] { (void)FourWheelContact(invalid); }, ErrorCode::OutOfDomain, "wheels[0].currentLoadedRadiusM", WheelId::FL);
    d.component = vehicle();
    rejects([&] { (void)FourWheelContact(d); }, ErrorCode::InvalidReference, "geometryProvider", std::nullopt);
    d.component.reset();
    d.assembly.reset();
    rejects([&] { (void)FourWheelContact(d); }, ErrorCode::InvalidReference, "component", std::nullopt);
}
ContactStage stage(const FourWheelContact& contact, double vx = 3.6, double vy = 0, double spin = 12.5) {
    ContactStage s;
    s.configurationSha256 = contact.configurationSha256();
    s.stageId = "trial-1";
    s.timeS = 0;
    s.referenceMotion = ReferenceMotion{"O", Vector3{0, 0, 0}, Vector3{vx, vy, 0}, Vector3{0, 0, 0}, Vector3{0, 0, 0}};
    const auto& g = contact.definition().component->geometry();
    for (std::size_t i = 0; i < 4; ++i)
        s.wheels[i] = WheelContactInput{static_cast<WheelId>(i), g.wheelCenterM[i], Vector3{0, 0, 0}, g.contactPointM[i], Vector3{0, 0, 1}, Vector3{1, 0, 0}, Vector3{0, 1, 0}, Vector3{0, 0, 0}, spin, Vector3{0, 0, 0}, 1000., 300., 240000.};
    return s;
}
void zOracle(const WheelEvaluation& w, double k, double alpha) {
    double div = std::sqrt((1 + k * k) * (1 + alpha * alpha));
    near(w.kappa, k, "kappa");
    near(w.alphaPublicRad, alpha, "alpha");
    near(w.forceC.FxN, 1000 * k / div, "Z exact Fx");
    near(w.forceC.FyN, 1000 * alpha / div, "Z exact Fy");
    near(w.tauSpinNm, -w.effectiveRadiusM * w.forceC.FxN, "spin projection");
    near(w.wheelPowerW + w.dissipationW, w.roadPowerW, "power balance");
    require(!w.mfAligningMomentSupported && w.normalLoadRole == "input_only" && w.temperaturePressureModel == "domain-only-1", "capability labels");
}
void radiusOracles(bool print = false) {
    for (double loaded : {.3, .32, .35}) {
        const FourWheelContact contact(definition(loaded));
        for (double spin : {12.5, 10.}) {
            const auto result = contact.evaluate(stage(contact, 3.6, 0, spin));
            for (const auto& w : result.wheels) {
                double sign = spin == 12.5 ? 1. : -1., fx = sign * 1000 / std::sqrt(82.);
                zOracle(w, sign / 9., 0);
                near(w.forceC.FxN, fx, "drive/brake rational Fx");
                near(w.tauSpinNm, -.32 * fx, "Reff torque");
                near(w.radiusCoupleBNm[1], (loaded - .32) * fx, "radius couple");
                near(w.wheelPowerW, -44.172610429938615, "drive/brake Pwheel");
                near(w.dissipationW, 44.172610429938615, "D");
                if (loaded == .3 && spin == 12.5)
                    near(w.radiusCouplePowerW, -27.60788151871163, "omitted couple counterexample");
                if (print)
                    std::cout << "wheel=" << static_cast<int>(w.wheelId) << " W=" << w.wheelCenterB[0] << "," << w.wheelCenterB[1] << "," << w.wheelCenterB[2] << " P=" << w.contactPointB[0] << "," << w.contactPointB[1] << "," << w.contactPointB[2] << " vx=" << w.vxMps << " kappa=" << w.kappa << " alpha=" << w.alphaPublicRad << " Fx=" << w.forceC.FxN << " Fy=" << w.forceC.FyN << " M_P.y=" << w.radiusCoupleBNm[1] << " tau=" << w.tauSpinNm << " Pwheel=" << w.wheelPowerW << " D=" << w.dissipationW << " hash=" << result.configurationSha256 << '\n';
            }
        }
    }
}
void fourWheelFrame(bool print = false) {
    radiusOracles(print);
    FourWheelContact contact(definition());
    auto s = stage(contact);
    s.referenceMotion = ReferenceMotion{"O", Vector3{0, 0, 0}, Vector3{4, 1, .2}, Vector3{0, 0, 0}, Vector3{.1, .2, .3}};
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = s.wheels[i];
        double angle = .1 * i;
        w.rollingHeadingB = Vector3{std::cos(angle), std::sin(angle), 0};
        w.axleB = Vector3{-std::sin(angle), std::cos(angle), 0};
        w.carrierAngularVelocityB = Vector3{.1 + .01 * i, .2 - .02 * i, .3};
        w.wheelCenterRateInB = Vector3{.01 * i, 0, .05};
        w.spinRelativeRadS = 12. + i;
    }
    s.wheels[0].rollingHeadingB = Vector3{.8, .6, 0};
    s.wheels[0].axleB = Vector3{-.6, .8, 0};
    const auto result = contact.evaluate(s);
    const auto& f = result.wheels[0];
    near(f.wheelCenterVelocityB, {3.82, 1.33, .09}, "vW");
    near(f.transportVelocityB, {3.784, 1.378, .09}, "transport");
    near(f.qRadS, .1, "q");
    near(f.omegaRadS, 12.1, "absolute omega");
    near(f.vxMps, 3.854, "vx");
    near(f.vyMps, -1.168, "vy");
    zOracle(f, .0046704722366372065, .29426337068793945);
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& in = s.wheels[i];
        const auto& out = result.wheels[i];
        const auto& m = *s.referenceMotion;
        auto center = add(add(*m.linearVelocityB, cross(*m.bodyAngularVelocityB, sub(*in.wheelCenterB, *m.pointB))), sub(*in.wheelCenterRateInB, *m.pointRateInB));
        double q = dot(*in.axleB, *in.carrierAngularVelocityB);
        auto r = sub(*in.contactPointB, *in.wheelCenterB), ex = *in.rollingHeadingB, ey = cross(*in.normalB, ex);
        auto transport = add(sub(center, *in.roadVelocityAtContactB), cross(sub(*in.carrierAngularVelocityB, mul(*in.axleB, q)), r));
        double vx = dot(ex, transport), vy = dot(ey, transport), k = (.32 * (*in.spinRelativeRadS + q) - vx) / vx, alpha = std::atan2(-vy, vx), div = std::sqrt((1 + k * k) * (1 + alpha * alpha));
        zOracle(out, k, alpha);
        auto force = add(mul(ex, 1000 * k / div), mul(ey, 1000 * alpha / div)), couple = mul(*in.axleB, (.3 - .32) * 1000 * k / div), mw = add(cross(r, force), couple);
        near(out.wheelCenterVelocityB, center, "independent center");
        near(out.tangentialForceB, force, "single rotation");
        near(out.radiusCoupleBNm, couple, "couple B");
        near(out.momentAtWheelCenterBNm, mw, "MW");
        near(out.momentAtReferenceBNm, add(cross(sub(*in.contactPointB, *m.pointB), force), couple), "MA");
        near(out.wheelPowerW, dot(force, center) + dot(mw, *in.carrierAngularVelocityB) - .32 * (1000 * k / div) * *in.spinRelativeRadS, "full virtual power");
        auto rotor = add(*in.carrierAngularVelocityB, mul(*in.axleB, *in.spinRelativeRadS));
        near(out.relativePowerW, dot(force, sub(add(center, cross(rotor, r)), *in.roadVelocityAtContactB)) + dot(couple, rotor), "material point plus couple");
    }
    const auto original = s;
    for (const auto& p : std::array<Vector3, 3>{{{.2, -.1, .4}, contact.definition().component->geometry().totalCgM, contact.definition().component->geometry().sprungCgM.value}}) {
        s = original;
        auto& m = *s.referenceMotion;
        m.pointId = "A-prime";
        m.pointB = p;
        m.pointRateInB = Vector3{.03, 0, -.02};
        m.linearVelocityB = add(add(*original.referenceMotion->linearVelocityB, cross(*m.bodyAngularVelocityB, p)), *m.pointRateInB);
        auto moved = contact.evaluate(s);
        for (std::size_t i = 0; i < 4; ++i) {
            near(moved.wheels[i].wheelCenterVelocityB, result.wheels[i].wheelCenterVelocityB, "moving A vW");
            near(moved.wheels[i].forceC.FxN, result.wheels[i].forceC.FxN, "A Fx");
            near(moved.wheels[i].wheelPowerW, result.wheels[i].wheelPowerW, "A power");
            near(moved.wheels[i].momentAtReferenceBNm, sub(result.wheels[i].momentAtReferenceBNm, cross(p, result.wheels[i].tangentialForceB)), "A moment shift");
        }
    }
    if (print)
        std::cout << "moving_A_invariant=true\n";
}
void goldenGamma() {
    auto d = definition();
    const std::array<double, 100> original{
        1.6, 1.5, -.04, .1, .7, -.17, .023, -.14, 30.7, .27, .13, 0, 0, 0, 0, 17.4, 12.9, 0, 1.1, 0, 0, .001, .75, .007, -.013,
        1.5, 1.2, -.09, .1, .1, -1.2, .05, -8.1, -75.5, 4.65, -.6, .003, -.0006, .004, .04, -.02, -.97, -.41,
        20.6, -23.5, .001, 1, 0, 0, -.02, 0, .16, .03, 27.5, -29.7, .03, 0, 3.8, 4.7, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        1, 1, .97, 1, 1, 1, 1, 1, 1, .97, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3000};
    const std::pair<const char*, double> edits[]{{"PDY3", .8}, {"PEY5", .3}, {"PKY5", .2}, {"PKY6", .7}, {"PKY7", -.1}, {"RBX3", 1.2}, {"RBY4", 2}, {"RVY6", 7.5}};
    std::ostringstream raw;
    raw.imbue(std::locale::classic());
    raw << "DES008 independent golden fixture\n"
        << std::setprecision(17);
    for (std::size_t j = 0; j < 100; ++j)
        raw << zFields[j].first << '=' << original[j] << '\n';
    for (auto [n, v] : edits)
        raw << n << '=' << v << '\n';
    for (auto& wheel : d.wheels) {
        for (std::size_t j = 0; j < 100; ++j)
            bindCoefficient(*wheel, zFields[j].first, original[j]);
        for (auto [n, v] : edits)
            bindCoefficient(*wheel, n, v);
        wheel->source->sourceHash = vehicle::common::sha256(raw.str());
        wheel->source->sourceReference = "inline:DES008 independent golden constants";
    }
    const FourWheelContact contact(d);
    auto s = stage(contact, 10, -10 * std::tan(.09), 34.6875);
    for (auto& w : s.wheels) {
        w.normalLoadN = 3900;
        w.axleB = Vector3{0, std::cos(.18), std::sin(.18)};
    }
    const auto result = contact.evaluate(s);
    for (const auto& w : result.wheels) {
        near(w.gammaRad, .18, "golden gamma");
        near(w.kappa, .11, "golden kappa");
        near(w.alphaPublicRad, .09, "golden alpha once");
        near(w.forceC.FxN, 3819.4565532604079, "independent golden Fx");
        near(w.forceC.FyN, 3117.0694660627873, "independent golden Fy including SVyk");
        near(w.tauSpinNm, -1222.2260970433306, "golden torque");
        double m = (.3 * std::cos(.18) - .32) * 3819.4565532604079;
        near(w.radiusCoupleBNm, {0, m * std::cos(.18), m * std::sin(.18)}, "golden full couple");
        near(w.dissipationW, 3819.4565532604079 * 1.1 + 3117.0694660627873 * 10 * std::tan(.09), "golden D");
        near(w.wheelPowerW + w.dissipationW, 0, "golden power");
    }
}
void combinedSlip() {
    goldenGamma();
    FourWheelContact contact(definition());
    for (double k : {-.3, 0., .25})
        for (double alpha : {-.2, 0., .1}) {
            auto out = contact.evaluate(stage(contact, 10, -10 * std::tan(alpha), 10 * (1 + k) / .32));
            for (const auto& w : out.wheels)
                zOracle(w, k, alpha);
        }
    auto d = definition();
    const auto bytes = contact.canonicalBytes(), hash = contact.configurationSha256();
    d.wheels[0]->source->sourceReference = "edited";
    d.wheels[0]->domain->evidenceReference = "edited";
    bindCoefficient(*d.wheels[0], "PDX3", .2);
    const FourWheelContact changed(d);
    require(changed.configurationSha256() != hash && contact.configurationSha256() == hash && contact.canonicalBytes() == bytes, "owning freeze");
    require(FourWheelContact(definition()).canonicalBytes() == bytes, "stable bytes");
    require(vehicle::common::sha256(bytes) == hash, "common SHA");
    for (int edit = 0; edit < 6; ++edit) {
        auto draft = definition();
        if (edit == 0)
            bindCoefficient(*draft.wheels[0], "PDX3", .25);
        if (edit == 1)
            draft.wheels[0]->source->sourceHash = vehicle::common::sha256("revised explicit original");
        if (edit == 2)
            draft.wheels[0]->domain->evidenceReference = "new domain evidence";
        if (edit == 3)
            draft.component = vehicle(.35, .32);
        if (edit == 4)
            draft.wheels[0]->model->fileHashFnv1a64 = 18446744073709551615ULL;
        if (edit == 5)
            draft.radiusClosureSource->sourceHash = vehicle::common::sha256("revised radius assumption");
        const FourWheelContact c(draft);
        require(c.configurationSha256() != hash, "each config input changes hash");
    }
    for (auto kind : {c::Source::OfficialSpec, c::Source::Measured, c::Source::Calibrated, c::Source::Estimated, c::Source::Assumed}) {
        auto draft = definition();
        draft.wheels[0]->source->source = kind;
        draft.wheels[0]->model->provenance = c::sourceName(kind);
        if (kind == c::Source::Calibrated)
            draft.wheels[0]->source->calibration = c::CalibrationRecord{"explicit mathematical fit", "fit", vehicle::common::sha256("fit"), {"fit-run"}, "holdout", vehicle::common::sha256("holdout"), {"holdout-run"}};
        const FourWheelContact frozen(draft);
        require(frozen.definition().wheels[0]->source->source == kind, "five provenance preserved");
    }
    auto draft = definition();
    const FourWheelContact frozen(draft);
    const auto original = frozen.canonicalBytes();
    draft.wheels[0]->source->valueRangeSI[0].lo = -999;
    draft.wheels[0]->source->sourceReference = "mutated";
    draft.wheels[0]->installationWheelIds.clear();
    draft.wheels[0]->domain->vxMps->hi = 99;
    auto copied = frozen.definition();
    copied.wheels[0]->source->sourceHash = "mutated copy";
    require(frozen.canonicalBytes() == original, "deep owning source/domain/installation copy");
}
void standstill() {
    radiusOracles();
    FourWheelContact contact(definition());
    for (double vx : {0., -0., 1e-3, 5e-4, 2.5e-4}) {
        auto out = contact.evaluate(stage(contact, vx, 0, 0));
        for (const auto& w : out.wheels)
            zOracle(w, -vx / .5, 0);
    }
    for (double spin : {0., 1.}) {
        auto out = contact.evaluate(stage(contact, 0, 0, spin));
        for (const auto& w : out.wheels)
            zOracle(w, .32 * spin / .5, 0);
    }
    zOracle(contact.evaluate(stage(contact, 1, 0, 0)).wheels[0], -1, 0);
    auto d = definition();
    for (auto& w : d.wheels)
        bindCoefficient(*w, "PVX1", .1);
    FourWheelContact offset(d);
    near(offset.evaluate(stage(offset, 0, 0, 0)).wheels[0].forceC.FxN, 100, "offset standstill not forced zero");
    auto bytes = contact.canonicalBytes();
    for (int i = 0; i < 8; ++i)
        (void)contact.evaluate(stage(contact));
    require(contact.canonicalBytes() == bytes, "pure repeated queries");
    zOracle(contact.evaluate(stage(contact, 3.6, 0, 11.25)).wheels[0], 0, 0);
    near(100 * (3.6 - .3 * 11.25) + (.3 - .32) * 100 * 11.25, 0, "independent rolling material/couple virtual work");
    auto road = stage(contact, 4.6, 0, 12.5);
    for (auto& w : road.wheels)
        w.roadVelocityAtContactB = Vector3{1, 0, 0};
    for (const auto& w : contact.evaluate(road).wheels) {
        zOracle(w, 1. / 9, 0);
        near(w.roadPowerW, 1000 / std::sqrt(82.), "moving road power");
    }
    d = definition();
    for (auto& w : d.wheels)
        bindCoefficient(*w, "PVX1", -1e-14);
    const FourWheelContact smallNegative(d);
    const auto tiny = smallNegative.evaluate(stage(smallNegative, .5, 0, (.5 + 1e-16) / .32));
    require(tiny.wheels[0].dissipationW < 0 && tiny.wheels[0].dissipationW >= -1e-10, "raw tolerated negative D retained");
}
void speedTransition() {
    FourWheelContact contact(definition());
    double previous = 1e9, k = .1, a = std::atan(.04), limit = 1000 * k / std::sqrt((1 + k * k) * (1 + a * a));
    for (double h : {1e-3, 5e-4, 2.5e-4}) {
        double error = 0;
        for (double vx : {.5 - h, .5 + h}) {
            auto w = contact.evaluate(stage(contact, vx, -.02, .55 / .32)).wheels[0];
            double den = std::max(vx, .5);
            zOracle(w, (.55 - vx) / den, std::atan2(.02, den));
            error = std::max(error, std::abs(w.forceC.FxN - limit));
        }
        require(error < previous, "C0 same limit");
        previous = error;
    }
    for (double vx : {std::nextafter(.5, 0.), .5, std::nextafter(.5, 1.)}) {
        auto w = contact.evaluate(stage(contact, vx, -.02, .55 / .32)).wheels[0];
        near(w.denominatorMps, std::max(vx, .5), "den");
        zOracle(w, (.55 - vx) / std::max(vx, .5), std::atan2(.02, std::max(vx, .5)));
    }
}
void reverseRejected(bool print = false) {
    FourWheelContact contact(definition());
    auto s = stage(contact);
    s.wheels[3].rollingHeadingB = Vector3{-1, 0, 0};
    s.wheels[3].axleB = Vector3{0, -1, 0};
    auto copy = s;
    auto good = contact.evaluate(stage(contact));
    rejects([&] { (void)contact.evaluate(s); }, ErrorCode::ReverseContactVelocity, "wheels[3].vxMps", WheelId::RR);
    require(s == copy, "stage unchanged");
    s = stage(contact, -std::nextafter(0., 1.), 0, 0);
    rejects([&] { (void)contact.evaluate(s); }, ErrorCode::ReverseContactVelocity, "wheels[0].vxMps", WheelId::FL);
    auto retry = contact.evaluate(stage(contact));
    near(retry.wheels[0].forceC.FxN, good.wheels[0].forceC.FxN, "reject retry stable");
    if (print)
        std::cout << "reverse_rejected=true recovery_Fx=" << retry.wheels[0].forceC.FxN << " no_partial_return=true\n";
}
void nonpositiveLoad() {
    FourWheelContact contact(definition());
    auto bytes = contact.canonicalBytes();
    for (std::size_t i = 0; i < 4; ++i)
        for (double n : {0., -1., std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
            auto s = stage(contact);
            s.wheels[i].normalLoadN = n;
            rejects([&] { (void)contact.evaluate(s); }, std::isfinite(n) ? ErrorCode::NonPositiveLoad : ErrorCode::NonFiniteInput, "wheels[" + std::to_string(i) + "].normalLoadN", static_cast<WheelId>(i));
            require(contact.canonicalBytes() == bytes, "failure freeze");
        }
}
void missingStageFields() {
    FourWheelContact contact(definition());
    const std::pair<std::optional<Vector3> ReferenceMotion::*, const char*> motionFields[]{
        {&ReferenceMotion::pointB, "pointB"}, {&ReferenceMotion::linearVelocityB, "linearVelocityB"}, {&ReferenceMotion::pointRateInB, "pointRateInB"}, {&ReferenceMotion::bodyAngularVelocityB, "bodyAngularVelocityB"}};
    for (auto [member, name] : motionFields) {
        auto s = stage(contact);
        ((*s.referenceMotion).*member).reset();
        rejects([&] { (void)contact.evaluate(s); }, ErrorCode::MissingKinematics, "referenceMotion." + std::string(name), std::nullopt);
        s = stage(contact);
        ((*s.referenceMotion).*member)->at(1) = std::numeric_limits<double>::quiet_NaN();
        rejects([&] { (void)contact.evaluate(s); }, ErrorCode::NonFiniteInput, "referenceMotion." + std::string(name), std::nullopt);
    }
    const std::pair<std::optional<Vector3> WheelContactInput::*, const char*> vectors[]{
        {&WheelContactInput::wheelCenterB, "wheelCenterB"}, {&WheelContactInput::wheelCenterRateInB, "wheelCenterRateInB"}, {&WheelContactInput::contactPointB, "contactPointB"}, {&WheelContactInput::normalB, "normalB"}, {&WheelContactInput::rollingHeadingB, "rollingHeadingB"}, {&WheelContactInput::axleB, "axleB"}, {&WheelContactInput::carrierAngularVelocityB, "carrierAngularVelocityB"}, {&WheelContactInput::roadVelocityAtContactB, "roadVelocityAtContactB"}};
    const std::pair<std::optional<double> WheelContactInput::*, const char*> scalars[]{
        {&WheelContactInput::spinRelativeRadS, "spinRelativeRadS"}, {&WheelContactInput::normalLoadN, "normalLoadN"}, {&WheelContactInput::tireTemperatureK, "tireTemperatureK"}, {&WheelContactInput::tirePressurePa, "tirePressurePa"}};
    for (std::size_t i = 0; i < 4; ++i) {
        auto id = static_cast<WheelId>(i);
        auto prefix = "wheels[" + std::to_string(i) + "].";
        for (auto [member, name] : vectors) {
            auto s = stage(contact);
            (s.wheels[i].*member).reset();
            rejects([&] { (void)contact.evaluate(s); }, ErrorCode::MissingKinematics, prefix + name, id);
            for (double bad : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
                s = stage(contact);
                (s.wheels[i].*member)->at(2) = bad;
                rejects([&] { (void)contact.evaluate(s); }, ErrorCode::NonFiniteInput, prefix + name, id);
            }
        }
        for (auto [member, name] : scalars) {
            auto s = stage(contact);
            (s.wheels[i].*member).reset();
            rejects([&] { (void)contact.evaluate(s); }, ErrorCode::MissingKinematics, prefix + name, id);
            s = stage(contact);
            s.wheels[i].*member = std::numeric_limits<double>::quiet_NaN();
            rejects([&] { (void)contact.evaluate(s); }, ErrorCode::NonFiniteInput, prefix + name, id);
        }
    }
}
void outOfDomain() {
    missingStageFields();
    using DomainMember = std::optional<c::Range> ContactDomain::*;
    struct Boundary {
        DomainMember member;
        const char* field;
        double value;
    };
    const Boundary boundaries[]{
        {&ContactDomain::normalLoadN, "normalLoadN", 1000}, {&ContactDomain::vxMps, "vxMps", 3.6}, {&ContactDomain::vyMps, "vyMps", 0}, {&ContactDomain::omegaRadS, "omegaRadS", 12.5}, {&ContactDomain::kappa, "kappa", (4. - 3.6) / 3.6}, {&ContactDomain::alphaPublicRad, "alphaPublicRad", 0}, {&ContactDomain::gammaRad, "gammaRad", 0}, {&ContactDomain::temperatureK, "tireTemperatureK", 300}, {&ContactDomain::pressurePa, "tirePressurePa", 240000}, {&ContactDomain::currentLoadedRadiusM, "currentLoadedRadiusM", .3}, {&ContactDomain::effectiveRadiusM, "effectiveRadiusM", .32}};
    for (const auto& b : boundaries)
        for (bool lower : {false, true}) {
            auto d = definition();
            auto& range = (*d.wheels[0]->domain).*b.member;
            if (lower)
                range->lo = b.value;
            else
                range->hi = b.value;
            const FourWheelContact endpoint(d);
            (void)endpoint.evaluate(stage(endpoint));
            if (lower)
                range->lo = std::nextafter(b.value, std::numeric_limits<double>::infinity());
            else
                range->hi = std::nextafter(b.value, -std::numeric_limits<double>::infinity());
            rejects([&] {const FourWheelContact outside(d);(void)outside.evaluate(stage(outside)); }, ErrorCode::OutOfDomain, "wheels[0]." + std::string(b.field), WheelId::FL);
            d = definition();
            ((*d.wheels[0]->domain).*b.member).reset();
            const auto field = b.member == &ContactDomain::temperatureK ? "temperatureK" : b.member == &ContactDomain::pressurePa ? "pressurePa"
                                                                                                                                  : b.field;
            rejects([&] { FourWheelContact bad(d); }, ErrorCode::MissingDomain, "wheels[0].domain." + std::string(field), WheelId::FL);
        }
    FourWheelContact contact(definition());
    auto s = stage(contact);
    s.wheels[1].tireTemperatureK = std::nextafter(350., 400.);
    rejects([&] { (void)contact.evaluate(s); }, ErrorCode::OutOfDomain, "wheels[1].tireTemperatureK", WheelId::FR);
    s = stage(contact);
    s.wheels[0].wheelCenterB.reset();
    rejects([&] { (void)contact.evaluate(s); }, ErrorCode::MissingKinematics, "wheels[0].wheelCenterB", WheelId::FL);
    s = stage(contact);
    s.wheels[0].normalB = Vector3{0, 0, 2};
    rejects([&] { (void)contact.evaluate(s); }, ErrorCode::InvalidContactFrame, "wheels[0].normalB", WheelId::FL);
    s = stage(contact);
    (*s.wheels[0].contactPointB)[0] += .01;
    rejects([&] { (void)contact.evaluate(s); }, ErrorCode::InvalidContactGeometry, "wheels[0].contactPointB", WheelId::FL);
    s = stage(contact);
    s.configurationSha256 = std::string(64, 'a');
    rejects([&] { (void)contact.evaluate(s); }, ErrorCode::InvalidReference, "configurationSha256", std::nullopt);
    auto d = definition();
    d.vEpsilonMps.value = .6;
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidClosure, "vEpsilonMps", std::nullopt);
    d = definition();
    d.radiusClosureSource.reset();
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::MissingClosure, "radiusClosureSource", std::nullopt);
    d = definition();
    d.schema = "unknown";
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::UnknownSchema, "schema", std::nullopt);
    d = definition();
    bindCoefficient(*d.wheels[0], "PVX1", -1);
    FourWheelContact active(d);
    rejects([&] { (void)active.evaluate(stage(active)); }, ErrorCode::NonPassiveContact, "wheels[0].dissipationW", WheelId::FL);
    d = definition();
    d.radiusClosureSource->source = c::Source::Measured;
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidClosure, "radiusClosureSource.source", std::nullopt);
    d = definition();
    d.wheels[0]->source->sourceHash = std::string(64, '0');
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidSourceHash, "wheels[0].source.sourceHash", WheelId::FL);
    d = definition();
    d.wheels[0]->source->siUnits = "1";
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidSource, "wheels[0].source.siUnits", WheelId::FL);
    d = definition();
    d.wheels[0]->source->referencePoint = "W";
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidReference, "wheels[0].source.referencePoint", WheelId::FL);
    d = definition();
    d.wheels[0]->source->frame = "world";
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidReference, "wheels[0].source.frame", WheelId::FL);
}
void missingCoefficients() {
    for (const auto& [name, value] : zFields) {
        (void)value;
        auto d = definition();
        d.wheels[2]->coefficientBindings[name].reset();
        rejects([&] { FourWheelContact bad(d); }, ErrorCode::MissingCoefficients, "wheels[2].coefficients." + std::string(name), WheelId::RL);
        for (double x : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
            d = definition();
            bindCoefficient(*d.wheels[2], name, x);
            rejects([&] { FourWheelContact bad(d); }, ErrorCode::NonFiniteCoefficient, "wheels[2].coefficients." + std::string(name), WheelId::RL);
        }
    }
    auto d = definition();
    d.wheels[1].reset();
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::MissingCoefficients, "wheels[1]", WheelId::FR);
    d = definition();
    d.wheels[0]->source.reset();
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::MissingSource, "wheels[0].source", WheelId::FL);
    d = definition();
    d.wheels[0]->source->source = static_cast<c::Source>(99);
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidSource, "wheels[0].source.source", WheelId::FL);
    d = definition();
    d.wheels[0]->canonicalSide.clear();
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidSource, "wheels[0].canonicalSide", WheelId::FL);
    d = definition();
    bindCoefficient(*d.wheels[0], "PCX1", 0);
    FourWheelContact badForce(d);
    rejects([&] { (void)badForce.evaluate(stage(badForce)); }, ErrorCode::ForceEvaluationFailed, "wheels[0].forceC", WheelId::FL);
    auto invalid = stage(badForce);
    invalid.wheels[3].normalLoadN = 0;
    rejects([&] { (void)badForce.evaluate(invalid); }, ErrorCode::NonPositiveLoad, "wheels[3].normalLoadN", WheelId::RR);
    invalid = stage(badForce);
    invalid.wheels[0].rollingHeadingB = Vector3{0, 0, 0};
    invalid.wheels[3].tirePressurePa = std::numeric_limits<double>::quiet_NaN();
    rejects([&] { (void)badForce.evaluate(invalid); }, ErrorCode::NonFiniteInput, "wheels[3].tirePressurePa", WheelId::RR);
    const std::pair<std::string c::SourceRecord::*, const char*> metadata[]{
        {&c::SourceRecord::sourceReference, "sourceReference"}, {&c::SourceRecord::sourceHash, "sourceHash"}, {&c::SourceRecord::sourceVersion, "sourceVersion"}, {&c::SourceRecord::applicableIdentity, "applicableIdentity"}, {&c::SourceRecord::originalUnits, "originalUnits"}, {&c::SourceRecord::siUnits, "siUnits"}, {&c::SourceRecord::conversionReference, "conversionReference"}, {&c::SourceRecord::frame, "frame"}, {&c::SourceRecord::referencePoint, "referencePoint"}, {&c::SourceRecord::quantityDefinition, "quantityDefinition"}, {&c::SourceRecord::extractionDate, "extractionDate"}, {&c::SourceRecord::licenseStatus, "licenseStatus"}, {&c::SourceRecord::uncertainty, "uncertainty"}, {&c::SourceRecord::domainReference, "domainReference"}};
    for (auto [member, name] : metadata) {
        d = definition();
        ((*d.wheels[0]->source).*member).clear();
        rejects([&] { FourWheelContact bad(d); }, ErrorCode::MissingSource, "wheels[0].source." + std::string(name), WheelId::FL);
    }
    d = definition();
    d.wheels[0]->source->source.reset();
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::MissingSource, "wheels[0].source.source", WheelId::FL);
    for (auto text : {"synthetic", "derived", "unknown", "Assumed"}) {
        d = definition();
        d.wheels[0]->model->provenance = text;
        rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidSource, "wheels[0].model.provenance", WheelId::FL);
    }
    d = definition();
    d.wheels[0]->model->parameters.PDX3 = std::numeric_limits<double>::quiet_NaN();
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::NonFiniteCoefficient, "wheels[0].coefficients.PDX3", WheelId::FL);
    d = definition();
    d.wheels[0]->model->parameters.PDX3 = .2;
    rejects([&] { FourWheelContact bad(d); }, ErrorCode::InvalidSource, "wheels[0].coefficients.PDX3", WheelId::FL);
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        std::cout << std::setprecision(17);
        const std::string n = argv[1];
        if (n == "four_wheel_frame")
            fourWheelFrame();
        else if (n == "general_provider")
            generalProvider();
        else if (n == "combined_slip")
            combinedSlip();
        else if (n == "standstill")
            standstill();
        else if (n == "speed_transition")
            speedTransition();
        else if (n == "reverse_rejected")
            reverseRejected();
        else if (n == "nonpositive_load")
            nonpositiveLoad();
        else if (n == "out_of_domain")
            outOfDomain();
        else if (n == "missing_coefficients")
            missingCoefficients();
        else if (n == "manual_api_consumer") {
            fourWheelFrame(true);
            reverseRejected(true);
        } else
            return 2;
        std::cout << n << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
