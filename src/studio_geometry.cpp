#include "vehicle/studio_geometry.hpp"
#include "vehicle/common/sha256.hpp"
#include <bit>
#include <iomanip>
#include <limits>
#include <map>
#include <numeric>
#include <set>
#include <sstream>
#include <tuple>

namespace vehicle::studio {
namespace {
std::ostringstream stream() {
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s << std::setprecision(17);
    return s;
}
// Exact signed dyadic arithmetic for the represented binary64 coordinates.
// Limbs are little endian base 2^32; exponent stores the power of two.
struct Dyadic {
    int sign = 0, exponent = 0;
    std::vector<std::uint32_t> limb;
    explicit Dyadic(double value = 0) {
        const auto bits = std::bit_cast<std::uint64_t>(value);
        const auto e = (bits >> 52) & 2047;
        std::uint64_t m = bits & ((std::uint64_t{1} << 52) - 1);
        if (e)
            m |= std::uint64_t{1} << 52;
        if (!m)
            return;
        sign = bits >> 63 ? -1 : 1;
        exponent = e ? int(e) - 1023 - 52 : -1074;
        limb = {std::uint32_t(m), std::uint32_t(m >> 32)};
        trim();
    }
    void trim() {
        while (!limb.empty() && limb.back() == 0)
            limb.pop_back();
        if (limb.empty()) {
            sign = 0;
            exponent = 0;
            return;
        }
        while (limb.front() == 0) {
            limb.erase(limb.begin());
            exponent += 32;
        }
        const int shift = std::countr_zero(limb.front());
        if (shift) {
            for (std::size_t i = 0; i < limb.size(); ++i)
                limb[i] = (limb[i] >> shift) | (i + 1 < limb.size() ? limb[i + 1] << (32 - shift) : 0);
            exponent += shift;
            while (limb.back() == 0)
                limb.pop_back();
        }
    }
};
std::vector<std::uint32_t> aligned(const Dyadic& a, int exponent) {
    if (!a.sign)
        return {};
    const auto shift = unsigned(a.exponent - exponent);
    std::vector<std::uint32_t> v(a.limb.size() + shift / 32 + 1);
    for (std::size_t i = 0; i < a.limb.size(); ++i) {
        const std::uint64_t word = std::uint64_t(a.limb[i]) << (shift % 32);
        v[i + shift / 32] |= std::uint32_t(word);
        v[i + shift / 32 + 1] |= std::uint32_t(word >> 32);
    }
    while (!v.empty() && v.back() == 0)
        v.pop_back();
    return v;
}
Dyadic operator-(Dyadic a) {
    a.sign = -a.sign;
    return a;
}
Dyadic operator+(const Dyadic& a, const Dyadic& b) {
    if (!a.sign)
        return b;
    if (!b.sign)
        return a;
    Dyadic r;
    r.exponent = std::min(a.exponent, b.exponent);
    auto x = aligned(a, r.exponent), y = aligned(b, r.exponent);
    if (a.sign == b.sign) {
        const auto n = std::max(x.size(), y.size());
        x.resize(n);
        y.resize(n);
        r.limb.resize(n + 1);
        std::uint64_t carry = 0;
        for (std::size_t i = 0; i < n; ++i) {
            carry += std::uint64_t(x[i]) + y[i];
            r.limb[i] = std::uint32_t(carry);
            carry >>= 32;
        }
        r.limb[n] = std::uint32_t(carry);
        r.sign = a.sign;
    } else {
        const bool smaller = x.size() != y.size() ? x.size() < y.size() : std::lexicographical_compare(x.rbegin(), x.rend(), y.rbegin(), y.rend());
        if (smaller)
            std::swap(x, y);
        r.sign = smaller ? b.sign : a.sign;
        y.resize(x.size());
        r.limb.resize(x.size());
        std::uint64_t borrow = 0;
        for (std::size_t i = 0; i < x.size(); ++i) {
            const auto sub = std::uint64_t(y[i]) + borrow;
            r.limb[i] = std::uint32_t(std::uint64_t(x[i]) - sub);
            borrow = std::uint64_t(x[i]) < sub;
        }
    }
    r.trim();
    return r;
}
Dyadic operator-(const Dyadic& a, const Dyadic& b) {
    return a + -b;
}
Dyadic operator*(const Dyadic& a, const Dyadic& b) {
    Dyadic r;
    if (!a.sign || !b.sign)
        return r;
    r.sign = a.sign * b.sign;
    r.exponent = a.exponent + b.exponent;
    r.limb.resize(a.limb.size() + b.limb.size());
    for (std::size_t i = 0; i < a.limb.size(); ++i) {
        std::uint64_t carry = 0;
        for (std::size_t j = 0; j < b.limb.size(); ++j) {
            const auto word = std::uint64_t(a.limb[i]) * b.limb[j] + r.limb[i + j] + carry;
            r.limb[i + j] = std::uint32_t(word);
            carry = word >> 32;
        }
        r.limb[i + b.limb.size()] = std::uint32_t(carry);
    }
    r.trim();
    return r;
}
int orient2(double ax, double ay, double bx, double by, double cx, double cy) {
    // Exact represented-coordinate identities, not epsilon tests. Caps and
    // shared mesh endpoints otherwise allocate dyadic limbs to prove zero.
    if ((ax == bx && ay == by) || (ax == cx && ay == cy) || (bx == cx && by == cy) ||
        (ax == bx && bx == cx) || (ay == by && by == cy))
        return 0;
    const double a = (ax - cx) * (by - cy), b = (ay - cy) * (bx - cx), d = a - b;
    const double bound = 16 * std::numeric_limits<double>::epsilon() * (std::abs(a) + std::abs(b)) + 64 * std::numeric_limits<double>::denorm_min();
    if (std::abs(d) > bound)
        return d > 0 ? 1 : -1;
    return ((Dyadic(ax) - Dyadic(cx)) * (Dyadic(by) - Dyadic(cy)) -
            (Dyadic(ay) - Dyadic(cy)) * (Dyadic(bx) - Dyadic(cx)))
        .sign;
}
int orient3(Vec a, Vec b, Vec c, Vec d) {
    const auto equal = [](Vec p, Vec q) { return p.x == q.x && p.y == q.y && p.z == q.z; };
    if (equal(a, b) || equal(a, c) || equal(a, d) || equal(b, c) || equal(b, d) || equal(c, d) ||
        (a.x == b.x && b.x == c.x && c.x == d.x) ||
        (a.y == b.y && b.y == c.y && c.y == d.y) ||
        (a.z == b.z && b.z == c.z && c.z == d.z))
        return 0;
    const Vec x = a - d, y = b - d, z = c - d;
    const double det = dot(x, cross(y, z));
    const double permanent = std::abs(x.x) * (std::abs(y.y * z.z) + std::abs(y.z * z.y)) +
                             std::abs(x.y) * (std::abs(y.z * z.x) + std::abs(y.x * z.z)) +
                             std::abs(x.z) * (std::abs(y.x * z.y) + std::abs(y.y * z.x));
    const double bound = 64 * std::numeric_limits<double>::epsilon() * permanent + 64 * std::numeric_limits<double>::denorm_min();
    if (std::abs(det) > bound)
        return det > 0 ? 1 : -1;
    const auto xx = Dyadic(a.x) - Dyadic(d.x), xy = Dyadic(a.y) - Dyadic(d.y), xz = Dyadic(a.z) - Dyadic(d.z);
    const auto yx = Dyadic(b.x) - Dyadic(d.x), yy = Dyadic(b.y) - Dyadic(d.y), yz = Dyadic(b.z) - Dyadic(d.z);
    const auto zx = Dyadic(c.x) - Dyadic(d.x), zy = Dyadic(c.y) - Dyadic(d.y), zz = Dyadic(c.z) - Dyadic(d.z);
    return (xx * (yy * zz - yz * zy) + xy * (yz * zx - yx * zz) + xz * (yx * zy - yy * zx)).sign;
}
Vec project(Vec a, int axis) {
    return axis == 0 ? Vec{a.y, a.z, 0} : axis == 1 ? Vec{a.x, a.z, 0}
                                                    : Vec{a.x, a.y, 0};
}
int o2(Vec a, Vec b, Vec c) {
    return orient2(a.x, a.y, b.x, b.y, c.x, c.y);
}
bool inside2(Vec p, const std::array<Vec, 3>& t) {
    const int a = o2(t[0], t[1], p), b = o2(t[1], t[2], p), c = o2(t[2], t[0], p);
    return (a >= 0 && b >= 0 && c >= 0) || (a <= 0 && b <= 0 && c <= 0);
}
bool same(Vec a, Vec b) {
    return a.x == b.x && a.y == b.y && a.z == b.z;
}
bool onSegment(Vec a, Vec b, Vec p) {
    return o2(a, b, p) == 0 && p.x >= std::min(a.x, b.x) && p.x <= std::max(a.x, b.x) &&
           p.y >= std::min(a.y, b.y) && p.y <= std::max(a.y, b.y);
}
bool segmentCross2(Vec a, Vec b, Vec c, Vec d) {
    const int x = o2(a, b, c), y = o2(a, b, d), z = o2(c, d, a), w = o2(c, d, b);
    return x * y < 0 && z * w < 0;
}
int projectionAxis(const std::array<Vec, 3>& t) {
    const auto n = cross(t[1] - t[0], t[2] - t[0]);
    return std::abs(n.x) > std::abs(n.y) ? (std::abs(n.x) > std::abs(n.z) ? 0 : 2) : (std::abs(n.y) > std::abs(n.z) ? 1 : 2);
}
// Returns true for contact beyond the exact common indexed simplex. Shared-vertex
// pairs are tested too; adjacency is never a blanket collision exemption.
bool intersects(const std::array<Vec, 3>& a, const std::array<Vec, 3>& b,
                const StudioFace& fa, const StudioFace& fb) {
    const auto shared = [&](int i, int j) { return fa.component == fb.component && fa.vertex[i] == fb.vertex[j]; };
    const auto edgeAgainst = [&](const std::array<Vec, 3>& x, const std::array<Vec, 3>& t, bool reverse) {
        const int axis = projectionAxis(t);
        const std::array<Vec, 3> tp{project(t[0], axis), project(t[1], axis), project(t[2], axis)};
        const auto common = [&](int i, int j) { return reverse ? shared(j, i) : shared(i, j); };
        for (int i = 0; i < 3; ++i) {
            const int k = (i + 1) % 3, s = orient3(t[0], t[1], t[2], x[i]), e = orient3(t[0], t[1], t[2], x[k]);
            if (s * e > 0)
                continue;
            if (s * e < 0) {
                const int u = orient3(x[i], x[k], t[0], t[1]), v = orient3(x[i], x[k], t[1], t[2]), w = orient3(x[i], x[k], t[2], t[0]);
                if ((u >= 0 && v >= 0 && w >= 0) || (u <= 0 && v <= 0 && w <= 0))
                    return true;
            }
            if (s == 0) {
                bool allowed = false;
                for (int j = 0; j < 3; ++j)
                    allowed = allowed || common(i, j);
                if (!allowed && inside2(project(x[i], axis), tp))
                    return true;
            }
            if (s == 0 && e == 0) {
                const Vec p = project(x[i], axis), q = project(x[k], axis);
                for (int j = 0; j < 3; ++j) {
                    const int l = (j + 1) % 3;
                    if (segmentCross2(p, q, tp[j], tp[l]))
                        return true;
                    // A collinear overlap is allowed only along the shared edge.
                    const bool commonEdge = (common(i, j) && common(k, l)) || (common(i, l) && common(k, j));
                    if (!commonEdge) {
                        if (onSegment(p, q, tp[j]) && !same(tp[j], p) && !same(tp[j], q))
                            return true;
                        if (onSegment(tp[j], tp[l], p) && !same(p, tp[j]) && !same(p, tp[l]))
                            return true;
                    }
                }
            }
        }
        return false;
    };
    return edgeAgainst(a, b, false) || edgeAgainst(b, a, true);
}
struct Bounds {
    Vec low{8, 8, 8}, high{-8, -8, -8};
};
void extend(Bounds& b, Vec p) {
    b.low = {std::min(b.low.x, p.x), std::min(b.low.y, p.y), std::min(b.low.z, p.z)};
    b.high = {std::max(b.high.x, p.x), std::max(b.high.y, p.y), std::max(b.high.z, p.z)};
}
bool overlaps(const Bounds& a, const Bounds& b) {
    return a.low.x <= b.high.x && b.low.x <= a.high.x && a.low.y <= b.high.y && b.low.y <= a.high.y && a.low.z <= b.high.z && b.low.z <= a.high.z;
}
// Requires a closed, nondegenerate, intersection-free body. PASS means outside.
GeometryStatus outsideBody(Vec p, const StudioGeometry& g, const std::vector<std::array<Vec, 3>>& triangles) {
    Bounds body;
    for (std::size_t i = 0; i < g.faces.size(); ++i)
        if (g.faces[i].component == 0)
            for (auto v : triangles[i])
                extend(body, v);
    if (p.x < body.low.x || p.x > body.high.x || p.y < body.low.y || p.y > body.high.y || p.z < body.low.z || p.z > body.high.z)
        return GeometryStatus::Pass;
    const Vec outer{body.high.x + 1, body.high.y + 1, body.high.z + 1};
    if (!std::isfinite(outer.x) || !std::isfinite(outer.y) || !std::isfinite(outer.z) || outer.x <= body.high.x || outer.y <= body.high.y || outer.z <= body.high.z)
        return GeometryStatus::Unknown;
    // Each endpoint is provably outside the body bounds. Never count an edge,
    // vertex or coplanar hit: retry a deterministic direction without epsilon.
    for (const Vec q : std::array<Vec, 7>{{{outer.x, p.y, p.z}, {p.x, outer.y, p.z}, {p.x, p.y, outer.z}, outer, {outer.x, body.low.y, p.z}, {p.x, outer.y, body.low.z}, {body.low.x, p.y, outer.z}}}) {
        std::size_t crossings = 0;
        bool ambiguous = false;
        for (std::size_t i = 0; i < g.faces.size(); ++i) {
            if (g.faces[i].component != 0)
                continue;
            const auto& t = triangles[i];
            const int s = orient3(t[0], t[1], t[2], p), e = orient3(t[0], t[1], t[2], q);
            if (s == 0) {
                const int axis = projectionAxis(t);
                if (inside2(project(p, axis), {project(t[0], axis), project(t[1], axis), project(t[2], axis)}))
                    return GeometryStatus::Unknown;
                if (e == 0) {
                    ambiguous = true;
                    break;
                }
            }
            if (s * e >= 0)
                continue;
            const int a = orient3(p, q, t[0], t[1]), b = orient3(p, q, t[1], t[2]), c = orient3(p, q, t[2], t[0]);
            if ((a >= 0 && b >= 0 && c >= 0) || (a <= 0 && b <= 0 && c <= 0)) {
                if (a == 0 || b == 0 || c == 0) {
                    ambiguous = true;
                    break;
                }
                ++crossings;
            }
        }
        if (!ambiguous)
            return crossings % 2 ? GeometryStatus::Fail : GeometryStatus::Pass;
    }
    return GeometryStatus::Unknown;
}
std::vector<double> events(std::vector<double> knots, double density) {
    std::sort(knots.begin(), knots.end());
    knots.erase(std::unique(knots.begin(), knots.end()), knots.end());
    std::vector<double> out;
    for (std::size_t i = 0; i + 1 < knots.size(); ++i) {
        const int n = std::max(1, int(std::ceil((knots[i + 1] - knots[i]) * density)));
        for (int j = 0; j < n; ++j)
            out.push_back(j == 0 ? knots[i] : knots[i] + (knots[i + 1] - knots[i]) * j / n);
    }
    out.push_back(knots.back());
    return out;
}

std::string quotedAscii(const std::string& value) {
    // Producer IDs and appearance profile names are ASCII, hence already NFC.
    for (unsigned char c : value)
        if (c < 32 || c > 126)
            throw std::invalid_argument("studio identity requires printable ASCII IDs");
    auto s = stream();
    s << std::quoted(value);
    return s.str();
}
std::string object(const std::map<std::string, std::string>& fields) {
    std::string out = "{";
    for (const auto& [key, value] : fields) {
        if (out.size() > 1)
            out += ',';
        out += quotedAscii(key) + ':' + value;
    }
    return out + '}';
}
void appendLe(std::string& bytes, std::uint64_t value, int width) {
    for (int i = 0; i < width; ++i)
        bytes.push_back(char((value >> (8 * i)) & 255));
}
std::uint64_t floatBits(double value) {
    if (!std::isfinite(value))
        throw std::invalid_argument("non-finite studio identity coordinate");
    return std::bit_cast<std::uint64_t>(value == 0 ? 0. : value);
}
std::string floatHex(double value) {
    constexpr char digits[] = "0123456789abcdef";
    const auto bits = floatBits(value);
    std::string out = "\"";
    for (int i = 0; i < 8; ++i) {
        const auto byte = (bits >> (8 * i)) & 255;
        out += digits[byte >> 4];
        out += digits[byte & 15];
    }
    return out + '"';
}
std::string floatArray(const std::vector<double>& values) {
    std::string out = "[";
    for (double value : values) {
        if (out.size() > 1)
            out += ',';
        out += floatHex(value);
    }
    return out + ']';
}
std::string domainHash(const std::string& domain, const std::string& bytes) {
    return common::sha256(domain + std::string(1, '\0') + bytes);
}
std::string canonicalParameters(const StudioGeometry& g) {
    std::string stations = "[";
    for (const auto& k : roofStations) {
        if (stations.size() > 1)
            stations += ',';
        stations += floatArray({k.x, k.z, k.slope});
    }
    return object({{"archEndpointBlendWidthM", floatHex(.005)}, {"capRows", "12"}, {"diagnosticClearanceM", floatHex(diagnosticClearanceM)}, {"floorZ_M", floatHex(.245)}, {"roofStations", stations + ']'}, {"sideRows", "12"}, {"source", "\"assumed\""}, {"tDensity", "16"}, {"tEvents", floatArray(g.tEvents)}, {"tyreRadii", floatArray({.275, .075})}, {"tyreSamples", "[64,16]"}, {"wellInnerHalfWidthM", floatHex(.68)}, {"wheelCenter", floatArray({wheelX, wheelY, .35})}, {"xDensity", "24"}, {"xEvents", floatArray(g.xEvents)}});
}
std::string canonicalAssembly(const StudioGeometry& g) {
    std::map<std::string, std::string> sorted;
    for (std::size_t i = 0; i < g.components.size(); ++i) {
        const auto& c = g.components[i];
        const auto part = object({{"id", quotedAscii(c.name)}, {"index", std::to_string(i)}, {"instantiated", "true"}, {"parent", "\"body-B\""}, {"quaternionWxyz", floatArray({1, 0, 0, 0})}, {"role", quotedAscii(c.role)}, {"translationM", floatArray({c.translation.x, c.translation.y, c.translation.z})}, {"version", quotedAscii(engineeringBodyId)}});
        if (!sorted.emplace(c.name, part).second)
            throw std::invalid_argument("duplicate studio component ID");
    }
    std::string parts = "[";
    for (const auto& [name, part] : sorted) {
        if (parts.size() > 1)
            parts += ',';
        parts += part;
    }
    return object({{"components", parts + ']'},
                   {"contactPolicy", "\"nominal tyre-ground z=0; no other contact exemptions\""},
                   {"frame", "\"right-handed B; X forward; Y left; Z up; column vectors; SI m\""},
                   {"hoodDegrees", floatHex(0)},
                   {"motionDomains", object({{"steering", "null"}, {"suspension", "null"}, {"wheelRotationRad", floatArray({0, 2 * pi})}})},
                   {"schema", "\"studio-assembly-1\""},
                   {"state", "\"studio-closed-hood-assembled-v1\""},
                   {"teachingTransformsApplied", "false"},
                   {"wheelPhaseRad", floatHex(0)}});
}
struct Identity {
    std::map<std::string, std::string> payloads;
    std::map<std::string, std::string> manifest;
};
Identity identity(const StudioGeometry& g, const std::string& appearance) {
    Identity id;
    auto& p = id.payloads;
    auto& vertices = p["vertices.f64le"];
    appendLe(vertices, g.vertices.size(), 8);
    for (const auto& v : g.vertices)
        for (double value : {v.x, v.y, v.z})
            appendLe(vertices, floatBits(value), 8);
    auto& indices = p["triangles.u32le"];
    appendLe(indices, g.faces.size(), 8);
    for (const auto& f : g.faces)
        for (auto value : {f.vertex[0], f.vertex[1], f.vertex[2], f.component, std::uint32_t(f.patch)})
            appendLe(indices, value, 4);
    p["assembly.canonical.json"] = canonicalAssembly(g);
    const auto assemblyHash = domainHash("studio-assembly-1", p.at("assembly.canonical.json"));
    const auto descriptor = [&](const std::string& path, const std::string& encoding) {
        return object({{"byteLength", std::to_string(p.at(path).size())}, {"encoding", quotedAscii(encoding)}, {"path", quotedAscii(path)}, {"sha256", quotedAscii(common::sha256(p.at(path)))}});
    };
    p["scientific.canonical.json"] = object({{"assemblyHash", quotedAscii(assemblyHash)},
                                             {"geometryId", quotedAscii(engineeringBodyId)},
                                             {"inputSha256", quotedAscii(VEHICLE_STUDIO_SOURCE_SHA256)},
                                             {"parameters", canonicalParameters(g)},
                                             {"profile", quotedAscii(geometryProfile)},
                                             {"railPolicy", "\"one x/t event table; shared indices; no tolerance weld\""},
                                             {"schema", "\"studio-scientific-1\""},
                                             {"triangles", descriptor("triangles.u32le", "uint64-le count; uint32-le [a,b,c,component,patch]")},
                                             {"vertices", descriptor("vertices.f64le", "uint64-le count; binary64-le [x,y,z]; negative zero normalized")}});
    const auto scientificHash = domainHash("studio-scientific-1", p.at("scientific.canonical.json"));
    p["appearance.canonical.json"] = object({{"colorSpace", "\"sRGB\""},
                                             {"profile", quotedAscii(appearance)},
                                             {"schema", "\"studio-appearance-1\""}});
    const auto appearanceHash = domainHash("studio-appearance-1", p.at("appearance.canonical.json"));
    id.manifest = {{"appearanceHash", quotedAscii(appearanceHash)}, {"assemblyHash", quotedAscii(assemblyHash)}, {"boundaryRoles", object({{"closed_body", "\"external packaging envelope, not material volume\""}, {"coolingOpenings", "\"sealed body boundary; decorative grilles excluded\""}, {"wheelWell", "\"connected lip-roof, inner wall and floor rails\""}})}, {"build", object({{"compiler", quotedAscii(__VERSION__)}, {"geometryInputSha256", quotedAscii(VEHICLE_STUDIO_SOURCE_SHA256)}})}, {"engineeringState", "\"closed\""}, {"excludedFromEngineeringBoundary", "[\"decorative trim, mirrors, exhaust, rims and calipers\",\"cabin, inner skins, hinges and powertrain solids\"]"}, {"geometryId", quotedAscii(engineeringBodyId)}, {"mapEligible", "false"}, {"parentDisplayIdentity", quotedAscii(bodyId)}, {"producer", "\"vehicle::studio::makeStudioGeometry\""}, {"profile", quotedAscii(geometryProfile)}, {"repair", object({{"archEndpointOriginalJumpM", floatHex(.105)}, {"blendWidthM", floatHex(.005)}, {"topAndWheelCentersMoved", "false"}})}, {"samplingError", "\"piecewise-planar indexed master; not smooth CAD; sampled deviation in producer tests\""}, {"schema", "2"}, {"scientificGeometryHash", quotedAscii(scientificHash)}, {"scientificValidation", "\"unvalidated\""}, {"solverReady", "false"}, {"source", object({{"header", "\"include/vehicle/studio_geometry.hpp\""}, {"implementation", "\"src/studio_geometry.cpp\""}, {"inputSha256", quotedAscii(VEHICLE_STUDIO_SOURCE_SHA256)}, {"surfaceParameters", "\"include/vehicle/studio_model.hpp\""}})}, {"teachingTransformsApplied", "false"}, {"triangleCount", std::to_string(g.faces.size())}, {"vertexCount", std::to_string(g.vertices.size())}};
    std::string files = "[";
    for (const auto& [path, bytes] : p) {
        if (files.size() > 1)
            files += ',';
        files += object({{"byteLength", std::to_string(bytes.size())}, {"path", quotedAscii(path)}, {"sha256", quotedAscii(common::sha256(bytes))}});
    }
    // Manifest fields are included directly, excluding only the self-referential
    // packageHash. Inspection decimal JSON and screenshots are derived artifacts.
    p["package.canonical.json"] = object({{"files", files + ']'}, {"manifest", object(id.manifest)}, {"schema", "\"studio-package-1\""}});
    id.manifest["packageHash"] = quotedAscii(domainHash("studio-package-1", p.at("package.canonical.json")));
    return id;
}
} // namespace

double engineeringArch(double x) {
    double z = .245;
    for (double axle : {-wheelX, wheelX}) {
        const double d = std::abs(x - axle);
        if (d < .425) {
            const double h = .35 + std::sqrt(std::max(0., .425 * .425 - d * d));
            const double t = std::clamp((.425 - d) / .005, 0., 1.);
            z = std::max(z, .245 + (h - .245) * t * t * (3 - 2 * t));
        }
    }
    return z;
}
StudioGeometry makeStudioGeometry() {
    StudioGeometry g;
    g.components.push_back({"closed_body", "external-packaging-boundary", {}});
    std::vector<double> xs{-2.35, -1.75, -1.65, -1.18, -1.05, -.82, -.45, -.285, -.215, .30, .36, .48, .94, .98, 1.02, 1.55, 1.82, 2.26, 2.35, -1.82};
    for (double a : {-wheelX, wheelX})
        for (double d : {-.425, -.424, -.423, -.422, -.421, -.420, -.35, 0., .35, .420, .421, .422, .423, .424, .425})
            xs.push_back(double(std::llround(a * 1000) + std::llround(d * 1000)) / 1000);
    g.xEvents = events(xs, 24);
    g.tEvents = events({-1, -.96, -.78, -.76, -.73, 0, .73, .76, .78, .96, 1}, 16);
    // Reuse exact coordinate indices only within each component. No tolerance
    // weld, bucket rounding, or cross-component aggregation is performed.
    std::map<std::tuple<double, double, double>, std::uint32_t> indices;
    auto index = [&](Vec p) {auto key=std::tuple{p.x==0?0.:p.x,p.y==0?0.:p.y,p.z==0?0.:p.z};const auto [it,newPoint]=indices.emplace(key,std::uint32_t(g.vertices.size()));if(newPoint)g.vertices.push_back(p);return it->second; };
    std::uint32_t component = 0;
    auto triangle = [&](std::uint32_t a, std::uint32_t b, std::uint32_t c, BodyPatch patch) {if(a!=b&&b!=c&&a!=c)g.faces.push_back({{a,b,c},component,patch}); };
    auto grid = [&](const std::vector<double>& us, const std::vector<double>& vs, auto surface, auto category, bool reverse) {
        std::vector<std::uint32_t> ids;
        for (double u : us)
            for (double v : vs)
                ids.push_back(index(surface(u, v)));
        const auto at = [&](std::size_t i, std::size_t j) { return ids[i * vs.size() + j]; };
        for (std::size_t i = 0; i + 1 < us.size(); ++i)
            for (std::size_t j = 0; j + 1 < vs.size(); ++j) {
                auto a = at(i, j), b = at(i + 1, j), c = at(i + 1, j + 1), d = at(i, j + 1);
                if (reverse)
                    std::swap(b, d);
                const auto patch = category((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2);
                triangle(a, b, c, patch);
                triangle(a, c, d, patch);
            }
    };
    const auto category = [](double x, double t) { return hoodAt(x, t) ? BodyPatch::Hood : glassAt(x, t) ? BodyPatch::Glass
                                                                                                         : BodyPatch::Paint; };
    grid(g.xEvents, g.tEvents, [](double x, double t) { return top(x, t); }, category, false);
    const auto us = events({0, 1}, 12);
    const auto fixed = [](BodyPatch p) { return [=](double, double) { return p; }; };
    auto flank = [](double x, double u, double sign) {if(u==1)return top(x,sign);auto p=side(x,u,sign);p.z=engineeringArch(x)+(shoulder(x)-engineeringArch(x))*u;return p; };
    auto inner = [&](double x, double sign) {const auto p=flank(x,0,sign);return Vec{p.x,sign*(.68*(1-endBlend(x))+std::abs(p.y)*endBlend(x)),.245}; };
    for (double sign : {-1., 1.}) {
        grid(g.xEvents, us, [&](double x, double u) { return flank(x, u, sign); }, fixed(BodyPatch::Side), sign > 0);
        grid(g.xEvents, std::vector<double>{0, 1}, [&](double x, double u) {auto a=flank(x,0,sign),b=inner(x,sign);b.z=a.z;return u==0?a:b; }, fixed(BodyPatch::WheelWell), sign < 0);
        grid(g.xEvents, std::vector<double>{0, 1}, [&](double x, double u) {auto a=inner(x,sign),b=a;b.z=engineeringArch(x);return u==0?a:b; }, fixed(BodyPatch::WheelWell), sign > 0);
    }
    auto floor = [&](double x, double t) {const auto a=inner(x,1);return Vec{x-std::copysign(endBlend(x)*(.08+.20*std::pow(t,4)),x),a.y*t,.245}; };
    // End floor rails coincide exactly with endFace(x,0,t); interior transitions
    // preserve the authored rounded overhang without an isolated bottom box.
    grid(g.xEvents, g.tEvents, floor, fixed(BodyPatch::Floor), true);
    for (double x : {-2.35, 2.35})
        grid(us, g.tEvents, [&](double u, double t) {if(u==1)return top(x,t);if(u==0)return floor(x,t);if(t==-1||t==1)return flank(x,u,t);return endFace(x,u,t); }, fixed(BodyPatch::End), x > 0);
    for (double x : {wheelX, -wheelX})
        for (double y : {wheelY, -wheelY}) {
            component = std::uint32_t(g.components.size());
            g.components.push_back({std::string("tyre_") + (x > 0 ? "F" : "R") + (y > 0 ? "L" : "R"), "external-tyre-surface", {x, y, .35}});
            indices.clear();
            std::array<std::array<std::uint32_t, 16>, 64> ids{};
            for (int i = 0; i < 64; ++i)
                for (int j = 0; j < 16; ++j) {
                    const double a = 2 * pi * i / 64, b = 2 * pi * j / 16, r = .275 + .075 * std::cos(b);
                    ids[i][j] = index({r * std::cos(a), .075 * std::sin(b), r * std::sin(a)});
                }
            for (int i = 0; i < 64; ++i)
                for (int j = 0; j < 16; ++j) {
                    const auto a = ids[i][j], b = ids[(i + 1) % 64][j], c = ids[(i + 1) % 64][(j + 1) % 16], d = ids[i][(j + 1) % 16];
                    triangle(a, c, b, BodyPatch::Tyre);
                    triangle(a, d, c, BodyPatch::Tyre);
                }
        }
    return g;
}
const StudioGeometry& studioGeometry() {
    static const auto g = makeStudioGeometry();
    return g;
}
bool studioTriangleIntersection(const std::array<Vec, 3>& a, const std::array<Vec, 3>& b, bool allowSharedBoundary) {
    StudioFace fa{{0, 1, 2}, 0, BodyPatch::Hood}, fb{{3, 4, 5}, 0, BodyPatch::Paint};
    if (allowSharedBoundary)
        for (int i = 0; i < 3; ++i)
            for (int j = 0; j < 3; ++j)
                if (same(a[i], b[j]))
                    fb.vertex[j] = fa.vertex[i];
    return intersects(a, b, fa, fb);
}
namespace {
using MaterialTriangle = std::array<Vec, 3>;
using MaterialPolygon = std::vector<Vec>;
double materialCoordinate(Vec p, int axis) {
    return axis == 0 ? p.x : axis == 1 ? p.y
                                       : p.z;
}
bool materialInBox(Vec p, Vec lo, Vec hi) {
    return p.x >= lo.x && p.x <= hi.x && p.y >= lo.y && p.y <= hi.y && p.z >= lo.z && p.z <= hi.z;
}
Bounds materialBounds(const std::vector<MaterialTriangle>& triangles) {
    Bounds b;
    for (const auto& t : triangles)
        for (auto p : t)
            extend(b, p);
    return b;
}
// PASS outside, FAIL inside, UNKNOWN on the boundary or ambiguous rays.
GeometryStatus materialOutside(Vec p, const StudioMaterialSolid& solid, const Bounds& b) {
    if (!materialInBox(p, b.low, b.high))
        return GeometryStatus::Pass;
    const Vec outer = b.high + Vec{1, 1, 1};
    for (const Vec q : std::array<Vec, 7>{{{outer.x, p.y, p.z}, {p.x, outer.y, p.z}, {p.x, p.y, outer.z}, outer, {outer.x, b.low.y, p.z}, {p.x, outer.y, b.low.z}, {b.low.x, p.y, outer.z}}}) {
        std::size_t crossings = 0;
        bool ambiguous = false;
        for (const auto& t : solid.triangles) {
            const int s = orient3(t[0], t[1], t[2], p), e = orient3(t[0], t[1], t[2], q);
            if (s == 0) {
                const int axis = projectionAxis(t);
                if (inside2(project(p, axis), {project(t[0], axis), project(t[1], axis), project(t[2], axis)}))
                    return GeometryStatus::Unknown;
                if (e == 0) {
                    ambiguous = true;
                    break;
                }
            }
            if (s * e >= 0)
                continue;
            const int x = orient3(p, q, t[0], t[1]), y = orient3(p, q, t[1], t[2]), z = orient3(p, q, t[2], t[0]);
            if ((x >= 0 && y >= 0 && z >= 0) || (x <= 0 && y <= 0 && z <= 0)) {
                if (x == 0 || y == 0 || z == 0) {
                    ambiguous = true;
                    break;
                }
                ++crossings;
            }
        }
        if (!ambiguous)
            return crossings % 2 ? GeometryStatus::Fail : GeometryStatus::Pass;
    }
    return GeometryStatus::Unknown;
}
MaterialPolygon materialClip(const MaterialPolygon& p, int axis, double plane, bool greater, bool& uncertain) {
    MaterialPolygon out;
    if (p.empty())
        return out;
    for (std::size_t i = 0; i < p.size(); ++i) {
        const auto a = p[i], b = p[(i + 1) % p.size()];
        const double ac = materialCoordinate(a, axis), bc = materialCoordinate(b, axis);
        const bool ia = greater ? ac >= plane : ac <= plane, ib = greater ? bc >= plane : bc <= plane;
        if (ia)
            out.push_back(a);
        if (ia != ib) {
            // Exact endpoint hits need no interpolation. A rounded interior
            // ratio of zero/one cannot certify removal of occupied material.
            if (ac == plane || bc == plane) {
                out.push_back(ac == plane ? a : b);
                continue;
            }
            const long double da = static_cast<long double>(ac) - plane, db = static_cast<long double>(bc) - plane;
            const double ratio = static_cast<double>(da / (da - db));
            if (!std::isfinite(ratio) || ratio <= 0 || ratio >= 1) {
                uncertain = true;
                return {};
            }
            Vec q = a + (b - a) * static_cast<double>(ratio);
            if (axis == 0)
                q.x = plane;
            if (axis == 1)
                q.y = plane;
            if (axis == 2)
                q.z = plane;
            if (!std::isfinite(q.x) || !std::isfinite(q.y) || !std::isfinite(q.z)) {
                uncertain = true;
                return {};
            }
            out.push_back(q);
        }
    }
    return out;
}
std::optional<std::vector<MaterialTriangle>> materialOutsideContacts(const MaterialTriangle& t, const std::vector<const StudioMaterialContact*>& contacts) {
    if (contacts.empty())
        return std::vector<MaterialTriangle>{t}; // Preserve the validated source, including subnormal areas.
    bool uncertain = false;
    std::vector<MaterialPolygon> patches{{t.begin(), t.end()}};
    for (const auto* contact : contacts) {
        std::vector<MaterialPolygon> remaining;
        // Shrink, never enlarge, the permitted region by the unchanged projection
        // guard. Interpolation roundoff cannot erase an unapproved intrusion.
        const Vec lo = contact->center - contact->half + Vec{1e-12, 1e-12, 1e-12};
        const Vec hi = contact->center + contact->half - Vec{1e-12, 1e-12, 1e-12};
        for (auto patch : patches) {
            for (int axis = 0; axis < 3 && !patch.empty(); ++axis) {
                auto outside = materialClip(patch, axis, materialCoordinate(lo, axis), false, uncertain);
                if (outside.size() >= 3)
                    remaining.push_back(std::move(outside));
                patch = materialClip(patch, axis, materialCoordinate(lo, axis), true, uncertain);
                outside = materialClip(patch, axis, materialCoordinate(hi, axis), true, uncertain);
                if (outside.size() >= 3)
                    remaining.push_back(std::move(outside));
                patch = materialClip(patch, axis, materialCoordinate(hi, axis), false, uncertain);
            }
            if (uncertain)
                return std::nullopt;
        }
        patches = std::move(remaining);
    }
    std::vector<MaterialTriangle> triangles;
    for (const auto& patch : patches)
        for (std::size_t i = 1; i + 1 < patch.size(); ++i) {
            MaterialTriangle face{patch[0], patch[i], patch[i + 1]};
            // Exact represented-coordinate projected area, not a squared
            // floating normal that can underflow for nonzero fragments.
            if (orient2(face[0].x, face[0].y, face[1].x, face[1].y, face[2].x, face[2].y) != 0 ||
                orient2(face[0].y, face[0].z, face[1].y, face[1].z, face[2].y, face[2].z) != 0 ||
                orient2(face[0].z, face[0].x, face[1].z, face[1].x, face[2].z, face[2].x) != 0)
                triangles.push_back(face);
        }
    return triangles;
}
bool materialReachesContact(const StudioMaterialSolid& solid, const Bounds& bounds, const StudioMaterialContact& contact) {
    const auto lo = contact.center - contact.half, hi = contact.center + contact.half;
    const Bounds region{lo, hi};
    // AABB is only a conservative candidate filter. An overlapping box never
    // establishes engagement: the exact boundary/containment path still runs.
    if (!overlaps(bounds, region))
        return false;
    const Vec corners[]{lo, {hi.x, lo.y, lo.z}, {hi.x, hi.y, lo.z}, {lo.x, hi.y, lo.z}, {lo.x, lo.y, hi.z}, {hi.x, lo.y, hi.z}, hi, {lo.x, hi.y, hi.z}};
    constexpr int faces[][3]{{0, 1, 2}, {0, 2, 3}, {4, 6, 5}, {4, 7, 6}, {0, 4, 5}, {0, 5, 1}, {1, 5, 6}, {1, 6, 2}, {2, 6, 7}, {2, 7, 3}, {3, 7, 4}, {3, 4, 0}};
    for (const auto& t : solid.triangles) {
        Bounds triangleBounds;
        for (auto p : t)
            extend(triangleBounds, p);
        if (!overlaps(triangleBounds, region))
            continue;
        for (auto p : t)
            if (materialInBox(p, lo, hi))
                return true;
        for (const auto& f : faces)
            if (studioTriangleIntersection(t, {corners[f[0]], corners[f[1]], corners[f[2]]}))
                return true;
    }
    return materialOutside(contact.center, solid, bounds) == GeometryStatus::Fail;
}
bool materialDeadline(const StudioMaterialCollectionLimits* limits) {
    return limits && std::chrono::steady_clock::now() >= limits->deadline;
}
bool materialPair(const StudioMaterialSolid& a, const StudioMaterialSolid& b,
                  const Bounds& ab, const Bounds& bb, const std::vector<StudioMaterialContact>& contacts,
                  StudioMaterialAudit& result, const StudioMaterialCollectionLimits* limits) {
    result.firstPart = a.part;
    result.secondPart = b.part;
    result.firstSolid = a.id;
    result.secondSolid = b.id;
    result.direction = -1;
    result.sourceTriangle = result.targetTriangle = 0;
    result.targetTrianglePresent = false;
    result.firstWitness = result.secondWitness = result.originalSourceWitness = {};
    if (!overlaps(ab, bb))
        return true;
    std::vector<const StudioMaterialContact*> local;
    for (const auto& c : contacts)
        if ((c.firstPart == a.part && c.secondPart == b.part) || (c.firstPart == b.part && c.secondPart == a.part))
            local.push_back(&c);
    for (int direction = 0; direction < 2; ++direction) {
        const auto& source = direction ? b : a;
        const auto& target = direction ? a : b;
        const auto& targetBounds = direction ? ab : bb;
        for (std::size_t ti = 0; ti < source.triangles.size(); ++ti) {
            const auto fragments = materialOutsideContacts(source.triangles[ti], local);
            if (!fragments) {
                result.status = GeometryStatus::Unknown;
                result.detail = "fixed material clipping numerically uncertain";
                result.direction = direction;
                result.sourceTriangle = ti;
                result.originalSourceWitness = source.triangles[ti];
                result.firstWitness = direction ? MaterialTriangle{} : source.triangles[ti];
                result.secondWitness = direction ? source.triangles[ti] : MaterialTriangle{};
                return false;
            }
            for (const auto& t : *fragments) {
                if (++result.triangleTests > (limits ? std::min<std::size_t>(2000000, limits->triangleTests) : 2000000) || materialDeadline(limits)) {
                    result.status = GeometryStatus::Unknown;
                    result.detail = materialDeadline(limits) ? "fixed material wall deadline exhausted" : "fixed material cell budget exhausted";
                    return false;
                }
                Bounds tb;
                for (auto p : t)
                    extend(tb, p);
                if (!overlaps(tb, targetBounds))
                    continue;
                result.direction = direction;
                result.sourceTriangle = ti;
                result.originalSourceWitness = source.triangles[ti];
                result.targetTrianglePresent = false;
                // Witness arrays always follow the labelled unordered pair, even
                // when containment/intersection was found in the reverse direction.
                result.firstWitness = direction ? MaterialTriangle{} : t;
                result.secondWitness = direction ? t : MaterialTriangle{};
                for (std::size_t qi = 0; qi < target.triangles.size(); ++qi) {
                    if (materialDeadline(limits)) {
                        result.status = GeometryStatus::Unknown;
                        result.detail = "fixed material wall deadline exhausted";
                        return false;
                    }
                    const auto& q = target.triangles[qi];
                    Bounds qb;
                    for (auto p : q)
                        extend(qb, p);
                    if (!overlaps(tb, qb))
                        continue;
                    if (studioTriangleIntersection(t, q)) {
                        result.status = GeometryStatus::Fail;
                        result.detail = "unapproved fixed material boundary intersection";
                        result.firstWitness = direction ? q : t;
                        result.secondWitness = direction ? t : q;
                        result.targetTriangle = qi;
                        result.targetTrianglePresent = true;
                        return false;
                    }
                }
                ++result.containmentTests;
                const auto side = materialOutside((t[0] + t[1] + t[2]) * (1. / 3), target, targetBounds);
                if (side != GeometryStatus::Pass) {
                    result.status = side;
                    result.detail = side == GeometryStatus::Fail ? "source patch inside target material" : "fixed material containment ambiguous";
                    return false;
                }
            }
        }
    }
    return true;
}
bool materialConstruction(const std::vector<StudioMaterialSolid>& solids, const AssemblyCaseConstruction& recipe,
                          std::map<std::pair<std::size_t, std::size_t>, AssemblyWallJoin>& certificates,
                          StudioMaterialAudit& result) {
    using Key = std::pair<std::string, std::string>;
    std::map<Key, const AssemblyWall*> expected;
    std::map<Key, std::size_t> members;
    const auto invalid = [&] {
        result.status = GeometryStatus::Fail;
        result.detail = "invalid or incomplete source construction cell certificate";
        return false;
    };
    for (const auto& cell : recipe.cells) {
        if (!cell.component || cell.instance.empty() || cell.cell.empty() ||
            !std::isfinite(cell.center.x) || !std::isfinite(cell.center.y) || !std::isfinite(cell.center.z) ||
            !std::isfinite(cell.half.x) || !std::isfinite(cell.half.y) || !std::isfinite(cell.half.z) ||
            std::min({cell.half.x, cell.half.y, cell.half.z}) <= 0 ||
            !expected.emplace(Key{cell.instance, cell.cell}, &cell).second)
            return invalid();
    }
    for (std::size_t i = 0; i < solids.size(); ++i) {
        const auto& solid = solids[i];
        if (solid.constructionInstance.empty() && solid.constructionCell.empty())
            continue;
        const Key key{solid.constructionInstance, solid.constructionCell};
        const auto entry = expected.find(key);
        if (entry == expected.end() || !members.emplace(key, i).second)
            return invalid();
        const auto& cell = *entry->second;
        if (solid.part != std::string("case/") + cell.component || solid.triangles.size() != 12)
            return invalid();
        const Vec low = cell.center - cell.half, high = cell.center + cell.half;
        std::array<int, 6> faces{};
        for (const auto& t : solid.triangles) {
            for (auto p : t)
                for (int axis = 0; axis < 3; ++axis)
                    if (materialCoordinate(p, axis) != materialCoordinate(low, axis) && materialCoordinate(p, axis) != materialCoordinate(high, axis))
                        return invalid();
            int face = -1;
            for (int axis = 0; axis < 3; ++axis)
                for (int side = 0; side < 2; ++side) {
                    const double plane = materialCoordinate(side ? high : low, axis);
                    if (materialCoordinate(t[0], axis) == plane && materialCoordinate(t[1], axis) == plane && materialCoordinate(t[2], axis) == plane)
                        face = 2 * axis + side;
                }
            if (face < 0)
                return invalid();
            ++faces[face];
        }
        if (std::any_of(faces.begin(), faces.end(), [](int count) { return count != 2; }))
            return invalid();
    }
    if (members.size() != expected.size())
        return invalid();
    for (const auto& join : recipe.joins) {
        const Key first{join.firstInstance, join.firstCell}, second{join.secondInstance, join.secondCell};
        if (first == second || !members.contains(first) || !members.contains(second))
            return invalid();
        const auto& a = *expected.at(first);
        const auto& b = *expected.at(second);
        const Vec al = a.center - a.half, ah = a.center + a.half, bl = b.center - b.half, bh = b.center + b.half;
        for (int axis = 0; axis < 3; ++axis) {
            const double low = std::max(materialCoordinate(al, axis), materialCoordinate(bl, axis));
            const double high = std::min(materialCoordinate(ah, axis), materialCoordinate(bh, axis));
            if (low > high || materialCoordinate(join.low, axis) != low || materialCoordinate(join.high, axis) != high)
                return invalid();
        }
        const auto ids = std::minmax(members.at(first), members.at(second));
        if (!certificates.emplace(std::pair{ids.first, ids.second}, join).second)
            return invalid();
    }
    return true;
}
template <class Vertex>
bool singleCyclicLink(const std::map<Vertex, std::set<Vertex>>& link) {
    if (link.empty())
        return false;
    std::set<Vertex> visited;
    std::vector<Vertex> todo{link.begin()->first};
    while (!todo.empty()) {
        const auto vertex = todo.back();
        todo.pop_back();
        if (!visited.insert(vertex).second)
            continue;
        const auto adjacent = link.find(vertex);
        if (adjacent == link.end() || adjacent->second.size() != 2)
            return false;
        for (const auto& next : adjacent->second)
            todo.push_back(next);
    }
    return visited.size() == link.size();
}
StudioMaterialAudit auditFixedMaterial(const std::vector<StudioMaterialSolid>& solids,
                                       const std::vector<StudioMaterialContact>& contacts,
                                       const AssemblyCaseConstruction& construction,
                                       StudioMaterialInventory* inventory = nullptr,
                                       const StudioMaterialCollectionLimits* limits = nullptr) {
    StudioMaterialAudit result;
    if (solids.size() < 2) {
        result.detail = "required fixed material pair inventory empty";
        return result;
    }
    std::vector<Bounds> bounds;
    for (const auto& solid : solids) {
        result.firstPart = solid.part;
        result.firstSolid = solid.id;
        if (materialDeadline(limits)) {
            result.detail = "fixed material wall deadline exhausted";
            return result;
        }
        if (solid.part.empty() || solid.triangles.empty()) {
            result.detail = "material identity or boundary missing";
            return result;
        }
        using Key = std::array<double, 3>;
        std::map<std::pair<Key, Key>, int> edges;
        std::map<std::array<Key, 3>, std::size_t> faces;
        std::map<Key, std::map<Key, std::set<Key>>> links;
        for (const auto& t : solid.triangles) {
            for (auto p : t)
                if (!std::isfinite(p.x) || !std::isfinite(p.y) || !std::isfinite(p.z) || std::max({std::abs(p.x), std::abs(p.y), std::abs(p.z)}) > 8) {
                    result.detail = "material coordinate outside finite DES-056 scale";
                    return result;
                }
            std::array<Key, 3> face;
            for (int k = 0; k < 3; ++k)
                face[k] = {t[k].x == 0 ? 0. : t[k].x, t[k].y == 0 ? 0. : t[k].y, t[k].z == 0 ? 0. : t[k].z};
            std::sort(face.begin(), face.end());
            const auto [previous, inserted] = faces.emplace(face, faces.size());
            if (!inserted) {
                result.status = GeometryStatus::Fail;
                result.detail = "duplicate material face";
                result.firstWitness = solid.triangles[previous->second];
                result.secondWitness = t;
                return result; // Edge counts and shared-boundary adjacency cannot certify this sheet.
            }
            if (orient2(t[0].x, t[0].y, t[1].x, t[1].y, t[2].x, t[2].y) == 0 &&
                orient2(t[0].y, t[0].z, t[1].y, t[1].z, t[2].y, t[2].z) == 0 &&
                orient2(t[0].z, t[0].x, t[1].z, t[1].x, t[2].z, t[2].x) == 0) {
                result.detail = "degenerate material face";
                return result;
            }
            for (int k = 0; k < 3; ++k) {
                links[face[k]][face[(k + 1) % 3]].insert(face[(k + 2) % 3]);
                links[face[k]][face[(k + 2) % 3]].insert(face[(k + 1) % 3]);
                const auto a = t[k], b = t[(k + 1) % 3];
                Key x{a.x, a.y, a.z}, y{b.x, b.y, b.z};
                if (y < x)
                    std::swap(x, y);
                ++edges[{x, y}];
            }
        }
        if (std::any_of(edges.begin(), edges.end(), [](const auto& edge) { return edge.second != 2; })) {
            result.detail = "material primitive is not a closed two-manifold";
            return result;
        }
        if (std::any_of(links.begin(), links.end(), [](const auto& vertex) { return !singleCyclicLink(vertex.second); })) {
            result.status = GeometryStatus::Fail;
            result.detail = "material vertex link is not a single closed cycle";
            return result;
        }
        for (std::size_t i = 0; i < solid.triangles.size(); ++i) {
            Bounds a;
            for (auto p : solid.triangles[i])
                extend(a, p);
            for (std::size_t j = i + 1; j < solid.triangles.size(); ++j) {
                Bounds b;
                for (auto p : solid.triangles[j])
                    extend(b, p);
                if (!overlaps(a, b))
                    continue;
                if (++result.triangleTests > (limits ? std::min<std::size_t>(2000000, limits->triangleTests) : 2000000) || materialDeadline(limits)) {
                    result.detail = materialDeadline(limits) ? "fixed material wall deadline exhausted" : "fixed material cell budget exhausted";
                    return result;
                }
                if (studioTriangleIntersection(solid.triangles[i], solid.triangles[j], true)) {
                    result.status = GeometryStatus::Fail;
                    result.detail = "material primitive self-intersection";
                    result.firstWitness = solid.triangles[i];
                    result.secondWitness = solid.triangles[j];
                    return result;
                }
            }
        }
        bounds.push_back(materialBounds(solid.triangles));
    }
    if (inventory) {
        inventory->topologyValid = true;
        inventory->stage = "construction-preflight";
    }
    std::map<std::pair<std::size_t, std::size_t>, AssemblyWallJoin> certificates;
    if (!materialConstruction(solids, construction, certificates, result))
        return result;
    if (inventory) {
        inventory->constructionValid = true;
        inventory->constructionCells = construction.cells;
        inventory->constructionCertificates = construction.joins;
        inventory->contactChecksBlocked = false;
        inventory->stage = "contact-preflight";
    }
    std::optional<StudioMaterialAudit> firstInvalidContact;
    const auto contactStop = [&](const std::string& reason) {
        const auto checked = result.contactsChecked;
        if (firstInvalidContact)
            result = *firstInvalidContact;
        else
            result.status = GeometryStatus::Unknown;
        result.contactsChecked = checked;
        if (inventory)
            inventory->stopReason = reason;
        if (!firstInvalidContact)
            result.detail = reason;
        return result;
    };
    for (std::size_t contactId = 0; contactId < contacts.size(); ++contactId) {
        const auto& contact = contacts[contactId];
        if (materialDeadline(limits)) {
            return contactStop("fixed material wall deadline exhausted");
        }
        ++result.contactsChecked;
        if (inventory)
            inventory->contactsChecked = result.contactsChecked;
        result.firstPart = contact.firstPart;
        result.secondPart = contact.secondPart;
        result.firstSolid = result.secondSolid = 0; // Declarations name parts, possibly several solids.
        StudioMaterialContactProblem problem{contactId, {}, {}, {}};
        for (const auto& s : solids) {
            if (s.part == contact.firstPart)
                problem.firstSolids.push_back(s.id);
            if (s.part == contact.secondPart)
                problem.secondSolids.push_back(s.id);
        }
        const bool invalidRegion = contact.firstPart.empty() || contact.firstPart == contact.secondPart ||
                                   !std::isfinite(contact.center.x) || !std::isfinite(contact.center.y) || !std::isfinite(contact.center.z) ||
                                   !std::isfinite(contact.half.x) || !std::isfinite(contact.half.y) || !std::isfinite(contact.half.z) ||
                                   std::min({contact.half.x, contact.half.y, contact.half.z}) <= 1e-12 ||
                                   std::max({std::abs(contact.center.x) + contact.half.x, std::abs(contact.center.y) + contact.half.y, std::abs(contact.center.z) + contact.half.z}) > 8;
        bool first = false, second = false;
        if (!invalidRegion) {
            problem.reachEvaluated = true;
            for (std::size_t i = 0; i < solids.size(); ++i) {
                const auto& s = solids[i];
                if (s.part == contact.firstPart && materialReachesContact(s, bounds[i], contact))
                    first = true;
                if (s.part == contact.secondPart && materialReachesContact(s, bounds[i], contact))
                    second = true;
            }
        }
        problem.firstReaches = first;
        problem.secondReaches = second;
        if (invalidRegion || !first || !second) {
            result.status = GeometryStatus::Fail;
            result.detail = invalidRegion ? "invalid authored contact region" : "authored contact detached from named material";
            if (!inventory)
                return result; // Production still stops at the first invalid declaration.
            problem.reason = result.detail;
            inventory->contactProblems.push_back(std::move(problem));
            if (!firstInvalidContact)
                firstInvalidContact = result;
            if (inventory->contactProblems.size() + inventory->records.size() >= std::min<std::size_t>(256, limits->records))
                return contactStop("combined diagnostic problem cap reached during contact preflight");
        }
    }
    if (inventory)
        inventory->contactEnumerationComplete = true;
    if (firstInvalidContact)
        return contactStop("invalid authored contact declarations; pair certification blocked");
    if (inventory) {
        inventory->preflightValid = true;
        inventory->stage = "pairs";
    }
    StudioMaterialAudit firstProblem;
    bool hasProblem = false;
    const auto finish = [&](bool complete, const std::string& reason) {
        if (inventory) {
            inventory->complete = complete;
            inventory->stopReason = reason;
            inventory->coverageComplete = complete && result.unresolvedPairs == 0;
        }
        result.coverageComplete = complete && result.unresolvedPairs == 0;
        if (hasProblem) {
            firstProblem.pairs = result.pairs;
            firstProblem.triangleTests = result.triangleTests;
            firstProblem.containmentTests = result.containmentTests;
            firstProblem.contactsChecked = result.contactsChecked;
            firstProblem.certifiedPairs = result.certifiedPairs;
            firstProblem.unresolvedPairs = result.unresolvedPairs;
            firstProblem.coverageComplete = result.coverageComplete;
            return firstProblem;
        }
        return result;
    };
    for (std::size_t i = 0; i < solids.size(); ++i)
        for (std::size_t j = i + 1; j < solids.size(); ++j) {
            const auto& a = solids[i];
            const auto& b = solids[j];
            if (materialDeadline(limits)) {
                result.status = GeometryStatus::Unknown;
                result.detail = "fixed material wall deadline exhausted";
                return finish(false, result.detail);
            }
            const std::string pairClass = !a.fitting && !b.fitting ? "nonfitting/nonfitting" : a.fitting && b.fitting ? "fitting/fitting"
                                                                                                                      : "fitting/nonfitting";
            if (inventory) {
                ++inventory->visitedPairs;
                ++inventory->pairClasses[pairClass].visited;
            }
            if (certificates.contains({i, j})) {
                ++result.certifiedPairs;
                if (inventory)
                    ++inventory->pairClasses[pairClass].certified;
                continue;
            }
            ++result.pairs;
            const bool pairPassed = materialPair(a, b, bounds[i], bounds[j], contacts, result, limits);
            if (!pairPassed && result.status == GeometryStatus::Unknown) {
                ++result.unresolvedPairs;
                if (inventory)
                    ++inventory->pairClasses[pairClass].unresolved;
            } else if (inventory) {
                ++inventory->pairClasses[pairClass].checked;
            }
            if (!pairPassed) {
                if (!inventory)
                    return result;
                inventory->records.push_back(result);
                if (!hasProblem || (firstProblem.status != GeometryStatus::Fail && result.status == GeometryStatus::Fail))
                    firstProblem = result;
                hasProblem = true;
                if (result.detail == "fixed material cell budget exhausted" || result.detail == "fixed material wall deadline exhausted")
                    return finish(false, result.detail);
                if (inventory->records.size() + inventory->contactProblems.size() >= std::min<std::size_t>(256, limits->records))
                    return finish(false, "diagnostic record cap reached");
            }
        }
    result.status = GeometryStatus::Pass;
    result.detail = "all unordered material pairs checked or source-cell certified; finite authored unions and bidirectional containment";
    result.firstPart.clear();
    result.secondPart.clear();
    result.firstSolid = result.secondSolid = 0;
    result.direction = -1;
    result.sourceTriangle = result.targetTriangle = 0;
    result.targetTrianglePresent = false;
    result.firstWitness = result.secondWitness = result.originalSourceWitness = {};
    return finish(true, "enumeration complete");
}
} // namespace
StudioMaterialAudit auditStudioFixedMaterial(const std::vector<StudioMaterialSolid>& solids,
                                             const std::vector<StudioMaterialContact>& contacts,
                                             const AssemblyCaseConstruction& construction) {
    return auditFixedMaterial(solids, contacts, construction);
}
StudioMaterialInventory collectStudioFixedMaterial(const std::vector<StudioMaterialSolid>& input,
                                                   const std::vector<StudioMaterialContact>& contacts,
                                                   const StudioMaterialCollectionLimits& limits,
                                                   const AssemblyCaseConstruction& construction) {
    StudioMaterialInventory inventory;
    inventory.unvisitedContacts = contacts.size();
    auto solids = input;
    std::set<std::size_t> ids;
    for (std::size_t i = 0; i < solids.size(); ++i) {
        auto& solid = solids[i];
        if (!solid.id)
            solid.id = i + 1;
        if (!ids.insert(solid.id).second) {
            inventory.stopReason = inventory.audit.detail = "duplicate material primitive identity";
            return inventory;
        }
        inventory.primitives.push_back({solid.id, solid.triangles.size(), solid.part, solid.role, solid.fitting, solid.constructionInstance, solid.constructionCell});
    }
    inventory.contacts = contacts;
    for (std::size_t i = 0; i < solids.size(); ++i)
        for (std::size_t j = i + 1; j < solids.size(); ++j) {
            const bool nonfitting = !solids[i].fitting && !solids[j].fitting;
            auto& c = inventory.pairClasses[nonfitting ? "nonfitting/nonfitting" : solids[i].fitting && solids[j].fitting ? "fitting/fitting"
                                                                                                                          : "fitting/nonfitting"];
            ++c.total;
            ++inventory.totalPairs;
            c.owner = "materialPair or validated finite source-cell construction certificate";
        }
    if (!limits.records || !limits.triangleTests) {
        inventory.stopReason = inventory.audit.detail = "invalid diagnostic bounds";
    } else {
        auto bounded = limits;
        bounded.deadline = std::min(limits.deadline, std::chrono::steady_clock::now() + std::chrono::seconds(300));
        inventory.audit = auditFixedMaterial(solids, contacts, construction, &inventory, &bounded);
        if (!inventory.preflightValid && inventory.stopReason.empty())
            inventory.stopReason = inventory.audit.detail;
    }
    inventory.unvisitedPairs = inventory.totalPairs - inventory.visitedPairs;
    inventory.unvisitedContacts = contacts.size() - inventory.contactsChecked;
    if (inventory.audit.status == GeometryStatus::Pass && (!inventory.complete || !inventory.coverageComplete)) {
        inventory.audit.status = GeometryStatus::Unknown;
        inventory.audit.detail = "incomplete or unresolved material pair coverage";
    }
    return inventory;
}
bool StudioMaterialPhase::append(StudioMaterialInventory report) {
    const bool complete = report.mode == static_cast<int>(modes.size()) && report.preflightValid && report.contactEnumerationComplete && report.complete && report.coverageComplete && report.audit.status != GeometryStatus::Unknown;
    passed = passed && complete && report.audit.status == GeometryStatus::Pass;
    modes.push_back(std::move(report));
    return complete;
}
std::string studioMaterialInventoryJson(const StudioMaterialInventory& inventory) {
    auto s = stream();
    const auto boolean = [](bool value) { return value ? "true" : "false"; };
    const auto point = [&](Vec p) {
        s << '[';
        for (int axis = 0; axis < 3; ++axis) {
            if (axis)
                s << ',';
            const double value = materialCoordinate(p, axis);
            if (std::isfinite(value))
                s << value;
            else
                s << "null"; // Invalid input is not a fabricated zero coordinate.
        }
        s << ']';
    };
    const auto triangle = [&](const char* name, const MaterialTriangle& t, bool present) {
        s << ',' << std::quoted(name) << ':';
        if (!present) {
            s << "null";
            return;
        }
        s << '[';
        for (int i = 0; i < 3; ++i) {
            if (i)
                s << ',';
            point(t[i]);
        }
        s << ']';
    };
    const auto audit = [&](const StudioMaterialAudit& a) {
        s << "{\"status\":" << std::quoted(geometryStatusName(a.status)) << ",\"detail\":" << std::quoted(a.detail)
          << ",\"firstSolid\":" << a.firstSolid << ",\"secondSolid\":" << a.secondSolid
          << ",\"unorderedPair\":[" << std::min(a.firstSolid, a.secondSolid) << ',' << std::max(a.firstSolid, a.secondSolid) << ']'
          << ",\"firstPart\":" << std::quoted(a.firstPart) << ",\"secondPart\":" << std::quoted(a.secondPart)
          << ",\"direction\":" << a.direction << ",\"sourceTriangle\":";
        if (a.direction >= 0)
            s << a.sourceTriangle;
        else
            s << "null";
        s << ",\"targetTriangle\":";
        if (a.targetTrianglePresent)
            s << a.targetTriangle;
        else
            s << "null";
        s << ",\"pairs\":" << a.pairs << ",\"triangleTests\":" << a.triangleTests << ",\"containmentTests\":" << a.containmentTests
          << ",\"certifiedPairs\":" << a.certifiedPairs << ",\"unresolvedPairs\":" << a.unresolvedPairs
          << ",\"contactsChecked\":" << a.contactsChecked << ",\"coverageComplete\":" << boolean(a.coverageComplete)
          << ",\"matchingContactIds\":[";
        bool comma = false;
        for (std::size_t i = 0; i < inventory.contacts.size(); ++i) {
            const auto& c = inventory.contacts[i];
            if ((c.firstPart == a.firstPart && c.secondPart == a.secondPart) || (c.firstPart == a.secondPart && c.secondPart == a.firstPart)) {
                if (comma)
                    s << ',';
                comma = true;
                s << i;
            }
        }
        s << ']';
        const bool topologyWitness = a.detail == "material primitive self-intersection" || a.detail == "duplicate material face";
        triangle("firstWitness", a.firstWitness, a.direction == 0 || (a.direction == 1 && a.targetTrianglePresent) || topologyWitness);
        triangle("secondWitness", a.secondWitness, a.direction == 1 || (a.direction == 0 && a.targetTrianglePresent) || topologyWitness);
        triangle("originalSourceWitness", a.originalSourceWitness, a.direction >= 0);
        s << '}';
    };
    s << "{\"schema\":\"task8-primitive-pair-inventory-1\",\"mode\":" << inventory.mode
      << ",\"canonicalInventory\":" << boolean(inventory.canonicalInventory)
      << ",\"sourceInputSha256\":" << std::quoted(inventory.sourceInputSha256)
      << ",\"assetManifestSha256\":" << std::quoted(inventory.assetManifestSha256)
      << ",\"assetBinarySha256\":" << std::quoted(inventory.assetBinarySha256)
      << ",\"preflightValid\":" << boolean(inventory.preflightValid) << ",\"complete\":" << boolean(inventory.complete)
      << ",\"topologyValid\":" << boolean(inventory.topologyValid) << ",\"constructionValid\":" << boolean(inventory.constructionValid)
      << ",\"contactChecksBlocked\":" << boolean(inventory.contactChecksBlocked) << ",\"contactEnumerationComplete\":" << boolean(inventory.contactEnumerationComplete)
      << ",\"contactsChecked\":" << inventory.contactsChecked << ",\"unvisitedContacts\":" << inventory.unvisitedContacts
      << ",\"combinedProblemRecords\":" << inventory.contactProblems.size() + inventory.records.size()
      << ",\"coverageComplete\":" << boolean(inventory.coverageComplete) << ",\"stage\":" << std::quoted(inventory.stage)
      << ",\"stopReason\":" << std::quoted(inventory.stopReason)
      << ",\"totalPairs\":" << inventory.totalPairs << ",\"visitedPairs\":" << inventory.visitedPairs
      << ",\"omittedPairs\":" << inventory.omittedPairs << ",\"unvisitedPairs\":" << inventory.unvisitedPairs
      << ",\"counterMeaning\":\"self-intersection candidates and surviving clipped source triangles; not total predicates\""
      << ",\"recordMeaning\":\"first decisive witness per unordered primitive-solid pair, not all intersections\""
      << ",\"audit\":";
    audit(inventory.audit);
    s << ",\"primitives\":[";
    bool comma = false;
    for (const auto& p : inventory.primitives) {
        if (comma)
            s << ',';
        comma = true;
        s << "{\"id\":" << p.id << ",\"part\":" << std::quoted(p.part) << ",\"role\":" << std::quoted(p.role)
          << ",\"triangles\":" << p.triangles << ",\"fitting\":" << boolean(p.fitting)
          << ",\"constructionInstance\":" << std::quoted(p.constructionInstance) << ",\"constructionCell\":" << std::quoted(p.constructionCell) << '}';
    }
    s << "],\"contacts\":[";
    for (std::size_t i = 0; i < inventory.contacts.size(); ++i) {
        if (i)
            s << ',';
        const auto& c = inventory.contacts[i];
        s << "{\"id\":" << i << ",\"firstPart\":" << std::quoted(c.firstPart) << ",\"secondPart\":" << std::quoted(c.secondPart) << ",\"center\":";
        point(c.center);
        s << ",\"half\":";
        point(c.half);
        s << '}';
    }
    s << "],\"contactProblems\":[";
    for (std::size_t i = 0; i < inventory.contactProblems.size(); ++i) {
        if (i)
            s << ',';
        const auto& p = inventory.contactProblems[i];
        const auto& named = inventory.contacts.at(p.contactId);
        s << "{\"contactId\":" << p.contactId << ",\"reason\":" << std::quoted(p.reason)
          << ",\"firstPart\":" << std::quoted(named.firstPart) << ",\"secondPart\":" << std::quoted(named.secondPart)
          << ",\"reachEvaluated\":" << boolean(p.reachEvaluated) << ",\"firstReaches\":" << (p.reachEvaluated ? boolean(p.firstReaches) : "null")
          << ",\"secondReaches\":" << (p.reachEvaluated ? boolean(p.secondReaches) : "null") << ",\"firstSolids\":[";
        for (std::size_t j = 0; j < p.firstSolids.size(); ++j) {
            if (j)
                s << ',';
            s << p.firstSolids[j];
        }
        s << "],\"secondSolids\":[";
        for (std::size_t j = 0; j < p.secondSolids.size(); ++j) {
            if (j)
                s << ',';
            s << p.secondSolids[j];
        }
        s << "]}";
    }
    s << "],\"constructionCells\":[";
    for (std::size_t i = 0; i < inventory.constructionCells.size(); ++i) {
        if (i)
            s << ',';
        const auto& cell = inventory.constructionCells[i];
        s << "{\"instance\":" << std::quoted(cell.instance) << ",\"cell\":" << std::quoted(cell.cell)
          << ",\"component\":" << std::quoted(cell.component) << ",\"center\":";
        point(cell.center);
        s << ",\"half\":";
        point(cell.half);
        s << '}';
    }
    s << "],\"constructionCertificates\":[";
    for (std::size_t i = 0; i < inventory.constructionCertificates.size(); ++i) {
        if (i)
            s << ',';
        const auto& join = inventory.constructionCertificates[i];
        s << "{\"firstInstance\":" << std::quoted(join.firstInstance) << ",\"firstCell\":" << std::quoted(join.firstCell)
          << ",\"secondInstance\":" << std::quoted(join.secondInstance) << ",\"secondCell\":" << std::quoted(join.secondCell)
          << ",\"low\":";
        point(join.low);
        s << ",\"high\":";
        point(join.high);
        s << '}';
    }
    s << "],\"pairClasses\":{";
    comma = false;
    for (const auto& [name, c] : inventory.pairClasses) {
        if (comma)
            s << ',';
        comma = true;
        s << std::quoted(name) << ":{\"total\":" << c.total << ",\"visited\":" << c.visited << ",\"omitted\":" << c.omitted
          << ",\"checked\":" << c.checked << ",\"certified\":" << c.certified << ",\"unresolved\":" << c.unresolved
          << ",\"unvisited\":" << c.total - c.visited << ",\"owner\":" << std::quoted(c.owner) << '}';
    }
    s << "},\"records\":[";
    for (std::size_t i = 0; i < inventory.records.size(); ++i) {
        if (i)
            s << ',';
        audit(inventory.records[i]);
    }
    s << "],\"nominalSource\":\"assumed\",\"scientificValidation\":\"blocked\",\"solverReady\":false,\"mapEligible\":false}";
    return s.str();
}
Vec studioWorldVertex(const StudioGeometry& g, const StudioFace& f, std::uint32_t v) {
    return g.vertices.at(v) + g.components.at(f.component).translation;
}
const char* geometryStatusName(GeometryStatus s) {
    switch (s) {
    case GeometryStatus::Pass:
        return "PASS";
    case GeometryStatus::Fail:
        return "FAIL";
    case GeometryStatus::Unknown:
        return "UNKNOWN";
    }
    throw std::logic_error("invalid geometry status");
}
bool StudioGeometryAudit::solverReady() const {
    return !checks.empty() && std::all_of(checks.begin(), checks.end(), [](const auto& c) { return c.status == GeometryStatus::Pass; });
}
GeometryCheck checkStudioWheelDomain(const StudioGeometry& g, double steer, double travel) {
    if (!std::isfinite(steer) || !std::isfinite(travel))
        return {"wheelSweep", GeometryStatus::Fail, "input", "non-finite motion"};
    if (steer != 0 || travel != 0)
        return {"wheelSweep", GeometryStatus::Unknown, "steering/suspension", "certified joint motion domain and hardpoints missing"};
    if (g.components.size() != 5)
        return {"wheelSweep", GeometryStatus::Fail, "fixed centres; wheel rotation [0,2pi]", "required tyre components missing"};
    // Certificate against an enclosing circular tyre cylinder. For each body
    // triangle, prove either axial separation or radial separation, using exact
    // squared point/segment distances in the XZ projection. This covers the
    // complete triangles and all wheel rotation angles, not sampled poses.
    const Dyadic radius(.35 + diagnosticClearanceM), rr = radius * radius;
    for (std::size_t fi = 0; fi < g.faces.size(); ++fi) {
        const auto& f = g.faces[fi];
        if (f.component != 0)
            continue;
        for (std::size_t w = 1; w < g.components.size(); ++w) {
            const Vec center = g.components[w].translation;
            std::array<Vec, 3> p;
            bool below = true, above = true;
            for (int k = 0; k < 3; ++k) {
                auto v = studioWorldVertex(g, f, f.vertex[k]);
                below = below && v.y < center.y - .075 - diagnosticClearanceM;
                above = above && v.y > center.y + .075 + diagnosticClearanceM;
                p[k] = {v.x, v.z, 0};
            }
            if (below || above)
                continue;
            const Vec c{center.x, center.z, 0};
            if (!inside2(c, p)) {
                bool separated = true;
                for (int k = 0; k < 3; ++k) {
                    const Vec a = p[k], b = p[(k + 1) % 3];
                    const auto dx = Dyadic(b.x) - Dyadic(a.x), dy = Dyadic(b.y) - Dyadic(a.y), vx = Dyadic(c.x) - Dyadic(a.x), vy = Dyadic(c.y) - Dyadic(a.y);
                    const auto dd = dx * dx + dy * dy, q = vx * dx + vy * dy;
                    Dyadic margin;
                    if (q.sign <= 0)
                        margin = vx * vx + vy * vy - rr;
                    else if ((q - dd).sign >= 0) {
                        const auto ex = Dyadic(c.x) - Dyadic(b.x), ey = Dyadic(c.y) - Dyadic(b.y);
                        margin = ex * ex + ey * ey - rr;
                    } else {
                        const auto area = dx * vy - dy * vx;
                        margin = area * area - rr * dd;
                    }
                    separated = separated && margin.sign > 0;
                }
                if (separated)
                    continue;
            }
            return {"wheelSweep", GeometryStatus::Unknown, "fixed centres; wheel rotation [0,2pi]", "circular-envelope separation certificate inconclusive", fi, w};
        }
    }
    return {"wheelSweep", GeometryStatus::Pass, "fixed centres, zero steer/travel; all rotation [0,2pi]", "every body triangle clears enclosing radius .35m / halfwidth .075m tyre cylinder by >.001m (assumed diagnostic)"};
}

StudioGeometryAudit auditStudioGeometry(const StudioGeometry& g) {
    StudioGeometryAudit r;
    auto record = [&](std::string name, GeometryStatus status, std::string scope, std::string detail, std::size_t a = 0, std::size_t b = 0) { r.checks.push_back({std::move(name), status, std::move(scope), std::move(detail), a, b}); };
    bool valid = !g.vertices.empty() && !g.faces.empty() && g.components.size() == 5;
    for (const auto& v : g.vertices)
        valid = valid && std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z) && std::max({std::abs(v.x), std::abs(v.y), std::abs(v.z)}) <= 8;
    for (const auto& c : g.components)
        valid = valid && std::isfinite(c.translation.x) && std::isfinite(c.translation.y) && std::isfinite(c.translation.z);
    for (const auto& f : g.faces) {
        valid = valid && f.component < g.components.size();
        for (auto i : f.vertex)
            valid = valid && i < g.vertices.size();
    }
    record("finiteIndicesComponents", valid ? GeometryStatus::Pass : GeometryStatus::Fail, "all indexed Float64 coordinates; 5 boundary components; Lref=8m", "finite coordinates, index ranges and required component count");
    if (!valid)
        return r;
    using Edge = std::pair<std::uint32_t, std::uint32_t>;
    struct HalfEdge {
        std::size_t count = 0;
        int direction = 0;
    };
    std::map<Edge, HalfEdge> edges;
    std::vector<std::map<std::uint32_t, std::set<std::uint32_t>>> links(g.vertices.size());
    std::vector<std::uint32_t> parent(g.vertices.size());
    std::iota(parent.begin(), parent.end(), 0);
    const auto find = [&](std::uint32_t a) {while(parent[a]!=a){parent[a]=parent[parent[a]];a=parent[a];}return a; };
    std::set<std::tuple<std::uint32_t, std::array<std::tuple<double, double, double>, 3>>> uniqueFaces;
    std::vector<std::array<Vec, 3>> triangles;
    std::vector<Bounds> boxes;
    std::vector<long double> volumes(g.components.size()), absoluteVolume(g.components.size()), compensation(g.components.size());
    bool vertexOwnership = true;
    std::vector<int> owners(g.vertices.size(), -1);
    for (const auto& f : g.faces) {
        std::array<Vec, 3> t;
        std::array<std::tuple<double, double, double>, 3> key;
        for (int i = 0; i < 3; ++i) {
            t[i] = studioWorldVertex(g, f, f.vertex[i]);
            key[i] = {t[i].x, t[i].y, t[i].z};
            if (owners[f.vertex[i]] >= 0 && owners[f.vertex[i]] != int(f.component))
                vertexOwnership = false;
            owners[f.vertex[i]] = int(f.component);
        }
        std::sort(key.begin(), key.end());
        if (!uniqueFaces.emplace(f.component, key).second)
            ++r.duplicateFaces;
        const Vec n = cross(t[1] - t[0], t[2] - t[0]);
        const double longest = std::sqrt(std::max({dot(t[1] - t[0], t[1] - t[0]), dot(t[2] - t[1], t[2] - t[1]), dot(t[0] - t[2], t[0] - t[2])}));
        if (longest == 0 || std::sqrt(dot(n, n)) / longest <= 1e-9)
            ++r.degenerateFaces;
        for (int i = 0; i < 3; ++i) {
            const auto a = f.vertex[i], b = f.vertex[(i + 1) % 3], c = f.vertex[(i + 2) % 3];
            auto& e = edges[std::minmax(a, b)];
            ++e.count;
            e.direction += a < b ? 1 : -1;
            links[a][b].insert(c);
            links[a][c].insert(b);
            parent[find(a)] = find(b);
        }
        // Local origin, compensated long-double summation; bound includes the
        // product/subtraction/summation rounding at the stated finite scale.
        const Vec a = g.vertices[f.vertex[0]], b = g.vertices[f.vertex[1]], c = g.vertices[f.vertex[2]];
        const long double terms[]{(long double)a.x * b.y * c.z, -(long double)a.x * b.z * c.y, (long double)a.y * b.z * c.x, -(long double)a.y * b.x * c.z, (long double)a.z * b.x * c.y, -(long double)a.z * b.y * c.x};
        for (auto term : terms) {
            const auto y = term - compensation[f.component], sum = volumes[f.component] + y;
            compensation[f.component] = (sum - volumes[f.component]) - y;
            volumes[f.component] = sum;
            absoluteVolume[f.component] += std::abs(term);
        }
        triangles.push_back(t);
        Bounds box;
        for (auto p : t)
            extend(box, p);
        boxes.push_back(box);
    }
    for (const auto& [edge, e] : edges) {
        if (e.count == 1)
            ++r.boundaryEdges;
        else if (e.count != 2)
            ++r.nonmanifoldEdges;
        if (e.count == 2 && e.direction != 0)
            ++r.reversedEdges;
    }
    bool vertexLinks = vertexOwnership;
    for (const auto& link : links)
        vertexLinks = singleCyclicLink(link) && vertexLinks;
    std::vector<std::set<std::uint32_t>> shells(g.components.size());
    for (const auto& f : g.faces)
        shells[f.component].insert(find(f.vertex[0]));
    const bool components = std::all_of(shells.begin(), shells.end(), [](const auto& s) { return s.size() == 1; });
    const bool topology = r.boundaryEdges == 0 && r.nonmanifoldEdges == 0 && r.reversedEdges == 0 && vertexLinks && components;
    record("closedOrientedManifold", topology ? GeometryStatus::Pass : GeometryStatus::Fail, "every half-edge, vertex link and component", "each edge has two opposite incidences; single cyclic vertex links; exactly one shell per component");
    record("degenerateDuplicate", r.duplicateFaces == 0 && r.degenerateFaces == 0 ? GeometryStatus::Pass : GeometryStatus::Fail, "all faces, coordinate keys independent of winding; hmin>1e-9m", "duplicate coordinates/faces and minimum triangle height checked");
    bool positive = true;
    for (std::size_t i = 0; i < volumes.size(); ++i) {
        const auto error = 512 * std::numeric_limits<long double>::epsilon() * absoluteVolume[i] + std::numeric_limits<long double>::min();
        positive = positive && volumes[i] > error;
        r.signedVolumesM3.push_back(double(volumes[i] / 6));
    }
    record("outwardPositiveVolume", positive && topology ? GeometryStatus::Pass : GeometryStatus::Fail, "each closed component, local origin, compensated sum", "geometric enclosed volumes only; no mass or inertia inferred");
    bool collision = false;
    std::size_t hitA = 0, hitB = 0;
    if (topology && r.duplicateFaces == 0 && r.degenerateFaces == 0) {
        std::vector<std::size_t> order(g.faces.size());
        std::iota(order.begin(), order.end(), 0);
        std::sort(order.begin(), order.end(), [&](auto a, auto b) { return boxes[a].low.x < boxes[b].low.x; });
        // Exhaustive sweep-and-prune. Bounds select candidates only. Every
        // overlapping pair, including adjacent faces, reaches exact predicates.
        for (std::size_t i = 0; i < order.size() && !collision; ++i) {
            const auto a = order[i];
            for (std::size_t j = i + 1; j < order.size(); ++j) {
                const auto b = order[j];
                if (boxes[b].low.x > boxes[a].high.x)
                    break;
                if (!overlaps(boxes[a], boxes[b]))
                    continue;
                ++r.intersectionCandidates;
                if (intersects(triangles[a], triangles[b], g.faces[a], g.faces[b])) {
                    collision = true;
                    hitA = a;
                    hitB = b;
                    break;
                }
            }
        }
        record("selfAndBoundaryIntersection", collision ? GeometryStatus::Fail : GeometryStatus::Pass, "all represented triangles, all components, no candidate budget cut-off", "filtered orient2d/orient3d with exact signed dyadic fallback; only shared indexed simplex allowed", hitA, hitB);
    } else
        record("selfAndBoundaryIntersection", GeometryStatus::Unknown, "all represented triangles", "invalid topology/degeneracy must be repaired before intersection certification");
    auto wheel = checkStudioWheelDomain(g, 0, 0);
    if (collision && g.faces[hitA].component != g.faces[hitB].component) {
        wheel.status = GeometryStatus::Fail;
        wheel.detail = "actual component boundary intersection witness";
        wheel.firstFace = hitA;
        wheel.secondFace = hitB;
    }
    r.checks.push_back(wheel);
    // A connected cylinder clear of the body boundary lies entirely on the same
    // side as its centre. Boundary separation alone does not determine that side.
    bool tyreSeparation = true;
    for (std::size_t i = 1; i < g.components.size(); ++i)
        for (std::size_t j = i + 1; j < g.components.size(); ++j) {
            const auto a = g.components[i].translation, b = g.components[j].translation;
            tyreSeparation = tyreSeparation && (std::abs(a.x - b.x) > .7 + diagnosticClearanceM || std::abs(a.y - b.y) > .15 + diagnosticClearanceM);
        }
    auto containment = collision ? GeometryStatus::Fail : GeometryStatus::Unknown;
    std::string containmentDetail = "boundary separation or valid closed body unavailable; volume classification not certified";
    if (topology && r.duplicateFaces == 0 && r.degenerateFaces == 0 && !collision && wheel.status == GeometryStatus::Pass && tyreSeparation) {
        containment = GeometryStatus::Pass;
        containmentDetail = "exact ray parity of cylinder centres plus body-vs-enclosing-cylinder separation; disjoint tyre envelopes; trim, rims and internal packaging excluded";
        for (std::size_t w = 1; w < g.components.size(); ++w) {
            const auto side = outsideBody(g.components[w].translation, g, triangles);
            if (side == GeometryStatus::Fail) {
                containment = side;
                containmentDetail = "tyre cylinder centre inside closed body; boundary-clear connected cylinder is contained: " + g.components[w].name;
                break;
            }
            if (side == GeometryStatus::Unknown) {
                containment = side;
                containmentDetail = "exact ray classification unresolved at boundary/edge/vertex degeneracy";
            }
        }
    }
    record("definedStaticClearanceContainment", containment, "closed packaging boundary + four authored tyre surfaces; >1mm assumed diagnostic", containmentDetail);
    record("fullSteeringSuspension", GeometryStatus::Unknown, "joint steering, jounce, camber, toe, hardpoints, hoses and wheel hardware", "certified domain, complete components and minimum safe clearance missing");
    record("hoodPowerPackaging", GeometryStatus::Unknown, "hood [0,65] degrees; all powertrain accessories", "complete inner skin, hinge/support and continuous distance certification missing");
    record("engine720Cycle", GeometryStatus::Unknown, "all engine solids over [0,720] degrees", "task8 engine geometry and full continuous collision validation not provided");
    record("scientificValidation", GeometryStatus::Unknown, "solver / CFD / AeroMap admission", "uncalibrated assumed original geometry; scientific review and remaining engineering gates required");
    return r;
}
std::string studioGeometryCoordinates(const StudioGeometry& g) {
    auto s = stream();
    s << "{\"verticesFloat64\":[";
    bool comma = false;
    for (auto v : g.vertices) {
        if (comma)
            s << ',';
        comma = true;
        s << '[' << v.x << ',' << v.y << ',' << v.z << ']';
    }
    s << "],\"indexedTriangles\":[";
    comma = false;
    for (const auto& f : g.faces) {
        if (comma)
            s << ',';
        comma = true;
        s << '[' << f.vertex[0] << ',' << f.vertex[1] << ',' << f.vertex[2] << ',' << f.component << ',' << int(f.patch) << ']';
    }
    s << "]}";
    return s.str();
}
std::string studioGeometryManifest(const StudioGeometry& g, const std::string& appearance) {
    return object(identity(g, appearance).manifest);
}
std::map<std::string, std::string> studioGeometryPayloads(const StudioGeometry& g, const std::string& appearance) {
    return identity(g, appearance).payloads;
}
std::string studioGeometryAuditJson(const StudioGeometryAudit& r) {
    auto s = stream();
    s << "{\"profile\":" << std::quoted(geometryProfile) << ",\"solverReady\":" << (r.solverReady() ? "true" : "false") << ",\"boundaryEdges\":" << r.boundaryEdges << ",\"nonmanifoldEdges\":" << r.nonmanifoldEdges << ",\"sameDirectionEdges\":" << r.reversedEdges << ",\"duplicateFaces\":" << r.duplicateFaces << ",\"degenerateFaces\":" << r.degenerateFaces << ",\"intersectionCandidates\":" << r.intersectionCandidates << ",\"signedVolumesM3\":[";
    bool comma = false;
    for (auto v : r.signedVolumesM3) {
        if (comma)
            s << ',';
        comma = true;
        s << v;
    }
    s << "],\"checks\":[";
    comma = false;
    for (const auto& c : r.checks) {
        if (comma)
            s << ',';
        comma = true;
        s << "{\"name\":" << std::quoted(c.name) << ",\"status\":" << std::quoted(geometryStatusName(c.status)) << ",\"scope\":" << std::quoted(c.scope) << ",\"detail\":" << std::quoted(c.detail) << ",\"witnessFaces\":[" << c.firstFace << ',' << c.secondFace << "]}";
    }
    s << "]}";
    return s.str();
}
} // namespace vehicle::studio
