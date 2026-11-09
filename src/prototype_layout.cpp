#include "vehicle/prototype_layout.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <set>

namespace vehicle::prototype {
namespace {
using component::Vector3;
using Bindings = std::map<std::string, std::optional<std::string>>;
[[noreturn]] void reject(LayoutErrorCode code, const std::string& path) {
    throw LayoutError(code, path);
}
bool blank(std::string_view s) {
    return s.find_first_not_of(" \t\r\n") == std::string_view::npos;
}
void required(const std::string& s) {
    if (blank(s))
        reject(LayoutErrorCode::InvalidMetadata, "metadata.missing");
}
bool sha256(std::string_view s) {
    return s.size() == 64 && s != std::string(64, '0') && std::all_of(s.begin(), s.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
struct ArithmeticFailure {};
double finite(double x) {
    if (!std::isfinite(x))
        throw ArithmeticFailure{};
    return x;
}
double dot(const Vector3& a, const Vector3& b) {
    double value = 0;
    for (std::size_t k = 0; k < 3; ++k)
        value = finite(value + finite(a[k] * b[k]));
    return value;
}
std::string token(const std::string& id) {
    return std::to_string(id.size()) + ":" + id;
}
std::string pairKey(const std::string& a, const std::string& b) {
    return token(std::min(a, b)) + token(std::max(a, b));
}
Bindings bindings(const PrototypeAssembly& a) {
    Bindings result;
    std::visit([&](const auto& input) {
        using T = std::decay_t<decltype(input)>;
        if constexpr (std::is_same_v<T, AssemblyDefinition>) {
            for (const auto& e : input.elements) {
                result.emplace(e.instanceId, e.mountId);
                if (e.coveredInstanceIds)
                    for (const auto& id : *e.coveredInstanceIds)
                        result.emplace(id, std::nullopt);
            }
        } else
            for (const auto& id : input.instanceIds)
                result.emplace(id, std::nullopt);
    },
               a.input());
    return result;
}
void validBox(const LayoutBox& box) {
    for (std::size_t k = 0; k < 3; ++k)
        if (!std::isfinite(box.lowerM[k]) || !std::isfinite(box.upperM[k]) || box.lowerM[k] >= box.upperM[k])
            reject(LayoutErrorCode::InvalidBox, "box");
}
void engineering(LayoutBasis basis) {
    switch (basis) {
    case LayoutBasis::OriginalEngineering:
        return;
    case LayoutBasis::DisplayIllustration:
    case LayoutBasis::ManufacturerCad:
        reject(LayoutErrorCode::InvalidMetadata, "geometry.basis");
    }
    reject(LayoutErrorCode::InvalidMetadata, "geometry.basis");
}
struct Admission {
    const Bindings& instances;
    const std::string& assemblyHash;
    std::set<std::string> ids;
    void known(const std::string& id) const {
        if (!instances.contains(id))
            reject(LayoutErrorCode::UnknownInstance, id);
    }
    void metadata(const LayoutMetadata& m, const std::pair<std::optional<std::string>, std::string>& context) {
        for (const auto* s : {&m.id, &m.version, &m.sourceHash, &m.sourceReference, &m.license, &m.domain, &m.assemblySha256, &m.frame, &m.referencePoint, &m.unit})
            required(*s);
        if (!ids.insert(m.id).second)
            reject(LayoutErrorCode::DuplicateId, m.id);
        if (!sha256(m.sourceHash))
            reject(LayoutErrorCode::InvalidMetadata, m.id + ".sourceHash");
        if (m.assemblySha256 != assemblyHash || (context.first && m.frame != *context.first) || m.referencePoint != (m.frame == "B" ? "O" : "O_" + m.frame))
            reject(LayoutErrorCode::InvalidBinding, m.id);
        if (m.unit != context.second)
            reject(LayoutErrorCode::InvalidUnits, m.id + ".unit");
        if (m.source) {
            switch (*m.source) {
            case component::Source::OfficialSpec:
            case component::Source::Measured:
            case component::Source::Calibrated:
            case component::Source::Estimated:
            case component::Source::Assumed:
                break;
            default:
                reject(LayoutErrorCode::InvalidMetadata, m.id + ".source");
            }
        }
    }
    void scalar(const std::optional<LayoutScalar>& x) {
        if (!x)
            return;
        if (!std::isfinite(x->valueM) || x->valueM < 0)
            reject(LayoutErrorCode::InvalidTarget, x->metadata.id);
        metadata(x->metadata, {"B", "m"});
    }
};
void admit(LayoutDefinition& d, const Bindings& instances) {
    Admission a{instances, d.assemblySha256, {}};
    std::set<std::string> envelopes, targets, pairs;
    for (auto& e : d.envelopes) {
        a.known(e.instanceId);
        if (!envelopes.insert(e.instanceId).second)
            reject(LayoutErrorCode::DuplicateId, e.instanceId);
        if (e.localBox)
            validBox(*e.localBox);
        if (e.basis)
            engineering(*e.basis);
        if (e.metadata)
            a.metadata(*e.metadata, {instances.at(e.instanceId), "m"});
        if (e.localBox && e.metadata && e.basis)
            required(e.coverage);
    }
    if (d.allowedSpace) {
        validBox(d.allowedSpace->box);
        engineering(d.allowedSpace->basis);
        a.metadata(d.allowedSpace->metadata, {"B", "m"});
    }
    if (d.ground) {
        auto& g = *d.ground;
        a.metadata(g.metadata, {"B", "m"});
        engineering(g.basis);
        required(g.referencePoseId);
        if (g.normalUnit != "1")
            reject(LayoutErrorCode::InvalidUnits, g.metadata.id + ".normal");
        double norm = 0;
        for (double x : g.normalB) {
            if (!std::isfinite(x))
                reject(LayoutErrorCode::InvalidPlane, g.metadata.id);
            norm += x * x;
        }
        if (!std::isfinite(g.offsetM) || !std::isfinite(norm) || std::abs(norm - 1) > 1e-10 || g.normalB[2] <= 0)
            reject(LayoutErrorCode::InvalidPlane, g.metadata.id);
    }
    a.scalar(d.epsilonM);
    for (const auto& t : d.instanceTargets) {
        a.known(t.instanceId);
        if (!targets.insert(t.instanceId).second)
            reject(LayoutErrorCode::DuplicateId, t.instanceId);
        a.scalar(t.allowedSpaceM);
        a.scalar(t.groundM);
    }
    for (auto& t : d.pairTargets) {
        a.known(t.first);
        a.known(t.second);
        if (t.first == t.second)
            reject(LayoutErrorCode::InvalidTarget, t.first);
        if (t.second < t.first)
            std::swap(t.first, t.second);
        if (!pairs.insert(pairKey(t.first, t.second)).second)
            reject(LayoutErrorCode::DuplicateId, pairKey(t.first, t.second));
        a.scalar(t.clearanceM);
    }
    if (d.overlapGroups)
        for (auto& g : *d.overlapGroups) {
            a.metadata(g.metadata, {"B", "1"});
            required(g.reason);
            std::sort(g.members.begin(), g.members.end());
            if (g.members.size() < 2 || std::adjacent_find(g.members.begin(), g.members.end()) != g.members.end())
                reject(LayoutErrorCode::InvalidOverlap, g.metadata.id);
            for (const auto& id : g.members)
                if (!instances.contains(id))
                    reject(LayoutErrorCode::InvalidOverlap, g.metadata.id + ":" + id);
        }
    std::sort(d.envelopes.begin(), d.envelopes.end(), [](const auto& x, const auto& y) { return x.instanceId < y.instanceId; });
    std::sort(d.instanceTargets.begin(), d.instanceTargets.end(), [](const auto& x, const auto& y) { return x.instanceId < y.instanceId; });
    std::sort(d.pairTargets.begin(), d.pairTargets.end(), [](const auto& x, const auto& y) { return std::pair{x.first, x.second} < std::pair{y.first, y.second}; });
    if (d.overlapGroups)
        std::sort(d.overlapGroups->begin(), d.overlapGroups->end(), [](const auto& x, const auto& y) { return x.metadata.id < y.metadata.id; });
}
struct Encoding {
    std::string bytes;
    void text(std::string_view s) { bytes += std::to_string(s.size()) + ":" + std::string(s); }
    void number(double x) {
        char buffer[64];
        const auto r = std::to_chars(buffer, buffer + sizeof(buffer), x == 0 ? 0 : x, std::chars_format::general, 17);
        if (r.ec != std::errc{})
            throw std::runtime_error("layout canonical number encoding failed");
        text(std::string_view(buffer, r.ptr));
    }
    void metadata(const LayoutMetadata& m) {
        for (const auto* s : {&m.id, &m.version, &m.sourceHash, &m.sourceReference, &m.license, &m.domain, &m.assemblySha256, &m.frame, &m.referencePoint, &m.unit})
            text(*s);
        text(m.source ? component::sourceName(*m.source) : "missing");
    }
    void vector(const Vector3& v) {
        for (double x : v)
            number(x);
    }
    void box(const LayoutBox& b) {
        vector(b.lowerM);
        vector(b.upperM);
    }
    template <class T, class F>
    void optional(const std::optional<T>& value, F encode) {
        text(value ? "present" : "missing");
        if (value)
            encode(*value);
    }
    void scalar(const std::optional<LayoutScalar>& x) {
        optional(x, [&](const auto& s) {number(s.valueM);metadata(s.metadata); });
    }
    void basis(LayoutBasis b) {
        switch (b) {
        case LayoutBasis::OriginalEngineering:
            text("original-engineering");
            return;
        case LayoutBasis::DisplayIllustration:
        case LayoutBasis::ManufacturerCad:
            break;
        }
        reject(LayoutErrorCode::InvalidMetadata, "basis");
    }
};
std::string encode(const LayoutDefinition& d) {
    Encoding e;
    e.text(layoutAlgorithm);
    e.text(d.assemblySha256);
    e.number(static_cast<double>(d.envelopes.size()));
    for (const auto& x : d.envelopes) {
        e.text(x.instanceId);
        e.optional(x.localBox, [&](const auto& b) { e.box(b); });
        e.optional(x.metadata, [&](const auto& m) { e.metadata(m); });
        e.optional(x.basis, [&](auto b) { e.basis(b); });
        e.text(x.coverage);
    }
    e.optional(d.allowedSpace, [&](const auto& x) {e.box(x.box);e.metadata(x.metadata);e.basis(x.basis); });
    e.optional(d.ground, [&](const auto& x) {e.vector(x.normalB);e.number(x.offsetM);e.text(x.normalUnit);e.text(x.referencePoseId);e.metadata(x.metadata);e.basis(x.basis); });
    e.scalar(d.epsilonM);
    e.number(static_cast<double>(d.instanceTargets.size()));
    for (const auto& x : d.instanceTargets) {
        e.text(x.instanceId);
        e.scalar(x.allowedSpaceM);
        e.scalar(x.groundM);
    }
    e.number(static_cast<double>(d.pairTargets.size()));
    for (const auto& x : d.pairTargets) {
        e.text(x.first);
        e.text(x.second);
        e.scalar(x.clearanceM);
    }
    e.optional(d.overlapGroups, [&](const auto& groups) {e.number(static_cast<double>(groups.size()));for(const auto& g:groups){e.metadata(g.metadata);e.text(g.reason);e.number(static_cast<double>(g.members.size()));for(const auto& id:g.members)e.text(id);} });
    return std::move(e.bytes);
}
LayoutPlacement place(const PrototypeAssembly& assembly, const std::pair<std::string, std::optional<std::string>>& binding, const LayoutEnvelope* e) {
    LayoutPlacement p;
    p.instanceId = binding.first;
    if (e && e->metadata)
        p.envelopeId = e->metadata->id;
    if (!e || !e->localBox) {
        p.diagnostic = "missing_envelope";
        return p;
    }
    if (!e->metadata || !e->metadata->source || !e->basis) {
        p.diagnostic = "missing_envelope_provenance_or_basis";
        return p;
    }
    if (!binding.second) {
        p.diagnostic = "unavailable_assembly_mount";
        return p;
    }
    const auto& transform = assembly.mountTransform(*binding.second);
    try {
        std::array<Vector3, 8> corners{};
        for (std::size_t mask = 0; mask < 8; ++mask)
            for (std::size_t axis = 0; axis < 3; ++axis) {
                double value = transform.t[axis];
                for (std::size_t k = 0; k < 3; ++k) {
                    const double local = (mask & (std::size_t{1} << k)) ? e->localBox->upperM[k] : e->localBox->lowerM[k];
                    value = finite(value + finite(transform.r[3 * axis + k] * local));
                }
                corners[mask][axis] = value;
            }
        LayoutBox aabb{corners[0], corners[0]};
        for (const auto& corner : corners)
            for (std::size_t axis = 0; axis < 3; ++axis) {
                aabb.lowerM[axis] = std::min(aabb.lowerM[axis], corner[axis]);
                aabb.upperM[axis] = std::max(aabb.upperM[axis], corner[axis]);
            }
        p.cornersB = corners;
        p.aabbB = aabb;
        p.execution = LayoutExecution::Complete;
    } catch (const ArithmeticFailure&) {
        p.execution = LayoutExecution::Failed;
        p.diagnostic = "derived_overflow";
    }
    return p;
}
void containment(LayoutConstraint& c, const LayoutPlacement& p, const LayoutSpace& space) {
    std::array<double, 6> margins{};
    for (std::size_t k = 0; k < 3; ++k) {
        margins[2 * k] = finite(p.aabbB->lowerM[k] - space.box.lowerM[k]);
        margins[2 * k + 1] = finite(space.box.upperM[k] - p.aabbB->upperM[k]);
    }
    c.faceMarginsM = margins;
    c.distanceM = *std::min_element(margins.begin(), margins.end());
    for (std::size_t face = 0; face < 6; ++face)
        if (margins[face] == *c.distanceM) {
            const auto axis = face / 2;
            const bool upper = face % 2 == 1;
            for (std::size_t mask = 0; mask < 8; ++mask)
                if ((*p.cornersB)[mask][axis] == (upper ? p.aabbB->upperM[axis] : p.aabbB->lowerM[axis]))
                    c.witnesses.push_back({space.metadata.id + ":" + std::string(1, "XYZ"[axis]) + (upper ? "+" : "-") + ":corner:" + std::to_string(mask), (*p.cornersB)[mask], std::nullopt});
        }
}
void ground(LayoutConstraint& c, const LayoutPlacement& p, const LayoutGroundPlane& plane) {
    std::array<double, 8> distances{};
    for (std::size_t mask = 0; mask < 8; ++mask)
        distances[mask] = finite(dot(plane.normalB, (*p.cornersB)[mask]) - plane.offsetM);
    c.distanceM = *std::min_element(distances.begin(), distances.end());
    for (std::size_t mask = 0; mask < 8; ++mask)
        if (distances[mask] == *c.distanceM)
            c.witnesses.push_back({plane.metadata.id + ":corner:" + std::to_string(mask), (*p.cornersB)[mask], std::nullopt});
}
void pairGeometry(LayoutConstraint& c, const LayoutBox& a, const LayoutBox& b) {
    Vector3 q{}, g{}, positiveExit{}, negativeExit{}, first{}, second{};
    for (std::size_t k = 0; k < 3; ++k) {
        positiveExit[k] = finite(a.lowerM[k] - b.upperM[k]);
        negativeExit[k] = finite(b.lowerM[k] - a.upperM[k]);
        q[k] = std::max(positiveExit[k], negativeExit[k]);
        g[k] = std::max(q[k], 0.);
        if (a.lowerM[k] > b.upperM[k]) {
            first[k] = a.lowerM[k];
            second[k] = b.upperM[k];
        } else if (b.lowerM[k] > a.upperM[k]) {
            first[k] = a.upperM[k];
            second[k] = b.lowerM[k];
        } else {
            const double lo = std::max(a.lowerM[k], b.lowerM[k]), hi = std::min(a.upperM[k], b.upperM[k]);
            first[k] = second[k] = finite(lo + finite(hi - lo) * .5);
        }
    }
    c.axisGapsM = q;
    c.positiveGapsM = g;
    if (std::any_of(q.begin(), q.end(), [](double x) { return x > 0; })) {
        c.metric = LayoutMetric::AabbEuclideanDistance;
        c.distanceM = finite(std::hypot(g[0], g[1], g[2]));
        c.witnesses.push_back({"nearest_aabb_points", first, second});
    } else {
        c.metric = LayoutMetric::AabbAxisExit;
        c.distanceM = *std::max_element(q.begin(), q.end());
        for (std::size_t k = 0; k < 3; ++k)
            if (q[k] == *c.distanceM)
                for (bool plus : {true, false})
                    if ((plus ? positiveExit[k] : negativeExit[k]) == q[k]) {
                        auto x = first, y = second;
                        x[k] = plus ? a.lowerM[k] : a.upperM[k];
                        y[k] = plus ? b.upperM[k] : b.lowerM[k];
                        c.witnesses.push_back({"aabb_axis_exit:" + c.instanceIds[0] + ":" + std::string(1, "XYZ"[k]) + (plus ? "+" : "-"), x, y});
                    }
    }
}
void failed(LayoutConstraint& c) {
    c.execution = LayoutExecution::Failed;
    c.verdict = LayoutVerdict::Unknown;
    c.relation = LayoutRelation::Unknown;
    c.distanceM.reset();
    c.residualM.reset();
    c.faceMarginsM.reset();
    c.axisGapsM.reset();
    c.positiveGapsM.reset();
    c.witnesses.clear();
    c.diagnostics.push_back("derived_overflow");
}
void compare(LayoutConstraint& c, const std::optional<LayoutScalar>& epsilon, const std::optional<LayoutScalar>& target) {
    if (epsilon)
        c.epsilonM = epsilon->valueM;
    if (target)
        c.targetM = target->valueM;
    const bool epsilonKnown = epsilon && epsilon->metadata.source;
    const bool targetKnown = target && target->metadata.source;
    if (!epsilonKnown)
        c.diagnostics.push_back("missing_epsilon_or_provenance");
    if (c.overlapGroupIds.empty() && !targetKnown)
        c.diagnostics.push_back("missing_target_or_provenance");
    if (c.distanceM && epsilonKnown) {
        const double s = *c.distanceM, e = epsilon->valueM;
        if (s >= -e && s <= e)
            c.relation = LayoutRelation::TouchOrWithinTolerance;
        else
            switch (c.kind) {
            case LayoutKind::AllowedSpace:
                c.relation = s < -e ? LayoutRelation::Outside : LayoutRelation::Inside;
                break;
            case LayoutKind::Ground:
                c.relation = s < -e ? LayoutRelation::Below : LayoutRelation::Above;
                break;
            case LayoutKind::Pair:
                c.relation = s < -e ? LayoutRelation::Penetration : LayoutRelation::Separated;
                break;
            }
    }
    if (!c.distanceM || !c.diagnostics.empty())
        return;
    c.execution = LayoutExecution::Complete;
    if (!c.overlapGroupIds.empty()) {
        c.verdict = LayoutVerdict::Inapplicable;
        return;
    }
    try {
        c.residualM = finite(*c.distanceM - target->valueM);
        c.verdict = *c.residualM >= -epsilon->valueM ? LayoutVerdict::Pass : LayoutVerdict::Fail;
        if (c.kind == LayoutKind::Pair && c.verdict == LayoutVerdict::Fail)
            c.diagnostics.push_back("conservative_envelope_rule_failure_not_true_collision");
    } catch (const ArithmeticFailure&) {
        failed(c);
    }
}
LayoutConstraint base(LayoutKind kind, const std::string& hash, const LayoutPlacement& p) {
    LayoutConstraint c;
    c.kind = kind;
    c.assemblySha256 = hash;
    c.instanceIds = {p.instanceId};
    c.envelopeIds = {p.envelopeId};
    switch (kind) {
    case LayoutKind::AllowedSpace:
        c.id = "space:" + token(p.instanceId);
        c.metric = LayoutMetric::ContainmentMargin;
        break;
    case LayoutKind::Ground:
        c.id = "ground:" + token(p.instanceId);
        c.metric = LayoutMetric::CornerPlaneDistance;
        break;
    case LayoutKind::Pair:
        c.id = "pair:";
        c.metric = LayoutMetric::AabbEuclideanDistance;
        break;
    }
    if (p.execution != LayoutExecution::Complete) {
        c.execution = p.execution;
        c.diagnostics.push_back(p.diagnostic);
    }
    return c;
}
} // namespace
LayoutError::LayoutError(LayoutErrorCode code, std::string path)
    : std::invalid_argument("layout:" + std::to_string(static_cast<int>(code)) + ":" + path), code_(code), path_(std::move(path)) {}
PrototypeLayout::PrototypeLayout(PrototypeAssembly assembly, LayoutDefinition definition)
    : assembly_(std::move(assembly)), definition_(std::move(definition)) {
    auto& d = definition_;
    if (d.assemblySha256 != assembly_.configurationSha256())
        reject(LayoutErrorCode::InvalidBinding, "assemblySha256");
    const auto owners = bindings(assembly_);
    admit(d, owners);
    canonical_ = encode(d);
    hash_ = common::sha256(canonical_);
    for (const auto& binding : owners) {
        const auto found = std::find_if(d.envelopes.begin(), d.envelopes.end(), [&](const auto& e) { return e.instanceId == binding.first; });
        placements_.push_back(place(assembly_, binding, found == d.envelopes.end() ? nullptr : &*found));
    }
    const std::optional<LayoutScalar> absent;
    for (const auto& p : placements_) {
        const auto target = std::find_if(d.instanceTargets.begin(), d.instanceTargets.end(), [&](const auto& t) { return t.instanceId == p.instanceId; });
        for (auto kind : {LayoutKind::AllowedSpace, LayoutKind::Ground}) {
            auto c = base(kind, d.assemblySha256, p);
            try {
                switch (kind) {
                case LayoutKind::AllowedSpace:
                    if (d.allowedSpace) {
                        c.boundaryId = d.allowedSpace->metadata.id;
                        if (!d.allowedSpace->metadata.source)
                            c.diagnostics.push_back("missing_allowed_space_provenance");
                        else if (p.aabbB)
                            containment(c, p, *d.allowedSpace);
                    } else
                        c.diagnostics.push_back("missing_allowed_space");
                    break;
                case LayoutKind::Ground:
                    if (d.ground) {
                        c.boundaryId = d.ground->metadata.id;
                        if (!d.ground->metadata.source)
                            c.diagnostics.push_back("missing_ground_provenance");
                        else if (p.cornersB)
                            ground(c, p, *d.ground);
                    } else
                        c.diagnostics.push_back("missing_ground");
                    break;
                case LayoutKind::Pair:
                    throw std::logic_error("pair in single-instance evaluation");
                }
                const auto& threshold = target == d.instanceTargets.end() ? absent : (kind == LayoutKind::AllowedSpace ? target->allowedSpaceM : target->groundM);
                compare(c, d.epsilonM, threshold);
            } catch (const ArithmeticFailure&) {
                failed(c);
            }
            constraints_.push_back(std::move(c));
        }
    }
    for (std::size_t i = 0; i < placements_.size(); ++i)
        for (std::size_t j = i + 1; j < placements_.size(); ++j) {
            const auto& a = placements_[i];
            const auto& b = placements_[j];
            auto c = base(LayoutKind::Pair, d.assemblySha256, a);
            c.instanceIds.push_back(b.instanceId);
            c.envelopeIds.push_back(b.envelopeId);
            c.id += pairKey(a.instanceId, b.instanceId);
            if (b.execution != LayoutExecution::Complete) {
                if (b.execution == LayoutExecution::Failed)
                    c.execution = LayoutExecution::Failed;
                c.diagnostics.push_back(b.diagnostic);
            }
            if (!d.overlapGroups)
                c.diagnostics.push_back("missing_complete_overlap_list");
            else
                for (const auto& g : *d.overlapGroups)
                    if (std::binary_search(g.members.begin(), g.members.end(), a.instanceId) && std::binary_search(g.members.begin(), g.members.end(), b.instanceId)) {
                        c.overlapGroupIds.push_back(g.metadata.id);
                        c.overlapReasons.push_back(g.reason);
                        if (!g.metadata.source)
                            c.diagnostics.push_back("missing_overlap_group_provenance");
                    }
            const auto threshold = std::find_if(d.pairTargets.begin(), d.pairTargets.end(), [&](const auto& t) { return t.first == a.instanceId && t.second == b.instanceId; });
            try {
                if (a.aabbB && b.aabbB)
                    pairGeometry(c, *a.aabbB, *b.aabbB);
                compare(c, d.epsilonM, threshold == d.pairTargets.end() ? absent : threshold->clearanceM);
            } catch (const ArithmeticFailure&) {
                failed(c);
            }
            constraints_.push_back(std::move(c));
        }
    complete_ = true;
    verdict_ = LayoutVerdict::Pass;
    for (const auto& c : constraints_)
        switch (c.verdict) {
        case LayoutVerdict::Pass:
        case LayoutVerdict::Inapplicable:
            break;
        case LayoutVerdict::Unknown:
            complete_ = false;
            if (verdict_ != LayoutVerdict::Fail)
                verdict_ = LayoutVerdict::Unknown;
            break;
        case LayoutVerdict::Fail:
            verdict_ = LayoutVerdict::Fail;
            break;
        }
}
} // namespace vehicle::prototype
