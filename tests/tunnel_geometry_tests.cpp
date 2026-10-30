#include "vehicle/tunnel_geometry.hpp"
#include <cmath>
#include <iostream>
#include <map>
#include <limits>
#include <stdexcept>

using namespace vehicle::display;
using namespace vehicle::display::tunnel;
namespace {
void require(bool value, const char* message) {
    if (!value)
        throw std::runtime_error(message);
}
double dot(Point a, Point b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
Point cross(Point a, Point b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
double inspect(const Part& part) {
    double sampledRadiusM = std::numeric_limits<double>::infinity();
    const auto& m = part.mesh;
    require(!m.vertices.empty() && m.indices.size() >= 12 && m.indices.size() % 3 == 0, "empty/invalid triangles");
    require(part.minimumRadiusM >= minimumEdgeRadiusM, "design radius below 0.5mm");
    for (const auto& v : m.vertices) {
        require(std::isfinite(v.position.x) && std::isfinite(v.position.y) && std::isfinite(v.position.z), "nonfinite position");
        require(std::isfinite(dot(v.normal, v.normal)) && std::abs(dot(v.normal, v.normal) - 1) < 1e-10, "nonunit normal");
    }
    std::map<std::pair<unsigned, unsigned>, std::pair<int, int>> edges;
    double volume = 0;
    for (std::size_t i = 0; i < m.indices.size(); i += 3) {
        const auto a = m.indices[i], b = m.indices[i + 1], c = m.indices[i + 2];
        require(a < m.vertices.size() && b < m.vertices.size() && c < m.vertices.size(), "index outside mesh");
        const auto p = m.vertices[a].position, q = m.vertices[b].position, r = m.vertices[c].position;
        const auto n = cross(q - p, r - p);
        require(dot(n, n) > 1e-22, "degenerate triangle");
        require(dot(n, m.vertices[a].normal + m.vertices[b].normal + m.vertices[c].normal) > 0, "inward normal/winding");
        volume += dot(p, cross(q, r)) / 6;
        for (const auto& edge : {std::pair{a, b}, std::pair{b, c}, std::pair{c, a}}) {
            const auto key = std::minmax(edge.first, edge.second);
            auto& count = edges[key];
            ++count.first;
            count.second += edge.first < edge.second ? 1 : -1;
        }
    }
    for (const auto& [edge, count] : edges) {
        require(count.first == 2 && count.second == 0, "open/nonmanifold or inconsistent winding");
        const auto& a = m.vertices[edge.first];
        const auto& b = m.vertices[edge.second];
        const auto dp = b.position - a.position, dn = b.normal - a.normal;
        // Chord/normal turn measures sampled surface curvature, independently
        // of the declared radius. Flat patches have zero normal turn.
        if (dot(dn, dn) > 1e-18) {
            sampledRadiusM = std::min(sampledRadiusM, std::sqrt(dot(dp, dp) / dot(dn, dn)));
            require(sampledRadiusM >= minimumEdgeRadiusM, "mesh sampled curvature below 0.5mm");
        }
        require(dot(a.normal, b.normal) > .35, "abrupt surface normal seam");
    }
    require(volume > 1e-9, "nonpositive enclosed volume");
    return sampledRadiusM;
}
} // namespace
int main() {
    try {
        const auto chamber = chamberGeometry(), turbine = turbineGeometry();
        require(chamber.size() >= 6, "chamber lacks rounded platform and supports");
        require(turbine.size() >= 20, "turbine lacks closed blades/guards");
        require(provenance == "assumed", "incorrect provenance");
        std::size_t triangles = 0, rotors = 0;
        double sampledRadiusM = std::numeric_limits<double>::infinity();
        for (const auto& p : chamber) {
            sampledRadiusM = std::min(sampledRadiusM, inspect(p));
            require(!p.rotor, "chamber rotates");
            triangles += p.mesh.indices.size() / 3;
        }
        for (const auto& p : turbine) {
            sampledRadiusM = std::min(sampledRadiusM, inspect(p));
            triangles += p.mesh.indices.size() / 3;
            if (p.rotor) {
                ++rotors;
                for (const auto& v : p.mesh.vertices) {
                    require(std::hypot(v.position.y, v.position.z) <= rotorEnvelopeRadiusM, "rotor breaches envelope");
                    require(std::abs(v.position.x) < .46, "rotor intersects axial guard");
                }
            }
        }
        // Check actual stationary geometry, not only the declared clearance.
        double innerM = std::numeric_limits<double>::infinity();
        for (const auto& v : turbine.front().mesh.vertices)
            innerM = std::min(innerM, std::hypot(v.position.y, v.position.z));
        require(std::abs(innerM - inletInnerRadiusM) < 1e-10, "inlet radius does not match geometry");
        for (const auto& p : turbine)
            if (!p.rotor)
                for (const auto& v : p.mesh.vertices)
                    if (std::hypot(v.position.y, v.position.z) <= rotorEnvelopeRadiusM)
                        require(v.position.x > .46, "stationary geometry enters swept rotor volume");
        // Every blade has a genuinely thick middle and a continuous swept span.
        for (std::size_t i = 4; i < 11; ++i) {
            double xmin = 1, xmax = -1, rmin = 2, rmax = 0;
            for (const auto& v : turbine[i].mesh.vertices) {
                const double r = std::hypot(v.position.y, v.position.z);
                rmin = std::min(rmin, r);
                rmax = std::max(rmax, r);
                if (r > .65 && r < .85) {
                    xmin = std::min(xmin, v.position.x);
                    xmax = std::max(xmax, v.position.x);
                }
            }
            require(xmax - xmin > .10, "blade is a zero/thin axial sheet");
            require(rmin < .25 && rmax > 1.25, "blade span truncated");
        }
        require(rotors == 8, "expected hub and seven independent thick blades");
        require(inletInnerRadiusM - rotorEnvelopeRadiusM >= .1, "rotor lacks radial clearance");
        std::cout << "PASS closed/outward/unit-normal/finite/nondegenerate meshes; " << triangles << " triangles; " << rotors << " rotor parts; min sampled radius " << sampledRadiusM << " m\n";
    } catch (const std::exception& e) {
        std::cerr << "FAIL " << e.what() << '\n';
        return 1;
    }
}
