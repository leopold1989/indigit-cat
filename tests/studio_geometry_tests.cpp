#include "vehicle/studio_geometry.hpp"
#include "vehicle/common/sha256.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
using namespace vehicle::studio;
namespace {
void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}
void save(const std::filesystem::path& p, const std::string& bytes) {
    std::ofstream f(p, std::ios::binary);
    f << bytes;
    f.close();
    require(bool(f), "artifact write failed: " + p.string());
}
GeometryStatus status(const StudioGeometryAudit& r, const std::string& name) {
    for (const auto& c : r.checks)
        if (c.name == name)
            return c.status;
    throw std::runtime_error("check missing: " + name);
}
std::string field(const std::string& json, const std::string& name) {
    const auto start = json.find("\"" + name + "\":\"");
    require(start != std::string::npos, "manifest field missing: " + name);
    const auto a = start + name.size() + 4, b = json.find('"', a);
    return json.substr(a, b - a);
}
} // namespace
int main(int argc, char** argv) {
    const std::filesystem::path dir = argc > 1 ? argv[1] : "studio-geometry-qa";
    try {
        std::filesystem::create_directories(dir / "happy");
        std::filesystem::create_directories(dir / "failure");
        const auto g = makeStudioGeometry(), again = makeStudioGeometry();
        const auto coordinates = studioGeometryCoordinates(g), manifest = studioGeometryManifest(g);
        save(dir / "happy" / "geometry.float64.json", coordinates);
        save(dir / "happy" / "geometry-repeat.float64.json", studioGeometryCoordinates(again));
        save(dir / "happy" / "manifest.json", manifest);
        save(dir / "happy" / "manifest-repeat.json", studioGeometryManifest(again));
        const auto payloads = studioGeometryPayloads(g);
        for (const auto& [name, bytes] : payloads)
            save(dir / "happy" / name, bytes);
        require(payloads == studioGeometryPayloads(again), "canonical buffers/payloads not deterministic");
        for (const auto& [name, domain] : std::map<std::string, std::string>{{"assembly", "studio-assembly-1"}, {"scientific", "studio-scientific-1"}, {"appearance", "studio-appearance-1"}, {"package", "studio-package-1"}}) {
            const auto digest = vehicle::common::sha256(domain + std::string(1, '\0') + payloads.at(name + ".canonical.json"));
            require(field(manifest, name == "scientific" ? "scientificGeometryHash" : name + "Hash") == digest, "domain payload identity disagrees: " + name);
        }
        require(coordinates == studioGeometryCoordinates(again) && manifest == studioGeometryManifest(again), "fixed export not deterministic");
        require(std::string(bodyId) == "original-sculpted-fastback-display-v1" && std::string(engineeringBodyId) != bodyId, "old identity overwritten");
        const auto recolored = studioGeometryManifest(g, "red-paint");
        save(dir / "happy" / "recolored.manifest.json", recolored);
        require(field(manifest, "scientificGeometryHash") == field(recolored, "scientificGeometryHash") && field(manifest, "assemblyHash") == field(recolored, "assemblyHash"), "appearance changed scientific/assembly identity");
        require(field(manifest, "appearanceHash") != field(recolored, "appearanceHash") && field(manifest, "packageHash") != field(recolored, "packageHash"), "appearance/package identity did not change");
        auto moved = g;
        moved.components[1].translation.z += .01;
        require(field(studioGeometryManifest(moved), "assemblyHash") != field(manifest, "assemblyHash"), "transform missing from assembly identity");
        require(field(studioGeometryManifest(moved), "scientificGeometryHash") != field(manifest, "scientificGeometryHash"), "assembly transform missing from scientific identity");
        auto negativeZero = g;
        for (auto& p : negativeZero.vertices) {
            if (p.x == 0)
                p.x = -0.;
            if (p.y == 0)
                p.y = -0.;
            if (p.z == 0)
                p.z = -0.;
        }
        require(studioGeometryPayloads(negativeZero) == payloads, "negative zero changes canonical geometry identity");
        auto changed = g;
        changed.vertices[0].z += .0001;
        require(field(studioGeometryManifest(changed), "scientificGeometryHash") != field(manifest, "scientificGeometryHash"), "coordinate mutation missing from scientific identity");
        std::map<std::tuple<double, double, double>, std::size_t> points;
        for (auto p : g.vertices)
            points[{p.x, p.y, p.z}]++;
        for (double x : g.xEvents)
            for (double t : g.tEvents) {
                const auto v = top(x, t);
                require(points.contains({v.x, v.y, v.z}), "original top rail coordinate moved");
            }
        // Independently reconstruct half-edge incidence from the public mesh.
        std::map<std::pair<std::uint32_t, std::uint32_t>, std::pair<int, int>> edges;
        for (const auto& f : g.faces)
            for (int k = 0; k < 3; ++k) {
                const auto a = f.vertex[k], b = f.vertex[(k + 1) % 3];
                auto& e = edges[std::minmax(a, b)];
                ++e.first;
                e.second += a < b ? 1 : -1;
            }
        for (const auto& [key, e] : edges)
            require(e.first == 2 && e.second == 0, "independent half-edge closure failed");
        const auto audit = auditStudioGeometry(g);
        save(dir / "happy" / "audit.json", studioGeometryAuditJson(audit));
        for (const char* check : {"finiteIndicesComponents", "closedOrientedManifold", "degenerateDuplicate", "outwardPositiveVolume", "selfAndBoundaryIntersection", "wheelSweep", "definedStaticClearanceContainment"})
            require(status(audit, check) == GeometryStatus::Pass, std::string("happy check not PASS: ") + check);
        require(!audit.solverReady(), "unknown checks promoted solverReady");
        require(checkStudioWheelDomain(g, .1, 0).status == GeometryStatus::Unknown && checkStudioWheelDomain(g, 0, .01).status == GeometryStatus::Unknown, "unknown steering/jounce domain promoted");
        double maxArchRepair = 0, maxFacetTopDeviation = 0;
        for (int i = 0; i <= 470000; ++i) {
            const double x = -2.35 + 4.7 * i / 470000.;
            maxArchRepair = std::max(maxArchRepair, std::abs(engineeringArch(x) - arch(x)));
        }
        for (std::size_t i = 0; i + 1 < g.xEvents.size(); ++i)
            for (std::size_t j = 0; j + 1 < g.tEvents.size(); ++j) {
                const double a = g.xEvents[i], b = g.xEvents[i + 1], c = g.tEvents[j], d = g.tEvents[j + 1];
                const auto flat = (top(a, c) + top(b, d)) * .5, exact = top((a + b) / 2, (c + d) / 2);
                maxFacetTopDeviation = std::max(maxFacetTopDeviation, std::sqrt(dot(flat - exact, flat - exact)));
            }
        save(dir / "happy" / "surface-deviation.json", "{\"originalTopCoordinatesPreserved\":true,\"topDiagonalMidpointDeviationM\":" + std::to_string(maxFacetTopDeviation) + ",\"archRepairSampleMaxM\":" + std::to_string(maxArchRepair) + ",\"archRepairAnalyticBoundM\":0.17,\"deviationScope\":\"sampled discrepancy, not smooth-surface certification; new floor/well coverage has no prior connected boundary\"}");
        const auto reject = [&](const char* scenario, StudioGeometry bad, const char* check) {const auto result=auditStudioGeometry(bad);save(dir/"failure"/(std::string(scenario)+".audit.json"),studioGeometryAuditJson(result));save(dir/"failure"/(std::string(scenario)+".manifest.json"),studioGeometryManifest(bad));require(status(result,check)==GeometryStatus::Fail,std::string("negative not rejected: ")+scenario);require(!result.solverReady(),"bad geometry solverReady");std::cout<<"REJECT "<<scenario<<" "<<check<<'\n'; };
        auto missing = g;
        missing.faces.erase(missing.faces.begin());
        reject("missing-face", std::move(missing), "closedOrientedManifold");
        auto flipped = g;
        std::swap(flipped.faces[0].vertex[0], flipped.faces[0].vertex[1]);
        reject("flipped-face", std::move(flipped), "closedOrientedManifold");
        auto duplicate = g;
        duplicate.faces.push_back(duplicate.faces.front());
        std::swap(duplicate.faces.back().vertex[0], duplicate.faces.back().vertex[1]);
        reject("duplicate-reversed", std::move(duplicate), "degenerateDuplicate");
        auto self = g;
        std::uint32_t tip = 0;
        double best = 100;
        for (const auto& f : g.faces)
            if (f.patch == BodyPatch::Paint)
                for (auto v : f.vertex) {
                    const auto p = g.vertices[v];
                    const double d = p.x * p.x + p.y * p.y;
                    if (d < best) {
                        best = d;
                        tip = v;
                    }
                }
        self.vertices[tip].z = .1;
        reject("self-intersection", std::move(self), "selfAndBoundaryIntersection");
        auto swept = g;
        swept.components[1].translation.z += .4;
        reject("wheel-sweep-witness", std::move(swept), "wheelSweep");
        auto inward = g;
        for (auto& f : inward.faces)
            std::swap(f.vertex[0], f.vertex[1]);
        reject("inward-shells", std::move(inward), "outwardPositiveVolume");
        // Boundary separation alone does not exclude a tyre wholly inside the body.
        auto contained = g;
        contained.components[1].translation = {0, 0, .60};
        const auto containedAudit = auditStudioGeometry(contained);
        save(dir / "failure" / "contained-tyre.audit.json", studioGeometryAuditJson(containedAudit));
        require(status(containedAudit, "selfAndBoundaryIntersection") == GeometryStatus::Pass, "contained witness must have disjoint boundaries");
        require(status(containedAudit, "wheelSweep") == GeometryStatus::Pass, "contained witness must clear the body boundary cylinder test");
        reject("contained-tyre", std::move(contained), "definedStaticClearanceContainment");
        // The three axis rays meet face diagonals and the diagonal ray meets a
        // cube vertex. Exact direction reselection must still detect containment.
        StudioGeometry rayCase;
        rayCase.components = g.components;
        rayCase.components[1].translation = {0, 0, 0};
        rayCase.components[2].translation = {2, 2, 0};
        rayCase.components[3].translation = {-2, 2, 0};
        rayCase.components[4].translation = {2, -2, 0};
        rayCase.vertices = {{-.5, -.5, -.5}, {.5, -.5, -.5}, {.5, .5, -.5}, {-.5, .5, -.5}, {-.5, -.5, .5}, {.5, -.5, .5}, {.5, .5, .5}, {-.5, .5, .5}};
        for (const std::array<std::uint32_t, 3> face : std::array<std::array<std::uint32_t, 3>, 12>{{{0, 2, 1}, {0, 3, 2}, {4, 5, 6}, {4, 6, 7}, {0, 4, 7}, {0, 7, 3}, {1, 2, 6}, {1, 6, 5}, {0, 1, 5}, {0, 5, 4}, {3, 7, 6}, {3, 6, 2}}})
            rayCase.faces.push_back({face, 0, BodyPatch::Paint});
        std::map<std::uint32_t, std::uint32_t> tyreIndices;
        for (auto f : g.faces)
            if (f.component != 0) {
                for (auto& v : f.vertex) {
                    const auto [it, added] = tyreIndices.emplace(v, std::uint32_t(rayCase.vertices.size()));
                    if (added)
                        rayCase.vertices.push_back(g.vertices[v]);
                    v = it->second;
                }
                rayCase.faces.push_back(f);
            }
        const auto rayAudit = auditStudioGeometry(rayCase);
        save(dir / "failure" / "contained-ray-edge-vertex.audit.json", studioGeometryAuditJson(rayAudit));
        for (const char* check : {"closedOrientedManifold", "degenerateDuplicate", "outwardPositiveVolume", "selfAndBoundaryIntersection", "wheelSweep"})
            require(status(rayAudit, check) == GeometryStatus::Pass, std::string("ray-degeneracy precondition failed: ") + check);
        require(status(rayAudit, "definedStaticClearanceContainment") == GeometryStatus::Fail, "edge/vertex ray retries missed contained tyre");
        require(!rayAudit.solverReady(), "contained ray-degeneracy geometry solverReady");
        save(dir / "receipt.json", "{\"passed\":true,\"scientificValidation\":false,\"solverReady\":false,\"negativeCases\":[\"missing-face\",\"flipped-face\",\"duplicate-reversed\",\"self-intersection\",\"wheel-sweep-witness\",\"inward-shells\",\"contained-tyre\"]}");
        std::cout << "PASS studio.geometry; vertices=" << g.vertices.size() << " triangles=" << g.faces.size() << " intersectionCandidates=" << audit.intersectionCandidates << " solverReady=false; artifacts=" << dir.string() << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
