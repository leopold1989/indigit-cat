#include "vehicle/prototype_layout.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <cmath>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>

namespace {
using namespace vehicle::prototype;
using namespace vehicle::component;
void require(bool condition, const std::string& message) {
    if (!condition)
        throw std::runtime_error(message);
}
double maximumError = 0;
void near(double actual, double expected) {
    const double error = std::abs(actual - expected) / std::max(1., std::abs(expected));
    maximumError = std::max(maximumError, error);
    require(std::isfinite(actual) && error <= 1e-10, "oracle differs: actual=" + std::to_string(actual) + " expected=" + std::to_string(expected));
}
void vectorNear(const Vector3& actual, const Vector3& expected) {
    for (std::size_t k = 0; k < 3; ++k)
        near(actual[k], expected[k]);
}
template <class T>
Parameter<T> parameter(T value, std::string unit, std::string identity, std::string frame, std::string point) {
    SourceRecord s;
    s.source = Source::Assumed;
    s.sourceReference = "inline:original DES063 arithmetic fixture";
    s.sourceHash = vehicle::common::sha256(s.sourceReference);
    s.applicableIdentity = std::move(identity);
    s.sourceVersion = "1";
    s.originalUnits = s.siUnits = std::move(unit);
    s.conversionReference = "identity SI";
    s.frame = std::move(frame);
    s.referencePoint = std::move(point);
    s.quantityDefinition = "explicit mathematical fixture";
    s.extractionDate = "2026-11-10";
    s.licenseStatus = "original assumed fixture";
    s.uncertainty = "missing";
    s.domainReference = "layout-math/1";
    if constexpr (std::is_same_v<T, double>)
        s.valueRangeSI = {{-1e8, 1e8}};
    else
        s.valueRangeSI.assign(value.size(), {-1e8, 1e8});
    return {value, s};
}
LayoutMetadata metadata(const PrototypeAssembly& a, std::string id, std::string frame = "B", std::string unit = "m") {
    return {std::move(id), "1", vehicle::common::sha256("original layout fixture"), "inline:DES063", "original engineering math fixture", "reference pose only; no real collision/manufacturing claim", a.configurationSha256(), frame, frame == "B" ? "O" : "O_" + frame, std::move(unit), Source::Assumed};
}
struct Fixture {
    ComponentCatalog catalog;
    AssemblyDefinition definition{"layout-math", "task9", "reference", {}, {}, {}};
    Fixture() {
        definition.mounts.push_back({"body", "", parameter(identityRotation, "1", "layout-math", "B", "O"), parameter(Vector3{}, "m", "layout-math", "B", "O")});
        definition.mounts.push_back({"battery-mount", "", parameter(Tensor3{0, -1, 0, 1, 0, 0, 0, 0, 1}, "1", "layout-math", "B", "O"), parameter(Vector3{0, .5, 1}, "m", "layout-math", "B", "O")});
        for (std::size_t k = 0; k < 4; ++k) {
            const auto id = "wheel" + std::to_string(k);
            const Vector3 center{k < 2 ? 2. : -2., k % 2 == 0 ? 2. : -2., .5};
            add(id, 1, static_cast<MassGroup>(k + 1), center, "body");
            definition.wheels[k] = {"body", parameter(center, "m", "layout-math", "body", "O_body"), parameter(Vector3{center[0], center[1], 0}, "m", "layout-math", "body", "O_body"), parameter(.5, "m", "layout-math", "body", "O_body"), parameter(.5, "m", "layout-math", "body", "O_body"), parameter(.5, "kg*m^2", "layout-math", "body", "O_body"), std::nullopt};
        }
        add("reference", 6, MassGroup::Sprung, {0, 0, 1}, "body");
        add("battery", 2, MassGroup::Sprung, {.25, 0, 0}, "battery-mount");
    }
    void add(std::string id, double mass, MassGroup group, Vector3 cg, std::string mount) {
        ComponentModel model;
        model.key = {id, "1"};
        model.kind = ComponentKind::Body;
        model.domain = {"layout-math", "1", "arithmetic only", "not measured"};
        model.parameters[ParameterId::MassKg] = {"kg", parameter(mass, "kg", id, "F", "quantity_definition")};
        catalog.importModels({model});
        catalog.importInstances({{id, model.key}});
        definition.elements.push_back({id, id, std::move(mount), group, MassShape::Rigid, parameter(cg, "m", id, "F", "O_F"), parameter(identityRotation, "kg*m^2", id, "F", "CG_F"), std::nullopt});
    }
    PrototypeAssembly assembly() const { return PrototypeAssembly(catalog, definition); }
    LayoutDefinition layout(const PrototypeAssembly& a) const {
        LayoutDefinition d;
        d.assemblySha256 = a.configurationSha256();
        d.allowedSpace = LayoutSpace{{{-8, -8, 0}, {8, 8, 4}}, metadata(a, "H"), LayoutBasis::OriginalEngineering};
        d.ground = LayoutGroundPlane{{0, 0, 1}, 0, "1", "explicit-reference-pose", metadata(a, "ground"), LayoutBasis::OriginalEngineering};
        d.epsilonM = LayoutScalar{1. / 1024, metadata(a, "epsilon")};
        d.overlapGroups = std::vector<LayoutOverlapGroup>{{metadata(a, "nested-body", "B", "1"), {"battery", "reference"}, "battery inside reference body envelope"}};
        for (const auto& e : definition.elements) {
            LayoutBox box;
            if (e.instanceId == "battery")
                box = {{-1, -.25, -.25}, {1, .25, .25}};
            else {
                const auto c = *e.localCgM.value;
                for (std::size_t k = 0; k < 3; ++k) {
                    box.lowerM[k] = c[k] - .125;
                    box.upperM[k] = c[k] + .125;
                }
            }
            d.envelopes.push_back({e.instanceId, box, metadata(a, "env-" + e.instanceId, e.mountId), LayoutBasis::OriginalEngineering, "complete original assumed component box"});
            d.instanceTargets.push_back({e.instanceId, LayoutScalar{.25, metadata(a, "space-" + e.instanceId)}, LayoutScalar{.25, metadata(a, "ground-" + e.instanceId)}});
        }
        for (std::size_t i = 0; i < definition.elements.size(); ++i)
            for (std::size_t j = i + 1; j < definition.elements.size(); ++j) {
                const auto x = definition.elements[i].instanceId, y = definition.elements[j].instanceId;
                d.pairTargets.push_back({x, y, LayoutScalar{.25, metadata(a, "pair-" + x + "-" + y)}});
            }
        return d;
    }
};
LayoutEnvelope& envelope(LayoutDefinition& d, const std::string& id) {
    for (auto& e : d.envelopes)
        if (e.instanceId == id)
            return e;
    throw std::runtime_error("fixture envelope absent");
}
LayoutInstanceTargets& target(LayoutDefinition& d, const std::string& id) {
    for (auto& t : d.instanceTargets)
        if (t.instanceId == id)
            return t;
    throw std::runtime_error("fixture target absent");
}
LayoutPairTarget& pairTarget(LayoutDefinition& d, const std::string& x, const std::string& y) {
    for (auto& t : d.pairTargets)
        if ((t.first == x && t.second == y) || (t.first == y && t.second == x))
            return t;
    throw std::runtime_error("fixture pair target absent");
}
const LayoutPlacement& placementOf(const PrototypeLayout& l, const std::string& id) {
    for (const auto& p : l.placements())
        if (p.instanceId == id)
            return p;
    throw std::runtime_error("product placement absent: " + id);
}
const LayoutConstraint& check(const PrototypeLayout& l, LayoutKind kind, std::vector<std::string> ids) {
    std::sort(ids.begin(), ids.end());
    for (const auto& c : l.constraints())
        if (c.kind == kind && c.instanceIds == ids)
            return c;
    throw std::runtime_error("product constraint absent");
}
void placement() {
    Fixture f;
    const auto a = f.assembly();
    auto d = f.layout(a);
    d.allowedSpace->box = {{-3, -2, 0}, {3, 2, 2}};
    d.ground->offsetM = .5;
    target(d, "battery").allowedSpaceM->valueM = 0;
    const PrototypeLayout before(a, d);
    vectorNear(placementOf(before, "battery").aabbB.value().lowerM, {-.25, -.5, .75});
    vectorNear(placementOf(before, "battery").aabbB.value().upperM, {.25, 1.5, 1.25});
    (*f.definition.mounts[1].translationM.value)[1] = 1;
    const auto moved = f.assembly();
    auto changed = f.layout(moved);
    changed.allowedSpace->box = d.allowedSpace->box;
    changed.ground->offsetM = .5;
    target(changed, "battery").allowedSpaceM->valueM = 0;
    envelope(changed, "wheel0").localBox = LayoutBox{{-.25, 2.25, .75}, {.25, 2.75, 1.25}};
    const PrototypeLayout after(moved, changed);
    vectorNear(placementOf(after, "battery").aabbB.value().lowerM, {-.25, 0, .75});
    vectorNear(placementOf(after, "battery").aabbB.value().upperM, {.25, 2, 1.25});
    vectorNear(after.assembly().groups()[0].cgM, {0, .3125, 1});
    vectorNear(before.assembly().groups()[0].cgM, {0, .1875, 1});
    vectorNear(after.assembly().total().cgM, {0, 5. / 24, 5. / 6});
    const auto& boundary = check(after, LayoutKind::AllowedSpace, {"battery"});
    near(boundary.distanceM.value(), 0);
    require(boundary.verdict == LayoutVerdict::Pass && !boundary.witnesses.empty(), "H equality or face witness missing");
    near(check(after, LayoutKind::Ground, {"battery"}).distanceM.value(), .25);
    near(check(after, LayoutKind::Pair, {"battery", "wheel0"}).distanceM.value(), .25);
    require(check(after, LayoutKind::AllowedSpace, {"wheel0"}).verdict == LayoutVerdict::Fail && !after.screeningPassed(), "pair pass hid wheel out of bounds");
    require(after.assembly().configurationSha256() != before.assembly().configurationSha256() && after.configurationSha256() != before.configurationSha256(), "moved battery identity stale");
    require(boundary.assemblySha256 == after.assembly().configurationSha256(), "CG/envelope assembly binding differs");
    vectorNear(placementOf(before, "battery").aabbB->lowerM, {-.25, -.5, .75});
    std::cout << "P1 battery AABB=[-.25,0,.75]..[.25,2,1.25], CG.y=.3125; new layout=" << after.configurationSha256() << '\n';
    Fixture nested;
    nested.definition.mounts[0].rotation.value = Tensor3{0, -1, 0, 1, 0, 0, 0, 0, 1};
    nested.definition.mounts[0].translationM.value = Vector3{1, 2, 3};
    nested.definition.mounts[1].parentId = "body";
    nested.definition.mounts[1].rotation.source->frame = "body";
    nested.definition.mounts[1].rotation.source->referencePoint = "O_body";
    nested.definition.mounts[1].translationM.source->frame = "body";
    nested.definition.mounts[1].translationM.source->referencePoint = "O_body";
    const auto n = nested.assembly();
    const PrototypeLayout nestedLayout(n, nested.layout(n));
    vectorNear(placementOf(nestedLayout, "battery").aabbB.value().lowerM, {-.5, 1.75, 3.75});
    vectorNear(placementOf(nestedLayout, "battery").aabbB.value().upperM, {1.5, 2.25, 4.25});
}
void invalidFrame() {
    Fixture f;
    const auto a = f.assembly();
    const auto d = f.layout(a);
    const PrototypeLayout accepted(a, d);
    const auto hash = accepted.configurationSha256(), bytes = accepted.canonicalBytes(), assemblyHash = a.configurationSha256();
    struct Invalid {
        std::function<void(LayoutDefinition&)> edit;
        LayoutErrorCode code;
    };
    const std::vector<Invalid> cases{
        {[](auto& x) { x.envelopes[0].metadata->frame = "W"; }, LayoutErrorCode::InvalidBinding},
        {[](auto& x) { x.envelopes[0].metadata->unit = "mystery"; }, LayoutErrorCode::InvalidUnits},
        {[](auto& x) { x.ground->normalUnit = "m"; }, LayoutErrorCode::InvalidUnits},
        {[](auto& x) { x.envelopes[0].metadata->sourceHash = "bad"; }, LayoutErrorCode::InvalidMetadata},
        {[](auto& x) { x.envelopes[0].metadata->source = static_cast<Source>(99); }, LayoutErrorCode::InvalidMetadata},
        {[](auto& x) { x.envelopes[0].metadata->assemblySha256 = std::string(64, 'a'); }, LayoutErrorCode::InvalidBinding},
        {[](auto& x) { x.envelopes[0].basis = LayoutBasis::DisplayIllustration; }, LayoutErrorCode::InvalidMetadata},
        {[](auto& x) { x.epsilonM->valueM = -1; }, LayoutErrorCode::InvalidTarget},
        {[](auto& x) { x.epsilonM->valueM = std::numeric_limits<double>::quiet_NaN(); }, LayoutErrorCode::InvalidTarget},
        {[](auto& x) { x.envelopes[0].localBox->upperM = x.envelopes[0].localBox->lowerM; }, LayoutErrorCode::InvalidBox},
        {[](auto& x) { x.envelopes[0].localBox->upperM[0] = INFINITY; }, LayoutErrorCode::InvalidBox},
        {[](auto& x) { x.instanceTargets[0].groundM->valueM = -.25; }, LayoutErrorCode::InvalidTarget},
        {[](auto& x) { x.allowedSpace->basis = LayoutBasis::ManufacturerCad; }, LayoutErrorCode::InvalidMetadata},
        {[](auto& x) { x.envelopes.push_back(x.envelopes[0]); }, LayoutErrorCode::DuplicateId},
        {[](auto& x) { x.envelopes[0].instanceId = "unknown-instance"; }, LayoutErrorCode::UnknownInstance},
        {[](auto& x) { x.ground->normalB = {0, 0, -1}; }, LayoutErrorCode::InvalidPlane},
        {[](auto& x) { x.ground->normalB = {0, 0, 2}; }, LayoutErrorCode::InvalidPlane},
        {[](auto& x) { x.ground->offsetM = INFINITY; }, LayoutErrorCode::InvalidPlane},
        {[](auto& x) { x.ground->referencePoseId.clear(); }, LayoutErrorCode::InvalidMetadata},
        {[](auto& x) { x.overlapGroups->at(0).members.push_back("absent"); }, LayoutErrorCode::InvalidOverlap},
        {[](auto& x) { x.overlapGroups->at(0).members.push_back("battery"); }, LayoutErrorCode::InvalidOverlap},
        {[](auto& x) {auto p=x.pairTargets[0];std::swap(p.first,p.second);x.pairTargets.push_back(p); }, LayoutErrorCode::DuplicateId}};
    for (const auto& row : cases) {
        auto bad = d;
        row.edit(bad);
        bool rejected = false;
        try {
            PrototypeLayout candidate(a, bad);
        } catch (const LayoutError& e) {
            require(e.code() == row.code && !e.path().empty(), "wrong layout rejection");
            rejected = true;
        }
        require(rejected, "invalid layout input accepted");
    }
    for (const Tensor3 r : {Tensor3{1, 0, 0, 0, 1, 0, 0, 0, -1}, Tensor3{1, 0, 0, 0, 1, 0, 0, 0, 2}, Tensor3{1, .1, 0, 0, 1, 0, 0, 0, 1}}) {
        auto bad = f.definition;
        bad.mounts[0].rotation.value = r;
        bool rejected = false;
        try {
            PrototypeAssembly candidate(f.catalog, bad);
        } catch (const AssemblyError& e) {
            require(e.code() == AssemblyErrorCode::InvalidRotation, "wrong rotation error");
            rejected = true;
        }
        require(rejected, "improper rotation accepted upstream");
    }
    require(accepted.configurationSha256() == hash && accepted.canonicalBytes() == bytes && a.configurationSha256() == assemblyHash, "rejected input mutated accepted objects");
}
void boundaries() {
    Fixture f;
    const auto a = f.assembly();
    const double e = 1. / 1024, c = .25;
    struct Row {
        double s, c, epsilon;
        LayoutVerdict verdict;
        LayoutRelation relation;
    };
    const std::vector<Row> rows{{0, 0, e, LayoutVerdict::Pass, LayoutRelation::TouchOrWithinTolerance}, {e, 0, e, LayoutVerdict::Pass, LayoutRelation::TouchOrWithinTolerance}, {-e, 0, e, LayoutVerdict::Pass, LayoutRelation::TouchOrWithinTolerance}, {std::nextafter(-e, -INFINITY), 0, e, LayoutVerdict::Fail, LayoutRelation::Penetration}, {std::nextafter(e, INFINITY), 0, e, LayoutVerdict::Pass, LayoutRelation::Separated}, {c, c, e, LayoutVerdict::Pass, LayoutRelation::Separated}, {c - e, c, e, LayoutVerdict::Pass, LayoutRelation::Separated}, {std::nextafter(c - e, -INFINITY), c, e, LayoutVerdict::Fail, LayoutRelation::Separated}, {0, c, e, LayoutVerdict::Fail, LayoutRelation::TouchOrWithinTolerance}, {0, 0, 0, LayoutVerdict::Pass, LayoutRelation::TouchOrWithinTolerance}, {std::nextafter(0., -INFINITY), 0, 0, LayoutVerdict::Fail, LayoutRelation::Penetration}};
    for (const auto& row : rows) {
        auto d = f.layout(a);
        d.overlapGroups = std::vector<LayoutOverlapGroup>{};
        d.epsilonM->valueM = row.epsilon;
        envelope(d, "reference").localBox = LayoutBox{{-1, -1, -1}, {0, 0, 0}};
        envelope(d, "wheel0").localBox = LayoutBox{{row.s, -1, -1}, {row.s + 1, 0, 0}};
        pairTarget(d, "reference", "wheel0").clearanceM->valueM = row.c;
        const PrototypeLayout pair(a, d);
        const auto& result = check(pair, LayoutKind::Pair, {"reference", "wheel0"});
        require(result.distanceM == row.s && result.verdict == row.verdict && result.relation == row.relation, "exact binary pair boundary differs");
        envelope(d, "reference").localBox = LayoutBox{{row.s, 0, row.s}, {row.s + 1, 1, row.s + 1}};
        d.allowedSpace->box = {{0, -4, -4}, {4, 4, 4}};
        target(d, "reference").allowedSpaceM->valueM = row.c;
        target(d, "reference").groundM->valueM = row.c;
        const PrototypeLayout planes(a, d);
        for (const auto kind : {LayoutKind::AllowedSpace, LayoutKind::Ground}) {
            const auto& x = check(planes, kind, {"reference"});
            require(x.distanceM == row.s && x.verdict == row.verdict && x.residualM == row.s - row.c, "exact binary face/ground comparison differs");
        }
    }
    std::cout << "11 exact binary rows x pair/H/ground; s-c >= -epsilon, adjacent outside fails\n";
}
void distances() {
    Fixture f;
    const auto a = f.assembly();
    auto d = f.layout(a);
    d.overlapGroups = std::vector<LayoutOverlapGroup>{};
    envelope(d, "reference").localBox = LayoutBox{{0, 0, 0}, {10, 10, 10}};
    envelope(d, "wheel0").localBox = LayoutBox{{2, 2, 2}, {3, 3, 3}};
    const PrototypeLayout nested(a, d);
    const auto& inside = check(nested, LayoutKind::Pair, {"reference", "wheel0"});
    near(inside.distanceM.value(), -3);
    vectorNear(inside.axisGapsM.value(), {-3, -3, -3});
    require(inside.metric == LayoutMetric::AabbAxisExit && inside.witnesses.size() == 3, "containment exit witnesses differ");
    envelope(d, "reference").localBox = LayoutBox{{0, 0, 0}, {1, 1, 1}};
    envelope(d, "wheel0").localBox = LayoutBox{{4, 5, 1}, {5, 6, 2}};
    const PrototypeLayout diagonal(a, d);
    const auto& separated = check(diagonal, LayoutKind::Pair, {"reference", "wheel0"});
    near(separated.distanceM.value(), 5);
    vectorNear(separated.axisGapsM.value(), {3, 4, 0});
    require(separated.metric == LayoutMetric::AabbEuclideanDistance && separated.witnesses.size() == 1, "diagonal metric/witness absent");
    vectorNear(separated.witnesses[0].firstB, {1, 1, 1});
    vectorNear(separated.witnesses[0].secondB.value(), {4, 5, 1});
}
void slopedGround() {
    Fixture f;
    const auto a = f.assembly();
    auto d = f.layout(a);
    d.ground->normalB = {.6, 0, .8};
    d.ground->offsetM = .1;
    const PrototypeLayout yaw(a, d);
    near(check(yaw, LayoutKind::Ground, {"battery"}).distanceM.value(), .35);
    f.definition.mounts[1].rotation.value = Tensor3{.6, 0, .8, 0, 1, 0, -.8, 0, .6};
    const auto tilted = f.assembly();
    auto q = f.layout(tilted);
    q.ground->normalB = {.6, 0, .8};
    q.ground->offsetM = .1;
    const PrototypeLayout pitch(tilted, q);
    const auto& result = check(pitch, LayoutKind::Ground, {"battery"});
    near(result.distanceM.value(), .18);
    require(!result.witnesses.empty() && result.boundaryId == "ground", "sloped plane witness missing");
    std::cout << "sloped corner distances .35 and .18 m; latter AABB substitution would be -.54 m\n";
}
void unknown() {
    Fixture f;
    const auto a = f.assembly();
    const auto original = f.layout(a);
    for (int edit = 0; edit < 14; ++edit) {
        auto d = original;
        if (edit == 0)
            envelope(d, "battery").localBox.reset();
        if (edit == 1)
            d.epsilonM.reset();
        if (edit == 2)
            d.allowedSpace.reset();
        if (edit == 3)
            d.ground.reset();
        if (edit == 4)
            d.overlapGroups.reset();
        if (edit == 5)
            target(d, "battery").groundM.reset();
        if (edit == 6)
            envelope(d, "battery").metadata->source.reset();
        if (edit == 7)
            envelope(d, "battery").metadata.reset();
        if (edit == 8)
            envelope(d, "battery").basis.reset();
        if (edit == 9)
            d.epsilonM->metadata.source.reset();
        if (edit == 10)
            d.allowedSpace->metadata.source.reset();
        if (edit == 11)
            d.ground->metadata.source.reset();
        if (edit == 12)
            d.pairTargets.clear();
        if (edit == 13)
            d.envelopes.erase(std::remove_if(d.envelopes.begin(), d.envelopes.end(), [](const auto& e) { return e.instanceId == "battery"; }), d.envelopes.end());
        const PrototypeLayout l(a, d);
        require(!l.screeningPassed() && !l.complete(), "missing input silently passed");
        const auto kind = (edit == 2 || edit == 10) ? LayoutKind::AllowedSpace : (edit == 4 || edit == 12) ? LayoutKind::Pair
                                                                                                           : LayoutKind::Ground;
        const auto ids = (edit == 4 || edit == 12) ? std::vector<std::string>{"battery", "wheel0"} : std::vector<std::string>{"battery"};
        const auto& result = check(l, kind, ids);
        require(result.verdict == LayoutVerdict::Unknown && result.execution == LayoutExecution::MissingInput && !result.diagnostics.empty(), "missing input did not remain unknown");
        if (edit == 0 || edit == 6 || edit == 7 || edit == 8 || edit == 13)
            require(!result.distanceM, "missing envelope/provenance fabricated distance");
        if (edit == 3)
            require(check(l, LayoutKind::Pair, {"battery", "wheel0"}).verdict == LayoutVerdict::Pass, "missing ground hid independent valid pair result");
    }
    auto d = original;
    pairTarget(d, "battery", "wheel0").clearanceM.reset();
    const PrototypeLayout missingTarget(a, d);
    require(check(missingTarget, LayoutKind::Pair, {"battery", "wheel0"}).verdict == LayoutVerdict::Unknown, "missing pair target defaulted");
    d = original;
    envelope(d, "battery").localBox.reset();
    const PrototypeLayout exemptMissing(a, d);
    require(check(exemptMissing, LayoutKind::Pair, {"battery", "reference"}).verdict == LayoutVerdict::Unknown, "exemption hid absent geometry");
}
void overlap() {
    Fixture f;
    const auto a = f.assembly();
    auto d = f.layout(a);
    for (const auto& id : {"reference", "wheel0"})
        envelope(d, id).localBox = LayoutBox{{-.25, 0, .75}, {.25, 1, 1.25}};
    d.overlapGroups = std::vector<LayoutOverlapGroup>{{metadata(a, "AB", "B", "1"), {"battery", "reference"}, "explicit pair"}, {metadata(a, "BC", "B", "1"), {"battery", "wheel0"}, "explicit pair"}};
    const PrototypeLayout l(a, d);
    for (const auto& id : {"reference", "wheel0"}) {
        const auto& c = check(l, LayoutKind::Pair, {"battery", id});
        require(c.verdict == LayoutVerdict::Inapplicable && c.distanceM.value() < 0 && !c.overlapGroupIds.empty(), "explicit overlap geometry/exemption lost");
    }
    const auto& c = check(l, LayoutKind::Pair, {"reference", "wheel0"});
    require(c.verdict == LayoutVerdict::Fail && c.overlapGroupIds.empty(), "overlap exemption became transitive");
    require(!check(l, LayoutKind::Ground, {"battery"}).overlapGroupIds.size(), "pair exemption leaked into ground");
    d.overlapGroups->at(0).metadata.source.reset();
    const PrototypeLayout missingSource(a, d);
    require(check(missingSource, LayoutKind::Pair, {"battery", "reference"}).verdict == LayoutVerdict::Unknown, "unknown overlap provenance became an exemption");
}
void conservative() {
    Fixture f;
    const double r = std::sqrt(.5);
    f.definition.mounts[0].rotation.value = Tensor3{r, -r, 0, r, r, 0, 0, 0, 1};
    f.definition.mounts[0].translationM.value = Vector3{0, 0, 1};
    const auto a = f.assembly();
    auto d = f.layout(a);
    d.overlapGroups = std::vector<LayoutOverlapGroup>{};
    envelope(d, "reference").localBox = LayoutBox{{-1, -.1, -.1}, {1, .1, .1}};
    envelope(d, "wheel0").localBox = LayoutBox{{-1, .4, -.1}, {1, .6, .1}};
    const PrototypeLayout l(a, d);
    const auto& c = check(l, LayoutKind::Pair, {"reference", "wheel0"});
    near(c.distanceM.value(), -.2);
    require(c.verdict == LayoutVerdict::Fail && c.metric == LayoutMetric::AabbAxisExit && !c.witnesses.empty(), "conservative false positive not labelled as AABB axis exit");
    vectorNear(l.assembly().mountTransform("body").t, {0, 0, 1});
    for (const auto& actual : l.input().envelopes) {
        const auto& original = envelope(d, actual.instanceId);
        require(actual.localBox->lowerM == original.localBox->lowerM && actual.localBox->upperM == original.localBox->upperM, "screening automatically moved a box");
    }
    std::cout << "AABB potential interference=-.2 m; independent common-local-Y box gap=.3 m; no movement\n";
}
void overflow() {
    Fixture f;
    const double m = std::numeric_limits<double>::max(), r = std::sqrt(.5);
    f.definition.mounts[0].rotation.value = Tensor3{r, -r, 0, r, r, 0, 0, 0, 1};
    const auto rotated = f.assembly();
    auto x = f.layout(rotated);
    envelope(x, "reference").localBox = LayoutBox{{m * .8, m * .8, 0}, {m * .9, m * .9, 1}};
    const PrototypeLayout placed(rotated, x);
    require(placementOf(placed, "reference").execution == LayoutExecution::Failed && !placementOf(placed, "reference").aabbB, "corner overflow not explicit failed/unknown");
    Fixture ordinary;
    const auto a = ordinary.assembly();
    auto d = ordinary.layout(a);
    envelope(d, "reference").localBox = LayoutBox{{-m, -m, -1}, {-m * .75, -m * .75, 0}};
    envelope(d, "wheel0").localBox = LayoutBox{{m * .75, m * .75, 0}, {m, m, 1}};
    const PrototypeLayout pair(a, d);
    const auto& result = check(pair, LayoutKind::Pair, {"reference", "wheel0"});
    require(result.verdict == LayoutVerdict::Unknown && result.execution == LayoutExecution::Failed && !result.distanceM, "pair overflow became physical conflict");
    envelope(d, "reference").localBox = LayoutBox{{-m * .75, -m * .75, -m * .75}, {m * .75, m * .75, m * .75}};
    envelope(d, "wheel0").localBox = LayoutBox{{0, 0, 0}, {1, 1, 1}};
    pairTarget(d, "reference", "wheel0").clearanceM->valueM = m * .75;
    const PrototypeLayout residual(a, d);
    const auto& failed = check(residual, LayoutKind::Pair, {"reference", "wheel0"});
    require(failed.verdict == LayoutVerdict::Unknown && failed.execution == LayoutExecution::Failed && !failed.residualM, "residual overflow became constraint failure");
}
void identity() {
    Fixture f;
    const auto a = f.assembly();
    auto d = f.layout(a);
    const PrototypeLayout first(a, d);
    require(first.screeningPassed(), "complete default reference fixture did not pass screening");
    std::reverse(d.envelopes.begin(), d.envelopes.end());
    std::reverse(d.instanceTargets.begin(), d.instanceTargets.end());
    std::reverse(d.pairTargets.begin(), d.pairTargets.end());
    for (auto& t : d.pairTargets)
        std::swap(t.first, t.second);
    std::reverse(d.overlapGroups->at(0).members.begin(), d.overlapGroups->at(0).members.end());
    const PrototypeLayout reordered(a, d);
    require(first.canonicalBytes() == reordered.canonicalBytes(), "input ordering changed layout identity");
    for (int edit = 0; edit < 7; ++edit) {
        auto changed = f.layout(a);
        if (edit == 0)
            changed.epsilonM->valueM = 0;
        if (edit == 1)
            changed.ground->referencePoseId += "-2";
        if (edit == 2)
            changed.allowedSpace->box.upperM[0] += 1;
        if (edit == 3)
            changed.envelopes[0].metadata->sourceHash = vehicle::common::sha256("new original source");
        if (edit == 4)
            changed.overlapGroups->at(0).reason += "-2";
        if (edit == 5)
            changed.instanceTargets[0].groundM->valueM = .5;
        if (edit == 6)
            changed.envelopes[0].localBox->upperM[0] += .125;
        require(PrototypeLayout(a, changed).configurationSha256() != first.configurationSha256(), "changed parent input reused layout identity");
    }
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    const std::map<std::string, std::function<void()>> cases{{"placement", placement}, {"invalid_frame", invalidFrame}, {"boundaries", boundaries}, {"distances", distances}, {"sloped_ground", slopedGround}, {"unknown", unknown}, {"overlap", overlap}, {"conservative", conservative}, {"overflow", overflow}, {"identity", identity}};
    try {
        if (!cases.contains(argv[1]))
            return 2;
        cases.at(argv[1])();
        std::cout << "prototype_layout." << argv[1] << " passed normalized_max=" << std::setprecision(17) << maximumError << " threshold=1e-10\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
