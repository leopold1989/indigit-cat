#include "vehicle/prototype_powertrain.hpp"
#include "vehicle/component_suspension.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <set>

namespace vehicle::prototype {
namespace {
[[noreturn]] void fail(StagePortErrorCode c, std::string p, std::string r) {
    throw StagePortError(c, std::move(p), std::move(r));
}
void finite(double v) {
    if (!std::isfinite(v))
        fail(StagePortErrorCode::NonFinite, "powertrain", "finite SI value required");
}
void axis(const std::vector<double>& a) {
    if (a.size() < 2 || a.size() > 4096)
        fail(StagePortErrorCode::InvalidAxes, "map.axis", "2..4096 points required");
    for (std::size_t i = 0; i < a.size(); ++i) {
        finite(a[i]);
        if (i && !(a[i] > a[i - 1]))
            fail(StagePortErrorCode::InvalidAxes, "map.axis", "strict input order required");
    }
}
std::size_t interval(const std::vector<double>& a, double v) {
    finite(v);
    if (v < a.front() || v > a.back())
        fail(StagePortErrorCode::OutOfMap, "map.axis", "outside closed map domain");
    auto it = std::upper_bound(a.begin(), a.end(), v);
    return it == a.end() ? a.size() - 2 : static_cast<std::size_t>(it - a.begin()) - 1;
}
std::array<double, 2> line(const std::vector<double>& x, const std::vector<double>& y, double v) {
    auto i = interval(x, v);
    double slope = (y[i + 1] - y[i]) / (x[i + 1] - x[i]);
    double value = v == x[i] ? y[i] : v == x[i + 1] ? y[i + 1]
                                                    : y[i] + (v - x[i]) * slope;
    return {value, slope};
}
void envelope(const MapEnvelope& e, bool positive) {
    axis(e.speedRadS);
    if (e.speedRadS.front() < 0 || e.torqueNm.size() != e.speedRadS.size())
        fail(StagePortErrorCode::Shape, "map.envelope", "speed/torque shape");
    for (double t : e.torqueNm) {
        finite(t);
        if (positive ? t < 0 : t > 0)
            fail(StagePortErrorCode::InvalidDomain, "map.envelope", "torque sign");
    }
}
void curve(const PortTimeCurve& c) {
    axis(c.timeS);
    if (c.values.size() != c.timeS.size())
        fail(StagePortErrorCode::Shape, "command.curve", "time/value shape");
    for (double v : c.values)
        finite(v);
}
void encodeVector(PortEncoding& e, const std::vector<double>& a) {
    e.number(a.size());
    for (double v : a)
        e.number(v);
}
void encodeEnvelope(PortEncoding& e, const MapEnvelope& a) {
    encodeVector(e, a.speedRadS);
    encodeVector(e, a.torqueNm);
}
PortScalar scale(PortScalar a, double b) {
    a.value *= b;
    a.timeDerivative *= b;
    for (double& x : a.stateGradient)
        x *= b;
    return a;
}
PortScalar add(PortScalar a, const PortScalar& b) {
    a.value += b.value;
    a.timeDerivative += b.timeDerivative;
    for (std::size_t i = 0; i < 28; ++i)
        a.stateGradient[i] += b.stateGradient[i];
    return a;
}
PortScalar multiply(const PortScalar& a, const PortScalar& b) {
    PortScalar r;
    r.value = a.value * b.value;
    r.timeDerivative = a.timeDerivative * b.value + a.value * b.timeDerivative;
    for (std::size_t i = 0; i < 28; ++i)
        r.stateGradient[i] = a.stateGradient[i] * b.value + a.value * b.stateGradient[i];
    return r;
}
void fixedCondition(const std::optional<double>& required, const std::optional<double>& actual, bool voltage) {
    if (!required) {
        if (actual)
            fail(StagePortErrorCode::ConditionMismatch, "map.condition", "undeclared condition");
        return;
    }
    if (!actual)
        fail(voltage ? StagePortErrorCode::UnknownVoltage : StagePortErrorCode::ConditionMismatch, "map.condition", "required fixed condition missing");
    finite(*actual);
    if (*actual != *required)
        fail(StagePortErrorCode::ConditionMismatch, "map.condition", "unsupported fixed condition");
}
} // namespace
PowerMap::PowerMap(PowerMapDefinition d)
    : definition_(std::move(d)) {
    const auto& m = definition_;
    validatePortSource(m.source);
    if (m.id.empty() || m.version.empty() || m.sourceBytes.empty() || m.sourceBytes.size() > 4194304)
        fail(StagePortErrorCode::MissingMetadata, "map.identity", "bounded source/id/version required");
    if (common::sha256(m.sourceBytes) != m.source.sourceHash)
        fail(StagePortErrorCode::SourceIdentityMismatch, "map.sourceBytes", "source hash mismatch");
    std::string unit;
    switch (m.kind) {
    case PowerMapKind::IceFuelRate:
        unit = "rad/s;N*m;kg/s";
        break;
    case PowerMapKind::EduDcPower:
        unit = "rad/s;N*m;W";
        if (!m.fixedVoltageV)
            fail(StagePortErrorCode::UnknownVoltage, "map.fixedVoltageV", "required");
        break;
    default:
        fail(StagePortErrorCode::UnsupportedMode, "map.kind", "unknown");
    }
    if (m.source.siUnits != unit || m.source.frame != "shaft-relative" || m.source.referencePoint != m.port.stationId)
        fail(StagePortErrorCode::InvalidUnits, "map.source", "SI shaft station required");
    if (m.port.stationId.empty() || m.port.housingId.empty() || m.port.positiveAxisDefinition.empty() || m.port.torqueMeaning.empty() || m.port.speedReference != "relative_to_named_housing")
        fail(StagePortErrorCode::MissingMetadata, "map.port", "complete relative shaft semantics required");
    axis(m.speedAxisRadS);
    axis(m.torqueAxisNm);
    if (m.speedAxisRadS.front() < 0 || (m.kind == PowerMapKind::IceFuelRate && m.speedAxisRadS.front() == 0))
        fail(StagePortErrorCode::InvalidDomain, "map.speed", "positive ICE/forward EDU speed domain");
    const auto nx = m.speedAxisRadS.size(), ny = m.torqueAxisNm.size();
    if (nx * ny > 1000000 || m.values.size() != nx * ny || m.validCells.size() != (nx - 1) * (ny - 1))
        fail(StagePortErrorCode::Shape, "map.values", "explicit speed-major nodes/cell mask required");
    envelope(m.positiveLimit, true);
    if (m.negativeLimit)
        envelope(*m.negativeLimit, false);
    for (const auto& v : {m.fixedVoltageV, m.fixedTemperatureK})
        if (v) {
            finite(*v);
            if (*v <= 0)
                fail(StagePortErrorCode::InvalidDomain, "map.condition", "positive SI condition");
        }
    if (m.efficiencyNormalization != 1)
        fail(StagePortErrorCode::UnsupportedNormalization, "map.efficiencyNormalization", "no extra efficiency factor");
    if (m.includedGearRatio) {
        finite(*m.includedGearRatio);
        if (*m.includedGearRatio <= 0)
            fail(StagePortErrorCode::InvalidDomain, "map.includedGearRatio", "positive");
    }
    std::set<std::string> losses;
    for (const auto& id : m.includedLossIds)
        if (id.empty() || !losses.insert(id).second)
            fail(StagePortErrorCode::DuplicateLoss, "map.lossIds", "empty/duplicate");
    if (m.kind == PowerMapKind::EduDcPower && losses.empty())
        fail(StagePortErrorCode::MissingMetadata, "map.lossIds", "DC loss coverage required");
    if (m.source.valueRangeSI.size() != 3)
        fail(StagePortErrorCode::InvalidDomain, "map.source.ranges", "speed/torque/value ranges required");
    for (double v : m.speedAxisRadS)
        if (v < m.source.valueRangeSI[0].lo || v > m.source.valueRangeSI[0].hi)
            fail(StagePortErrorCode::InvalidDomain, "map.source.speed", "outside declared source range");
    for (double v : m.torqueAxisNm)
        if (v < m.source.valueRangeSI[1].lo || v > m.source.valueRangeSI[1].hi)
            fail(StagePortErrorCode::InvalidDomain, "map.source.torque", "outside declared source range");
    for (std::size_t i = 0; i < nx; ++i)
        for (std::size_t j = 0; j < ny; ++j)
            if (m.values[i * ny + j]) {
                double v = *m.values[i * ny + j];
                finite(v);
                if (v < m.source.valueRangeSI[2].lo || v > m.source.valueRangeSI[2].hi)
                    fail(StagePortErrorCode::InvalidDomain, "map.source.value", "outside declared source range");
                if (m.kind == PowerMapKind::IceFuelRate ? v < 0 : v - m.speedAxisRadS[i] * m.torqueAxisNm[j] < -1e-10)
                    fail(StagePortErrorCode::NonPassiveMap, "map.node", "negative fuel/loss");
            }
    if (m.idleReference) {
        if (m.kind != PowerMapKind::IceFuelRate)
            fail(StagePortErrorCode::UnsupportedMode, "map.idle", "ICE only");
        auto r = evaluate({(*m.idleReference)[0], (*m.idleReference)[1], m.fixedVoltageV, m.fixedTemperatureK, SourceMode::Lookup});
        if (r.value != (*m.idleReference)[2])
            fail(StagePortErrorCode::InvalidDomain, "map.idle", "reference must match explicit map point");
    }
    PortEncoding e;
    e.text(powerMapContract);
    e.text(m.id);
    e.text(m.version);
    e.number(static_cast<int>(m.kind));
    e.source(m.source);
    for (const auto* p : {&m.port.stationId, &m.port.housingId, &m.port.positiveAxisDefinition, &m.port.speedReference, &m.port.torqueMeaning})
        e.text(*p);
    encodeVector(e, m.speedAxisRadS);
    encodeVector(e, m.torqueAxisNm);
    e.number(m.values.size());
    for (const auto& v : m.values) {
        e.number(v.has_value());
        if (v)
            e.number(*v);
    }
    e.number(m.validCells.size());
    for (bool b : m.validCells)
        e.number(b);
    encodeEnvelope(e, m.positiveLimit);
    e.number(m.negativeLimit.has_value());
    if (m.negativeLimit)
        encodeEnvelope(e, *m.negativeLimit);
    for (const auto& v : {m.fixedVoltageV, m.fixedTemperatureK, m.includedGearRatio}) {
        e.number(v.has_value());
        if (v)
            e.number(*v);
    }
    e.number(m.efficiencyNormalization);
    e.number(m.includedLossIds.size());
    for (const auto& id : m.includedLossIds)
        e.text(id);
    e.number(m.idleReference.has_value());
    if (m.idleReference)
        for (double v : *m.idleReference)
            e.number(v);
    canonical_ = std::move(e.bytes);
    hash_ = common::sha256(canonical_);
}
PowerMapSample PowerMap::evaluate(const PowerMapQuery& q) const {
    const auto& m = definition_;
    finite(q.speedRadS);
    finite(q.torqueNm);
    switch (q.mode) {
    case SourceMode::Lookup:
        break;
    case SourceMode::IdleReference:
        if (!m.idleReference || q.speedRadS != (*m.idleReference)[0] || q.torqueNm != (*m.idleReference)[1])
            fail(StagePortErrorCode::MissingIdleMap, "map.idle", "only the declared reference is available");
        break;
    case SourceMode::DecoupledIdle:
        fail(StagePortErrorCode::MissingIdleMap, "map.idle", "accessory idle curve missing");
    case SourceMode::Dfco:
    case SourceMode::Stopped:
        fail(StagePortErrorCode::UnsupportedMode, "map.mode", "no DFCO/stop control or fuel rule");
    default:
        fail(StagePortErrorCode::UnsupportedMode, "map.mode", "unknown");
    }
    fixedCondition(m.fixedVoltageV, q.voltageV, true);
    fixedCondition(m.fixedTemperatureK, q.temperatureK, false);
    if (q.torqueNm < 0 && !m.negativeLimit)
        fail(StagePortErrorCode::MissingNegativeTorqueMap, "map.negativeLimit", "negative domain unavailable");
    auto i = interval(m.speedAxisRadS, q.speedRadS), j = interval(m.torqueAxisNm, q.torqueNm);
    if (q.torqueNm > line(m.positiveLimit.speedRadS, m.positiveLimit.torqueNm, q.speedRadS)[0])
        fail(StagePortErrorCode::OutOfMap, "map.positiveLimit", "torque envelope");
    if (q.torqueNm < 0 && q.torqueNm < line(m.negativeLimit->speedRadS, m.negativeLimit->torqueNm, q.speedRadS)[0])
        fail(StagePortErrorCode::OutOfMap, "map.negativeLimit", "torque envelope");
    double dx = m.speedAxisRadS[i + 1] - m.speedAxisRadS[i], dy = m.torqueAxisNm[j + 1] - m.torqueAxisNm[j];
    double u = (q.speedRadS - m.speedAxisRadS[i]) / dx, v = (q.torqueNm - m.torqueAxisNm[j]) / dy;
    std::array<double, 4> weights{(1 - u) * (1 - v), (1 - u) * v, u * (1 - v), u * v};
    const auto ny = m.torqueAxisNm.size();
    std::array<std::optional<double>, 4> nodes{m.values[i * ny + j], m.values[i * ny + j + 1], m.values[(i + 1) * ny + j], m.values[(i + 1) * ny + j + 1]};
    bool interior = u > 0 && u < 1 && v > 0 && v < 1;
    if (interior && !m.validCells[i * (ny - 1) + j])
        fail(StagePortErrorCode::MissingCell, "map.cell", "interior cell not admitted");
    double value = 0;
    for (std::size_t k = 0; k < 4; ++k)
        if (weights[k] != 0) {
            if (!nodes[k])
                fail(StagePortErrorCode::MissingCell, "map.node", "required edge/interior node missing");
            value += weights[k] * *nodes[k];
        }
    std::optional<std::array<double, 2>> gradient;
    if (m.validCells[i * (ny - 1) + j] && std::all_of(nodes.begin(), nodes.end(), [](const auto& n) { return n.has_value(); }))
        gradient = std::array<double, 2>{((1 - v) * (*nodes[2] - *nodes[0]) + v * (*nodes[3] - *nodes[1])) / dx, ((1 - u) * (*nodes[1] - *nodes[0]) + u * (*nodes[3] - *nodes[2])) / dy};
    finite(value);
    if (m.kind == PowerMapKind::EduDcPower && value - q.speedRadS * q.torqueNm < -1e-10)
        fail(StagePortErrorCode::NonPassiveMap, "map.loss", "nonpassive interpolation");
    std::optional<double> efficiency;
    if (m.kind == PowerMapKind::EduDcPower) {
        double mechanical = q.speedRadS * q.torqueNm;
        if (mechanical > 0 && value > 0)
            efficiency = mechanical / value;
        else if (mechanical < 0 && value < 0)
            efficiency = value / mechanical;
    }
    return {value, gradient, efficiency};
}
PowertrainStagePort::PowertrainStagePort(PowertrainDefinition d)
    : definition_(std::move(d)) {
    auto& p = definition_;
    validatePortSource(p.source);
    if (!p.map || p.id.empty() || p.version.empty())
        fail(StagePortErrorCode::MissingMetadata, "powertrain.identity", "map/id/version required");
    p.map = std::make_shared<const PowerMap>(*p.map);
    const auto& m = p.map->definition();
    if (p.source.applicableIdentity != m.source.applicableIdentity || p.source.siUnits != "1")
        fail(StagePortErrorCode::SourceIdentityMismatch, "powertrain.source", "request/transform identity and dimensionless contract required");
    const auto& tr = p.transmission;
    finite(tr.ratio);
    finite(tr.forwardEfficiency);
    if (tr.topologyVersion != "equivalent-massless-fixed-share-1" || tr.ratio <= 0 || !(tr.forwardEfficiency > 0 && tr.forwardEfficiency <= 1))
        fail(StagePortErrorCode::UnsupportedShaftTopology, "transmission", "explicit ratio/forward efficiency/equivalent topology required");
    double shares = 0;
    for (double w : tr.wheelShares) {
        finite(w);
        if (w < 0)
            fail(StagePortErrorCode::InvalidDomain, "transmission.shares", "nonnegative");
        shares += w;
    }
    if (std::abs(shares - 1) > 1e-10)
        fail(StagePortErrorCode::InvalidDomain, "transmission.shares", "sum must equal one");
    if (m.includedGearRatio && (tr.ratio != *m.includedGearRatio || tr.forwardEfficiency != 1 || tr.lossId))
        fail(StagePortErrorCode::DuplicateLoss, "transmission.includedGear", "map already covers this gear; coordinate ratio only");
    if (tr.forwardEfficiency < 1 && !tr.lossId)
        fail(StagePortErrorCode::MissingMetadata, "transmission.lossId", "independent gear loss owner required");
    if (tr.lossId && (tr.lossId->empty() || std::find(m.includedLossIds.begin(), m.includedLossIds.end(), *tr.lossId) != m.includedLossIds.end()))
        fail(StagePortErrorCode::DuplicateLoss, "transmission.lossId", "duplicate/empty loss");
    curve(p.requestedTorqueNm);
    finite(p.speedGainNmPerRadS);
    finite(p.referenceSpeedRadS);
    finite(p.sourceLossMultiplier);
    if (!(p.sourceLossMultiplier > 0 && p.sourceLossMultiplier <= 2) || (m.kind == PowerMapKind::IceFuelRate && p.sourceLossMultiplier != 1))
        fail(StagePortErrorCode::UnsupportedNormalization, "source.lossMultiplier", "explicit EDU loss intervention only");
    descriptor_ = {p.id, p.version, StagePortRole::WheelDrive, p.source, {p.requestedTorqueNm.timeS.front(), p.requestedTorqueNm.timeS.back()}, {}, {}, {}, {}, m.includedLossIds};
    for (std::size_t i = 0; i < 4; ++i)
        descriptor_.drivenWheels[i] = tr.wheelShares[i] > 0;
    if (tr.lossId)
        descriptor_.lossIds.push_back(*tr.lossId);
    PortEncoding e;
    e.text("powertrain-relative-stage-port-1");
    e.text(p.id);
    e.text(p.version);
    e.source(p.source);
    e.text(p.map->canonicalBytes());
    e.text(tr.topologyVersion);
    e.number(tr.ratio);
    e.number(tr.forwardEfficiency);
    for (double w : tr.wheelShares)
        e.number(w);
    e.number(tr.lossId.has_value());
    if (tr.lossId)
        e.text(*tr.lossId);
    const auto encodeCurve = [&](const PortTimeCurve& c) { curve(c); if (c.timeS.front() != descriptor_.timeS.lo || c.timeS.back() != descriptor_.timeS.hi) fail(StagePortErrorCode::InvalidDomain, "command.timeS", "all input curves share the declared stage interval"); encodeVector(e, c.timeS); encodeVector(e, c.values); for (std::size_t i = 1; i + 1 < c.timeS.size(); ++i) descriptor_.timeBreakpoints.push_back(c.timeS[i]); };
    encodeCurve(p.requestedTorqueNm);
    e.number(p.speedGainNmPerRadS);
    e.number(p.referenceSpeedRadS);
    e.number(p.sourceLossMultiplier);
    for (const auto* c : {&p.voltageV, &p.temperatureK}) {
        e.number(c->has_value());
        if (*c)
            encodeCurve(**c);
    }
    std::sort(descriptor_.timeBreakpoints.begin(), descriptor_.timeBreakpoints.end());
    descriptor_.timeBreakpoints.erase(std::unique(descriptor_.timeBreakpoints.begin(), descriptor_.timeBreakpoints.end()), descriptor_.timeBreakpoints.end());
    if (m.fixedVoltageV && !p.voltageV)
        fail(StagePortErrorCode::UnknownVoltage, "powertrain.voltage", "missing");
    if (m.fixedTemperatureK && !p.temperatureK)
        fail(StagePortErrorCode::ConditionMismatch, "powertrain.temperature", "missing");
    e.number(static_cast<int>(p.mode));
    e.number(p.allowDcReturn);
    e.number(p.dcBoundaryPowerW.has_value());
    if (m.kind == PowerMapKind::EduDcPower && !p.dcBoundaryPowerW)
        fail(StagePortErrorCode::MissingMetadata, "powertrain.dcBoundary", "external DC source/sink domain required");
    if (p.dcBoundaryPowerW) {
        finite(p.dcBoundaryPowerW->lo);
        finite(p.dcBoundaryPowerW->hi);
        if (p.dcBoundaryPowerW->lo > p.dcBoundaryPowerW->hi)
            fail(StagePortErrorCode::InvalidDomain, "powertrain.dcBoundary", "reversed");
        e.number(p.dcBoundaryPowerW->lo);
        e.number(p.dcBoundaryPowerW->hi);
    }
    canonical_ = std::move(e.bytes);
}
std::unique_ptr<const StagePortProvider> PowertrainStagePort::frozenCopy() const {
    return std::make_unique<const PowertrainStagePort>(*this);
}
StagePortContribution PowertrainStagePort::evaluate(const StagePortInput& in) const {
    const auto& p = definition_;
    const auto& tr = p.transmission;
    const auto& m = p.map->definition();
    StagePortContribution out;
    out.configurationSha256 = in.configurationSha256;
    out.stageId = in.stageId;
    out.timeS = in.timeS;
    ShaftStageReport report;
    for (std::size_t i = 0; i < 4; ++i) {
        report.mapSpeedRadS.value += tr.ratio * tr.wheelShares[i] * in.mechanical[24 + i];
        report.mapSpeedRadS.stateGradient[24 + i] = tr.ratio * tr.wheelShares[i];
    }
    auto command = line(p.requestedTorqueNm.timeS, p.requestedTorqueNm.values, in.timeS);
    report.mapTorqueNm = scale(report.mapSpeedRadS, p.speedGainNmPerRadS);
    report.mapTorqueNm.value += command[0] - p.speedGainNmPerRadS * p.referenceSpeedRadS;
    report.mapTorqueNm.timeDerivative = command[1];
    std::optional<double> voltage, temperature;
    if (p.voltageV) {
        auto v = line(p.voltageV->timeS, p.voltageV->values, in.timeS);
        voltage = v[0];
        if (v[1] != 0 && m.fixedVoltageV && v[0] == *m.fixedVoltageV)
            fail(StagePortErrorCode::ConditionMismatch, "powertrain.voltageDerivative", "fixed-voltage map cannot support a varying-voltage path");
    }
    if (p.temperatureK) {
        auto t = line(p.temperatureK->timeS, p.temperatureK->values, in.timeS);
        temperature = t[0];
        if (t[1] != 0 && m.fixedTemperatureK && t[0] == *m.fixedTemperatureK)
            fail(StagePortErrorCode::ConditionMismatch, "powertrain.temperatureDerivative", "fixed-condition map cannot support varying temperature");
    }
    auto lookup = p.map->evaluate({report.mapSpeedRadS.value, report.mapTorqueNm.value, voltage, temperature, p.mode});
    if (!lookup.gradient)
        fail(StagePortErrorCode::DerivativeUnavailable, "powertrain.mapGradient", "masked node has no admitted full stage derivative");
    if (report.mapTorqueNm.value < 0 && tr.forwardEfficiency != 1)
        fail(StagePortErrorCode::UnsupportedShaftTopology, "transmission.reverse", "forward loss contract cannot be reused backward");
    report.shaftPowerW = multiply(report.mapSpeedRadS, report.mapTorqueNm);
    report.gearLossW = scale(report.shaftPowerW, 1 - tr.forwardEfficiency);
    for (std::size_t i = 0; i < 4; ++i) {
        out.driveNm[i] = scale(report.mapTorqueNm, tr.ratio * tr.forwardEfficiency * tr.wheelShares[i]);
        PortScalar spin;
        spin.value = in.mechanical[24 + i];
        spin.stateGradient[24 + i] = 1;
        report.wheelPowerW = add(report.wheelPowerW, multiply(out.driveNm[i], spin));
        double housing = 0;
        for (std::size_t j = 0; j < 3; ++j)
            housing += in.kinematics.axleWorld[i][j] * in.kinematics.carrier[i].velocityWorldRadS[j];
        report.rotorAbsolutePowerW[i] = out.driveNm[i].value * (spin.value + housing);
        report.carrierReactionPowerW[i] = -out.driveNm[i].value * housing;
    }
    PortScalar mapped = add(scale(report.mapSpeedRadS, (*lookup.gradient)[0]), scale(report.mapTorqueNm, (*lookup.gradient)[1]));
    mapped.value = lookup.value;
    switch (m.kind) {
    case PowerMapKind::IceFuelRate:
        report.fuelRateKgS = mapped;
        break;
    case PowerMapKind::EduDcPower:
        report.sourceLossW = scale(add(mapped, scale(report.shaftPowerW, -1)), p.sourceLossMultiplier);
        report.dcPowerW = add(report.shaftPowerW, *report.sourceLossW);
        if (report.dcPowerW->value < 0 && !p.allowDcReturn)
            fail(StagePortErrorCode::UnsupportedRegeneration, "powertrain.dcReturn", "no admitted external DC sink; not battery regeneration");
        if (report.dcPowerW->value < p.dcBoundaryPowerW->lo || report.dcPowerW->value > p.dcBoundaryPowerW->hi)
            fail(StagePortErrorCode::OutOfMap, "powertrain.dcBoundary", "DC source/sink domain");
        break;
    default:
        fail(StagePortErrorCode::UnsupportedMode, "powertrain.kind", "unknown");
    }
    double residual = report.shaftPowerW.value - report.wheelPowerW.value - report.gearLossW.value;
    if (std::abs(residual) > 1e-10 * std::max(1., std::abs(report.shaftPowerW.value)))
        fail(StagePortErrorCode::OwnershipViolation, "powertrain.balance", "shaft/wheel/loss mismatch");
    out.shaft = report;
    return out;
}
void PowertrainStagePort::requireChemicalClosure() const {
    fail(StagePortErrorCode::UnsupportedChemicalClosure, "powertrain.chemical", "LHV/combustion/exhaust/inventory closure missing");
}
} // namespace vehicle::prototype
