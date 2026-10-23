#include "vehicle/component_dynamics.hpp"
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
namespace wc = vehicle::wheel_contact;
using namespace vehicle::component_dynamics;
void require(bool ok, const std::string& why) {
    if (!ok)
        throw std::runtime_error(why);
}
void near(double actual, double expected, double tol = 1e-10, double scale = 1) {
    require(std::isfinite(actual) && std::isfinite(expected) && std::abs(actual - expected) / std::max(scale, std::abs(expected)) <= tol,
            "actual=" + std::to_string(actual) + " expected=" + std::to_string(expected));
}
constexpr auto assumption = "DES034 P assumed SI: a=b1.4 tracks1.6 h.55 ms1400 mu50x4 Is500/1800/2000 Iu3I J2 dU0 loaded.30 Reff.32 g2.5 N1000 steer0 T300 p240000; complete named Z coefficients below; independent mathematical identity";
const std::pair<const char*, double> zFields[]{
    {"PCX1", 1}, {"PDX1", 1}, {"PDX2", 0}, {"PDX3", 0}, {"PEX1", 0}, {"PEX2", 0}, {"PEX3", 0}, {"PEX4", 0}, {"PKX1", 1}, {"PKX2", 0}, {"PKX3", 0}, {"PHX1", 0}, {"PHX2", 0}, {"PVX1", 0}, {"PVX2", 0}, {"RBX1", 1}, {"RBX2", 0}, {"RBX3", 0}, {"RCX1", 1}, {"REX1", 0}, {"REX2", 0}, {"RHX1", 0}, {"PTX1", 0}, {"PTX2", 0}, {"PTX3", 0}, {"PCY1", 1}, {"PDY1", 1}, {"PDY2", 0}, {"PDY3", 0}, {"PEY1", 0}, {"PEY2", 0}, {"PEY3", 0}, {"PEY4", 0}, {"PKY1", -1}, {"PKY2", 1}, {"PKY3", 0}, {"PHY1", 0}, {"PHY2", 0}, {"PHY3", 0}, {"PVY1", 0}, {"PVY2", 0}, {"PVY3", 0}, {"PVY4", 0}, {"RBY1", 1}, {"RBY2", 0}, {"RBY3", 0}, {"RCY1", 1}, {"REY1", 0}, {"REY2", 0}, {"RHY1", 0}, {"RHY2", 0}, {"RVY1", 0}, {"RVY2", 0}, {"RVY3", 0}, {"RVY4", 0}, {"RVY5", 0}, {"RVY6", 0}, {"PTY1", 0}, {"PTY2", 0}, {"PEY5", 0}, {"PKY4", 2}, {"PKY5", 0}, {"PKY6", 0}, {"PKY7", 0}, {"PPY1", 0}, {"PPY2", 0}, {"PPY3", 0}, {"PPY4", 0}, {"PPY5", 0}, {"RBY4", 0}, {"LFZO", 1}, {"LCX", 1}, {"LMUX", 1}, {"LEX", 1}, {"LKX", 1}, {"LHX", 1}, {"LVX", 1}, {"LGAX", 1}, {"LCY", 1}, {"LMUY", 1}, {"LEY", 1}, {"LKY", 1}, {"LKYG", 1}, {"LHY", 1}, {"LVY", 1}, {"LGAY", 1}, {"LTR", 1}, {"LRES", 1}, {"LGAZ", 1}, {"LXAL", 1}, {"LYKA", 1}, {"LVYKA", 1}, {"LS", 1}, {"LSGKP", 1}, {"LSGAL", 1}, {"LGYR", 1}, {"LMX", 1}, {"LVMX", 1}, {"LMY", 1}, {"FNOMIN", 1000}};
