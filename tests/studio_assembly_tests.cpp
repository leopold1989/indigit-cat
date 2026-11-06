#include "vehicle/studio_assembly.hpp"
#include "vehicle/studio_display.hpp"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <limits>
#include <map>
#include <set>
#include <utility>

using namespace vehicle::studio;
namespace {
void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}
double norm(Vec v) {
    return std::sqrt(dot(v, v));
}
std::vector<StudioMaterialSolid> selectedSourceMaterials(const DisplayPacket& packet, const std::set<std::string>& parts, bool preserveConstruction = false) {
    std::map<std::size_t, StudioMaterialSolid> grouped;
    for (const auto& batch : packet) {
        if (!parts.contains(batch.materialPart) || batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
            continue;
        auto& solid = grouped[batch.materialSolid];
        solid.part = batch.materialPart;
        solid.id = batch.materialSolid;
        if (preserveConstruction) {
            solid.constructionInstance = batch.constructionInstance;
            solid.constructionCell = batch.constructionCell;
        }
        const auto indices = studioDisplayIndices(batch);
        for (std::size_t i = 0; i < indices.size(); i += 3)
            solid.triangles.push_back({displayPoint(batch.matrix, batch.vertices[indices[i]].position), displayPoint(batch.matrix, batch.vertices[indices[i + 1]].position), displayPoint(batch.matrix, batch.vertices[indices[i + 2]].position)});
    }
    std::vector<StudioMaterialSolid> solids;
    for (auto& [id, solid] : grouped)
        solids.push_back(std::move(solid));
    return solids;
}
AssemblyCaseConstruction selectedSourceConstruction(const std::vector<StudioMaterialSolid>& solids, EngineMode mode) {
    AssemblyCaseConstruction selected;
    std::set<std::pair<std::string, std::string>> cells;
    for (const auto& solid : solids)
        if (!solid.constructionInstance.empty())
            cells.emplace(solid.constructionInstance, solid.constructionCell);
    const auto& recipe = assemblyCaseConstruction(mode);
    for (const auto& cell : recipe.cells)
        if (cells.contains({cell.instance, cell.cell}))
            selected.cells.push_back(cell);
    for (const auto& join : recipe.joins)
        if (cells.contains({join.firstInstance, join.firstCell}) && cells.contains({join.secondInstance, join.secondCell}))
            selected.joins.push_back(join);
    return selected;
}
std::ofstream output(const std::filesystem::path& path) {
    std::ofstream out(path);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out << std::setprecision(17);
    return out;
}
template <class F>
void rejects(std::ofstream& log, const char* name, F call) {
    bool rejected = false;
    try {
        call();
    } catch (const std::invalid_argument& e) {
        rejected = true;
        log << name << ",rejected," << std::quoted(e.what()) << '\n';
    }
    require(rejected, name);
}
} // namespace
int main(int argc, char** argv) {
    try {
        const std::filesystem::path root = argc > 1 ? argv[1] : "studio-assembly-qa";
        std::filesystem::create_directories(root / "happy");
        std::filesystem::create_directories(root / "failure");
        // The two old standalone inventories are closed; only the full acceptance entry remains.
        require(argc <= 2 || (argc == 3 && std::string_view(argv[2]) == "--material-controls"), "unexpected assembly arguments");
        const auto materialBox = [](const std::string& name, Vec center, Vec half, bool fitting = true) {
            const Vec p[]{center + Vec{-half.x, -half.y, -half.z}, center + Vec{half.x, -half.y, -half.z},
                          center + Vec{half.x, half.y, -half.z}, center + Vec{-half.x, half.y, -half.z},
                          center + Vec{-half.x, -half.y, half.z}, center + Vec{half.x, -half.y, half.z},
                          center + Vec{half.x, half.y, half.z}, center + Vec{-half.x, half.y, half.z}};
            constexpr int faces[][3]{{0, 2, 1}, {0, 3, 2}, {4, 5, 6}, {4, 6, 7}, {0, 1, 5}, {0, 5, 4}, {1, 2, 6}, {1, 6, 5}, {2, 3, 7}, {2, 7, 6}, {3, 0, 4}, {3, 4, 7}};
            StudioMaterialSolid solid{name, {}, fitting};
            for (const auto& f : faces)
                solid.triangles.push_back({p[f[0]], p[f[1]], p[f[2]]});
            return solid;
        };
        std::vector<std::string> materialControlFailures;
        const auto recordMaterial = [&](const char* name, const StudioMaterialAudit& r, GeometryStatus expected) {
            auto log = output(root / (std::string(expected == GeometryStatus::Pass ? "happy/" : "failure/") + name + ".json"));
            log
                << "{\"status\":" << std::quoted(geometryStatusName(r.status)) << ",\"detail\":" << std::quoted(r.detail)
                << ",\"firstPart\":" << std::quoted(r.firstPart) << ",\"secondPart\":" << std::quoted(r.secondPart)
                << ",\"pairs\":" << r.pairs << ",\"triangleTests\":" << r.triangleTests << ",\"containmentTests\":" << r.containmentTests
                << ",\"canonicalGuardUsed\":false,\"expected\":" << std::quoted(geometryStatusName(expected));
            for (const auto& [key, triangle] : std::array<std::pair<const char*, std::array<Vec, 3>>, 2>{{{"firstWitness", r.firstWitness}, {"secondWitness", r.secondWitness}}}) {
                log << ",\"" << key << "\":[";
                for (int i = 0; i < 3; ++i) {
                    if (i)
                        log << ',';
                    log << '[' << triangle[i].x << ',' << triangle[i].y << ',' << triangle[i].z << ']';
                }
                log << ']';
            }
            log << '}';
            if (r.status != expected)
                materialControlFailures.push_back(std::string(name) + ": " + geometryStatusName(r.status) + ": " + r.detail);
        };
        // These cases exercise the changed shared geometry path. They cannot
        // pass by reaching only the unrelated canonical packet/tamper guard.
        const auto fitting = materialBox("fitting", {0, 0, 0}, {.10, .10, .10});
        const auto crossedCase = materialBox("case", {.18, 0, 0}, {.10, .10, .10}, false);
        const auto crossedFitting = materialBox("other-fitting", {.18, 0, 0}, {.10, .10, .10});
        const auto throughCase = auditStudioFixedMaterial({fitting, crossedCase}, {});
        recordMaterial("fixed-through-case", throughCase, GeometryStatus::Fail);
        require(throughCase.pairs > 0 && throughCase.triangleTests > 0 && throughCase.detail == "unapproved fixed material boundary intersection", "case crossing did not reach geometric predicate");
        const auto throughFitting = auditStudioFixedMaterial({fitting, crossedFitting}, {});
        recordMaterial("fixed-through-fixed", throughFitting, GeometryStatus::Fail);
        require(throughFitting.pairs > 0 && throughFitting.detail == "unapproved fixed material boundary intersection", "fixed crossing did not reach geometric predicate");
        const auto contained = auditStudioFixedMaterial({materialBox("contained", {}, {.01, .01, .01}), materialBox("case", {}, {.10, .10, .10}, false)}, {});
        recordMaterial("fixed-wholly-contained", contained, GeometryStatus::Fail);
        require(contained.containmentTests > 0 && contained.detail == "source patch inside target material", "inside source patch was mistaken for surface separation");
        const StudioMaterialContact joint{"fitting", "case", {.09, 0, 0}, {.011, .101, .101}};
        const auto joined = auditStudioFixedMaterial({fitting, crossedCase}, {joint});
        recordMaterial("authored-local-union", joined, GeometryStatus::Pass);
        require(joined.pairs > 0 && joined.triangleTests > 0, "union control skipped material path");
        auto narrow = joint;
        narrow.half.y = .025;
        const auto remote = auditStudioFixedMaterial({fitting, crossedCase}, {narrow});
        recordMaterial("intrusion-outside-local-union", remote, GeometryStatus::Fail);
        require(remote.pairs > 0 && remote.triangleTests > 0, "contact region exempted the whole pair");
        auto detached = joint;
        detached.center = {3, 3, 3};
        const auto invalid = auditStudioFixedMaterial({fitting, crossedCase}, {detached});
        recordMaterial("detached-contact-region", invalid, GeometryStatus::Fail);
        require(invalid.detail == "authored contact detached from named material", "invalid region was silently trusted");
        recordMaterial("fixed-separated", auditStudioFixedMaterial({fitting, materialBox("case", {.3, 0, 0}, {.10, .10, .10}, false)}, {}), GeometryStatus::Pass);
        auto openMaterial = fitting;
        openMaterial.triangles.pop_back();
        recordMaterial("open-fixed-material", auditStudioFixedMaterial({openMaterial, crossedCase}, {}), GeometryStatus::Unknown);
        const auto recordInventory = [&](const char* name, const StudioMaterialInventory& r) {
            output(root / (std::string("failure/") + name + ".json")) << studioMaterialInventoryJson(r);
        };
        // Two copies of a single planar face have edge count two but are not
        // a closed solid. Vertex order and signed zero must not hide duplicates.
        for (bool reversed : {false, true}) {
            const std::array<Vec, 3> planar{{{0, 0, 0}, {0, .1, 0}, {0, 0, .1}}};
            auto duplicate = planar;
            std::rotate(duplicate.begin(), duplicate.begin() + 1, duplicate.end());
            if (reversed)
                std::swap(duplicate[0], duplicate[1]);
            duplicate[0].x = -0.;
            const StudioMaterialSolid sheet{"duplicate-sheet", {planar, duplicate}, true};
            const auto audit = auditStudioFixedMaterial({sheet, crossedCase}, {});
            recordMaterial(reversed ? "duplicate-opposite-winding" : "duplicate-same-winding", audit, GeometryStatus::Fail);
            const auto inventory = collectStudioFixedMaterial({sheet, crossedCase}, {});
            recordInventory(reversed ? "duplicate-opposite-inventory" : "duplicate-same-inventory", inventory);
            require(audit.status == GeometryStatus::Fail && audit.detail == "duplicate material face" &&
                        audit.pairs == 0 && !inventory.topologyValid && !inventory.preflightValid &&
                        inventory.audit.status == GeometryStatus::Fail,
                    "duplicate planar faces reached topologyValid or material pairs");
            const auto serialized = studioMaterialInventoryJson(inventory);
            require(serialized.find("\"firstWitness\":null") == std::string::npos &&
                        serialized.find("\"secondWitness\":null") == std::string::npos,
                    "duplicate face coordinates were lost from inventory JSON");
            for (int k = 0; k < 3; ++k) {
                const auto first = inventory.audit.firstWitness[k], second = inventory.audit.secondWitness[k];
                require(first.x == planar[k].x && first.y == planar[k].y && first.z == planar[k].z &&
                            second.x == duplicate[k].x && second.y == duplicate[k].y && second.z == duplicate[k].z,
                        "duplicate face witness does not match the input triangle");
            }
        }
        const Vec tetraPoints[]{{0, 0, 0}, {.1, 0, 0}, {0, .1, 0}, {0, 0, .1}};
        const StudioMaterialSolid singleTetra{"single-tetra", {{tetraPoints[0], tetraPoints[2], tetraPoints[1]}, {tetraPoints[0], tetraPoints[1], tetraPoints[3]}, {tetraPoints[1], tetraPoints[2], tetraPoints[3]}, {tetraPoints[2], tetraPoints[0], tetraPoints[3]}}};
        const auto separatedMaterial = materialBox("far-control", {3, 3, 3}, {.1, .1, .1});
        recordMaterial("single-tetra-separated", auditStudioFixedMaterial({singleTetra, separatedMaterial}, {}), GeometryStatus::Pass);
        auto pinched = singleTetra;
        pinched.part = "pinched-vertex";
        for (auto triangle : singleTetra.triangles) {
            for (auto& vertex : triangle)
                vertex = vertex * -1.;
            std::swap(triangle[0], triangle[1]);
            pinched.triangles.push_back(triangle);
        }
        const auto pinchedAudit = auditStudioFixedMaterial({pinched, separatedMaterial}, {});
        recordMaterial("pinched-vertex", pinchedAudit, GeometryStatus::Fail);
        const auto pinchedInventory = collectStudioFixedMaterial({pinched, separatedMaterial}, {});
        recordInventory("pinched-vertex-inventory", pinchedInventory);
        require(pinchedAudit.detail == "material vertex link is not a single closed cycle" &&
                    pinchedAudit.pairs == 0 && !pinchedInventory.topologyValid && !pinchedInventory.preflightValid &&
                    pinchedInventory.visitedPairs == 0 && pinchedInventory.audit.status == GeometryStatus::Fail,
                "disconnected cycles at a shared vertex reached material pair certification");
        for (double scale : {1., 1e-100}) {
            const auto tinyBox = [&](const std::string& name, Vec center, Vec half) {
                return materialBox(name, center * scale, half * scale);
            };
            const auto small = tinyBox("scaled-source", {}, {.1, .1, .1});
            const auto crossing = auditStudioFixedMaterial({small, tinyBox("scaled-target", {.18, 0, 0}, {.1, .1, .1})}, {});
            recordMaterial(scale == 1. ? "unit-scale-crossing" : "underflow-scale-crossing", crossing, GeometryStatus::Fail);
            require(crossing.status == GeometryStatus::Fail && crossing.triangleTests > 0 &&
                        crossing.detail == "unapproved fixed material boundary intersection",
                    "nonzero scaled triangles disappeared before intersection");
            for (bool reverse : {false, true}) {
                const auto inner = tinyBox("scaled-inner", {}, {.01, .01, .01});
                const auto inside = auditStudioFixedMaterial(reverse ? std::vector<StudioMaterialSolid>{small, inner}
                                                                     : std::vector<StudioMaterialSolid>{inner, small},
                                                             {});
                recordMaterial(scale == 1. ? (reverse ? "unit-scale-contained-reverse" : "unit-scale-contained")
                                           : (reverse ? "underflow-scale-contained-reverse" : "underflow-scale-contained"),
                               inside, GeometryStatus::Fail);
                require(inside.status == GeometryStatus::Fail && inside.containmentTests > 0 &&
                            inside.detail == "source patch inside target material" && inside.direction == int(reverse),
                        "nonzero scaled containment disappeared or lost its reverse direction");
            }
            recordMaterial(scale == 1. ? "unit-scale-separated" : "underflow-scale-separated",
                           auditStudioFixedMaterial({small, tinyBox("scaled-target", {.3, 0, 0}, {.1, .1, .1})}, {}),
                           GeometryStatus::Pass);
        }
        // This valid contact's unchanged guard has low.x exactly zero.
        // Negative-x fragments remain outside permission even at tiny scale.
        const StudioMaterialContact tinyContact{"tiny-source", "tiny-target", {1e-12, 0, 0}, {2e-12, 1e-6, 1e-6}};
        const auto tinyClipped = auditStudioFixedMaterial(
            {materialBox("tiny-source", {}, {1e-100, 1e-100, 1e-100}),
             materialBox("tiny-target", {0, 1.8e-100, 0}, {1e-100, 1e-100, 1e-100})},
            {tinyContact});
        recordMaterial("underflow-clipped-crossing", tinyClipped, GeometryStatus::Fail);
        require(tinyClipped.status == GeometryStatus::Fail && tinyClipped.detail == "unapproved fixed material boundary intersection",
                "exact nonzero clipped fragments disappeared");
        auto uncertainSource = materialBox("uncertain-source", {.05, 0, 0}, {.05, .1, .1});
        for (auto& triangle : uncertainSource.triangles)
            for (auto& point : triangle)
                if (point.x == 0)
                    point.x = -1e-100;
        const std::vector<StudioMaterialSolid> uncertainSolids{
            uncertainSource, materialBox("uncertain-target", {.05, 0, 0}, {.1, .1, .1})};
        const StudioMaterialContact uncertainContact{"uncertain-source", "uncertain-target", {1e-12, 0, 0}, {2e-12, .2, .2}};
        const auto uncertain = collectStudioFixedMaterial(uncertainSolids, {uncertainContact});
        recordInventory("rounded-clipping-unknown", uncertain);
        require(uncertain.preflightValid && uncertain.audit.status == GeometryStatus::Unknown &&
                    uncertain.audit.detail == "fixed material clipping numerically uncertain" &&
                    uncertain.audit.unresolvedPairs == 1 && !uncertain.coverageComplete,
                "rounded interior clipping became success or silently removed material");
        // Given two spatially independent collisions, When collecting, Then
        // primitive-pair witnesses survive instead of repeating the first pair.
        auto a = fitting, b = crossedFitting;
        a.id = 11;
        b.id = 12;
        auto c = materialBox("remote-a", {3, 0, 0}, {.1, .1, .1});
        auto d = materialBox("remote-b", {3.18, 0, 0}, {.1, .1, .1});
        c.id = 21;
        d.id = 22;
        const std::vector<StudioMaterialSolid> twoCollisions{a, b, c, d};
        const auto first = auditStudioFixedMaterial(twoCollisions, {});
        recordMaterial("two-collisions-default", first, GeometryStatus::Fail);
        require(first.pairs == 1 && first.firstSolid == 11 && first.secondSolid == 12, "default no longer fails at the first primitive pair");
        const auto both = collectStudioFixedMaterial(twoCollisions, {});
        recordInventory("two-collisions-collected", both);
        require(both.preflightValid && both.complete && both.coverageComplete && both.records.size() == 2 && both.visitedPairs == 6 && both.audit.status == GeometryStatus::Fail,
                "collector lost an independent collision or reported failure as success");
        const auto pairIds = [](const StudioMaterialInventory& r) {
            std::set<std::pair<std::size_t, std::size_t>> ids;
            for (const auto& p : r.records)
                ids.emplace(std::min(p.firstSolid, p.secondSolid), std::max(p.firstSolid, p.secondSolid));
            return ids;
        };
        const std::set<std::pair<std::size_t, std::size_t>> expectedPairs{{11, 12}, {21, 22}};
        require(pairIds(both) == expectedPairs, "collector grouped by role or part instead of primitive pair");
        auto reversed = twoCollisions;
        std::reverse(reversed.begin(), reversed.end());
        const auto reverseInventory = collectStudioFixedMaterial(reversed, {});
        recordInventory("two-collisions-reversed", reverseInventory);
        require(reverseInventory.complete && pairIds(reverseInventory) == expectedPairs, "input order changed failing primitive identity");
        StudioMaterialCollectionLimits sharedModes;
        auto modeZero = collectStudioFixedMaterial({a, b}, {}, sharedModes);
        auto modeOne = collectStudioFixedMaterial({c, d}, {}, sharedModes);
        modeZero.mode = 0;
        modeOne.mode = 1;
        StudioMaterialPhase twoFailingModes;
        require(twoFailingModes.append(modeZero) && twoFailingModes.append(modeOne), "complete independent material FAIL incorrectly stopped later modes");
        require(!twoFailingModes.passed && twoFailingModes.modes.size() == 2 && twoFailingModes.modes[0].audit.status == GeometryStatus::Fail && twoFailingModes.modes[1].audit.status == GeometryStatus::Fail,
                "two independently valid failing modes were not both retained");
        recordInventory("independent-failing-mode-0", twoFailingModes.modes[0]);
        recordInventory("independent-failing-mode-1", twoFailingModes.modes[1]);
        auto outer = materialBox("outer", {}, {.1, .1, .1});
        auto inner = materialBox("inner", {}, {.01, .01, .01});
        outer.id = 31;
        inner.id = 32;
        const auto reverseContainment = collectStudioFixedMaterial({outer, inner}, {});
        recordInventory("reverse-containment-attribution", reverseContainment);
        require(reverseContainment.records.size() == 1 && reverseContainment.records[0].direction == 1 && reverseContainment.audit.status == GeometryStatus::Fail,
                "reverse containment was not exercised");
        const auto& witness = reverseContainment.records[0];
        require(witness.firstSolid == 31 && witness.secondSolid == 32 && !witness.targetTrianglePresent && witness.containmentTests > 0,
                "reverse containment identity is incorrect");
        for (int k = 0; k < 3; ++k)
            require(norm(witness.secondWitness[k] - inner.triangles[witness.sourceTriangle][k]) == 0 &&
                        norm(witness.originalSourceWitness[k] - inner.triangles[witness.sourceTriangle][k]) == 0,
                    "reverse witness was assigned to the outer primitive");
        const auto forwardContainment = collectStudioFixedMaterial({inner, outer}, {});
        recordInventory("forward-containment-attribution", forwardContainment);
        require(forwardContainment.records.size() == 1 && forwardContainment.records[0].direction == 0 &&
                    pairIds(forwardContainment) == std::set<std::pair<std::size_t, std::size_t>>{{31, 32}},
                "containment input reversal changed pair identity");
        const auto collectedRemote = collectStudioFixedMaterial({fitting, crossedCase}, {narrow});
        recordInventory("collected-remote-contact-intrusion", collectedRemote);
        require(collectedRemote.preflightValid && collectedRemote.complete && collectedRemote.audit.status == GeometryStatus::Fail && collectedRemote.records.size() == 1,
                "collector converted a finite contact to a whole-pair exemption");
        const auto collectedUnion = collectStudioFixedMaterial({fitting, crossedCase}, {joint});
        recordInventory("collected-local-union", collectedUnion);
        require(collectedUnion.preflightValid && collectedUnion.complete && collectedUnion.audit.status == GeometryStatus::Pass && collectedUnion.records.empty(), "collector changed valid local-union outcome");
        const auto invalidContact = collectStudioFixedMaterial({fitting, crossedCase}, {detached});
        recordInventory("collected-invalid-contact", invalidContact);
        require(!invalidContact.preflightValid && !invalidContact.complete && invalidContact.visitedPairs == 0 && invalidContact.audit.status == GeometryStatus::Fail,
                "invalid contact produced nominal pair certification");
        // Given four independent invalid declarations, When diagnostic preflight
        // runs once, Then every declaration is retained and no pair is certified.
        std::vector<StudioMaterialContact> fourInvalid;
        for (int i = 0; i < 4; ++i) {
            auto contact = detached;
            contact.center.x += i * .1;
            fourInvalid.push_back(contact);
        }
        const auto defaultInvalid = auditStudioFixedMaterial({fitting, crossedCase}, fourInvalid);
        recordMaterial("contact-default-first-invalid", defaultInvalid, GeometryStatus::Fail);
        require(defaultInvalid.contactsChecked == 1, "production no longer fails at the first invalid contact");
        const auto allInvalid = collectStudioFixedMaterial({fitting, crossedCase}, fourInvalid);
        recordInventory("contact-four-invalid-collected", allInvalid);
        require(allInvalid.topologyValid && allInvalid.constructionValid && allInvalid.contactEnumerationComplete && !allInvalid.preflightValid &&
                    allInvalid.contactProblems.size() == 4 && allInvalid.contactsChecked == 4 && allInvalid.unvisitedContacts == 0 && allInvalid.visitedPairs == 0 && allInvalid.audit.status == GeometryStatus::Fail,
                "invalid contact aggregation lost declarations or certified pairs");
        for (std::size_t i = 0; i < allInvalid.contactProblems.size(); ++i) {
            const auto& p = allInvalid.contactProblems[i];
            require(p.contactId == i && p.reachEvaluated && !p.firstReaches && !p.secondReaches && p.firstSolids.size() == 1 && p.secondSolids.size() == 1,
                    "invalid contact attribution or per-side reach is missing");
        }
        auto zeroRegion = joint, missingPart = joint, nanRegion = joint;
        zeroRegion.half.x = 0;
        missingPart.secondPart = "absent-material-part";
        nanRegion.center.x = std::numeric_limits<double>::quiet_NaN();
        const auto malformedContacts = collectStudioFixedMaterial({fitting, crossedCase}, {zeroRegion, missingPart, nanRegion});
        recordInventory("contact-malformed-and-missing-material", malformedContacts);
        require(malformedContacts.contactEnumerationComplete && malformedContacts.contactProblems.size() == 3 && malformedContacts.audit.status == GeometryStatus::Fail && malformedContacts.visitedPairs == 0,
                "malformed contact or missing material was silently accepted");
        require(!malformedContacts.contactProblems[0].reachEvaluated && malformedContacts.contactProblems[1].secondSolids.empty() && !malformedContacts.contactProblems[2].reachEvaluated,
                "invalid region geometry was evaluated or missing part identity invented");
        require(studioMaterialInventoryJson(malformedContacts).find("\"center\":[null,") != std::string::npos,
                "nonfinite contact input did not retain explicit absent numeric evidence");
        StudioMaterialCollectionLimits contactCap;
        contactCap.records = 2;
        const auto cappedContacts = collectStudioFixedMaterial({fitting, crossedCase}, fourInvalid, contactCap);
        recordInventory("contact-shared-problem-cap", cappedContacts);
        require(!cappedContacts.contactEnumerationComplete && cappedContacts.contactProblems.size() == 2 && cappedContacts.unvisitedContacts == 2 &&
                    cappedContacts.contactProblems.size() + cappedContacts.records.size() <= contactCap.records && cappedContacts.audit.status == GeometryStatus::Fail && cappedContacts.visitedPairs == 0,
                "contact cap expanded the combined allowance or erased failure");
        const auto invalidBoundary = collectStudioFixedMaterial({openMaterial, crossedCase}, {});
        recordInventory("collected-invalid-boundary", invalidBoundary);
        require(!invalidBoundary.preflightValid && !invalidBoundary.complete && invalidBoundary.visitedPairs == 0 && invalidBoundary.audit.status == GeometryStatus::Unknown,
                "invalid topology was certified");
        const auto blockedContacts = collectStudioFixedMaterial({openMaterial, crossedCase}, fourInvalid);
        recordInventory("contact-topology-blocked", blockedContacts);
        require(blockedContacts.contactChecksBlocked && !blockedContacts.contactEnumerationComplete && blockedContacts.contactsChecked == 0 && blockedContacts.contactProblems.empty(),
                "invalid topology was used to certify contact geometry");
        StudioMaterialCollectionLimits capped;
        capped.records = 1;
        const auto cap = collectStudioFixedMaterial(twoCollisions, {}, capped);
        recordInventory("collected-record-cap", cap);
        require(!cap.complete && cap.audit.status == GeometryStatus::Fail && cap.records.size() == 1 && cap.unvisitedPairs == 5, "record cap erased failure or claimed completeness");
        StudioMaterialCollectionLimits workCap;
        workCap.triangleTests = cap.audit.triangleTests;
        const auto exhausted = collectStudioFixedMaterial(twoCollisions, {}, workCap);
        recordInventory("collected-counter-cap-sticky-failure", exhausted);
        require(!exhausted.complete && exhausted.audit.status == GeometryStatus::Fail && exhausted.records.size() == 2 && exhausted.records.back().status == GeometryStatus::Unknown,
                "later budget exhaustion erased the earlier failure");
        // Given nonzero source and target indices from the first collision,
        // When the next independent pair exhausts before selecting a triangle,
        // Then neither its state nor serialized evidence inherits those indices.
        auto provenanceCollisions = twoCollisions;
        auto& sourceFaces = provenanceCollisions[0].triangles;
        auto& targetFaces = provenanceCollisions[1].triangles;
        std::rotate(sourceFaces.begin(), sourceFaces.end() - 2, sourceFaces.end());
        std::rotate(targetFaces.begin(), targetFaces.begin() + 6, targetFaces.end());
        const auto priorWitness = collectStudioFixedMaterial(provenanceCollisions, {}, capped);
        recordInventory("provenance-prior-nonzero-witness", priorWitness);
        require(priorWitness.records.size() == 1 && priorWitness.records[0].sourceTriangle > 0 && priorWitness.records[0].targetTrianglePresent && priorWitness.records[0].targetTriangle > 0,
                "provenance fixture did not select nonzero source and target triangles");
        auto provenanceCap = workCap;
        provenanceCap.triangleTests = priorWitness.audit.triangleTests;
        const auto provenanceExhausted = collectStudioFixedMaterial(provenanceCollisions, {}, provenanceCap);
        recordInventory("provenance-exhaustion-after-witness", provenanceExhausted);
        require(!provenanceExhausted.complete && provenanceExhausted.records.size() == 2 && provenanceExhausted.records.back().status == GeometryStatus::Unknown,
                "provenance fixture did not exhaust at the second collision");
        const auto& absent = provenanceExhausted.records.back();
        require(absent.direction == -1 && absent.sourceTriangle == 0 && absent.targetTriangle == 0 && !absent.targetTrianglePresent,
                "exhaustion inherited a prior pair's triangle indices");
        const auto exhaustedJson = studioMaterialInventoryJson(provenanceExhausted);
        require(exhaustedJson.find("\"sourceTriangle\":null,\"targetTriangle\":null") != std::string::npos,
                "exhaustion invented a source or target triangle identity");
        // Given disjoint tetrahedra with overlapping AABBs, When both complete
        // containment directions clear, Then the final PASS has no triangle ID.
        const Vec clearPoints[]{{0, 0, 0}, {.1, 0, 0}, {0, .1, 0}, {0, 0, .1}};
        StudioMaterialSolid clearNear{"clear-near", {{clearPoints[0], clearPoints[2], clearPoints[1]}, {clearPoints[0], clearPoints[1], clearPoints[3]}, {clearPoints[1], clearPoints[2], clearPoints[3]}, {clearPoints[2], clearPoints[0], clearPoints[3]}}};
        auto clearFar = clearNear;
        clearFar.part = "clear-far";
        for (auto& t : clearFar.triangles) {
            for (auto& p : t)
                p = Vec{.1, .1, .1} - p;
            std::swap(t[1], t[2]);
        }
        const auto cleared = collectStudioFixedMaterial({clearNear, clearFar}, {});
        recordInventory("provenance-clear-after-triangle-traversal", cleared);
        require(cleared.complete && cleared.audit.status == GeometryStatus::Pass && cleared.audit.containmentTests > 0 && cleared.records.empty(),
                "clear provenance fixture did not traverse real material containment");
        require(cleared.audit.direction == -1 && cleared.audit.sourceTriangle == 0 && cleared.audit.targetTriangle == 0 && !cleared.audit.targetTrianglePresent,
                "clear result retained a previously visited triangle identity");
        const auto clearJson = studioMaterialInventoryJson(cleared);
        require(clearJson.find("\"sourceTriangle\":null,\"targetTriangle\":null") != std::string::npos,
                "clear result invented a source or target triangle identity");
        StudioMaterialCollectionLimits expired;
        expired.deadline = std::chrono::steady_clock::now();
        const auto timedOut = collectStudioFixedMaterial(twoCollisions, {}, expired);
        recordInventory("collected-expired-deadline", timedOut);
        require(!timedOut.complete && !timedOut.preflightValid && timedOut.audit.status == GeometryStatus::Unknown, "expired diagnostic deadline passed");
        const auto ambiguousBoundary = collectStudioFixedMaterial({fitting, materialBox("touching", {.2, 0, 0}, {.1, .1, .1})}, {});
        recordInventory("collected-boundary-contact-failclosed", ambiguousBoundary);
        require(ambiguousBoundary.audit.status != GeometryStatus::Pass, "unapproved boundary contact passed");
        // Given a closed target whose seven classifier rays hit authored mesh
        // vertices, When testing a contained face centred at the origin, Then
        // ambiguous parity remains UNKNOWN rather than a separation certificate.
        auto rayTarget = materialBox("ambiguous-ray-target", {}, {.1, .1, .1}, false);
        const auto cube = rayTarget.triangles;
        rayTarget.triangles.clear();
        const double far = .1 + 1;
        for (int face = 0; face < 6; ++face) {
            if (face != 1 && face != 3 && face != 4) {
                rayTarget.triangles.push_back(cube[2 * face]);
                rayTarget.triangles.push_back(cube[2 * face + 1]);
                continue;
            }
            const Vec center = face == 1 ? Vec{0, 0, .1} : face == 3 ? Vec{.1, 0, 0}
                                                                     : Vec{0, .1, 0};
            const Vec dent = face == 1 ? Vec{-.1 * .0625, 0, far * .0625} : face == 3 ? Vec{far * .0625, -.1 * .0625, 0}
                                                                                      : Vec{0, far * .0625, -.1 * .0625};
            const auto& t = cube[2 * face];
            const std::array<Vec, 4> quad{t[0], t[1], t[2], cube[2 * face + 1][2]};
            const int splitEdge = face == 1 ? 3 : face == 3 ? 3
                                                            : 0;
            for (int edge = 0; edge < 4; ++edge) {
                const Vec p = quad[edge], q = quad[(edge + 1) % 4];
                if (edge == splitEdge) {
                    rayTarget.triangles.push_back({center, p, dent});
                    rayTarget.triangles.push_back({p, q, dent});
                    rayTarget.triangles.push_back({q, center, dent});
                } else {
                    rayTarget.triangles.push_back({center, p, q});
                }
            }
        }
        const Vec tetra[]{{-.015625, -.015625, 0}, {.015625, -.015625, 0}, {0, .03125, 0}, {0, 0, .015625}};
        StudioMaterialSolid raySource{"ambiguous-ray-source", {{tetra[0], tetra[2], tetra[1]}, {tetra[0], tetra[1], tetra[3]}, {tetra[1], tetra[2], tetra[3]}, {tetra[2], tetra[0], tetra[3]}}};
        const auto ambiguousRays = collectStudioFixedMaterial({raySource, rayTarget}, {});
        recordInventory("collected-ambiguous-parity", ambiguousRays);
        require(ambiguousRays.preflightValid && ambiguousRays.complete && ambiguousRays.audit.status == GeometryStatus::Unknown &&
                    ambiguousRays.audit.detail == "fixed material containment ambiguous" && ambiguousRays.records.size() == 1,
                "ambiguous containment rays were certified or did not reach the parity predicate");
        recordMaterial("ambiguous-parity-default", auditStudioFixedMaterial({raySource, rayTarget}, {}), GeometryStatus::Unknown);
        const auto unknownThenFailure = collectStudioFixedMaterial({raySource, rayTarget, c, d}, {});
        recordInventory("collected-unknown-then-failure", unknownThenFailure);
        require(unknownThenFailure.complete && unknownThenFailure.records.size() == 2 && unknownThenFailure.records[0].status == GeometryStatus::Unknown &&
                    unknownThenFailure.records[1].status == GeometryStatus::Fail && unknownThenFailure.audit.status == GeometryStatus::Fail,
                "collection lost an unresolved pair when a later pair failed");
        auto nonfittingA = a, nonfittingB = b;
        nonfittingA.fitting = nonfittingB.fitting = false;
        const auto gap = collectStudioFixedMaterial({nonfittingA, nonfittingB, c}, {});
        recordInventory("collected-nonfitting-crossing-required", gap);
        require(gap.complete && gap.coverageComplete && gap.omittedPairs == 0 && gap.audit.status == GeometryStatus::Fail && gap.audit.pairs > 0,
                "formerly omitted nonfitting crossing did not reach its ordinary owner");
        auto separatedNonfitting = c;
        separatedNonfitting.fitting = false;
        const auto nonfittingSeparated = collectStudioFixedMaterial({nonfittingA, separatedNonfitting}, {});
        recordInventory("nonfitting-only-separated", nonfittingSeparated);
        require(nonfittingSeparated.complete && nonfittingSeparated.coverageComplete && nonfittingSeparated.audit.status == GeometryStatus::Pass && nonfittingSeparated.audit.pairs == 1,
                "all-nonfitting inventory still requires a fitting");
        auto innerNonfitting = inner, outerNonfitting = outer;
        innerNonfitting.fitting = outerNonfitting.fitting = false;
        const auto nonfittingContained = collectStudioFixedMaterial({innerNonfitting, outerNonfitting}, {});
        recordInventory("nonfitting-only-contained", nonfittingContained);
        require(nonfittingContained.audit.status == GeometryStatus::Fail && nonfittingContained.audit.containmentTests > 0,
                "nonfitting whole containment escaped the shared classifier");
        const auto unregisteredBellTouch = auditStudioFixedMaterial({materialBox("case/sump-flange", {}, {.1, .1, .1}, false), materialBox("bell", {.2, 0, 0}, {.1, .1, .1}, false)}, {});
        recordMaterial("unregistered-bell-flange-face-touch", unregisteredBellTouch, GeometryStatus::Fail);
        require(unregisteredBellTouch.pairs == 1 && unregisteredBellTouch.triangleTests > 0, "bell/flange role names bypassed the material predicate");
        // Given exact source-authored closed cells, When sharing their finite
        // face, Then the constructive owner certifies only that cell pair.
        AssemblyCaseConstruction cellRecipe;
        cellRecipe.cells = {{"fixture", {}, {.1, .1, .1}, "fixture-v1", "left"}, {"fixture", {.2, 0, 0}, {.1, .1, .1}, "fixture-v1", "right"}};
        cellRecipe.joins = {{"fixture-v1", "left", "fixture-v1", "right", {.1, -.1, -.1}, {.1, .1, .1}}};
        const auto cellSolid = [&](const AssemblyWall& cell, std::size_t id) {
            auto s = materialBox(std::string("case/") + cell.component, cell.center, cell.half, false);
            s.id = id;
            s.constructionInstance = cell.instance;
            s.constructionCell = cell.cell;
            return s;
        };
        const auto leftCell = cellSolid(cellRecipe.cells[0], 51), rightCell = cellSolid(cellRecipe.cells[1], 52);
        const auto cellSeam = collectStudioFixedMaterial({leftCell, rightCell}, {}, {}, cellRecipe);
        recordInventory("construction-exact-finite-seam", cellSeam);
        require(cellSeam.audit.status == GeometryStatus::Pass && cellSeam.coverageComplete && cellSeam.audit.certifiedPairs == 1 && cellSeam.audit.pairs == 0,
                "exact cell seam did not reach the validated construction owner");
        const auto reversedCells = collectStudioFixedMaterial({rightCell, leftCell}, {}, {}, cellRecipe);
        recordInventory("construction-reversed-seam", reversedCells);
        require(reversedCells.audit.status == GeometryStatus::Pass && reversedCells.audit.certifiedPairs == 1, "cell input reversal changed construction ownership");
        auto movedCell = rightCell;
        for (auto& t : movedCell.triangles)
            for (auto& p : t)
                p.x += .01;
        const auto movedCertificate = collectStudioFixedMaterial({leftCell, movedCell}, {}, {}, cellRecipe);
        recordInventory("construction-moved-cell-rejected", movedCertificate);
        require(movedCertificate.audit.status == GeometryStatus::Fail && !movedCertificate.constructionValid && movedCertificate.visitedPairs == 0,
                "moved source cell inherited a stale certificate");
        const auto productionMoved = auditStudioFixedMaterial({leftCell, movedCell}, {}, cellRecipe);
        recordMaterial("construction-production-moved-rejected", productionMoved, GeometryStatus::Fail);
        const auto missingCell = collectStudioFixedMaterial({leftCell, c}, {}, {}, cellRecipe);
        recordInventory("construction-missing-cell-rejected", missingCell);
        require(missingCell.audit.status == GeometryStatus::Fail && !missingCell.constructionValid, "missing source cell retained coverage");
        auto duplicateCell = rightCell;
        duplicateCell.constructionCell = leftCell.constructionCell;
        const auto duplicateCertificate = collectStudioFixedMaterial({leftCell, duplicateCell}, {}, {}, cellRecipe);
        recordInventory("construction-duplicate-cell-rejected", duplicateCertificate);
        require(duplicateCertificate.audit.status == GeometryStatus::Fail && !duplicateCertificate.constructionValid, "duplicate cell membership was certified");
        auto staleJoin = cellRecipe;
        staleJoin.joins[0].low.x -= .01;
        const auto inflatedSeam = collectStudioFixedMaterial({leftCell, rightCell}, {}, {}, staleJoin);
        recordInventory("construction-inflated-region-rejected", inflatedSeam);
        require(inflatedSeam.audit.status == GeometryStatus::Fail && !inflatedSeam.constructionValid, "a region larger than the exact cell intersection was accepted");
        auto rogue = materialBox("case/fixture", {.05, 0, 0}, {.01, .01, .01}, false);
        rogue.id = 53;
        const auto sameNameIntrusion = collectStudioFixedMaterial({leftCell, rightCell, rogue}, {}, {}, cellRecipe);
        recordInventory("construction-same-name-remote-intrusion", sameNameIntrusion);
        require(sameNameIntrusion.audit.status == GeometryStatus::Fail && sameNameIntrusion.audit.containmentTests > 0, "same component name exempted an unauthored primitive");
        auto disconnectedRecipe = cellRecipe;
        disconnectedRecipe.cells[1].center.x += .01;
        disconnectedRecipe.joins.clear();
        const auto disconnectedCells = collectStudioFixedMaterial({leftCell, cellSolid(disconnectedRecipe.cells[1], 52)}, {}, {}, disconnectedRecipe);
        recordInventory("construction-disconnected-cells-ordinary", disconnectedCells);
        require(disconnectedCells.audit.status == GeometryStatus::Pass && disconnectedCells.audit.certifiedPairs == 0 && disconnectedCells.audit.pairs == 1,
                "disconnected same-instance cells inherited a construction waiver");
        for (const auto& [name, partition] : cellSeam.pairClasses)
            require(partition.total == partition.checked + partition.certified + partition.unresolved + (partition.total - partition.visited), "cell coverage partition omitted required pairs");
        for (int mode = 0; mode < 4; ++mode) {
            const auto& recipe = assemblyCaseConstruction(static_cast<EngineMode>(mode));
            std::vector<StudioMaterialSolid> cells;
            for (std::size_t i = 0; i < recipe.cells.size(); ++i)
                cells.push_back(cellSolid(recipe.cells[i], i + 1));
            const auto proof = collectStudioFixedMaterial(cells, {}, {}, recipe);
            output(root / ("failure/source-case-construction-mode-" + std::to_string(mode) + ".json")) << studioMaterialInventoryJson(proof);
            require(proof.audit.status == GeometryStatus::Pass && proof.complete && proof.coverageComplete && proof.omittedPairs == 0,
                    "authored casing cells do not form a completely owned construction fixture");
            require(proof.totalPairs == proof.audit.pairs + proof.audit.certifiedPairs, "source construction omitted an unordered cell pair");
            if (mode == 0) {
                std::set<std::pair<std::string, std::string>> engaged;
                for (const auto& join : recipe.joins) {
                    if (join.high.x <= join.low.x || join.high.y <= join.low.y || join.high.z <= join.low.z)
                        continue;
                    const auto component = [&](const std::string& instance, const std::string& cell) {
                        const auto entry = std::find_if(recipe.cells.begin(), recipe.cells.end(), [&](const auto& c) { return c.instance == instance && c.cell == cell; });
                        require(entry != recipe.cells.end(), "join references an absent source cell");
                        return std::string(entry->component);
                    };
                    auto first = component(join.firstInstance, join.firstCell), second = component(join.secondInstance, join.secondCell);
                    if (second < first)
                        std::swap(first, second);
                    engaged.emplace(first, second);
                }
                require(engaged.contains({"block", "sump-flange"}) && engaged.contains({"sump", "sump-flange"}) && engaged.contains({"bell-mount", "sump-flange"}),
                        "flange or bell mounting lands have no positive-volume casing engagement");
            }
        }
        auto samePartA = a, samePartB = b;
        samePartA.part = samePartB.part = "same-authored-part";
        const auto samePart = collectStudioFixedMaterial({samePartA, samePartB}, {});
        recordInventory("collected-distinct-solids-same-part", samePart);
        require(samePart.records.size() == 1 && samePart.audit.status == GeometryStatus::Fail, "same-name primitives were silently merged");
        StudioDisplayRequest canonicalRequest;
        canonicalRequest.surface = DisplaySurface::ModelStudio;
        canonicalRequest.effects = false;
        auto incompletePacket = makeStudioDisplayComponent(DisplayComponent::EngineBay, canonicalRequest);
        incompletePacket.pop_back();
        const auto incomplete = collectStudioEngineFixedMaterial(EngineMode::Assembled, incompletePacket);
        recordInventory("collected-incomplete-canonical-packet", incomplete);
        require(!incomplete.canonicalInventory && !incomplete.preflightValid && incomplete.audit.status == GeometryStatus::Fail,
                "partial canonical primitive inventory was certified");
        auto invalidPacket = makeStudioDisplayComponent(DisplayComponent::EngineBay, canonicalRequest);
        invalidPacket.front().vertices.front().position.x = std::numeric_limits<double>::quiet_NaN();
        const auto invalidCanonical = collectStudioEngineFixedMaterial(EngineMode::Assembled, invalidPacket);
        recordInventory("collected-invalid-canonical-coordinates", invalidCanonical);
        require(!invalidCanonical.canonicalInventory && !invalidCanonical.preflightValid && invalidCanonical.audit.status == GeometryStatus::Fail && !invalidCanonical.stopReason.empty(),
                "invalid canonical packet did not produce an explicit preflight diagnostic");
        auto alteredCellPacket = makeStudioDisplayComponent(DisplayComponent::EngineBay, canonicalRequest);
        alteredCellPacket.front().constructionCell = "unknown-source-cell";
        const auto invalidProductionCell = auditStudioEngineFixedMaterial(EngineMode::Assembled, alteredCellPacket);
        recordMaterial("construction-production-canonical-identity-rejected", invalidProductionCell, GeometryStatus::Fail);
        require(!invalidProductionCell.coverageComplete, "production packaging accepted an altered construction identity");
        auto alteredPortPacket = makeStudioDisplayComponent(DisplayComponent::EngineBay, canonicalRequest);
        const auto portCell = std::find_if(alteredPortPacket.begin(), alteredPortPacket.end(), [](const auto& batch) { return batch.constructionCell.starts_with("x-minus/"); });
        require(portCell != alteredPortPacket.end(), "crank-port source cells missing from canonical packet");
        portCell->vertices[0].position.y += .001;
        recordMaterial("construction-production-altered-port-rejected", auditStudioEngineFixedMaterial(EngineMode::Assembled, alteredPortPacket), GeometryStatus::Fail);
        const auto currentContacts = studioEngineContacts(EngineMode::Assembled);
        for (int mode = 0; mode < 4; ++mode) {
            StudioDisplayRequest sourceRequest;
            sourceRequest.surface = DisplaySurface::ModelStudio;
            sourceRequest.object = mode == 0 ? DisplayObject::Body : DisplayObject::Engine;
            sourceRequest.mode = static_cast<EngineMode>(mode);
            sourceRequest.effects = false;
            const auto sourcePacket = makeStudioDisplayComponent(mode == 0 ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, sourceRequest);
            std::set<std::string> members;
            for (const auto& batch : sourcePacket)
                if (!batch.materialPart.empty())
                    members.insert(batch.materialPart);
            const auto connections = studioEngineContacts(sourceRequest.mode);
            auto catalog = output(root / ("failure/connection-catalog-mode-" + std::to_string(mode) + ".json"));
            catalog << "{\"mode\":" << mode << ",\"sourceInputSha256\":" << std::quoted(studioDisplaySourceFingerprint()) << ",\"contacts\":[";
            for (std::size_t i = 0; i < connections.size(); ++i) {
                const auto& joint = connections[i];
                require(members.contains(joint.firstPart) && members.contains(joint.secondPart), "source connection references a missing mode-specific component");
                if (i)
                    catalog << ',';
                catalog << "{\"id\":" << i << ",\"first\":" << std::quoted(joint.firstPart) << ",\"second\":" << std::quoted(joint.secondPart)
                        << ",\"center\":[" << joint.center.x << ',' << joint.center.y << ',' << joint.center.z << "],\"half\":[" << joint.half.x << ',' << joint.half.y << ',' << joint.half.z << "]}";
            }
            catalog << "],\"sourceCellJoins\":" << assemblyCaseConstruction(sourceRequest.mode).joins.size() << ",\"nominalMaterialPass\":false}";
            catalog.flush();
            // Each new socket is tested as its actual emitted host/neck unit.
            // Casing-cell joins retain their exact recipe; no whole host role
            // or shared third component can authorize a route/route crossing.
            const auto source = engineBayConstruction(sourceRequest.mode);
            const auto directJoint = [&](const std::string& firstPart, const std::string& secondPart) {
                std::vector<StudioMaterialContact> direct;
                std::copy_if(connections.begin(), connections.end(), std::back_inserter(direct), [&](const auto& joint) {
                    return (joint.firstPart == firstPart && joint.secondPart == secondPart) || (joint.firstPart == secondPart && joint.secondPart == firstPart);
                });
                require(!direct.empty(), "constructed socket lost its direct joint");
                return direct;
            };
            std::map<std::string, std::set<std::string>> hostUnits;
            auto hostCatalog = output(root / ("host-control-catalog-mode-" + std::to_string(mode) + ".jsonl"));
            for (const auto& port : source.sockets)
                if ((!port.bayOnly || mode == 0) && port.attached) {
                    hostUnits[port.host].insert(port.host);
                    hostUnits[port.host].insert(port.id + "/neck");
                }
            int hostIndex = 0;
            for (const auto& [host, names] : hostUnits) {
                const auto solids = selectedSourceMaterials(sourcePacket, names, true);
                const auto recipe = selectedSourceConstruction(solids, sourceRequest.mode);
                std::vector<StudioMaterialContact> joints;
                std::copy_if(connections.begin(), connections.end(), std::back_inserter(joints), [&](const auto& joint) { return names.contains(joint.firstPart) && names.contains(joint.secondPart); });
                const std::string label = "source-mode-" + std::to_string(mode) + "-complete-host-" + std::to_string(hostIndex++);
                const auto result = auditStudioFixedMaterial(solids, joints, recipe);
                recordMaterial(label.c_str(), result, GeometryStatus::Pass);
                hostCatalog << "{\"kind\":\"complete-host\",\"host\":" << std::quoted(host) << ",\"scenario\":" << std::quoted(label)
                            << ",\"solids\":" << solids.size() << ",\"sourceCells\":" << recipe.cells.size() << ",\"directJoints\":" << joints.size()
                            << ",\"status\":" << std::quoted(geometryStatusName(result.status)) << "}\n";
            }
            const auto bounds = [](const StudioMaterialSolid& solid) {
                Vec low = solid.triangles.front().front(), high = low;
                for (const auto& triangle : solid.triangles)
                    for (auto p : triangle) {
                        low = {std::min(low.x, p.x), std::min(low.y, p.y), std::min(low.z, p.z)};
                        high = {std::max(high.x, p.x), std::max(high.y, p.y), std::max(high.z, p.z)};
                    }
                return std::pair{low, high};
            };
            for (const auto& port : source.sockets) {
                if ((port.bayOnly && mode != 0) || !port.attached)
                    continue;
                const auto solids = selectedSourceMaterials(sourcePacket, {port.id + "/neck", port.host});
                const auto direct = directJoint(port.id + "/neck", port.host);
                require(direct.size() == 1, "socket host engagement must have one direct finite joint");
                const std::string label = "source-mode-" + std::to_string(mode) + "-socket-" + std::to_string(&port - source.sockets.data());
                const auto neck = std::find_if(solids.begin(), solids.end(), [&](const auto& solid) { return solid.part == port.id + "/neck"; });
                require(neck != solids.end(), "actual socket neck is missing");
                const auto [low, high] = bounds(*neck);
                bool engaged = false;
                for (const auto& host : solids) {
                    if (host.part != port.host)
                        continue;
                    const auto [hostLow, hostHigh] = bounds(host);
                    if (high.x < hostLow.x || hostHigh.x < low.x || high.y < hostLow.y || hostHigh.y < low.y || high.z < hostLow.z || hostHigh.z < low.z)
                        continue;
                    const auto removed = auditStudioFixedMaterial({*neck, host}, {});
                    if (removed.status == GeometryStatus::Pass)
                        continue;
                    if (removed.status != GeometryStatus::Fail || (removed.detail != "unapproved fixed material boundary intersection" && removed.detail != "source patch inside target material")) {
                        materialControlFailures.push_back(label + ": unresolved actual engagement: " + removed.detail);
                        break;
                    }
                    recordMaterial((label + "-host-joint-removed").c_str(), removed, GeometryStatus::Fail);
                    const auto restored = auditStudioFixedMaterial({*neck, host}, direct);
                    recordMaterial((label + "-host-joint").c_str(), restored, GeometryStatus::Pass);
                    const auto batch = std::find_if(sourcePacket.begin(), sourcePacket.end(), [&](const auto& b) { return b.materialSolid == host.id; });
                    require(batch != sourcePacket.end(), "engagement member lost its emitted source identity");
                    hostCatalog << "{\"kind\":\"individual-engagement\",\"port\":" << std::quoted(port.id) << ",\"host\":" << std::quoted(port.host)
                                << ",\"neckSolid\":" << neck->id << ",\"hostSolid\":" << host.id << ",\"sourceInstance\":" << std::quoted(batch->constructionInstance)
                                << ",\"sourceCell\":" << std::quoted(batch->constructionCell) << ",\"removed\":" << std::quoted(geometryStatusName(removed.status))
                                << ",\"restored\":" << std::quoted(geometryStatusName(restored.status)) << "}\n";
                    engaged = true;
                    break;
                }
                if (!engaged)
                    materialControlFailures.push_back(label + ": no demonstrated host material engagement");
            }
            hostCatalog.flush();
            for (std::size_t routeIndex = 0; routeIndex < source.routes.size(); ++routeIndex) {
                const auto& route = source.routes[routeIndex];
                if (route.bayOnly && mode != 0)
                    continue;
                for (int end = 0; end < 2; ++end) {
                    const std::string& socket = end == 0 ? route.firstSocket : route.lastSocket;
                    if (socket.empty())
                        continue;
                    const int segment = end == 0 ? 0 : static_cast<int>(route.points.size()) - 2;
                    const std::string terminal = route.id + "/segment-" + std::to_string(segment), neck = socket + "/neck";
                    const auto solids = selectedSourceMaterials(sourcePacket, {terminal, neck});
                    require(solids.size() == 2, "route terminal or actual neck is absent");
                    const auto direct = directJoint(terminal, neck);
                    const std::string label = "source-mode-" + std::to_string(mode) + "-route-" + std::to_string(routeIndex) + "-end-" + std::to_string(end);
                    recordMaterial((label + "-joint").c_str(), auditStudioFixedMaterial(solids, direct), GeometryStatus::Pass);
                    recordMaterial((label + "-joint-removed").c_str(), auditStudioFixedMaterial(solids, {}), GeometryStatus::Fail);
                    if (end == 1) {
                        const std::string clamp = route.id + "/clamp-" + std::to_string(segment);
                        const auto clampSolids = selectedSourceMaterials(sourcePacket, {clamp, neck});
                        require(clampSolids.size() == 2, "terminal clamp is absent");
                        recordMaterial((label + "-clamp").c_str(), auditStudioFixedMaterial(clampSolids, directJoint(clamp, neck)), GeometryStatus::Pass);
                        recordMaterial((label + "-clamp-joint-removed").c_str(), auditStudioFixedMaterial(clampSolids, {}), GeometryStatus::Fail);
                    }
                }
            }
            for (std::size_t jointIndex = 0; jointIndex < connections.size(); ++jointIndex) {
                const auto& joint = connections[jointIndex];
                const bool changedSupport = joint.firstPart.starts_with("ignition-harness/") || joint.firstPart.starts_with("airbox-support/") ||
                                            joint.firstPart.starts_with("cooling-frame/") || joint.firstPart.starts_with("intercooler-frame/") ||
                                            joint.firstPart.starts_with("fan-support/") || joint.firstPart == "reservoir-support" || joint.firstPart == "oil-filter-mount-neck";
                if (!changedSupport)
                    continue;
                const auto solids = selectedSourceMaterials(sourcePacket, {joint.firstPart, joint.secondPart}, true);
                const auto recipe = selectedSourceConstruction(solids, sourceRequest.mode);
                const auto direct = directJoint(joint.firstPart, joint.secondPart);
                const std::string label = "source-mode-" + std::to_string(mode) + "-support-" + std::to_string(jointIndex);
                recordMaterial((label + "-joint").c_str(), auditStudioFixedMaterial(solids, direct, recipe), GeometryStatus::Pass);
                recordMaterial((label + "-joint-removed").c_str(), auditStudioFixedMaterial(solids, {}, recipe), GeometryStatus::Fail);
            }
        }
        for (double x : {.83, 1.50})
            for (double side : {-1., 1.}) {
                const std::string mount = "engine-mount/" + std::to_string(x) + "/" + std::to_string(side);
                require(std::any_of(currentContacts.begin(), currentContacts.end(), [&](const auto& contact) { return contact.firstPart == mount + "/segment-1" && contact.secondPart == mount + "/pin"; }), "pin lost its real terminal segment attachment");
                require(std::none_of(currentContacts.begin(), currentContacts.end(), [&](const auto& contact) { return contact.firstPart == mount + "/clamp-1" && contact.secondPart == mount + "/pin"; }), "over-authored clamp/pin socket declaration remains");
            }
        // Real emitted pin/segment geometry must overlap, and only its existing
        // finite joint may legalize that overlap. No nominal inventory is run.
        const auto canonicalPacket = makeStudioDisplayComponent(DisplayComponent::EngineBay, canonicalRequest);
        auto wrongJoint = currentContacts;
        wrongJoint.front().firstPart = "wrong-source-endpoint";
        recordMaterial("wrong-source-joint-rejected", auditStudioEngineFixedMaterial(EngineMode::Assembled, canonicalPacket, wrongJoint), GeometryStatus::Fail);
        auto omittedJoint = currentContacts;
        omittedJoint.pop_back();
        recordMaterial("omitted-source-joint-rejected", auditStudioEngineFixedMaterial(EngineMode::Assembled, canonicalPacket, omittedJoint), GeometryStatus::Fail);
        auto oversizedJoint = currentContacts;
        oversizedJoint.front().half = {7, 7, 7};
        recordMaterial("oversized-source-joint-rejected", auditStudioEngineFixedMaterial(EngineMode::Assembled, canonicalPacket, oversizedJoint), GeometryStatus::Fail);
        auto detachedJoint = currentContacts;
        detachedJoint.front().center = {6, 6, 6};
        recordMaterial("detached-source-joint-rejected", auditStudioEngineFixedMaterial(EngineMode::Assembled, canonicalPacket, detachedJoint), GeometryStatus::Fail);
        auto noNeck = canonicalPacket;
        std::erase_if(noNeck, [](const auto& batch) { return batch.materialPart == "head-coolant/neck"; });
        recordMaterial("missing-actual-neck-rejected", auditStudioEngineFixedMaterial(EngineMode::Assembled, noNeck), GeometryStatus::Fail);
        auto wrongAxis = canonicalPacket;
        auto axisNeck = std::find_if(wrongAxis.begin(), wrongAxis.end(), [](const auto& batch) { return batch.materialPart == "head-coolant/neck"; });
        require(axisNeck != wrongAxis.end(), "source front coolant neck was not emitted");
        axisNeck->matrix[0] = 0;
        axisNeck->matrix[1] = 1;
        axisNeck->matrix[4] = -1;
        axisNeck->matrix[5] = 0;
        recordMaterial("wrong-neck-axis-rejected", auditStudioEngineFixedMaterial(EngineMode::Assembled, wrongAxis), GeometryStatus::Fail);
        const auto selectedMaterials = [&](const std::set<std::string>& parts) {
            return selectedSourceMaterials(canonicalPacket, parts);
        };
        auto constructionUnits = output(root / "construction-control-units.jsonl");
        const auto constructionUnit = [&](const char* label, std::initializer_list<std::string_view> prefixes) {
            std::set<std::string> names;
            for (const auto& batch : canonicalPacket)
                if (std::any_of(prefixes.begin(), prefixes.end(), [&](const auto& prefix) { return batch.materialPart.starts_with(prefix); }))
                    names.insert(batch.materialPart);
            require(!names.empty(), "construction-control unit has no actual source members");
            const auto solids = selectedSourceMaterials(canonicalPacket, names, true);
            const auto recipe = selectedSourceConstruction(solids, EngineMode::Assembled);
            std::vector<StudioMaterialContact> direct;
            std::copy_if(currentContacts.begin(), currentContacts.end(), std::back_inserter(direct), [&](const auto& joint) { return names.contains(joint.firstPart) && names.contains(joint.secondPart); });
            const auto result = auditStudioFixedMaterial(solids, direct, recipe);
            recordMaterial(label, result, GeometryStatus::Pass);
            constructionUnits << "{\"scenario\":" << std::quoted(label) << ",\"status\":" << std::quoted(geometryStatusName(result.status))
                              << ",\"solids\":" << solids.size() << ",\"directJoints\":" << direct.size() << ",\"parts\":[";
            bool comma = false;
            for (const auto& name : names) {
                if (comma)
                    constructionUnits << ',';
                constructionUnits << std::quoted(name);
                comma = true;
            }
            constructionUnits << "]}\n";
        };
        constructionUnit("G01-coolant-clears-retained-flange", {"coolant-lower/", "case/sump-flange"});
        constructionUnit("G02-complete-supported-harness", {"ignition-harness/", "fuel-rail/", "case/cover", "cover-rail/", "cover-cap/", "ignition-coil/"});
        constructionUnit("G03-coolant-clears-complete-intake", {"coolant-upper/", "intake/", "case/intake-plenum"});
        constructionUnit("G05-distinct-plenum-circuits", {"charge-cold/", "intake/"});
        constructionUnit("G06-G10-complete-exhaust-cast-corridors", {"exhaust/", "head-exhaust/", "collector-neck/", "downpipe/", "turbo-exhaust/", "turbo-compressor/", "turbo-outlet", "exhaust-volute-entry/", "axial-exhaust-exit/"});
        constructionUnit("G11-raw-inlet-clears-compressor-casting", {"intake-hose/", "turbo-compressor/"});
        constructionUnit("G14-downpipe-clears-retained-mounts", {"downpipe/", "engine-mount/"});
        constructionUnit("G15-filter-clears-retained-mounts", {"oil-filter", "engine-mount/"});
        constructionUnit("G16-reservoir-return-clears-filter", {"reservoir-hose/", "oil-filter"});
        constructionUnit("G17-reservoir-return-clears-mounts", {"reservoir-hose/", "engine-mount/"});
        constructionUnit("G18-complete-cooling-and-supports", {"radiator", "intercooler", "fan/", "fan-support/", "cooling-frame/", "airbox", "reservoir", "strut-tower/"});
        constructionUnit("G19-cold-charge-clears-radiator", {"charge-cold/", "radiator"});
        constructionUnit("G20-raw-route-leaves-airbox", {"intake-hose/", "airbox"});
        constructionUnit("G21-hot-charge-clears-airbox", {"charge-hot/", "airbox", "case/exhaust-collector"});
        constructionUnit("G23-complete-distinct-raw-and-charge", {"intake-hose/", "charge-hot/"});
        const std::string pinMount = "engine-mount/0.830000/-1.000000";
        const auto pinMaterials = selectedMaterials({pinMount + "/segment-1", pinMount + "/pin"});
        std::vector<StudioMaterialContact> pinJoint;
        std::copy_if(currentContacts.begin(), currentContacts.end(), std::back_inserter(pinJoint), [&](const auto& contact) { return contact.firstPart == pinMount + "/segment-1" && contact.secondPart == pinMount + "/pin"; });
        require(pinMaterials.size() == 2 && pinJoint.size() == 1, "pin connection fixture identity missing");
        recordMaterial("actual-pin-segment-connected-without-joint", auditStudioFixedMaterial(pinMaterials, {}), GeometryStatus::Fail);
        recordMaterial("actual-pin-segment-finite-joint", auditStudioFixedMaterial(pinMaterials, pinJoint), GeometryStatus::Pass);
        const auto neckMaterials = selectedMaterials({"head-coolant/neck", "coolant-upper/segment-3"});
        std::vector<StudioMaterialContact> coolantJoint;
        std::copy_if(currentContacts.begin(), currentContacts.end(), std::back_inserter(coolantJoint), [](const auto& contact) { return contact.firstPart == "coolant-upper/segment-3" && contact.secondPart == "head-coolant/neck"; });
        require(neckMaterials.size() == 2 && coolantJoint.size() == 1, "source socket and trimmed terminal fixture missing");
        recordMaterial("actual-socket-without-joint", auditStudioFixedMaterial(neckMaterials, {}), GeometryStatus::Fail);
        recordMaterial("actual-socket-finite-joint", auditStudioFixedMaterial(neckMaterials, coolantJoint), GeometryStatus::Pass);
        std::set<std::string> castNames{"turbo-exhaust/port", "turbo-exhaust/axial-throat"};
        for (int sector = 0; sector < 64; ++sector)
            castNames.insert("turbo-exhaust/scroll-" + std::to_string(sector));
        const auto castMaterials = selectedMaterials(castNames);
        std::vector<StudioMaterialContact> castJoints;
        std::copy_if(currentContacts.begin(), currentContacts.end(), std::back_inserter(castJoints), [&](const auto& joint) { return castNames.contains(joint.firstPart) && castNames.contains(joint.secondPart); });
        require(castMaterials.size() == 66, "actual complete volute/neck fixture is missing source material");
        recordMaterial("actual-complete-cast-neck-unit", auditStudioFixedMaterial(castMaterials, castJoints), GeometryStatus::Pass);
        std::erase_if(castJoints, [](const auto& joint) { return (joint.firstPart == "turbo-exhaust/port" && joint.secondPart == "turbo-exhaust/scroll-63") || (joint.secondPart == "turbo-exhaust/port" && joint.firstPart == "turbo-exhaust/scroll-63"); });
        recordMaterial("actual-cast-neck-missing-direct-joint", auditStudioFixedMaterial(castMaterials, castJoints), GeometryStatus::Fail);
        // Given each complete source casting in each teaching layout, removing
        // a direct neck joint must expose the actual intersection. Independent
        // interior probes establish occupied throat engagement in every sector.
        for (int mode = 0; mode < 4; ++mode) {
            StudioDisplayRequest request = canonicalRequest;
            request.mode = static_cast<EngineMode>(mode);
            request.object = mode == 0 ? DisplayObject::Body : DisplayObject::Engine;
            const auto packet = makeStudioDisplayComponent(mode == 0 ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, request);
            const auto joints = studioEngineContacts(request.mode);
            for (const std::string name : {"turbo-exhaust", "turbo-compressor"}) {
                const Vec center{1.20, name == "turbo-exhaust" ? -.33 : -.44, .62 + engineLayout(request.mode).headLiftM};
                const std::string label = "cast-mode-" + std::to_string(mode) + "-" + name;
                std::set<std::string> names{name + "/port", name + "/axial-throat"};
                for (int sector = 0; sector < 64; ++sector)
                    names.insert(name + "/scroll-" + std::to_string(sector));
                const auto solids = selectedSourceMaterials(packet, names);
                std::vector<StudioMaterialContact> local;
                std::copy_if(joints.begin(), joints.end(), std::back_inserter(local), [&](const auto& joint) { return names.contains(joint.firstPart) && names.contains(joint.secondPart); });
                require(solids.size() == 66, "complete cast construction lost a source member");
                recordMaterial((label + "-complete").c_str(), auditStudioFixedMaterial(solids, local), GeometryStatus::Pass);
                const auto throat = selectedSourceMaterials(packet, {name + "/axial-throat"});
                require(throat.size() == 1, "actual axial throat missing");
                auto engagement = output(root / ("happy/" + label + "-engagement.csv"));
                engagement << "sector,probeX,probeY,probeZ,insideScroll,insideThroat\n";
                for (int sector = 0; sector < 64; ++sector) {
                    const auto scroll = selectedSourceMaterials(packet, {name + "/scroll-" + std::to_string(sector)});
                    require(scroll.size() == 1, "actual scroll sector missing");
                    const double angle = 2 * pi * (sector + .5) / 64;
                    const Vec point = center + Vec{.0435 * std::cos(angle), .001, .0435 * std::sin(angle)};
                    const auto probe = materialBox("cast-engagement-probe", point, {1e-6, 1e-6, 1e-6});
                    const auto inScroll = auditStudioFixedMaterial({probe, scroll.front()}, {});
                    const auto inThroat = auditStudioFixedMaterial({probe, throat.front()}, {});
                    const bool occupiedScroll = inScroll.status == GeometryStatus::Fail && inScroll.detail == "source patch inside target material";
                    const bool occupiedThroat = inThroat.status == GeometryStatus::Fail && inThroat.detail == "source patch inside target material";
                    engagement << sector << ',' << point.x << ',' << point.y << ',' << point.z << ',' << occupiedScroll << ',' << occupiedThroat << '\n';
                    if (!occupiedScroll || !occupiedThroat)
                        materialControlFailures.push_back(label + ": missing occupied engagement in sector " + std::to_string(sector));
                }
                auto radialEngagement = output(root / ("happy/" + label + "-radial-engagement.csv"));
                radialEngagement << "sector,member,probeX,probeY,probeZ,inside\n";
                for (int sector : {62, 63}) {
                    const std::string scroll = name + "/scroll-" + std::to_string(sector);
                    const auto pair = selectedSourceMaterials(packet, {name + "/port", scroll});
                    std::vector<StudioMaterialContact> direct;
                    std::copy_if(local.begin(), local.end(), std::back_inserter(direct), [&](const auto& joint) { return joint.firstPart == name + "/port" && joint.secondPart == scroll; });
                    require(pair.size() == 2 && direct.size() == 1, "radial shoulder connection membership differs from source construction");
                    const std::string jointLabel = label + "-radial-" + std::to_string(sector);
                    recordMaterial((jointLabel + "-removed").c_str(), auditStudioFixedMaterial(pair, {}), GeometryStatus::Fail);
                    recordMaterial((jointLabel + "-restored").c_str(), auditStudioFixedMaterial(pair, direct), GeometryStatus::Pass);
                    const auto sectionInterior = [&](int ring) {
                        const double t = ring / 64., angle = 2 * pi * t;
                        const double radius = .052 + .022 * t + .98 * (.022 + .009 * t);
                        return center + Vec{radius * std::cos(angle), 0, radius * std::sin(angle)};
                    };
                    const double fraction = sector == 62 ? .9 : .5;
                    const Vec point = sectionInterior(sector) * (1 - fraction) + sectionInterior(sector + 1) * fraction;
                    const auto probe = materialBox("radial-shoulder-interior", point, {1e-6, 1e-6, 1e-6});
                    for (const auto& member : pair) {
                        const auto occupied = auditStudioFixedMaterial({probe, member}, {});
                        if (occupied.status != GeometryStatus::Fail || occupied.detail != "source patch inside target material")
                            materialControlFailures.push_back(jointLabel + ": missing positive-volume engagement in " + member.part);
                        radialEngagement << sector << ',' << std::quoted(member.part) << ',' << point.x << ',' << point.y << ',' << point.z << ','
                                         << (occupied.status == GeometryStatus::Fail && occupied.detail == "source patch inside target material") << '\n';
                    }
                }
            }
        }
        auto remoteRoute = neckMaterials;
        remoteRoute.push_back(materialBox("remote-route-intrusion", {1.73, .142, .748}, {.010, .010, .010}));
        recordMaterial("actual-route-remote-intrusion", auditStudioFixedMaterial(remoteRoute, coolantJoint), GeometryStatus::Fail);
        const auto sharedA = materialBox("separate-inlet", {}, {.1, .1, .1});
        const auto sharedB = materialBox("separate-outlet", {.18, 0, 0}, {.1, .1, .1});
        const auto sharedHost = materialBox("common-plenum", {.09, 0, 0}, {.4, .4, .4});
        recordMaterial("common-host-is-not-transitive", auditStudioFixedMaterial({sharedA, sharedB, sharedHost}, {{"separate-inlet", "common-plenum", {}, {.11, .11, .11}}, {"separate-outlet", "common-plenum", {.18, 0, 0}, {.11, .11, .11}}}), GeometryStatus::Fail);
        const auto routeClamps = selectedMaterials({"charge-hot/clamp-0"});
        require(routeClamps.size() == 1, "actual route clamp fixture missing");
        auto intrudingClamp = routeClamps[0];
        const auto originalPoint = intrudingClamp.triangles.front()[0];
        for (auto& triangle : intrudingClamp.triangles)
            for (auto& point : triangle)
                point = point - originalPoint;
        recordMaterial("actual-clamp-in-unrelated-structure", auditStudioFixedMaterial({intrudingClamp, materialBox("unrelated-tower", {}, {.2, .2, .2}, false)}, {}), GeometryStatus::Fail);
        const auto harnessAndRail = selectedMaterials({"ignition-harness/1.500000/0.000000/segment-1", "cover-rail/0.115000/0.000000"});
        require(harnessAndRail.size() == 2, "actual supported harness fixture missing");
        recordMaterial("actual-supported-harness-clears-rail", auditStudioFixedMaterial(harnessAndRail, {}), GeometryStatus::Pass);
        double wireLow = 8, railHigh = -8;
        for (const auto& solid : harnessAndRail)
            for (const auto& triangle : solid.triangles)
                for (auto point : triangle)
                    if (solid.part.starts_with("ignition-harness"))
                        wireLow = std::min(wireLow, point.z);
                    else
                        railHigh = std::max(railHigh, point.z);
        require(wireLow - railHigh >= .001, "actual wire/rail source gap fell below the named 1 mm gate");
        const auto separatedCooling = selectedMaterials({"radiator", "intercooler"});
        require(separatedCooling.size() == 2, "actual separated cooling stack missing");
        recordMaterial("actual-cooling-stack-separated", auditStudioFixedMaterial(separatedCooling, {}), GeometryStatus::Pass);
        const auto separatedAirbox = selectedMaterials({"airbox", "strut-tower/-1.000000/0.000000"});
        require(separatedAirbox.size() == 2, "actual airbox/tower source fixture missing");
        recordMaterial("actual-airbox-clears-fixed-tower", auditStudioFixedMaterial(separatedAirbox, {}), GeometryStatus::Pass);
        auto separateCircuits = selectedMaterials({"intake-hose/segment-0", "charge-hot/segment-0"});
        require(separateCircuits.size() == 2, "distinct actual inlet/charge circuits missing");
        recordMaterial("actual-inlet-charge-separated", auditStudioFixedMaterial(separateCircuits, {}), GeometryStatus::Pass);
        for (auto& solid : separateCircuits)
            if (solid.part.starts_with("charge-hot"))
                for (auto& triangle : solid.triangles)
                    for (auto& point : triangle)
                        point.z += .14;
        recordMaterial("actual-inlet-charge-crossing-negative", auditStudioFixedMaterial(separateCircuits, {}), GeometryStatus::Fail);
        const auto bellMaterials = selectedMaterials({"bell"});
        const auto landMaterials = selectedMaterials({"case/bell-mount"});
        require(bellMaterials.size() == 1 && landMaterials.size() == 2, "source bell mounting geometry is missing");
        auto bellAndLands = bellMaterials;
        bellAndLands.insert(bellAndLands.end(), landMaterials.begin(), landMaterials.end());
        std::vector<StudioMaterialContact> bellJoints;
        std::copy_if(currentContacts.begin(), currentContacts.end(), std::back_inserter(bellJoints), [](const auto& contact) { return contact.firstPart == "bell" && contact.secondPart == "case/bell-mount"; });
        require(bellJoints.size() == 2, "bilateral source bell mounting declarations are missing");
        recordMaterial("actual-bell-land-engagement-without-joint", auditStudioFixedMaterial(bellAndLands, {}), GeometryStatus::Fail);
        recordMaterial("actual-bell-land-finite-joints", auditStudioFixedMaterial(bellAndLands, bellJoints), GeometryStatus::Pass);
        for (const auto& land : assemblyCaseConstruction(EngineMode::Assembled).cells)
            if (std::string_view(land.component) == "bell-mount") {
                const double side = land.center.y < 0 ? -1. : 1.;
                const Vec interior{transmissionCenter.x + transmissionHalf.x - (bellOuterRadiusM - bellInnerRadiusM) / 2,
                                   side * (bellInnerRadiusM + bellOuterRadiusM) / 2, land.center.z};
                const auto probe = materialBox("joint-interior-probe", interior, {1e-5, 1e-5, 1e-5});
                const auto inBell = auditStudioFixedMaterial({probe, bellMaterials[0]}, {});
                recordMaterial(side < 0 ? "actual-bell-minus-land-interior" : "actual-bell-plus-land-interior", inBell, GeometryStatus::Fail);
                require(inBell.containmentTests > 0, "mounting land has no demonstrated bell material engagement");
                const auto wall = materialBox("land-probe-target", land.center, land.half);
                const auto inLand = auditStudioFixedMaterial({probe, wall}, {});
                recordMaterial(side < 0 ? "actual-minus-land-volume-interior" : "actual-plus-land-volume-interior", inLand, GeometryStatus::Fail);
                require(inLand.status == GeometryStatus::Fail && inLand.containmentTests > 0, "bell engagement point is outside its actual land");
            }
        if (!materialControlFailures.empty()) {
            auto failures = output(root / "material-control-failures.txt");
            for (const auto& failure : materialControlFailures)
                failures << failure << '\n';
        }
        output(root / "material-controls-receipt.json") << "{\"passed\":" << (materialControlFailures.empty() ? "true" : "false")
                                                        << ",\"unexpectedResults\":" << materialControlFailures.size()
                                                        << ",\"twoIndependentPairs\":true,\"reverseContainmentOwnership\":true,\"capAndInvalidFailClosed\":true,\"nominalInventoryExecuted\":false,\"fullTask8\":false}";
        require(materialControlFailures.empty(), "construction controls failed; independent fixture results retained");
        if (argc == 3)
            return 0;
        const auto acceptancePhase = auditStudioEnginePackagingPhase();
        std::filesystem::create_directories(root / "material-phase");
        for (const auto& mode : acceptancePhase.material.modes) {
            output(root / ("material-phase/mode-" + std::to_string(mode.mode) + ".json")) << studioMaterialInventoryJson(mode);
            if (!mode.canonicalInventory)
                continue;
            StudioDisplayRequest fixedRequest;
            fixedRequest.surface = DisplaySurface::ModelStudio;
            fixedRequest.object = mode.mode == 0 ? DisplayObject::Body : DisplayObject::Engine;
            fixedRequest.mode = static_cast<EngineMode>(mode.mode);
            fixedRequest.effects = false;
            const auto fixed = makeStudioDisplayComponent(mode.mode == 0 ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, fixedRequest);
            const auto payload = studioDisplayPayload(fixed, fixedRequest);
            output(root / ("material-phase/mode-" + std::to_string(mode.mode) + "-manifest.json")) << payload.manifest;
            std::ofstream bytes(root / ("material-phase/mode-" + std::to_string(mode.mode) + ".bin"), std::ios::binary);
            bytes.exceptions(std::ios::failbit | std::ios::badbit);
            bytes.write(payload.binary.data(), static_cast<std::streamsize>(payload.binary.size()));
        }
        output(root / "material-phase/receipt.json") << "{\"passed\":" << (acceptancePhase.material.passed ? "true" : "false")
                                                     << ",\"reportedModes\":" << acceptancePhase.material.modes.size() << ",\"unvisitedModes\":" << 4 - acceptancePhase.material.modes.size()
                                                     << ",\"standaloneInventory\":false,\"fullTask8\":false}";
        require(acceptancePhase.material.passed && acceptancePhase.continuous.size() == 4, "complete four-mode material phase failed or was unresolved; all available reports retained");
        auto trajectory = output(root / "happy/trajectory.csv");
        auto materialLog = output(root / "happy/material-clearances.csv");
        materialLog << "mode,pair,continuousLowerBoundM\n";
        trajectory << "mode,crankDegrees,cylinder,crankX,crankY,crankZ,wristX,wristY,wristZ,rodErrorM,intakeLiftM,exhaustLiftM,stroke\n";
        double maxRodError = 0, minValveGap = 1, minJournalGap = 1;
        std::size_t poses = 0;
        for (int mode = 0; mode < 4; ++mode) {
            AssemblyRequest request;
            request.mode = static_cast<EngineMode>(mode);
            StudioDisplayRequest display;
            display.surface = DisplaySurface::ModelStudio;
            display.object = mode == 0 ? DisplayObject::Body : DisplayObject::Engine;
            display.mode = request.mode;
            display.effects = false;
            const auto fixedPacket = makeStudioDisplayComponent(mode == 0 ? DisplayComponent::EngineBay : DisplayComponent::EngineStatic, display);
            auto inventory = output(root / ("happy/engine-fixed-inventory-mode-" + std::to_string(mode) + ".json"));
            inventory << "{\"sourceInputSha256\":" << std::quoted(studioDisplaySourceFingerprint()) << ",\"mode\":" << mode << ",\"batches\":[";
            bool comma = false;
            for (const auto& batch : fixedPacket) {
                if (batch.primitive == DisplayPrimitive::Lines || batch.primitive == DisplayPrimitive::LineStrip || batch.primitive == DisplayPrimitive::Points)
                    continue;
                if (comma)
                    inventory << ',';
                comma = true;
                inventory << "{\"part\":" << std::quoted(batch.materialPart) << ",\"solid\":" << batch.materialSolid << ",\"role\":" << std::quoted(batch.assemblyRole) << ",\"triangles\":" << studioDisplayIndices(batch).size() / 3 << '}';
            }
            inventory << "],\"contacts\":[";
            comma = false;
            for (const auto& contact : studioEngineContacts(request.mode)) {
                if (comma)
                    inventory << ',';
                comma = true;
                inventory << "{\"first\":" << std::quoted(contact.firstPart) << ",\"second\":" << std::quoted(contact.secondPart)
                          << ",\"center\":[" << contact.center.x << ',' << contact.center.y << ',' << contact.center.z
                          << "],\"half\":[" << contact.half.x << ',' << contact.half.y << ',' << contact.half.z << "]}";
            }
            inventory << "]}";
            // Given every current discrete layout, When bounding the entire
            // phase domain, Then every occupied wall/port and named pair clears.
            for (const auto& bound : assemblyMaterialClearances(makeStudioAssembly(request))) {
                materialLog << mode << ',' << bound.pair << ',' << bound.lowerBoundM << '\n';
                materialLog.flush();
                if (bound.lowerBoundM < .001)
                    std::cerr << "material mode=" << mode << " pair=" << bound.pair << " bound=" << bound.lowerBoundM << '\n';
                require(bound.lowerBoundM >= .001, "continuous occupied-material clearance failed");
            }
            const auto& fullMaterial = acceptancePhase.continuous.at(mode);
            output(root / ("happy/engine-material-mode-" + std::to_string(mode) + ".json")) << studioHoodPackagingAuditJson(fullMaterial);
            if (!fullMaterial.passed)
                std::cerr << studioHoodPackagingAuditJson(fullMaterial) << '\n';
            require(fullMaterial.passed, "all-phase mechanism against fixed fittings failed or unknown");
            for (int quarter = 0; quarter <= 2880; ++quarter) {
                request.crankRadians = quarter * pi / 720;
                const auto assembly = makeStudioAssembly(request);
                require(assembly.cylinders.has_value() && assembly.valves.size() == 16, "missing actual mechanism geometry");
                for (const auto& bound : assemblyClearances(assembly))
                    require(bound.lowerBoundM >= .001, "defined diagnostic non-contact clearance failed");
                for (int i = 0; i < 4; ++i) {
                    const auto p = assembly.cylinders->at(i);
                    const auto v = p.wristPin - p.crankPin;
                    const double error = std::abs(norm(v) - .16);
                    maxRodError = std::max(maxRodError, error);
                    require(error < 1e-12, "connecting rod failed closure");
                    require(std::abs(p.crankPin.x - cylinderX[i]) < 1e-12 && std::abs(p.wristPin.y) < 1e-12,
                            "joint left cylinder plane/slider axis");
                    require(std::abs(norm(p.crankPin - Vec{cylinderX[i], 0, .45}) - .045) < 1e-12, "crank circle failed");
                    const double relative = std::fmod(quarter / 4. - std::array<double, 4>{0, 540, 180, 360}[i] + 720, 720);
                    const auto expectedStroke = static_cast<Stroke>(static_cast<int>(relative / 180));
                    // At exact sector boundaries floating reduction can land one ULP to
                    // either side; probe the right-hand limit separately below.
                    if (std::fmod(relative, 180) > .01)
                        require(p.stroke == expectedStroke, "stroke/firing order failed");
                    const auto cue = teachingCue(p);
                    require(cue.intake == (p.intakeLift > 0) && cue.exhaust == (p.exhaustLift > 0), "cue not synchronized");
                    require(!(p.intakeLift > 0 && p.exhaustLift > 0), "unexpected teaching valve overlap");
                    for (const auto& valve : assembly.valves) {
                        if (valve.cylinder != i)
                            continue;
                        const double gap = valve.seat.z - (p.wristPin.z + .036);
                        minValveGap = std::min(minValveGap, gap);
                        require(gap >= .001, "valve penetrated piston crown");
                    }
                    for (const auto& journal : assembly.journals) {
                        const double gap = std::max({journal.a.x - p.crankPin.x, p.crankPin.x - journal.b.x, 0.}) - .012;
                        minJournalGap = std::min(minJournalGap, gap);
                        require(gap >= .001, "main shaft penetrated rod sweep");
                    }
                    trajectory << mode << ',' << quarter / 4. << ',' << i + 1 << ',' << p.crankPin.x << ',' << p.crankPin.y << ',' << p.crankPin.z
                               << ',' << p.wristPin.x << ',' << p.wristPin.y << ',' << p.wristPin.z << ',' << error << ',' << p.intakeLift << ',' << p.exhaustLift << ',' << strokeName(p.stroke) << '\n';
                    ++poses;
                }
            }
        }
        // Explicit keyframes, right-hand stroke events, and 720-degree closure.
        for (int degree : {0, 180, 360, 540, 720}) {
            const auto a = makeStudioAssembly({.crankRadians = degree * pi / 180});
            for (int i = 0; i < 4; ++i) {
                const auto p = a.cylinders->at(i), q = cylinderPose(i, (degree + 720) * pi / 180);
                require(norm(p.wristPin - q.wristPin) < 1e-12 && norm(p.crankPin - q.crankPin) < 1e-12, "720-degree keyframe failed closure");
                const auto left = cylinderPose(i, (degree - 1e-5) * pi / 180), right = cylinderPose(i, (degree + 1e-5) * pi / 180);
                require(norm(left.crankPin - right.crankPin) < 1e-7 && norm(left.wristPin - right.wristPin) < 1e-7, "mechanism discontinuous across keyframe");
            }
        }
        constexpr int order[]{0, 2, 3, 1};
        for (int event = 0; event < 4; ++event)
            require(cylinderPose(order[event], event * pi + 1e-6).stroke == Stroke::Power, "firing event failed");
        for (int rpm : {5, 15, 30}) {
            require(std::abs(advanceTeaching(0, 120. / rpm, rpm)) < 1e-12, "teaching clock lost 720 degree cycle");
            require(advanceTeaching(630, 0, rpm, true) == 0, "teaching step failed");
        }
        auto hoodLog = output(root / "happy/hood.csv");
        hoodLog << "hoodDegrees,maxRigidErrorM,hingeErrorM\n";
        const Vec hinge{1.02, 0, top(1.02, 0).z};
        double maxHoodError = 0;
        for (int quarter = 0; quarter <= 260; ++quarter) {
            const double degree = quarter / 4.;
            const auto transform = hoodTransform(degree);
            double maxError = 0;
            for (int x = 0; x <= 32; ++x)
                for (int y = 0; y <= 24; ++y) {
                    auto p = top(1.02 + 1.24 * x / 32., -.76 + 1.52 * y / 24.);
                    for (double depth : {0., -.012}) {
                        p.z += depth;
                        const double a = degree * pi / 180;
                        const auto delta = p - hinge;
                        const Vec expected = hinge + Vec{std::cos(a) * delta.x - std::sin(a) * delta.z, delta.y, std::sin(a) * delta.x + std::cos(a) * delta.z};
                        const auto moved = transform.apply(p);
                        require(norm(moved - expected) < 1e-12, "shared hood transform disagrees with independent rotation");
                        maxError = std::max(maxError, std::abs(norm(moved - hinge) - norm(p - hinge)));
                    }
                }
            const auto hingeError = norm(transform.apply(hinge) - hinge);
            require(hingeError < 1e-12 && maxError < 1e-12, "hood rigidity/hinge failed");
            maxHoodError = std::max(maxHoodError, maxError);
            hoodLog << degree << ',' << maxError << ',' << hingeError << '\n';
        }
        AssemblyRequest transformed;
        transformed.engineToBody = {{3, 2, 1}, {std::sqrt(.5), 0, 0, std::sqrt(.5)}};
        const auto shifted = makeStudioAssembly(transformed);
        require(norm(shifted.cylinders->at(0).crankPin - Vec{3, 3.5, 1.495}) < 1e-12, "engine-to-body rigid transform failed");
        AssemblyRequest engineering;
        engineering.kind = AssemblyKind::Engineering;
        requireEngineeringAssembly(makeStudioAssembly(engineering));
        const auto engineeringManifest = studioVerifiedAssemblyManifest(makeStudioAssembly(engineering));
        const auto teachingManifest = studioVerifiedAssemblyManifest(makeStudioAssembly());
        require(engineeringManifest != teachingManifest, "engineering/teaching identities collided");
        auto rejection = output(root / "failure/rejections.csv");
        rejection << "scenario,result,diagnostic\n";
        for (double length : {0., -.16, .045, std::numeric_limits<double>::quiet_NaN()})
            rejects(rejection, "invalid-rod-length", [&] { AssemblyRequest r; r.dimensions.rodLengthM=length; makeStudioAssembly(r); });
        rejects(rejection, "invalid-crank-radius", [] { AssemblyRequest r; r.dimensions.crankRadiusM=-.045; makeStudioAssembly(r); });
        rejects(rejection, "non-rigid-transform", [] { AssemblyRequest r; r.engineToBody.rotation={2,0,0,0}; makeStudioAssembly(r); });
        rejects(rejection, "non-finite-transform", [] { AssemblyRequest r; r.engineToBody.translation.x=std::numeric_limits<double>::infinity(); makeStudioAssembly(r); });
        rejects(rejection, "rigid-but-wrong-engineering-placement", [&] {auto r=engineering;r.engineToBody.translation.x=-1;requireEngineeringAssembly(makeStudioAssembly(r)); });
        rejects(rejection, "valid-but-wrong-engineering-rod", [&] {auto r=engineering;r.dimensions.rodLengthM=.159;requireEngineeringAssembly(makeStudioAssembly(r)); });
        rejects(rejection, "non-finite-phase", [] { AssemblyRequest r; r.crankRadians=std::numeric_limits<double>::quiet_NaN(); makeStudioAssembly(r); });
        rejects(rejection, "invalid-mode", [] { AssemblyRequest r; r.mode=static_cast<EngineMode>(4); makeStudioAssembly(r); });
        rejects(rejection, "hood-out-of-domain", [] { hoodTransform(65.01); });
        rejects(rejection, "engineering-open-hood", [&] { auto r=engineering; r.hoodDegrees=.25; makeStudioAssembly(r); });
        for (int mode : {1, 2, 3})
            rejects(rejection, "engineering-teaching-mode", [&] { auto r=engineering; r.mode=static_cast<EngineMode>(mode); makeStudioAssembly(r); });
        for (int rpm : {5, 15, 30})
            rejects(rejection, "teaching-clock-to-engineering-admission", [&] { AssemblyRequest r; r.crankRadians=advanceTeaching(0,1,rpm)*pi/180; requireEngineeringAssembly(makeStudioAssembly(r)); });
        rejects(rejection, "invalid-teaching-speed", [] { advanceTeaching(0, 1, 1000); });
        AssemblyRequest missing;
        missing.mechanismGeometryAvailable = false;
        const auto unavailable = makeStudioAssembly(missing);
        require(!unavailable.cylinders && unavailable.accessories.empty() && unavailable.journals.empty() && unavailable.valves.empty() && assemblyClearances(unavailable).empty(), "missing geometry manufactured fake solids");
        StudioDisplayRequest missingDisplay;
        missingDisplay.surface = DisplaySurface::ModelStudio;
        missingDisplay.object = DisplayObject::Engine;
        missingDisplay.mechanismGeometryAvailable = false;
        require(makeStudioDisplay(missingDisplay).empty(), "native renderer manufactured missing engine solids");
        rejects(rejection, "missing-engineering-geometry", [&] { auto r=missing; r.kind=AssemblyKind::Engineering; requireEngineeringAssembly(makeStudioAssembly(r)); });
        // A valid linkage can still violate packaging. A longer rod must expose
        // a negative bound rather than inheriting the default assembly's PASS.
        AssemblyRequest colliding;
        colliding.dimensions.rodLengthM = .20;
        require(assemblyClearances(makeStudioAssembly(colliding)).front().lowerBoundM < 0, "long-rod collision hidden");
        rejects(rejection, "long-rod-engineering-admission", [&] { auto r=colliding; r.kind=AssemblyKind::Engineering; requireEngineeringAssembly(makeStudioAssembly(r)); });
        output(root / "failure/long-rod.manifest.json") << studioAssemblyManifest(makeStudioAssembly(colliding));
        output(root / "failure/missing.manifest.json") << studioAssemblyManifest(unavailable);
        const auto verifiedLongRod = studioVerifiedAssemblyManifest(makeStudioAssembly(colliding));
        const auto verifiedMissing = studioVerifiedAssemblyManifest(unavailable);
        require(verifiedLongRod.find("\"engine720SolidCollision\":\"FAIL\"") != std::string::npos
                    && verifiedLongRod.find("\"hoodPowerPackaging\":\"UNKNOWN\"") != std::string::npos,
                "non-nominal verified manifest did not preserve FAIL/UNKNOWN");
        require(verifiedMissing.find("\"engine720SolidCollision\":\"UNKNOWN\"") != std::string::npos
                    && verifiedMissing.find("\"hoodPowerPackaging\":\"UNKNOWN\"") != std::string::npos,
                "missing verified manifest did not preserve UNKNOWN");
        output(root / "failure/verified-long-rod.manifest.json") << verifiedLongRod;
        output(root / "failure/verified-missing.manifest.json") << verifiedMissing;
        output(root / "happy/engineering.manifest.json") << engineeringManifest;
        output(root / "happy/teaching.manifest.json") << teachingManifest;
        // Given the actual canonical material packet including hidden bay parts,
        // When certifying the whole hood domain, Then ICE and EV both clear.
        for (bool electric : {false, true}) {
            StudioDisplayRequest r;
            r.surface = DisplaySurface::ModelStudio;
            r.electric = electric;
            r.effects = false;
            r.crankRadians = 0;
            const auto packet = makeStudioDisplay(r);
            if (!electric) {
                using Key = std::array<double, 3>;
                std::map<std::pair<Key, Key>, std::pair<int, int>> edges;
                long double volume = 0;
                for (const auto& batch : packet)
                    if (batch.component == "hood" || batch.component == "hood-inner") {
                        const auto ids = studioDisplayIndices(batch);
                        for (std::size_t i = 0; i + 2 < ids.size(); i += 3) {
                            std::array<Vec, 3> p;
                            std::array<Key, 3> keys;
                            for (int k = 0; k < 3; ++k) {
                                p[k] = displayPoint(batch.matrix, batch.vertices[ids[i + k]].position);
                                keys[k] = {p[k].x, p[k].y, p[k].z};
                            }
                            volume += static_cast<long double>(dot(p[0], cross(p[1], p[2]))) / 6;
                            for (int k = 0; k < 3; ++k) {
                                auto a = keys[k], b = keys[(k + 1) % 3];
                                const int sign = a < b ? 1 : -1;
                                if (b < a)
                                    std::swap(a, b);
                                auto& e = edges[{a, b}];
                                ++e.first;
                                e.second += sign;
                            }
                        }
                    }
                std::size_t open = 0, reversed = 0;
                for (const auto& [edge, count] : edges) {
                    if (count.first != 2)
                        ++open;
                    if (count.second != 0)
                        ++reversed;
                }
                output(root / "happy/hood-skin-topology.json") << "{\"boundaryOrNonmanifoldEdges\":" << open << ",\"sameDirectionEdges\":" << reversed << ",\"signedMaterialVolumeM3\":" << static_cast<double>(volume) << '}';
                require(open == 0 && reversed == 0 && volume > 0, "occupied hood skin is not a closed oriented solid");
            }
            const auto audit = auditStudioHoodPackaging(r, packet);
            const auto name = electric ? "happy/hood-ev-audit.json" : "happy/hood-ice-audit.json";
            output(root / name) << studioHoodPackagingAuditJson(audit);
            if (!audit.passed)
                std::cerr << studioHoodPackagingAuditJson(audit) << '\n';
            require(audit.passed, "full continuous hood packaging failed or unknown");
        }
        StudioDisplayRequest nominalDisplay;
        nominalDisplay.surface = DisplaySurface::ModelStudio;
        nominalDisplay.effects = false;
        nominalDisplay.crankRadians = 0;
        auto absentBay = makeStudioDisplay(nominalDisplay);
        std::erase_if(absentBay, [](const auto& b) { return b.component == "engine-bay"; });
        const auto absentAudit = auditStudioHoodPackaging(nominalDisplay, absentBay);
        output(root / "failure/missing-bay-audit.json") << studioHoodPackagingAuditJson(absentAudit);
        require(!absentAudit.passed && absentAudit.status == "FAIL", "missing fixed geometry silently passed packaging");
        auto penetrating = makeStudioDisplay(nominalDisplay);
        const auto face = std::find_if(penetrating.begin(), penetrating.end(), [](const auto& b) { return b.component == "hood"; });
        const auto ids = studioDisplayIndices(*face);
        const Vec p = face->vertices[ids[0]].position, q = face->vertices[ids[1]].position, t = face->vertices[ids[2]].position;
        const auto center = (p + q + t) * (1. / 3), normal = unit(cross(q - p, t - p));
        auto altered = std::find_if(penetrating.begin(), penetrating.end(), [](const auto& b) { return b.component == "engine-bay"; });
        altered->primitive = DisplayPrimitive::Triangles;
        altered->matrix = displayIdentity();
        altered->vertices = {{{center + normal * .02}, {normal}}, {{center - normal * .02}, {normal}}, {{center + (q - p) * .25}, {normal}}};
        const auto penetration = auditStudioHoodPackaging(nominalDisplay, penetrating);
        output(root / "failure/penetration-audit.json") << studioHoodPackagingAuditJson(penetration);
        require(!penetration.passed && penetration.status == "FAIL", "actual altered-transform penetration was not rejected");
        output(root / "happy/receipt.json") << "{\"passed\":true,\"phaseStepDegrees\":0.25,\"modes\":4,\"poses\":" << poses
                                            << ",\"maxRodErrorM\":" << maxRodError << ",\"minSampledValveGapM\":" << minValveGap
                                            << ",\"minCertifiedJournalGapM\":" << minJournalGap << ",\"maxHoodRigidErrorM\":" << maxHoodError
                                            << ",\"engine720SolidCollision\":\"PASS\",\"hoodPowerPackaging\":\"PASS\",\"domain\":\"" << nominalAssemblyDomainId << "\",\"solverReady\":false}";
        output(root / "failure/receipt.json") << "{\"passed\":true,\"rejectionsVerified\":true,\"missingGeometryNoFakeSolids\":true,\"longRodCollisionExposed\":true,\"solverReady\":false}";
        std::cout << "assembly: " << poses << " poses; all four nominal material domains and full ICE/EV hood sweeps PASS; engineering/teaching admission negatives passed; scientific validation blocked\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
