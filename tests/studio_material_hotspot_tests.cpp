#include "vehicle/studio_display.hpp"
#include "vehicle/studio_geometry.hpp"
#include <chrono>
#include <iostream>
#include <map>
#include <limits>
#include <set>
#include <stdexcept>
#include <tuple>

using namespace vehicle::studio;
namespace {
void require(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}
std::vector<StudioMaterialSolid> select(const DisplayPacket& packet, const std::set<std::string>& parts) {
    std::map<std::size_t, StudioMaterialSolid> grouped;
    for (const auto& batch : packet) {
        if (!parts.contains(batch.materialPart) || batch.primitive == DisplayPrimitive::Lines ||
            batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        auto& solid = grouped[batch.materialSolid];
        solid.part = batch.materialPart;
        solid.id = batch.materialSolid;
        const auto indices = studioDisplayIndices(batch);
        for (std::size_t i = 0; i < indices.size(); i += 3)
            solid.triangles.push_back({displayPoint(batch.matrix, batch.vertices[indices[i]].position),
                                       displayPoint(batch.matrix, batch.vertices[indices[i + 1]].position),
                                       displayPoint(batch.matrix, batch.vertices[indices[i + 2]].position)});
    }
    std::vector<StudioMaterialSolid> result;
    for (auto& [id, solid] : grouped)
        result.push_back(std::move(solid));
    return result;
}
std::vector<StudioMaterialContact> selectContacts(const std::vector<StudioMaterialContact>& contacts,
                                                  const std::set<std::string>& parts) {
    std::vector<StudioMaterialContact> result;
    for (const auto& contact : contacts)
        if (parts.contains(contact.firstPart) && parts.contains(contact.secondPart))
            result.push_back(contact);
    return result;
}
} // namespace
int main() {
    try {
        const std::array<Vec, 3> face{{{0, 0, 0}, {0, .1, 0}, {0, 0, .1}}};
        const std::array<Vec, 3> coplanar{{{0, .01, .01}, {0, .04, .01}, {0, .01, .04}}};
        require(studioTriangleIntersection(face, coplanar) && studioTriangleIntersection(coplanar, face),
                "exact axis-plane zero must still detect coplanar overlap");
        auto displaced = coplanar;
        for (auto& point : displaced)
            point.x = std::numeric_limits<double>::denorm_min();
        require(!studioTriangleIntersection(face, displaced) && !studioTriangleIntersection(displaced, face),
                "nonzero subnormal separation was mistaken for exact zero");
        const std::array<Vec, 3> adjacent{{face[0], face[1], {0, 0, -.1}}};
        require(!studioTriangleIntersection(face, adjacent, true) && studioTriangleIntersection(face, adjacent),
                "shared-boundary policy changed in the exact-zero fast path");
        auto folded = adjacent;
        folded[2].x = .05;
        require(!studioTriangleIntersection(face, folded, true),
                "noncoplanar exact shared endpoints changed intersection semantics");
        StudioDisplayRequest request;
        request.surface = DisplaySurface::ModelStudio;
        request.object = DisplayObject::Body;
        request.effects = false;
        const auto packet = makeStudioDisplayComponent(DisplayComponent::EngineBay, request);
        const auto contacts = studioEngineContacts(EngineMode::Assembled);
        const std::string support = "fan-support/-1.000000/0.000000";
        // A real dense, closed clamp/terminal/rounded-housing fixture. Repeated
        // audits still run topology, finite contact validation and both directions.
        const std::set<std::string> benchmarkParts{support + "/segment-2", support + "/clamp-2", "radiator"};
        const auto benchmarkSolids = select(packet, benchmarkParts);
        // Freeze the original benchmark's three finite contacts so before/after
        // timing and counters compare identical geometry, not the added seat.
        const std::vector<StudioMaterialContact> benchmarkContacts{
            {support + "/segment-2", support + "/clamp-2", {1.86, -.54, .58}, {.015, .015, .015}},
            {support + "/segment-2", "radiator", {1.845, -.54, .58}, {.027, .012, .012}},
            {support + "/clamp-2", "radiator", {1.845, -.54, .58}, {.027, .012, .012}}};
        require(benchmarkSolids.size() == 3, "hotspot fixture inventory missing");
        const auto start = std::chrono::steady_clock::now();
        StudioMaterialAudit benchmark;
        for (int i = 0; i < 20; ++i) {
            benchmark = auditStudioFixedMaterial(benchmarkSolids, benchmarkContacts);
            require(benchmark.status == GeometryStatus::Pass, "hotspot fixture unexpectedly failed");
        }
        std::cout << "hotspot20_ms="
                  << std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count()
                  << " triangleTests=" << benchmark.triangleTests << " containmentTests=" << benchmark.containmentTests << std::endl;
        for (double side : {-1., 1.}) {
            const std::string name = "fan-support/" + std::to_string(side) + "/0.000000";
            const std::string seat = name + "/radiator-seat";
            const std::set<std::string> unitParts{name + "/segment-2", name + "/clamp-2", seat, "radiator"};
            const auto solids = select(packet, unitParts);
            require(solids.size() == 4, "real annular radiator seat missing (AABB is not engagement)");
            const auto joints = selectContacts(contacts, unitParts);
            require(joints.size() == 5, "seat has missing or transitive host permissions");
            const auto unit = auditStudioFixedMaterial(solids, joints);
            std::cout << "unit " << side << " " << geometryStatusName(unit.status) << " " << unit.firstPart << " / "
                      << unit.secondPart << " " << unit.detail << std::endl;
            require(unit.status == GeometryStatus::Pass, "complete fan terminal/seat/radiator unit failed");
            require(auditStudioFixedMaterial(select(packet, {name + "/segment-2", "radiator"}), {}).status == GeometryStatus::Pass,
                    "terminal/radiator must remain separated without transitive permission");
            const std::set<std::string> clampHost{name + "/clamp-2", "radiator"};
            require(auditStudioFixedMaterial(select(packet, clampHost), {}).status == GeometryStatus::Fail &&
                        auditStudioFixedMaterial(select(packet, clampHost), selectContacts(contacts, clampHost)).status == GeometryStatus::Pass,
                    "clamp/radiator direct engagement was lost or made transitive");
            for (const auto& member : {name + "/segment-2", name + "/clamp-2", std::string("radiator")}) {
                const std::set<std::string> pairParts{member, seat};
                const auto pair = select(packet, pairParts);
                const auto direct = selectContacts(contacts, pairParts);
                require(pair.size() == 2 && direct.size() == 1, "direct seat attachment inventory missing");
                const auto removed = auditStudioFixedMaterial(pair, {});
                const auto restored = auditStudioFixedMaterial(pair, direct);
                require(removed.status == GeometryStatus::Fail &&
                            (removed.detail == "unapproved fixed material boundary intersection" || removed.detail == "source patch inside target material"),
                        "seat removal must expose actual material engagement");
                require(restored.status == GeometryStatus::Pass, "finite seat joint did not restore material validity");
                auto detached = direct;
                detached.front().center = {6, 6, 6};
                const auto invalid = auditStudioFixedMaterial(pair, detached);
                require(invalid.status == GeometryStatus::Fail && invalid.pairs == 0 &&
                            invalid.detail == "authored contact detached from named material",
                        "detached seat contact must fail preflight, not become a default");
                auto remote = pair;
                for (auto& triangle : remote.front().triangles)
                    for (auto& point : triangle)
                        point.x += .2;
                require(auditStudioFixedMaterial(remote, direct).status == GeometryStatus::Fail,
                        "moved material cannot keep its old finite attachment");
            }
        }
        for (int mode = 0; mode < 4; ++mode) {
            StudioDisplayRequest routedRequest = request;
            routedRequest.mode = static_cast<EngineMode>(mode);
            routedRequest.object = mode == 0 ? DisplayObject::Body : DisplayObject::Engine;
            const auto routed = makeStudioDisplayComponent(mode == 0 ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, routedRequest);
            for (const auto& [neck, pipe, axis] : std::array<std::tuple<std::string, std::string, int>, 2>{{{"exhaust-volute-entry/neck", "collector-neck/segment-5", 0},
                                                                                                            {"axial-exhaust-exit/neck", "downpipe/segment-3", 2}}}) {
                const auto solids = select(routed, {neck, pipe});
                require(solids.size() == 2, "complete four-mode nonterminal/socket fixture missing");
                require(auditStudioFixedMaterial(solids, {}).status == GeometryStatus::Pass,
                        "socket permission must not extend to an unconnected route segment");
                double lowM = 8, highM = -8;
                for (const auto& solid : solids)
                    for (const auto& triangle : solid.triangles)
                        for (auto point : triangle) {
                            const double coordinate = axis == 0 ? point.x : point.z;
                            if (solid.part == pipe)
                                lowM = std::min(lowM, coordinate);
                            else
                                highM = std::max(highM, coordinate);
                        }
                require(lowM - highM >= diagnosticClearanceM, "nonterminal/socket clearance below frozen 1 mm");
                std::cout << "nonterminal_socket " << mode << " " << pipe << " gap_m=" << lowM - highM << std::endl;
            }
            require(auditStudioFixedMaterial(select(routed, {"turbo-outlet", "downpipe/segment-0"}), {}).status == GeometryStatus::Pass,
                    "first terminal cap must not re-enter the unconnected outlet host");
            require(auditStudioFixedMaterial(select(routed, {"axial-exhaust-exit/neck", "downpipe/segment-1"}), {}).status == GeometryStatus::Pass,
                    "vertical rise must stay outside the finite socket");
        }
        for (double side : {-1., 1.}) {
            const std::string frame = "intercooler-frame/" + std::to_string(side) + "/0.000000";
            const std::string neck = side < 0 ? "intercooler-hot/neck" : "intercooler-cold/neck";
            const std::set<std::string> parts{frame + "/segment-2", frame + "/clamp-2", "intercooler", neck};
            const auto solids = select(packet, parts);
            require(solids.size() == 4, "complete intercooler support/socket fixture missing");
            double clampHighM = -8, neckLowM = 8;
            for (const auto& solid : solids)
                for (const auto& triangle : solid.triangles)
                    for (auto point : triangle) {
                        if (solid.part == frame + "/clamp-2")
                            clampHighM = std::max(clampHighM, point.z);
                        if (solid.part == neck)
                            neckLowM = std::min(neckLowM, point.z);
                    }
            std::cout << "intercooler_support " << side << " clamp_neck_gap_m=" << neckLowM - clampHighM << std::endl;
            require(neckLowM - clampHighM >= diagnosticClearanceM, "intercooler clamp/socket gap below frozen 1 mm");
            require(auditStudioFixedMaterial(solids, selectContacts(contacts, parts)).status == GeometryStatus::Pass,
                    "complete intercooler support/socket unit has an unapproved intrusion");
            for (const auto& member : {frame + "/segment-2", frame + "/clamp-2"}) {
                const std::set<std::string> attached{member, "intercooler"};
                require(auditStudioFixedMaterial(select(packet, attached), {}).status == GeometryStatus::Fail &&
                            auditStudioFixedMaterial(select(packet, attached), selectContacts(contacts, attached)).status == GeometryStatus::Pass,
                        "intercooler support lost its actual host engagement");
                require(auditStudioFixedMaterial(select(packet, {member, neck}), {}).status == GeometryStatus::Pass,
                        "common host must not legalize support/socket contact");
            }
        }
        // The continuous hood red witness was the lower negative-Y strut
        // through the unconnected inlet hose, not a legitimate support joint.
        const auto inletMaterial = select(packet, {"intake-hose/segment-0", "intake-hose/clamp-0"});
        require(inletMaterial.size() == 2, "required inlet/support regression material missing");
        double inletHighM = -8, strutLowM = 8;
        for (const auto& solid : inletMaterial)
            for (const auto& triangle : solid.triangles)
                for (auto point : triangle)
                    inletHighM = std::max(inletHighM, point.z);
        for (const auto& batch : makeStudioDisplayComponent(DisplayComponent::HoodSupports, request))
            if (batch.assemblyRole == "support-strut") {
                const auto indices = studioDisplayIndices(batch);
                for (auto index : indices)
                    strutLowM = std::min(strutLowM, displayPoint(batch.matrix, batch.vertices[index].position).z);
            }
        std::cout << "closed_strut_inlet_gap_m=" << strutLowM - inletHighM << std::endl;
        require(strutLowM - inletHighM >= diagnosticClearanceM,
                "closed hood support intrudes into the unconnected inlet/clamp envelope");
        std::cout << "PASS studio.material_hotspot; fullTask8=false; scientific=unvalidated\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