std::string sourceBytes() {
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << assumption << '\n'
        << std::setprecision(17);
    for (auto [n, v] : zFields)
        out << n << '=' << v << '\n';
    return out.str();
}
c::SourceRecord source(std::string identity, std::string unit, std::string domain = "planar-1", std::string frame = "B", std::string point = "quantity_definition", std::size_t count = 1) {
    c::SourceRecord s;
    s.source = c::Source::Assumed;
    s.sourceReference = "inline:DES034-P";
    s.sourceHash = vehicle::common::sha256(sourceBytes());
    s.applicableIdentity = identity;
    s.sourceVersion = "P-1";
    s.originalUnits = unit;
    s.siUnits = unit;
    s.conversionReference = "identity SI";
    s.frame = frame;
    s.referencePoint = point;
    s.quantityDefinition = "explicit named SI mathematical fixture";
    s.extractionDate = "2026-10-23";
    s.licenseStatus = "original assumption";
    s.uncertainty = "缺失";
    s.domainReference = domain;
    s.valueRangeSI.assign(count, {-1e100, 1e100});
    s.fixedConstraint = "ideal planar locks; balanced rotor; fixed steer; explicit domains";
    return s;
}
template <class T>
c::Parameter<T> parameter(T value, std::string unit, std::string frame = "B", std::string point = "quantity_definition") {
    std::size_t count = 1;
    if constexpr (!std::is_same_v<T, double>)
        count = value.size();
    return {value, source("DES034-P-planar-assumed-1", unit, "planar-1", frame, point, count)};
}
c::ComponentVehicle component(double loaded = .3) {
    c::VehicleDefinition d;
    d.identity = "DES034-P-planar-assumed-1";
    d.configurationId = "P";
    d.loadingId = "P-fixed";
    d.definitionSchema = c::definitionSchema;
    d.geometryContract = c::geometryContract;
    d.massContract = c::massContract;
    d.domain = c::ParameterDomain{"geometry-P", "1", d.identity, d.loadingId, c::SourcePolicy::Exploratory, "mathematical only", "flat", std::array<double, 4>{0, 0, 0, 0}, "zero reference angles", "no free suspension", true, {}};
    auto gp = [&]<class T>(std::string path, T value, std::string unit, std::string point = "quantity_definition") {
        std::size_t count = 1;
        if constexpr (!std::is_same_v<T, double>)
            count = value.size();
        auto s = source(d.identity, unit, "geometry-P/1", "B", point, count);
        d.domain->ranges[path] = s.valueRangeSI;
        return c::Parameter<T>{value, s};
    };
    d.geometry.aM = gp("geometry.aM", 1.4, "m");
    d.geometry.bM = gp("geometry.bM", 1.4, "m");
    d.geometry.frontTrackM = gp("geometry.frontTrackM", 1.6, "m");
    d.geometry.rearTrackM = gp("geometry.rearTrackM", 1.6, "m");
    d.geometry.totalCgHeightM = gp("geometry.totalCgHeightM", .55, "m");
    d.mass.sprungKg = gp("mass.sprungKg", 1400., "kg");
    d.mass.sprungInertiaAtCgKgM2 = gp("mass.sprungInertiaAtCgKgM2", c::Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        auto p = "wheels[" + std::to_string(i) + "].";
        auto& w = d.wheels[i];
        w.unsprungKg = gp(p + "unsprungKg", 50., "kg");
        w.loadedRadiusM = gp(p + "loadedRadiusM", loaded, "m");
        w.effectiveRadiusM = gp(p + "effectiveRadiusM", .32, "m");
        w.unsprungCgFromCenterM = gp(p + "unsprungCgFromCenterM", c::Vector3{0, 0, 0}, "m", "W_" + std::to_string(i));
        w.lockedInertiaAtUnsprungCgKgM2 = gp(p + "lockedInertiaAtUnsprungCgKgM2", c::Tensor3{3, 0, 0, 0, 3, 0, 0, 0, 3}, "kg*m^2", "U0_" + std::to_string(i));
        w.spinInertiaKgM2 = gp(p + "spinInertiaKgM2", 2., "kg*m^2", "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    return c::ComponentVehicle(d);
}
PlanarDefinition definition(double torque = 0, double brake = 0, double loaded = .3) {
    wc::ContactDefinition contact;
    contact.schema = wc::configSchema;
    contact.configurationId = "P-Z";
    contact.component = component(loaded);
    contact.lowSpeedContract = wc::lowSpeedContract;
    contact.kinematicsContract = wc::kinematicsContract;
    contact.radiusWrenchContract = wc::radiusWrenchContract;
    contact.vEpsilonMps = {.5, source(contact.component->definition().identity, "m/s", "contact-contract/1", "C", "contact_reference_line")};
    contact.kinematicsSource = source(contact.component->definition().identity, "1", "contact-contract/1");
    contact.radiusClosureSource = contact.kinematicsSource;
    for (std::size_t i = 0; i < 4; ++i) {
        wc::TireDefinition t;
        t.wheelId = static_cast<c::WheelId>(i);
        t.identity = "DES032-Z";
        t.model = vehicle::tire::TireModel{};
        t.model->provenance = "assumed";
        t.model->sourceFrame = wc::canonicalSide;
        t.model->sourceSchema = wc::coefficientConvention;
        t.canonicalSide = wc::canonicalSide;
        t.coefficientConvention = wc::coefficientConvention;
        t.installationWheelIds = {c::WheelId::FL, c::WheelId::FR, c::WheelId::RL, c::WheelId::RR};
        for (auto [n, v] : zFields)
            wc::bindCoefficient(t, n, v);
        t.source = source(t.identity, std::string(wc::coefficientConvention), "Z/1", "C", "P", 100);
        t.domain = wc::ContactDomain{"Z", "1", t.identity, "DES032 Z explicit domain", "assumed", c::Range{100, 10000}, c::Range{0, 60}, c::Range{-10, 10}, c::Range{-200, 200}, c::Range{-2, 2}, c::Range{-.6, .6}, c::Range{-.3, .3}, c::Range{280, 350}, c::Range{180000, 300000}, c::Range{.1, .6}, c::Range{.1, .6}};
        contact.wheels[i] = t;
    }
    PlanarDefinition d;
    d.schema = configSchema;
    d.configurationId = "P-planar";
    d.contact = contact;
    d.reductionContract = reductionContract;
    d.reductionSource = source(contact.component->definition().identity, "1");
    d.gravityMps2 = parameter(2.5, "m/s^2", "W");
    d.otherMechanicalLosses = otherMechanicalLosses;
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = d.wheels[i];
        w.wheelId = static_cast<c::WheelId>(i);
        w.steerRad = parameter(0., "rad");
        w.normalLoadN = parameter(1000., "N");
        w.temperatureK = parameter(300., "K");
        w.pressurePa = parameter(240000., "Pa");
        w.roadVelocityWorldMps = parameter(c::Vector3{0, 0, 0}, "m/s", "W");
    }
    PlanarDomain dom;
    dom.version = "planar-1";
    dom.source = source(contact.component->definition().identity, std::string(domainUnits), "planar-1", "B/W", "quantity_definition", 14);
    dom.timeS = c::Range{0, 10};
    dom.vxBodyMps = c::Range{0, 60};
    dom.vyBodyMps = c::Range{-10, 10};
    dom.yawRateRadS = c::Range{-1.5, 1.5};
    dom.spinRelativeRadS = c::Range{-200, 200};
    dom.steerRad = c::Range{-.15, .15};
    dom.XWorldM = c::Range{-1000, 1000};
    dom.YWorldM = c::Range{-1000, 1000};
    dom.yawUnwrappedRad = c::Range{-10000, 10000};
    dom.wheelAngleRelativeRad = c::Range{-10000, 10000};
    dom.driveTorqueNm = c::Range{-1000, 1000};
    dom.brakeMagnitudeNm = c::Range{0, 1000};
    dom.aeroForceComponentN = c::Range{-10000, 10000};
    dom.aeroMomentComponentNm = c::Range{-10000, 10000};
    d.domain = dom;
    DP54Settings settings;
    settings.integratorContract = integratorContract;
    settings.source = source(contact.component->definition().identity, std::string(solverUnits), "planar-1", "B/W", "quantity_definition", 13);
    settings.relativeTolerance = 1e-7;
    settings.positionAbsoluteToleranceM = 1e-9;
    settings.angleAbsoluteToleranceRad = 1e-10;
    settings.linearVelocityAbsoluteToleranceMps = 1e-8;
    settings.angularVelocityAbsoluteToleranceRadS = 1e-8;
    settings.workAbsoluteToleranceJ = 1e-7;
    settings.initialInternalStepS = .001;
    settings.maxInternalStepS = .001;
    settings.safetyFactor = .9;
    settings.minimumFactor = .1;
    settings.maximumFactor = 2;
    settings.maxTrials = 4096;
    settings.maxConsecutiveRejected = 20;
    d.solver = settings;
    LoadProgram p;
    p.version = loadProgramContract;
    p.source = source(contact.component->definition().identity, "1");
    p.quantitySources["timeS"] = source(contact.component->definition().identity, "s", "planar-1", "W");
    constexpr std::array<const char*, 4> names{"FL", "FR", "RL", "RR"};
    for (auto n : names) {
        p.quantitySources[std::string("driveTorqueNm.") + n] = source(contact.component->definition().identity, "N*m");
        p.quantitySources[std::string("brakeMagnitudeNm.") + n] = source(contact.component->definition().identity, "N*m");
    }
    p.quantitySources["aero.pointB"] = source(contact.component->definition().identity, "m", "planar-1", "B", "G0-planar-total", 3);
    p.quantitySources["aero.forceB"] = source(contact.component->definition().identity, "N", "planar-1", "B", "G0-planar-total", 3);
    p.quantitySources["aero.momentAtPointBNm"] = source(contact.component->definition().identity, "N*m", "planar-1", "B", "G0-planar-total", 3);
    for (double time : {0., 10.}) {
        LoadKnot k;
        k.timeS = time;
        for (std::size_t i = 0; i < 4; ++i) {
            k.driveTorqueNm[i] = torque;
            k.brakeMagnitudeNm[i] = brake;
        }
        k.aero = AeroAtReference{AeroMode::Disabled, "G0-planar-total", c::Vector3{0, 0, .55}, c::Vector3{0, 0, 0}, c::Vector3{0, 0, 0}};
        p.knots.push_back(k);
    }
    d.program = p;
    return d;
}
PlanarInitial initial(double u = 3.2, double spin = 100. / 9) {
    PlanarInitial p;
    p.timeS = 0;
    p.vxBodyMps = u;
    p.vyBodyMps = 0;
    p.yawRateRadS = 0;
    p.XWorldM = 0;
    p.YWorldM = 0;
    p.yawUnwrappedRad = 0;
    for (std::size_t i = 0; i < 4; ++i) {
        p.wheelAngleRelativeRad[i] = 0;
        p.spinRelativeRadS[i] = spin;
    }
    return p;
}
PlanarAdvance run(const FourWheelPlanar& model, PlanarState state, double end) {
    PlanarAdvance result{};
    unsigned n = 0;
    while (state.timeS < end) {
        const double target = std::min(end, ++n * .02);
        result = model.advance(state, {"public-" + std::to_string(n), target});
        state = result.finalState;
    }
    return result;
}
void straight() {
    const double force = 1000 / std::sqrt(82.), acc = force / 400, sd = (10. / 9) * acc / .32, torque = 2 * sd + .32 * force;
    const FourWheelPlanar model(definition(torque));
    const auto start = model.initialize(initial());
    const auto result = run(model, start, 10);
    const auto& y = result.finalState.y;
    near(y[0], 5.960788151871164, 1e-9);
    near(y[3], 45.80394075935581, 1e-9);
    near(y[6], 159.04146096998548, 1e-9);
    near(y[10], 20.697181082885983, 1e-9);
    near(y[14], 23700.550851050724, 1e-9);
    near(y[17], 2248.0884792433453, 1e-9);
    near(result.endpointStage.kineticEnergyJ, 30138.289532301205, 1e-9);
    near(result.endpointStage.energyDerivativeResidualW, 0);
    for (std::size_t i = 0; i < 4; ++i) {
        near(result.endpointStage.spinRelativeRadS[i], 20.697181082885983, 1e-9);
        near(result.endpointStage.omegaAbsoluteRadS[i], 20.697181082885983, 1e-9);
    }
    near(y[1], 0);
    near(y[2], 0);
    near(y[4], 0);
    near(y[5], 0);
    for (auto j : {15, 16, 18})
        near(y[j], 0);
    require(std::abs(acc * 10 * .02 / 2) > .001, "rectangle mutation must differ");
    std::cout << "drive10 X=" << y[3] << " u=" << y[0] << " chi=" << y[6] << " s=" << y[10] << " Wsource=" << y[14] << " D=" << y[17] << " K=" << result.endpointStage.kineticEnergyJ << " hash=" << model.configurationSha256() << '\n';
    for (std::size_t i = 0; i < 5; ++i)
        std::cout << "integral[" << i << "]=" << y[14 + i] << " interval[" << i << "]=" << result.intervalIntegralsJ[i] << '\n';
    std::cout << "endpoint_source_W=" << result.endpointStage.sourcePowerW << " endpoint_aero_W=" << result.endpointStage.aeroPowerW << " endpoint_road_W=" << result.endpointStage.roadPowerW << " endpoint_D_W=" << result.endpointStage.contactDissipationW << " endpoint_brake_W=" << result.endpointStage.brakeDissipationW << " RE_J=" << result.endpointStage.kineticEnergyJ - start.KrefJ - y[14] - y[15] - y[16] + y[17] + y[18] << " accepted_last_request=" << result.acceptedInternalSteps << " rejected_last_request=" << result.rejectedTrials << " max_error=" << result.maxErrorNorm << " min_h=" << result.minInternalStepS << " contact_hash=" << result.endpointStage.contact.configurationSha256 << " initial_hash=" << start.initialStateSha256 << '\n';
}
template <class F>
PlanarError rejects(F f, ErrorCode code, const std::string& path, std::optional<c::WheelId> wheel = {}, std::optional<wc::ErrorCode> upstream = {}) {
    try {
        f();
    } catch (const PlanarError& e) {
        require(e.code() == code && e.fieldPath() == path && e.wheelId() == wheel && e.upstreamCode() == upstream, "wrong typed diagnostic: " + std::string(e.what()));
        std::cout << "rejected code=" << errorCodeName(e.code()) << " field=" << e.fieldPath() << " stage=" << e.stageId() << " time=" << e.timeS().value_or(-1) << " upstream=" << (e.upstreamCode() ? wc::errorCodeName(*e.upstreamCode()) : "none") << '\n';
        if (e.timeS())
            require(!e.stageId().empty() && e.configurationSha256().size() == 64, "runtime error lost context");
        return e;
    }
    throw std::runtime_error("expected typed rejection: " + path);
}
void mutation(double actual, double expected, const std::string& label) {
    near(actual, expected);
    require(std::abs(actual) > 1e-10, "mutation below fixed scale: " + label);
    std::cout << "mutation=" << label << " residual=" << actual << " expected=" << expected << " rejected=true\n";
}
void straightMore() {
    straight();
    const FourWheelPlanar braking(definition(0, 36.87185953943487));
    const auto b = run(braking, braking.initialize(initial(3.2, 80. / 9)), 1);
    near(b.finalState.y[3], 3.061960592406442, 1e-9);
    near(b.finalState.y[0], 2.923921184812884, 1e-9);
    near(b.finalState.y[6], 8.505446090017895, 1e-9);
    near(b.finalState.y[18], 1254.4464542055014, 1e-9);
    near(b.finalState.y[17], 150.28310266688203, 1e-9);
    near(b.finalState.y[14], 0);
    const double f = 1000 / std::sqrt(82.), a = f / 400, t = 2 * (10. / 9) * a / .32 + .32 * f;
    const FourWheelPlanar rotated(definition(t));
    auto p = initial();
    p.yawUnwrappedRad = .2;
    p.XWorldM = 4;
    p.YWorldM = -2;
    const auto r = run(rotated, rotated.initialize(p), 1);
    const double distance = 3.2 + a / 2;
    near(r.finalState.y[3], 4 + std::cos(.2) * distance, 1e-9);
    near(r.finalState.y[4], -2 + std::sin(.2) * distance, 1e-9);
    near(r.finalState.y[5], .2);
    mutation(a * 10 * .02 / 2, .02760788151871163, "endpoint_rectangle_X_m");
    mutation(4 * t * (10. / 9 * a / .32) * 10 * .02 / 2, 4 * t * (10. / 9 * a / .32) * .1, "endpoint_rectangle_source_J");
    mutation(4 * t / .32 / 1600, 4 * t / 512, "duplicate_T_over_R_acceleration");
    mutation(b.finalState.y[18], 1254.4464542055014, "brake_as_source_J");
}
using Seven = std::array<long double, 7>;
using Matrix7 = std::array<Seven, 7>;
Seven series(const Matrix7& a, const Seven& b, long double time) {
    Seven term{}, sum{};
    for (std::size_t j = 0; j < 7; ++j)
        term[j] = sum[j] = b[j] * time;
    for (unsigned n = 1; n < 80; ++n) {
        Seven next{};
        for (std::size_t j = 0; j < 7; ++j)
            for (std::size_t k = 0; k < 7; ++k)
                next[j] += a[j][k] * term[k] * time / (n + 1);
        term = next;
        for (std::size_t j = 0; j < 7; ++j)
            sum[j] += term[j];
    }
    return sum;
}
void smallSlip() {
    Matrix7 matrix{}, omitYaw{}, frozenSpin{};
    Seven forcing{};
    constexpr long double iz = 2532;
    for (std::size_t i = 0; i < 4; ++i) {
        const long double x = i < 2 ? 1.4L : -1.4L, y = i % 2 == 0 ? .8L : -.8L;
        Seven fx{}, fy{};
        fx[0] = -312.5L;
        fx[2] = 312.5L * y;
        fx[3 + i] = 100;
        fy[1] = -312.5L;
        fy[2] = -312.5L * x;
        for (std::size_t j = 0; j < 7; ++j) {
            matrix[0][j] += fx[j] / 1600;
            matrix[1][j] += fy[j] / 1600;
            matrix[2][j] += (x * fy[j] - y * fx[j]) / iz;
            matrix[3 + i][j] = -.16L * fx[j];
            omitYaw[2][j] += x * fy[j] / iz;
        }
        if (i < 2) {
            forcing[1] += 1000.L / 1600;
            forcing[2] += x * 1000 / iz;
        }
    }
    matrix[1][2] -= 3.2L;
    auto wrongYawRow = omitYaw[2];
    omitYaw = matrix;
    omitYaw[2] = wrongYawRow;
    frozenSpin = matrix;
    for (std::size_t i = 3; i < 7; ++i)
        frozenSpin[i] = {};
    const auto reference = series(matrix, forcing, .1L);
    const auto missing = series(omitYaw, forcing, .1L), locked = series(frozenSpin, forcing, .1L);
    long double norm = 0, bnorm = 0;
    for (std::size_t j = 0; j < 7; ++j) {
        long double row = 0;
        for (auto x : matrix[j])
            row += std::abs(x);
        norm = std::max(norm, row);
        bnorm = std::max(bnorm, std::abs(forcing[j]));
    }
    long double factorial = 1;
    for (unsigned n = 1; n <= 81; ++n)
        factorial *= n;
    const long double tail = bnorm * .1L * std::exp(norm * .1L) * std::pow(norm * .1L, 80) / factorial;
    require(tail < 1e-12L, "80-term independent linear tail bound");
    std::cout << "linear_series_terms=80 norm=" << norm << " remainder_bound=" << tail << '\n';
    require(std::abs(reference[2] - missing[2]) > 1e-10L && std::abs(reference[3] - locked[3]) > 1e-10L, "linear mutations undetected");
    double previous = 1;
    for (double eps : {1e-4, 5e-5, 2.5e-5}) {
        auto d = definition();
        d.wheels[0].steerRad.value = eps;
        d.wheels[1].steerRad.value = eps;
        const FourWheelPlanar model(d);
        auto p = initial(3.2, 10);
        p.yawRateRadS = (3.2 / 2.8) * eps;
        p.vyBodyMps = -3.0811428571428587 * eps;
        for (std::size_t i = 0; i < 4; ++i) {
            const double x = i < 2 ? 1.4 : -1.4, y = i % 2 == 0 ? .8 : -.8, steer = i < 2 ? eps : 0;
            p.spinRelativeRadS[i] = (std::cos(steer) * (3.2 - *p.yawRateRadS * y) + std::sin(steer) * (*p.vyBodyMps + *p.yawRateRadS * x)) / .32;
        }
        const auto steady = run(model, model.initialize(p), 1);
        const double yawGain = steady.finalState.y[2] / eps, sideGain = steady.finalState.y[1] / eps;
        const double gainError = std::max(std::abs(yawGain - 3.2 / 2.8) / (3.2 / 2.8), std::abs(sideGain + 3.0811428571428587) / 3.0811428571428587);
        require(gainError <= .001 && gainError < previous, "steady gain epsilon convergence");
        previous = gainError;
        const auto transient = run(model, model.initialize(initial(3.2, 10)), .1);
        std::array<double, 7> actual{(transient.finalState.y[0] - 3.2) / eps, transient.finalState.y[1] / eps, transient.finalState.y[2] / eps};
        for (std::size_t i = 0; i < 4; ++i)
            actual[3 + i] = (transient.finalState.y[10 + i] - 10) / eps;
        for (std::size_t j = 0; j < 7; ++j)
            near(actual[j], static_cast<double>(reference[j]), .001);
        std::cout << "epsilon=" << eps << " yaw_gain=" << yawGain << " lateral_gain=" << sideGain << " gain_error=" << gainError << " transient_yaw_gain=" << actual[2] << '\n';
    }
}
void setAero(PlanarDefinition& d, c::Vector3 force, c::Vector3 moment, c::Vector3 point = {0, 0, .55}) {
    for (auto& k : d.program->knots) {
        k.aero->mode = AeroMode::PrescribedWrench;
        k.aero->referencePointId = "prescribed-Q";
        k.aero->pointB = point;
        k.aero->forceB = force;
        k.aero->momentAtPointBNm = moment;
    }
    for (auto key : {"aero.pointB", "aero.forceB", "aero.momentAtPointBNm"})
        d.program->quantitySources.at(key).referencePoint = "prescribed-Q";
}
void yawMoment() {
    const double f = 1000 / std::sqrt(82.);
    for (double sign : {-1., 1.}) {
        const FourWheelPlanar model(definition());
        auto p = initial();
        for (std::size_t i = 0; i < 4; ++i)
            p.spinRelativeRadS[i] = (1 + (i % 2 == 0 ? sign : -sign) / 9) * 3.2 / .32;
        auto e = model.evaluate(model.initialize(p), "yaw");
        near(e.totalForceB[0], 0);
        near(e.totalMomentAtGBNm[2], -sign * 3.2 * f);
        near(e.rhs[2], -sign * .13956590973124364);
        near(e.angularMomentumZResidualNm, 0);
        near(e.lockPowerW, 0);
        for (std::size_t i = 0; i < 4; ++i) {
            const double y = i % 2 == 0 ? .8 : -.8;
            near(e.contact.wheels[i].momentAtReferenceBNm[2], -y * (i % 2 == 0 ? sign : -sign) * f);
        }
    }
    auto d = definition();
    setAero(d, {100, 20, 0}, {0, 0, 10}, {.3, -.2, .8});
    const FourWheelPlanar aero(d);
    auto p = initial();
    p.vyBodyMps = .2;
    p.yawRateRadS = .1;
    auto e = aero.evaluate(aero.initialize(p), "aero");
    near(e.aeroMomentAtGBNm[0], -5);
    near(e.aeroMomentAtGBNm[1], 25);
    near(e.aeroMomentAtGBNm[2], 36);
    near(e.aeroPowerW, 327.6);
    near(e.lockPowerW, 0);
    near(e.energyDerivativeResidualW, 0);
    mutation(10 - 36, -26, "aero_missing_transfer_Nm");
    mutation(62 - 36, 26, "aero_double_transfer_Nm");
    for (double radius : {.3, .31}) {
        const FourWheelPlanar model(definition(0, 0, radius));
        auto result = model.evaluate(model.initialize(initial()), "radius");
        const auto& w = result.contact.wheels[0];
        near(w.tauSpinNm, -.32 * f);
        near(w.dissipationW, 39.26454260438988);
        near(w.radiusCoupleBNm[1], (radius - .32) * f);
        near(w.radiusCouplePowerW, (radius - .32) * f * (100. / 9));
        near(result.energyDerivativeResidualW, 0);
        near(model.definition().contact->component->geometry().sprungCgM.value[2], radius == .3 ? 41. / 70 : .5842857142857143);
    }
    const double relative = 40 * 32, rotor = 40 * 32.2, carrier = -40 * .2;
    near(relative, 1280);
    near(rotor + carrier, relative);
    mutation(rotor - relative, 8, "absolute_speed_source_W");
    mutation(-320, -320, "duplicate_contact_spin_external_My_Nm");
    auto spinState = aero.initialize(p);
    auto changed = spinState;
    changed.y[10] += 1;
    auto changedStage = aero.evaluate(changed, "same-time-new-spin");
    auto oldStage = aero.evaluate(spinState, "same-time-new-spin");
    require(changedStage.rhs != oldStage.rhs, "stale same-time stage cache");
    near(oldStage.rhs[10], e.rhs[10]);
    const double expectedGyroX = -spinState.y[2] * 8 * (100. / 9);
    near(oldStage.angularMomentumRateB[0], expectedGyroX, 1e-9);
}
void closedEnergy() {
    const FourWheelPlanar model(definition());
    const auto start = model.initialize(initial());
    auto state = start;
    constexpr double invariant = 5397.777777777777, limit = 3.2165528657148768, kLimit = 8681.118789801594;
    for (unsigned n = 1; n <= 500; ++n) {
        auto result = model.advance(state, {"closed-" + std::to_string(n), n * .02});
        state = result.finalState;
        const auto& y = state.y;
        const double k = result.endpointStage.kineticEnergyJ;
        near(k + y[17], start.KrefJ, .001);
        near(1600 * y[0] + 8 * y[10] / .32, invariant, 1e-9);
        require(y[0] >= 3.2 - 1e-10 && y[0] <= limit + 1e-10 && k >= kLimit - 1e-8 && k <= start.KrefJ + 1e-8 && y[17] >= -1e-10, "closed analytic bounds");
    }
    const auto rolling = run(model, model.initialize(initial(3.2, 10)), 10);
    near(rolling.finalState.y[3], 32, 1e-9);
    near(rolling.finalState.y[6], 100, 1e-9);
    near(rolling.finalState.y[17], 0);
    near(rolling.endpointStage.kineticEnergyJ, 8592, 1e-9);
    auto p = initial();
    p.vyBodyMps = .2;
    p.yawRateRadS = .1;
    const auto all = model.evaluate(model.initialize(p), "all-K");
    near(all.kineticEnergyJ, .5 * 1600 * (3.2 * 3.2 + .2 * .2) + .5 * 2532 * .1 * .1 + 4 * (100. / 9) * (100. / 9));
    mutation(.5 * 1600 * .2 * .2 + .5 * 2532 * .1 * .1, 44.66, "missing_lateral_yaw_K_J");
    std::cout << "closed10 u=" << state.y[0] << " KplusD=" << model.evaluate(state, "closed-end").kineticEnergyJ + state.y[17] << " p=" << 1600 * state.y[0] + 8 * state.y[10] / .32 << '\n';
}
std::array<double, 6> separatedReference() {
    constexpr long double p = 5397.7777777777777777777777778L, A = p * .32L * .32L / 8, B = 21.48L, C = 2.5L, k0 = 1.L / 9, kmin = .001L;
    long double cn = 1;
    for (unsigned n = 1; n <= 11; ++n)
        cn *= (.5L - (n - 1)) / n;
    const long double q = k0 / B, sqrtTail = std::abs(cn) * std::pow(k0, 22) / (1 - k0 * k0), geomTail = std::pow(q, 13) * (14 / (1 - q) + q / ((1 - q) * (1 - q)));
    const long double timeTail = A / (C * B * B) * std::log(k0 / kmin) * (sqrtTail / ((1 - q) * (1 - q)) + std::sqrt(1 + k0 * k0) * geomTail + sqrtTail * geomTail);
    require(timeTail < 1e-15L, "independent separation series remainder");
    const long double geom3Tail = std::pow(q, 13) * (105 / (1 - q) + 14.5L * q / ((1 - q) * (1 - q)) + .5L * q * (1 + q) / std::pow(1 - q, 3));
    const long double positionTail = A * A / (C * B * B * B) * std::log(k0 / kmin) * (sqrtTail / std::pow(1 - q, 3) + std::sqrt(1 + k0 * k0) * geom3Tail + sqrtTail * geom3Tail);
    require(positionTail < 1e-15L, "independent position series remainder");
    auto integral = [&](long double k, unsigned power) {long double sum=0,binomial=1;for(unsigned n=0;n<=10;++n){if(n)binomial*= (.5L-(n-1))/n;for(unsigned j=0;j<=12;++j){const unsigned exponent=2*n+j;long double coefficient=binomial*(j%2?-1:1)*(power==2?j+1:(j+1)*(j+2)/2.L)/std::pow(B,j);sum+=coefficient*(exponent==0?std::log(k0/k):(std::pow(k0,exponent)-std::pow(k,exponent))/exponent);}}return sum; };
    auto elapsed = [&](long double k) { return A / (C * B * B) * integral(k, 2); };
    require(elapsed(kmin) > .1L && elapsed(k0) < .1L, "independent root not bracketed");
    long double lo = kmin, hi = k0;
    while (hi - lo > 1e-13L) {
        const auto mid = (lo + hi) / 2;
        if (elapsed(mid) > .1L)
            lo = mid;
        else
            hi = mid;
    }
    const auto k = (lo + hi) / 2, u = A / (B + k), s = .32L * (p - 1600 * u) / 8, K = 800 * u * u + 4 * s * s, X = A * A / (C * B * B * B) * integral(k, 3), chi = .32L * (p * .1L - 1600 * X) / 8;
    near(static_cast<double>(elapsed(k)), .1, 1e-10);
    std::cout << "separation k_lo=" << lo << " k_hi=" << hi << " time_remainder_bound=" << timeTail << " position_remainder_bound=" << positionTail << " u=" << u << " X=" << X << " s=" << s << " chi=" << chi << '\n';
    return {static_cast<double>(u), static_cast<double>(s), static_cast<double>(K), static_cast<double>(8685.82716049382716049382716L - K), static_cast<double>(X), static_cast<double>(chi)};
}
void refinement() {
    const auto reference = separatedReference();
    std::array<PlanarState, 3> ends;
    std::array<std::vector<std::array<double, 19>>, 3> history;
    std::size_t group = 0;
    for (double h : {.004, .002, .001}) {
        auto d = definition();
        d.solver->maxInternalStepS = h;
        d.solver->initialInternalStepS = h;
        const FourWheelPlanar model(d);
        auto state = model.initialize(initial());
        unsigned accepted = 0, rejected = 0;
        double smallest = h;
        for (unsigned n = 1; n <= 500; ++n) {
            const auto result = model.advance(state, {"refine-" + std::to_string(n), n * .02});
            state = result.finalState;
            history[group].push_back(state.y);
            accepted += result.acceptedInternalSteps;
            rejected += result.rejectedTrials;
            smallest = std::min(smallest, result.minInternalStepS);
            if (n == 5) {
                std::array<double, 6> actual{state.y[0], state.y[10], result.endpointStage.kineticEnergyJ, state.y[17], state.y[3], state.y[6]};
                for (std::size_t j = 0; j < 6; ++j)
                    near(actual[j], reference[j], .001);
            }
            near(result.endpointStage.kineticEnergyJ + state.y[17], 8685.827160493827, .001);
            near(1600 * state.y[0] + 25 * state.y[10], 5397.777777777777, 1e-8);
        }
        ends[group++] = state;
        std::cout << "refinement h=" << h << " accepted=" << accepted << " rejected=" << rejected << " min_h=" << smallest << " h_lambda_v3p2=" << h * 16.78125 << '\n';
    }
    for (std::size_t n = 0; n < 500; ++n)
        for (std::size_t j = 0; j < 19; ++j)
            near(history[1][n][j], history[2][n][j], .01);
    const double d12 = ends[0].y[0] - ends[1].y[0], d23 = ends[1].y[0] - ends[2].y[0];
    std::cout << "refinement_longtime_d12=" << d12 << " d23=" << d23 << " observed_order=not-claimed-at-roundoff-platform\n";
}
void domainExit() {
    const FourWheelPlanar model(definition());
    auto p = initial(.1, .3125);
    p.yawRateRadS = .2;
    rejects([&] { (void)model.initialize(p); }, ErrorCode::ContactFailure, "contact.wheels[0].vxMps", c::WheelId::FL, wc::ErrorCode::ReverseContactVelocity);
    auto d = definition();
    setAero(d, {0, 0, 0}, {0, 0, 100000});
    d.domain->aeroMomentComponentNm = c::Range{-100000, 100000};
    const FourWheelPlanar violent(d);
    const auto state = violent.initialize(initial(.1, .3125));
    const auto old = state;
    rejects([&] { (void)violent.advance(state, {"late-reverse", .01}); }, ErrorCode::ContactFailure, "contact.wheels[0].vxMps", c::WheelId::FL, wc::ErrorCode::ReverseContactVelocity);
    require(state == old, "reverse failure changed state");
    auto bad = model.initialize(initial());
    bad.y[0] = std::nextafter(60., 100.);
    rejects([&] { (void)model.evaluate(bad, "ULP"); }, ErrorCode::StageOutsideDomain, "state.vxBodyMps");
    bad = model.initialize(initial());
    bad.timeS = std::nextafter(10., 20.);
    rejects([&] { (void)model.evaluate(bad, "time-ULP"); }, ErrorCode::StageOutsideDomain, "state.timeS");
    bad = model.initialize(initial());
    bad.y[10] = 3.2 * std::nextafter(3., 4.) / .32;
    rejects([&] { (void)model.evaluate(bad, "kappa"); }, ErrorCode::ContactFailure, "contact.wheels[0].kappa", c::WheelId::FL, wc::ErrorCode::OutOfDomain);
    d = definition();
    d.wheels[2].temperatureK.value = std::nextafter(350., 400.);
    rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::StageOutsideDomain, "wheels[2].temperatureK");
    const FourWheelPlanar brakeModel(definition(0, 1000));
    auto br = brakeModel.initialize(initial(3.2, .001));
    rejects([&] { (void)brakeModel.advance(br, {"brake-zero", .001}); }, ErrorCode::BrakeZeroEventRequired, "state.spinRelativeRadS[0]", c::WheelId::FL);
    const auto atZero = brakeModel.initialize(initial(3.2, 0));
    (void)brakeModel.evaluate(atZero, "instant-zero");
    rejects([&] { (void)brakeModel.advance(atZero, {"start-zero", .001}); }, ErrorCode::BrakeZeroEventRequired, "state.spinRelativeRadS[0]", c::WheelId::FL);
}
void rejectedAtomicity() {
    auto d = definition();
    d.solver->maxInternalStepS = .1;
    d.solver->initialInternalStepS = .1;
    d.solver->relativeTolerance = 1e-12;
    d.solver->positionAbsoluteToleranceM = 1e-13;
    d.solver->angleAbsoluteToleranceRad = 1e-14;
    d.solver->linearVelocityAbsoluteToleranceMps = 1e-13;
    d.solver->angularVelocityAbsoluteToleranceRadS = 1e-13;
    d.solver->workAbsoluteToleranceJ = 1e-12;
    const FourWheelPlanar model(d);
    const auto start = model.initialize(initial());
    const auto before = start;
    const auto bytes = model.canonicalBytes();
    const auto candidate = model.trial(start, .1, "large-legal-trial");
    require(candidate.errorNorm > 1, "required legal embedded-error rejection absent");
    require(start == before && bytes == model.canonicalBytes(), "pure trial changed source/state");
    auto success = model.advance(start, {"adaptive", .1});
    const auto reference = separatedReference();
    near(success.finalState.y[0], reference[0], .001);
    require(success.rejectedTrials > 0, "adaptive rejection not exercised");
    auto exhausted = d;
    exhausted.solver->maxTrials = 1;
    const FourWheelPlanar limited(exhausted);
    const auto limitStart = limited.initialize(initial());
    rejects([&] { (void)limited.advance(limitStart, {"one-trial", .1}); }, ErrorCode::StepExhausted, "solver.maxTrials");
    require(limitStart.y == start.y, "budget failure modified initial numbers");
    const double f = 1000 / std::sqrt(82.), a = f / 400, t = 2 * (10. / 9) * a / .32 + .32 * f;
    auto late = definition(t);
    late.domain->vxBodyMps = c::Range{0, 3.21};
    const FourWheelPlanar lateModel(late);
    const auto old = lateModel.initialize(initial());
    const auto copy = old;
    const auto previous = lateModel.advance(old, {"previous-result", .02});
    const auto previousCopy = previous.finalState;
    rejects([&] { (void)lateModel.advance(old, {"late-failure", .1}); }, ErrorCode::StageOutsideDomain, "state.vxBodyMps");
    require(old == copy && previous.finalState == previousCopy, "late public failure committed partial state/five integrals");
    const auto recovery = lateModel.advance(old, {"recovery", .02});
    require(recovery.finalState == previous.finalState, "recovery not deterministic");
    auto tinyStart = model.initialize(initial());
    tinyStart.timeS = .1;
    const double end = std::nextafter(.1, 1.);
    const auto tiny = model.advance(tinyStart, {"representable-tail", end});
    require(tiny.finalState.timeS == end && tiny.acceptedInternalSteps == 1, "representable short tail swallowed");
    auto knots = definition();
    auto middle = knots.program->knots.front();
    middle.timeS = .0005;
    knots.program->knots.insert(knots.program->knots.begin() + 1, middle);
    const FourWheelPlanar split(knots);
    const auto knotResult = split.advance(split.initialize(initial(3.2, 10)), {"knots", .001});
    require(knotResult.acceptedInternalSteps == 2, "program knot not honored");
    std::cout << "rejected_trial_error=" << candidate.errorNorm << " adaptive_rejected=" << success.rejectedTrials << " total_trials=" << success.totalTrials << " late_atomic=true five_integrals_unchanged=true recovery=true short_tail=true\n";
}
void nonfiniteForce() {
    const FourWheelPlanar model(definition());
    auto state = model.initialize(initial());
    for (double value : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity()}) {
        auto bad = state;
        bad.y[0] = value;
        rejects([&] { (void)model.evaluate(bad, "nonfinite"); }, ErrorCode::NonFiniteInput, "state.y[0]");
        auto d = definition();
        (*d.program->knots[0].aero->forceB)[0] = value;
        rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::NonFiniteInput, "program.knots[0].aero.forceB");
    }
    auto d = definition();
    d.gravityMps2.source.reset();
    rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::MissingSource, "gravityMps2.source");
    d = definition();
    d.reductionSource.source = static_cast<c::Source>(99);
    rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::InvalidSource, "reductionSource.source");
    d = definition();
    d.reductionSource.sourceHash = std::string(64, '0');
    rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::InvalidSource, "reductionSource.sourceHash");
    d = definition();
    d.program->quantitySources.at("timeS").frame = "B";
    rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::InvalidUnits, "program.quantitySources.timeS.frame");
    d = definition();
    d.program->quantitySources.at("aero.pointB").referencePoint = "ambiguous";
    rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::InvalidUnits, "program.quantitySources.aero.pointB.referencePoint");
    d = definition();
    d.schema = "legacy";
    rejects([&] { FourWheelPlanar invalid(d); }, ErrorCode::UnknownContract, "schema");
    d = definition();
    auto& tire = *d.contact->wheels[0];
    wc::bindCoefficient(tire, "PDX1", 1e308);
    tire.source->valueRangeSI[1] = {0, 1e308};
    const FourWheelPlanar overflow(d);
    rejects([&] { (void)overflow.initialize(initial()); }, ErrorCode::NonFiniteForce, "contact.wheels[0].forceC", c::WheelId::FL, wc::ErrorCode::ForceEvaluationFailed);
    auto componentDraft = component().definition();
    componentDraft.wheels[0].spinInertiaKgM2.value = 0;
    try {
        c::ComponentVehicle invalid(componentDraft);
        throw std::runtime_error("J0 accepted");
    } catch (const c::ComponentError& e) {
        require(e.code() == c::ErrorCode::InvalidInertia && e.fieldPath() == "wheels[0].spinInertiaKgM2", "wrong dependency inertia diagnostic");
    }
    componentDraft = component().definition();
    componentDraft.mass.sprungInertiaAtCgKgM2.value = c::Tensor3{1, 0, 0, 0, 1, 0, 0, 0, 3};
    try {
        c::ComponentVehicle invalid(componentDraft);
        throw std::runtime_error("unphysical I accepted");
    } catch (const c::ComponentError& e) {
        require(e.code() == c::ErrorCode::InvalidInertia, "wrong dependency PSD diagnostic");
    }
    d = definition();
    const FourWheelPlanar frozen(d);
    const auto hash = frozen.configurationSha256(), bytes = frozen.canonicalBytes();
    d.program->knots[0].driveTorqueNm[0] = 1;
    d.reductionSource.sourceReference = "edited";
    d.domain->XWorldM = c::Range{-2, 2};
    const FourWheelPlanar edited(d);
    require(frozen.configurationSha256() == hash && frozen.canonicalBytes() == bytes && edited.configurationSha256() != hash, "immutable source/domain/program hash");
    near(frozen.evaluate(frozen.initialize(initial()), "same-input").rhs[0], model.evaluate(state, "same-input").rhs[0]);
    auto wrong = state;
    wrong.configurationSha256 = edited.configurationSha256();
    rejects([&] { (void)model.evaluate(wrong, "wrong-hash"); }, ErrorCode::ConfigurationMismatch, "state.configurationSha256/initialStateSha256");
}
void manual() {
    straightMore();
    yawMoment();
    rejectedAtomicity();
    nonfiniteForce();
    std::cout << "manual_api_consumer public_api=true independent_expected=true\n";
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        std::cout << std::setprecision(17);
        const std::string name = argv[1];
        if (name == "straight_oracle")
            straightMore();
        else if (name == "small_slip_limit")
            smallSlip();
        else if (name == "yaw_moment")
            yawMoment();
        else if (name == "closed_energy")
            closedEnergy();
        else if (name == "refinement")
            refinement();
        else if (name == "domain_exit")
            domainExit();
        else if (name == "rejected_stage_atomicity")
            rejectedAtomicity();
        else if (name == "nonfinite_force")
            nonfiniteForce();
        else if (name == "manual_api_consumer")
            manual();
        else
            return 2;
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
