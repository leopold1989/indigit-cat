#include "vehicle/studio_display.hpp"
#include "vehicle/common/sha256.hpp"
#include <iomanip>
#include <limits>
#include <numeric>
#include <sstream>

namespace vehicle::studio {

namespace {
struct HoodRange {
    double low, high;
};
struct HoodTriangle {
    std::array<Vec, 3> p;
    std::string component;
    Vec low, high;
    double clearance = 0;
    bool envelope = false;
    double diskRadius = 0;
    Vec diskCenter{};
    double diskHalfX = 0;
};
const Vec hoodHinge{1.02, 0, top(1.02, 0).z};
HoodRange hoodOutward(double low, double high) {
    return {std::nextafter(low, -std::numeric_limits<double>::infinity()), std::nextafter(high, std::numeric_limits<double>::infinity())};
}
HoodRange hoodAdd(HoodRange a, HoodRange b) {
    return hoodOutward(a.low + b.low, a.high + b.high);
}
HoodRange hoodScale(HoodRange a, double scale) {
    return scale >= 0 ? hoodOutward(a.low * scale, a.high * scale) : hoodOutward(a.high * scale, a.low * scale);
}
std::pair<HoodRange, HoodRange> hoodSinCos(double angle) {
    // Domain [0,65*pi/180] <1.2. The degree-19/18 Taylor remainders are bounded
    // by 3e-16/2e-17. There are <128 elementary operations per recurrence/sum;
    // 512*epsilon*absolute-term-sum bounds their accumulated rounding, even
    // when long double == double. Conversion endpoints are rounded outward.
    const long double x = angle, xx = x * x;
    long double st = x, ct = 1, s = st, c = ct, absoluteS = std::abs(st), absoluteC = 1;
    for (int k = 1; k <= 9; ++k) {
        st = st * xx / ((2 * k) * (2 * k + 1));
        ct = ct * xx / ((2 * k - 1) * (2 * k));
        s += (k % 2 ? -st : st);
        c += (k % 2 ? -ct : ct);
        absoluteS += std::abs(st);
        absoluteC += std::abs(ct);
    }
    const long double se = 512 * std::numeric_limits<long double>::epsilon() * (absoluteS + 1) + 3e-16L;
    const long double ce = 512 * std::numeric_limits<long double>::epsilon() * (absoluteC + 1) + 2e-17L;
    return {hoodOutward(static_cast<double>(s - se), static_cast<double>(s + se)), hoodOutward(static_cast<double>(c - ce), static_cast<double>(c + ce))};
}
HoodRange hoodTrigRange(double constant, double cosine, double sine, double low, double high) {
    const auto [sl, cl] = hoodSinCos(low);
    const auto [sh, ch] = hoodSinCos(high);
    // sin is increasing and cos decreasing throughout this frozen hood domain.
    auto r = hoodAdd(HoodRange{constant, constant}, hoodAdd(hoodScale({ch.low, cl.high}, cosine), hoodScale({sl.low, sh.high}, sine)));
    // DES-056 scale <=8m; fixed outward guard, never adapted to a failing pair.
    r.low -= 1e-12;
    r.high += 1e-12;
    return r;
}
HoodRange hoodProjection(Vec p, Vec axis, double low, double high) {
    const auto d = p - hoodHinge;
    return hoodTrigRange(dot(axis, hoodHinge) + axis.y * d.y, axis.x * d.x + axis.z * d.z,
                         -axis.x * d.z + axis.z * d.x, low, high);
}
std::array<Vec, 3> hoodRotated(const std::array<Vec, 3>& p, double t) {
    std::array<Vec, 3> out;
    for (int k = 0; k < 3; ++k) {
        const auto d = p[k] - hoodHinge;
        out[k] = hoodHinge + Vec{std::cos(t) * d.x - std::sin(t) * d.z, d.y, std::sin(t) * d.x + std::cos(t) * d.z};
    }
    return out;
}
std::vector<Vec> hoodAxes(const std::array<Vec, 3>& a, const std::array<Vec, 3>& b) {
    std::vector<Vec> axes{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    const auto na = cross(a[1] - a[0], a[2] - a[0]), nb = cross(b[1] - b[0], b[2] - b[0]);
    axes.push_back(na);
    axes.push_back(nb);
    for (int i = 0; i < 3; ++i) {
        axes.push_back(cross(a[(i + 1) % 3] - a[i], na));
        axes.push_back(cross(b[(i + 1) % 3] - b[i], nb));
        for (int j = 0; j < 3; ++j)
            axes.push_back(cross(a[(i + 1) % 3] - a[i], b[(j + 1) % 3] - b[j]));
    }
    return axes;
}
bool hoodSeparated(const HoodTriangle& moving, const HoodTriangle& fixed, double low, double high, double& gap) {
    const auto mid = hoodRotated(moving.p, (low + high) / 2);
    bool shared = false;
    if (fixed.clearance == 0)
        for (const auto p : moving.p)
            for (const auto q : fixed.p)
                shared = shared || (p.x == q.x && p.y == q.y && p.z == q.z);
    const double tolerance = shared ? 1e-9 : 0;
    auto axes = hoodAxes(mid, fixed.p);
    if (fixed.diskRadius > 0)
        for (const auto p : mid)
            axes.push_back({0, p.y - fixed.diskCenter.y, p.z - fixed.diskCenter.z});
    for (auto axis : axes) {
        const double n = std::sqrt(dot(axis, axis));
        if (n < 1e-14)
            continue;
        axis = axis * (1 / n);
        HoodRange a{8, -8}, b{8, -8};
        for (auto p : moving.p) {
            const auto r = hoodProjection(p, axis, low, high);
            a.low = std::min(a.low, r.low);
            a.high = std::max(a.high, r.high);
        }
        if (fixed.diskRadius > 0) {
            const double center = dot(fixed.diskCenter, axis), r = fixed.diskHalfX * std::abs(axis.x) + fixed.diskRadius * std::hypot(axis.y, axis.z);
            b = {center - r - 1e-12, center + r + 1e-12};
        } else
            for (auto p : fixed.p) {
                const double v = dot(p, axis);
                b.low = std::min(b.low, v);
                b.high = std::max(b.high, v);
            }
        const double separation = std::max(a.low - b.high, b.low - a.high) - 1e-12;
        if (separation + tolerance >= fixed.clearance) {
            gap = shared ? std::max(0., separation) : separation;
            return true;
        }
    }
    return false;
}
HoodTriangle hoodTriangle(std::array<Vec, 3> p, const std::string& id, double clearance) {
    Vec lo{8, 8, 8}, hi{-8, -8, -8};
    for (auto v : p) {
        lo = {std::min(lo.x, v.x), std::min(lo.y, v.y), std::min(lo.z, v.z)};
        hi = {std::max(hi.x, v.x), std::max(hi.y, v.y), std::max(hi.z, v.z)};
    }
    return {p, id, lo, hi, clearance};
}
bool hoodBoxesOverlap(Vec a, Vec b, Vec c, Vec d, double margin = .001) {
    return a.x <= d.x + margin && c.x <= b.x + margin && a.y <= d.y + margin && c.y <= b.y + margin && a.z <= d.z + margin && c.z <= b.z + margin;
}
struct HoodNode {
    Vec low{8, 8, 8}, high{-8, -8, -8};
    int left = -1, right = -1;
    std::size_t begin = 0, end = 0;
};
class HoodTree {
    const std::vector<HoodTriangle>& triangles;
    std::vector<std::size_t> order;
    std::vector<HoodNode> nodes;
    int build(std::size_t begin, std::size_t end) {
        HoodNode node;
        node.begin = begin;
        node.end = end;
        for (auto i = begin; i < end; ++i) {
            const auto& t = triangles[order[i]];
            node.low = {std::min(node.low.x, t.low.x), std::min(node.low.y, t.low.y), std::min(node.low.z, t.low.z)};
            node.high = {std::max(node.high.x, t.high.x), std::max(node.high.y, t.high.y), std::max(node.high.z, t.high.z)};
        }
        const int index = static_cast<int>(nodes.size());
        nodes.push_back(node);
        if (end - begin > 8) {
            const auto size = node.high - node.low;
            const int axis = size.x > size.y ? (size.x > size.z ? 0 : 2) : (size.y > size.z ? 1 : 2);
            const auto coord = [axis](Vec p) { return axis == 0 ? p.x : axis == 1 ? p.y
                                                                                  : p.z; };
            const auto mid = begin + (end - begin) / 2;
            std::nth_element(order.begin() + begin, order.begin() + mid, order.begin() + end, [&](auto a, auto b) { return coord(triangles[a].low + triangles[a].high) < coord(triangles[b].low + triangles[b].high); });
            const int left = build(begin, mid), right = build(mid, end);
            nodes[index].left = left;
            nodes[index].right = right;
        }
        return index;
    }
    void query(int node, Vec low, Vec high, std::vector<std::size_t>& out) const {
        const auto& n = nodes[node];
        if (!hoodBoxesOverlap(low, high, n.low, n.high))
            return;
        if (n.left >= 0) {
            query(n.left, low, high, out);
            query(n.right, low, high, out);
            return;
        }
        for (auto i = n.begin; i < n.end; ++i) {
            const auto k = order[i];
            if (hoodBoxesOverlap(low, high, triangles[k].low, triangles[k].high))
                out.push_back(k);
        }
    }

  public:
    explicit HoodTree(const std::vector<HoodTriangle>& t)
        : triangles(t), order(t.size()) {
        std::iota(order.begin(), order.end(), 0);
        if (!t.empty())
            build(0, t.size());
    }
    std::vector<std::size_t> query(Vec low, Vec high) const {
        std::vector<std::size_t> out;
        if (!nodes.empty())
            query(0, low, high, out);
        return out;
    }
};
bool hoodSupportCertificate(HoodPackagingAudit& result, const HoodTriangle& triangle, bool rotating, Vec anchor, Vec end) {
    struct Cell {
        double a, b, u, v;
    };
    std::vector<Cell> cells{{0, 65 * pi / 180, 0, 1}};
    while (!cells.empty()) {
        const auto c = cells.back();
        cells.pop_back();
        if (result.certifiedCells + result.subdivisions >= 2000000) {
            result.detail = "support continuous-domain cell budget exhausted";
            return false;
        }
        const double mid = (c.a + c.b) / 2;
        const auto movedEnd = hoodRotated({end, end, end}, mid)[0];
        const auto points = rotating ? hoodRotated(triangle.p, mid) : triangle.p;
        const auto direction = movedEnd - anchor;
        double maxLengthSquared = 0;
        for (const Vec axis : std::array<Vec, 3>{{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}}}) {
            const auto r = hoodProjection(end, axis, c.a, c.b);
            const double d = dot(anchor, axis), extent = std::max(std::abs(r.low - d), std::abs(r.high - d));
            maxLengthSquared += extent * extent;
        }
        const double maxLength = std::nextafter(std::sqrt(maxLengthSquared), std::numeric_limits<double>::infinity()) + 1e-12;
        // The only support/hood contact region is a 30mm ball around the actual
        // underside joint. A full circular cross-section fits only by Pythagoras.
        if (rotating && (1 - c.u) * maxLength <= std::sqrt(.030 * .030 - .009 * .009) - 1e-12) {
            ++result.certifiedCells;
            continue;
        }
        std::vector<Vec> axes{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}, cross(points[1] - points[0], points[2] - points[0])};
        for (int k = 0; k < 3; ++k) {
            const auto edge = points[(k + 1) % 3] - points[k];
            axes.push_back(cross(direction, edge));
            const auto p = points[k], d = p - anchor;
            const double t = std::clamp(dot(d, direction) / dot(direction, direction), c.u, c.v);
            axes.push_back(p - (anchor + direction * t));
        }
        bool separated = false;
        for (auto axis : axes) {
            const double n = std::sqrt(dot(axis, axis));
            if (n < 1e-14)
                continue;
            axis = axis * (1 / n);
            const auto endpoint = hoodProjection(end, axis, c.a, c.b);
            const double origin = dot(anchor, axis);
            const double low = std::min((1 - c.u) * origin + c.u * endpoint.low, (1 - c.v) * origin + c.v * endpoint.low);
            const double high = std::max((1 - c.u) * origin + c.u * endpoint.high, (1 - c.v) * origin + c.v * endpoint.high);
            // Radius perpendicular to the shaft. The axis-direction dot lower
            // bound is conservative over the whole theta cell, including turns.
            const double dlo = endpoint.low - origin, dhi = endpoint.high - origin;
            const double absDot = dlo <= 0 && dhi >= 0 ? 0 : std::max(0., std::min(std::abs(dlo), std::abs(dhi)) / maxLength - 1e-12);
            const double radius = .009 * std::nextafter(std::sqrt(std::max(0., 1 - absDot * absDot)), std::numeric_limits<double>::infinity());
            HoodRange t{8, -8};
            for (auto p : triangle.p) {
                const auto r = rotating ? hoodProjection(p, axis, c.a, c.b) : HoodRange{dot(p, axis) - 1e-12, dot(p, axis) + 1e-12};
                t.low = std::min(t.low, r.low);
                t.high = std::max(t.high, r.high);
            }
            // The support/hood pair is a registered joint: zero penetration
            // outside its local ball, not a global 1mm gap imposed on a joint.
            // Unconnected support/bay/body pairs retain the 1mm diagnostic gate.
            if (std::max(t.low - high - radius, low - radius - t.high) >= (rotating ? 0 : .001) + 1e-12) {
                separated = true;
                break;
            }
        }
        if (separated) {
            ++result.certifiedCells;
            continue;
        }
        if (c.b - c.a < 1e-7 && (c.v - c.u) * maxLength < 1e-7) {
            result.detail = "support separation unresolved outside local attachment ball";
            result.movingComponent = "support-strut";
            result.fixedComponent = triangle.component;
            result.witnessDegrees = mid * 180 / pi;
            result.witnessMoving = {anchor + direction * c.u, anchor + direction * c.v, movedEnd};
            result.witnessFixed = points;
            result.witnessNominal = {anchor, end, {c.u, c.v, 0}};
            Vec lo{8, 8, 8}, hi{-8, -8, -8};
            for (auto p : points) {
                lo = {std::min(lo.x, p.x), std::min(lo.y, p.y), std::min(lo.z, p.z)};
                hi = {std::max(hi.x, p.x), std::max(hi.y, p.y), std::max(hi.z, p.z)};
            }
            const Vec delta{std::max({lo.x - movedEnd.x, movedEnd.x - hi.x, 0.}), std::max({lo.y - movedEnd.y, movedEnd.y - hi.y, 0.}), std::max({lo.z - movedEnd.z, movedEnd.z - hi.z, 0.})};
            if (!triangle.envelope && dot(delta, delta) > .030 * .030) {
                StudioDisplayRequest r;
                r.surface = DisplaySurface::ModelStudio;
                r.hoodDegrees = mid * 180 / pi;
                for (const auto& batch : makeStudioDisplayComponent(DisplayComponent::HoodSupports, r))
                    if (batch.assemblyRole == "support-strut" && !batch.vertices.empty() && dot(batch.vertices.front().position - anchor, batch.vertices.front().position - anchor) < .02 * .02) {
                        const auto ids = studioDisplayIndices(batch);
                        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                            std::array<Vec, 3> p;
                            for (int k = 0; k < 3; ++k)
                                p[k] = batch.vertices[ids[i + k]].position;
                            if (studioTriangleIntersection(p, points, false)) {
                                result.status = "FAIL";
                                result.detail = "exact support material interference outside local joint";
                                result.witnessMoving = p;
                                return false;
                            }
                        }
                    }
            }
            return false;
        }
        ++result.subdivisions;
        const double sweepRadius = std::sqrt(dot(end - hoodHinge, end - hoodHinge));
        if ((c.v - c.u) * maxLength > (c.b - c.a) * sweepRadius) {
            const double m = (c.u + c.v) / 2;
            cells.push_back({c.a, c.b, m, c.v});
            cells.push_back({c.a, c.b, c.u, m});
        } else {
            cells.push_back({mid, c.b, c.u, c.v});
            cells.push_back({c.a, mid, c.u, c.v});
        }
    }
    return true;
}
} // namespace
HoodPackagingAudit auditStudioHoodPackaging(const StudioDisplayRequest& request, const DisplayPacket& packet) {
    validateStudioDisplay(packet);
    HoodPackagingAudit result;
    if (request.surface != DisplaySurface::ModelStudio || request.object != DisplayObject::Body || request.mode != EngineMode::Assembled || request.hoodDegrees != 0) {
        result.status = "FAIL";
        result.detail = "full sweep requires nominal closed body input, not a teaching explosion or pre-opened packet";
        return result;
    }
    if (!request.mechanismGeometryAvailable) {
        result.status = "FAIL";
        result.detail = "required mechanism geometry unavailable";
        return result;
    }
    for (const auto name : std::array<const char*, 9>{"body-shell", "hood", "hood-inner", "glass", "trim", "interior", "wheel", "hood-supports", request.electric ? "electric-bay" : "engine-bay"}) {
        if (std::none_of(packet.begin(), packet.end(), [&](const auto& b) { return b.component == name && !b.vertices.empty(); })) {
            result.status = "FAIL";
            result.detail = std::string("required canonical component missing: ") + name;
            return result;
        }
    }
    const auto expected = makeStudioDisplay(request);
    if (packet.size() != expected.size()) {
        result.status = "FAIL";
        result.detail = "canonical packaging batch inventory incomplete";
        return result;
    }
    for (std::size_t i = 0; i < packet.size(); ++i) {
        const auto& a = packet[i];
        const auto& b = expected[i];
        if (a.component != b.component || a.primitive != b.primitive || a.matrix != b.matrix || a.vertices.size() != b.vertices.size() || a.assemblyRole != b.assemblyRole || a.materialPart != b.materialPart || a.materialSolid != b.materialSolid) {
            result.status = "FAIL";
            result.detail = "canonical packaging topology or transform differs";
            return result;
        }
        for (std::size_t k = 0; k < a.vertices.size(); ++k) {
            const auto p = a.vertices[k].position, q = b.vertices[k].position;
            if (p.x != q.x || p.y != q.y || p.z != q.z) {
                result.status = "FAIL";
                result.detail = "canonical packaging coordinates differ from source";
                return result;
            }
        }
    }
    std::vector<HoodTriangle> hood, fixed;
    for (const auto& batch : packet) {
        if (batch.assemblyRole == "support-strut")
            continue; // Independently checked as a ruled tube below.
        if (batch.primitive == DisplayPrimitive::Points || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip)
            continue;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            std::array<Vec, 3> p;
            for (int k = 0; k < 3; ++k)
                p[k] = displayPoint(batch.matrix, batch.vertices[ids[i + k]].position);
            if (dot(cross(p[1] - p[0], p[2] - p[0]), cross(p[1] - p[0], p[2] - p[0])) < 1e-28)
                continue;
            const bool moving = batch.component == "hood" || batch.component == "hood-inner";
            const bool bay = batch.component == "engine-bay" || batch.component == "electric-bay" || batch.component == "engine-moving";
            auto triangle = hoodTriangle(p, batch.component, bay ? .001 : 0);
            (moving ? hood : fixed).push_back(std::move(triangle));
        }
    }
    if (hood.empty() || fixed.empty()) {
        result.status = "FAIL";
        result.detail = "required hood or complete packaging material missing";
        return result;
    }
    const HoodTree skinTree(hood);
    for (std::size_t i = 0; i < hood.size(); ++i)
        for (const auto j : skinTree.query(hood[i].low, hood[i].high)) {
            if (j <= i || !hoodBoxesOverlap(hood[i].low, hood[i].high, hood[j].low, hood[j].high, 0))
                continue;
            ++result.candidates;
            if (studioTriangleIntersection(hood[i].p, hood[j].p, true)) {
                result.status = "FAIL";
                result.detail = "occupied hood skin self-intersection beyond the exact shared simplex";
                result.movingComponent = hood[i].component;
                result.fixedComponent = hood[j].component;
                result.witnessMoving = hood[i].p;
                result.witnessFixed = hood[j].p;
                return result;
            }
            ++result.certifiedCells;
        }
    if (!request.electric) {
        const auto mechanism = makeStudioAssembly();
        const auto envelopes = assemblyMovingEnvelopes(mechanism);
        constexpr int faces[][3]{{0, 2, 1}, {0, 3, 2}, {4, 5, 6}, {4, 6, 7}, {0, 1, 5}, {0, 5, 4}, {1, 2, 6}, {1, 6, 5}, {2, 3, 7}, {2, 7, 6}, {3, 0, 4}, {3, 4, 7}};
        for (const auto& e : envelopes) {
            if (std::any_of(mechanism.accessories.begin(), mechanism.accessories.end(), [&](const auto& a) { return std::string_view(a.id) == e.component; }))
                continue;
            const auto lo = e.center - e.half, hi = e.center + e.half;
            const Vec v[]{{lo.x, lo.y, lo.z}, {hi.x, lo.y, lo.z}, {hi.x, hi.y, lo.z}, {lo.x, hi.y, lo.z}, {lo.x, lo.y, hi.z}, {hi.x, lo.y, hi.z}, {hi.x, hi.y, hi.z}, {lo.x, hi.y, hi.z}};
            for (const auto& f : faces) {
                auto t = hoodTriangle({v[f[0]], v[f[1]], v[f[2]]}, e.component, .001);
                t.envelope = true;
                fixed.push_back(std::move(t));
            }
        }
        for (const auto& accessory : mechanism.accessories) {
            const double r = accessory.radiusM + .012;
            const auto c = accessory.center;
            auto t = hoodTriangle({c - Vec{.012, r, r}, c + Vec{.012, r, r}, c + Vec{.012, -r, r}}, accessory.id, .001);
            t.envelope = true;
            t.diskRadius = r;
            t.diskCenter = c;
            t.diskHalfX = .012;
            fixed.push_back(std::move(t));
        }
    }
    const HoodTree tree(fixed);
    result.minimumCertifiedGapM = .001;
    for (const auto& triangle : hood) {
        Vec lo{8, 8, 8}, hi{-8, -8, -8};
        for (const auto p : triangle.p)
            for (int k = 0; k < 3; ++k) {
                const Vec axis = k == 0 ? Vec{1, 0, 0} : k == 1 ? Vec{0, 1, 0}
                                                                : Vec{0, 0, 1};
                const auto r = hoodProjection(p, axis, 0, 65 * pi / 180);
                if (k == 0) {
                    lo.x = std::min(lo.x, r.low);
                    hi.x = std::max(hi.x, r.high);
                }
                if (k == 1) {
                    lo.y = std::min(lo.y, r.low);
                    hi.y = std::max(hi.y, r.high);
                }
                if (k == 2) {
                    lo.z = std::min(lo.z, r.low);
                    hi.z = std::max(hi.z, r.high);
                }
            }
        for (const auto index : tree.query(lo, hi)) {
            ++result.candidates;
            const auto& obstacle = fixed[index];
            std::vector<std::pair<double, double>> cells{{0, 65 * pi / 180}};
            while (!cells.empty()) {
                const auto [a, b] = cells.back();
                cells.pop_back();
                double gap = 0;
                if (result.certifiedCells + result.subdivisions >= 2000000) {
                    result.detail = "preregistered interval-cell budget exhausted";
                    return result;
                }
                if (hoodSeparated(triangle, obstacle, a, b, gap)) {
                    ++result.certifiedCells;
                    result.minimumCertifiedGapM = std::min(result.minimumCertifiedGapM, gap);
                    continue;
                }
                const double mid = (a + b) / 2;
                const auto moved = hoodRotated(triangle.p, mid);
                if (!obstacle.envelope && studioTriangleIntersection(moved, obstacle.p, true)) {
                    result.status = "FAIL";
                    result.detail = "exact represented-triangle interference witness";
                    result.movingComponent = triangle.component;
                    result.fixedComponent = obstacle.component;
                    result.witnessDegrees = mid * 180 / pi;
                    result.witnessMoving = moved;
                    result.witnessFixed = obstacle.p;
                    result.witnessNominal = triangle.p;
                    return result;
                }
                if (b - a < 1e-7) {
                    result.detail = "continuous separation unresolved at minimum cell width";
                    result.movingComponent = triangle.component;
                    result.fixedComponent = obstacle.component;
                    result.witnessDegrees = mid * 180 / pi;
                    result.witnessMoving = moved;
                    result.witnessFixed = obstacle.p;
                    result.witnessNominal = triangle.p;
                    return result;
                }
                ++result.subdivisions;
                cells.push_back({mid, b});
                cells.push_back({a, mid});
            }
        }
    }
    for (double side : {-1., 1.}) {
        const Vec anchor = hoodSupportAnchor(side), end = hoodSupportAttachment(side);
        Vec lo = anchor, hi = anchor;
        for (int k = 0; k < 3; ++k) {
            const Vec axis = k == 0 ? Vec{1, 0, 0} : k == 1 ? Vec{0, 1, 0}
                                                            : Vec{0, 0, 1};
            const auto r = hoodProjection(end, axis, 0, 65 * pi / 180);
            if (k == 0) {
                lo.x = std::min(lo.x, r.low) - .009;
                hi.x = std::max(hi.x, r.high) + .009;
            }
            if (k == 1) {
                lo.y = std::min(lo.y, r.low) - .009;
                hi.y = std::max(hi.y, r.high) + .009;
            }
            if (k == 2) {
                lo.z = std::min(lo.z, r.low) - .009;
                hi.z = std::max(hi.z, r.high) + .009;
            }
        }
        for (auto i : tree.query(lo, hi)) {
            ++result.candidates;
            if (!hoodSupportCertificate(result, fixed[i], false, anchor, end))
                return result;
        }
        for (const auto& triangle : hood) {
            ++result.candidates;
            if (!hoodSupportCertificate(result, triangle, true, anchor, end))
                return result;
        }
    }
    result.passed = true;
    result.status = "PASS";
    result.detail = "complete canonical hood skin/folds and hidden bay triangles; full [0,65] continuous separating-axis certificates; all-phase engine envelopes";
    return result;
}
std::string studioHoodPackagingAuditJson(const HoodPackagingAudit& r) {
    std::ostringstream s;
    s << std::setprecision(17) << "{\"domain\":" << std::quoted(nominalAssemblyDomainId) << ",\"phaseDomainDegrees\":[0,720],\"hoodDomainDegrees\":[0,65],\"sourceInputSha256\":\"" << studioDisplaySourceFingerprint() << "\",\"passed\":" << (r.passed ? "true" : "false") << ",\"status\":" << std::quoted(r.status)
      << ",\"detail\":" << std::quoted(r.detail) << ",\"candidates\":" << r.candidates << ",\"certifiedCells\":" << r.certifiedCells << ",\"subdivisions\":" << r.subdivisions
      << ",\"fixedMaterialPairs\":" << r.fixedMaterialPairs << ",\"fixedTriangleTests\":" << r.fixedTriangleTests << ",\"fixedContainmentTests\":" << r.fixedContainmentTests
      << ",\"minimumCertifiedGapM\":" << r.minimumCertifiedGapM << ",\"movingComponent\":" << std::quoted(r.movingComponent) << ",\"fixedComponent\":" << std::quoted(r.fixedComponent) << ",\"witnessDegrees\":" << r.witnessDegrees;
    const auto points = [&](const char* name, const std::array<Vec, 3>& p) {s<<",\""<<name<<"\":[";for(int i=0;i<3;++i){if(i)s<<',';s<<'['<<p[i].x<<','<<p[i].y<<','<<p[i].z<<']';}s<<']'; };
    points("witnessMoving", r.witnessMoving);
    points("witnessFixed", r.witnessFixed);
    points("witnessNominal", r.witnessNominal);
    s << '}';
    return s.str();
}
namespace {
StudioMaterialAudit engineFixedMaterial(EngineMode mode, const DisplayPacket& packet,
                                        StudioMaterialInventory* inventory = nullptr,
                                        const StudioMaterialCollectionLimits* limits = nullptr) {
    std::map<std::size_t, StudioMaterialSolid> grouped;
    constexpr std::array<std::string_view, 7> roles{"case-material", "bore-liner", "bell-material", "fixed-fitting", "cam-shaft", "crank-hub", "accessory-belt"};
    for (const auto& batch : packet) {
        if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        if (batch.materialSolid == 0 || batch.materialPart.empty() || std::find(roles.begin(), roles.end(), batch.assemblyRole) == roles.end()) {
            StudioMaterialAudit result;
            result.detail = "required primitive material identity missing";
            return result;
        }
        auto& solid = grouped[batch.materialSolid];
        if (!solid.part.empty() && solid.part != batch.materialPart) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "one material solid has inconsistent authored parts";
            return result;
        }
        const bool fitting = batch.assemblyRole != "case-material" && batch.assemblyRole != "bore-liner" && batch.assemblyRole != "bell-material";
        if (!solid.triangles.empty() && solid.fitting != fitting) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "one material solid has inconsistent fitting classification";
            return result;
        }
        solid.part = batch.materialPart;
        solid.fitting = fitting;
        if ((!solid.triangles.empty() && (solid.constructionInstance != batch.constructionInstance || solid.constructionCell != batch.constructionCell)) ||
            (batch.assemblyRole == "case-material" && (batch.constructionInstance.empty() || batch.constructionCell.empty()))) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "missing or inconsistent authored construction cell identity";
            return result;
        }
        solid.constructionInstance = batch.constructionInstance;
        solid.constructionCell = batch.constructionCell;
        if (inventory && !solid.role.empty() && solid.role != batch.assemblyRole) {
            StudioMaterialAudit result;
            result.detail = "one material solid has inconsistent authored roles";
            return result;
        }
        solid.id = batch.materialSolid;
        solid.role = batch.assemblyRole;
        const auto ids = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
            std::array<Vec, 3> triangle;
            for (int k = 0; k < 3; ++k)
                triangle[k] = displayPoint(batch.matrix, batch.vertices[ids[i + k]].position);
            solid.triangles.push_back(triangle);
        }
    }
    std::vector<StudioMaterialSolid> solids;
    for (auto& [id, solid] : grouped)
        solids.push_back(std::move(solid));
    if (inventory) {
        *inventory = collectStudioFixedMaterial(solids, studioEngineContacts(mode), *limits, assemblyCaseConstruction(mode));
        return inventory->audit;
    }
    return auditStudioFixedMaterial(solids, studioEngineContacts(mode), assemblyCaseConstruction(mode));
}
} // namespace
StudioMaterialAudit auditStudioEngineFixedMaterial(EngineMode mode, const DisplayPacket& packet) {
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.object = mode == EngineMode::Assembled ? DisplayObject::Body : DisplayObject::Engine;
    request.mode = mode;
    request.effects = false;
    try {
        const auto expected = makeStudioDisplayComponent(mode == EngineMode::Assembled ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
        const auto actualPayload = studioDisplayPayload(packet, request), expectedPayload = studioDisplayPayload(expected, request);
        if (actualPayload.manifest != expectedPayload.manifest || actualPayload.binary != expectedPayload.binary) {
            StudioMaterialAudit result;
            result.status = GeometryStatus::Fail;
            result.detail = "incomplete or altered canonical fixed material inventory";
            return result;
        }
    } catch (const std::invalid_argument& e) {
        StudioMaterialAudit result;
        result.status = GeometryStatus::Fail;
        result.detail = e.what();
        return result;
    }
    return engineFixedMaterial(mode, packet);
}
StudioMaterialAudit auditStudioEngineFixedMaterial(EngineMode mode, const DisplayPacket& packet, const std::vector<StudioMaterialContact>& claimed) {
    const auto expected = studioEngineContacts(mode);
    const auto same = [](Vec a, Vec b) { return a.x == b.x && a.y == b.y && a.z == b.z; };
    if (claimed.size() != expected.size() || !std::equal(claimed.begin(), claimed.end(), expected.begin(), [&](const auto& a, const auto& b) { return a.firstPart == b.firstPart && a.secondPart == b.secondPart && same(a.center, b.center) && same(a.half, b.half); })) {
        StudioMaterialAudit result;
        result.status = GeometryStatus::Fail;
        result.detail = "claimed joint table differs from source connection geometry";
        return result;
    }
    return auditStudioEngineFixedMaterial(mode, packet);
}
StudioMaterialInventory collectStudioEngineFixedMaterial(EngineMode mode, const DisplayPacket& packet,
                                                         const StudioMaterialCollectionLimits& limits) {
    StudioMaterialInventory result;
    result.stage = "canonical-inventory";
    result.mode = static_cast<int>(mode);
    result.sourceInputSha256 = studioDisplaySourceFingerprint();
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.object = mode == EngineMode::Assembled ? DisplayObject::Body : DisplayObject::Engine;
    request.mode = mode;
    request.effects = false;
    StudioDisplayPayload actualPayload, expectedPayload;
    try {
        const auto expected = makeStudioDisplayComponent(mode == EngineMode::Assembled ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
        actualPayload = studioDisplayPayload(packet, request);
        expectedPayload = studioDisplayPayload(expected, request);
    } catch (const std::invalid_argument& e) {
        result.audit.status = GeometryStatus::Fail;
        result.stopReason = result.audit.detail = std::string("invalid canonical fixed material packet: ") + e.what();
        return result;
    }
    result.assetManifestSha256 = vehicle::common::sha256(actualPayload.manifest);
    result.assetBinarySha256 = vehicle::common::sha256(actualPayload.binary);
    if (actualPayload.manifest != expectedPayload.manifest || actualPayload.binary != expectedPayload.binary) {
        result.audit.status = GeometryStatus::Fail;
        result.stopReason = result.audit.detail = "incomplete or altered canonical fixed material inventory";
        return result;
    }
    const auto audit = engineFixedMaterial(mode, packet, &result, &limits);
    result.audit = audit;
    result.mode = static_cast<int>(mode);
    result.canonicalInventory = true;
    result.sourceInputSha256 = studioDisplaySourceFingerprint();
    result.assetManifestSha256 = vehicle::common::sha256(actualPayload.manifest);
    result.assetBinarySha256 = vehicle::common::sha256(actualPayload.binary);
    if (!result.preflightValid)
        result.stopReason = audit.detail;
    return result;
}
namespace {
HoodPackagingAudit enginePackagingWithFixed(EngineMode mode, const DisplayPacket& packet, const StudioMaterialAudit& fixed) {
    AssemblyRequest a;
    a.mode = mode;
    const auto mechanism = makeStudioAssembly(a);
    HoodPackagingAudit result;
    for (const auto& bound : assemblyClearances(mechanism))
        if (bound.lowerBoundM < .001) {
            result.status = "FAIL";
            result.detail = bound.pair;
            return result;
        }
    for (const auto& bound : assemblyMaterialClearances(mechanism))
        if (bound.lowerBoundM < .001) {
            result.status = "FAIL";
            result.detail = bound.pair;
            return result;
        }
    result.fixedMaterialPairs = fixed.pairs;
    result.fixedTriangleTests = fixed.triangleTests;
    result.fixedContainmentTests = fixed.containmentTests;
    if (fixed.status != GeometryStatus::Pass || !fixed.coverageComplete) {
        result.status = fixed.status == GeometryStatus::Pass ? "UNKNOWN" : geometryStatusName(fixed.status);
        result.detail = fixed.coverageComplete ? fixed.detail : "incomplete material coverage: " + fixed.detail;
        result.movingComponent = fixed.firstPart;
        result.fixedComponent = fixed.secondPart;
        result.witnessMoving = fixed.firstWitness;
        result.witnessFixed = fixed.secondWitness;
        return result;
    }
    const auto envelopes = assemblyMovingEnvelopes(mechanism);
    for (const auto& batch : packet) {
        if (batch.assemblyRole == "case-material" || batch.assemblyRole == "bore-liner" || batch.assemblyRole == "bell-material")
            continue;
        if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        const auto indices = studioDisplayIndices(batch);
        for (std::size_t i = 0; i + 2 < indices.size(); i += 3) {
            std::array<Vec, 3> p;
            for (int k = 0; k < 3; ++k)
                p[k] = displayPoint(batch.matrix, batch.vertices[indices[i + k]].position);
            const auto tri = hoodTriangle(p, batch.assemblyRole, .001);
            for (const auto& e : envelopes) {
                const std::string_view id = e.component;
                if (batch.assemblyRole == "crank-hub" && (id == "journal" || id == "crank-web" || id == "crank-pulley"))
                    continue;
                if (batch.assemblyRole == "cam-shaft" && (id == "cam" || id == "cam-shaft") && e.center.y * (p[0].y + p[1].y + p[2].y) > 0)
                    continue;
                if (!hoodBoxesOverlap(tri.low, tri.high, e.center - e.half, e.center + e.half))
                    continue;
                ++result.candidates;
                const auto accessory = std::find_if(mechanism.accessories.begin(), mechanism.accessories.end(), [&](const auto& x) { return std::string_view(x.id) == id; });
                std::array<Vec, 3> dummy{e.center - e.half, e.center + e.half, e.center + Vec{e.half.x, -e.half.y, e.half.z}};
                auto axes = hoodAxes(p, dummy);
                for (int k = 0; k < 3; ++k)
                    for (const Vec axis : std::array<Vec, 3>{{{1, 0, 0}, {0, 1, 0}, {0, 0, 1}}})
                        axes.push_back(cross(p[(k + 1) % 3] - p[k], axis));
                if (accessory != mechanism.accessories.end())
                    for (auto q : p)
                        axes.push_back({0, q.y - e.center.y, q.z - e.center.z});
                double best = -8;
                for (auto axis : axes) {
                    const double n = std::sqrt(dot(axis, axis));
                    if (n < 1e-14)
                        continue;
                    axis = axis * (1 / n);
                    double low = 8, high = -8;
                    for (auto q : p) {
                        const double d = dot(q, axis);
                        low = std::min(low, d);
                        high = std::max(high, d);
                    }
                    const double center = dot(e.center, axis);
                    const double radius = accessory == mechanism.accessories.end() ? std::abs(axis.x) * e.half.x + std::abs(axis.y) * e.half.y + std::abs(axis.z) * e.half.z : .012 * std::abs(axis.x) + (accessory->radiusM + .012) * std::hypot(axis.y, axis.z);
                    best = std::max(best, std::max(low - center - radius, center - radius - high) - 1e-12);
                }
                if (best < .001) {
                    result.detail = "all-phase fitting separation inconclusive";
                    result.movingComponent = e.component;
                    result.fixedComponent = batch.assemblyRole;
                    result.witnessFixed = p;
                    result.witnessNominal = dummy;
                    result.minimumCertifiedGapM = best;
                    return result;
                }
                ++result.certifiedCells;
                result.minimumCertifiedGapM = std::min(result.minimumCertifiedGapM, best);
            }
        }
    }
    result.passed = true;
    result.status = "PASS";
    result.detail = "all-phase mechanism/case/liner/bell certificates; complete fixed material boundaries and containment with finite source-authored unions";
    return result;
}
} // namespace
HoodPackagingAudit auditStudioEnginePackaging(EngineMode mode) {
    StudioDisplayRequest request;
    request.surface = DisplaySurface::ModelStudio;
    request.object = mode == EngineMode::Assembled ? DisplayObject::Body : DisplayObject::Engine;
    request.mode = mode;
    request.effects = false;
    const auto packet = makeStudioDisplayComponent(mode == EngineMode::Assembled ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
    return enginePackagingWithFixed(mode, packet, auditStudioEngineFixedMaterial(mode, packet));
}
StudioEnginePackagingPhase auditStudioEnginePackagingPhase(const StudioMaterialCollectionLimits& limits) {
    StudioEnginePackagingPhase phase;
    std::array<DisplayPacket, 4> packets;
    for (int mode = 0; mode < 4; ++mode) {
        if (std::chrono::steady_clock::now() >= limits.deadline) {
            phase.material.passed = false;
            break;
        }
        StudioDisplayRequest request;
        request.surface = DisplaySurface::ModelStudio;
        request.object = mode == 0 ? DisplayObject::Body : DisplayObject::Engine;
        request.mode = static_cast<EngineMode>(mode);
        request.effects = false;
        try {
            packets[mode] = makeStudioDisplayComponent(mode == 0 ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
            if (!phase.material.append(collectStudioEngineFixedMaterial(request.mode, packets[mode], limits)))
                break;
        } catch (const std::logic_error& error) {
            StudioMaterialInventory blocked;
            blocked.mode = mode;
            blocked.sourceInputSha256 = studioDisplaySourceFingerprint();
            blocked.stage = "source-construction-error";
            blocked.audit.detail = blocked.stopReason = error.what();
            phase.material.append(std::move(blocked));
            break;
        }
    }
    phase.material.passed = phase.material.passed && phase.material.modes.size() == 4;
    if (phase.material.passed)
        for (int mode = 0; mode < 4; ++mode)
            phase.continuous.push_back(enginePackagingWithFixed(static_cast<EngineMode>(mode), packets[mode], phase.material.modes[mode].audit));
    return phase;
}
std::string studioVerifiedAssemblyManifest(const StudioAssembly& a, bool electric) {
    auto json = studioAssemblyManifest(a);
    const std::string hashKey = "\"assemblyHash\":\"";
    const auto hashPosition = json.find(hashKey);
    if (hashPosition == std::string::npos)
        throw std::logic_error("mechanism identity missing");
    const auto mechanismHash = json.substr(hashPosition + hashKey.size(), 64);
    std::string identityBytes = "studio-nominal-vehicle-assembly-2";
    identityBytes.push_back('\0');
    identityBytes += mechanismHash;
    identityBytes += studioDisplaySourceFingerprint();
    identityBytes.push_back(electric ? 1 : 0);
    json.replace(hashPosition + hashKey.size(), 64, vehicle::common::sha256(identityBytes));
    json.pop_back();
    json += ",\"mechanismHash\":\"" + mechanismHash + "\",\"nativeMaterialSourceInputSha256\":\"" + std::string(studioDisplaySourceFingerprint()) + "\",\"powertrainFamily\":\"" + (electric ? "electric-bay" : "i4") + "\"}";
    if (!a.cylinders)
        return json;
    const auto& r = a.request;
    const auto d = r.dimensions;
    const auto& t = r.engineToBody;
    const bool nominal = d.crankRadiusM == crankRadius && d.rodLengthM == rodLength && d.crankHeightM == crankZ &&
                         t.translation.x == 0 && t.translation.y == 0 && t.translation.z == 0 && t.rotation == std::array<double, 4>{1, 0, 0, 0};
    const auto replace = [&](const char* name, const std::string& status) {
        const std::string token = std::string("\"") + name + "\":\"UNKNOWN\"";
        const auto p = json.find(token);
        if (p == std::string::npos)
            throw std::logic_error("assembly manifest audit field missing");
        json.replace(p, token.size(), std::string("\"") + name + "\":\"" + status + '"');
    };
    if (!nominal) {
        replace("engine720SolidCollision", "FAIL");
        replace("hoodPowerPackaging", "UNKNOWN");
        return json;
    }
    static const auto engines = [] {std::array<HoodPackagingAudit,4> out;for(int i=0;i<4;++i)out[i]=auditStudioEnginePackaging(static_cast<EngineMode>(i));return out; }();
    static const auto hoods = [] {std::array<HoodPackagingAudit,2> out;for(int i=0;i<2;++i){StudioDisplayRequest r;r.surface=DisplaySurface::ModelStudio;r.electric=i!=0;r.effects=false;r.crankRadians=0;out[i]=auditStudioHoodPackaging(r,makeStudioDisplay(r));}return out; }();
    const auto& engine = engines.at(static_cast<int>(r.mode));
    const auto& hood = hoods[electric ? 1 : 0];
    replace("engine720SolidCollision", engine.status);
    replace("hoodPowerPackaging", hood.status);
    json.pop_back();
    json += ",\"nominalDomain\":\"" + std::string(nominalAssemblyDomainId) + "\",\"hoodAuditState\":\"nominal-engineering-only\",\"engineCycleAudit\":" + studioHoodPackagingAuditJson(engine) + ",\"hoodPackagingAudit\":" + studioHoodPackagingAuditJson(hood) + '}';
    return json;
}
} // namespace vehicle::studio
