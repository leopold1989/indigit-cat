#pragma once

#include "vehicle/display_geometry.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <map>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>

// Original assumed display surfaces; metres, right-handed Z-up. No physics use.
namespace vehicle::display::tunnel {
inline constexpr std::string_view provenance = "assumed";
inline constexpr double minimumEdgeRadiusM = .0005;
inline constexpr double floorFilletRadiusM = .08;
inline constexpr double bladeHalfThicknessM = .065;
inline constexpr double guardTubeRadiusM = .018;
inline constexpr double rotorEnvelopeRadiusM = 1.30;
inline constexpr double inletInnerRadiusM = 1.42;
struct Vertex {
    Point position, normal;
};
struct Mesh {
    std::vector<Vertex> vertices;
    std::vector<std::uint32_t> indices;
};
enum class Material { Floor,
                      Shell,
                      Metal,
                      Accent,
                      Dark };
struct Part {
    Mesh mesh;
    Material material;
    bool rotor;
    // Conservative design radius of the underlying smooth display surface.
    // Primitive radii are analytic; swept surfaces also have sampled regression.
    // Triangle facets approximate that surface; this is not manufacturing CAD.
    double minimumRadiusM = minimumEdgeRadiusM;
};
namespace detail {
inline Point cross(Point a, Point b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline double dot(Point a, Point b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
inline void triangle(Mesh& m, std::uint32_t a, std::uint32_t b, std::uint32_t c) {
    m.indices.insert(m.indices.end(), {a, b, c});
}
inline void finish(Mesh& m) {
    double volume = 0;
    for (std::size_t i = 0; i < m.indices.size(); i += 3)
        volume += dot(m.vertices[m.indices[i]].position,
                      cross(m.vertices[m.indices[i + 1]].position, m.vertices[m.indices[i + 2]].position));
    if (volume < 0)
        for (std::size_t i = 0; i < m.indices.size(); i += 3)
            std::swap(m.indices[i + 1], m.indices[i + 2]);
    for (std::size_t i = 0; i < m.indices.size(); i += 3) {
        const auto a = m.indices[i], b = m.indices[i + 1], c = m.indices[i + 2];
        const auto n = cross(m.vertices[b].position - m.vertices[a].position,
                             m.vertices[c].position - m.vertices[a].position);
        for (auto index : {a, b, c})
            m.vertices[index].normal = m.vertices[index].normal + n;
    }
    for (auto& v : m.vertices)
        v.normal = v.normal * (1 / std::sqrt(dot(v.normal, v.normal)));
}
// Single shared vertices at both poles and periodic seams: no coincident caps,
// zero-area pole quads, open borders or flat end-cap normal discontinuities.
template <class Surface>
inline Mesh spindle(Surface surface, int along = 48, int around = 40) {
    Mesh m;
    m.vertices.push_back({surface(0., 0.), {}});
    for (int i = 1; i < along; ++i)
        for (int j = 0; j < around; ++j)
            m.vertices.push_back({surface(pi * i / along, 2 * pi * j / around), {}});
    const auto tip = static_cast<std::uint32_t>(m.vertices.size());
    m.vertices.push_back({surface(pi, 0.), {}});
    for (int j = 0; j < around; ++j) {
        const auto a = static_cast<std::uint32_t>(1 + j), b = static_cast<std::uint32_t>(1 + (j + 1) % around);
        triangle(m, 0, b, a);
        triangle(m, tip, a + (along - 2) * around, b + (along - 2) * around);
    }
    for (int i = 0; i < along - 2; ++i)
        for (int j = 0; j < around; ++j) {
            const auto a = static_cast<std::uint32_t>(1 + i * around + j);
            const auto b = static_cast<std::uint32_t>(1 + i * around + (j + 1) % around);
            triangle(m, a, b, b + around);
            triangle(m, a, b + around, a + around);
        }
    finish(m);
    return m;
}
inline Mesh ellipsoid(Point centerM, Point radiiM) {
    return spindle([=](double a, double b) {
        return centerM + Point{radiiM.x * std::cos(a), radiiM.y * std::sin(a) * std::cos(b), radiiM.z * std::sin(a) * std::sin(b)};
    });
}
// Elliptic toroidal section, continuous at the mouth and both axial extremes.
inline Mesh ring(double xM, double radiusM, double axialM, double radialM) {
    constexpr int around = 128, section = 32;
    Mesh m;
    for (int i = 0; i < around; ++i)
        for (int j = 0; j < section; ++j) {
            const double a = 2 * pi * i / around, b = 2 * pi * j / section;
            const double r = radiusM + radialM * std::cos(b);
            m.vertices.push_back({{xM + axialM * std::sin(b), r * std::cos(a), r * std::sin(a)}, {}});
        }
    for (int i = 0; i < around; ++i)
        for (int j = 0; j < section; ++j) {
            const auto a = static_cast<std::uint32_t>(i * section + j);
            const auto b = static_cast<std::uint32_t>(((i + 1) % around) * section + j);
            const auto c = static_cast<std::uint32_t>(((i + 1) % around) * section + (j + 1) % section);
            const auto d = static_cast<std::uint32_t>(i * section + (j + 1) % section);
            triangle(m, a, b, c);
            triangle(m, a, c, d);
        }
    finish(m);
    return m;
}
inline Mesh roundedBox(Point centerM, Point halfM, double radiusM) {
    // Map the boundary of a cuboid onto its Minkowski-rounded core. Sampling
    // includes each plane/fillet junction. Integer keys weld all six face seams.
    constexpr int count = 10;
    const std::array<double, count> fractions{-1, -.8, -.5, -.2, 0, 0, .2, .5, .8, 1};
    const std::array<double, 3> half{halfM.x, halfM.y, halfM.z};
    std::array<std::array<double, count>, 3> levels{};
    for (int axis = 0; axis < 3; ++axis)
        for (int i = 0; i < count; ++i)
            levels[axis][i] = (i < count / 2 ? -1 : 1) * (half[axis] - radiusM) + radiusM * fractions[i];
    Mesh m;
    std::map<std::tuple<int, int, int>, std::uint32_t> welded;
    const auto vertex = [&](std::array<int, 3> key) {
        const auto tuple = std::tuple{key[0], key[1], key[2]};
        if (const auto it = welded.find(tuple); it != welded.end())
            return it->second;
        std::array<double, 3> core{}, delta{};
        for (int k = 0; k < 3; ++k) {
            const double raw = levels[k][key[k]], extent = half[k] - radiusM;
            core[k] = std::clamp(raw, -extent, extent);
            delta[k] = raw - core[k];
        }
        const double scale = radiusM / std::hypot(delta[0], delta[1], delta[2]);
        const auto id = static_cast<std::uint32_t>(m.vertices.size());
        m.vertices.push_back({centerM + Point{core[0] + scale * delta[0], core[1] + scale * delta[1], core[2] + scale * delta[2]}, {}});
        welded.emplace(tuple, id);
        return id;
    };
    for (int axis = 0; axis < 3; ++axis)
        for (int side : {0, count - 1})
            for (int i = 0; i < count - 1; ++i)
                for (int j = 0; j < count - 1; ++j) {
                    std::array<int, 3> key{};
                    key[axis] = side;
                    const int u = (axis + 1) % 3, v = (axis + 2) % 3;
                    key[u] = i;
                    key[v] = j;
                    const auto a = vertex(key);
                    key[u] = i + 1;
                    const auto b = vertex(key);
                    key[v] = j + 1;
                    const auto c = vertex(key);
                    key[u] = i;
                    const auto d = vertex(key);
                    if (side == 0) {
                        triangle(m, a, c, b);
                        triangle(m, a, d, c);
                    } else {
                        triangle(m, a, b, c);
                        triangle(m, a, c, d);
                    }
                }
    finish(m);
    // Exact normals preserve broad planar surfaces up to their tangent fillets.
    for (auto& v : m.vertices) {
        const auto p = v.position - centerM;
        const Point n{p.x - std::clamp(p.x, -halfM.x + radiusM, halfM.x - radiusM),
                      p.y - std::clamp(p.y, -halfM.y + radiusM, halfM.y - radiusM),
                      p.z - std::clamp(p.z, -halfM.z + radiusM, halfM.z - radiusM)};
        v.normal = n * (1 / std::sqrt(dot(n, n)));
    }
    return m;
}
// Ellipsoidal span parameter (1-cos(a))/2 and sin(a) cross sections round
// both span ends; smooth pitch/sweep retain thick elliptical leading/trailing edges.
inline Mesh blade(double phase) {
    return spindle([=](double a, double b) {
        const double t = (1 - std::cos(a)) / 2, rM = .20 + 1.07 * t;
        const double sweep = phase + .43 * t * t, pitch = -.48 + .26 * t;
        const Point radial{0, std::cos(sweep), std::sin(sweep)}, tangent{0, -std::sin(sweep), std::cos(sweep)};
        const double chordM = (.22 + .055 * std::sin(pi * t)) * std::sin(a) * std::cos(b);
        const double thickM = bladeHalfThicknessM * std::sin(a) * std::sin(b);
        return radial * rM + tangent * (chordM * std::cos(pitch) - thickM * std::sin(pitch)) +
               Point{.035 * std::sin(pi * t) + chordM * std::sin(pitch) + thickM * std::cos(pitch), 0, 0};
    },
                   64, 40);
}
inline Mesh arch(double xM, double leanM) {
    // A tapered oval-section arch with ellipsoidal tips buried in the platform.
    return spindle([=](double a, double b) {
        const double t = (1 - std::cos(a)) / 2, arc = pi * t;
        const Point center{xM + leanM * std::sin(arc), -3.12 * std::cos(arc), -.10 + 3.58 * std::sin(arc)};
        const Point normal{0, -std::cos(arc), std::sin(arc)};
        return center + Point{.18 * std::sin(a) * std::cos(b), 0, 0} + normal * (.14 * std::sin(a) * std::sin(b));
    },
                   96, 32);
}
} // namespace detail
inline std::vector<Part> chamberGeometry() {
    std::vector<Part> parts;
    parts.push_back({detail::roundedBox({0, 0, -.16}, {7.4, 3.65, .14}, floorFilletRadiusM), Material::Floor, false, floorFilletRadiusM});
    // The moving road surface is a separate rounded solid, with its top at z=0.
    parts.push_back({detail::roundedBox({0, 0, -.065}, {4.65, 1.68, .065}, .035), Material::Dark, false, .035});
    parts.push_back({detail::arch(-4.8, .38), Material::Shell, false, .001});
    parts.push_back({detail::arch(5.9, -.24), Material::Metal, false, .001});
    for (double yM : {-3.38, 3.38})
        parts.push_back({detail::roundedBox({.4, yM, -.015}, {5.8, .025, .025}, .018), Material::Accent, false, .018});
    return parts;
}
// Local origin at rotor centre, airflow +X; caller places/yaws the entire fan.
// Rotor-marked parts alone rotate around local X. Cache immutable meshes in UI.
inline std::vector<Part> turbineGeometry() {
    std::vector<Part> parts;
    parts.push_back({detail::ring(0, inletInnerRadiusM + .17, .46, .17), Material::Shell, false, .06});
    parts.push_back({detail::ring(-.20, 1.762, .055, .035), Material::Metal, false, .02});
    parts.push_back({detail::ring(.34, 1.73, .035, .025), Material::Accent, false, .017});
    parts.push_back({detail::ellipsoid({0, 0, 0}, {.38, .29, .29}), Material::Metal, true, .20});
    for (int i = 0; i < 7; ++i)
        parts.push_back({detail::blade(2 * pi * i / 7), i == 0 ? Material::Accent : Material::Metal, true, .002});
    for (double rM : {.70, 1.10})
        parts.push_back({detail::ring(.58, rM, guardTubeRadiusM, guardTubeRadiusM), Material::Dark, false, guardTubeRadiusM});
    for (int i = 0; i < 3; ++i) {
        const double angle = 2 * pi * i / 3 + pi / 6;
        auto strut = detail::ellipsoid({.62, .87, 0}, {.055, .61, .07});
        for (auto& v : strut.vertices) {
            const auto rotate = [=](Point p) { return Point{p.x, p.y * std::cos(angle) - p.z * std::sin(angle), p.y * std::sin(angle) + p.z * std::cos(angle)}; };
            v.position = rotate(v.position);
            v.normal = rotate(v.normal);
        }
        parts.push_back({std::move(strut), Material::Dark, false, .004});
    }
    for (double yM : {-1.15, 1.15}) {
        parts.push_back({detail::roundedBox({.05, yM, -1.55}, {.55, .30, .13}, .09), Material::Shell, false, .09});
        parts.push_back({detail::ellipsoid({.05, yM, -1.27}, {.18, .15, .40}), Material::Metal, false, .05});
    }
    return parts;
}
} // namespace vehicle::display::tunnel
