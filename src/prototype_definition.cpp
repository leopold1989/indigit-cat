#include "vehicle/prototype_definition.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <set>

namespace vehicle::prototype {
namespace {
void require(bool ok, std::string_view path) {
    if (!ok)
        throw std::invalid_argument("prototype definition: " + std::string(path));
}
void text(std::string_view s) {
    require(s.find_first_not_of(" \t\r\n") != std::string_view::npos && s.find('\0') == std::string_view::npos, "missing/invalid metadata");
}
ComponentCatalog catalog(const DefinitionInput& d) {
    ComponentCatalog c;
    c.importModels(d.models);
    c.importInstances(d.instances);
    return c;
}
template <class T, class Key>
void unique(std::vector<T>& values, Key key) {
    std::sort(values.begin(), values.end(), [&](const auto& a, const auto& b) { return key(a) < key(b); });
    for (std::size_t i = 1; i < values.size(); ++i)
        require(key(values[i - 1]) != key(values[i]), "duplicate ID");
}
void strings(std::vector<std::string>& values) {
    unique(values, [](const auto& s) { return s; });
    for (const auto& s : values)
        text(s);
}
bool unit(std::string_view s) {
    constexpr auto units = std::to_array<std::string_view>({"1", "m", "rad", "m/s", "rad/s", "kg", "s", "K", "C", "J", "W", "N", "N*m", "V", "A", "kg*m^2", "N;N*m", "m/s;rad/s"});
    return std::find(units.begin(), units.end(), s) != units.end();
}
struct Encoding {
    std::string bytes;
    void add(std::string_view s) { bytes += std::to_string(s.size()) + ":" + std::string(s); }
    void add(std::uint64_t n) { add(std::to_string(n)); }
    void number(double n) {
        require(std::isfinite(n), "nonfinite number");
        char b[64];
        auto r = std::to_chars(b, b + sizeof b, n == 0 ? 0 : n, std::chars_format::general, 17);
        require(r.ec == std::errc{}, "number encoding");
        add(std::string_view(b, r.ptr));
    }
    void list(const std::vector<std::string>& v) {
        add(v.size());
        for (const auto& s : v)
            add(s);
    }
};
} // namespace
PrototypeDefinition::PrototypeDefinition(DefinitionInput input)
    : input_(std::move(input)), assembly_(catalog(input_), input_.assembly) {
    auto& d = input_;
    for (const auto* s : {&d.domain.id, &d.domain.version, &d.domain.purpose, &d.domain.limitations,
                          &d.contracts.geometry, &d.contracts.mass, &d.contracts.state, &d.contracts.jointEvaluation, &d.contracts.commit})
        text(*s);
    require(d.contracts.geometry == "prototype-assembly-geometry-1" && d.contracts.mass == "prototype-mass-ownership-1", "geometry/mass contract");
    require(d.solver.stateContract == d.contracts.state, "solver state contract mismatch");
    unique(d.models, [](const auto& x) { return x.key; });
    unique(d.instances, [](const auto& x) { return x.instanceId; });
    unique(d.ports, [](const auto& x) { return x.id; });
    unique(d.capabilities, [](const auto& x) { return x.id; });
    auto& solver = d.solver;
    for (const auto* s : {&solver.id, &solver.version, &solver.stateContract})
        text(*s);
    require(std::isfinite(solver.maxStepS) && solver.maxStepS > 0 &&
                std::isfinite(solver.eventTimeToleranceS) && solver.eventTimeToleranceS > 0 &&
                std::isfinite(solver.eventStateTolerance) && solver.eventStateTolerance > 0 &&
                solver.maxTrials > 0 && solver.maxRejects > 0 && solver.maxRejects <= solver.maxTrials,
            "invalid solver settings");
    require(!solver.tolerances.empty() && !d.capabilities.empty() && !d.ports.empty(), "missing declarative contract");
    unique(solver.tolerances, [](const auto& x) { return x.id; });
    for (const auto& t : solver.tolerances) {
        text(t.id);
        require(unit(t.unit), "unknown tolerance unit");
        require(std::isfinite(t.absolute) && t.absolute > 0 && std::isfinite(t.relative) && t.relative > 0, "invalid state tolerance");
    }
    for (auto& c : d.capabilities) {
        for (const auto* s : {&c.id, &c.version, &c.reason})
            text(*s);
        switch (c.state) {
        case CapabilityState::Supported:
        case CapabilityState::Unsupported:
        case CapabilityState::Unverified:
            break;
        default:
            require(false, "unknown capability state");
        }
        require(!c.dependencies.empty(), "missing capability dependencies");
        strings(c.dependencies);
    }
    for (auto& p : d.ports) {
        for (const auto* s : {&p.id, &p.instanceId, &p.version, &p.frame, &p.referencePoint, &p.positiveDirection, &p.domainReference})
            text(*s);
        const auto& m = assembly_.catalog().model(assembly_.catalog().instance(p.instanceId).model);
        (void)assembly_.mountTransform(p.frame);
        require(p.domainReference == m.domain.id + "/" + m.domain.version, "port domain mismatch");
        std::pair<std::string_view, std::string_view> units;
        switch (p.kind) {
        case PortKind::Shaft:
            units = {"N*m", "rad/s"};
            break;
        case PortKind::Dc:
            units = {"V", "A"};
            break;
        case PortKind::Thermal:
            units = {"K", "W"};
            break;
        case PortKind::Wrench:
            units = {"N;N*m", "m/s;rad/s"};
            break;
        default:
            require(false, "unknown port kind");
        }
        require(p.effortUnit == units.first && p.flowUnit == units.second, "port unit mismatch");
        strings(p.includedLossIds);
        if (p.connectedPortId) {
            const auto other = std::find_if(d.ports.begin(), d.ports.end(), [&](const auto& x) { return x.id == *p.connectedPortId; });
            require(other != d.ports.end() && other->id != p.id && other->kind == p.kind && other->connectedPortId == p.id, "invalid port connection");
        }
    }
    Encoding e;
    e.add(prototypeDefinitionSchema);
    e.add(assembly_.canonicalBytes());
    for (const auto* s : {&d.domain.id, &d.domain.version, &d.domain.purpose, &d.domain.limitations,
                          &d.contracts.geometry, &d.contracts.mass, &d.contracts.state, &d.contracts.jointEvaluation, &d.contracts.commit,
                          &solver.id, &solver.version, &solver.stateContract})
        e.add(*s);
    e.number(solver.maxStepS);
    e.number(solver.eventTimeToleranceS);
    e.number(solver.eventStateTolerance);
    e.add(solver.maxTrials);
    e.add(solver.maxRejects);
    e.add(solver.tolerances.size());
    for (const auto& t : solver.tolerances) {
        e.add(t.id);
        e.add(t.unit);
        e.number(t.absolute);
        e.number(t.relative);
    }
    e.add(d.ports.size());
    for (const auto& p : d.ports) {
        for (const auto* s : {&p.id, &p.instanceId, &p.version, &p.frame, &p.referencePoint, &p.positiveDirection, &p.effortUnit, &p.flowUnit, &p.domainReference})
            e.add(*s);
        e.add(static_cast<std::uint64_t>(p.kind));
        e.add(p.connectedPortId ? "connected" : "missing");
        if (p.connectedPortId)
            e.add(*p.connectedPortId);
        e.list(p.includedLossIds);
    }
    e.add(d.capabilities.size());
    for (const auto& c : d.capabilities) {
        e.add(c.id);
        e.add(c.version);
        e.add(c.reason);
        e.add(static_cast<std::uint64_t>(c.state));
        e.list(c.dependencies);
    }
    canonical_ = std::move(e.bytes);
    hash_ = common::sha256(canonical_);
}
} // namespace vehicle::prototype
