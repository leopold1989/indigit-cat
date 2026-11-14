#include "vehicle/prototype_electrical.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/prototype_stage_ports.hpp"
#include <algorithm>
#include <cmath>
#include <sstream>

namespace vehicle::prototype {
namespace {
[[noreturn]] void fail(ElectricalErrorCode code, std::string path, std::string reason) {
    throw ElectricalError(code, std::move(path), std::move(reason));
}
void finite(double value, const char* path) {
    if (!std::isfinite(value))
        fail(ElectricalErrorCode::NonFinite, path, "finite SI value required");
}
void required(const std::string& value, const char* path) {
    if (value.empty())
        fail(ElectricalErrorCode::MissingMetadata, path, "required");
}
void axis(const std::vector<double>& values, const char* path) {
    if (values.size() < 2 || values.size() > 4096)
        fail(ElectricalErrorCode::InvalidDomain, path, "2..4096 points required");
    for (std::size_t i = 0; i < values.size(); ++i) {
        finite(values[i], path);
        if (i && !(values[i] > values[i - 1]))
            fail(ElectricalErrorCode::InvalidDomain, path, "strict input order required");
    }
}
std::size_t interval(const std::vector<double>& grid, double value, const char* path) {
    finite(value, path);
    if (value < grid.front() || value > grid.back())
        fail(ElectricalErrorCode::InvalidDomain, path, "outside closed axis");
    auto it = std::upper_bound(grid.begin(), grid.end(), value);
    return it == grid.end() ? grid.size() - 2 : static_cast<std::size_t>(it - grid.begin()) - 1;
}
double interpolate(const std::vector<double>& x, const std::vector<double>& y, double value, const char* path) {
    const auto i = interval(x, value, path);
    if (y[i] == y[i + 1] || value == x[i])
        return value == x[i + 1] ? y[i + 1] : y[i];
    if (value == x[i + 1])
        return y[i + 1];
    return y[i] + (value - x[i]) * (y[i + 1] - y[i]) / (x[i + 1] - x[i]);
}
void range(const component::Range& span, const char* path, bool positiveFloor) {
    finite(span.lo, path);
    finite(span.hi, path);
    if (span.lo > span.hi || (positiveFloor && !(span.lo > 0)))
        fail(ElectricalErrorCode::InvalidDomain, path, "invalid closed range");
}
void nonnegative(const component::Range& span, const char* path) {
    range(span, path, false);
    if (span.lo < 0)
        fail(ElectricalErrorCode::InvalidDomain, path, "negative limit");
}
void encodeCurve(PortEncoding& encoding, const AxisCurve& curve) {
    encoding.number(curve.x.size());
    for (double value : curve.x)
        encoding.number(value);
    encoding.number(curve.y.size());
    for (double value : curve.y)
        encoding.number(value);
}
void encodeRange(PortEncoding& encoding, const component::Range& span) {
    encoding.number(span.lo);
    encoding.number(span.hi);
}
double pieceIntegral(const AxisCurve& curve, double from, double to) {
    if (from == to)
        return 0;
    double sign = 1;
    if (to < from) {
        std::swap(from, to);
        sign = -1;
    }
    double sum = 0;
    double left = from;
    while (left < to) {
        const auto i = interval(curve.x, left, "battery.ocv");
        const double right = std::min(to, curve.x[i + 1]);
        const double y0 = interpolate(curve.x, curve.y, left, "battery.ocv");
        const double y1 = interpolate(curve.x, curve.y, right, "battery.ocv");
        sum += (right - left) * (y0 + y1) / 2;
        if (!(right > left))
            fail(ElectricalErrorCode::InvalidDomain, "battery.ocv", "integral did not advance");
        left = right;
    }
    return sign * sum;
}
} // namespace
std::string_view electricalErrorName(ElectricalErrorCode code) {
#define EE(name)                    \
    case ElectricalErrorCode::name: \
        return #name
    switch (code) {
        EE(MissingMetadata);
        EE(InvalidDomain);
        EE(NonFinite);
        EE(NoRealCurrentRoot);
        EE(SingularPowerBoundary);
        EE(VoltageDomain);
        EE(CurrentDomain);
        EE(PowerDomain);
        EE(SocDomain);
        EE(TemperatureDomain);
        EE(UnsupportedRegeneration);
        EE(UnsupportedTemperatureDependence);
        EE(UnsupportedVariation);
        EE(StageIdentityMismatch);
        EE(AtomicityFailure);
    }
#undef EE
    return "UnknownElectricalError";
}
ElectricalError::ElectricalError(ElectricalErrorCode code, std::string path, std::string reason, ElectricalInventory accepted, ElectricalInventory privatePrefix)
    : std::runtime_error(std::string(electricalErrorName(code)) + ":" + path + ":" + reason), code_(code), path_(std::move(path)), reason_(std::move(reason)), accepted_(accepted), privatePrefix_(privatePrefix) {}
double coulombsFromAmpereHours(double ampereHours) {
    finite(ampereHours, "battery.capacityAh");
    if (!(ampereHours > 0))
        fail(ElectricalErrorCode::InvalidDomain, "battery.capacityAh", "positive ampere-hours required");
    return ampereHours * 3600.;
}
BatteryModel::BatteryModel(BatteryDefinition definition)
    : definition_(std::move(definition)) {
    if (definition_.openCircuitDependsOnTemperature || definition_.capacityDependsOnTemperature)
        fail(ElectricalErrorCode::UnsupportedTemperatureDependence, "battery.temperature", "Voc(T) and Qcap(T) are unsupported");
    required(definition_.id, "battery.id");
    required(definition_.version, "battery.version");
    validatePortSource(definition_.source);
    finite(definition_.capacityC, "battery.capacityC");
    if (!(definition_.capacityC > 0))
        fail(ElectricalErrorCode::InvalidDomain, "battery.capacityC", "positive coulombs required");
    axis(definition_.openCircuitVoltageV.x, "battery.ocv.soc");
    if (definition_.openCircuitVoltageV.y.size() != definition_.openCircuitVoltageV.x.size())
        fail(ElectricalErrorCode::InvalidDomain, "battery.ocv", "soc/voltage shape");
    if (definition_.openCircuitVoltageV.x.front() < 0 || definition_.openCircuitVoltageV.x.back() > 1)
        fail(ElectricalErrorCode::SocDomain, "battery.ocv.soc", "SOC axis outside [0,1]");
    for (double voltage : definition_.openCircuitVoltageV.y) {
        finite(voltage, "battery.ocv");
        if (!(voltage > 0))
            fail(ElectricalErrorCode::VoltageDomain, "battery.ocv", "Voc must be positive");
    }
    axis(definition_.resistanceSoc, "battery.resistance.soc");
    axis(definition_.resistanceTemperatureK, "battery.resistance.temperature");
    const auto cells = definition_.resistanceSoc.size() * definition_.resistanceTemperatureK.size();
    if (definition_.resistanceOhm.size() != cells || cells > 1000000)
        fail(ElectricalErrorCode::InvalidDomain, "battery.resistance", "grid shape");
    for (double resistance : definition_.resistanceOhm) {
        finite(resistance, "battery.resistance");
        if (resistance < 0)
            fail(ElectricalErrorCode::InvalidDomain, "battery.resistance", "negative resistance");
    }
    nonnegative(definition_.soc, "battery.soc");
    if (definition_.soc.lo < 0 || definition_.soc.hi > 1)
        fail(ElectricalErrorCode::SocDomain, "battery.soc", "outside [0,1]");
    if (definition_.soc.lo < definition_.openCircuitVoltageV.x.front() || definition_.soc.hi > definition_.openCircuitVoltageV.x.back())
        fail(ElectricalErrorCode::SocDomain, "battery.soc", "OCV axis does not cover SOC domain");
    if (definition_.soc.lo < definition_.resistanceSoc.front() || definition_.soc.hi > definition_.resistanceSoc.back())
        fail(ElectricalErrorCode::SocDomain, "battery.soc", "resistance axis does not cover SOC domain");
    range(definition_.temperatureK, "battery.temperature", false);
    if (definition_.temperatureK.lo < definition_.resistanceTemperatureK.front() || definition_.temperatureK.hi > definition_.resistanceTemperatureK.back())
        fail(ElectricalErrorCode::TemperatureDomain, "battery.temperature", "resistance axis does not cover temperature domain");
    range(definition_.terminalVoltageV, "battery.voltage", true);
    nonnegative(definition_.dischargeCurrentA, "battery.dischargeCurrent");
    nonnegative(definition_.chargeCurrentA, "battery.chargeCurrent");
    nonnegative(definition_.dischargePowerW, "battery.dischargePower");
    nonnegative(definition_.chargeAcceptancePowerW, "battery.chargeAcceptance");
    finite(definition_.socReference, "battery.socReference");
    if (definition_.socReference < definition_.openCircuitVoltageV.x.front() || definition_.socReference > definition_.openCircuitVoltageV.x.back())
        fail(ElectricalErrorCode::SocDomain, "battery.socReference", "outside OCV axis");
    PortEncoding encoding;
    encoding.text(electricalContract);
    encoding.text(definition_.id);
    encoding.text(definition_.version);
    encoding.source(definition_.source);
    encoding.number(definition_.capacityC);
    encodeCurve(encoding, definition_.openCircuitVoltageV);
    encoding.number(definition_.resistanceSoc.size());
    for (double value : definition_.resistanceSoc)
        encoding.number(value);
    encoding.number(definition_.resistanceTemperatureK.size());
    for (double value : definition_.resistanceTemperatureK)
        encoding.number(value);
    encoding.number(definition_.resistanceOhm.size());
    for (double value : definition_.resistanceOhm)
        encoding.number(value);
    encodeRange(encoding, definition_.soc);
    encodeRange(encoding, definition_.temperatureK);
    encodeRange(encoding, definition_.terminalVoltageV);
    encodeRange(encoding, definition_.dischargeCurrentA);
    encodeRange(encoding, definition_.chargeCurrentA);
    encodeRange(encoding, definition_.dischargePowerW);
    encodeRange(encoding, definition_.chargeAcceptancePowerW);
    encoding.number(definition_.socReference);
    encoding.number(definition_.openCircuitDependsOnTemperature);
    encoding.number(definition_.capacityDependsOnTemperature);
    canonical_ = encoding.bytes;
    hash_ = common::sha256(canonical_);
}
double BatteryModel::openCircuitVoltage(double soc) const {
    return interpolate(definition_.openCircuitVoltageV.x, definition_.openCircuitVoltageV.y, soc, "battery.ocv");
}
double BatteryModel::resistance(double soc, double temperatureK) const {
    const auto& socAxis = definition_.resistanceSoc;
    const auto& temperatureAxis = definition_.resistanceTemperatureK;
    const auto s = interval(socAxis, soc, "battery.resistance.soc");
    const auto t = interval(temperatureAxis, temperatureK, "battery.resistance.temperature");
    const auto at = [&](std::size_t temperature, std::size_t state) {
        return definition_.resistanceOhm[temperature * socAxis.size() + state];
    };
    const double r00 = at(t, s), r10 = at(t, s + 1), r01 = at(t + 1, s), r11 = at(t + 1, s + 1);
    if (r00 == r10 && r00 == r01 && r00 == r11)
        return r00;
    const double socWeight = (soc - socAxis[s]) / (socAxis[s + 1] - socAxis[s]);
    const double temperatureWeight = (temperatureK - temperatureAxis[t]) / (temperatureAxis[t + 1] - temperatureAxis[t]);
    const double low = r00 + (r10 - r00) * socWeight;
    const double high = r01 + (r11 - r01) * socWeight;
    return low + (high - low) * temperatureWeight;
}
double BatteryModel::storedEnergyJ(double soc) const {
    finite(soc, "battery.storedEnergy");
    return definition_.capacityC * pieceIntegral(definition_.openCircuitVoltageV, definition_.socReference, soc);
}
CurrentSolution BatteryModel::solveCurrent(double soc, double temperatureK, double dcPowerW) const {
    finite(soc, "battery.soc");
    finite(temperatureK, "battery.temperature");
    finite(dcPowerW, "battery.dcPower");
    if (soc < definition_.soc.lo || soc > definition_.soc.hi)
        fail(ElectricalErrorCode::SocDomain, "battery.soc", "outside declared SOC domain");
    if (temperatureK < definition_.temperatureK.lo || temperatureK > definition_.temperatureK.hi)
        fail(ElectricalErrorCode::TemperatureDomain, "battery.temperature", "outside declared temperature domain");
    const double magnitude = std::abs(dcPowerW);
    if (dcPowerW > 0 && (dcPowerW < definition_.dischargePowerW.lo || dcPowerW > definition_.dischargePowerW.hi))
        fail(ElectricalErrorCode::PowerDomain, "battery.dischargePower", "requested discharge power is outside the declared limit");
    if (dcPowerW < 0 && (magnitude < definition_.chargeAcceptancePowerW.lo || magnitude > definition_.chargeAcceptancePowerW.hi))
        fail(ElectricalErrorCode::PowerDomain, "battery.chargeAcceptance", "requested charge power is outside the declared acceptance");
    const double voc = openCircuitVoltage(soc);
    const double resistance = this->resistance(soc, temperatureK);
    CurrentSolution solution;
    solution.openCircuitVoltageV = voc;
    solution.resistanceOhm = resistance;
    solution.dcPowerW = dcPowerW;
    if (resistance == 0) {
        solution.discriminant = voc * voc;
        solution.currentA = dcPowerW / voc;
    } else {
        solution.discriminant = voc * voc - 4 * resistance * dcPowerW;
        if (solution.discriminant < 0)
            fail(ElectricalErrorCode::NoRealCurrentRoot, "battery.current", "discriminant has no real current root");
        solution.singularBoundary = solution.discriminant == 0;
        // Low-current branch continuous at P=0. The collapsed root is not an operating point.
        solution.currentA = 2 * dcPowerW / (voc + std::sqrt(solution.discriminant));
    }
    solution.terminalVoltageV = voc - solution.currentA * resistance;
    solution.ohmicLossW = solution.currentA * solution.currentA * resistance;
    solution.storedPowerW = voc * solution.currentA;
    if (!(solution.terminalVoltageV > 0) || solution.terminalVoltageV < definition_.terminalVoltageV.lo || solution.terminalVoltageV > definition_.terminalVoltageV.hi)
        fail(ElectricalErrorCode::VoltageDomain, "battery.voltage", "terminal voltage outside declared domain");
    if (solution.currentA >= 0) {
        if (solution.currentA < definition_.dischargeCurrentA.lo || solution.currentA > definition_.dischargeCurrentA.hi)
            fail(ElectricalErrorCode::CurrentDomain, "battery.dischargeCurrent", "discharge current outside declared limit");
    } else if (-solution.currentA < definition_.chargeCurrentA.lo || -solution.currentA > definition_.chargeCurrentA.hi) {
        fail(ElectricalErrorCode::CurrentDomain, "battery.chargeCurrent", "charge current outside declared limit");
    }
    return solution;
}
CurrentSensitivityBounds BatteryModel::sensitivityBounds(const CurrentSolution& root) const {
    if (!(root.discriminant > 0))
        fail(ElectricalErrorCode::SingularPowerBoundary, "battery.current", "smooth low-current branch required");
    const auto& d = definition_;
    double voltageSlope = 0;
    for (std::size_t i = 1; i < d.openCircuitVoltageV.x.size(); ++i)
        voltageSlope = std::max(voltageSlope, std::abs((d.openCircuitVoltageV.y[i] - d.openCircuitVoltageV.y[i - 1]) /
                                                       (d.openCircuitVoltageV.x[i] - d.openCircuitVoltageV.x[i - 1])));
    CurrentSensitivityBounds bounds;
    const auto n = d.resistanceSoc.size();
    for (std::size_t t = 0; t < d.resistanceTemperatureK.size(); ++t)
        for (std::size_t s = 0; s < n; ++s) {
            if (s)
                bounds.resistancePerSoc = std::max(bounds.resistancePerSoc,
                                                   std::abs((d.resistanceOhm[t * n + s] - d.resistanceOhm[t * n + s - 1]) / (d.resistanceSoc[s] - d.resistanceSoc[s - 1])));
            if (t)
                bounds.resistancePerK = std::max(bounds.resistancePerK,
                                                 std::abs((d.resistanceOhm[t * n + s] - d.resistanceOhm[(t - 1) * n + s]) / (d.resistanceTemperatureK[t] - d.resistanceTemperatureK[t - 1])));
        }
    // Bounds cover both one-sided slopes at every piecewise-linear grid join.
    bounds.currentPerW = 1 / std::sqrt(root.discriminant);
    bounds.currentPerSoc = (std::abs(root.currentA) * voltageSlope + root.currentA * root.currentA * bounds.resistancePerSoc) * bounds.currentPerW;
    bounds.currentPerK = root.currentA * root.currentA * bounds.resistancePerK * bounds.currentPerW;
    return bounds;
}
ElectricalInventory BatteryModel::integrateConstantPower(const ElectricalInventory& accepted, double temperatureK, double dcPowerW, double durationS) const {
    finite(durationS, "battery.duration");
    if (!(durationS > 0))
        fail(ElectricalErrorCode::InvalidDomain, "battery.duration", "positive duration required");
    for (double value : {accepted.timeS, accepted.soc, accepted.chargeOutC, accepted.dcNetJ, accepted.dcDrawJ, accepted.dcReturnJ, accepted.ohmicLossJ})
        finite(value, "battery.inventory");
    const auto root = solveCurrent(accepted.soc, temperatureK, dcPowerW);
    if (root.singularBoundary)
        fail(ElectricalErrorCode::SingularPowerBoundary, "battery.current", "maximum-power boundary is not a smooth interior step");
    const double soc = accepted.soc - root.currentA * durationS / definition_.capacityC;
    if (soc < definition_.soc.lo || soc > definition_.soc.hi)
        fail(ElectricalErrorCode::SocDomain, "battery.soc", "step would leave the SOC domain; refusing to clamp");
    const double lo = std::min(accepted.soc, soc), hi = std::max(accepted.soc, soc);
    for (double knot : definition_.openCircuitVoltageV.x) {
        if (knot >= lo && knot <= hi && openCircuitVoltage(knot) != root.openCircuitVoltageV)
            fail(ElectricalErrorCode::UnsupportedVariation, "battery.ocv", "constant-power step would cross a changing OCV; refusing endpoint rectangle");
    }
    for (double knot : definition_.resistanceSoc) {
        if (knot >= lo && knot <= hi && resistance(knot, temperatureK) != root.resistanceOhm)
            fail(ElectricalErrorCode::UnsupportedVariation, "battery.resistance", "constant-power step would cross a changing resistance; refusing endpoint rectangle");
    }
    if (openCircuitVoltage(soc) != root.openCircuitVoltageV || resistance(soc, temperatureK) != root.resistanceOhm)
        fail(ElectricalErrorCode::UnsupportedVariation, "battery.current", "endpoint electrical state changed");
    ElectricalInventory next = accepted;
    next.timeS += durationS;
    next.soc = soc;
    next.chargeOutC += root.currentA * durationS;
    next.dcNetJ += dcPowerW * durationS;
    if (dcPowerW > 0)
        next.dcDrawJ += dcPowerW * durationS;
    else
        next.dcReturnJ += -dcPowerW * durationS;
    next.ohmicLossJ += root.ohmicLossW * durationS;
    return next;
}
RegenResult BatteryModel::applyRegeneration(const ElectricalInventory& accepted, double temperatureK, double durationS, const RegenCommand& command) const {
    finite(temperatureK, "battery.temperature");
    finite(durationS, "battery.duration");
    finite(command.requestedAbsorptionPowerW, "battery.absorption");
    finite(command.batteryPortPowerW, "battery.regenPower");
    if (!(durationS > 0))
        fail(ElectricalErrorCode::InvalidDomain, "battery.duration", "positive duration required");
    if (command.requestedAbsorptionPowerW < 0)
        fail(ElectricalErrorCode::InvalidDomain, "battery.absorption", "mechanical absorption must be nonnegative");
    std::optional<ElectricalError> blocked;
    CurrentSolution root;
    const bool electricalAttempt = command.batteryPortPowerW < 0;
    if (command.negativeTorqueMapAdmitted && electricalAttempt) {
        try {
            root = solveCurrent(accepted.soc, temperatureK, command.batteryPortPowerW);
            const double soc = accepted.soc - root.currentA * durationS / definition_.capacityC;
            if (root.singularBoundary)
                blocked = ElectricalError(ElectricalErrorCode::UnsupportedRegeneration, "battery.regen", "singular charge boundary is not admitted regeneration");
            else if (soc < definition_.soc.lo || soc > definition_.soc.hi)
                blocked = ElectricalError(ElectricalErrorCode::UnsupportedRegeneration, "battery.regen", "soc domain does not admit this recharge");
        } catch (const ElectricalError& error) {
            blocked = ElectricalError(ElectricalErrorCode::UnsupportedRegeneration, "battery.regen", error.reason());
        }
    } else {
        blocked = ElectricalError(ElectricalErrorCode::UnsupportedRegeneration, "battery.regen", command.negativeTorqueMapAdmitted ? "battery port power is not a charge request" : "negative torque map is not admitted");
    }
    if (!blocked) {
        RegenResult result;
        try {
            result.inventory = integrateConstantPower(accepted, temperatureK, command.batteryPortPowerW, durationS);
        } catch (const ElectricalError& error) {
            throw ElectricalError(error.code(), error.path(), error.reason(), accepted, accepted);
        }
        result.electricalRecoveryJ = -command.batteryPortPowerW * durationS;
        result.mechanicalBrakeJ = command.requestedAbsorptionPowerW * durationS - result.electricalRecoveryJ;
        if (result.mechanicalBrakeJ < 0)
            fail(ElectricalErrorCode::InvalidDomain, "battery.regen", "DC return exceeds requested mechanical absorption");
        result.admitted = true;
        result.root = root;
        return result;
    }
    if (command.regenDisabled && command.frictionBrakeSufficient && !command.regenRequired) {
        RegenResult result;
        result.inventory = accepted;
        result.inventory.timeS += durationS;
        result.mechanicalBrakeJ = command.requestedAbsorptionPowerW * durationS;
        result.recoveryCapabilityMissing = true;
        return result;
    }
    throw ElectricalError(blocked->code(), blocked->path(), blocked->reason(), accepted, accepted);
}
ElectricalInventory BatteryModel::commit(const ElectricalInventory& accepted, const std::vector<ElectricalInterval>& intervals) const {
    if (intervals.empty() || intervals.size() > 64)
        fail(ElectricalErrorCode::InvalidDomain, "battery.commit", "1..64 intervals required");
    ElectricalInventory privateState = accepted;
    for (const auto& interval : intervals) {
        try {
            if (interval.regen) {
                if (interval.regen->batteryPortPowerW != interval.dcPowerW)
                    fail(ElectricalErrorCode::StageIdentityMismatch, "battery.interval", "regen power disagrees with the interval power");
                privateState = applyRegeneration(privateState, interval.temperatureK, interval.durationS, *interval.regen).inventory;
            } else {
                if (interval.dcPowerW < 0)
                    fail(ElectricalErrorCode::UnsupportedRegeneration, "battery.interval", "unmapped negative dc return");
                privateState = integrateConstantPower(privateState, interval.temperatureK, interval.dcPowerW, interval.durationS);
            }
        } catch (const ElectricalError& error) {
            throw ElectricalError(error.code(), error.path(), error.reason(), accepted, privateState);
        }
    }
    return privateState;
}
} // namespace vehicle::prototype
